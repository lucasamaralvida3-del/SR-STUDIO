"""Beta 2.07: colar a lista de plaquinhas que chega no celular. O CISS é o site de mentira da 1.53."""
from __future__ import annotations

import os
from decimal import Decimal

import pytest
from test_montador_200 import _until
from test_ponte_ciss_153 import PASSWORD, costs, link, site  # noqa: F401 - fixtures

from srstudio.products.greens import Green, GreensBook
from srstudio.products.greens_catalog import CATALOG
from srstudio.products.greens_list import MOST, Asked, ListReader, expand, match, parse
from srstudio.products.live import LiveShelf
from srstudio.products.match import Memory
from srstudio.products.shelf import ShelfBook

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
GREENS = [Green(code, name, unit, Decimal(5), None) for code, (name, unit) in CATALOG.items()]
NAMES = {code: name for code, (name, _unit) in CATALOG.items()}
MESSAGE = """[16:20, 30/12/2026] Hortifruti João: Bom dia, faltando plaquinha:
*Banana prata* 2
- tomate maduro
limões
2x mamão formosa
Batata inglesa (3)
abobra cabotia 5,99
Obrigado"""


def read(text: str) -> list[tuple[str, int]]:
    return [(item.text, item.amount) for item in parse(text)[0]]


def name_of(text: str) -> str:
    return NAMES.get(match(text, GREENS)[0], "")


# ---- O texto ----------------------------------------------------------------------
def test_a_whatsapp_message_becomes_products_and_amounts():
    asked, skipped = parse(MESSAGE)
    assert [(item.text, item.amount) for item in asked] == [("Banana prata", 2), ("tomate maduro", 1), ("limões", 1), ("mamão formosa", 2), ("Batata inglesa", 3), ("abobra cabotia", 1)]
    assert skipped == ["Obrigado"] and [name_of(item.text) for item in asked] == ["BANANA PRATA", "TOMATE MADURO", "LIMÃO", "MAMÃO FORMOSA", "BATATA INGLESA", "ABÓBORA CABOTIÁ"]


@pytest.mark.parametrize(("text", "wanted"), [
    ("1 banana\n2 tomate\n3 cebola", [("banana", 1), ("tomate", 1), ("cebola", 1)]),  # a ordem da lista não é quantidade
    ("1) banana 2\n2) tomate", [("banana", 2), ("tomate", 1)]), ("2 banana\n1 tomate", [("banana", 2), ("tomate", 1)]),
    ("couve, alface e rúcula", [("couve", 1), ("alface", 1), ("rúcula", 1)]), ("chuchu e cenoura bandeja", [("chuchu e cenoura bandeja", 1)]),
    ("repolho roxo e verde", [("repolho roxo", 1), ("repolho verde", 1)]), ("duas melancias", [("melancias", 2)]), ("plaquinha de quiabo", [("quiabo", 1)]),
    ("banana 2 placas\npera x3", [("banana", 2), ("pera", 3)]), ("uva vitória 500g", [("uva vitória 500g", 1)]), ("banana 99", [("banana", MOST)]),
    ("30/12/2026 16:20 - Maria: kiwi\nVerduras faltando: pera, uva\nJoão: figo", [("kiwi", 1), ("pera", 1), ("uva", 1), ("figo", 1)]), ("1368\n86", [("1368", 1), ("86", 1)]),
    ("", []), ("bom dia\nsegue a lista", [])])
def test_each_way_of_writing(text, wanted):
    assert read(text) == wanted


# ---- O produto ------------------------------------------------------------------------
@pytest.mark.parametrize(("text", "name"), [("cebola", "CEBOLA"), ("cheiro verde", "CHEIRO-VERDE"), ("beringela", "BERINJELA"), ("pinha", "PINHA"), ("pinhao", "PINHÃO"), ("cebolinha", "CEBOLINHA PICADA"),
                                              ("morango", "MORANGO BANDEJA"), ("abóbora", "ABÓBORA CABOTIÁ"), ("manga", "MANGA"), ("vagem bdj 200g", "VAGEM BANDEJA 200G"), ("maçã verde", "MAÇÃ VERDE")])
def test_the_sure_ones_enter_alone(text, name):
    assert name_of(text) == name


@pytest.mark.parametrize(("text", "least"), [("tomate", 4), ("maçã", 4), ("melão", 4), ("alho", 3)])
def test_the_doubtful_ones_wait_for_the_person(text, least):
    chosen, options = match(text, GREENS)
    assert chosen == "" and len(options) >= least


@pytest.fixture
def reader(link, costs, tmp_path):  # noqa: F811
    return ListReader(GreensBook(tmp_path / "verduras.json"), ShelfBook(costs), LiveShelf(link, costs), Memory(tmp_path / "lista.json"))


def test_the_price_is_the_one_of_now(reader, site):  # noqa: F811
    reader.refresh()
    site.store["900130"] = ("1368", "V BANANA PRATA", 6.49, 3)
    reader.refresh()
    [row] = reader.read(parse("banana prata")[0])
    assert reader.known[row.code].price == Decimal("6.49")


def test_choice_is_remembered_and_repeated_lines_join(reader):
    reader.refresh()
    [row] = reader.read(parse("tomate")[0])
    assert row.code == "" and "15035" in row.options
    reader.learn("tomate", "15035")
    rows = reader.read(parse("Tomates 2\nbanana prata\ntomate maduro 3\nbanana prata")[0])
    assert [(row.code, row.amount) for row in rows] == [("15035", 3), ("900130", 1)]


def test_reading_again_keeps_choices_and_amounts(reader):
    reader.refresh()
    before = reader.read(parse("tomate\nbanana prata")[0])
    before[0].code, before[0].amount, before[1].amount = "15035", 4, 2
    again = reader.read(parse("tomate\nbanana prata 5\nlimão")[0], before)
    assert [(row.code, row.amount) for row in again] == [("15035", 4), ("900130", 5), ("900190", 1)]


def test_out_of_the_produce_list_looks_in_the_whole_store(reader):
    reader.refresh()
    by_name, by_code = reader.read(parse("cambuci\n7890000000031")[0])
    assert by_name.code == "" and by_name.options == ["555"]  # nome de fora da lista: a pessoa confirma
    assert by_code.code == "777" and reader.known["777"].price == Decimal("18.90")


def test_sheets_join_the_same_product_first():
    one, two, three = GREENS[:3]
    assert expand([(one, 3), (two, 2), (three, 1)]) == [(one, one, 1), (two, two, 1), (one, three, 1)]
    assert expand([(one, 4), (two, 0)]) == [(one, one, 2)] and expand([(one, 1)]) == [(one, one, 1)] and expand([]) == []


# ---- A tela -------------------------------------------------------------------------------
@pytest.fixture
def view(link, costs, tmp_path):  # noqa: F811
    import tkinter as tk

    from srstudio.app.greens_view import GreensView
    root, desk = tk.Tk(), {"side": "list"}
    root.geometry("1200x760")
    made = GreensView(root, tmp_path, ShelfBook(costs), desk=desk, live=LiveShelf(link, costs))
    made.desk = desk
    root.update()
    yield made
    root.destroy()


def paste(view, text: str) -> None:
    view.clipboard_clear()
    view.clipboard_append(text)
    view.picker.paste()
    _until(view, lambda: not view.picker.busy)
    view._show_preview()


@needs_screen
def test_paste_choose_the_amounts_and_print(view, monkeypatch):
    from srstudio.app import greens_view
    page = view.picker
    assert page.writing and not view.sheets
    paste(view, "banana prata 2\ntomate\nlimão")
    assert not page.writing and [page.tree.set(key, "name") for key in page.tree.get_children()] == ["BANANA PRATA", "Escolher...", "LIMÃO"] and "tomate" in page.note.cget("text")
    assert page.tree.set("0", "price") == "R$ 5,89 kg" and [(sheet.name, sheet.copies, sheet.repeat) for sheet in view.sheets] == [("BANANA PRATA", 1, True), ("LIMÃO", 1, True)]
    page.choose("1")
    window = next(child for child in page.winfo_children() if child.winfo_class() == "Toplevel")
    window._toggle("15035")
    _until(view, lambda: page.rows[1].code == "15035")
    page.add("1", 1)
    page.set_amount("2", 3)
    view._show_preview()
    assert [(sheet.name, sheet.below_name, sheet.copies) for sheet in view.sheets] == [("BANANA PRATA", "", 1), ("TOMATE MADURO", "", 1), ("LIMÃO", "", 1), ("LIMÃO", "", 1)]
    asked = []
    monkeypatch.setattr(greens_view.messagebox, "askyesno", lambda *args, **_more: asked.append(args) or True)
    batch = view.batch()
    assert page.units_right(batch)
    view._out(batch)
    view._show_preview()
    assert not view.sheets and page.tree.set("0", "amount") == "Saiu" and "3 produtos" in page.note.cget("text")
    page.add("0", 1)
    view._show_preview()
    assert len(view.sheets) == 1
    page.set_all(2)
    view._show_preview()
    assert sum(sheet.copies for sheet in view.sheets) == 3


@needs_screen
def test_a_long_list_stays_where_it_was_when_the_amount_changes(view):
    paste(view, "\n".join(name for name, _unit in list(CATALOG.values())[:60]))
    page = view.picker
    page.update()
    page.tree.yview_moveto(.5)
    before = page.tree.yview()[0]
    page.add("40", 1)
    page.update()
    assert before > .3 and page.tree.yview()[0] == pytest.approx(before, abs=.02) and page.rows[40].amount == 2


@needs_screen
def test_going_to_another_page_keeps_the_list(view):
    paste(view, "banana prata 2\nlimão")
    view.switch("greens")
    assert not hasattr(view.picker, "rows")
    view.switch("list")
    assert [(row.code, row.amount) for row in view.picker.rows] == [("900130", 2), ("900190", 1)] and not view.picker.writing
    view.picker.another()
    assert view.picker.writing and not view.picker.rows and view.desk["list"]["text"] == ""


@needs_screen
def test_what_waits_for_a_choice_is_said_before_printing(view, monkeypatch):
    from srstudio.app import greens_list_view
    paste(view, "tomate\nlimão")
    said = []
    monkeypatch.setattr(greens_list_view.messagebox, "askyesno", lambda _title, text, **_more: said.append(text) or False)
    assert not view.picker.units_right(view.batch()) and "tomate" in said[0]


@needs_screen
def test_without_the_ciss_the_last_prices_come_with_a_warning(view, site):  # noqa: F811
    paste(view, "banana prata")
    site.mode = "500"
    view.picker.read()
    _until(view, lambda: not view.picker.busy)
    assert view.picker.rows[0].code == "900130" and "podem ter mudado" in view.picker.note.cget("text")


@needs_screen
def test_empty_clipboard_and_a_text_without_products(view):
    view.clipboard_clear()
    view.picker.paste()
    assert "Não há texto copiado" in view.picker.paste_note.cget("text")
    paste(view, "bom dia")
    assert view.picker.writing and "Não achei nenhuma verdura" in view.picker.paste_note.cget("text")


def test_amount_dataclass_starts_with_one():
    assert Asked("x").amount == 1 and PASSWORD
