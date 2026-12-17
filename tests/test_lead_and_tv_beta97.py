"""Destaque escolhido pela pessoa e encarte deitado para a TV."""
from __future__ import annotations

import pytest
from test_flyer_check_beta91 import _built, _kinds
from test_sheet_sections_beta88 import HEADER, _sheet, isolated_home  # noqa: F401

from srstudio.graphics2 import tv_export
from srstudio.graphics2.page_lead import lead_options, lead_slots


def _flyer(tmp_path, count: int, **extra):
    """O de maior desconto é o último, para não começar já em destaque."""
    rows = [(200 + i, "UN", f"ARROZ MARCA{i} 5KG", 30.0, 24.0 - i, None) for i in range(count)]
    return _built(_sheet(tmp_path / "a.xlsx", (("OFERTAS DA ECONOMIA SANJU 14 A 15/12/2026", HEADER, rows),)), **extra)


def _lead_codes(session):
    return [s.metadata["original_product_snapshot"]["code"] for s in lead_slots(session.page)]


@pytest.mark.parametrize("count", [4, 7, 9])
def test_lead_is_chosen_by_the_person_and_undone_at_once(tmp_path, count: int) -> None:
    router = _flyer(tmp_path, count)
    session = router.session
    found = lead_options(session.page)
    assert found["leads"] == 1 and found["suggestion"]["off"] == round((1 - (24 - count + 1) / 30) * 100)
    before = _lead_codes(session)
    everyone = sorted(s.product_id for s in session.page.slots.values())
    row = found["products"][1]
    result = router.dispatch({"name": "set_page_lead", "slot_id": row["slot_id"]})
    assert result.ok and result.changed, result.message
    assert [p["product_id"] for p in lead_options(session.page)["products"] if p["lead"]] == [row["product_id"]]
    assert sorted(s.product_id for s in session.page.slots.values()) == everyone and _kinds(session) == []
    assert router.dispatch({"name": "undo"}).ok and _lead_codes(session) == before


def test_suggestion_respects_the_choice_already_made(tmp_path) -> None:
    router = _flyer(tmp_path, 7)
    session = router.session
    chosen = lead_options(session.page)["products"][3]
    assert router.dispatch({"name": "set_page_lead", "slot_id": chosen["slot_id"]}).ok
    assert not router.dispatch({"name": "suggest_page_leads"}).changed
    assert [p["product_id"] for p in lead_options(session.page)["products"] if p["lead"]] == [chosen["product_id"]]


def test_page_without_a_big_place_gains_one(tmp_path) -> None:
    router = _flyer(tmp_path, 8)
    session = router.session
    from srstudio.graphics2.layout_swap import layout_options
    flat = next(row["id"] for row in layout_options(session.page)["layouts"] if not any(c["k"] == "tag" for c in row["cells"]))
    assert router.dispatch({"name": "swap_page_layout", "layout_id": flat}).ok
    assert not lead_slots(session.page)
    row = lead_options(session.page)["products"][0]
    assert router.dispatch({"name": "set_page_lead", "slot_id": row["slot_id"]}).ok
    assert [p["product_id"] for p in lead_options(session.page)["products"] if p["lead"]] == [row["product_id"]]


def test_tv_screens_are_balanced() -> None:
    assert [tv_export.split_screens(n) for n in (0, 1, 5, 6, 9, 11, 17)] == [[], [1], [5], [3, 3], [5, 4], [4, 4, 3], [5, 4, 4, 4]]


def test_tv_plan_uses_each_product_once_and_starts_with_the_lead(tmp_path) -> None:
    router = _flyer(tmp_path, 11)
    page = router.session.page
    screens = tv_export.plan_page(page)
    codes = [item["product"]["code"] for items in screens for item in items]
    assert len(codes) == 11 and len(set(codes)) == 11 and [len(items) for items in screens] == [4, 4, 3]


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_tv_cards_stay_inside_the_panel_without_touching(count: int) -> None:
    left, top, right, bottom = tv_export.PANEL
    boxes = [(x, y, x + side * 414 / 310, y + side * 318 / 310) for x, y, side in tv_export._cards(count)]
    assert all(a >= 0 and b >= 0 and c <= right - left and d <= bottom - top for a, b, c, d in boxes)
    for i, one in enumerate(boxes):
        assert all(one[2] <= two[0] or two[2] <= one[0] or one[3] <= two[1] or two[3] <= one[1] for two in boxes[i + 1:])


def test_tv_folder_has_the_screens_and_the_player(tmp_path) -> None:
    pytest.importorskip("PySide6")
    from PIL import Image
    router = _flyer(tmp_path, 7)
    document = router.session.document
    before = document.to_dict()
    seen = []
    folder, count = tv_export.export_tv(document, tmp_path, progress=lambda *args: seen.append(args[:2]))
    files = sorted(folder.glob("*.jpg"))
    assert count == len(files) == 2 and seen == [(1, 2), (2, 2)]
    assert all(Image.open(path).size == (1920, 1080) for path in files)
    player = (folder / tv_export.PLAYER).read_text(encoding="utf-8")
    assert all(path.name in player for path in files)
    assert document.to_dict() == before


def test_tv_failure_leaves_no_half_folder(tmp_path, monkeypatch) -> None:
    router = _flyer(tmp_path, 7)
    monkeypatch.setattr(tv_export, "_render", lambda *_args: (_ for _ in ()).throw(RuntimeError("sem memória")))
    target = tmp_path / "saida"
    target.mkdir()
    with pytest.raises(RuntimeError):
        tv_export.export_tv(router.session.document, target)
    assert list(target.iterdir()) == []
