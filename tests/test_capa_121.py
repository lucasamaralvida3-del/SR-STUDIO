"""Beta 1.21: a capa com personagem tem sempre a quantidade original, não importa quantos produtos são individuais."""
from __future__ import annotations

import pytest
from test_personagem_118 import _codes, _flyer

from srstudio.graphics2.flyer_figures import figure_place, page_figure
from srstudio.graphics2.product_categories import original_pages

CORNER, SIDE = "fim-de-semana-natal", "quarta-cafe-natal"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


@pytest.mark.parametrize("campaign, size", [(CORNER, 3), (SIDE, 8)])
@pytest.mark.parametrize("stars", range(0, 14))
def test_cover_does_not_change_with_the_individual_products(campaign, size, stars):
    """O caso do encarte de 69 produtos: com 8 individuais a capa saía com 8 cartões em vez de 3."""
    session, _router = _flyer(campaign, 69, stars=tuple(range(stars)), model="original")
    pages = session.document.pages
    assert len(pages[0].slots) == size and page_figure(pages[0])
    assert [len(page.slots) for page in pages[1:1 + stars]] == [1] * stars
    assert all(6 <= len(page.slots) <= 11 for page in pages[1 + stars:])
    assert _codes(session) == [str(i) for i in range(69)]


def test_same_cover_for_every_total():
    for total in range(9, 140):
        codes = [str(i) for i in range(total)]
        pages = original_pages(codes, cover="corner")
        assert pages[0]["count"] == 3 and [c for page in pages for c in page["product_ids"]] == codes
        assert all(page["count"] > 1 for page in pages)
        side = original_pages(codes, cover="side")
        assert side[0]["count"] == (8 if total > 10 else total) and [c for page in side for c in page["product_ids"]] == codes


@pytest.mark.parametrize("common", range(3, 10))
def test_few_common_products_with_individual_ones_keep_the_original_cover(common):
    session, _router = _flyer(CORNER, common + 2, stars=(0, 1), model="original")
    pages = session.document.pages
    assert len(pages[0].slots) == 3 and figure_place(pages[0]) == "corner"
    assert _codes(session) == [str(i) for i in range(common + 2)]


def test_small_flyer_still_fits_on_one_page():
    session, _router = _flyer(CORNER, 7, model="original")
    assert [len(page.slots) for page in session.document.pages] == [7]


@pytest.mark.parametrize("stars", [0, 4, 8])
def test_separating_by_category_keeps_the_cover(stars):
    from srstudio.graphics2.auto_promotion import HighlightStore
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession

    names = ["ARROZ", "FEIJAO", "MACARRAO", "OLEO DE SOJA", "ACUCAR", "CAFE", "DETERGENTE", "SABAO EM PO", "AMACIANTE", "DESINFETANTE",
             "SHAMPOO", "SABONETE", "CREME DENTAL", "PICANHA BOVINA", "FRANGO", "LINGUICA", "CERVEJA", "REFRIGERANTE", "SUCO", "VINHO"]
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [
        {"id": str(i), "code": f"c{i}", "name": f"{names[i % 20]} {i}", "price": i + 2.99, "unit": "UN"} for i in range(60)]
    for index in range(stars):
        HighlightStore().set(f"c{index}", True)
    router = GraphicsCommandRouter(session)
    assert router.dispatch({"name": "apply_reference_promotion", "campaign_id": CORNER, "model": "original", "by_category": True}).ok
    covers = [page for page in session.document.pages if figure_place(page) == "corner"]
    assert [len(page.slots) for page in covers] == [3] and covers[0] is session.document.pages[0]
    assert _codes(session) == [str(i) for i in range(60)]


def test_preview_shows_the_same_pages():
    session, router = _flyer(CORNER, 69, stars=tuple(range(8)), model="original")
    preview = router.dispatch({"name": "preview_reference_promotion", "campaign_id": CORNER}).payload
    assert [page["product_ids"] for page in preview["cover_pages"][CORNER]["all"]["original"]] == [
        [slot.product_id for slot in page.slots.values()] for page in session.document.pages]
