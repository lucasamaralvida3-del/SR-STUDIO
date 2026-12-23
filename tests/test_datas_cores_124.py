"""Beta 1.24: data grande, cor que dá para ler, página cheia, nome legível e a TV com uma ou duas ofertas."""
from __future__ import annotations

import pytest
from test_sheet_sections_beta88 import isolated_home  # noqa: F401

from srstudio.graphics2 import date_plate, layout_memory, reference_flyers, slot_inks, tv_layouts
from srstudio.graphics2.campaign_change import campaign_gallery, change_campaign
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.contrast import LEAST, contrast, ink_on
from srstudio.graphics2.model import GraphicsDocument, NodeKind
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.short_names import LEGIBLE, fit_legible, shorter
from srstudio.graphics2.wall_export import ART_W, TV

CAMPAIGNS = [row["id"] for row in campaign_gallery()]
LONG = "CAFÉ TORRADO E MOÍDO TRADICIONAL EXTRA FORTE PILÃO ALMOFADA 500G"


def flyer(campaign: str, total: int = 14, date: str = "16 A 18/12/2026") -> GraphicsSession:
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [
        {"id": str(i), "code": f"c{i}", "name": LONG if i % 3 == 0 else f"PRODUTO {i}", "price": 1299.90 if i % 3 == 0 else 7.99, "app_price": 6.89,
         "unit": "KG" if i % 4 == 0 else "UN"} for i in range(total)]
    answer = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "city": "santa-juliana", "date": date})
    assert answer.ok, answer.message
    return session


def date_nodes(page):
    return page.node(str(page.metadata.get("campaign_date_node") or "")), page.node(str(page.metadata.get(date_plate.PLATE) or ""))


# ---- Data ------------------------------------------------------------------------
@pytest.mark.parametrize("campaign", CAMPAIGNS)
def test_date_is_big_and_readable_in_every_campaign(campaign) -> None:
    for page in flyer(campaign).document.pages:
        node, plate = date_nodes(page)
        assert node is not None and node.text == "16 A 18/12/2026"
        letter = node.style["font_size"] * .86
        assert letter >= 12, (campaign, letter)  # eram de 4 a 11 px
        if not node.transform.rotation:
            assert 0 <= node.rect.x and node.rect.right <= page.width
        else:  # em pé: a largura da letra vira altura
            middle = node.rect.y + node.rect.height / 2
            assert 0 <= middle - node.rect.width / 2 and middle + node.rect.width / 2 <= page.height
        if plate is not None:
            assert plate.kind is NodeKind.RECT and plate.visible and plate.z_index < node.z_index
            assert contrast(node.style["color"], plate.style["fill"]) >= LEAST, campaign
            box = plate.rect
            assert box.x <= node.rect.x + node.rect.width / 2 <= box.right and box.y <= node.rect.y + node.rect.height / 2 <= box.bottom


def test_date_plate_follows_text_size_and_disappears_without_a_date() -> None:
    page = flyer("terca-verde", 3).document.pages[0]
    wide = date_nodes(page)[1].rect.width
    reference_flyers.set_reference_date(page, "30/12/2026 A 02/01/2027")
    node, plate = date_nodes(page)
    assert plate.rect.width > wide and plate.rect.width <= 178 * 1.45 + 30
    assert node.rect.width <= plate.rect.width + 2
    reference_flyers.set_reference_date(page, "")
    assert not date_nodes(page)[1].visible
    reference_flyers.set_reference_date(page, "16/12/2026")
    assert date_nodes(page)[1].visible and sum(bool(n.metadata.get("campaign_date_plate")) for n in page.nodes.values()) == 1


def test_changing_the_campaign_leaves_no_old_plate_behind() -> None:
    session = flyer("ofertas-bebidas", 5)
    change_campaign(session, "ano-novo")
    for page in session.document.pages:
        plates = [node for node in page.nodes.values() if node.metadata.get("campaign_date_plate")]
        assert [node.id for node in plates] == [page.metadata[date_plate.PLATE]]


def test_every_art_has_its_measure() -> None:
    learned = {layout["id"] for campaign in layout_memory._memory().values() for layout in campaign["layouts"]
               if any(text["role"] == "date" for text in layout["texts"])}
    assert not [key for key in {*learned, *reference_flyers.CAMPAIGN_STYLE} if date_plate.measure_for(key) is None]


# ---- Cores -----------------------------------------------------------------------
@pytest.mark.parametrize("campaign", ["hora-gelada-nova", "ofertas-bebidas", "ofertas-baby", "relampago-nova", "limpeza", "fim-de-ano", "hohoho-ofertas",
                                      "fds-santa-juliana", "ano-novo"])
def test_prices_and_names_can_be_read_on_their_plates(campaign) -> None:
    seen = 0
    for page in flyer(campaign).document.pages:
        for slot in page.slots.values():
            texts, below = slot_inks._nodes(page, slot)
            for node in texts:
                ground = slot_inks.ground_of(node, below) if node.visible and node.text.strip() else ""
                if ground:
                    seen += 1
                    assert contrast(node.style["color"], ground) >= LEAST, (campaign, node.name, node.style["color"], ground)
    assert seen > 40


def test_good_colors_are_left_alone() -> None:
    page = flyer("terca-verde", 7).document.pages[0]
    assert not [node for node in page.nodes.values() if node.metadata.get("ink")]
    assert ink_on("#0A6004", "#FFFFFF") == "#FFFFFF" and ink_on("#C57C49", "#FFFFFF") == "#FFFFFF"
    assert contrast(ink_on("#F6B106", "#FFFFFF"), "#F6B106") >= 4.5


def test_changing_the_theme_color_brings_the_white_back() -> None:
    session = flyer("ofertas-bebidas", 5)
    router, page = GraphicsCommandRouter(session), session.document.pages[0]
    session.document.active_page_id = page.id
    slot = next(iter(page.slots.values()))
    price = page.node(slot.node_by_role["price_reais"])
    assert price.style["color"] != "#FFFFFF"
    from srstudio.graphics2.campaign_tools import apply_slot_theme
    apply_slot_theme(session, "#105594", entire_page=True)
    assert price.style["color"] == "#FFFFFF"
    apply_slot_theme(session, "#F6B106", entire_page=True)
    assert contrast(price.style["color"], "#F6B106") >= LEAST
    assert router.dispatch({"name": "undo"}).ok


# ---- Página cheia e nome legível -------------------------------------------------
def test_christmas_second_page_uses_the_whole_page() -> None:
    page = flyer("natal-economia", 14).document.pages[1]
    shown = [page.node(str(slot.metadata["root_node_id"])).rect for slot in page.slots.values() if slot.product_id]
    assert len(shown) == 10 and max(rect.bottom for rect in shown) > page.height * .7


def test_store_logo_is_not_covered_in_the_weekend_flyers() -> None:
    for campaign, logo in (("fds-ofertao", (590, 660, 760, 750)), ("fds-santa-juliana", (460, 680, 690, 850))):
        for total in range(6, 13):
            page = flyer(campaign, total).document.pages[0]
            if page.metadata.get("layout_memory") not in {"fds-ofertao-3", "fds-santa-juliana-3"}:
                continue
            for slot in page.slots.values():
                rect = page.node(str(slot.metadata["root_node_id"])).rect
                inside = max(0, min(rect.right, logo[2]) - max(rect.x, logo[0])) * max(0, min(rect.bottom, logo[3]) - max(rect.y, logo[1]))
                assert not slot.product_id or inside < .12 * (logo[2] - logo[0]) * (logo[3] - logo[1]), (campaign, total)


def test_long_name_is_shortened_only_when_it_would_be_tiny() -> None:
    names = shorter(LONG)
    assert names[0] == LONG and names[-1] == "CAFÉ TORR. E MOÍDO TRAD. EXTRA FORTE PILÃO ALMOF. 500G"
    assert all("PILÃO" in name and "500G" in name and "CAFÉ" in name for name in names)
    assert fit_legible(LONG, lambda text: ([text], 20.0))[0] == [LONG]
    assert fit_legible(LONG, lambda text: ([text], 600.0 / len(text)))[0] == [names[-1]]
    assert shorter("ÓLEO DE SOJA LIZA 900ML") == ["ÓLEO DE SOJA LIZA 900ML"]


@pytest.mark.parametrize("campaign", CAMPAIGNS)
def test_names_stay_readable_and_the_product_keeps_its_name(campaign) -> None:
    session = flyer(campaign)
    for page in session.document.pages:
        for slot in page.slots.values():
            if slot.product_id:
                assert page.node(slot.node_by_role["name"]).style["font_size"] >= 9, campaign  # chegava a 7,3
                assert slot.metadata["product_snapshot"]["name"] in {LONG, f"PRODUTO {slot.product_id}"}
    assert LEGIBLE == 12


# ---- TV com poucas ofertas -------------------------------------------------------
@pytest.mark.parametrize("layout", list(tv_layouts.LAYOUTS))
def test_few_offers_show_the_art_once(layout) -> None:
    for count in (1, 2):
        plan = tv_layouts.plan_of(layout, count)
        assert plan.arts == [(TV - ART_W) // 2]
        screens = [int((spot.rect.x + spot.rect.width / 2) // TV) for spot in plan.spots]
        assert screens == [0, 1, 2] and {spot.item for spot in plan.spots} == set(range(count))
        assert [spot.kind for spot in plan.spots] == ["hero", "big", "price" if count == 1 else "big"]
    assert len(tv_layouts.plan_of(layout, 3).spots) >= 3
