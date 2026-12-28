"""Beta 1.26: planilhas guardadas para usar de novo e o custo do CISS só neste computador."""
from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from test_sheet_sections_beta88 import isolated_home  # noqa: F401

from srstudio import access
from srstudio.core.models import Product, StudioProject
from srstudio.diagnostics.day_panel import day_items
from srstudio.importers import shelf as shelf_module
from srstudio.importers.shelf import SheetShelf, describe
from srstudio.products import costs
from srstudio.products.costs import CostBook, parse_pages, read_report
from srstudio.products.database import ProductDatabase

ROOT = Path(__file__).resolve().parents[1]


def sheet(folder: Path, name: str, content: bytes) -> Path:
    path = folder / name
    path.write_bytes(content)
    return path


# ---- Estante ---------------------------------------------------------------------
def test_shelf_keeps_finds_and_does_not_repeat(tmp_path) -> None:
    shelf = SheetShelf(tmp_path / "estante")
    first = sheet(tmp_path, "OFERTA TERÇA.xlsx", b"terca")
    kept = shelf.keep(first, kind="promotion", titles=["TERÇA  VERDE!!", "TERÇA VERDE"], validity="22/12/2026", products=30)
    shelf.keep(sheet(tmp_path, "natal.xlsm", b"natal"), kind="flyer", titles=["OFERTAS DE NATAL"], validity="23/12/2026 A 24/12/2026", products=12)
    shelf.keep(sheet(tmp_path, "782.pdf", b"atacado"), kind="wholesale", titles=["Atacado"], products=300)
    assert kept.title == "TERÇA VERDE" and shelf.path(kept).read_bytes() == b"terca"
    first.unlink()  # a original sumiu: a guardada continua
    again = shelf.keep(sheet(tmp_path, "outro nome.xlsx", b"terca"), kind="flyer")
    assert again.id == kept.id and again.products == 30 and again.validity == "22/12/2026" and again.name == "OFERTA TERÇA.xlsx"
    assert [row.title for row in shelf.list()][-1] == "TERÇA VERDE" and len(shelf.list()) == 3
    assert [row.title for row in shelf.list("terca")] == ["TERÇA VERDE"]
    assert {row.title for row in shelf.list("dezembro 2026")} >= {"TERÇA VERDE", "OFERTAS DE NATAL"}
    assert [row.title for row in shelf.list("", "wholesale")] == ["Atacado"]
    assert shelf.keep(tmp_path / "não existe.xlsx", kind="flyer") is None and shelf.keep(sheet(tmp_path, "a.pptx", b"x"), kind="flyer") is None
    shelf.remove(kept)
    assert len(shelf.list()) == 2 and not shelf.path(kept).exists()


def test_shelf_has_a_limit_and_survives_a_damaged_list(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(shelf_module, "MOST", 3)
    shelf = SheetShelf(tmp_path / "estante")
    for number in range(5):
        shelf.keep(sheet(tmp_path, f"{number}.xlsx", bytes([number])), kind="promotion", titles=[f"OFERTA {number}"])
    assert len(shelf.list()) == 3 and len([path for path in shelf.root.iterdir() if path.is_dir()]) == 3
    (shelf.root / "planilhas.json").write_text("{estragado", encoding="utf-8")
    assert shelf.list() == [] and shelf.keep(sheet(tmp_path, "nova.xlsx", b"nova"), kind="promotion") is not None and len(shelf.list()) == 1


def test_sheet_card_tells_the_whole_period() -> None:
    products = [Product(original_name="A", campaign="CARNES", validity="22/12/2026"), Product(original_name="B", campaign="LIMPEZA", validity="24/12/2026 A 26/12/2026"),
                Product(original_name="C", campaign="CARNES")]
    assert describe(products) == (["CARNES", "LIMPEZA"], "22/12/2026 A 26/12/2026")
    assert describe([]) == ([], "")


# ---- Custos ----------------------------------------------------------------------
PAGE = """CISSPoder 23/12/2026 07:15:02
208-LISTAGEM DE PREÇO VAREJO/ATACADO COM CUSTO
Informe a empresa = ( 1 )
Código Descrição Status Custo Rep. Varejo Atacado
1287 ABACAXI UNAtivo 6,10 9,64 ,00
40470 ABOBORA CABOTIA KG Ativo 2,50 5,63 5,10
99 PRODUTO VELHO Inativo ,00 1.299,90 1.199,90
007 CAFE PILAO 500G Ativo 14,20 18,90 17,50
Página 1 de 1"""


def test_report_208_is_read() -> None:
    report = parse_pages([PAGE, "1288 MAMAO KG Ativo 3,00 6,99 ,00"])
    rows = {row.code: row for row in report.rows}
    assert report.made_at == "2026-12-23T07:15:02" and set(rows) == {"1287", "40470", "99", "7", "1288"}
    assert rows["1287"].name == "ABACAXI UN" and rows["1287"].cost == Decimal("6.10") and rows["1287"].wholesale == 0
    assert rows["99"].retail == Decimal("1299.90") and not rows["99"].active
    with pytest.raises(ValueError, match="não é o relatório 208"):
        parse_pages(["782-Listagem de Produtos Atacarejo"])
    with pytest.raises(ValueError, match="Não reconheci"):
        parse_pages(["208-Listagem de Preço Varejo/Atacado com Custo"])


def test_report_208_comes_from_a_real_pdf(tmp_path) -> None:
    canvas = pytest.importorskip("reportlab.pdfgen.canvas")
    page = canvas.Canvas(str(tmp_path / "208.pdf"))
    for index, line in enumerate(PAGE.splitlines()):
        page.drawString(40, 800 - 18 * index, line)
    page.save()
    assert len(read_report(tmp_path / "208.pdf").rows) == 4
    (tmp_path / "x.pdf").write_bytes(b"nada")
    with pytest.raises(ValueError):
        read_report(tmp_path / "x.pdf")


@pytest.fixture
def book(tmp_path) -> CostBook:
    ProductDatabase(tmp_path / "products.sqlite3")
    made = CostBook(tmp_path / "products.sqlite3")
    assert made.apply(parse_pages([PAGE])) == (4, 0)
    return made


def test_costs_follow_the_code_and_tell_the_loss(book, tmp_path) -> None:
    cheap = Product(code="1287", original_name="ABACAXI", price="6,99", app_price="5,49")
    fine = Product(code="0007", original_name="CAFÉ PILÃO 500G", price="16,99")
    unknown = Product(code="5", original_name="ABACAXI UN", price="0,10")
    named = Product(original_name="ABÓBORA CABOTIÁ KG", price="3,99")
    wholesale = Product(code="40470", original_name="ABÓBORA", retail_price="5,63", wholesale_price="2,00", metadata={"poster_kind": "wholesale"})
    zero = Product(code="99", original_name="PRODUTO VELHO", price="0,50")
    assert [(loss.name, loss.price, loss.cost) for loss in book.losses([fine, cheap, unknown, named, wholesale, zero])] == [
        ("ABACAXI", Decimal("5.49"), Decimal("6.10")), ("ABÓBORA", Decimal("2.00"), Decimal("2.50"))]
    assert book.of(unknown) is None  # código diferente não se resolve pelo nome
    assert book.line(fine) == "Custo R$ 14,20 · varejo R$ 18,90 · nesta oferta sobra R$ 2,79 (16%)"
    assert "falta R$ 0,61" in book.line(cheap) and book.line(zero) == "" and "varejo" in book.line(named)
    assert len(CostBook(tmp_path / "products.sqlite3")) == 4


def test_new_report_updates_and_an_old_one_is_refused(book) -> None:
    newer = PAGE.replace("23/12/2026", "24/12/2026").replace("6,10 9,64", "6,50 9,64")
    assert book.apply(parse_pages([newer])) == (0, 1) and book.of(Product(code="1287", price="7")).cost == Decimal("6.50")
    assert book.apply(parse_pages([newer])) == (0, 0)
    with pytest.raises(ValueError, match="mais antigo"):
        book.apply(parse_pages([PAGE]))


def test_cost_never_leaves_the_computer(book) -> None:
    """Nada de custo no projeto salvo, no aplicativo, no servidor nem no encarte."""
    project = StudioProject()
    project.products = [Product(code="1287", original_name="ABACAXI", price="5,49")]
    losses = book.losses(project.products)
    item = next(item for item in day_items(promotions=project.products, wholesale=[], today=date(2026, 12, 23), losses=losses) if item.key == "losses")
    assert item.tone == "danger" and "vende a 5,49, custa 6,10" in item.detail
    assert "6.1" not in json.dumps(project.to_dict() if hasattr(project, "to_dict") else {}, default=str)
    users = {path.relative_to(ROOT / "src/srstudio").as_posix() for path in (ROOT / "src/srstudio").rglob("*.py")
             if "products.costs" in path.read_text(encoding="utf-8") and path.name != "costs.py"}
    assert users == {"app/workspace.py", "app/professional.py", "products/shelf.py"}  # shelf.py (1.48) só entrega código, nome e varejo


def test_only_who_changes_prices_sees_the_cost() -> None:
    central = (ROOT / "src/srstudio/app/central_view.py").read_text(encoding="utf-8")
    assert central.count("self.app.costs.") == 2 and central.count('if not access.can("prices"):') == 2
    assert not access.permissions_of("operator")["prices"] and access.permissions_of("manager")["prices"]
    assert costs.CostBook is CostBook
