"""Beta 1.18: Quarta Café com Pão de Natal; a página com personagem abre o encarte e as ofertas não o cobrem."""
from __future__ import annotations

import copy

import pytest

from srstudio.graphics2 import layout_memory as memory
from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.flyer_figures import COVER_LIMIT, covered, free_areas, layout_figure, opens_flyer, page_figure
from srstudio.graphics2.layout_swap import _offer_bounds, layout_options
from srstudio.graphics2.model import GraphicsDocument, Rect
from srstudio.graphics2.operations import GraphicsSession

NATAL = "quarta-cafe-natal"
WITH_FIGURE = [key for key, value in memory._memory().items() if any(opens_flyer(item) for item in value["layouts"])]


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


def _flyer(campaign: str, count: int, stars: tuple[int, ...] = (), **options):
    from srstudio.graphics2.auto_promotion import HighlightStore
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [
        {"id": str(i), "code": f"c{i}", "name": f"PRODUTO {i}", "price": i + 2.99, "unit": "UN"} for i in range(count)]
    for index in stars:
        HighlightStore().set(f"c{index}", True)
    router = GraphicsCommandRouter(session)
    result = router.dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, **options})
    assert result.ok, result.message
    return session, router


def _boxes(page, *, strip: bool = False) -> list[Rect]:
    return [page.node(slot.metadata["root_node_id"]).rect for slot in page.slots.values()
            if strip or slot.metadata[ref.STYLE_KEY] not in ("strip", "grid-strip")]


def _codes(session) -> list[str]:
    return sorted((s.product_id for p in session.document.pages for s in p.slots.values() if s.product_id), key=int)


def test_every_campaign_with_figure_is_known():
    assert len(WITH_FIGURE) == 20  # Volta às Aulas, laranja e verde (1.42); açougueiro da tábua (1.45)
    layouts = {item["id"]: item for value in memory._memory().values() for item in value["layouts"]}
    from srstudio.graphics2.flyer_figures import _learned_figures
    zones, untitled = _learned_figures()
    assert set(zones) <= set(layouts) and untitled <= set(zones)
    for rows in zones.values():
        assert all(z.x >= 0 and z.y >= 0 and z.right <= 1080 and z.bottom <= 1350 and z.width > 0 and z.height > 0 for z in rows)


@pytest.mark.parametrize("campaign", WITH_FIGURE)
def test_figure_page_always_opens_and_no_product_is_lost(campaign):
    for total in range(2, 46):
        codes = [str(i) for i in range(total)]
        plan = memory.plan_learned_pages(campaign, codes)
        assert layout_figure(plan[0]["layout"]) and plan[0]["count"] > 1, total
        assert sorted((c for page in plan for c in page["product_ids"]), key=int) == codes
    plan = memory.plan_learned_pages(campaign, [str(i) for i in range(1, 20)], ["0"])
    assert plan[0]["count"] > 1 and layout_figure(plan[0]["layout"])
    single = memory.plan_learned_pages(campaign, ["0"])
    assert [page["product_ids"] for page in single] == [["0"]]


@pytest.mark.parametrize("campaign", WITH_FIGURE)
@pytest.mark.parametrize("count", [2, 6, 13])
def test_learned_flyer_opens_with_figure_and_undoes(campaign, count):
    session, router = _flyer(campaign, count)
    page = session.document.pages[0]
    assert page_figure(page) and _codes(session) == [str(i) for i in range(count)]
    assert sum(1 for slot in page.slots.values() if slot.product_id) > 1
    assert router.dispatch({"name": "undo"}).ok
    assert not any(p.slots for p in session.document.pages)


def test_categories_keep_a_single_cover_in_front():
    session, _router = _flyer("cafe-quentinho", 30, stars=(0, 1), by_category=True)
    assert page_figure(session.document.pages[0]) and len(session.document.pages[0].slots) > 1


@pytest.mark.parametrize("model", ["original", "grade"])
@pytest.mark.parametrize("count", range(2, 12))
def test_christmas_cover_leaves_santa_free(model, count):
    session, _router = _flyer(NATAL, count, model=model)
    page = session.document.pages[0]
    figure = page_figure(page)
    assert figure and _codes(session) == [str(i) for i in range(count)]
    assert covered(figure, _boxes(page)) <= COVER_LIMIT
    for box in _boxes(page, strip=True):
        assert box.x >= 0 and box.right <= 1080.5 and box.bottom <= 1296
    boxes = _boxes(page)
    for index, one in enumerate(boxes):
        for other in boxes[index + 1:]:
            wide = min(one.right, other.right) - max(one.x, other.x)
            tall = min(one.bottom, other.bottom) - max(one.y, other.y)
            assert min(wide, tall) < 40  # a caixa do destaque inclui a área vazia em volta da foto


def test_santa_is_only_on_the_cover_and_on_single_pages():
    session, _router = _flyer(NATAL, 27, stars=(3,), model="original")
    pages = session.document.pages
    assert [len(page.slots) for page in pages] == [8, 1, 11, 7]
    assert [bool(page_figure(page)) for page in pages] == [True, True, False, False]
    assert pages[0].metadata["campaign_background_asset"] == f"ref:{NATAL}:background-figure"
    figure = pages[0].node(pages[0].metadata["campaign_figure_node"])
    seal = pages[0].node(pages[0].metadata["campaign_seal_node"])
    assert seal.z_index < figure.z_index < min(node.z_index for node in pages[0].nodes.values()
                                               if node.metadata.get("manual_item_slot_child"))


def test_preview_matches_what_is_built():
    session, router = _flyer(NATAL, 27, stars=(3,), model="original")
    built = [[slot.product_id for slot in page.slots.values()] for page in session.document.pages]
    preview = router.dispatch({"name": "preview_reference_promotion", "campaign_id": NATAL}).payload
    assert [page["product_ids"] for page in preview["cover_pages"][NATAL]["all"]["original"]] == built
    assert "quarta-cafe" not in preview["cover_pages"]
    assert preview["cover_pages"][NATAL]["all"]["original"][0]["preview"] != preview["previews"][NATAL]


@pytest.mark.parametrize("campaign, count", [(NATAL, 3), (NATAL, 4), (NATAL, 8), (NATAL, 9), ("cafe-quentinho", 5),
                                             ("quinta-do-file", 8), ("terca-verde-hortifruti", 4), ("natal-economia", 4),
                                             ("ano-novo", 8), ("hohoho-ofertas", 4)])
def test_changing_the_layout_respects_the_figure(campaign, count):
    session, router = _flyer(campaign, count, model="original")
    page = session.document.pages[0]
    session.document.active_page_id = page.id
    kits = [row["id"] for row in layout_options(page)["layouts"] if row["id"].startswith("kit:")]
    for layout in kits:
        assert router.dispatch({"name": "swap_page_layout", "layout_id": layout}).ok, layout
        assert covered(page_figure(session.page), _boxes(session.page)) <= COVER_LIMIT, layout
        assert page_figure(session.page)


def test_moving_or_hiding_santa_frees_the_space():
    session, _router = _flyer(NATAL, 4, model="original")
    page = session.page
    node = page.node(page.metadata["campaign_figure_node"])
    before = page_figure(page)
    node.transform.x -= 100
    assert page_figure(page)[0].x == pytest.approx(before[0].x - 100)
    node.visible = False
    assert page_figure(page) == [] and ref.page_layouts(page) is ref.LAYOUTS


def test_changing_the_campaign_puts_the_figure_on_the_first_page():
    session, router = _flyer("quarta-cafe", 24, model="original")
    assert router.dispatch({"name": "change_campaign", "campaign_id": NATAL}).ok
    assert [bool(page_figure(page)) for page in session.document.pages] == [True, False, False]
    assert router.dispatch({"name": "change_campaign", "campaign_id": "quarta-cafe"}).ok
    assert not any(node.metadata.get("campaign_art") == "figure" for page in session.document.pages for node in page.nodes.values())
    assert router.dispatch({"name": "change_campaign", "campaign_id": "cafe-quentinho"}).ok
    assert page_figure(session.document.pages[0]) and _codes(session) == [str(i) for i in range(24)]


def test_a_page_with_figure_still_accepts_one_more_product():
    session, router = _flyer("limpeza", 7)
    session.document.metadata["products"].append({"id": "7", "code": "c7", "name": "PEPINO", "price": 3, "unit": "KG"})
    assert router.dispatch({"name": "send_to_page", "page_id": session.document.pages[0].id, "product_id": "7"}).ok
    assert _codes(session) == [str(i) for i in range(8)]


def test_free_areas_never_touch_the_figure():
    figure = [Rect(800, 400, 200, 300), Rect(700, 700, 380, 300)]
    areas = free_areas(Rect(30, 300, 1020, 900), figure)
    assert areas and all(covered(figure, [area]) < .12 for area in areas)
    assert free_areas(Rect(0, 0, 100, 100), figure) == [Rect(0, 0, 100, 100)]


def test_decoration_saved_with_an_offer_does_not_widen_the_page():
    layout = next(item for item in memory._memory()["pescados"]["layouts"] if item["id"] == "pescados-1")
    assert min(_offer_bounds(copy.deepcopy(spec)).y for spec in layout["slots"]) > 380


def test_new_year_woman_stays_when_the_layout_changes():
    layout = next(item for item in memory._memory()["ano-novo"]["layouts"] if item["id"] == "ano-novo-3")
    assert any(item["rect"][2] > 400 and item["rect"][3] > 500 for item in layout["overlays"])


def test_file_name_picks_the_christmas_coffee():
    assert ref.suggest_campaign([], "QUARTA CAFÉ COM PÃO NATAL.xlsx") == NATAL
    assert ref.suggest_campaign([], "QUARTA CAFÉ COM PÃO.xlsx") == "quarta-cafe"
    assert ref.suggest_campaign([], "Natal Economia.xlsx") == "natal-economia"
