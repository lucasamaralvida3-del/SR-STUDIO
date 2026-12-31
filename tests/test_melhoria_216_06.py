"""Botões do Estúdio que não levavam a nada: conferidos com o Estúdio aberto de verdade, clicando na tela."""
import json
import os
import subprocess
import sys
import textwrap

import pytest

pytest.importorskip("PySide6")

SCRIPT = textwrap.dedent('''
    import json, sys
    from PySide6.QtCore import QObject, QPointF, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest
    from srstudio.graphics2 import qt_host
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession

    first = GraphicsSession(GraphicsDocument())
    first.document.metadata["products"] = [{"id": str(n), "code": str(7890000000000 + n), "name": f"ARROZ {n} 5KG", "price": f"{3 + n}.99", "unit": "UN"} for n in range(6)]
    assert GraphicsCommandRouter(first).dispatch({"name": "apply_reference_promotion", "campaign_id": "terca-verde", "city": "santa-juliana", "date": "31/12/2026"}).ok
    kept, found, original = {}, {}, qt_host.edit_slots

    def caught(base, host):
        class Caught(original(base, host)):
            def __init__(self, *rest):
                super().__init__(*rest)
                kept["bridge"], kept["session"] = self, host.session
        return Caught
    qt_host.edit_slots = caught

    def check():
        window = next(item for item in QGuiApplication.topLevelWindows() if hasattr(item, "contentItem"))
        window.resize(1760, 1020)
        window.setProperty("advancedTools", True)
        QTest.qWait(700)
        bridge, page = kept["bridge"], kept["session"].page

        def click(item, x=.5):
            QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, item.mapToScene(QPointF(item.width() * x, item.height() / 2)).toPoint())
            QTest.qWait(150)

        def named(name):
            return window.findChild(QObject, name)

        def every(item):
            for child in item.childItems():
                yield child
                yield from every(child)

        def tidy(text):
            return next(item for item in every(window.contentItem()) if item.metaObject().indexOfProperty("text") >= 0 and item.property("text") == text)

        label = next(slot.node_by_role["name"] for slot in page.slots.values() if slot.node_by_role.get("name"))
        window.setProperty("studioSection", 8)
        QTest.qWait(200)
        click(tidy("Ajustar espaços"))
        found["ajuste"], found["aviso"], found["marcado"] = window.property("smartSlotEditMode"), bridge.status, tidy("Ajustar espaços").property("checked")
        bridge.dispatch('{"name": "clear_selection"}')
        click(next(item for item in every(window.contentItem()) if item.objectName() == "sceneNode-" + label))
        found["clique_escolhe"] = len(kept["session"].selection)

        # com um espaço avulso o modo continua valendo, e sai sozinho quando o último some
        slot = json.loads(bridge.dispatch('{"name": "add_item_slot", "preset_id": "individual-beta44"}'))["payload"]["slot_id"]
        window.setProperty("smartSlotEditMode", True)
        found["com_espaco"] = window.property("smartSlotEditMode")
        bridge.dispatch(json.dumps({"name": "delete_smart_slot", "slot_id": slot}))
        found["sem_o_ultimo"] = window.property("smartSlotEditMode")

        for text in ("PSD exportado com 12 camadas.", "PDF exportado · 1 página(s)", "PSD aberto em uma página nova."):
            bridge._last_export = "pasta"
            bridge.set_status(text)
            found[text[:12]] = named("notice").property("exported")

        window.setProperty("studioSection", 7)
        back = max((node for node in page.nodes.values() if node.kind.value == "image"), key=lambda node: node.transform.width)
        bridge.selectNodeAdvanced(back.id, False, False)
        QTest.qWait(200)
        found["camadas"] = [back.locked, back.visible]
        if named("layerLock") is not None:
            for name in ("layerLock", "layerHide", "layerHide", "layerLock"):
                click(named(name))
                node = page.nodes[back.id]
                found["camadas"] += [node.locked, node.visible]
        print("RESULTADO" + json.dumps(found), flush=True)
        import os
        os._exit(0)

    def safe():
        try:
            check()
        except BaseException:
            import os, traceback
            traceback.print_exc()
            os._exit(3)
    app = QGuiApplication(["teste"])
    QTimer.singleShot(1500, safe)
    qt_host.launch_qt_quick_editor(first.document)
''')


@pytest.fixture(scope="module")
def studio(tmp_path_factory):
    home = str(tmp_path_factory.mktemp("lar"))
    env = {**os.environ, "HOME": home, "USERPROFILE": home, "APPDATA": home, "LOCALAPPDATA": home, "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software", "PYTHONIOENCODING": "utf-8"}
    done = subprocess.run([sys.executable, "-c", SCRIPT], env=env, text=True, encoding="utf-8", capture_output=True, timeout=150)
    assert "RESULTADO" in done.stdout, done.stdout + done.stderr
    return json.loads(done.stdout.split("RESULTADO")[1].splitlines()[0])


def test_ajustar_espacos_nao_trava_a_pagina_que_nao_tem_espaco(studio) -> None:
    assert not studio["ajuste"] and not studio["marcado"] and "não tem espaços avulsos" in studio["aviso"]
    assert studio["clique_escolhe"] >= 1
    assert studio["com_espaco"] and not studio["sem_o_ultimo"]


def test_psd_salvo_tambem_mostra_abrir_pasta(studio) -> None:
    assert studio["PSD exportad"] and studio["PDF exportad"] and not studio["PSD aberto e"]


def test_camadas_desbloqueia_e_mostra_como_os_avisos_prometem(studio) -> None:
    assert studio["camadas"] == [True, True, False, True, False, False, False, True, True, True]
