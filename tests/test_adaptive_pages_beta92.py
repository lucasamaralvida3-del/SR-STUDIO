"""Setores pequenos juntos e produto levado de uma página para outra com layout adaptado."""
from __future__ import annotations

import pytest
from PIL import Image
from test_photo_clearance import _flyer
from test_sheet_sections_beta88 import _sheet, isolated_home  # noqa: F401

from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
from srstudio.graphics2.layout_swap import layout_options
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.product_categories import MIN_GROUP, original_pages, plan_by_category, split_by_category


def _items(**groups):
    names = {"acougue": "ACÉM BOVINO", "frios": "LASANHA SEARA", "padaria": "PÃO DE ALHO", "hortifruti": "MANDIOCA",
             "bebidas": "CERVEJA", "limpeza": "DETERGENTE", "higiene": "SABONETE", "cesta": "ARROZ", "casa": "BALDE"}
    return [{"id": f"{key}{i}", "name": f"{names[key]} {i}"} for key, amount in groups.items() for i in range(amount)]


def _split(**groups):
    products = _items(**groups)
    return split_by_category(products, [p["id"] for p in products])


def test_small_sectors_join_the_most_similar_one() -> None:
    assert [(g["label"], len(g["ids"])) for g in _split(acougue=12, frios=3, padaria=1, hortifruti=1, bebidas=8)] == [
        ("Bebidas", 8), ("Outras ofertas", 17)]
    assert [g["label"] for g in _split(higiene=3, limpeza=9, bebidas=7)] == ["Limpeza e higiene", "Bebidas"]
    assert [g["label"] for g in _split(higiene=7, limpeza=9)] == ["Higiene", "Limpeza"]
    assert [g["label"] for g in _split(frios=2)] == ["Frios e laticínios"]


@pytest.mark.parametrize("groups", (dict(acougue=23, frios=3, padaria=1, hortifruti=1, bebidas=8), dict(cesta=31, casa=1, frios=2),
                                    dict(higiene=1, limpeza=1, bebidas=1, acougue=1, frios=1, padaria=1, casa=1)))
def test_no_page_is_left_with_a_handful_of_products(groups) -> None:
    found = _split(**groups)
    assert all(len(group["ids"]) >= MIN_GROUP for group in found)
    pages = plan_by_category(found, set(), original_pages)
    assert all(page["count"] >= MIN_GROUP for page in pages)
    assert sorted(code for page in pages for code in page["product_ids"]) == sorted(p["id"] for p in _items(**groups))


def test_pages_are_named_after_what_they_show() -> None:
    pages = plan_by_category(_split(acougue=23, frios=3), set(), original_pages)
    assert [page["label"] for page in pages] == ["Açougue", "Açougue · continuação", "Açougue e frios"]


def _book(model="original", counts=(8, 5)):
    """Encarte com páginas do mesmo conjunto, como sai da montagem."""
    session = GraphicsSession(GraphicsDocument())
    from test_photo_clearance import NAMES
    total = sum(counts)
    session.document.metadata["products"] = [
        {"id": str(i), "code": f"P{i}", "name": f"{NAMES[i % len(NAMES)]} {i}", "price": 3.5 + i, "unit": "UN",
         "metadata": {"section": "OFERTAS DA ECONOMIA" if i < counts[0] else "OFERTAS DA LIMPEZA",
                      "section_number": int(i >= counts[0])}} for i in range(total)]
    router = ItemSlotCommandRouter(session)
    result = router.dispatch({"name": "apply_reference_promotion", "by_section": True, "model": model, "sections": [
        {"key": "0:economia", "campaign_id": "ofertas-economia"}, {"key": "1:limpeza", "campaign_id": "ofertas-limpeza"}]})
    assert result.ok, result.message
    assert [len(p.slots) for p in session.document.pages] == list(counts)
    return session, router


def _ids(page):
    return [slot.product_id for slot in page.slots.values() if slot.product_id]


def _sound(page):
    assert all(set(slot.node_by_role.values()) <= set(page.nodes) for slot in page.slots.values())
    assert all(node.parent_id in page.nodes for node in page.nodes.values() if node.parent_id)
    assert all(slot.product_id for slot in page.slots.values())


@pytest.mark.parametrize("model", ("original", "grade"))
def test_moving_a_product_adapts_both_pages_in_one_undo(model) -> None:
    session, router = _book(model)
    before = session.document.to_dict()
    first, second = session.document.pages
    art = {i for i, n in second.nodes.items() if n.metadata.get("campaign_art")}
    result = router.dispatch({"name": "send_to_page", "product_id": "2", "page_id": second.id})
    assert result.ok, result.message
    first, second = session.document.pages
    assert _ids(first) == ["0", "1", "3", "4", "5", "6", "7"] and _ids(second) == ["8", "9", "10", "11", "12", "2"]
    assert len(first.slots) == 7 and len(second.slots) == 6 and art <= set(second.nodes)
    assert session.document.active_page_id == second.id
    _sound(first)
    _sound(second)
    assert "6 produtos" in result.message
    styles = {str(s.metadata["reference_style"]).startswith("grid") for s in second.slots.values()}
    assert styles == {model == "grade"}  # a página continua no próprio modelo
    assert router.dispatch({"name": "undo"}).ok and session.document.to_dict() == before


def test_the_layout_family_chosen_by_the_user_is_kept() -> None:
    session, router = _book()
    page = session.document.pages[1]
    assert router.dispatch({"name": "swap_page_layout", "layout_id": "kit:1R:1:3", "page_id": page.id}).ok
    assert router.dispatch({"name": "send_to_page", "product_id": "0", "page_id": page.id}).ok
    layout = session.document.page(page.id).metadata["reference_layout"]["layout"]
    assert layout.startswith("kit:1R:")


def test_edited_photo_name_and_price_travel_with_the_product(tmp_path) -> None:
    session, router = _book()
    first, second = session.document.pages
    session.document.active_page_id = first.id
    slot = next(iter(first.slots.values()))
    photo = tmp_path / "minha.png"
    Image.new("RGB", (300, 200), "#AA2200").save(photo)
    assert router.dispatch({"name": "replace_image", "node_id": slot.node_by_role["image"], "source": str(photo)}).ok
    assert router.dispatch({"name": "edit_text", "node_id": slot.node_by_role["name"], "text": "NOME NOVO"}).ok
    asset = session.page.node(slot.node_by_role["image"]).asset_id
    assert router.dispatch({"name": "send_to_page", "slot_id": slot.id, "page_id": second.id}).ok
    page = session.page
    moved = next(s for s in page.slots.values() if s.product_id == slot.product_id)
    assert page.node(moved.node_by_role["image"]).asset_id == asset
    assert page.node(moved.node_by_role["name"]).text.replace("\n", " ") == "NOME NOVO"


def test_last_product_takes_its_empty_page_away() -> None:
    session, router = _book(counts=(6, 1))
    first, second = session.document.pages
    result = router.dispatch({"name": "send_to_page", "product_id": "6", "page_id": first.id})
    assert result.ok and len(session.document.pages) == 1 and len(_ids(session.page)) == 7
    assert "saiu do encarte" in result.message
    assert router.dispatch({"name": "undo"}).ok and len(session.document.pages) == 2


def test_drop_on_the_background_adds_and_on_an_offer_still_swaps() -> None:
    session, router = _book()
    second = session.document.pages[1]
    session.document.active_page_id = second.id
    assert not router.dispatch({"name": "drop_product", "product_id": "0", "x": 540, "y": 60}).ok
    assert router.dispatch({"name": "drop_product", "product_id": "0", "x": 540, "y": 60, "adapt": True}).ok
    assert len(_ids(session.page)) == 6
    card = next(s for s in session.page.slots.values() if s.metadata["reference_style"] == "card")
    frame, leaving = session.page.node(card.metadata["root_node_id"]).rect, card.product_id
    result = router.dispatch({"name": "drop_product", "product_id": "1", "adapt": True, "x": frame.x + frame.width / 2,
                              "y": frame.y + frame.height / 2})
    assert result.ok and result.payload["displaced_id"] == leaving


def test_removing_closes_the_gap_and_empty_slots_are_used_first() -> None:
    session, router = _book()
    first, second = session.document.pages
    slot = list(first.slots.values())[3]
    result = router.dispatch({"name": "remove_from_page", "slot_id": slot.id})
    assert result.ok and len(first.slots) == 7 and slot.product_id not in _ids(first)
    _sound(session.document.pages[0])
    # Vaga aberta por uma troca: o produto entra nela e nada mais sai do lugar.
    from srstudio.graphics2.reference_flyers import release_reference_slot
    page = session.document.pages[1]
    gap = list(page.slots.values())[2]
    release_reference_slot(session, page, gap)
    places = {s.id: page.node(s.metadata["root_node_id"]).transform.x for s in page.slots.values()}
    assert router.dispatch({"name": "send_to_page", "product_id": slot.product_id, "page_id": page.id}).ok
    page = session.document.page(page.id)
    assert page.slots[gap.id].product_id == slot.product_id
    assert {s.id: page.node(s.metadata["root_node_id"]).transform.x for s in page.slots.values()} == places


def test_page_grows_until_it_is_full_and_says_so() -> None:
    session, router = _book(counts=(11, 1))
    session.document.metadata["products"] += [
        {"id": f"x{i}", "code": f"x{i}", "name": f"PRODUTO EXTRA {i}", "price": 2 + i, "unit": "UN"} for i in range(12)]
    page_id = session.document.pages[0].id
    for i in range(12):
        result = router.dispatch({"name": "send_to_page", "product_id": f"x{i}", "page_id": page_id})
        page = session.document.page(page_id)
        if not result.ok:
            break
        assert len(page.slots) == 12 + i
        _sound(page)
    assert not result.ok and "máximo" in result.message and len(page.slots) == 17
    assert not router.dispatch({"name": "send_to_page", "product_id": "x0", "page_id": page_id}).ok


def test_learned_campaign_pages_adapt_too(tmp_path) -> None:
    router = ItemSlotCommandRouter(GraphicsSession(GraphicsDocument()))
    assert router.dispatch({"name": "import_product_catalog", "path": str(_sheet(tmp_path / "a.xlsx"))}).ok
    assert router.dispatch({"name": "apply_reference_promotion", "by_section": True, "model": "original"}).ok
    session = router.session
    page = session.document.pages[0]
    amount = len(_ids(page))
    other = _ids(session.document.pages[-1])[0]
    assert router.dispatch({"name": "send_to_page", "product_id": other, "page_id": page.id}).ok
    page = session.document.page(page.id)
    assert len(_ids(page)) == amount + 1
    _sound(page)


def test_page_built_by_hand_keeps_its_arrangement() -> None:
    session = _flyer(4)
    router = ItemSlotCommandRouter(session)
    assert router.dispatch({"name": "add_page"}).ok
    assert router.dispatch({"name": "add_library_slot", "library_id": "sr:card", "x": 250, "y": 300}).ok
    slot = next(iter(session.page.slots.values()))
    assert router.dispatch({"name": "move_product", "slot_id": slot.id, "product_id": "0"}).ok
    root = session.page.slots[slot.id].metadata["root_node_id"]
    place = session.page.node(root).transform.x
    assert router.dispatch({"name": "send_to_page", "product_id": "1", "page_id": session.page.id}).ok
    assert session.page.node(root).transform.x == place and sorted(_ids(session.page)) == ["0", "1"]
    assert layout_options(session.page)["count"] == 2
