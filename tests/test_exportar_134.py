"""Beta 1.34: exportar todas as páginas abre a janela da pasta; a promoção de hoje não é dada como vencida."""
from __future__ import annotations

import re
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from test_personagem_118 import _flyer

from srstudio.core.models import Product
from srstudio.core.promo_dates import find_period
from srstudio.graphics2.flyer_check import check_flyer
from srstudio.posters.core import PosterKind
from srstudio.posters.preflight import PosterBatchPreflight

QML = Path(__file__).resolve().parents[1] / "src/srstudio/graphics2/qml"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


@pytest.mark.parametrize("screen", sorted(QML.glob("*.qml")), ids=lambda path: path.name)
def test_no_item_hides_a_function_with_the_same_name(screen):
    """Um ``id`` igual ao nome de uma função esconde a função: o botão de exportar todas as páginas não fazia nada."""
    text = screen.read_text(encoding="utf-8")
    assert not set(re.findall(r"\bid:\s*(\w+)", text)) & set(re.findall(r"\bfunction\s+(\w+)\s*\(", text))


def _day(shift: int) -> str:
    return f"{date.today() + timedelta(days=shift):%d/%m/%Y}"


@pytest.mark.parametrize("shift, late", [(-1, True), (0, False), (1, False)])
def test_a_promotion_that_ends_today_is_still_good(shift, late):
    session, _router = _flyer("quinta-file", 3)
    for product in session.document.metadata["products"]:
        product["validity"] = _day(shift)
    assert any(row["kind"] == "validity" for row in check_flyer(session.document)["notes"]) is late
    poster = Product(original_name="CAFE PILAO 500G", unit="UN", price=Decimal("19.90"), validity=_day(shift), metadata={"promotion_type": 1})
    codes = {issue.code for issue in PosterBatchPreflight().evaluate([poster], PosterKind.PROMOTION).issues}
    assert ("VALIDADE_VENCIDA" in codes) is late


@pytest.mark.parametrize("text", ["24/12/2026 ATÉ AS 23H", "24/12 A 24/12/2026", "24/12/2026 A 24/12/2026", "QUINTA FILÉ 24/12/2026 ATÉ 23H", "24/12/2026"])
def test_one_day_with_an_hour_is_one_day(text):
    found = find_period(text, today=date(2026, 12, 24))
    assert found and found.text == "24/12/2026" and found.start == found.end == date(2026, 12, 24)
