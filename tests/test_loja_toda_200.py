"""Beta 2.0: troca de preço da loja toda, por setor. Produtos e preços inventados."""
from __future__ import annotations

import os
import time
import tkinter as tk
from decimal import Decimal

import pytest

from srstudio.products.ciss import CissError, Item
from srstudio.products.costs import Cost, CostBook, CostReport
from srstudio.products.live import LiveShelf
from srstudio.products.shelf import ShelfBook
from srstudio.products.store_prices import EVERY, LiveStore, StoreBook, StoreShelf

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
GOODS = (("101", "ARROZ VASCONCELOS 5KG", "24.90", "MERCEARIA / CEREAIS"), ("102", "CAFE PILAO 500G", "18.90", "MERCEARIA / MATINAIS"), ("201", "SABAO TIXAN 1KG", "9.90", "LIMPEZA / ROUPA"),
         ("301", "QUEIJO MUSSARELA", "39.90", "FRIOS / QUEIJOS"), ("15035", "V TOMATE MADURO", "5.94", "HORTIFRUTI / LEGUMES"))


class Link:
    """O CISS de mentira: ``now`` traz os preços de agora."""

    def __init__(self) -> None:
        self.now = {code: Decimal(price) for code, _name, price, _section in GOODS}
        self.asked: list[list[str]] = []
        self.fail_after = 99

    def ready(self) -> bool:
        return True

    def prices(self, codes):
        codes = list(codes)
        self.asked.append(codes)
        if len(self.asked) > self.fail_after:
            raise CissError("rede fora")
        names = {code: name for code, name, *_rest in GOODS}
        return {code: Item(code, names[code], self.now[code], Decimal("1.23"), True, code == "301") for code in codes if code in names}

    def search(self, _text):
        return []


@pytest.fixture
def costs(tmp_path) -> CostBook:
    book = CostBook(tmp_path / "products.sqlite3")
    book.apply(CostReport([Cost(code, name, Decimal("1.23"), Decimal(price), Decimal(0), True, section) for code, name, price, section in GOODS], "2026-12-20T08:00:00"))
    return book


@pytest.fixture
def book(tmp_path) -> StoreBook:
    return StoreBook(tmp_path / "precos-da-loja.json")


def names(rows) -> list[str]:
    return [row.name for row in rows]


def test_the_first_day_has_nothing_to_change_and_greens_stay_in_their_tab(costs, book):
    shelf = StoreShelf(costs)
    assert book.sectors(shelf) == [EVERY, "FRIOS", "LIMPEZA", "MERCEARIA"]
    assert book.rows(shelf) == [] and "15035" not in book.printed and book.printed["101"] == "24.90"


def test_a_change_stays_until_the_label_is_changed(costs, book, tmp_path):
    link, shelf = Link(), StoreShelf(costs)
    live = LiveStore(link, costs)
    link.now.update({"101": Decimal("26.90"), "201": Decimal("8.90"), "301": Decimal("42.00")})
    book.sector = "MERCEARIA"
    assert live.refresh(book) == (2, 1) and link.asked == [["101", "102"]]  # só o setor escolhido
    rows = book.rows(shelf)
    assert names(rows) == ["ARROZ VASCONCELOS 5KG"] and (rows[0].before, rows[0].price) == (Decimal("24.90"), Decimal("26.90"))
    book.sector = EVERY
    live.refresh(book)
    assert [(row.name, row.unit) for row in book.rows(shelf)] == [("ARROZ VASCONCELOS 5KG", "UN"), ("QUEIJO MUSSARELA", "KG"), ("SABAO TIXAN 1KG", "UN")]
    link.now["201"] = Decimal("9.90")  # voltou ao preço que está na loja
    live.refresh(book)
    assert "SABAO TIXAN 1KG" not in names(book.rows(shelf))
    book.mark_printed([("101", Decimal("26.90"))])
    again = StoreBook(book.path)
    assert names(again.rows(StoreShelf(costs))) == ["QUEIJO MUSSARELA"]


def test_a_change_seen_by_another_query_also_counts(costs, book):
    shelf = StoreShelf(costs)
    book.rows(shelf)
    costs.refresh([Item("102", "CAFE PILAO 500G", Decimal("19.90"), Decimal("1.23"), True)], "ofertas")
    assert names(book.rows(shelf)) == ["CAFE PILAO 500G"]


def test_the_cost_never_leaves(costs, book):
    shelf = StoreShelf(costs)
    LiveStore(Link(), costs).refresh(book)
    book.save()
    assert "1.23" not in book.path.read_text(encoding="utf-8") and not any("1.23" in repr(row) for row in shelf.rows())
    with pytest.raises(AttributeError):
        shelf.costs  # noqa: B018


def test_what_already_came_is_kept_when_the_network_falls(costs, book, monkeypatch):
    monkeypatch.setattr("srstudio.products.store_prices._STEP", 2)
    link, shelf = Link(), StoreShelf(costs)
    codes = [row.code for row in shelf.rows()]
    link.now[codes[0]], link.fail_after = Decimal("77.77"), 1
    with pytest.raises(CissError):
        LiveStore(link, costs).refresh(book)
    assert [row.price for row in book.rows(shelf)] == [Decimal("77.77")]


@needs_screen
def test_the_store_side_of_the_tab(costs, tmp_path):
    from srstudio.app.greens_view import GreensView
    from srstudio.app.store_prices_view import StorePicker

    root = tk.Tk()
    root.geometry("1100x700")
    link, desk = Link(), {}
    link.now["101"] = Decimal("26.90")

    def wait(ready) -> None:
        end = time.monotonic() + 8
        while not ready() and time.monotonic() < end:
            root.update()
            time.sleep(.02)
    try:
        view = GreensView(root, tmp_path, ShelfBook(costs), desk=desk, live=LiveShelf(link, costs), store=(StoreShelf(costs), LiveStore(link, costs)))
        root.update()
        view.switch("store")
        picker = view.picker
        assert isinstance(picker, StorePicker) and "Nada para trocar" in picker.empty.cget("text") and not view.batch()
        picker.choose_sector("MERCEARIA")
        picker.update_from_ciss()
        wait(lambda: not picker.busy)
        assert [item.name for item in picker.greens] == ["ARROZ VASCONCELOS 5KG"] and picker.marks == {"101"} and picker.tree.set("101", "state") == "Era R$ 24,90"
        root.update()
        view._show_preview()
        assert len(view.batch()) == 1 and "Imprimir 1 folha" in view.print_button.cget("text")
        view.switch("greens")
        assert not isinstance(view.picker, StorePicker)
        view.switch("store")
        assert view.picker.sector.get() == "MERCEARIA" and view.picker.marks == {"101"}
        view.picker.tree.selection_set("101")
        view.picker.drop()
        assert not view.picker.greens and StoreBook(tmp_path / "precos-da-loja.json").printed["101"] == "26.90"
    finally:
        root.destroy()
