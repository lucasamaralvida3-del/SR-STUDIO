"""Beta 1.32: o preço impresso é sempre o da planilha, igual no cartaz e no encarte."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from test_photo_clearance import _flyer
from test_sheet_sections_beta88 import isolated_home  # noqa: F401

from srstudio.core.models import Product, to_decimal
from srstudio.core.money import cents, reais, typed_price
from srstudio.diagnostics.day_panel import _reais
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.operations import _price_parts
from srstudio.importers.columns import price_problem
from srstudio.posters.core import PosterKind
from srstudio.posters.editing import PosterProductEditor
from srstudio.posters.importers import WholesaleReportImporter
from srstudio.posters.legacy_bridge import LegacyPosterBridge
from srstudio.posters.manual import money
from srstudio.pricing.engine import PriceEngine


# ---- Ler ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(("text", "value"), [
    ("9 99", None), ("9.99.9", None), ("9,9,9", None), ("1 299,90", "1299.90"), ("1.234.567,80", "1234567.80"), ("1.234.567", "1234567"),
    ("R$ 1.299", "1299"), ("R$1.299,00", "1299.00"), ("R$ 9.99", "9.99"), ("R$ 9 ,99", "9.99"), ("9,99", "9.99"), ("1,299.90", "1299.90"), ("-3", "-3"),
])
def test_written_price_is_never_multiplied(text, value) -> None:
    assert to_decimal(text) == (None if value is None else Decimal(value))


def test_calculated_number_keeps_its_decimal_point() -> None:
    assert to_decimal(2.885) == Decimal("2.885") and to_decimal("2.885") == Decimal("2.885") and price_problem(2.885) == ""
    assert "R$ 1299,00 ou R$ 1,30" in price_problem("1.299") and not price_problem("1.299,00") and not price_problem("R$ 1.299")


def test_typed_thousand_is_a_thousand() -> None:
    assert typed_price("1.299") == "1299" and typed_price("9.99") == "9.99" and typed_price(" R$ 12,5 ") == "R$ 12,5"
    assert money("1.299") == Decimal("1299") and money("1.299,90") == Decimal("1299.90") and money("5,99") == Decimal("5.99")
    product = Product(original_name="TV", price=Decimal("10"))
    assert PosterProductEditor().apply(product, PosterKind.PROMOTION, "price1", "1.299").changed
    assert to_decimal(product.price) == Decimal("1299")


# ---- Escrever ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("raw", ["2.885", "9.995", "1.005", "4.125", "19.90", "0.5", "1299.9"])
def test_poster_flyer_and_screens_round_alike(raw) -> None:
    amount, shown = Decimal(raw), reais(Decimal(raw))
    whole, rest = _price_parts(raw)
    assert whole + rest == shown == _reais(raw) == LegacyPosterBridge._money(amount)
    parts = PriceEngine().split(amount)
    assert f"{parts.integer},{parts.cents}" == shown
    assert cents(Decimal("2.885")) == Decimal("2.89")


# ---- Mudar pelo Estúdio ------------------------------------------------------------------------------------------
def test_wrong_price_is_refused_in_the_product_editor() -> None:
    session = _flyer(2)
    router = GraphicsCommandRouter(session)
    product_id = next(slot.product_id for slot in session.page.slots.values() if slot.product_id)

    def change(**values):
        return router.dispatch({"name": "update_product_data", "product_id": product_id, "changes": values, "cascade": True})

    def price():
        return next(item["price"] for item in session.document.metadata["products"] if item["id"] == product_id)
    before = price()
    for text in ("abc", "9 99", "-2"):
        result = change(price=text)
        assert not result.ok and "Preço inválido" in result.message and price() == before
    assert change(price="1.299").ok and to_decimal(price()) == Decimal("1299")
    assert change(app_price="").ok


def test_request_in_words_understands_thousands() -> None:
    session = _flyer(3)
    router = GraphicsCommandRouter(session)
    name = next(item["name"] for item in session.document.metadata["products"])
    assert router.dispatch({"name": "talk", "text": f"muda o preço de {name} para 1.299,90"}).ok
    assert "1299.90" in {str(item["price"]) for item in session.document.metadata["products"]}


# ---- Relatório de atacado --------------------------------------------------------------------------------------------
def _report(monkeypatch, tmp_path: Path, *pages: str):
    import srstudio.posters.importers as module
    made = [type("Page", (), {"extract_text": lambda self, text=text: text})() for text in pages]
    monkeypatch.setattr(module, "PdfReader", lambda _path: type("Reader", (), {"pages": made})())
    return WholesaleReportImporter().import_file(tmp_path / "782.pdf")


def test_wholesale_report_loses_no_product(monkeypatch, tmp_path) -> None:
    result = _report(monkeypatch, tmp_path, """782-Listagem de Produtos Atacarejo
Empresa: 1 - LOJA
101 - SMART TV 50 POLEGADAS 2.499,90Preço Varejo:
A partir de 2 100,00 2.399,90
102 - COPO DESCARTAVEL 0,10Preço Varejo:
A partir de 1.000 0,02 0,08
103 - ARROZ TIPO 1 5KG 25,90Preço Varejo:""", """782-Listagem de Produtos Atacarejo
A partir de 6 1,00 24,90
104 - SEM QUANTIDADE 5,00Preço Varejo:
105 - FEIJAO 1KG 8,00Preço Varejo:
A partir de 10 1,00 7,00""")
    tv, cup, rice, beans = result.products
    assert (to_decimal(tv.retail_price), to_decimal(tv.wholesale_price), tv.metadata["total"]) == (Decimal("2499.90"), Decimal("2399.90"), "4799,80")
    assert (cup.quantity, cup.metadata["total"]) == ("1000", "80,00")
    assert rice.code == "103" and to_decimal(rice.wholesale_price) == Decimal("24.90") and beans.code == "105"
    assert result.warnings == ["SEM QUANTIDADE: não consegui ler a quantidade e o preço de atacado no relatório."]
