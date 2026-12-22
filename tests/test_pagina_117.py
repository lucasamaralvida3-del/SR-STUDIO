"""Beta 1.17: a tela recebe só o que mudou, e o resultado é sempre igual à cena inteira."""
from __future__ import annotations

import importlib.util
import json
import random
from pathlib import Path

import pytest

from srstudio.graphics2.scene_update import SceneUpdates, apply_update

SRC = Path(__file__).resolve().parents[1] / "src" / "srstudio" / "graphics2"


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    for key in ("LOCALAPPDATA", "APPDATA", "HOME", "USERPROFILE"):
        monkeypatch.setenv(key, str(tmp_path / "home"))
    monkeypatch.setenv("SR_STUDIO_IMAGE_LIBRARY_ROOT", str(tmp_path / "bank"))


def _router(tmp_path):
    spec = importlib.util.spec_from_file_location("beta91_117", Path(__file__).with_name("test_flyer_check_beta91.py"))
    beta91 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(beta91)
    return beta91._built(beta91._sheet(tmp_path / "a.xlsx"))


def _plain(payload):
    return json.loads(json.dumps(payload, ensure_ascii=False))


def _same(screen, router):
    wanted = _plain(router.payload())
    assert screen == wanted
    assert [list(page["nodes"]) for page in screen["pages"]] == [list(page["nodes"]) for page in wanted["pages"]]


def test_any_sequence_of_edits_ends_up_equal_to_the_whole_scene(tmp_path):
    router = _router(tmp_path)
    updates, screen = SceneUpdates(), None
    screen = apply_update(screen, updates.pack(router.payload()))
    _same(screen, router)
    choose = random.Random(117)
    for step in range(120):
        page = router.session.page
        pages = router.session.document.pages
        command = choose.choice([
            {"name": "select", "node_id": choose.choice(list(page.nodes) or ["nenhum"])},
            {"name": "move", "dx": 3, "dy": -2, "snap": False},
            {"name": "duplicate"}, {"name": "delete"}, {"name": "undo"}, {"name": "undo"}, {"name": "redo"},
            {"name": "layer", "mode": choose.choice(["front", "back"])},
            {"name": "add_text", "text": f"Texto {step}"}, {"name": "hide", "value": choose.random() < .5},
            {"name": "select_page", "page_id": choose.choice(pages).id},
            {"name": "add_page"}, {"name": "duplicate_page"}, {"name": "reorder_page", "mode": choose.choice(["next", "previous", "first"])},
            {"name": "delete_page"}, {"name": "add_guide", "axis": "x", "value": step}, {"name": "opacity", "value": .5},
        ])
        router.dispatch(command)
        if choose.random() < .25:
            continue  # duas mudanças antes de a tela ler (a aba TV aberta, por exemplo)
        screen = apply_update(screen, updates.pack(router.payload()))
        _same(screen, router)


def test_moving_one_item_sends_little_and_keeps_the_other_pages(tmp_path):
    router = _router(tmp_path)
    updates = SceneUpdates()
    whole = updates.pack(router.payload())
    page = router.session.page
    node = next(node for node in page.nodes.values() if not node.locked and node.kind.value == "text")
    router.dispatch({"name": "select", "node_id": node.id})
    router.dispatch({"name": "move", "dx": 5, "dy": 0, "snap": False})
    raw = updates.pack(router.payload())
    update = json.loads(raw)
    assert len(raw) * 8 < len(whole)
    assert sum("set" in item or "full" in item for item in update["pages"]) == 1
    changed = next(item for item in update["pages"] if "set" in item)
    assert node.id in changed["nodes"] and len(changed["nodes"]) < len(page.nodes) / 2
    assert "products" not in update["editor"] and update["editor"]["selection"] == [node.id]


def test_product_changed_inside_the_list_is_noticed(tmp_path):
    router = _router(tmp_path)
    updates = SceneUpdates()
    screen = apply_update(None, updates.pack(router.payload()))
    router.session.document.metadata["products"][0]["image_path"] = "nova.png"  # foto escolhida: muda por dentro
    screen = apply_update(screen, updates.pack(router.payload()))
    assert screen["editor"]["products"][0]["image_path"] == "nova.png"
    _same(screen, router)


def test_selection_always_travels(tmp_path):
    router = _router(tmp_path)
    updates = SceneUpdates()
    updates.pack(router.payload())
    update = json.loads(updates.pack(router.payload()))
    assert "selection" in update["editor"] and "anchor_id" in update["editor"]  # a tela troca a seleção sozinha entre as entregas


def test_same_layer_order_change_sends_the_page_whole():
    def scene(order):
        return {"id": "d", "editor": {}, "pages": [{"id": "p", "nodes": {key: {"id": key} for key in order}}]}
    updates = SceneUpdates()
    screen = apply_update(None, updates.pack(scene("abc")))
    screen = apply_update(screen, updates.pack(scene("bca")))
    assert list(screen["pages"][0]["nodes"]) == ["b", "c", "a"]
    screen = apply_update(screen, updates.pack(scene("ba")))
    assert list(screen["pages"][0]["nodes"]) == ["b", "a"]
    updates.reset()
    assert "full" in json.loads(updates.pack(scene("ba")))


def test_the_screen_only_redraws_pieces_that_changed():
    qml = (SRC / "qml" / "GraphicsEditor.qml").read_text(encoding="utf-8")
    piece = qml.split("id: nodeItem")[1].split("Rectangle {")[0]
    assert "if (next !== modelData)" in piece and "onPaintNodesChanged() { nodeItem.take() }" in piece
    assert "sceneUpdateJson" in qml and "function applySceneUpdate(update)" in qml
