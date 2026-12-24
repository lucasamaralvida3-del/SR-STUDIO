#!/usr/bin/env python3
"""Beta 1.32: o Estúdio de verdade salvando, exportando e saindo, com o arquivo livre e com o arquivo preso."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve() / "estudio132"
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave")
    from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt, QTimer
    from PySide6.QtGui import QGuiApplication, QImage, QPainter

    from srstudio.graphics2 import autosave, qt_host
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.package import load_package, save_package
    from srstudio.graphics2.project_session import replaced_flyer
    app = QGuiApplication.instance() or QGuiApplication(["render-132"])
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [{"id": str(n), "code": f"T{n}", "name": name, "price": price, "unit": "KG"}
                                             for n, (name, price) in enumerate((("PICANHA BOVINA", "59.90"), ("MAMINHA BOVINA", "39.90"), ("COSTELA BOVINA", "24.90")))]
    result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "ofertas-acougue", "city": "nova-ponte", "date": "21 A 23/12/2026"})
    assert result.ok, result.message
    bridges = []
    original = qt_host.photo_slots

    def watched(base, host):
        made = original(base, host)

        class Watched(made):
            def __init__(self, *args) -> None:
                super().__init__(*args)
                bridges.append((self, host))
        return Watched
    qt_host.photo_slots = watched
    state = {"step": 0, "since": time.perf_counter()}
    project = root / "encarte.srscene"
    save = autosave.AutosaveManager.save

    def window():
        return next(item for item in QGuiApplication.topLevelWindows() if hasattr(item, "grabWindow"))

    def points() -> list[Path]:
        return list((root / "autosave").rglob("*.srscene"))

    def walk_the_studio() -> None:
        """Abre cada seção e cada janela do Estúdio: um erro escondido da tela aparece no registro."""
        def breathe(turns: int = 12) -> None:
            for _ in range(turns):
                app.processEvents()
        def side_by_side(images: list, wide: int, tall: int, columns: int, name: str) -> None:
            board = QImage(wide * columns, tall * -(-len(images) // columns), QImage.Format.Format_RGB32)
            board.fill(0)
            painter = QPainter(board)
            for number, image in enumerate(images):
                painter.drawImage(number % columns * wide, number // columns * tall, image)
            painter.end()
            board.save(str(root.parent / f"noite-132-{name}.png"))
        opened = 0
        for theme in ("light", "dark"):
            bridges[0][0].setUiTheme(theme)
            breathe()
            panels = []
            for section in range(10):
                window().setProperty("studioSection", section)
                breathe()
                shot = window().grabWindow()
                panels.append(shot.copy(0, 0, 330, shot.height()) if section < 9 else shot.scaled(shot.width() * 2 // 3, shot.height(), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            window().setProperty("studioSection", 0)
            side_by_side(panels[:5], 330, panels[0].height(), 5, f"paineis-1-{theme}")
            side_by_side(panels[5:9], 330, panels[0].height(), 4, f"paineis-2-{theme}")
            side_by_side(panels[9:], panels[9].width(), panels[9].height(), 1, f"tv-{theme}")
            doors, seen = [], set()
            for item in window().findChildren(QObject):
                name = item.metaObject().className()
                if ("Dialog" in name or "Popup" in name or "Editor_QML" in name) and "File" not in name and "Folder" not in name and "Color" not in name and item.metaObject().indexOfMethod("open()") >= 0 and item.metaObject().indexOfMethod("close()") >= 0:
                    item.open() if hasattr(item, "open") else QMetaObject.invokeMethod(item, "open")
                    breathe(8)
                    shot = window().grabWindow().scaled(720, 400, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
                    if name not in seen:
                        seen.add(name)
                        doors.append(shot)
                    QMetaObject.invokeMethod(item, "close")
                    breathe(4)
                    opened += 1
            for part in range(0, len(doors), 6):
                side_by_side(doors[part:part + 6], 720, 400, 2, f"janelas-{part // 6 + 1}-{theme}")
        bridges[0][0].setUiTheme("light")
        print("janelas abertas:", opened, flush=True)

    def tick() -> None:
        if not bridges or not any(hasattr(item, "grabWindow") for item in QGuiApplication.topLevelWindows()):
            return
        bridge, host = bridges[0]
        waited = time.perf_counter() - state["since"]
        if waited > 90:
            raise SystemExit(f"Parou no passo {state['step']}: {bridge._status}")
        if bridge._busy or bridge._autosave_running or waited < 4:
            return
        step, state["step"], state["since"] = state["step"], state["step"] + 1, time.perf_counter()
        if step == 0:
            from srstudio.graphics2.full_studio_bridge import studio_window_open
            assert app.platformName() != "windows" or studio_window_open(os.getpid()), "o SR Studio reaberto precisa achar esta janela"
            bridge.saveSceneAs(project.as_uri())
        elif step == 1:
            assert load_package(project).id == host.session.document.id, bridge._status
            assert not [path for path in points() if path.stat().st_mtime > project.stat().st_mtime], "salvar não pode deixar outra cópia automática"
            state["before"] = len(points())
            bridge.dispatch('{"name":"add_text","text":"NOITE","x":200,"y":200}')
        elif step == 2:
            assert len(points()) > state["before"], "mexer depois de salvar grava sozinho"
            blocked = root / "preso.pdf"  # uma pasta com o nome do arquivo: o sistema recusa a gravação
            blocked.mkdir(exist_ok=True)
            (blocked / "x").write_text("x")
            bridge.saveSceneAs((root / "preso.pdf" / "x" / "encarte.srscene").as_uri())
        elif step == 3:
            print("aviso:", bridge._status, flush=True)
            assert bridge._status.startswith("Falha: ") and "Errno" not in bridge._status and "Error:" not in bridge._status, bridge._status
            # Aberto pelo projeto: trocar o encarte e salvar em outra pasta não tiram o trabalho do endereço do projeto.
            host.home, state["id"] = root / "projeto.srscene", host.session.document.id
            host.session.document.metadata["legacy_project_id"] = "p1"
            other = GraphicsDocument.from_dict(host.session.document.to_dict())
            other.id, other.metadata = "outro", {**other.metadata, "legacy_project_id": "p2"}
            other.pages[0].name = "GUARDADO"
            save_package(other, root / "guardado 24.12.srscene")
            bridge.openScene((root / "guardado 24.12.srscene").as_uri())
            assert bridge._status.startswith("Encarte aberto"), bridge._status
        elif step == 4:
            opened = host.session.document
            assert opened.pages[0].name == "GUARDADO" and opened.id == state["id"] and opened.metadata["legacy_project_id"] == "p1"
            kept = list(autosave.source_autosave_root(host.home).rglob("*.srscene"))
            assert kept and load_package(max(kept, key=lambda path: path.name)).pages[0].name == "GUARDADO", kept
            names = {kind: bridge.suggestedFile(kind) for kind in ("pdf", "png", "psd", "video", "wall", "srscene")}
            print("nomes sugeridos:", names, flush=True)
            assert names["srscene"].endswith("guardado%2024.12.srscene") or names["srscene"].endswith("guardado 24.12.srscene"), names
            older = GraphicsDocument.from_dict(opened.to_dict())
            older.pages[0].name = "ANTERIOR"
            save_package(older, replaced_flyer(host.home))
            assert bridge.hasPreviousFlyer
            for wanted in ("ANTERIOR", "GUARDADO"):  # vai e volta
                bridge.openPreviousFlyer()
                assert host.session.document.pages[0].name == wanted and host.session.document.id == state["id"], bridge._status
                assert bridge.hasPreviousFlyer
            made = json.loads(bridge.dispatch('{"name":"add_text","text":"LETRA BRANCA","x":300,"y":700}'))
            node = (made.get("payload") or {})["node_id"]
            host.session.page.nodes[node].style["color"] = "#FFFFFF"
            bridge._publish_scene()
            for _ in range(10):
                app.processEvents()
            QMetaObject.invokeMethod(window(), "startInlineText", Q_ARG("QVariant", {"id": node, "kind": "text", "text": "LETRA BRANCA"}))
            box = window().findChild(QObject, "inlineText")
            QMetaObject.invokeMethod(box, "deselect")
            for _ in range(30):
                app.processEvents()
            window().grabWindow().save(str(root.parent / "noite-132-letra.png"))
            window().setProperty("inlineTextId", "")
            walk_the_studio()
            made = json.loads(bridge.dispatch('{"name":"add_text","text":"Seu texto","x":60,"y":1080,"width":340,"height":80}'))
            node = made["payload"]["node_id"]
            bridge.editText(node, "OFERTAS VÁLIDAS ENQUANTO DURAR O ESTOQUE DA LOJA DE NOVA PONTE")
            host.session.page.nodes[node].style["color"] = "#FFFFFF"
            bridge._publish_scene()
            for _ in range(20):
                app.processEvents()
            window().findChild(QObject, "openSavedConfirm").open()
            for _ in range(30):
                app.processEvents()
            window().grabWindow().save(str(root.parent / "noite-132-abrir.png"))
            window().findChild(QObject, "openSavedConfirm").close()
            autosave.AutosaveManager.save = lambda *_a, **_k: (_ for _ in ()).throw(OSError(28, "No space left on device"))
            bridge.dispatch('{"name":"add_text","text":"DISCO","x":220,"y":320}')
            bridge._autosave_timer.stop()
            window().close()
            for _ in range(20):
                app.processEvents()
            print("ao fechar:", bridge._status, flush=True)
            leave = window().findChild(QObject, "leaveDialog")
            assert window().isVisible() and leave.property("visible") and "disco está cheio" in leave.property("reason"), (bridge._status, leave.property("reason"))
            window().grabWindow().save(str(root.parent / "noite-132-sair.png"))
            window().findChild(QObject, "leaveAnyway").clicked.emit()  # quem escolhe sair, sai
            for _ in range(20):
                app.processEvents()
            assert not window().isVisible(), "a janela ficou presa"
            state["closed"] = True
            autosave.AutosaveManager.save = save
            timer.stop()
            app.quit()

    timer = QTimer()
    timer.setInterval(500)

    def safely() -> None:  # um erro aqui dentro só era escrito, e a conferência ficava parada até o limite de tempo
        try:
            tick()
        except BaseException:  # noqa: BLE001
            traceback.print_exc()
            sys.stdout.flush()
            os._exit(1)
    timer.timeout.connect(safely)
    timer.start()
    qt_host.launch_qt_quick_editor(session.document, graphics_api="auto" if app.platformName() == "windows" else "software")
    assert state.get("closed") and state["step"] == 5, state
    noted = Path.home() / ".srstudio5" / "logs" / "erros.log"
    screen = [line for line in (noted.read_text(encoding="utf-8", errors="replace").splitlines() if noted.is_file() else ()) if ".qml" in line]
    print("avisos da tela no registro:", ascii([line[:400] for line in screen[:12]]), flush=True)
    assert not screen
    print("Estúdio conferido", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
