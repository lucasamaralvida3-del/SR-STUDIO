"""Beta 1.47: a arte escreve "CADA" no lugar de "UN"."""
from __future__ import annotations

import pytest

from srstudio.graphics2 import layout_memory
from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.item_slots import refresh_all_item_slots
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.unit_word import unit_code, unit_word

ALL = [*ref.CAMPAIGN_STYLE, *layout_memory._memory()]


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


def _flyer(campaign, count, unit="UN", **more):
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [
        {"id": str(i), "code": str(i), "name": f"PRODUTO {i} MARCA 500G", "price": (2.41, 14.47, 27.99)[i % 3], "unit": unit, **more} for i in range(count)]
    router = GraphicsCommandRouter(session)
    assert router.dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "city": "santa-juliana", "date": "28 A 30/12/2026"}).ok
    return session, router


def _ink(node):
    """Onde a letra está mesmo, sem a folga da caixa."""
    family, size = str(node.style.get("font_family") or ""), float(node.style.get("font_size") or 0)
    half = layout_memory._width(str(node.text), family, 0.0) * size / 2
    return node.rect.center_x - half, node.rect.center_x + half


def test_the_word_and_the_way_back():
    assert [unit_word(v) for v in ("UN", "/un", "UND", "Unidade", "", None, "cada", "KG", "/KG", "À LATA")] == ["CADA"] * 7 + ["KG", "KG", "À LATA"]
    assert [unit_code(v) for v in ("CADA", "cada", "UN", "KG", "")] == ["UN", "UN", "UN", "KG", "UN"]


@pytest.mark.parametrize("campaign", ALL)
def test_no_flyer_says_un(campaign):
    for count in (1, 3, 6, 12):
        session, _router = _flyer(campaign, count, app_price=1.99)
        for page in session.document.pages:
            texts = [str(node.text or "").strip().upper().lstrip("/") for node in page.nodes.values() if node.visible]
            assert "UN" not in texts and "CADA" in texts, (campaign, count)


@pytest.mark.parametrize("campaign", ALL)
def test_the_word_fits_between_the_number_and_the_edge(campaign):
    for count in (2, 5, 10):
        session, _router = _flyer(campaign, count)
        for page in session.document.pages:
            for slot in page.slots.values():
                unit, whole = (page.node(str(slot.node_by_role.get(role) or "")) for role in ("unit", "price_reais"))
                if unit is None or whole is None or not slot.product_id or not unit.visible:
                    continue
                left, right = _ink(unit)
                assert unit.style["font_size"] >= 8.5, (campaign, count, unit.style["font_size"])
                assert right <= page.width + .5
                size = whole.style["font_size"]
                if abs(unit.rect.center_y - whole.rect.center_y) < size * .5 and unit.rect.center_x > whole.rect.center_x:
                    assert left >= _ink(whole)[1] - size * .06, (campaign, count, left, _ink(whole))
                plate = (slot.metadata["reference_geometry"].get("spec") or {}).get("price_plate")
                if plate:
                    ox, _oy, ow, _oh = slot.metadata["reference_geometry"]["root"]
                    root = page.node(slot.metadata["root_node_id"]).rect
                    assert right <= root.x + (plate[0] + plate[2] - ox) * root.width / ow + .5, (campaign, count)


def test_kg_and_the_limit_stay():
    session, _router = _flyer("segunda-limpeza", 2, unit="KG")
    slot = next(iter(session.page.slots.values()))
    assert session.page.node(slot.node_by_role["unit"]).text == "KG"
    session, _router = _flyer("segunda-limpeza", 2, cpf_limit="3")
    slot = next(iter(session.page.slots.values()))
    assert slot.metadata["reference_info"] == "LIMITE 3 UN POR CPF"


def test_the_window_shows_cada_and_the_product_keeps_un():
    session, router = _flyer("segunda-limpeza", 2)
    slot = next(iter(session.page.slots.values()))
    assert router.dispatch({"name": "update_product_data", "product_id": slot.product_id, "cascade": True, "changes": {"unit": "CADA", "price": "3,33", "cpf_limit": "2"}}).ok
    slot = next(slot for slot in session.page.slots.values() if slot.metadata["product_snapshot"].get("price") not in (2.41, 14.47))
    assert slot.metadata["product_snapshot"]["unit"] == "UN"
    assert slot.metadata["reference_info"] == "LIMITE 2 UN POR CPF"
    assert session.page.node(slot.node_by_role["unit"]).text == "CADA"


@pytest.mark.parametrize("campaign", ["segunda-limpeza", "fds-ofertao"])
def test_a_saved_flyer_opens_with_the_new_word_and_keeps_the_rest(campaign):
    session, _router = _flyer(campaign, 6)
    page = session.page
    slots = [slot for slot in page.slots.values() if slot.product_id]
    for slot in slots:
        page.node(slot.node_by_role["unit"]).text = "UN"
    moved = page.node(slots[0].node_by_role["price_reais"])
    moved.transform.x += 37
    pushed = page.node(slots[1].node_by_role["unit"])
    pushed.transform.y += 80
    before = {key: (node.transform.x, node.transform.y) for key, node in page.nodes.items()}
    refresh_all_item_slots(session.document)
    units = {slot.node_by_role["unit"] for slot in slots}
    assert {page.nodes[key].text for key in units} == {"CADA"}
    assert all((node.transform.x, node.transform.y) == before[key] for key, node in page.nodes.items() if key not in units)
    assert page.nodes[pushed.id].transform.y == before[pushed.id][1]
