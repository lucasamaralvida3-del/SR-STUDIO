#!/usr/bin/env python3
"""Beta 1.12: os produtos sem foto no Estúdio de Encartes com "Pesquisar no Google" e "Colar imagem copiada"."""
from __future__ import annotations

import argparse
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
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata112")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave112")
    from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QTimer, QUrl, Slot
    from PySide6.QtGui import QDesktopServices, QGuiApplication, QImage
    from PySide6.QtTest import QTest

    class Catcher(QObject):  # o "navegador" do teste: só anota o endereço
        def __init__(self, sink):
            super().__init__()
            self.sink = sink

        @Slot(QUrl)
        def handle(self, url) -> None:
            self.sink.append(url.toString())

    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.qt_host import launch_qt_quick_editor

    import faulthandler
    faulthandler.dump_traceback_later(150, exit=True)  # se travar, mostra onde e sai
    app = QGuiApplication.instance() or QGuiApplication(["beta112"])
    session = GraphicsSession(GraphicsDocument())
    names = ("LINGUIÇA CASEIRA BIQUINHO", "PÃO ALHO BOTELHO 350G", "SALSICHA AVIVAR", "MOCOTÓ")
    session.document.metadata["products"] = [
        {"id": str(i), "code": f"T{i}", "name": name, "original_name": name, "price": 9.9 + i, "unit": "KG"} for i, name in enumerate(names)]
    failures: list[str] = []
    opened: list[str] = []

    def settle(seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            time.sleep(.01)

    def find(window, name: str):
        waiting = [window.contentItem()]
        found = []
        while waiting:
            item = waiting.pop(0)
            if item.objectName() == name and item.isVisible():
                found.append(item)
            waiting += item.childItems()
        return found

    def tick() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow")]
        if not windows:
            QTimer.singleShot(300, tick)
            return
        window = windows[0]
        try:
            window.resize(1600, 1000)
            settle(3.0)
            searches, pastes = find(window, "searchProductImage"), find(window, "pasteProductImage")
            print(f"Pesquisar: {len(searches)} | Colar: {len(pastes)}", flush=True)
            if not searches or len(searches) != len(pastes):
                failures.append("os produtos sem foto não mostram Pesquisar e Colar")
            image = window.grabWindow()
            image.save(str(root / "foto-112-produtos-sem-foto.png"))
            catcher = Catcher(opened)
            QDesktopServices.setUrlHandler("https", catcher, "handle")

            def click(item) -> None:
                point = item.mapToScene(QPointF(item.width() / 2, item.height() / 2))
                QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, QPoint(round(point.x()), round(point.y())))
            if searches:  # pesquisar: o endereço vai para o navegador
                click(searches[0])
                settle(.8)
            print("Abriu:", opened[:1], flush=True)
            if not opened or "tbm=isch" not in opened[0]:
                failures.append("Pesquisar no Google não abriu o Google Imagens")
            if pastes:  # colar: uma foto copiada vira a foto do produto
                picture = QImage(320, 240, QImage.Format.Format_RGB32)
                picture.fill(0xE5322D)
                QGuiApplication.clipboard().setImage(picture)
                print("Colando...", flush=True)
                click(pastes[0])
                print("Colou.", flush=True)
                settle(3.0)
                still = find(window, "searchProductImage")
                print(f"Depois de colar, ainda sem foto: {len(still)}", flush=True)
                if len(still) != len(searches) - 1:
                    failures.append("a foto colada não foi para o produto")
                window.grabWindow().save(str(root / "foto-112-depois-de-colar.png"))
        except Exception as error:  # noqa: BLE001
            failures.append(f"{type(error).__name__}: {error}")
        print("\n".join(failures) or "Pesquisar e colar fotografados.")
        app.exit(1 if failures else 0)

    QTimer.singleShot(1200, tick)
    launch_qt_quick_editor(session.document, graphics_api="software")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
