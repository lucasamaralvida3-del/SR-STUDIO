#!/usr/bin/env python3
"""Beta 1.34: exportar de verdade, com a conferência cheia de avisos e a janela de salvar do Windows."""
from __future__ import annotations

import argparse
import ctypes
import os
import sys
import time
import traceback
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def native_dialogs() -> list[tuple[int, str, str]]:
    """As janelas de salvar do Windows abertas por este programa: (janela, título, nome do arquivo)."""
    user = ctypes.windll.user32
    found: list[tuple[int, str, str]] = []
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def words(handle) -> str:
        text = ctypes.create_unicode_buffer(600)
        user.SendMessageTimeoutW(ctypes.c_void_p(handle), 0x000D, 600, text, 2, 500, None)
        return text.value

    def kind(handle) -> str:
        text = ctypes.create_unicode_buffer(200)
        user.GetClassNameW(ctypes.c_void_p(handle), text, 200)
        return text.value

    def visit(handle, _extra) -> bool:
        owner = ctypes.c_ulong()
        user.GetWindowThreadProcessId(ctypes.c_void_p(handle), ctypes.byref(owner))
        if owner.value == os.getpid() and user.IsWindowVisible(ctypes.c_void_p(handle)) and kind(handle) == "#32770":
            edits: list[str] = []
            user.EnumChildWindows(ctypes.c_void_p(handle), proto(lambda child, _x: (edits.append(words(child)) if kind(child) == "Edit" else None) or True), None)
            found.append((handle, words(handle), " | ".join(edits)))
        return True
    user.EnumWindows(proto(visit), None)
    return found


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    home = root / "exportar134"
    home.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(home / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(home / "autosave")
    yesterday = f"{date.today() - timedelta(days=1):%d/%m/%Y}"
    from PySide6.QtCore import QPoint, QPointF, Qt, QTimer
    from PySide6.QtGui import QGuiApplication, QImage
    from PySide6.QtTest import QTest

    from srstudio.graphics2 import qt_host
    from srstudio.graphics2.item_slot_host import ItemSlotCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    app = QGuiApplication.instance() or QGuiApplication(["exportar-134"])
    offers = (("PICANHA BOVINA", "59.90"), ("MAMINHA BOVINA", "39.90"), ("COSTELA BOVINA", "24.90"), ("LINGUICA TOSCANA", "17.90"), ("BACON EM CUBOS", "31.50"),
              ("ACEM BOVINO", "37.86"), ("FRANGO RESFRIADO", "8.99"))
    from PIL import Image, ImageDraw
    pictures = []
    for n in range(len(offers)):
        picture = Image.new("RGBA", (600, 460), (0, 0, 0, 0))
        ImageDraw.Draw(picture).ellipse((60, 40, 540, 420), fill=(150 + 12 * n, 60 + 20 * n, 50, 255), outline=(60, 20, 20, 255), width=10)
        picture.save(home / f"foto{n}.png")
        pictures.append(str(home / f"foto{n}.png"))
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [{"id": str(n), "code": f"T{n}", "name": name, "original_name": name, "price": price, "unit": "KG", "validity": yesterday, "image_path": pictures[n] if n < 6 else ""} for n, (name, price) in enumerate(offers)]
    result = ItemSlotCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "quinta-file-natal", "city": "santa-juliana", "date": yesterday, "model": "original"})
    assert result.ok, result.message
    hosts: list = []
    original = qt_host.photo_slots

    def watched(base, host):
        hosts.append(host)
        return original(base, host)
    qt_host.photo_slots = watched
    qt_host.GraphicsCommandRouter = ItemSlotCommandRouter
    failures: list[str] = []

    def check(right: bool, text: str) -> None:
        print(("ok  " if right else "ERRO ") + text, flush=True)
        if not right:
            failures.append(text)

    def window():
        return next((item for item in QGuiApplication.topLevelWindows() if hasattr(item, "grabWindow") and item.isVisible()), None)

    def settle(seconds: float = .5) -> None:
        limit = time.time() + seconds
        while time.time() < limit:
            app.processEvents()
            time.sleep(.01)

    def find(name: str):
        waiting = [window().contentItem()]
        while waiting:
            item = waiting.pop(0)
            if not item.isVisible():
                continue
            if item.objectName() == name:
                return item
            waiting += item.childItems()
        return None

    def texted(words: str, kind: str = ""):
        waiting = [window().contentItem()]
        while waiting:
            item = waiting.pop(0)
            if not item.isVisible():
                continue
            if words in (str(item.property("placeholderText") or ""), str(item.property("text") or ""), str(item.property("label") or "")) and kind in item.metaObject().className():
                return item
            waiting += item.childItems()
        return None

    def middle(item) -> QPoint:
        return item.mapToScene(QPointF(item.property("width") / 2, item.property("height") / 2)).toPoint()

    def page():
        return hosts[-1].session.page

    def offer(name: str):
        return next(slot for slot in page().slots.values() if name in str((slot.metadata.get("product_snapshot") or {}).get("name") or ""))

    def where(node_id: str) -> QPoint:
        item = find("sceneNode-" + node_id)
        assert item is not None, node_id
        return middle(item)

    def click(at: QPoint, button=Qt.LeftButton, keys=Qt.NoModifier) -> None:
        QTest.mouseMove(window(), at)
        settle(.05)
        QTest.mouseClick(window(), button, keys, at)
        settle(.3)

    def shot(name: str) -> None:
        from PIL import ImageGrab
        ImageGrab.grab().save(root / f"exportar-134-{name}.png")

    def run() -> None:
        from PySide6.QtCore import QObject, QSettings, qInstallMessageHandler

        def said(_kind, _context, text: str) -> None:
            print("    Qt:", text, flush=True)
            if "Error" in text:
                failures.append(text[:120])
        qInstallMessageHandler(said)

        def states() -> list:
            return [(item.property("title"), item.property("visible"), item.property("currentFolder").toString()) for item in window().findChildren(QObject)
                    if "FolderDialog" in item.metaObject().className() or "FileDialog" in item.metaObject().className() and item.property("visible")]
        saved = home / "Encartes da loja"
        saved.mkdir(exist_ok=True)
        for name, form, every, folder in (("jpg-todas", "jpg", True, saved), ("png-uma", "png", False, saved), ("pdf", "pdf", True, saved), ("pdf-sem-pasta", "pdf", True, None)):
            settings = QSettings("SRStudio", "GraphicsEditor")
            settings.setValue("saveFolder", str(folder)) if folder else settings.remove("saveFolder")
            settings.sync()
            before = {item for item in home.rglob("*") if item.is_file()}
            click(middle(find("exportButton")))
            window().setProperty("exportFormat", form)
            window().setProperty("exportAll", every)
            settle(.6)
            go = find("exportGoButton")
            check(go is not None, f"{name}: a janela Exportar abriu")
            if go is None:
                continue
            click(middle(go))
            settle(.6)
            anyway = find("exportAnywayButton")
            check(anyway is not None, f"{name}: a conferência mostrou o que falta")
            if anyway is not None:
                click(middle(anyway))
            for _ in range(5):
                settle(.5)
                print("    ", states(), window().property("pendingExport"), window().property("showCheck"), window().property("exportAll"), flush=True)
            dialogs = native_dialogs()
            print("    janelas:", dialogs, "| aviso:", find("statusLabel") and find("statusLabel").property("text"), flush=True)
            shot(name)
            check(len(dialogs) == 1, f"{name}: a janela de salvar do Windows abriu")
            for handle, _title, _file in dialogs:
                ctypes.windll.user32.PostMessageW(ctypes.c_void_p(handle), 0x0111, 1, 0)
            limit = time.time() + 40
            made: list = []
            while time.time() < limit and not made:
                settle(1)
                made = [item.name for item in home.rglob("*") if item.is_file() and item not in before and item.suffix in (".jpg", ".png", ".pdf")]
            settle(4)
            print("    arquivos:", made, flush=True)
            check(bool(made) or folder is None, f"{name}: o arquivo foi gravado")
            shot(name + "-fim")

    def start() -> None:
        try:
            settle(3)
            run()
        except Exception:
            traceback.print_exc()
            failures.append("parou no meio")
        window().setProperty("leaving", True)
        app.quit()

    import faulthandler
    faulthandler.dump_traceback_later(420, exit=True)  # janela presa: mostra onde e termina
    QTimer.singleShot(4000, start)
    qt_host.launch_qt_quick_editor(session.document, graphics_api="software")
    print("FALHAS:", failures, flush=True)
    sys.stdout.flush()
    os._exit(1 if failures else 0)


if __name__ == "__main__":
    main()
