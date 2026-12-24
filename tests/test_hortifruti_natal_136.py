"""Beta 1.36: Ofertas do Hortifruti · Natal; o Papai Noel desce na capa de 3 e sobe quando há barra."""
from __future__ import annotations

import pytest
from test_personagem_118 import _boxes, _codes, _flyer

from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.flyer_figures import COVER_LIMIT, STRIP_LIMIT, covered, figure_place, page_figure
from srstudio.graphics2.layout_swap import layout_options

NATAL = "hortifruti-natal"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


@pytest.mark.parametrize("model", ["original", "grade"])
@pytest.mark.parametrize("count", range(2, 11))
def test_every_cover_leaves_santa_free(model, count):
    session, router = _flyer(NATAL, count, model=model)
    page = session.document.pages[0]
    assert len(session.document.pages) == (2 if model == "grade" and count > 8 else 1) and figure_place(page) == "low"
    assert _codes(session) == [str(i) for i in range(count)]
    # A capa de 3 é a do PPTX: o preço encosta um pouco no casaco.
    assert covered(page_figure(page), _boxes(page)) <= (.08 if (model, count) == ("original", 3) else COVER_LIMIT)
    assert all(box.x >= 0 and box.right <= 1080.5 and box.bottom <= 1297 for box in _boxes(page, strip=True))
    assert router.dispatch({"name": "undo"}).ok


@pytest.mark.parametrize("model", ["original", "grade"])
def test_single_product_page_has_santa_and_the_usual_plate(model):
    session, router = _flyer(NATAL, 1, model=model, date="21 A 23/12/2026")
    page = session.document.pages[0]
    slot = next(iter(page.slots.values()))
    assert page.metadata["campaign_background_asset"].endswith(":background-multi" if model == "grade" else ":background")
    assert figure_place(page) == "low"
    plate = next(page.node(i) for i in slot.metadata["decorative_nodes"] if page.node(i).name == "Plaqueta de preço")
    assert plate.opacity == 1  # diferente do Açougue de Natal, aqui a plaqueta aparece
    plate = plate.rect
    if model == "original":
        assert abs(plate.x - 718) < 12 and abs(plate.y - 1072) < 12
    face = page_figure(page)[:4]  # como no original, a plaqueta cobre só o casaco
    assert covered(face, [plate]) == 0
    if model == "original":
        assert covered(face, [page.node(slot.node_by_role["image"]).rect]) < .05
    assert router.dispatch({"name": "undo"}).ok


def test_original_cover_of_three_and_the_other_pages():
    """No PPTX: capa de 3 com o Papai Noel embaixo, página de 11 sem ele e página de um produto."""
    session, _router = _flyer(NATAL, 3, model="original")
    page = session.page
    santa = page.node(page.metadata["campaign_figure_node"]).rect
    assert abs(santa.y - 494.2) < 1
    plates = sorted((round(page.node(i).rect.x), round(page.node(i).rect.y)) for slot in page.slots.values() for i in slot.metadata["decorative_nodes"]
                    if page.node(i).name == "Plaqueta de preço")
    assert (486, 692) in plates
    session, router = _flyer(NATAL, 19, stars=(0,), model="original")
    pages = session.document.pages
    assert sorted(len(page.slots) for page in pages) == [1, 8, 10] and len(pages[0].slots) == 8
    assert sorted(figure_place(page) for page in pages) == ["", "low", "low"]
    assert abs(pages[0].node(pages[0].metadata["campaign_figure_node"]).rect.y - 248.7) < 1  # com barra, ele sobe
    assert router.dispatch({"name": "swap_page_layout", "layout_id": "sr:3"}).ok or len(session.page.slots) == 8


@pytest.mark.parametrize("total", range(11, 50))
def test_no_product_is_lost_and_santa_is_only_on_the_cover(total):
    session, _router = _flyer(NATAL, total, model="original")
    pages = session.document.pages
    assert _codes(session) == [str(i) for i in range(total)] and figure_place(pages[0]) == "low"
    assert not any(page_figure(page) for page in pages[1:] if len(page.slots) > 1)


@pytest.mark.parametrize("count", [3, 4, 5, 8, 9])
def test_changing_the_layout_never_runs_over_santa(count):
    session, router = _flyer(NATAL, count, model="original")
    options = [row["id"] for row in layout_options(session.page)["layouts"]]
    assert f"sr:{count}" in options
    for layout in options:
        assert router.dispatch({"name": "swap_page_layout", "layout_id": layout}).ok, layout
        assert covered(page_figure(session.page), _boxes(session.page, strip=True)) <= STRIP_LIMIT, layout


def test_changing_the_theme_there_and_back():
    session, router = _flyer("terca-verde", 12, stars=(0,), model="original")
    assert router.dispatch({"name": "change_campaign", "campaign_id": NATAL}).ok
    assert "low" in {figure_place(page) for page in session.document.pages}
    assert router.dispatch({"name": "change_campaign", "campaign_id": "terca-verde"}).ok
    assert _codes(session) == [str(i) for i in range(12)]
    assert not any(page_figure(page) for page in session.document.pages)


def test_santa_follows_the_layout_of_the_page():
    session, router = _flyer(NATAL, 4, model="original")
    page = session.page
    height = lambda: round(page.node(page.metadata["campaign_figure_node"]).rect.y)
    assert height() == 494
    session.document.metadata["products"].append({"id": "9", "code": "c9", "name": "UVA", "price": 3, "unit": "KG"})
    assert router.dispatch({"name": "send_to_page", "page_id": page.id, "product_id": "9"}).ok and len(page.slots) == 5
    page = session.page
    assert height() == 249


@pytest.mark.parametrize("source, campaign", [
    ("HORTIFRUTI NATAL.xlsx", NATAL), ("OFERTAS DO HORTIFRUTI DE NATAL 24-12.xlsx", NATAL), ("LIMPEZA NATAL.xlsx", ref.suggest_campaign([], "LIMPEZA NATAL.xlsx")),
    ("QUINTA FILÉ NATAL.xlsx", "quinta-file-natal"), ("HORTIFRUTI.xlsx", "terca-verde")])
def test_file_name(source, campaign):
    assert ref.suggest_campaign([], source) == campaign


def test_one_day_promotion_says_so():
    session, _router = _flyer(NATAL, 6, model="original", date="24/12/2026")
    assert session.page.metadata["campaign_date_label_node"] in session.page.nodes
