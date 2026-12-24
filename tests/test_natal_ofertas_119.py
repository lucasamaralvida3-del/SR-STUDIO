"""Beta 1.19: Fim de Semana · Natal de Ofertas, com o Papai Noel no canto da capa e outro na página de um produto."""
from __future__ import annotations

import pytest
from test_personagem_118 import _boxes, _codes, _flyer

from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.flyer_figures import COVER_LIMIT, STRIP_LIMIT, covered, figure_place, page_figure
from srstudio.graphics2.layout_swap import layout_options

NATAL = "fim-de-semana-natal"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


@pytest.mark.parametrize("model", ["original", "grade"])
@pytest.mark.parametrize("count", range(2, 9))
def test_every_cover_leaves_santa_free(model, count):
    session, router = _flyer(NATAL, count, model=model)
    page = session.document.pages[0]
    assert len(session.document.pages) == 1 and figure_place(page) == "corner"
    assert _codes(session) == [str(i) for i in range(count)]
    boxes = _boxes(page, strip=True)
    assert covered(page_figure(page), boxes) <= COVER_LIMIT
    assert all(box.x >= 0 and box.right <= 1080.5 and box.bottom <= 1297 for box in boxes)
    assert router.dispatch({"name": "undo"}).ok


@pytest.mark.parametrize("total", range(9, 60))
def test_pages_follow_the_original_with_a_light_cover(total):
    session, _router = _flyer(NATAL, total, model="original")
    pages = session.document.pages
    assert _codes(session) == [str(i) for i in range(total)]
    assert 3 <= len(pages[0].slots) <= 8 and figure_place(pages[0]) == "corner"
    assert all(len(page.slots) > 1 and not page_figure(page) for page in pages[1:])


def test_original_deck_has_the_same_pages():
    """3 na capa, produto único com o Papai Noel espiando e as outras com a caixa branca à direita."""
    session, _router = _flyer(NATAL, 22, stars=(0,), model="original")
    pages = session.document.pages
    assert [len(page.slots) for page in pages] == [3, 1, 11, 7]
    assert [figure_place(page) for page in pages] == ["corner", "side", "", ""]
    assert pages[1].metadata["campaign_figure_asset"] == f"ref:{NATAL}:figure-single"
    assert [page.metadata["campaign_background_asset"].rpartition(":")[2] for page in pages] == [
        "background-figure", "background", "background-multi", "background-multi"]


@pytest.mark.parametrize("count", [3, 4, 5, 7, 8])
def test_changing_the_layout_never_runs_over_santa(count):
    session, router = _flyer(NATAL, count, model="original")
    options = [row["id"] for row in layout_options(session.page)["layouts"]]
    assert f"sr:{count}" in options
    for layout in options:
        assert router.dispatch({"name": "swap_page_layout", "layout_id": layout}).ok, layout
        assert covered(page_figure(session.page), _boxes(session.page, strip=True)) <= STRIP_LIMIT, layout


def test_changing_a_full_page_to_this_theme_splits_it():
    session, router = _flyer("quarta-cafe", 11, model="original")
    assert router.dispatch({"name": "change_campaign", "campaign_id": NATAL}).ok
    assert [len(page.slots) for page in session.document.pages] == [3, 8]
    assert _codes(session) == [str(i) for i in range(11)]
    assert covered(page_figure(session.document.pages[0]), _boxes(session.document.pages[0])) <= COVER_LIMIT
    assert router.dispatch({"name": "undo"}).ok
    assert len(session.document.pages) == 1


def test_categories_use_a_single_cover():
    session, router = _flyer(NATAL, 40, model="original", by_category=True)
    assert [bool(page_figure(page)) for page in session.document.pages].count(True) == 1 and page_figure(session.document.pages[0])
    assert _codes(session) == [str(i) for i in range(40)]


@pytest.mark.parametrize("layout", ["sr:11", "sr:5", "sr:1"])
def test_library_layout_on_the_cover(layout):
    session, router = _flyer(NATAL, 5, model="original")
    assert router.dispatch({"name": "apply_library_layout", "layout_id": layout}).ok
    assert _codes(session) == [str(i) for i in range(5)]


@pytest.mark.parametrize("source, campaign", [
    ("FIM DE SEMANA NATAL.xlsx", NATAL), ("NATAL DE OFERTAS.xlsx", NATAL), ("Natal Economia.xlsx", "natal-economia"),
    ("NATAL.xlsx", "natal-economia"), ("QUARTA CAFE NATAL.xlsx", "quarta-cafe-natal"), ("OFERTAS FIM DE SEMANA.xlsx", "ofertas-fim-de-semana")])
def test_file_name(source, campaign):
    assert ref.suggest_campaign([], source) == campaign
