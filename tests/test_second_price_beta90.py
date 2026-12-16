"""Dois preços: o do clube em destaque e a plaquinha "NA PROMOÇÃO", como nos originais."""
from __future__ import annotations

import copy

import pytest
from test_photo_clearance import NAMES, _ink

from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
from srstudio.graphics2.item_slots import refresh_all_item_slots
from srstudio.graphics2.layout_memory import learned_campaigns
from srstudio.graphics2.layout_swap import layout_options
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession

KEYS = ("plate", "label", "currency", "integer", "cents", "unit")


def _two_prices(count: int, campaign: str = "quarta-cafe", model: str = "original", limit: str = ""):
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [
        {"id": str(i), "code": f"P{i}", "name": NAMES[i], "price": 8.87, "app_price": 8.64, "unit": "UN", "cpf_limit": limit}
        for i in range(count)]
    router = ItemSlotCommandRouter(session)
    result = router.dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "model": model})
    assert result.ok, result.message
    return session, router


def _second(page, slot):
    extra = slot.metadata["reference_extra"]
    return {key: page.node(extra[f"second_{key}"]) for key in KEYS if extra.get(f"second_{key}")}


def _shown(page, slot) -> dict[str, str]:
    return {key: node.text for key, node in _second(page, slot).items() if node.visible and key != "plate"}


WANTED = {"label": "NA PROMOÇÃO", "currency": "R$", "integer": "8", "cents": ",87", "unit": "CADA"}


@pytest.mark.parametrize("model", ("original", "grade"))
@pytest.mark.parametrize("count", (1, 2, 3, 4, 7, 9, 10, 11))
def test_second_price_has_its_own_plate(count: int, model: str) -> None:
    session, _router = _two_prices(count, model=model)
    for page in session.document.pages:
        boxes = []
        for slot in page.slots.values():
            assert _shown(page, slot) == WANTED
            assert page.node(slot.node_by_role["price_reais"]).text == "8"
            assert "64" in page.node(slot.node_by_role["price_cents"]).text
            plate = _second(page, slot)["plate"].rect
            assert plate.x >= 0 and plate.right <= page.width and plate.bottom <= page.height
            boxes.append(plate)
            # A plaqueta pode entrar por baixo da principal; as letras das duas nunca se encostam.
            own = [_ink(page.node(slot.node_by_role[r])) for r in ("name", "price_reais", "price_cents", "unit", "currency")]
            small = [_ink(node) for key, node in _second(page, slot).items() if key != "plate"]
            for one in own:
                for two in small:
                    assert min(one.right, two.right) - max(one.x, two.x) <= 2 or \
                        min(one.bottom, two.bottom) - max(one.y, two.y) <= 2, (one, two)
        visible = [str(n.text) for n in page.nodes.values() if n.visible and n.kind.value == "text"]
        assert any("NO CLUBE SR" in text for text in visible)
        assert not any("PROMOÇÃO R$" in text for text in visible)


def test_limit_and_club_stay_inside_the_plate() -> None:
    session, _router = _two_prices(10, limit="6CX")
    page = session.page
    for slot in page.slots.values():
        info = page.node(slot.metadata["reference_extra"]["info"])
        if slot.metadata[ref.STYLE_KEY] == "strip":
            pill = page.node(slot.metadata["reference_extra"]["pill"])
            assert pill.visible and pill.rect.right <= _second(page, slot)["plate"].rect.x + 1
            assert info.text == "NO CLUBE SR" and info.transform.rotation == 90
        else:
            assert info.text == "NO CLUBE SR · LIMITE 6 CX POR CPF"


def test_plate_comes_and_goes_with_the_price_and_survives_everything_else() -> None:
    session, router = _two_prices(11)
    for index in (0, 9):
        slot_id = list(session.page.slots)[index]
        product_id = session.page.slots[slot_id].product_id
        change = {"name": "update_product_data", "product_id": product_id, "cascade": True}
        assert router.dispatch({**change, "changes": {"app_price": ""}}).ok
        page, slot = session.page, session.page.slots[slot_id]
        assert not _shown(page, slot) and not page.node(slot.metadata["reference_extra"]["info"]).visible
        assert router.dispatch({**change, "changes": {"app_price": "7,10", "price": "19,95"}}).ok
        page, slot = session.page, session.page.slots[slot_id]
        assert _shown(page, slot) == {**WANTED, "integer": "19", "cents": ",95"}
        assert router.dispatch({"name": "undo"}).ok and router.dispatch({"name": "undo"}).ok
        assert _shown(session.page, session.page.slots[slot_id]) == WANTED
    restored = GraphicsDocument.from_dict(copy.deepcopy(session.document.to_dict()))
    assert all(_shown(p, s) == WANTED for p in restored.pages for s in p.slots.values())
    assert router.dispatch({"name": "duplicate_page"}).ok
    first, clone = session.document.pages[0], session.page
    assert clone is not first
    ids = {n.id for s in clone.slots.values() for n in _second(clone, s).values()}
    assert len(ids) == 11 * len(KEYS) and not ids & set(first.nodes)
    option = layout_options(session.page)["layouts"][-1]
    assert router.dispatch({"name": "swap_page_layout", "layout_id": option["id"]}).ok
    assert all(_shown(session.page, s) == WANTED for s in session.page.slots.values())


def test_flyers_saved_with_the_old_badge_are_updated_on_open() -> None:
    session, _router = _two_prices(11)
    page = session.page
    for slot in page.slots.values():
        for node in _second(page, slot).values():
            page.remove_node(node.id)
        for key in KEYS:
            slot.metadata["reference_extra"].pop(f"second_{key}")
        slot.metadata.pop("second_price_rect")
    refresh_all_item_slots(session.document)
    assert all(_shown(page, slot) == WANTED for slot in page.slots.values())


@pytest.mark.parametrize("campaign", sorted(learned_campaigns()))
def test_older_campaigns_never_fall_back_to_the_white_badge(campaign: str) -> None:
    session, _router = _two_prices(11, campaign=campaign)
    for page in session.document.pages:
        assert not any("PROMOÇÃO R$" in str(n.text) for n in page.nodes.values() if n.visible)
        for slot in page.slots.values():
            own = {str(v) for k, v in slot.metadata["reference_extra"].items() if k.startswith(("promo_", "second_"))}
            texts = [str(page.node(i).text) for i in own if page.node(i) is not None and page.node(i).visible]
            assert "8" in texts and any("87" in text for text in texts)
