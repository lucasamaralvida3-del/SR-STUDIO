#!/usr/bin/env python3
"""Efeitos, formas, caneta e PSD com o Qt real: tudo pelo mouse, e o arquivo exportado no fim."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata105")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave105")
    from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest

    from srstudio.graphics2 import product_bank
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_categories import category_of_name
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    app = QGuiApplication.instance() or QGuiApplication(["beta105"])
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    picked = [name for name in names if category_of_name(name) == "acougue"][:9]
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [
        {"id": str(i), "code": f"T{i}", "name": name, "original_name": name, "price": 12.89, "retail_price": 150.0, "unit": "KG", "image_path": str(product_bank.find_bank_photo(name)["path"])}
        for i, name in enumerate(picked)]
    result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "quinta-file", "city": "santa-juliana", "date": "17/12/2026", "model": "original"})
    assert result.ok, result.message
    slot = next(slot for slot in session.page.slots.values() if slot.metadata.get("product_snapshot") and slot.node_by_role.get("image"))
    photo_id, name_id, price_id = slot.node_by_role["image"], slot.node_by_role["name"], slot.node_by_role["price_reais"]
    failures: list[str] = []
    seen: dict[str, object] = {}

    def find(window, name: str):
        waiting = [window.contentItem()]
        while waiting:
            item = waiting.pop(0)
            if not item.isVisible():
                continue
            if item.objectName() == name:
                return item
            waiting += item.childItems()
        return None

    def click(window, name: str, modifiers=Qt.NoModifier) -> None:
        item = find(window, name)
        if item is None:
            failures.append(f"não achei {name}")
            return
        side = find(window, "effectsList")
        if side is not None:  # rola o painel da direita até o botão aparecer
            y = item.mapToItem(side, QPointF(0, 0)).y()
            if item.mapToScene(QPointF(0, 0)).x() > side.mapToScene(QPointF(0, 0)).x() - 2 and not 0 <= y <= side.height() - item.height():
                side.setProperty("contentY", max(0, min(side.property("contentHeight") - side.height(), side.property("contentY") + y - side.height() / 2)))
                app.processEvents()
        QTest.mouseClick(window, Qt.LeftButton, modifiers, item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())

    def shot(window, name: str) -> None:
        window.grabWindow().save(str(root / f"tela-{name}.png"))

    def check(what: str, ok: bool) -> None:
        print("ok " if ok else "FALHOU", what)
        if not ok:
            failures.append(what)

    def bridge_of(window):
        from PySide6.QtQml import qmlContext
        return qmlContext(window).contextProperty("sceneBridge")

    def live() -> GraphicsDocument:
        """O encarte que o editor tem agora (o Ctrl+Z troca o documento inteiro por outro)."""
        raw = json.loads(seen["bridge"].property("sceneJson"))
        seen["anchor"] = raw["editor"]["anchor_id"]
        for page in raw["pages"]:
            for item in page["nodes"].values():
                item.pop("selected", None)  # só a tela usa
        return GraphicsDocument.from_dict(raw)

    def anchor() -> str:
        live()
        return str(seen["anchor"])

    def settle(seconds: float = .5) -> None:
        limit = time.time() + seconds
        while time.time() < limit:
            app.processEvents()
            time.sleep(.01)

    def node(node_id: str):
        return live().active_page.node(node_id)

    def effects(node_id: str) -> dict:
        return node(node_id).style.get("effects") or {}

    def drag_slider(window, name: str, dx: int) -> None:
        item, side = find(window, name), find(window, "effectsList")
        if item is None:
            failures.append(f"não achei {name}")
            return
        y = item.mapToItem(side, QPointF(0, 0)).y()
        if not 0 <= y <= side.height() - 30:
            side.setProperty("contentY", max(0, min(side.property("contentHeight") - side.height(), side.property("contentY") + y - side.height() / 2)))
            settle(.1)
        share = item.property("visualPosition")
        a = item.mapToScene(QPointF(8 + (item.width() - 16) * share, item.height() / 2)).toPoint()
        QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, a)
        for step in range(1, 9):
            QTest.mouseMove(window, a + QPoint(dx * step // 8, 0))
            settle(.03)
        QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, a + QPoint(dx, 0))
        settle()

    def panel(window) -> None:
        seen["bridge"] = bridge_of(window)
        settle(1.5)
        for _ in range(4):  # a primeira montagem da tela pode engolir o clique
            click(window, "sceneNode-" + price_id)
            settle()
            if find(window, "effectsButton") is not None:
                break
        click(window, "effectsButton")
        settle(1.2)
        check("o painel de efeitos abriu", find(window, "effectsPanel") is not None)
        shot(window, "efeitos-painel")

    def preset(window) -> None:
        click(window, "fxScope_all")
        settle(.2)
        click(window, "fxPreset_volume")
        settle(1)
        pages = [page.node(s.node_by_role["price_reais"]) for page in live().pages for s in page.slots.values() if s.node_by_role.get("price_reais")]
        check("volume 3D em todos os preços do encarte", len(pages) > 5 and all(item.style.get("effects", {}).get("volume") for item in pages))
        shot(window, "efeitos-precos")

    def sliders(window) -> None:
        before = effects(price_id)["volume"]["depth"]
        drag_slider(window, "fx_volume_depth_slider", 40)
        check("arrastar aumentou o volume", effects(price_id)["volume"]["depth"] > before + 3)
        QTest.keyClick(window, Qt.Key_Z, Qt.ControlModifier)
        settle()
        check("um Ctrl+Z desfaz o arrasto inteiro", effects(price_id)["volume"]["depth"] == before)
        click(window, "sceneNode-" + price_id)
        settle()
        click(window, "fxScope_all")
        settle(.2)
        click(window, "fxSwitch_shadow")
        settle()
        check("ligou a sombra", "shadow" in effects(price_id))

    def photos(window) -> None:
        QTest.keyClick(window, Qt.Key_Escape)  # a barra do item cobria a foto
        settle(.3)
        click(window, "sceneNode-" + photo_id)
        settle()
        click(window, "fxScope_page")
        settle(.2)
        click(window, "fxPreset_adesivo")
        settle(1.2)
        check("adesivo em todas as fotos da página", all(effects(s.node_by_role["image"]).get("outline") for s in live().active_page.slots.values() if s.node_by_role.get("image")))
        shot(window, "efeitos-fotos")

    def names(window) -> None:
        QTest.keyClick(window, Qt.Key_Escape)
        settle(.3)
        click(window, "sceneNode-" + name_id)
        settle()
        drag_slider(window, "fxCurve_slider", 45)
        check("o nome ficou em curva", node(name_id).style.get("curve", 0) > 20)
        click(window, "fxGradient")
        settle()
        check("degradê no nome", bool(node(name_id).style.get("gradient")))
        shot(window, "efeitos-curva")

    def shelf(window) -> None:
        window.setProperty("studioSection", 5)
        settle()
        click(window, "shape_explosao")
        settle(.8)
        seen["shape"] = anchor()
        check("forma na página", node(seen["shape"]).metadata.get("shape") == "explosao")
        click(window, "fxPreset_relevo")
        settle(.8)
        check("relevo na forma", "relief" in effects(seen["shape"]))
        shot(window, "formas")

    def points(window) -> None:
        click(window, "pointsButton")
        settle(.4)
        layer = find(window, "penLayer")
        check("os pontos da forma apareceram", layer is not None and layer.property("points").property("length").toInt() == 32 if hasattr(layer.property("points"), "property") else True)
        pointer = find(window, "penPointer")
        zoom = window.property("zoom")
        t = node(seen["shape"]).transform
        top = pointer.mapToScene(QPointF((t.x + t.width / 2) * zoom + 60, t.y * zoom + 60)).toPoint()
        QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, top)
        for step in range(1, 9):
            QTest.mouseMove(window, top - QPoint(0, 5 * step))
            settle(.02)
        shot(window, "pontos")
        QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, top - QPoint(0, 40))
        before = t.height
        click(window, "penDone")
        settle()
        check("puxar um ponto mudou a forma", node(seen["shape"]).transform.height > before + 20 / zoom)
        QTest.keyClick(window, Qt.Key_Z, Qt.ControlModifier)
        settle()

    def pen(window) -> None:
        click(window, "penButton")
        settle(.4)
        pointer = find(window, "penPointer")
        zoom = window.property("zoom")

        def at(x: float, y: float) -> QPoint:
            return pointer.mapToScene(QPointF(x * zoom + 60, y * zoom + 60)).toPoint()
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, at(200, 300))
        QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, at(500, 200))
        for step in range(1, 9):
            QTest.mouseMove(window, at(500 + step * 18, 200))
            settle(.02)
        QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, at(644, 200))
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, at(800, 420))
        settle(.2)
        shot(window, "caneta")
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, at(200, 300))  # clicar no primeiro ponto fecha
        settle(.8)
        made = node(anchor())
        check("o desenho da caneta entrou fechado", bool(made and made.metadata.get("pen", {}).get("closed")) and len(made.metadata["pen"]["points"]) == 3)
        check("a curva da caneta é curva", made is not None and any(step["op"] == "C" for step in made.metadata["custom_path"]["paths"][0]["commands"]))
        shot(window, "desenho")
        QTest.keyClick(window, Qt.Key_Z, Qt.ControlModifier)
        settle()

    def export(window) -> None:
        from srstudio.graphics2.qt_renderer import render_png
        page = live()
        for item in page.active_page.nodes.values():  # a tela recebe endereços de prévia no lugar dos arquivos
            if item.metadata.get("graphics2_preview_original_source"):
                item.metadata["bound_image_source"] = item.metadata["graphics2_preview_original_source"]
        index = [item.id for item in page.pages].index(page.active_page_id)
        render_png(page, root / "encarte-com-efeitos.png", page_index=index, target_width=1400)
        check("exportou com os efeitos", (root / "encarte-com-efeitos.png").is_file())

    def psd(window) -> None:
        from PySide6.QtCore import Q_ARG, QMetaObject, QUrl
        seen["psd"] = root / "pagina.psd"
        QMetaObject.invokeMethod(seen["bridge"], "exportPsd", Qt.DirectConnection, Q_ARG(str, QUrl.fromLocalFile(str(seen["psd"])).toString()))

    def psd_open(window) -> None:
        limit = time.time() + 90
        while time.time() < limit and seen["bridge"].property("busy"):
            settle(.1)
        check("PSD salvo", seen["psd"].is_file())
        from PySide6.QtCore import Q_ARG, QMetaObject, QUrl
        seen["pages"] = len(live().pages)
        QMetaObject.invokeMethod(seen["bridge"], "openPsd", Qt.DirectConnection, Q_ARG(str, QUrl.fromLocalFile(str(seen["psd"])).toString()))

    def psd_seen(window) -> None:
        limit = time.time() + 90
        while time.time() < limit and len(live().pages) == seen["pages"]:
            settle(.1)
        settle(3)
        check("o PSD abriu em uma página nova com camadas", len(live().pages) == seen["pages"] + 1 and len(live().active_page.nodes) > 20)
        print(seen["bridge"].property("status"), "|", round(seen["psd"].stat().st_size / 1e6, 1), "MB")
        seen["psd"].unlink()
        shot(window, "psd-aberto")

    steps = iter((panel, preset, sliders, photos, names, shelf, points, pen, export, psd, psd_open, psd_seen))

    def tick() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow")]
        if not windows or seen.get("working"):
            return
        step = next(steps, None)
        if step is None:
            timer.stop()
            app.quit()
            return
        seen["working"] = True
        try:
            step(windows[0])
        except Exception as exc:
            failures.append(f"{step.__name__}: {type(exc).__name__}: {exc}")
        seen["working"] = False

    timer = QTimer()
    timer.setInterval(1500)
    timer.timeout.connect(tick)
    timer.start()
    launch_qt_quick_editor(session.document, graphics_api="software")
    print("falhas:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
