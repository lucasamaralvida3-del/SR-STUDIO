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


@needs_screen
@pytest.mark.parametrize("model", ["one", "half"])
def test_the_powerpoint_answer_stays_until_something_changes(tmp_path, monkeypatch, model):
    """O recado mudava a altura da folha, e a tela desenhava a prévia comum por cima da arte (ou do erro) do PowerPoint."""
    import time
    import tkinter as tk

    from PIL import Image

    from srstudio.app.manual_poster_view import ManualPosterView
    from srstudio.posters import halves, staging
    path = tmp_path / "arte.png"
    Image.new("RGB", (900, 1270), "red").save(path)
    art = type("Art", (), {"valid": True, "error": "", "path": path})
    monkeypatch.setattr(staging, "PosterStagingService", lambda: type("Office", (), {"stage_many": lambda *_args: type("Ready", (), {"artifacts": [art]})})())
    monkeypatch.setattr(halves, "picture", lambda _sheet: Image.open(path).convert("RGB"))
    root = tk.Tk()

    def rest() -> None:
        end = time.monotonic() + .4
        while time.monotonic() < end:
            root.update()
            time.sleep(.01)

    def shown() -> str:
        view._real_preview()
        _until(root, lambda: not view.busy)
        rest()
        return view.preview_note.cget("text")
    try:
        root.geometry("1200x760")
        view = ManualPosterView(root, StudioProject(), tmp_path)
        view._fill(ManualPoster(model, "CAFÉ 500G", "OFERTA", "14,99", validity="24/12/2099", below_name="JILÓ", below_price="8,99"))
        rest()
        assert "arte do PowerPoint" in shown()
        root.geometry("1100x740")  # mudar o tamanho da janela também não apaga
        rest()
        assert "arte do PowerPoint" in view.preview_note.cget("text")
        view.vars["price"].set("13,99")
        rest()
        assert "arte do PowerPoint" not in view.preview_note.cget("text")

        def broken(*_args):
            raise RuntimeError("O Office está com uma janela aberta esperando resposta. Feche e tente de novo.")
        monkeypatch.setattr(halves, "picture", broken)
        monkeypatch.setattr(staging, "PosterStagingService", broken)
        assert "O Office está com uma janela aberta" in shown()
    finally:
        root.destroy()


def test_the_shelf_is_read_from_disk_only_when_a_price_changed(costs, tmp_path, monkeypatch):  # noqa: F811
    reads, real = [], CostBook._connect
    monkeypatch.setattr(CostBook, "_connect", lambda self: reads.append(1) or real(self))
    shelves = ShelfBook(costs)
    first = shelves.rows()
    reads.clear()
    assert shelves.rows() is first and len(reads) == 1  # só a pergunta "mudou alguma coisa?"
    costs.refresh([Item("101", "ARROZ VASCONCELOS 5KG", Decimal("30.00"), Decimal(1), True)], "avulso")
    assert next(row.retail for row in shelves.rows() if row.code == "101") == Decimal("30.00")
    other = CostBook(costs.path)  # gravado por fora deste objeto
    other.refresh([Item("101", "ARROZ VASCONCELOS 5KG", Decimal("31.00"), Decimal(1), True)], "avulso", made="2030-01-01T08:00:00")
    assert next(row.retail for row in shelves.rows() if row.code == "101") == Decimal("31.00")


def test_a_report_older_than_the_last_query_still_fills_the_store(tmp_path):
    costs = CostBook(tmp_path / "products.sqlite3")
    shelf = StoreShelf(costs)
    costs.refresh([Item("15035", "V TOMATE MADURO", Decimal(5), Decimal(1), True, True)], "verduras", made="2026-12-30T10:00:00")
    assert shelf.rows() == []
    costs.apply(CostReport([Cost("101", "ARROZ", Decimal(1), Decimal(2), Decimal(0), True, "MERCEARIA / CEREAIS")], "2026-12-30T08:00:00"))
    assert [row.code for row in shelf.rows()] == ["101"] and len(shelf) == 1


@needs_screen
def test_each_letter_in_the_search_does_not_read_the_whole_store_again(costs, tmp_path, monkeypatch):  # noqa: F811
    import tkinter as tk

    from srstudio.app.greens_view import GreensView
    root, link, heavy = tk.Tk(), Link(), []
    link.ready = lambda: False
    try:
        view = GreensView(root, tmp_path, ShelfBook(costs), desk={}, live=LiveShelf(link, costs))
        view.picker.choose_mode("others")
        real = GreensBook.others
        monkeypatch.setattr(GreensBook, "others", lambda self, *args: heavy.append(1) or real(self, *args))
        view.picker.search.set("arroz")
        assert view.picker.tree.get_children() == ("101",) and len(heavy) == 1
    finally:
        root.destroy()
