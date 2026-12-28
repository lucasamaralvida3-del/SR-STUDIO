"""Beta 1.50: a lista de verduras da loja, com o "V" e a seção do relatório 208 de verdade (preços inventados)."""
from __future__ import annotations

import os
import sqlite3
from contextlib import closing
from decimal import Decimal

import pytest

from srstudio.posters import halves, live_preview, manual
from srstudio.posters.legacy_bridge import LegacyPosterBridge
from srstudio.products import greens
from srstudio.products.costs import CostBook, parse_pages
from srstudio.products.greens import GreensBook
from srstudio.products.greens_catalog import _EACH, _KG, CATALOG, DOUBT
from srstudio.products.shelf import ShelfBook

HEAD = "2 Supermercado Rodrigues Loja 2\n208-Listagem de Preço Varejo/Atacado com Custo\n28/12/2026 17:38:21\n"
# O texto como sai do PDF do CISS: o nome do subgrupo vem grudado antes de "Seção:".
PAGES = [HEAD + """Z FRUTAS KGSeção: 84 Z SMT HORTIFRUTI Grupo: 223 Z FRUTASSubgrupo: 1088
900109 V ABACAXI Ativo 1,00 6,00 ,00
900130 V BANANA PRATA Ativo 1,00 5,00 ,00
999001 V CAMBUCI KG Ativo 1,00 9,00 ,00
""", HEAD + """Z FRUTAS EMBALADASSeção: 84 Z SMT HORTIFRUTI Grupo: 223 Z FRUTASSubgrupo: 1089
900151 V CAJU BJ Ativo 1,00 14,00 ,00
999002 V FIGO ROXO BDJ Ativo 1,00 12,00 ,00
76949 TRATOR DE AGRICULTURA NEW HOLLAND T8 USAUL Ativo 1,00 99,00 ,00
Z VERDURAS COMUNSSeção: 84 Z SMT HORTIFRUTI Grupo: 225 Z VERDURASSubgrupo: 1093
900112 V ALFACE Ativo 1,00 4,00 ,00
21334 V FRUT KIWI Ativo 1,00 38,00 ,00
21693 V FRUTA PICADA Ativo 1,00 28,00 ,00
21825 V UVA PICADA COPO Ativo 1,00 24,00 ,00
999010 V FRUT ACEROLA Ativo 1,00 18,00 ,00
70747 V TAMARAS SECAS C/ CAROCO 200G Ativo 1,00 21,00 ,00
82513 V BETERRABA BDJ Ativo ,00 ,00 ,00
Z OLEAGINOSOS CASTANHASeção: 84 Z SMT HORTIFRUTI Grupo: 226 Z EMPORIOSubgrupo: 1099
16492 V CASTANHA CAJU SR Ativo 1,00 118,00 ,00
Z PRATOS PRONTOSSeção: 86 Z SMT ROTISSERIA Grupo: 230 Z PADARIASubgrupo: 1300
901433 V MANDIOCA COZIDA SR Ativo 1,00 14,00 ,00
GERALSeção: 1 GERAL Grupo: 1 GERALSubgrupo: 1
16499 V CARAMBOLA Ativo 1,00 12,00 ,00
74008 V GRAO DE BICO EXTRA SR 1KG Ativo 1,00 23,00 ,00
88001 TOMATE SECO E ALFACE SANDUICHE Ativo 1,00 9,00 ,00
"""]


@pytest.fixture(autouse=True)
def _no_office(monkeypatch):
    monkeypatch.setattr(LegacyPosterBridge, "windows_available", staticmethod(lambda: False))


@pytest.fixture
def shelves(tmp_path) -> ShelfBook:
    book = CostBook(tmp_path / "products.sqlite3")
    book.apply(parse_pages(PAGES))
    return ShelfBook(book)


def test_the_section_follows_each_product_across_pages(shelves):
    found = {item.code: item.section for item in shelves.rows()}
    assert found["900109"] == "Z SMT HORTIFRUTI / Z FRUTAS" and found["900112"] == "Z SMT HORTIFRUTI / Z VERDURAS"
    assert found["16492"].endswith("Z EMPORIO") and found["16499"] == "GERAL / GERAL"


def test_the_store_list_gives_the_name_and_the_unit(tmp_path, shelves):
    rows = {item.code: item for item in GreensBook(tmp_path / "verduras.json").rows(shelves)}
    assert set(rows) == {"900109", "900130", "999001", "900151", "999002", "900112", "16499"}
    assert {code: (item.name, item.unit, item.doubt) for code, item in rows.items()} == {
        "900109": ("ABACAXI", "UN", False), "900130": ("BANANA PRATA", "KG", False), "900112": ("ALFACE", "UN", False),
        "900151": ("CAJU BANDEJA", "UN", True), "16499": ("CARAMBOLA", "KG", False),
        "999001": ("CAMBUCI", "KG", True), "999002": ("FIGO ROXO BANDEJA", "UN", True)}  # produto novo entra sozinho, com a unidade a conferir


def test_what_was_left_out_is_found_with_the_store_mark_first(tmp_path, shelves):
    assert [item.code for item in GreensBook(tmp_path / "verduras.json").others(shelves, "castanha")] == ["16492"]
    assert [item.name for item in GreensBook(tmp_path / "verduras.json").others(shelves, "alface")] == ["TOMATE SECO E ALFACE SANDUICHE"]


def test_cut_fruit_stays_out_but_can_be_put_back(tmp_path, shelves):
    """Beta 1.51: a loja não usa cartaz para fruta picada ("V FRUT ...")."""
    book = GreensBook(tmp_path / "verduras.json")
    assert not {"21334", "21693", "21825", "999010"} & {item.code for item in book.rows(shelves)}
    assert "21334" in {item.code for item in book.others(shelves, "kiwi")}
    book.pick("21334", True)
    assert "21334" in {item.code for item in book.rows(shelves)}


def test_the_list_has_no_repeated_code_and_only_known_units():
    lines = [line.split(" ", 1) for line in (_KG + _EACH).strip().splitlines() if line]
    assert len(lines) == len(CATALOG) == len({code for code, _name in lines}) and set(CATALOG) >= DOUBT
    for code, (name, unit) in CATALOG.items():
        assert code.isdigit() and unit in manual.UNITS and name == name.strip().upper()
        assert not greens.has_mark(name) and " BDJ" not in name and not name.endswith((" KG", " UN"))


def test_the_correction_of_the_person_wins(tmp_path, shelves):
    book = GreensBook(tmp_path / "verduras.json")
    book.rename("900151", "CAJU", "KG")
    book.pick("900112", False)
    rows = {item.code: item for item in GreensBook(tmp_path / "verduras.json").rows(shelves)}
    assert (rows["900151"].name, rows["900151"].unit, rows["900151"].doubt) == ("CAJU", "KG", False) and "900112" not in rows


def test_the_report_imported_before_the_update_still_works(tmp_path):
    path = tmp_path / "products.sqlite3"
    with closing(sqlite3.connect(path)) as con, con:  # o banco como a 1.49 deixou, sem a seção
        con.executescript("""CREATE TABLE costs(code TEXT PRIMARY KEY, name TEXT NOT NULL, cost TEXT NOT NULL, retail TEXT NOT NULL, wholesale TEXT NOT NULL,
            active INTEGER NOT NULL, report_at TEXT NOT NULL);
            INSERT INTO costs VALUES('900109','V ABACAXI','1','6.00','0',1,'2026-12-28T17:38:21'),
            ('999003','V PEPINO CAIPIRA KG','1','7.00','0',1,'2026-12-28T17:38:21'), ('5','TOMATE X','1','7.00','0',1,'2026-12-28T17:38:21');""")
    names = [item.name for item in GreensBook(tmp_path / "verduras.json").rows(ShelfBook(CostBook(path)))]
    assert names == ["ABACAXI", "PEPINO CAIPIRA"]


@pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
def test_the_first_report_marks_nothing_and_a_doubtful_unit_asks_once(tmp_path, shelves, monkeypatch):
    import tkinter as tk

    from srstudio.app import greens_view
    asked, answer = [], {"ok": False}
    monkeypatch.setattr(greens_view.messagebox, "askyesno", lambda _title, text, **_k: asked.append(text) or answer["ok"])
    root = tk.Tk()
    try:
        root.geometry("1200x760")
        view = greens_view.GreensView(root, tmp_path, shelves)
        sent = []
        monkeypatch.setattr(view, "save_batch", sent.append)
        root.update()
        picker = view.picker
        assert picker.mode == "all" and not picker.marks and len(picker.tree.get_children()) == 7
        assert picker.tree.item("900151", "values")[2] == "CADA  ?" and picker.tree.item("900112", "values")[2] == "CADA"
        picker._toggle("900112")
        view.save()
        assert len(sent) == 1 and not asked
        picker._toggle("900151")
        view.save()
        assert len(sent) == 1 and "CAJU BANDEJA: CADA" in asked[0] and "ALFACE" not in asked[0]  # disse que não: nada sai
        answer["ok"] = True
        view.save()
        view.save()
        assert len(sent) == 3 and len(asked) == 2 and picker.marks == {"900112", "900151"}
        assert GreensBook(tmp_path / "verduras.json").units == {"900151": "UN"}
        picker.printed(sent[-1])
        assert GreensBook(tmp_path / "verduras.json").printed == {"900112": str(Decimal("4.00")), "900151": str(Decimal("14.00"))}
        assert not picker.marks and not any(item.changed for item in picker.greens)  # o resto da loja não vira "mudou de preço"
        later = [page.replace("28/12/2026", "29/12/2026").replace("V BANANA PRATA Ativo 1,00 5,00", "V BANANA PRATA Ativo 1,00 5,50") for page in PAGES]
        CostBook(tmp_path / "products.sqlite3").apply(parse_pages([*later, HEAD + "GERALSeção: 1 GERAL Grupo: 1 GERALSubgrupo: 1\n999009 V CAQUI RAMA FORTE Ativo 1,00 8,00 ,00\n"]))
        view.destroy()
        again = greens_view.GreensView(root, tmp_path, ShelfBook(CostBook(tmp_path / "products.sqlite3")))
        root.update()
        assert [item.name for item in again.picker.chosen()] == ["BANANA PRATA", "CAQUI RAMA FORTE"]  # só o que mudou e o que é novo
    finally:
        root.destroy()


# ---- A mesma letra do arquivo original -------------------------------------------------
@pytest.fixture
def no_font(tmp_path, monkeypatch):
    for name in ("WINDIR", "LOCALAPPDATA", "ProgramFiles", "ProgramW6432", "ProgramFiles(x86)"):
        monkeypatch.setenv(name, str(tmp_path / "vazio" / name.strip(")").replace("(", "")))
    monkeypatch.setattr(live_preview, "_found_font", [])
    return tmp_path / "vazio"


def test_the_model_and_the_script_use_the_letter_of_the_store_file():
    import re
    import zipfile
    with zipfile.ZipFile(halves.model()) as pack:
        slide = pack.read("ppt/slides/slide1.xml").decode("utf-8")
    words = [shape for shape in re.findall(r"<p:sp>.*?</p:sp>", slide, re.S) if 'name="SR_' in shape]
    assert len(words) == 8 and all(re.findall(r'<a:latin typeface="([^"]+)"', shape) == ["Algerian"] for shape in words)
    script = (halves.model().parent / "MeioAMeio.ps1").read_text(encoding="utf-8-sig")
    assert '$Letter = "Algerian"' in script and script.index("TextRange.Text = $text") < script.index("Font.Name = $Letter")


@pytest.mark.parametrize("place", ["ProgramFiles/Microsoft Office/root/VFS/Fonts/private/ALGER.TTF", "LOCALAPPDATA/Microsoft/FontCache/4/CloudFonts/Algerian/27405331.ttf",
                                   "WINDIR/Fonts/ALGER.TTF"])
def test_finds_the_letter_where_office_keeps_it_even_if_it_arrives_later(no_font, place):
    assert live_preview.poster_font() is None
    file = no_font / place
    file.parent.mkdir(parents=True)
    file.write_bytes(b"fonte")
    assert live_preview.poster_font() == file


def test_without_the_letter_it_asks_before_using_the_paper(no_font, monkeypatch):
    from srstudio.app import greens_view
    asked = []
    monkeypatch.setattr(greens_view.messagebox, "askyesno", lambda _title, text, **_k: asked.append(text) or False)
    half, sale = manual.ManualPoster("half", "VAGEM", price="1,00", repeat=True), manual.ManualPoster("sale", "CAFÉ", price="1,00")
    assert greens_view.font_right(None, [half]) and not asked  # sem PowerPoint, o aviso é o do desenho do SR Studio
    monkeypatch.setattr(LegacyPosterBridge, "windows_available", staticmethod(lambda: True))
    assert greens_view.font_right(None, [sale]) and not asked
    assert not greens_view.font_right(None, [half]) and "Algerian" in asked[0]
