"""Beta 1.38: Réveillon de Ofertas e os temas do SR com o logo dourado do Ano Novo."""
from __future__ import annotations

import json

import pytest
from PIL import Image
from test_personagem_118 import _boxes, _codes, _flyer

from srstudio.graphics2 import flyer_themes, layout_memory, mobile_job
from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.contrast import contrast
from srstudio.graphics2.grid_flyers import default_model

REVEILLON = "reveillon-ofertas"
GOLD = [f"{key}-ano-novo" for key in ref.NEW_YEAR]


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


def _assets(campaign: str) -> dict[str, dict]:
    return {row["kind"]: row for row in ref.reference_campaign_assets() if row["campaign_id"] == campaign}


@pytest.mark.parametrize("model", ["original", "grade"])
@pytest.mark.parametrize("campaign", [REVEILLON, *GOLD])
def test_every_new_flyer_assembles_any_number_of_products(campaign, model):
    for count in (1, 2, 3, 6, 9, 10, 11, 23):
        session, router = _flyer(campaign, count, model=model, date="28 A 31/12/2026")
        assert _codes(session) == [str(i) for i in range(count)], count
        for page in session.document.pages:
            boxes = _boxes(page, strip=True)
            assert boxes and all(box.x >= -1 and box.right <= 1081 and box.bottom <= 1297 for box in boxes)
        assert router.dispatch({"name": "undo"}).ok


@pytest.mark.parametrize("campaign", [REVEILLON, *GOLD])
def test_art_is_complete_and_only_the_logo_changes(campaign):
    assets = _assets(campaign)
    assert set(assets) == {"background", "seal"}
    width, height = Image.open(assets["background"]["path"]).size
    assert width >= 1080 and width * 5 == height * 4
    if campaign in GOLD:
        usual = _assets(campaign.removesuffix("-ano-novo"))
        assert usual["background"]["sha256"] != assets["background"]["sha256"]
        old, new = (Image.open(rows["background"]["path"]).convert("RGB").resize((108, 135)) for rows in (usual, assets))
        red = [image.crop((8, 2, 32, 12)).resize((1, 1)).getpixel((0, 0)) for image in (old, new)]
        assert red[0] != red[1]  # o lugar do logo mudou
        for name in ("color", "strip_name"):
            assert ref.CAMPAIGN_STYLE[campaign][name] == ref.CAMPAIGN_STYLE[campaign.removesuffix("-ano-novo")][name]


@pytest.mark.parametrize("campaign, one, span", [
    (REVEILLON, "one", ""), ("terca-verde-ano-novo", "", "span"), ("quarta-cafe-ano-novo", "", "span"), ("quinta-file-ano-novo", "", "span"),
    ("ofertas-churrasco-ano-novo", "one", ""), ("ofertas-limpeza-ano-novo", "one", ""), ("ofertas-economia-ano-novo", "one", ""),
    ("ofertas-fim-de-semana-ano-novo", "one", "")])
def test_date_phrase_exists_for_one_day_and_for_a_period(campaign, one, span):
    """A arte já traz uma das frases; a outra é o recorte guardado, feito para esta mesma arte."""
    root = layout_memory.memory_root()
    row = json.loads((root / "date_labels.json").read_text(encoding="utf-8"))[f"ref:{campaign}:background"]
    assert row["art"] == _assets(campaign)["background"]["sha256"]
    assert {kind for kind in ("one", "span") if kind in row} >= {kind for kind in (one, span) if kind}  # arte clara tem as duas, com sombra (1.39)
    assert all((root / "labels" / row[kind]["file"]).is_file() for kind in (one, span) if kind)
    plate = json.loads((root / "date_plates.json").read_text(encoding="utf-8"))[campaign][0]
    assert "box" in plate, "a data tem de cair dentro da etiqueta da arte"


def test_reveillon_text_can_be_read():
    style = ref.CAMPAIGN_STYLE[REVEILLON]
    assert contrast(style["footer"], style["color"]) > 4.5 and contrast(style["strip_name"], "#FFFFFF") > 4
    plate = json.loads((layout_memory.memory_root() / "date_plates.json").read_text(encoding="utf-8"))[REVEILLON][0]
    assert plate["ring"] == "#FFBE00"


@pytest.mark.parametrize("source, campaign", [
    ("REVEILLON DE OFERTAS.xlsx", REVEILLON), ("RÉVEILLON 28 A 31.xlsx", REVEILLON),
    ("TERÇA VERDE ANO NOVO.xlsx", "terca-verde-ano-novo"), ("QUARTA CAFÉ COM PÃO ANO NOVO.xlsx", "quarta-cafe-ano-novo"),
    ("QUINTA FILÉ ANO NOVO.xlsx", "quinta-file-ano-novo"), ("LIMPEZA RÉVEILLON.xlsx", "ofertas-limpeza-ano-novo"),
    ("FIM DE SEMANA ANO NOVO.xlsx", "ofertas-fim-de-semana-ano-novo"), ("ECONOMIA ANO NOVO.xlsx", "ofertas-economia-ano-novo"),
    ("CHURRASCO ANO NOVO.xlsx", "ofertas-churrasco-ano-novo"), ("ANO NOVO.xlsx", "ano-novo"),
    ("TERÇA VERDE.xlsx", "terca-verde"), ("QUINTA FILÉ NATAL.xlsx", "quinta-file-natal")])
def test_file_name(source, campaign):
    assert ref.suggest_campaign([], source) == campaign


def test_new_flyers_show_up_where_they_are_chosen():
    where = {row["id"]: (row["group"], row["tag"]) for row in flyer_themes.flyer_themes()}
    assert where[REVEILLON][0] == "Datas e festas"
    for campaign in GOLD:
        assert where[campaign] == (where[campaign.removesuffix("-ano-novo")][0], "Ano Novo")
    assert default_model("terca-verde-ano-novo") == "grade"
    phone = {row["id"] for row in mobile_job.options()["campaigns"]}
    assert set(where) <= phone  # o celular recebe todos, sem cortar os últimos


def test_changing_the_theme_there_and_back():
    session, router = _flyer("terca-verde", 12, stars=(0,), model="original")
    for campaign in ("terca-verde-ano-novo", REVEILLON, "ofertas-economia-ano-novo", "terca-verde"):
        assert router.dispatch({"name": "change_campaign", "campaign_id": campaign}).ok
        assert _codes(session) == [str(i) for i in range(12)]
        assert all(str(page.metadata["campaign_background_asset"]).startswith(f"ref:{campaign}:") for page in session.document.pages)
