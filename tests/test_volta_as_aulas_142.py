"""Beta 1.42: Volta às Aulas (laranja e verde), copiado do Canva da loja."""
from __future__ import annotations

import json

import pytest
from test_personagem_118 import _codes, _flyer

from srstudio.graphics2 import flyer_themes, layout_memory
from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.flyer_figures import covered, page_figure
from srstudio.graphics2.model import BindingRole

THEMES = ("volta-as-aulas", "volta-as-aulas-verde")


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


@pytest.mark.parametrize("campaign", THEMES)
def test_any_number_of_products_fits_and_the_child_stays_in_sight(campaign):
    for count in (1, 2, 3, 4, 5, 6, 7, 13, 25):
        session, router = _flyer(campaign, count, model="original", date="24 A 31/01/2027")
        assert _codes(session) == [str(i) for i in range(count)], count
        for page in session.document.pages:
            boxes = [page.node(slot.metadata["root_node_id"]).rect for slot in page.slots.values()]
            assert page_figure(page) and covered(page_figure(page), boxes) < .05, count
            assert all(box.x >= 0 and box.right <= 1080 and box.bottom <= 1350 for box in boxes)
        assert router.dispatch({"name": "undo"}).ok


@pytest.mark.parametrize("campaign", THEMES)
def test_name_and_price_stay_inside_the_circle(campaign):
    session, _router = _flyer(campaign, 6, model="original")
    page = session.page
    for slot in page.slots.values():
        circle = next(page.node(i).rect for i in slot.metadata["decorative_nodes"] if page.node(i).style.get("fill") == "#3B6C56")
        middle = (circle.x + circle.width / 2, circle.y + circle.height / 2)
        for role in (BindingRole.NAME, BindingRole.PRICE_REAIS, BindingRole.PRICE_CENTS, BindingRole.UNIT):
            node = page.node(slot.node_by_role[role.value]).rect
            x, y = node.x + node.width / 2, node.y + node.height / 2
            assert (x - middle[0]) ** 2 + (y - middle[1]) ** 2 < (circle.width / 2) ** 2, role


def test_club_price_uses_the_piece_of_the_flyer():
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [{"id": str(i), "code": f"c{i}", "name": f"CADERNO {i}", "price": 12.83, "unit": "UN",
                                              **({"app_price": 11.55, "cpf_limit": 3} if i == 0 else {})} for i in range(3)]
    assert GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "volta-as-aulas", "date": "30/01/2027"}).ok
    page = session.page
    first, second = [next(slot for slot in page.slots.values() if slot.product_id == code) for code in ("0", "1")]

    def shown(slot) -> set[str]:
        return {str(page.node(i).text) for i in slot.metadata["reference_extra"].values() if page.node(i) and page.node(i).visible and page.node(i).text}
    assert {"NA PROMOÇÃO", "12", ",83", "NO CLUBE SR"} <= shown(first) and not shown(second)


@pytest.mark.parametrize("source", ["VOLTA ÀS AULAS.xlsx", "MATERIAL ESCOLAR 2027.xlsx", "VOLTA AS AULAS 24 A 31-01.xlsx"])
def test_file_name(source):
    assert ref.suggest_campaign([], source) == "volta-as-aulas"


def test_it_is_in_the_gallery_with_picture_and_both_date_phrases():
    where = {row["id"]: row for row in flyer_themes.flyer_themes()}
    assert all(where[key]["group"] == "Datas e festas" and where[key]["picture"] for key in THEMES)
    labels = json.loads((layout_memory.memory_root() / "date_labels.json").read_text(encoding="utf-8"))
    assert all("one" in labels[f"{key}-{number}"] for key in THEMES for number in (1, 2, 3))
