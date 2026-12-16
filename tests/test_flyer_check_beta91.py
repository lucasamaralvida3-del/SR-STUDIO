"""Conferência com a planilha e troca de preços em encarte pronto."""
from __future__ import annotations

import copy

import pytest
from PIL import Image
from test_sheet_sections_beta88 import BLOCKS, HEADER, _sheet, isolated_home  # noqa: F401

from srstudio.graphics2 import reference_flyers as ref
from srstudio.graphics2.auto_promotion import HighlightStore
from srstudio.graphics2.flyer_check import check_flyer
from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession


def _built(path, **extra):
    router = ItemSlotCommandRouter(GraphicsSession(GraphicsDocument()))
    assert router.dispatch({"name": "import_product_catalog", "path": str(path)}).ok
    result = router.dispatch({"name": "apply_reference_promotion", "by_section": True, "model": "original", **extra})
    assert result.ok, result.message
    return router


def _changed(blocks, code, column, value):
    blocks = copy.deepcopy(blocks)
    return tuple((title, header, [tuple(value if row[0] == code and i == column else v for i, v in enumerate(row))
                                  for row in rows]) for title, header, rows in blocks)


def _slot(session, code):
    return next((p, s) for p in session.document.pages for s in p.slots.values()
                if (s.metadata.get("product_snapshot") or {}).get("code") == str(code))


def _price(page, slot):
    return "".join(page.node(slot.node_by_role[r]).text for r in ("price_reais", "price_cents"))


def _kinds(session, **extra):
    return [row["kind"] for row in check_flyer(session.document, **extra)["rows"] if row["kind"] not in {"no_photo"}]


def test_a_fresh_flyer_matches_the_sheet(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    report = check_flyer(router.session.document)
    assert report["prices_ok"] == report["prices_total"] == 20
    assert not report["errors"] and _kinds(router.session) == []


def test_price_typed_on_the_page_is_caught_and_fixed_with_one_undo(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    session = router.session
    page, slot = _slot(session, 201)
    session.document.active_page_id = page.id
    assert router.dispatch({"name": "edit_text", "node_id": slot.node_by_role["price_reais"], "text": "12"}).ok
    page, slot = _slot(session, 300)
    assert router.dispatch({"name": "update_product_data", "product_id": slot.product_id, "cascade": True,
                            "changes": {"price": "9,99"}}).ok
    rows = [row for row in check_flyer(session.document)["rows"] if row["kind"] == "price"]
    assert len(rows) == 2 and all(row["level"] == "error" and row["fix"] for row in rows)
    assert any(row["detail"] == "No encarte 12,49. Na planilha 22,49." for row in rows)
    assert any(row["detail"] == "No encarte 9,99. Na planilha 3,19." for row in rows)
    assert router.dispatch({"name": "fix_from_sheet", "slot_id": rows[0]["slot_id"]}).payload["fixed"] == 1
    assert router.dispatch({"name": "fix_from_sheet"}).payload["fixed"] == 1
    assert _kinds(session) == [] and _price(*_slot(session, 300)) == "3,19"
    product = next(p for p in session.document.metadata["products"] if p["code"] == "300")
    assert float(str(product["price"]).replace(",", ".")) == pytest.approx(3.19)
    assert router.dispatch({"name": "undo"}).ok and router.dispatch({"name": "undo"}).ok
    assert _kinds(session) == ["price", "price"]


def test_missing_repeated_strange_date_and_city_are_listed(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    session = router.session
    first, last = session.document.pages[0], session.document.pages[-1]
    ref.set_reference_date(last, "01/01/2027")
    ref.set_reference_city(last, "nova-ponte")
    slots = list(first.slots.values())
    ref.release_reference_slot(session, first, slots[-1])
    ref.bind_reference_product(session, slots[1].id, slots[0].metadata["original_product_snapshot"])
    kinds = _kinds(session)
    assert {"date", "city", "empty_slot", "repeated", "outside"} <= set(kinds)
    assert _kinds(session, page_id=session.document.pages[1].id) == []
    assert router.dispatch({"name": "fix_from_sheet", "kinds": ["date", "city"]}).payload["fixed"] == 2
    assert last.metadata["campaign_date_display"] == "14 A 15/12/2026" and last.metadata["campaign_city"] == "santa-juliana"


def test_pages_of_another_sheet_are_one_warning_each(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    other = (("OFERTA DAS CARNES SANJU 20/12/2026", HEADER, [(900, "KG", "PICANHA", 80, 70, None)]),)
    assert router.dispatch({"name": "import_product_catalog", "path": str(_sheet(tmp_path / "b.xlsx", other))}).ok
    kinds = _kinds(router.session)
    assert kinds.count("other_sheet") == len(router.session.document.pages)
    assert "not_in_sheet" not in kinds and "price" not in kinds


def test_reimporting_a_period_sheet_keeps_the_printed_date(tmp_path) -> None:
    path = _sheet(tmp_path / "a.xlsx")
    router = _built(path)
    assert router.dispatch({"name": "import_product_catalog", "path": str(path)}).ok
    assert {p.metadata["campaign_date_display"] for p in router.session.document.pages} == {"14 A 15/12/2026"}


def test_corrected_sheet_changes_only_prices(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    session = router.session
    page, slot = _slot(session, 201)
    session.document.active_page_id = page.id
    photo = tmp_path / "minha.png"
    Image.new("RGB", (300, 200), "#AA2200").save(photo)
    ids = dict(slot.node_by_role)
    for command in ({"name": "replace_image", "node_id": ids["image"], "source": str(photo)},
                    {"name": "scale_product_photo", "node_id": ids["image"], "x": 100, "y": 600, "width": 90, "height": 60},
                    {"name": "edit_text", "node_id": ids["name"], "text": "ARROZ DO MEU JEITO"},
                    {"name": "select", "node_id": ids["price_reais"], "semantic": False},
                    {"name": "move", "dx": 30, "dy": -12, "snap": False}):
        assert router.dispatch(command).ok, command
    page, slot = _slot(session, 201)
    before = {role: copy.deepcopy(page.node(node_id)) for role, node_id in ids.items()}
    art = {i: n.transform.x for i, n in page.nodes.items()}
    untouched = [(p.id, s.id, _price(p, s)) for p in session.document.pages for s in p.slots.values() if s.id != slot.id]
    HighlightStore().set("201", True)
    path = _sheet(tmp_path / "corrigida.xlsx", _changed(BLOCKS, 201, 4, 19.9))
    preview = router.dispatch({"name": "preview_price_update", "path": str(path)})
    assert preview.ok and not preview.changed
    assert [(c["old"], c["new"]) for c in preview.payload["changes"]] == [("22,49", "19,90")]
    assert _price(page, slot) == "22,49"
    result = router.dispatch({"name": "apply_price_update", "path": str(path)})
    assert result.ok, result.message
    page, slot = _slot(session, 201)
    assert dict(slot.node_by_role) == ids and _price(page, slot) == "19,90"
    for role in ("image", "name", "price_reais", "price_cents", "unit"):
        node, old = page.node(ids[role]), before[role]
        assert node.transform.x + node.transform.width / 2 == pytest.approx(old.transform.x + old.transform.width / 2, abs=2), role
        assert node.transform.y == pytest.approx(old.transform.y, abs=2), role
    assert page.node(ids["image"]).asset_id == before["image"].asset_id
    assert page.node(ids["image"]).transform.width == 90
    assert page.node(ids["name"]).text.replace("\n", " ") == "ARROZ DO MEU JEITO"
    assert set(art) == set(page.nodes)
    assert [(p.id, s.id, _price(p, s)) for p in session.document.pages for s in p.slots.values() if s.id != slot.id] == untouched
    assert HighlightStore().codes() == {"201"} and _kinds(session) == []
    assert {p.metadata["campaign_date_display"] for p in session.document.pages} == {"14 A 15/12/2026"}
    assert router.dispatch({"name": "undo"}).ok and _price(*_slot(session, 201)) == "22,49"


def test_new_dates_follow_but_chosen_ones_stay(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    session = router.session
    ref.set_reference_date(session.document.pages[0], "15/12/2026")
    blocks = tuple((title.replace("14 A 15", "16 A 17"), header, rows) for title, header, rows in BLOCKS)
    assert router.dispatch({"name": "apply_price_update", "path": str(_sheet(tmp_path / "b.xlsx", blocks))}).ok
    shown = [p.metadata["campaign_date_display"] for p in session.document.pages]
    assert shown[0] == "15/12/2026" and set(shown[1:]) == {"16 A 17/12/2026"}


def test_update_reports_gone_and_new_products_and_refuses_another_promotion(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    title, header, rows = BLOCKS[0]
    blocks = ((title, header, [*rows[1:], (150, "UN", "SABAO NOVO 1KG", 9, 8, None)]), *BLOCKS[1:])
    found = router.dispatch({"name": "preview_price_update", "path": str(_sheet(tmp_path / "b.xlsx", blocks))}).payload
    assert [g["name"] for g in found["gone"]] == ["DETERGENTE MARCA0 500ML"] and found["added"] == ["SABAO NOVO 1KG"]
    other = (("OFERTA DAS CARNES", HEADER, [(900, "KG", "PICANHA", 80, 70, None)]),)
    before = router.session.document.to_dict()
    assert not router.dispatch({"name": "apply_price_update", "path": str(_sheet(tmp_path / "c.xlsx", other))}).ok
    assert router.session.document.to_dict()["pages"] == before["pages"]


@pytest.mark.parametrize("model", ("original", "grade"))
def test_second_price_appears_and_disappears_with_the_sheet(tmp_path, model) -> None:
    header = [*HEADER, "CLUBE"]
    rows = [(i, "UN", f"CAFE MARCA{i} 500G", 20, 15 + i, None, None) for i in range(1, 8)]
    blocks = (("OFERTAS DA ECONOMIA SANJU 14 A 15/12/2026", header, rows),)
    router = _built(_sheet(tmp_path / "a.xlsx", blocks), model=model)
    club = _changed(blocks, 2, 6, 14.5)
    assert router.dispatch({"name": "apply_price_update", "path": str(_sheet(tmp_path / "b.xlsx", club))}).ok
    page, slot = _slot(router.session, 2)
    assert _price(page, slot) == "14,50" and slot.metadata["reference_promo"] == "17,00"
    assert _kinds(router.session) == []
    assert router.dispatch({"name": "apply_price_update", "path": str(_sheet(tmp_path / "a.xlsx", blocks))}).ok
    page, slot = _slot(router.session, 2)
    assert _price(page, slot) == "17,00" and not slot.metadata["reference_promo"] and _kinds(router.session) == []


def test_detail_shows_only_what_differs(tmp_path) -> None:
    header = [*HEADER, "CLUBE"]
    rows = [(i, "UN", f"CAFE MARCA{i} 500G", 20, 15 + i, None, 14 + i) for i in range(1, 8)]
    router = _built(_sheet(tmp_path / "a.xlsx", (("OFERTAS DA ECONOMIA SANJU 14 A 15/12/2026", header, rows),)))
    session = router.session
    page, slot = _slot(session, 1)
    session.document.active_page_id = page.id
    assert router.dispatch({"name": "edit_text", "node_id": slot.node_by_role["price_reais"], "text": "11"}).ok
    details = [row["detail"] for row in check_flyer(session.document)["rows"] if row["kind"] == "price"]
    assert details == ["No encarte 11,00. Na planilha 15,00."]
