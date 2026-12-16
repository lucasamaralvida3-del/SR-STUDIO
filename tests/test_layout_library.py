"""Abas Layouts e Slots: modelos dos PPTX, com miniatura, sem perder produto."""
from __future__ import annotations

from urllib.parse import unquote, urlparse

import pytest

pytest.importorskip("PIL")
from pathlib import Path  # noqa: E402

from test_photo_clearance import _flyer  # noqa: E402

from srstudio.graphics2 import layout_library as library  # noqa: E402
from srstudio.graphics2.command_router import GraphicsCommandRouter  # noqa: E402
from srstudio.graphics2.model import GraphicsDocument  # noqa: E402
from srstudio.graphics2.operations import GraphicsSession  # noqa: E402

SLOTS = [row["id"] for row in library.slot_catalog()]
LAYOUTS = [row["id"] for row in library.layout_catalog()]


def _file(url: str) -> Path:
    path = unquote(urlparse(url).path)
    return Path(path[1:] if len(path) > 2 and path[2] == ":" else path)


def _ids(session) -> list[str]:
    return sorted(slot.product_id for page in session.document.pages for slot in page.slots.values() if slot.product_id)


def test_every_model_has_a_thumbnail_and_unique_id() -> None:
    assert len(SLOTS) >= 35 and len(LAYOUTS) >= 125
    for rows in (library.slot_catalog(), library.layout_catalog()):
        assert len({row["id"] for row in rows}) == len(rows)
        for row in rows:
            assert row["label"] and row["group"]
            assert _file(row["preview_url"]).is_file(), row["id"]


@pytest.mark.parametrize("slot_id", SLOTS)
def test_slot_enters_inside_the_page_and_accepts_a_product(slot_id: str) -> None:
    session = GraphicsSession(GraphicsDocument())
    router = GraphicsCommandRouter(session)
    before = session.document.to_dict()
    result = router.dispatch({"name": "add_library_slot", "library_id": slot_id, "x": 900, "y": 1300})
    assert result.ok, result.message
    page = session.page
    product = {"id": "1", "name": "ARROZ SMART 5KG", "price": 12.89, "unit": "UN"}
    for key in result.payload["slot_ids"]:
        root = page.node(page.slots[key].metadata["root_node_id"]).rect
        assert root.x >= -1 and root.y >= -1 and root.right <= page.width + 1 and root.bottom <= page.height + 1
        assert router.dispatch({"name": "bind_product", "slot_id": key, "product": product}).ok
        assert "12" in page.node(page.slots[key].node_by_role["price_reais"]).text
    assert router.dispatch({"name": "undo"}).ok
    for _ in result.payload["slot_ids"]:
        router.dispatch({"name": "undo"})
    assert session.document.to_dict() == before


@pytest.mark.parametrize("layout_id", LAYOUTS)
def test_layout_keeps_every_product(layout_id: str) -> None:
    session = _flyer(11)
    router = GraphicsCommandRouter(session)
    before, ids = session.document.to_dict(), _ids(session)
    result = router.dispatch({"name": "apply_library_layout", "layout_id": layout_id})
    assert result.ok, result.message
    assert _ids(session) == ids
    count = next(row["count"] for row in library.layout_catalog() if row["id"] == layout_id)
    assert len(session.document.pages) == -(-11 // count)
    assert router.dispatch({"name": "undo"}).ok
    assert session.document.to_dict() == before


def test_empty_page_is_filled_with_products_not_used_yet() -> None:
    session = _flyer(11)
    router = GraphicsCommandRouter(session)
    extra = [{"id": f"n{i}", "code": f"N{i}", "name": f"PRODUTO NOVO {i}", "price": 5.5, "unit": "UN"} for i in range(3)]
    session.document.metadata["products"] += extra
    assert router.dispatch({"name": "add_page"}).ok
    assert router.dispatch({"name": "apply_library_layout", "layout_id": "sr:7"}).ok
    page = session.page
    assert sorted(s.product_id for s in page.slots.values() if s.product_id) == ["n0", "n1", "n2"]
    assert len(page.slots) == 7
    assert router.dispatch({"name": "undo"}).ok
    assert router.dispatch({"name": "apply_library_layout", "layout_id": "sr:7", "fill": False}).ok
    assert not any(s.product_id for s in session.page.slots.values())


def test_unknown_models_are_refused_without_touching_the_page() -> None:
    session = _flyer(3)
    router = GraphicsCommandRouter(session)
    before = session.document.to_dict()
    assert not router.dispatch({"name": "apply_library_layout", "layout_id": "pptx:nada"}).ok
    assert not router.dispatch({"name": "add_library_slot", "library_id": "pptx:nada#0"}).ok
    assert session.document.to_dict() == before


def test_photos_keep_a_similar_scale_in_learned_layouts() -> None:
    """Produto deitado não pode ficar minúsculo numa caixa em pé."""
    from srstudio.graphics2.model import Rect
    from srstudio.graphics2.photo_clearance import balanced_size, free_photo_area
    box = Rect(400, 400, 120, 240)
    free = free_photo_area(box, [Rect(380, 660, 160, 60)], [], Rect(0, 0, 1080, 1350))
    assert free.bottom <= 660 and free.width > box.width
    wide, _height = balanced_size(2.5, box, free)
    assert wide > 120 * 1.3
    assert balanced_size(.5, box, box)[0] == pytest.approx(min(120, 240 * .5))
