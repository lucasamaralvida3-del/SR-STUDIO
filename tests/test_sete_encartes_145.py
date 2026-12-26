"""Beta 1.45: os encartes do Canva que faltavam."""
from __future__ import annotations

import json

import pytest
from PIL import Image
from test_personagem_118 import _boxes, _codes, _flyer

from srstudio.graphics2 import flyer_themes, layout_memory, mobile_job
from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.flyer_figures import covered, page_figure
from srstudio.graphics2.model import BindingRole

STANDARD = ("dia-do-consumidor", "natal-de-ofertas", "ofertas-especiais-natal")
LEARNED = ("show-de-ofertas", "oferta-especial", "dia-dos-pais", "black-friday", "acougue-tabua", "bateu-a-fome-novo")


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


@pytest.mark.parametrize("campaign", STANDARD)
@pytest.mark.parametrize("model", ["original", "grade"])
def test_standard_flyers_take_any_number_of_products(campaign, model):
    for count in (1, 2, 3, 6, 10, 11, 23):
        session, router = _flyer(campaign, count, model=model, date="26 A 28/03/2027")
        assert _codes(session) == [str(i) for i in range(count)], count
        for page in session.document.pages:
            assert all(box.x >= -1 and box.right <= 1081 and box.bottom <= 1297 for box in _boxes(page, strip=True))
        assert router.dispatch({"name": "undo"}).ok


@pytest.mark.parametrize("campaign", LEARNED)
def test_learned_flyers_take_any_number_of_products(campaign):
    for count in (1, 2, 3, 4, 5, 6, 7, 9, 12, 13, 25):
        session, router = _flyer(campaign, count, model="original", date="26 A 28/03/2027")
        assert _codes(session) == [str(i) for i in range(count)], count
        for page in session.document.pages:
            boxes = [page.node(slot.metadata["root_node_id"]).rect for slot in page.slots.values()]
            assert all(box.x >= -30 and box.right <= 1110 and box.bottom <= 1350 for box in boxes), count
            if zones := page_figure(page):
                assert covered(zones, boxes) < .06, count
        assert router.dispatch({"name": "undo"}).ok


@pytest.mark.parametrize("campaign", LEARNED)
def test_price_parts_never_touch(campaign):
    """Preço de três casas: reais, centavos e "R$" continuam separados."""
    memory = layout_memory._memory()[campaign]
    from srstudio.graphics2.model import GraphicsDocument, GraphicsPage
    from srstudio.graphics2.operations import GraphicsSession
    for layout in memory["layouts"]:
        document = GraphicsDocument()
        document.add_page(GraphicsPage())
        session = GraphicsSession(document)
        for index, slot in enumerate(layout_memory.build_learned_page(session, campaign, layout["id"], city="", date="")):
            ref.bind_reference_product(session, slot.id, {"id": str(index), "name": "FURADEIRA PHILCO 127V", "price": 229.42, "unit": "UN"})
            whole, cents = (session.page.node(slot.node_by_role[role.value]) for role in (BindingRole.PRICE_REAIS, BindingRole.PRICE_CENTS))
            def ink(node) -> tuple[float, float]:
                wide = layout_memory._width(node.text, node.style["font_family"], 0.0) * node.style["font_size"]
                middle = node.rect.x + node.rect.width / 2
                return middle - wide / 2, middle + wide / 2
            assert ink(whole)[1] <= ink(cents)[0] + 1, (layout["id"], index)


def test_the_art_is_all_there():
    for campaign in STANDARD:
        rows = {row["kind"]: row for row in ref.reference_campaign_assets() if row["campaign_id"] == campaign}
        assert {"background", "seal"} <= set(rows)
        assert Image.open(rows["background"]["path"]).size == (1620, 2025)
    counts = {campaign: sorted(layout["count"] for layout in layout_memory._memory()[campaign]["layouts"]) for campaign in LEARNED}
    assert counts == {"show-de-ofertas": [1, 2, 4, 6, 8, 12], "oferta-especial": [1, 2, 4, 6], "dia-dos-pais": [1, 2, 4, 8],
                      "black-friday": [1, 2, 4, 6, 8, 10], "acougue-tabua": [1, 2, 4, 6, 8, 9], "bateu-a-fome-novo": [1, 2, 3, 4, 5]}


def test_every_one_has_the_phrase_for_a_day_and_for_a_period():
    root = layout_memory.memory_root()
    labels = json.loads((root / "date_labels.json").read_text(encoding="utf-8"))
    plates = json.loads((root / "date_plates.json").read_text(encoding="utf-8"))
    for row in ref.reference_campaign_assets():
        if row["campaign_id"] in STANDARD and row["kind"].startswith("background"):
            found = labels[row["id"]]
            assert found["art"] == row["sha256"] and {"one", "span"} <= set(found), row["id"]
            assert all((root / "labels" / found[kind]["file"]).is_file() for kind in ("one", "span"))
    for campaign in LEARNED:
        for layout in layout_memory._memory()[campaign]["layouts"]:
            found = labels[layout["id"]]
            assert found["art"] == layout["background"] and (root / "labels" / found["one"]["file"]).is_file()
            assert "box" in plates[layout["id"]][0], layout["id"]


@pytest.mark.parametrize("source, campaign", [
    ("DIA DO CONSUMIDOR 15-03.xlsx", "dia-do-consumidor"), ("BLACK FRIDAY.xlsx", "black-friday"), ("ESQUENTA BLACK SR.xlsx", "black-friday"),
    ("DIA DOS PAIS.xlsx", "dia-dos-pais"), ("SHOW DE OFERTAS.xlsx", "show-de-ofertas"), ("OFERTAS ESPECIAIS NATAL.xlsx", "ofertas-especiais-natal"),
    ("NATAL DE OFERTAS CLARO.xlsx", "natal-de-ofertas"), ("AÇOUGUE TÁBUA.xlsx", "acougue-tabua"), ("NATAL DE OFERTAS.xlsx", "fim-de-semana-natal"),
    ("OFERTAS ESPECIAIS.xlsx", "ofertas-especiais"), ("VOLTA AS AULAS.xlsx", "volta-as-aulas")])
def test_file_name(source, campaign):
    assert ref.suggest_campaign([], source) == campaign


def test_they_are_where_the_flyer_is_chosen():
    where = {row["id"]: row for row in flyer_themes.flyer_themes()}
    groups = {"dia-do-consumidor": "Datas e festas", "dia-dos-pais": "Datas e festas", "black-friday": "Datas e festas", "natal-de-ofertas": "Datas e festas",
              "acougue-tabua": "Açougue", "bateu-a-fome-novo": "Outros", "show-de-ofertas": "Outros", "oferta-especial": "Outros", "ofertas-especiais-natal": "Outros"}
    assert {key: where[key]["group"] for key in groups} == groups and all(where[key]["picture"] for key in groups)
    assert set(where) <= {row["id"] for row in mobile_job.options()["campaigns"]}


def test_changing_the_theme_there_and_back():
    session, router = _flyer("ofertas-limpeza", 11, model="original")
    for campaign in (*STANDARD, *LEARNED, "ofertas-limpeza"):
        assert router.dispatch({"name": "change_campaign", "campaign_id": campaign}).ok, campaign
        assert sorted(_codes(session), key=int) == [str(i) for i in range(11)], campaign


def test_new_font_has_the_letters_of_portuguese():
    font = layout_memory._font("SR Bloco")
    empty = font.getmask("\uFFFF").getbbox()
    assert font.getname()[0] == "SR Bloco"
    for char in "ÁÀÂÃÉÊÍÓÔÕÚÇÜ0123456789,/()":
        assert font.getmask(char).getbbox() and (font.getmask(char).getbbox() != empty or font.getlength(char) != font.getlength("\uFFFF")), char
