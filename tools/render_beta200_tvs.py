#!/usr/bin/env python3
"""Beta 2.0: mandar o vídeo do painel para as TVs, na janela de verdade do Estúdio e com um site de mentira."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    home = root / "home200"
    shutil.rmtree(home, ignore_errors=True)
    data = home / ".srstudio5"
    data.mkdir(parents=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home), XDG_CONFIG_HOME=str(home), SR_STUDIO_G2_AUTOSAVE_ROOT=str(home / "autosave"))
    from PySide6.QtCore import QObject, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlEngine
    from PySide6.QtTest import QTest
    from test_tvs_200 import Site

    from srstudio import access
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    from srstudio.products import tv_site
    from srstudio.tutorial_seen import SeenTutorial

    site = Site()
    tv_site.PORT = site.server.server_address[1]
    (data / "ciss.json").write_text(json.dumps({"address": "127.0.0.1", "user": "lucas", "access": "sr=1", "until": (datetime.now() + timedelta(hours=3)).isoformat()}), encoding="utf-8")
    app = QGuiApplication.instance() or QGuiApplication(["render-200"])
    assert app
    access.use(access.Person("ana", "Ana Paula", "owner", access.permissions_of("owner")))
    SeenTutorial(access.Door(), key="studio").done("ana")
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [{"id": str(n), "code": f"T{n}", "name": f"DETERGENTE YPE {n}00ML", "price": 4.98 + n, "unit": "UN"} for n in range(1, 10)]
    limit = datetime.now() + timedelta(days=3)
    result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "ofertas-limpeza", "city": "nova-ponte", "date": f"{limit:%d/%m/%Y}"})
    assert result.ok, result.message
    video = home / "painel.mp4"
    video.write_bytes(b"video-de-teste" * 5000)
    failures: list[str] = []

    def check(right: bool, text: str) -> None:
        print(("ok  " if right else "ERRO ") + text, flush=True)
        if not right:
            failures.append(text)

    def walk(window) -> None:
        window.resize(1366, 768)
        bridge = QQmlEngine.contextForObject(window).contextProperty("sceneBridge")

        def wait(ready, seconds: float = 8) -> None:
            for _ in range(int(seconds * 20)):
                if ready():
                    return
                QTest.qWait(50)

        def shot(name: str) -> None:
            QTest.qWait(500)
            window.grabWindow().save(str(root / f"super-200-{name}.png"))
        window.setProperty("studioSection", 9)
        QTest.qWait(1500)
        bridge.fileJobDone.emit(True, "video", str(video), f"Painel animado pronto: painel.mp4, 24 segundos.\n{home}")
        QTest.qWait(400)
        button = window.findChild(QObject, "tvSendOpen")
        check(bool(button.property("visible")), "o botão aparece depois do vídeo")
        shot("tv-1-pronto")
        button.clicked.emit()
        QTest.qWait(500)
        until = window.findChild(QObject, "tvSendUntil")
        check(until.property("text") == f"{limit:%d/%m/%Y}", "a data vem da validade do encarte")
        shot("tv-2-data")
        until.setProperty("text", "01/01/2020")
        window.findChild(QObject, "tvSendNow").clicked.emit()
        QTest.qWait(300)
        check("passou" in window.findChild(QObject, "tvSendTrouble").property("text"), "data velha é recusada")
        until.setProperty("text", f"{limit:%d/%m/%Y}")
        window.findChild(QObject, "tvSendNow").clicked.emit()
        wait(lambda: len(site.rows) == 2 and not bridge.property("busy"))
        check(str(bridge.property("status")).startswith("Vídeo nas TVs do meio até"), str(bridge.property("status")))
        shot("tv-3-enviado")
        kept = json.loads((data / "tvs.json").read_text(encoding="utf-8"))
        check(len(site.rows) == 2 and kept[0]["until"] == f"{limit:%Y-%m-%d}", "o vídeo está no site e a data ficou guardada")
        site.errors = ["arquivo grande"]
        bridge.sendToTvs(f"{limit:%d/%m/%Y}")
        wait(lambda: not bridge.property("busy"))
        check("arquivo grande" in str(bridge.property("status")) and bool(button.property("visible")), "a recusa do site é dita")
        shot("tv-4-recusa")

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
