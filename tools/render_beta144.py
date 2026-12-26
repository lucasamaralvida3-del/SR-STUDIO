#!/usr/bin/env python3
"""Tutorial do Estúdio de Encartes na janela de verdade (Beta 1.44)."""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
NAMES = ("DETERGENTE YPÊ 500ML", "SABÃO EM PÓ BRILHANTE 2,2KG", "AMACIANTE DOWNY 1L", "ÁGUA SANITÁRIA QBOA 2L", "DESINFETANTE PINHO SOL 1L", "ESPONJA MULTIUSO BOMBRIL 4X1",
         "ARROZ PATOSUL 5KG", "CAFÉ 3 CORAÇÕES 500G", "AÇÚCAR DELTA 5KG")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    home = root / "home144"
    shutil.rmtree(home, ignore_errors=True)  # sempre como num PC novo
    home.mkdir(parents=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home), SR_STUDIO_G2_AUTOSAVE_ROOT=str(home / "autosave"))
    from PySide6.QtCore import QObject, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest

    from srstudio import access
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_bank import find_bank_photo
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    from srstudio.tutorial_seen import SeenTutorial
    app = QGuiApplication.instance() or QGuiApplication(["render-144"])
    SeenTutorial(access.Door(), key="studio")  # o programa principal faz isto antes do login
    access.use(access.Person("ana", "Ana Paula", "owner", access.permissions_of("owner")))
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [{"id": str(n), "code": f"T{n}", "name": name, "price": 4.98 + n, "unit": "UN", **({"image_path": str(found["path"])} if (found := find_bank_photo(name)) else {})}
                                             for n, name in enumerate(NAMES)]
    result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "ofertas-limpeza", "city": "nova-ponte", "date": "28 A 31/12/2026"})
    assert result.ok, result.message
    failures: list[str] = []

    def check(right: bool, text: str) -> None:
        print(("ok  " if right else "ERRO ") + text, flush=True)
        if not right:
            failures.append(text)

    def shot(window, name: str) -> None:
        window.grabWindow().save(str(root / f"estudio-144-{name}.png"))

    def wait(milliseconds: int) -> None:
        QTest.qWait(milliseconds)

    def theme(window, name: str) -> None:
        from PySide6.QtQml import QQmlEngine
        QQmlEngine.contextForObject(window).contextProperty("sceneBridge").setUiTheme(name)

    def walk(window) -> None:
        window.resize(1600, 900)
        tour = window.findChild(QObject, "studioTutorial")
        for _ in range(60):
            if tour.property("visible"):
                break
            wait(250)
        check(tour.property("visible"), "abre sozinho na primeira vez")
        total = len(tour.property("steps").toVariant())
        for number in range(total):
            wait(700)
            step, spot = tour.property("step").toVariant(), tour.property("spot")
            check(tour.property("index") == number and (("target" in step) == (spot.width() > 0)), f"passo {number + 1}: {step['title']}")
            card = window.findChild(QObject, "studioTutorialCard")
            inside = card.property("x") >= 0 and card.property("y") >= 0 and card.property("x") + card.property("width") <= window.width() and card.property("y") + card.property("height") <= window.height()
            check(inside, "o cartão cabe na janela")
            check(window.findChild(QObject, "studioTutorialArt").property("implicitWidth") == 880, "a figura abriu")
            shot(window, f"{number + 1:02d}-{step['id']}")
            QTest.keyClick(window, Qt.Key.Key_Right)
        wait(500)
        check(not tour.property("visible"), "termina no último passo")
        check(not SeenTutorial(access.Door(), key="studio").pending("ana"), "fica anotado que a pessoa já viu")
        wait(2500)
        check(not tour.property("visible"), "não abre de novo")
        helper = window.findChild(QObject, "studioHelp")
        helper.setProperty("visible", True)
        wait(500)
        shot(window, "20-ajuda")
        helper.setProperty("visible", False)
        theme(window, "dark")
        window.resize(1100, 680)
        wait(500)
        helper.tutorialAsked.emit()
        for number in range(1, 10):
            wait(300)
            QTest.keyClick(window, Qt.Key.Key_Right)
            wait(500)
            card = window.findChild(QObject, "studioTutorialCard")
            check(card.property("y") >= 0 and card.property("y") + card.property("height") <= window.height(), f"janela pequena, passo {number + 1}")
            if number in (3, 4, 7):
                shot(window, f"21-pequena-{number + 1}")
        grid = window.property("showGrid")
        QTest.keyClick(window, Qt.Key.Key_G)
        wait(200)
        check(window.property("showGrid") == grid, "os atalhos esperam o tutorial terminar")
        QTest.keyClick(window, Qt.Key.Key_Escape)
        wait(400)
        check(not tour.property("visible") and window.property("studioSection") == 0, "Esc pula")

    def begin() -> None:
        windows = [item for item in QGuiApplication.topLevelWindows() if hasattr(item, "grabWindow")]
        if not windows:
            QTimer.singleShot(300, begin)
            return
        try:
            walk(windows[0])
        except Exception as exc:  # noqa: BLE001
            import traceback
            traceback.print_exc()
            failures.append(repr(exc))
        print("FALHAS:", failures, flush=True)
        os._exit(int(bool(failures)))

    QTimer.singleShot(1500, begin)
    launch_qt_quick_editor(session.document, graphics_api="software")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
