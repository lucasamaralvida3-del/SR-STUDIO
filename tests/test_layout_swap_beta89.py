"""Trocar só o layout da página e reconhecer enunciados da tela de Cartazes."""
from __future__ import annotations

import pytest
from PIL import Image
from test_photo_clearance import _flyer
from test_sheet_sections_beta88 import BLOCKS, HEADER, _sheet, isolated_home  # noqa: F401

from srstudio.core.models import StudioProject
from srstudio.graphics2.auto_promotion import HighlightStore
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.compat import from_studio_project
from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
from srstudio.graphics2.layout_swap import _compositions, _legible, layout_options, plan_cells
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession
from srstudio.posters.importers import PromotionWorkbookImporter


def _from_posters(path):
    project = StudioProject(name="Loja")
    project.products = PromotionWorkbookImporter().import_file(path).products
    return ItemSlotCommandRouter(GraphicsSession(from_studio_project(project)))


def test_sheet_opened_in_the_posters_screen_keeps_its_sections(tmp_path) -> None:
    router = _from_posters(_sheet(tmp_path / "limpeza.xlsx"))
    payload = router.dispatch({"name": "preview_reference_promotion"}).payload
    assert [(s["label"], s["count"]) for s in payload["sections"]] == [("Limpeza", 7), ("Economia", 9), ("Cervejas", 4)]
    assert [s["campaign_id"] for s in payload["sections"]][1:] == ["ofertas-economia", "ofertas-bebidas"]
    assert payload["city"] == "santa-juliana" and not payload["left_out"]


def test_posters_sheet_also_starts_without_the_stars_of_the_previous_one(tmp_path) -> None:
    first, second = _sheet(tmp_path / "a.xlsx"), _sheet(tmp_path / "b.xlsx")
    _from_posters(first)
    HighlightStore().set("100", True)
    _from_posters(first)
    assert HighlightStore().codes() == {"100"}
    _from_posters(second)
    assert HighlightStore().codes() == set()


def test_posters_sheet_warns_about_products_without_promotion(tmp_path) -> None:
    rows = [(1, "KG", "CARNE SEM PROMO", 30, None, None), (2, "KG", "CARNE COM PROMO", 30, 25, None)]
    router = _from_posters(_sheet(tmp_path / "q.xlsx", (("OFERTA QUINTA FILÉ 17/12/2026", HEADER, rows), BLOCKS[2])))
    assert router.dispatch({"name": "preview_reference_promotion"}).payload["left_out"] == ["CARNE SEM PROMO"]


def _state(page):
    return [(s.product_id, page.node(s.node_by_role["price_reais"]).text, page.node(s.node_by_role["price_cents"]).text,
             page.node(s.node_by_role["image"]).asset_id) for s in page.slots.values()]


def _art(page):
    return {i: n.transform.x for i, n in page.nodes.items() if not n.metadata.get("manual_item_slot_child") and (
        n.metadata.get("campaign_art") or n.metadata.get("reference_flyer") and n.kind.value == "text" and not n.parent_id)}


@pytest.mark.parametrize("count", (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11))
def test_every_layout_keeps_art_products_and_photos(count: int) -> None:
    session = _flyer(count)
    router = ItemSlotCommandRouter(session)
    before, art = _state(session.page), _art(session.page)
    assert art
    options = layout_options(session.page)
    assert options["count"] == count and options["layouts"]
    for option in options["layouts"]:
        result = router.dispatch({"name": "swap_page_layout", "layout_id": option["id"], "page_id": session.page.id})
        assert result.ok, (option["id"], result.message)
        page = session.page
        assert _state(page) == before and _art(page) == art
        assert all(set(s.node_by_role.values()) <= set(page.nodes) for s in page.slots.values())
        assert all(n.parent_id in page.nodes for n in page.nodes.values() if n.parent_id)
        assert router.dispatch({"name": "undo"}).ok
        assert _state(session.page) == before


def test_layouts_fill_the_page_without_overlap() -> None:
    for count in range(1, 17):
        page = _flyer(min(count, 11)).page
        for kit in _compositions(count):
            cells = plan_cells(page, kit.id)
            if not _legible(cells):
                continue
            assert len(cells) == count
            rects = [c["rect"] for c in cells]
            assert all(r.x >= -1 and r.right <= 1081 and r.y >= 440 and r.bottom <= 1290 for r in rects), kit.id
            for i, a in enumerate(rects):
                for b in rects[i + 1:]:
                    assert min(a.right, b.right) - max(a.x, b.x) <= 1 or min(a.bottom, b.bottom) - max(a.y, b.y) <= 1, kit.id


def test_edited_name_price_and_photo_go_along(tmp_path) -> None:
    session = _flyer(6)
    router = ItemSlotCommandRouter(session)
    slot = next(iter(session.page.slots.values()))
    assert router.dispatch({"name": "update_product_data", "product_id": slot.product_id, "cascade": True,
                            "changes": {"price": "7,25"}}).ok
    assert router.dispatch({"name": "edit_text", "node_id": slot.node_by_role["name"], "text": "NOME NOVO"}).ok
    photo = tmp_path / "minha.png"
    Image.new("RGB", (300, 200), "#AA2200").save(photo)
    assert router.dispatch({"name": "replace_image", "node_id": slot.node_by_role["image"], "source": str(photo)}).ok
    asset = session.page.node(slot.node_by_role["image"]).asset_id
    option = next(o for o in layout_options(session.page)["layouts"] if o["id"].startswith("kit:"))
    assert router.dispatch({"name": "swap_page_layout", "layout_id": option["id"]}).ok
    page = session.page
    moved = next(s for s in page.slots.values() if s.product_id == slot.product_id)
    assert " ".join(page.node(moved.node_by_role["name"]).text.split()) == "NOME NOVO"
    assert page.node(moved.node_by_role["price_reais"]).text == "7"
    assert "25" in page.node(moved.node_by_role["price_cents"]).text
    assert page.node(moved.node_by_role["image"]).asset_id == asset


def test_other_pages_are_untouched_and_wrong_layouts_are_refused(tmp_path) -> None:
    router = ItemSlotCommandRouter(GraphicsSession(GraphicsDocument()))
    assert router.dispatch({"name": "import_product_catalog", "path": str(_sheet(tmp_path / "a.xlsx"))}).ok
    assert router.dispatch({"name": "apply_reference_promotion", "by_section": True, "model": "original"}).ok
    pages = router.session.document.pages
    others = {p.id: _state(p) for p in pages[1:]}
    first = pages[1].id
    option = layout_options(pages[1])["layouts"][-1]
    assert router.dispatch({"name": "swap_page_layout", "layout_id": option["id"], "page_id": first}).ok
    assert {p.id: _state(p) for p in router.session.document.pages[1:]} == others
    for wrong in ("kit:1L:2-2:5", "kit:9X:1:1", "sr:40", "", "pptx:nada"):
        assert not router.dispatch({"name": "swap_page_layout", "layout_id": wrong, "page_id": first}).ok
    assert not GraphicsCommandRouter(GraphicsSession(GraphicsDocument())).dispatch(
        {"name": "swap_page_layout", "layout_id": "sr:3"}).ok


def test_learned_backgrounds_also_change_layout(tmp_path) -> None:
    router = ItemSlotCommandRouter(GraphicsSession(GraphicsDocument()))
    assert router.dispatch({"name": "import_product_catalog", "path": str(_sheet(tmp_path / "a.xlsx", BLOCKS[:1]))}).ok
    assert router.dispatch({"name": "apply_reference_promotion", "campaign_id": "limpeza", "model": "original"}).ok
    page = router.session.page
    before = _state(page)
    for option in layout_options(page)["layouts"]:
        assert router.dispatch({"name": "swap_page_layout", "layout_id": option["id"]}).ok
        assert _state(router.session.page) == before
        assert router.dispatch({"name": "undo"}).ok
