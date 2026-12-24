"""Beta 1.33: Quinta Filé · Natal; Papai Noel espiando na capa e na página de um produto."""
from __future__ import annotations

import pytest
from test_personagem_118 import _boxes, _codes, _flyer

from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.flyer_figures import COVER_LIMIT, STRIP_LIMIT, covered, figure_place, page_figure
from srstudio.graphics2.layout_swap import layout_options

NATAL = "quinta-file-natal"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


@pytest.mark.parametrize("model", ["original", "grade"])
@pytest.mark.parametrize("count", range(2, 11))
def test_every_cover_leaves_santa_free(model, count):
    session, router = _flyer(NATAL, count, model=model)
    page = session.document.pages[0]
    assert len(session.document.pages) == (2 if model == "grade" and count > 8 else 1) and figure_place(page) == "peek"
    assert _codes(session) == [str(i) for i in range(count)]
    assert covered(page_figure(page), _boxes(page)) <= COVER_LIMIT
    assert all(box.x >= 0 and box.right <= 1080.5 and box.bottom <= 1297 for box in _boxes(page, strip=True))
    assert router.dispatch({"name": "undo"}).ok


@pytest.mark.parametrize("model", ["original", "grade"])
def test_single_product_page_has_santa_and_the_usual_plate(model):
    session, router = _flyer(NATAL, 1, model=model, date="21 A 23/12/2026")
    page = session.document.pages[0]
    slot = next(iter(page.slots.values()))
    assert page.metadata["campaign_background_asset"].endswith(":background-multi" if model == "grade" else ":background")
    assert figure_place(page) == "peek"
    plate = next(page.node(i) for i in slot.metadata["decorative_nodes"] if page.node(i).name == "Plaqueta de preço")
    assert plate.opacity == 1  # diferente do Açougue de Natal, aqui a plaqueta aparece
    plate = plate.rect
    if model == "original":
        assert abs(plate.x - 718) < 12 and abs(plate.y - 1072) < 12
    assert covered(page_figure(page), [plate]) <= COVER_LIMIT
    assert router.dispatch({"name": "undo"}).ok


def test_original_deck_has_the_same_pages():
    """8 na capa, 10 na segunda e o produto com estrela sozinho; na capa o selo fica um pouco mais baixo."""
    session, _router = _flyer(NATAL, 19, stars=(0,), model="original")
    pages = session.document.pages
    assert sorted(len(page.slots) for page in pages) == [1, 8, 10] and len(pages[0].slots) == 8
    assert sorted(figure_place(page) for page in pages) == ["", "peek", "peek"] and figure_place(pages[0]) == "peek"
    assert [page.metadata["campaign_background_asset"].rpartition(":")[2] for page in pages] == [
        "background-figure", "background", "background-multi"]
    assert _codes(session) == [str(i) for i in range(19)]
    seals = [page.node(page.metadata["campaign_seal_node"]).rect.y for page in pages]
    assert abs(seals[0] - 71.1) < 1 and all(abs(y - 45.6) < 1 for y in seals[1:])


@pytest.mark.parametrize("total", range(11, 50))
def test_no_product_is_lost_and_santa_is_only_on_the_cover(total):
    session, _router = _flyer(NATAL, total, model="original")
    pages = session.document.pages
    assert _codes(session) == [str(i) for i in range(total)] and figure_place(pages[0]) == "peek"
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
    session, router = _flyer("quinta-file", 12, stars=(0,), model="original")
    assert router.dispatch({"name": "change_campaign", "campaign_id": NATAL}).ok
    assert "peek" in {figure_place(page) for page in session.document.pages}
    assert router.dispatch({"name": "change_campaign", "campaign_id": "quinta-file"}).ok
    assert _codes(session) == [str(i) for i in range(12)]
    assert not any(page_figure(page) for page in session.document.pages)


@pytest.mark.parametrize("source, campaign", [
    ("QUINTA FILÉ NATAL.xlsx", NATAL), ("QUINTA FILE DE NATAL 24-12.xlsx", NATAL), ("QUINTA AÇOUGUE NATAL.xlsx", NATAL),
    ("AÇOUGUE NATAL.xlsx", "ofertas-acougue-natal"), ("QUARTA CAFÉ NATAL.xlsx", "quarta-cafe-natal"), ("QUINTA FILÉ.xlsx", "quinta-file")])
def test_file_name(source, campaign):
    assert ref.suggest_campaign([], source) == campaign
