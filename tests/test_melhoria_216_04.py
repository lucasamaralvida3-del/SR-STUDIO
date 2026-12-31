"""Beta 2.16: Cartaz manual, Verduras, Colar lista e Loja toda com o mesmo preço e a mesma unidade. O CISS é de mentira."""
from __future__ import annotations

import os
from decimal import Decimal

import pytest
from test_loja_toda_200 import Link, book, costs  # noqa: F401 - fixtures
from test_montador_200 import _until

from srstudio.core.models import StudioProject
from srstudio.posters.manual import ManualPoster
from srstudio.products.ciss import Item
from srstudio.products.costs import Cost, CostBook, CostReport
from srstudio.products.greens import GreensBook
from srstudio.products.greens_list import ListReader, parse
from srstudio.products.live import LiveShelf
from srstudio.products.match import Memory
from srstudio.products.shelf import ShelfBook
from srstudio.products.store_prices import LiveStore, StoreBook, StoreShelf

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


def test_what_is_sold_by_kilo_is_still_by_kilo_after_reopening(costs, book):  # noqa: F811
    link = Link()
    link.now["301"] = Decimal("42.00")
    LiveStore(link, costs).refresh(book)
    again = StoreBook(book.path)
    assert [(row.name, row.unit) for row in again.rows(StoreShelf(costs))] == [("QUEIJO MUSSARELA", "KG")]
    again.mark_printed([("301", Decimal("42.00"))])
    assert StoreBook(book.path).weights == {"301"}
    again.weigh([Item("301", "QUEIJO MUSSARELA", Decimal(42), Decimal(1), True, False)])  # passou a ser por unidade
    assert StoreBook(book.path).weights == set() and StoreBook(book.path).printed["301"] == "42.00"


def test_the_kilo_list_never_undoes_what_another_screen_saved(costs, book):  # noqa: F811
    book.start(StoreShelf(costs))
    other = StoreBook(book.path)
    other.mark_printed([("101", Decimal("26.90"))])  # imprimiu enquanto a primeira tela esperava o CISS
    book.weigh([Item("301", "QUEIJO MUSSARELA", Decimal(42), Decimal(1), True, True)])
    assert StoreBook(book.path).printed["101"] == "26.90"


def test_a_product_out_of_the_produce_list_also_gets_the_price_of_now(costs, tmp_path):  # noqa: F811
    link = Link()
    link.search = lambda _text: [type("Hit", (), {"code": "301", "active": True})()]
    greens = GreensBook(tmp_path / "verduras.json")
    reader = ListReader(greens, ShelfBook(costs), LiveShelf(link, costs), Memory(tmp_path / "lista.json"))
    reader.refresh()
    [row] = reader.read(parse("queijo mussarela")[0])
    assert row.options == ["301"] and reader.known["301"].price == Decimal("39.90")
    for price in ("45.00", "46.00"):
        link.now["301"] = Decimal(price)
        reader.refresh()  # "Atualizar preços"
        reader.read(parse("queijo mussarela")[0], [row])
        assert reader.known["301"].price == Decimal(price)
        greens.pick("301", False)  # "Não é verdura" tira da outra lista, não desta


def test_a_vegetable_taken_out_is_not_asked_again(costs, tmp_path):  # noqa: F811
    link, greens = Link(), GreensBook(tmp_path / "verduras.json")
    greens.pick("15035", False)
    LiveShelf(link, costs).refresh(greens)
    assert "15035" not in link.asked[0]


@needs_screen
def test_the_half_and_half_poster_follows_the_price_of_the_list(costs, tmp_path):  # noqa: F811
    import tkinter as tk

    from srstudio.app.manual_poster_view import ManualPosterView
    root, desk, link = tk.Tk(), {}, Link()

    def open_view() -> ManualPosterView:
        made = ManualPosterView(root, StudioProject(), tmp_path, desk=desk, shelves=ShelfBook(costs), live=LiveShelf(link, costs))
        root.update()
        return made

    def place(view) -> None:
        view.picker.tree.selection_set("15035")
        view.picker._place(True)
        view.repeat.set(True)
    try:
        root.geometry("1200x900")
        view = open_view()
        view.choose("half")
        view.picker.choose_mode("all")
        place(view)
        view.add()
        place(view)
        link.now["15035"] = Decimal("7.77")
        view.picker.update_from_ciss()
        _until(root, lambda: not view.picker.busy)
        assert view.current().price == "7,77" and view.items[0].price == "7,77" and "TOMATE MADURO R$ 7,77" in view.status.cget("text")
        view.vars["price"].set("6,50")  # preço que a pessoa quis
        view._show_preview()
        link.now["15035"] = Decimal("8.88")
        view.destroy()
        LiveShelf(link, costs).refresh(GreensBook(tmp_path / "verduras.json"))  # agora pela aba Verduras
        view = open_view()
        assert view.current().price == "6,50" and view.items[0].price == "8,88"
        view.choose("one")
        view._show_preview()
        link.now["15035"] = Decimal("9.99")
        view.destroy()
        LiveShelf(link, costs).refresh(GreensBook(tmp_path / "verduras.json"))
        assert open_view().items[0].price == "9,99"  # mesmo com outro modelo escolhido na tela
    finally:
        root.destroy()
