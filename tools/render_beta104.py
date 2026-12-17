#!/usr/bin/env python3
"""Editar foto com o Qt e o motor reais: abre pelo encarte, usa as ferramentas com o mouse e põe de volta."""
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
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata104")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave104")
    from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest

    from srstudio.graphics2 import photo_engine, product_bank
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.direct_edit import original_photo
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_categories import category_of_name
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    app = QGuiApplication.instance() or QGuiApplication(["beta104"])
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    picked = [name for name in names if category_of_name(name) == "acougue"][:9]
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [
        {"id": str(i), "code": f"T{i}", "name": name, "original_name": name, "price": 12.89, "retail_price": 150.0, "unit": "KG", "image_path": str(product_bank.find_bank_photo(name)["path"])}
        for i, name in enumerate(picked)]
    result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "quinta-file", "city": "santa-juliana", "date": "17/12/2026", "model": "original"})
    assert result.ok, result.message
    slot = next(slot for slot in session.page.slots.values() if slot.metadata.get("product_snapshot") and slot.node_by_role.get("image"))
    photo_id, name_id = slot.node_by_role["image"], slot.node_by_role["name"]
    failures: list[str] = []
    seen: dict[str, object] = {}

    def live(window):
        """O encarte que o editor tem agora (o Ctrl+Z troca o documento inteiro por outro)."""
        from PySide6.QtQml import qmlContext
        raw = json.loads(qmlContext(window).contextProperty("sceneBridge").property("sceneJson"))
        for page in raw["pages"]:
            for item in page["nodes"].values():
                item.pop("selected", None)  # só a tela usa
        return GraphicsDocument.from_dict(raw)

    def source(window) -> str:
        return str(photo(window).metadata["graphics2_preview_original_source"])

    def photo(window):
        return live(window).active_page.node(photo_id)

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
        side = find(window, "photoSide")
        if side is not None:  # rola o painel da direita até o botão aparecer
            y = item.mapToItem(side, QPointF(0, 0)).y()
            if item.mapToScene(QPointF(0, 0)).x() > side.mapToScene(QPointF(0, 0)).x() - 2 and not 0 <= y <= side.height() - item.height():
                side.setProperty("contentY", max(0, min(side.property("contentHeight") - side.height(), side.property("contentY") + y - side.height() / 2)))
                app.processEvents()
        QTest.mouseClick(window, Qt.LeftButton, modifiers, item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())

    def desk(window):
        return find(window, "photoStudio")

    def info(window) -> dict:
        value = desk(window).property("info")
        return dict(value.toVariant() if hasattr(value, "toVariant") else value)

    def spot(window, x: float, y: float) -> QPoint:
        """Um lugar da foto, de 0 a 1."""
        view = find(window, "photoView")
        return view.mapToScene(QPointF(view.width() * x, view.height() * y)).toPoint()

    def drag(window, places, modifiers=Qt.NoModifier, name: str = "") -> None:
        points = [spot(window, *place) for place in places]
        QTest.mousePress(window, Qt.LeftButton, modifiers, points[0])
        for a, b in zip(points, points[1:], strict=False):
            for step in range(1, 9):
                QTest.mouseMove(window, a + (b - a) * step / 8)
                app.processEvents()
        if name:
            shot(window, name)
        QTest.mouseRelease(window, Qt.LeftButton, modifiers, points[-1])

    def shot(window, name: str) -> None:
        window.grabWindow().save(str(root / f"tela-{name}.png"))

    def check(what: str, ok: bool) -> None:
        print("ok " if ok else "FALHOU", what)
        if not ok:
            failures.append(what)

    def ready(window, seconds: float = 25.0) -> None:
        """Espera a próxima figura pronta; cada ação termina com uma."""
        limit = time.time() + seconds
        while time.time() < limit and (desk(window) is None or info(window).get("busy") or info(window).get("serial") == seen.get("serial")):
            app.processEvents()
            time.sleep(.02)
        seen["serial"] = info(window).get("serial") if desk(window) else None
        for _ in range(12):  # o controle arrastado ainda pode mandar mais uma
            app.processEvents()
            time.sleep(.02)
        seen["serial"] = info(window).get("serial") if desk(window) else None

    def open_photo(window) -> None:
        check("o motor de foto está instalado", photo_engine.available())
        seen["source"] = source(window)
        click(window, "sceneNode-" + photo_id)
        app.processEvents()
        shot(window, "encarte-antes")
        click(window, "editPhotoButton")
        app.processEvents()
        check("o botão Editar foto abre a janela", bool(desk(window)))
        ready(window)
        click(window, "photoCancel")
        for _ in range(10):
            app.processEvents()
        check("cancelar sem mudanças fecha direto", desk(window) is None)
        item = find(window, "sceneNode-" + photo_id)
        QTest.mouseDClick(window, Qt.LeftButton, Qt.NoModifier, item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())

    def opened(window) -> None:
        ready(window)
        check("a janela abriu com a foto", bool(desk(window)) and bool(info(window).get("open")))
        shot(window, "foto-aberta")

    def box(window) -> None:
        click(window, "photoTool_caixa")
        drag(window, [(.06, .06), (.94, .94)], name="foto-caixa")
        ready(window)
        check("a caixa selecionou", bool(info(window).get("selected")))
        shot(window, "foto-selecionada")

    def keys(window) -> None:
        QTest.keyClick(window, Qt.Key_Delete)  # apaga a seleção, e não o produto do encarte
        ready(window)
        check("Delete valeu para a foto", info(window).get("undo") == "Apagar a seleção" and photo(window) is not None)
        QTest.keyClick(window, Qt.Key_Z, Qt.ControlModifier)
        ready(window)
        check("Ctrl+Z valeu para a foto", bool(info(window).get("selected")) and photo(window) is not None)
        QTest.keyClick(window, Qt.Key_Escape)
        ready(window)
        check("Esc limpou a seleção", not info(window).get("selected") and bool(desk(window)))

    def brush(window) -> None:
        click(window, "photoTool_pincel")
        drag(window, [(.4, .5), (.6, .5)], name="foto-pincel")
        ready(window)
        check("o pincel inteligente selecionou", bool(info(window).get("selected")))
        click(window, "photoFill")
        ready(window)
        check("apagou e completou", info(window).get("undo") == "Apagar e completar")
        shot(window, "foto-completada")
        click(window, "photoUndo")
        ready(window)
        QTest.keyClick(window, Qt.Key_Escape)
        ready(window)

    def heal(window) -> None:
        click(window, "photoTool_sujeira")
        drag(window, [(.45, .45), (.52, .5)], name="foto-sujeira")
        ready(window)
        check("apagou a sujeira", info(window).get("undo") == "Apagar sujeira")
        click(window, "photoTool_carimbo")
        QTest.mouseClick(window, Qt.LeftButton, Qt.AltModifier, spot(window, .4, .6))
        drag(window, [(.6, .6), (.64, .62)], name="foto-carimbo")
        ready(window)
        check("carimbou", info(window).get("undo") == "Carimbo")

    def tone(window) -> None:
        click(window, "photoPreset_carne")
        ready(window)
        check("ajuste pronto", dict(info(window)["tone"])["red"] > 0)
        knob = find(window, "photoTone_light")
        side = find(window, "photoSide")
        side.setProperty("contentY", min(side.property("contentHeight") - side.height(), side.property("contentY") + knob.mapToItem(side, QPointF(0, 0)).y() - 200))
        app.processEvents()
        a = knob.mapToScene(QPointF(knob.width() / 2 + 8, knob.height() / 2)).toPoint()
        QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, a)
        for step in range(1, 12):
            QTest.mouseMove(window, a + QPoint(step * 5, 0))
            app.processEvents()
        QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, a + QPoint(55, 0))
        ready(window)
        check("arrastar a luz mudou a foto", dict(info(window)["tone"])["light"] > 20)
        shot(window, "foto-cor")
        click(window, "photoTurn")
        ready(window)
        check("girou", info(window).get("undo") == "Girar")
        click(window, "photoUndo")
        ready(window)

    def crop(window) -> None:
        click(window, "photoTool_cortar")
        width = info(window)["width"]
        drag(window, [(.1, .1), (.9, .9)], name="foto-corte")
        ready(window)
        check("cortou", .7 * width < info(window)["width"] < .9 * width)
        click(window, "photoSubject")
        ready(window)
        check("achou o produto", bool(info(window).get("selected")))
        shot(window, "foto-produto")
        QTest.keyClick(window, Qt.Key_Escape)
        ready(window)

    def night(window) -> None:
        from srstudio.settings.store import SettingsStore
        store = SettingsStore()
        settings = store.load()
        settings.theme = "dark"
        store.save(settings)

    def use(window) -> None:
        shot(window, "foto-noturno")
        click(window, "photoCancel")  # pergunta antes de perder o trabalho
        app.processEvents()
        check("cancelar com mudanças pergunta antes", bool(desk(window)))
        shot(window, "foto-sair")
        QTest.keyClick(window, Qt.Key_Escape)
        app.processEvents()

    def used(window) -> None:
        click(window, "photoUse")
        for _ in range(100):
            app.processEvents()
            time.sleep(.02)
        check("a janela fechou", desk(window) is None)
        check("a foto editada entrou no encarte", source(window) != seen["source"] and Path(source(window)).is_file() and original_photo(photo(window), source(window)) == seen["source"])
        check("o nome do produto continua lá", live(window).active_page.node(name_id) is not None)
        shot(window, "encarte-com-foto")

    def undo(window) -> None:
        QTest.keyClick(window, Qt.Key_Z, Qt.ControlModifier)
        for _ in range(20):
            app.processEvents()
            time.sleep(.02)
        check("Ctrl+Z no encarte volta a foto", source(window) == seen["source"])

    steps = iter((open_photo, opened, box, keys, brush, heal, tone, crop, night, use, used, undo))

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
