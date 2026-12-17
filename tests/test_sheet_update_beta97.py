"""Planilha nova em cima do encarte pronto: entra, sai, muda de nome e nada se perde."""
from __future__ import annotations

import copy

import pytest
from test_flyer_check_beta91 import _built, _changed, _kinds, _price, _slot
from test_sheet_sections_beta88 import BLOCKS, _sheet, isolated_home  # noqa: F401


def _codes(session):
    return sorted((s.metadata.get("original_product_snapshot") or {}).get("code", "")
                  for p in session.document.pages for s in p.slots.values() if s.product_id)


def _edit(blocks, *, drop=(), add=()):
    """``add``: (número do bloco, linha)."""
    result = []
    for number, (title, header, rows) in enumerate(copy.deepcopy(blocks)):
        kept = [tuple(row) for row in rows if row[0] not in drop]
        result.append((title, header, kept + [tuple(row) for block, row in add if block == number]))
    return tuple(result)


def _row(block: int, code, name, price):
    """Linha nova com as mesmas colunas do bloco."""
    model = list(BLOCKS[block][2][0])
    model[0], model[2] = code, name
    for column in range(3, len(model)):
        if isinstance(model[column], (int, float)):
            model[column] = price
            break
    return tuple(model)


def test_new_product_takes_the_place_of_the_one_that_left(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    session = router.session
    page, slot = _slot(session, 201)
    where = {item: page.node(node).transform.x for item, node in slot.node_by_role.items() if page.node(node)}
    others = {s.id: copy.deepcopy(s.node_by_role) for p in session.document.pages for s in p.slots.values()}
    block = next(i for i, b in enumerate(BLOCKS) if any(row[0] == 201 for row in b[2]))
    path = _sheet(tmp_path / "b.xlsx", _edit(BLOCKS, drop=(201,), add=((block, _row(block, 777, "AZEITE NOVO 500ML", 31.5)),)))
    seen = router.dispatch({"name": "preview_sheet_update", "path": str(path)})
    assert seen.ok and not seen.changed, seen.message
    assert [(row["name"], bool(row["page"]), row["replaces"] != "") for row in seen.payload["new"]] == [("AZEITE NOVO 500ML", True, True)]
    assert [row["replaced_by"] for row in seen.payload["gone"]] == ["AZEITE NOVO 500ML"] and seen.payload["suggest_removal"]
    result = router.dispatch({"name": "apply_sheet_update", "path": str(path)})
    assert result.ok and "1 produto novo" in result.message and "1 retirado" in result.message, result.message
    page, slot = _slot(session, 777)
    assert slot.id in others and slot.node_by_role == others[slot.id]
    assert page.node(slot.node_by_role["image"]) is not None and where
    assert "201" not in _codes(session) and len(_codes(session)) == 20
    assert _kinds(session) == []
    assert router.dispatch({"name": "undo"}).ok
    assert "201" in _codes(session) and "777" not in _codes(session)


def test_products_enter_and_leave_without_a_pair(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    session = router.session
    more = _sheet(tmp_path / "b.xlsx", _edit(BLOCKS, add=((0, _row(0, 777, "AZEITE NOVO 500ML", 31.5)),)))
    result = router.dispatch({"name": "apply_sheet_update", "path": str(more)})
    assert result.ok and result.payload["added"] == 1, result.message
    assert len(_codes(session)) == 21 and _kinds(session) == []
    back = router.dispatch({"name": "apply_sheet_update", "path": str(_sheet(tmp_path / "c.xlsx"))})
    assert back.ok and back.payload["removed"] == 1, back.message
    assert len(_codes(session)) == 20 and _kinds(session) == []


def test_each_choice_is_respected(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    session = router.session
    path = _sheet(tmp_path / "b.xlsx", _edit(BLOCKS, drop=(201,), add=((0, _row(0, 777, "AZEITE NOVO 500ML", 31.5)),)))
    assert router.dispatch({"name": "apply_sheet_update", "path": str(path), "add_new": False, "remove_gone": False}).ok
    assert "201" in _codes(session) and "777" not in _codes(session)
    assert set(_kinds(session)) == {"not_in_sheet", "outside"}


def test_renamed_product_follows_the_sheet_unless_typed_by_hand(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    session = router.session
    page, slot = _slot(session, 300)
    session.document.active_page_id = page.id
    assert router.dispatch({"name": "edit_text", "node_id": slot.node_by_role["name"], "text": "DO MEU JEITO"}).ok
    path = _sheet(tmp_path / "b.xlsx", _changed(_changed(BLOCKS, 201, 2, "ARROZ OUTRA MARCA 5KG"), 300, 1, "TROCADO NA PLANILHA"))
    seen = router.dispatch({"name": "preview_sheet_update", "path": str(path)}).payload
    assert [row["new"] for row in seen["names"]] == ["ARROZ OUTRA MARCA 5KG"] and seen["changes"] == []
    assert router.dispatch({"name": "apply_sheet_update", "path": str(path)}).ok
    page, slot = _slot(session, 201)
    assert page.node(slot.node_by_role["name"]).text.replace("\n", " ") == "ARROZ OUTRA MARCA 5KG"
    page, slot = _slot(session, 300)
    assert page.node(slot.node_by_role["name"]).text.replace("\n", " ") == "DO MEU JEITO"


def test_product_left_out_on_purpose_is_not_new(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    session = router.session
    _page, slot = _slot(session, 201)
    assert router.dispatch({"name": "remove_from_page", "slot_id": slot.id}).ok
    path = _sheet(tmp_path / "b.xlsx", _changed(BLOCKS, 300, 4, 1.99))
    seen = router.dispatch({"name": "preview_sheet_update", "path": str(path)}).payload
    assert seen["new"] == [] and len(seen["added"]) == 1
    assert router.dispatch({"name": "apply_sheet_update", "path": str(path)}).ok
    assert "201" not in _codes(session)


def test_list_from_the_shell_waits_for_the_decision(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    session = router.session
    from srstudio.graphics2.flyer_check import _read_sheet
    path = _sheet(tmp_path / "b.xlsx", _changed(BLOCKS, 201, 4, 19.9))
    session.document.metadata["pending_products"] = _read_sheet(path)
    scene = router.payload()
    assert scene["editor"]["sheet_waiting"] and "pending_products" not in scene["metadata"]
    seen = router.dispatch({"name": "preview_sheet_update"})
    assert seen.ok and len(seen.payload["changes"]) == 1, seen.message
    assert router.dispatch({"name": "apply_sheet_update"}).ok
    assert _price(*_slot(session, 201)) == "19,90" and _kinds(session) == []
    assert not router.payload()["editor"]["sheet_waiting"]
    assert not router.dispatch({"name": "preview_sheet_update"}).ok


def test_keeping_the_flyer_only_changes_the_list(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    session = router.session
    from srstudio.graphics2.flyer_check import _read_sheet
    session.document.metadata["pending_products"] = _read_sheet(_sheet(tmp_path / "b.xlsx", _changed(BLOCKS, 201, 4, 19.9)))
    assert router.dispatch({"name": "keep_flyer_as_is"}).ok
    assert _price(*_slot(session, 201)) == "22,49" and _kinds(session) == ["price"]


def test_another_promotion_is_refused(tmp_path) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"))
    header = BLOCKS[0][1]
    other = (("OFERTA DAS CARNES SANJU 20/12/2026", header, [_row(0, 900, "PICANHA", 70)]),)
    found = router.dispatch({"name": "apply_sheet_update", "path": str(_sheet(tmp_path / "c.xlsx", other))})
    assert not found.ok and len(_codes(router.session)) == 20


@pytest.mark.parametrize("model", ["original", "highlight"])
def test_every_model_accepts_the_update(tmp_path, model: str) -> None:
    router = _built(_sheet(tmp_path / "a.xlsx"), model=model)
    path = _sheet(tmp_path / "b.xlsx", _edit(BLOCKS, drop=(300,), add=((0, _row(0, 777, "AZEITE NOVO 500ML", 31.5)),)))
    result = router.dispatch({"name": "apply_sheet_update", "path": str(path)})
    assert result.ok, result.message
    assert "300" not in _codes(router.session) and "777" in _codes(router.session)


# --- reabrir pelo SR Studio --------------------------------------------------
def _project(path):
    from srstudio.core.models import Page, StudioProject
    from srstudio.posters.importers import PromotionWorkbookImporter
    project = StudioProject(name="Semana")
    project.pages = project.pages or [Page()]
    project.products = PromotionWorkbookImporter().import_file(path).products
    return project


def _assembled(project, data_dir):
    """Abre pelo SR Studio e monta o encarte, como a pessoa faz."""
    from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.package import load_package
    from srstudio.graphics2.studio_bridge import prepare_studio_project
    prepared = prepare_studio_project(project, data_dir)
    router = ItemSlotCommandRouter(GraphicsSession(load_package(prepared.package_path)))
    result = router.dispatch({"name": "apply_reference_promotion", "by_section": True, "model": "original"})
    assert result.ok, result.message
    return prepared.package_path, router


def _reopen(project, data_dir):
    from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.package import load_package
    from srstudio.graphics2.studio_bridge import prepare_studio_project
    prepared = prepare_studio_project(project, data_dir)
    return prepared, ItemSlotCommandRouter(GraphicsSession(load_package(prepared.package_path)))


def test_reimporting_in_the_shell_keeps_the_flyer_and_shows_the_changes(tmp_path) -> None:
    from srstudio.graphics2.package import save_package
    from srstudio.posters.importers import PromotionWorkbookImporter
    project = _project(_sheet(tmp_path / "a.xlsx"))
    package, router = _assembled(project, tmp_path / "data")
    save_package(router.session.document, package)
    pages = [page.id for page in router.session.document.pages]
    new = _sheet(tmp_path / "b.xlsx", _edit(_changed(BLOCKS, 201, 4, 19.9), add=((0, _row(0, 777, "AZEITE NOVO 500ML", 31.5)),)))
    project.products = PromotionWorkbookImporter().import_file(new).products
    prepared, router = _reopen(project, tmp_path / "data")
    session = router.session
    assert prepared.reused_session and prepared.previous_package_path.is_file()
    assert [page.id for page in session.document.pages] == pages and _price(*_slot(session, 201)) == "22,49"
    seen = router.dispatch({"name": "preview_sheet_update"}).payload
    assert len(seen["changes"]) == 1 and [row["name"] for row in seen["new"]] == ["AZEITE NOVO 500ML"] and not seen["gone"]
    assert seen["file"] == "b.xlsx"
    assert router.dispatch({"name": "apply_sheet_update"}).ok
    assert _price(*_slot(session, 201)) == "19,90" and "777" in _codes(session) and _kinds(session) == []
    # Aberto de novo sem nada novo: não pergunta outra vez.
    save_package(session.document, package)
    assert not _reopen(project, tmp_path / "data")[1].payload()["editor"]["sheet_waiting"]


def test_another_campaign_in_the_shell_still_starts_a_new_flyer(tmp_path) -> None:
    from srstudio.graphics2.package import save_package
    from srstudio.posters.importers import PromotionWorkbookImporter
    project = _project(_sheet(tmp_path / "a.xlsx"))
    package, router = _assembled(project, tmp_path / "data")
    save_package(router.session.document, package)
    other = (("OFERTA DAS CARNES SANJU 20/12/2026", BLOCKS[0][1], [_row(0, 900 + i, f"PICANHA {i}", 70 + i) for i in range(5)]),)
    project.products = PromotionWorkbookImporter().import_file(_sheet(tmp_path / "c.xlsx", other)).products
    prepared, router = _reopen(project, tmp_path / "data")
    assert not prepared.reused_session and _codes(router.session) == []
    assert prepared.previous_package_path.is_file()


def test_reopening_continues_from_the_automatic_save(tmp_path, monkeypatch) -> None:
    import os

    from srstudio.graphics2.autosave import AutosaveManager, source_autosave_root
    monkeypatch.setenv("SR_STUDIO_G2_AUTOSAVE_ROOT", str(tmp_path / "autosave"))
    project = _project(_sheet(tmp_path / "a.xlsx"))
    package, router = _assembled(project, tmp_path / "data")
    saved = AutosaveManager(source_autosave_root(package)).save(router.session.document)
    os.utime(saved, (package.stat().st_mtime + 60,) * 2)
    prepared, again = _reopen(project, tmp_path / "data")
    assert prepared.reused_session and len(_codes(again.session)) == 20
    # Gravação automática estragada não impede abrir.
    saved.write_bytes(b"cortado")
    os.utime(saved, (package.stat().st_mtime + 60,) * 2)
    assert len(_codes(_reopen(project, tmp_path / "data")[1].session)) == 20
