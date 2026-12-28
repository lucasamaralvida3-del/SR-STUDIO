"""Beta 1.48: cartazes "Meio a meio" de verduras, pelo relatório 208 e pelo Cartaz manual."""
from __future__ import annotations

import os
import re
from decimal import Decimal
from pathlib import Path

import pytest

from srstudio.core.office import PdfReader
from srstudio.posters import halves, live_preview, manual
from srstudio.posters.legacy_bridge import LegacyPosterBridge
from srstudio.posters.manual import ManualBook, ManualPoster
from srstudio.products import greens
from srstudio.products.costs import Cost, CostBook, CostReport
from srstudio.products.shelf import ShelfBook

SRC = Path(__file__).resolve().parents[1] / "src" / "srstudio"
SHELF = {"101": ("VAGEM KG", "12,90"), "102": ("JILO KG", "8,99"), "103": ("PIMENTAO VERDE KG", "7,98"), "108": ("ALFACE CRESPA", "2,99"),
         "200": ("BATATA PALHA YOKI 105G", "9,99"), "201": ("ARROZ TIO JOAO 5KG", "29,90"), "202": ("OVO BRANCO C/30", "19,90")}
needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


def _report(when: str, **changed: str) -> CostReport:
    price = {code: changed.get(f"c{code}", value) for code, (_name, value) in SHELF.items()}
    return CostReport([Cost(code, name, Decimal("1.23"), Decimal(price[code].replace(",", ".")), Decimal("0")) for code, (name, _value) in SHELF.items()], when)


@pytest.fixture
def costs(tmp_path) -> CostBook:
    book = CostBook(tmp_path / "products.sqlite3")
    book.apply(_report("2026-12-21T08:00:00"))
    return book


@pytest.fixture(autouse=True)
def _no_office(monkeypatch):
    monkeypatch.setattr(LegacyPosterBridge, "windows_available", staticmethod(lambda: False))


# ---- Quem é verdura ------------------------------------------------------------
@pytest.mark.parametrize("name", ["VAGEM KG", "JILÓ", "TOMATE LONGA VIDA KG", "BATATA INGLESA", "MELANCIA SEM SEMENTE KG", "CHEIRO VERDE MC", "ALHO KG",
                                  "TOMATE GRAPE 180G", "MAÇÃ GALA KG", "BANANA PRATA", "PIMENTÃO VERDE", "ABÓBORA CABOTIÁ"])
def test_recognizes_produce_by_the_name(name):
    assert greens.is_green(name)


@pytest.mark.parametrize("name", ["BATATA PALHA YOKI 105G", "EXTRATO DE TOMATE 340G", "MOLHO TOMATE 300G", "MAÇÃ DO PEITO KG", "ALHO EM PO 50G", "SUCO UVA 1L",
                                  "MANGA LONGA", "AMEIXA SECA 200G", "LIMA DE UNHA", "MILHO PIPOCA 500G", "COCO RALADO 100G", "ARROZ 5KG", "SABONETE UVA", ""])
def test_leaves_the_rest_of_the_store_out(name):
    assert not greens.is_green(name)


def test_the_unit_leaves_the_name():
    assert greens.split_name("ABOBORA CABOTIA KG") == ("ABOBORA CABOTIA", "KG")
    assert greens.split_name("VAGEM") == ("VAGEM", "KG")
    assert greens.split_name("ALFACE CRESPA")[1] == greens.split_name("OVO BRANCO C/30")[1] == "UN"


# ---- O que mudou de preço --------------------------------------------------------
def test_only_what_changed_needs_a_poster_and_the_printed_one_rests(tmp_path, costs):
    book = greens.GreensBook(tmp_path / "verduras.json")
    assert [item.name for item in book.rows(ShelfBook(costs))] == ["ALFACE CRESPA", "JILO", "PIMENTAO VERDE", "VAGEM"]
    assert not any(item.changed for item in book.rows(ShelfBook(costs)))  # primeiro relatório: não há com o que comparar (1.50)
    book.mark_printed((item.code, item.price) for item in book.rows(ShelfBook(costs)))
    assert not any(item.changed for item in book.rows(ShelfBook(costs)))
    costs.apply(_report("2026-12-28T08:00:00", c101="14,78"))
    changed = [item for item in greens.GreensBook(tmp_path / "verduras.json").rows(ShelfBook(costs)) if item.changed]
    assert [(item.name, item.price, item.before) for item in changed] == [("VAGEM", Decimal("14.78"), Decimal("12.90"))]


def test_without_a_printed_poster_the_report_before_is_the_base(tmp_path, costs):
    costs.apply(_report("2026-12-28T08:00:00", c102="7,99"))
    rows = {item.name: item for item in greens.GreensBook(tmp_path / "verduras.json").rows(ShelfBook(costs))}
    assert rows["JILO"].changed and rows["JILO"].before == Decimal("8.99")
    assert not rows["VAGEM"].changed


def test_corrections_stay_by_code(tmp_path, costs):
    book = greens.GreensBook(tmp_path / "verduras.json")
    book.rename("103", "PIMENTÃO", "À LATA")
    book.pick("108", False)
    assert [item.code for item in book.others(ShelfBook(costs), "ovo")] == ["202"]
    book.pick("202", True)
    rows = {item.code: item for item in greens.GreensBook(tmp_path / "verduras.json").rows(ShelfBook(costs))}
    assert (rows["103"].name, rows["103"].unit) == ("PIMENTÃO", "À LATA")
    assert "108" not in rows and "202" in rows
    (tmp_path / "verduras.json").write_text("quebrado", encoding="utf-8")
    assert len(greens.GreensBook(tmp_path / "verduras.json").rows(ShelfBook(costs))) == 4


def test_the_cost_never_reaches_the_produce_tab(costs):
    shelves = ShelfBook(costs)
    assert set(type(shelves.rows()[0]).__slots__) == {"code", "name", "retail", "before", "report_at", "section"}
    assert {name for name in dir(shelves) if not name.startswith("_")} == {"read", "report_at", "rows"}
    for name in ("app/greens_view.py", "app/manual_poster_view.py", "products/greens.py"):
        text = (SRC / name).read_text(encoding="utf-8")
        assert "CostBook" not in text and not re.search(r"\.cost\b|\.losses\(", text), name


# ---- As folhas --------------------------------------------------------------------
def test_two_products_for_each_sheet_and_the_last_alone_fills_both():
    one, two, three = (halves.Half(name, "1,00") for name in "ABC")
    assert halves.pairs([one, two, three]) == [(one, two), (three, three)]
    assert halves.pairs([one, two], repeat=True) == [(one, one), (two, two)]
    assert halves.pairs([]) == []


def test_the_model_has_the_boxes_that_the_script_fills():
    boxes = {piece.name for piece in live_preview.read_slide(halves.model()).pieces}
    script = (halves.model().parent / "MeioAMeio.ps1").read_text(encoding="utf-8-sig")
    texts = halves.texts((halves.Half("VAGEM", "14,78"), halves.Half("JILÓ", "8,99", "UN")))
    assert set(texts) <= boxes and set(re.findall(r'"(SR_\w+)"', script)) == set(texts)
    assert {f"$job.{key.removeprefix('SR_').lower()}" for key in texts} <= set(re.findall(r"\$job\.\w+", script))
    assert texts["SR_CIMA_PRECO"] == ("14,78",) and texts["SR_BAIXO_UNIDADE"] == ("CADA",)
    assert "assets/poster_templates/half/*" in (SRC.parents[1] / "pyproject.toml").read_text(encoding="utf-8")


def test_the_manual_model_asks_for_both_halves_or_repeats(tmp_path):
    poster = ManualPoster("half", "VAGEM", price="14,78", unit="KG")
    assert set(manual.problems(poster)) == {"below_name", "below_price"}
    poster.repeat = True
    assert not manual.problems(poster) and manual.name_of(poster) == "VAGEM"
    two = ManualPoster("half", "VAGEM", price="14,78", unit="KG", below_name="JILÓ", below_price="8,99", copies=2)
    assert not manual.problems(two) and manual.name_of(two) == "VAGEM e JILÓ"
    sale = ManualPoster("sale", "CAFÉ", price="9,99")
    warnings = manual.make_pdf([sale, poster, two], tmp_path / "saida.pdf")
    pages = PdfReader(str(tmp_path / "saida.pdf")).pages
    assert len(pages) == 4 and len(warnings) == 1
    assert float(pages[1].mediabox.width) == pytest.approx(540, abs=3)  # a folha da loja: 190,5 x 275 mm
    book = ManualBook(tmp_path / "ultimos.json")
    book.remember([poster, two])
    assert [manual.name_of(item) for item in ManualBook(tmp_path / "ultimos.json").items] == ["VAGEM e JILÓ", "VAGEM"]


def test_an_office_failure_still_gives_the_sheets(tmp_path, monkeypatch):
    monkeypatch.setattr(LegacyPosterBridge, "windows_available", staticmethod(lambda: True))
    asked = []

    def fail(script, arguments, *, seconds):
        asked.append((script.name, seconds))
        raise RuntimeError("PowerPoint ocupado")
    monkeypatch.setattr(LegacyPosterBridge, "_run_script", staticmethod(fail))
    half = halves.Half("VAGEM", "14,78")
    assert halves.make_pdf([(half, half)] * 3, tmp_path / "folhas.pdf") == "PowerPoint ocupado"
    assert len(PdfReader(str(tmp_path / "folhas.pdf")).pages) == 3 and len(asked) == 1  # uma sessão para o lote


# ---- Telas ----------------------------------------------------------------------------
def test_the_tab_is_in_the_menu_next_to_the_other_posters():
    from srstudio.app import shell_look
    from srstudio.app.brand import brand_dir
    from srstudio.app.design import NAV_SECTIONS, PAGE_META
    from srstudio.app.look import AREAS
    from srstudio.app.settings_view import START_PAGES
    from srstudio.app.turbo_posters import PAGE_PERMISSIONS
    assert "Verduras" in dict(NAV_SECTIONS)["CRIAR"] and "Verduras" in PAGE_META and "Verduras" in AREAS and "Verduras" in START_PAGES
    assert PAGE_PERMISSIONS["Verduras"] == "posters" and shell_look.subtitle_of("Verduras")
    assert (brand_dir() / "icones" / f"{shell_look.ICONS['Verduras']}.png").is_file()
    professional = (SRC / "app" / "professional.py").read_text(encoding="utf-8")
    assert professional.count("<Alt-Key-4>") == 1 and "Alt+4 Verduras" in professional


@needs_screen
def test_the_tab_marks_what_changed_and_unmarks_after_the_print(tmp_path, costs):
    import tkinter as tk

    from srstudio.app.greens_view import GreensView
    greens.GreensBook(tmp_path / "verduras.json").mark_printed([("102", Decimal("8.99")), ("103", Decimal("7.98"))])
    costs.apply(_report("2026-12-28T08:00:00", c101="14,78", c103="6,98", c108="3,49"))
    root, desk = tk.Tk(), {}
    try:
        root.geometry("1200x760")
        view = GreensView(root, tmp_path, ShelfBook(costs), desk=desk)
        root.update()
        picker = view.picker
        assert picker.marks == {"101", "103", "108"} and [manual.name_of(item) for item in view.batch()] == ["ALFACE CRESPA e PIMENTAO VERDE", "VAGEM"]
        picker._toggle("108")
        assert [manual.name_of(item) for item in view.batch()] == ["PIMENTAO VERDE e VAGEM"]
        picker.repeat.set(True)
        picker.copies.set("3")
        assert [(item.name, item.repeat, item.copies) for item in view.batch()] == [("PIMENTAO VERDE", True, 3), ("VAGEM", True, 3)]
        view._out(view.batch())
        assert not picker.marks and [item.code for item in picker.greens if item.changed] == ["108"]
        picker.choose_mode("others")
        picker.search.set("ovo")
        picker.include("202")
        assert "202" in picker.marks and picker.mode == "all"
        picker.tree.selection_set("202")
        picker.edit()
        picker.edit_vars["price"].set("18,00")
        picker.edit_vars["name"].set("OVOS")
        picker.keep()
        assert [(item.name, item.price) for item in picker.chosen()] == [("OVOS", Decimal("18.00"))]
        view.destroy()
        again = GreensView(root, tmp_path, ShelfBook(costs), desk=desk)  # ir a outra aba e voltar não perde o que foi marcado
        root.update()
        assert again.picker.marks == {"202"} and again.picker.chosen()[0].price == Decimal("18.00")
    finally:
        root.destroy()


@needs_screen
def test_the_manual_tab_lists_the_produce_only_in_its_model(tmp_path, costs):
    import tkinter as tk

    from srstudio.app.manual_poster_view import ManualPosterView
    from srstudio.core.models import StudioProject
    root = tk.Tk()
    try:
        root.geometry("1200x900")
        view = ManualPosterView(root, StudioProject(), tmp_path, shelves=ShelfBook(costs))
        root.update()
        assert view.picker is None and view.vars["unit"].get() == "UN"
        view.choose("half")
        root.update()
        assert view.picker.winfo_ismapped() and not view.tree.winfo_ismapped() and view.vars["unit"].get() == "KG"
        assert not view.picker.marks and not view.batch()  # aqui quem escolhe é a pessoa
        view.picker.choose_mode("all")
        for code in ("101", "102", "103"):
            view.picker._toggle(code)
        assert [manual.name_of(item) for item in view._ready()] == ["JILO e PIMENTAO VERDE", "VAGEM"]
        view.picker.tree.selection_set("101")
        view.picker._place(True)
        view.picker.tree.selection_set("108")
        view.picker._place(False)
        now = view.current()
        assert (now.name, now.code, now.price, now.below_name, now.below_code, now.below_unit) == ("VAGEM", "101", "12,90", "ALFACE CRESPA", "108", "UN")
        assert [manual.name_of(item) for item in view._ready()] == ["VAGEM e ALFACE CRESPA", "JILO e PIMENTAO VERDE"]
        view.repeat_box.invoke()
        assert view.current().repeat and str(view.below[0].cget("state")) == "disabled"
        view.add()
        root.update()
        assert view.tree.winfo_ismapped() and view.current().model == "half" and view.current().unit == "KG"
        batch = view._ready()
        view._made(batch)
        view._out(batch)
        assert [manual.name_of(item) for item in view.book.items] == ["VAGEM"]  # as da lista não enchem os "últimos cartazes"
        assert not view.picker.marks and greens.GreensBook(tmp_path / "verduras.json").printed == {"101": "12.90", "102": "8.99", "103": "7.98"}
        view.choose("one")
        root.update()
        assert not view.picker.winfo_ismapped() and view.tree.winfo_ismapped() and view.vars["unit"].get() == "UN"
    finally:
        root.destroy()
