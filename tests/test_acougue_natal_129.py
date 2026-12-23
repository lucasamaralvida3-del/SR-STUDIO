"""Beta 1.29: Ofertas do Açougue · Natal; Papai Noel espiando na capa e de corpo inteiro na página de um produto."""
from __future__ import annotations

import pytest
from test_personagem_118 import _boxes, _codes, _flyer

from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.flyer_figures import COVER_LIMIT, STRIP_LIMIT, covered, figure_place, page_figure
from srstudio.graphics2.layout_swap import layout_options
from srstudio.graphics2.photo_clearance import text_ink

NATAL = "ofertas-acougue-natal"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


@pytest.mark.parametrize("model", ["original", "grade"])
@pytest.mark.parametrize("count", range(2, 11))
def test_every_cover_leaves_santa_free(model, count):
    session, router = _flyer(NATAL, count, model=model)
    page = session.document.pages[0]
    assert len(session.document.pages) == (2 if model == "grade" and count > 8 else 1) and figure_place(page) == "edge"
    assert _codes(session) == [str(i) for i in range(count)]
    assert covered(page_figure(page), _boxes(page)) <= COVER_LIMIT
    boxes = _boxes(page, strip=True)
    assert all(box.x >= 0 and box.right <= 1080.5 and box.bottom <= 1297 for box in boxes)
    if model == "original":
        assert all(box.y >= 530 for box in boxes)
        for index, one in enumerate(boxes):
            for other in boxes[index + 1:]:
                assert min(one.right, other.right) - max(one.x, other.x) < 8 or min(one.bottom, other.bottom) - max(one.y, other.y) < 8
    assert router.dispatch({"name": "undo"}).ok


def test_original_deck_has_the_same_pages():
    """8 na capa, 10 na segunda e o produto com estrela sozinho."""
    session, _router = _flyer(NATAL, 19, stars=(0,), model="original")
    pages = session.document.pages
    assert sorted(len(page.slots) for page in pages) == [1, 8, 10] and len(pages[0].slots) == 8
    assert [figure_place(page) for page in pages] == ["edge", "front", ""]
    assert [page.metadata["campaign_background_asset"].rpartition(":")[2] for page in pages] == [
        "background-figure", "background", "background-multi"]
    assert _codes(session) == [str(i) for i in range(19)]


@pytest.mark.parametrize("total", range(11, 50))
def test_no_product_is_lost_and_santa_is_only_on_the_cover(total):
    session, _router = _flyer(NATAL, total, model="original")
    pages = session.document.pages
    assert _codes(session) == [str(i) for i in range(total)] and figure_place(pages[0]) == "edge"
    assert not any(page_figure(page) for page in pages[1:] if len(page.slots) > 1)


@pytest.mark.parametrize("model", ["original", "grade"])
def test_single_page_has_the_price_on_the_art(model):
    session, router = _flyer(NATAL, 1, model=model, date="21 A 23/12/2026")
    page = session.document.pages[0]
    slot = next(iter(page.slots.values()))
    assert page.metadata["campaign_background_asset"].endswith(":background") and figure_place(page) == "front"
    plates = [page.node(i) for i in slot.metadata["decorative_nodes"] if page.node(i).name in {"Etiqueta branca", "Plaqueta de preço"}]
    assert len(plates) == 2 and all(node.opacity == 0 for node in plates)
    assert page.node(slot.node_by_role["name"]).style["color"] == "#FFF3B3"
    assert page.node(slot.node_by_role["price_reais"]).style["color"] == "#FFFFFF"
    photo = page.node(slot.node_by_role["image"]).rect
    for role in ("name", "price_reais", "price_cents", "unit"):
        ink = text_ink(page.node(slot.node_by_role[role]))
        assert ink.x > 30 and ink.right < photo.x + 5 and ink.y > 925 and ink.bottom < 1260, role
    date = page.node(page.metadata["campaign_date_node"])
    middle = date.transform.x + date.transform.width / 2, date.transform.y + date.transform.height / 2
    assert date.transform.rotation == -90 and 1025 < middle[0] < 1060 and 330 < middle[1] < 400
    assert router.dispatch({"name": "undo"}).ok


@pytest.mark.parametrize("count", [3, 4, 5, 8, 9])
def test_changing_the_layout_never_runs_over_santa(count):
    session, router = _flyer(NATAL, count, model="original")
    options = [row["id"] for row in layout_options(session.page)["layouts"]]
    assert f"sr:{count}" in options
    for layout in options:
        assert router.dispatch({"name": "swap_page_layout", "layout_id": layout}).ok, layout
        assert covered(page_figure(session.page), _boxes(session.page, strip=True)) <= STRIP_LIMIT, layout


def test_changing_the_theme_there_and_back():
    session, router = _flyer("ofertas-acougue", 12, stars=(0,), model="original")
    assert router.dispatch({"name": "change_campaign", "campaign_id": NATAL}).ok
    assert {"edge", "front"} <= {figure_place(page) for page in session.document.pages}
    assert router.dispatch({"name": "change_campaign", "campaign_id": "quarta-cafe"}).ok
    assert _codes(session) == [str(i) for i in range(12)]
    assert not any(page_figure(page) for page in session.document.pages)
    for page in session.document.pages:
        assert page.node(page.metadata["campaign_date_node"]).transform.rotation == 0


def test_single_page_accepts_one_more_product():
    session, router = _flyer(NATAL, 1, model="original")
    session.document.metadata["products"].append({"id": "1", "code": "c1", "name": "PICANHA", "price": 3, "unit": "KG"})
    assert router.dispatch({"name": "send_to_page", "page_id": session.document.pages[0].id, "product_id": "1"}).ok
    assert _codes(session) == ["0", "1"]


@pytest.mark.parametrize("source, campaign", [
    ("OFERTAS DE CHURRASCO E AÇOUGUE NATAL.xlsx", NATAL), ("AÇOUGUE NATAL.xlsx", NATAL), ("NATAL DE OFERTAS.xlsx", "fim-de-semana-natal"),
    ("HORA DA GELADA NATAL.xlsx", "hora-da-gelada-natal"), ("QUINTA FILÉ.xlsx", "quinta-file"), ("NATAL.xlsx", "natal-economia")])
def test_file_name(source, campaign):
    assert ref.suggest_campaign([], source) == campaign
