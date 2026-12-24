"""Beta 1.39: a planilha abre no encarte do nome dela, a validade se lê em fundo claro e preço digitado errado avisa."""
from __future__ import annotations

import json
from decimal import Decimal

import numpy as np
import pytest
from PIL import Image, ImageFilter
from test_personagem_118 import _flyer

from srstudio.core.models import Product
from srstudio.graphics2 import layout_memory
from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.flyer_check import commercial_notes
from srstudio.posters.commercial import PosterCommercialValidator


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


@pytest.mark.parametrize("source, campaign", [
    ("OFERTAS FIM DE SEMANA.xlsx", "ofertas-fim-de-semana"), ("FINAL DE SEMANA 26-12.xlsx", "ofertas-fim-de-semana"), ("FDS.xlsx", "ofertas-fim-de-semana"),
    ("SEXTOU.xlsx", "ofertas-fim-de-semana"), ("SÁBADO E DOMINGO.xlsx", "ofertas-fim-de-semana"), ("QUINTA A DOMINGO.xlsx", "ofertas-fim-de-semana"),
    ("CHURRASCO.xlsx", "ofertas-churrasco"), ("OFERTAS DO AÇOUGUE.xlsx", "ofertas-acougue"), ("CARNES.xlsx", "ofertas-acougue"),
    ("QUINTA AÇOUGUE.xlsx", "quinta-file"), ("QUINTOU.xlsx", "quinta-file"), ("QUARTOU.xlsx", "quarta-cafe"),
    ("LIMPEZA.xlsx", "ofertas-limpeza"), ("SEMANA DA LIMPEZA.xlsx", "ofertas-limpeza"), ("LIMPEZA NATAL.xlsx", "limpeza-natal"),
    ("CERVEJA.xlsx", "ofertas-bebidas"), ("CERVEJAS FIM DE SEMANA.xlsx", "ofertas-bebidas"),
    # Continuam como eram.
    ("OFERTAS DA SEMANA.xlsx", "ofertas-especiais"), ("AÇOUGUE PREMIADO.xlsx", "acougue-premiado"), ("FIM DE ANO.xlsx", "ano-novo"),
    ("FIM DE SEMANA NATAL.xlsx", "fim-de-semana-natal"), ("CHURRASCO ANO NOVO.xlsx", "ofertas-churrasco-ano-novo")])
def test_sheet_opens_in_the_flyer_of_its_name(source, campaign):
    assert ref.suggest_campaign([], source) == campaign


def test_the_flyer_chosen_by_the_person_still_wins():
    from srstudio.graphics2.sheet_sections import remember_campaign, section_campaign
    assert section_campaign("OFERTAS DA LIMPEZA", []) == "ofertas-limpeza"
    remember_campaign("OFERTAS DA LIMPEZA", "limpeza")
    assert section_campaign("OFERTAS DA LIMPEZA", []) == "limpeza"


LIGHT = ["terca-verde", "terca-verde-ano-novo", "quarta-cafe", "quarta-cafe-ano-novo", "ofertas-especiais", "ofertas-bebidas", "hora-gelada-nova",
         "ofertas-economia", "ofertas-limpeza", "ofertas-fim-de-semana", "ofertas-economia-ano-novo", "ofertas-limpeza-ano-novo",
         "ofertas-fim-de-semana-ano-novo", "aniversario", "selecao-ofertas"]


def _contrast(path) -> float:
    """Contraste entre a letra e o que encosta nela."""
    image = Image.open(path).convert("RGB")
    pixels = np.asarray(image).astype(np.float64) / 255
    linear = np.where(pixels <= .03928, pixels / 12.92, ((pixels + .055) / 1.055) ** 2.4)
    light = linear @ [.2126, .7152, .0722]
    letter = Image.fromarray(((np.asarray(image).min(2) > 244) * 255).astype(np.uint8))
    near, wide = (np.asarray(letter.filter(ImageFilter.MaxFilter(size))) > 0 for size in (5, 7))
    return (np.median(light[np.asarray(letter) > 0]) + .05) / (np.median(light[wide & ~near]) + .05)


@pytest.mark.parametrize("campaign", LIGHT)
def test_date_phrase_can_be_read_on_light_art(campaign):
    root = layout_memory.memory_root()
    entry = json.loads((root / "date_labels.json").read_text(encoding="utf-8"))[f"ref:{campaign}:background"]
    for kind in ("one", "span"):
        assert _contrast(root / "labels" / entry[kind]["file"]) >= 3, kind


@pytest.mark.parametrize("date", ["30/12/2026", "28 A 31/12/2026"])
def test_readable_phrase_goes_on_the_page(date):
    session, router = _flyer("quarta-cafe", 5, date=date)
    page = session.page
    phrase = page.node(page.metadata["campaign_date_label_node"])
    kind = "span" if " A " in date else "one"
    assert session.document.assets[phrase.asset_id].metadata["date_label"] == f"ref-quarta-cafe-background-{kind}.webp"
    assert router.dispatch({"name": "undo"}).ok


def _codes(**values) -> list[str]:
    product = Product(id="1", display_name="ARROZ 5KG", unit="UN", **{key: Decimal(str(value)) for key, value in values.items()})
    return [issue.code for issue in PosterCommercialValidator().evaluate(product).issues]


@pytest.mark.parametrize("values, code", [
    ({"price": 10, "app_price": 1}, "CLUBE_MUITO_BAIXO"), ({"price": 21.87, "app_price": 1.98}, "CLUBE_MUITO_BAIXO"),
    ({"price": 12999.9}, "PRECO_ALTO"), ({"price": 1298}, "PRECO_ALTO"), ({"price": 598}, "PRECO_SEM_VIRGULA"), ({"price": 5, "app_price": 449}, "PRECO_SEM_VIRGULA")])
def test_typing_mistake_in_the_price_warns(values, code):
    assert code in _codes(**values)


@pytest.mark.parametrize("values", [
    {"price": 10, "app_price": 5}, {"price": 21.87, "app_price": 19.98}, {"price": 199.9}, {"price": 100}, {"price": 500}, {"price": 5},
    {"price": 598, "retail_price": 649}, {"price": 1298, "retail_price": 1399}])
def test_ordinary_price_does_not_warn(values):
    assert not {"CLUBE_MUITO_BAIXO", "PRECO_ALTO", "PRECO_SEM_VIRGULA"} & set(_codes(**values))


def test_the_flyer_check_shows_the_warning():
    notes = commercial_notes({"id": "1", "code": "1", "name": "ARROZ 5KG", "price": 10.0, "app_price": 1.0, "unit": "UN"})
    assert notes == [("warning", "Preço Clube R$ 1,00 é menos da metade da Promoção R$ 10,00. Confira se não faltou um número.")]
