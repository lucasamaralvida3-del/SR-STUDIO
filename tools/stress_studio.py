#!/usr/bin/env python3
"""Tenta quebrar o Estúdio de Encartes: clica, arrasta, digita, desfaz e manda comandos sem parar, e mede onde ele trava.

    QT_QPA_PLATFORM=offscreen python tools/stress_studio.py --seed 3 --steps 800

Mesma ideia de ``stress_app.py``. Depois de cada sequência confere também se desfazer tudo e refazer tudo volta ao mesmo encarte.
"""
from __future__ import annotations

import argparse
import collections
import faulthandler
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools"), str(ROOT / "tests")]
HARD = {"downloadHistoricalReviewBank", "searchProductImage", "openImageBankFolder", "openLastExport", "startDictation", "sendToTvs", "shareWithApp"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--steps", type=int, default=600)
    parser.add_argument("--products", type=int, default=24)
    parser.add_argument("--home", type=Path)
    parser.add_argument("--report", type=Path)
    parser.add_argument("--stall", type=float, default=.35)
    parser.add_argument("--campaign", default="")
    args = parser.parse_args()
    rng = random.Random(args.seed)
    home = (args.home or Path(tempfile.mkdtemp(prefix="sr-estudio-"))).resolve()
    home.mkdir(parents=True, exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home), SR_STUDIO_G2_AUTOSAVE_ROOT=str(home / "autosave"))
    from stress_app import WEIRD, Watch, samples

    files = samples(home / "arquivos", rng, 60)
    from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, Qt, QtMsgType, QTimer, QUrl, qInstallMessageHandler
    from PySide6.QtGui import QDesktopServices, QGuiApplication, QWheelEvent
    from PySide6.QtTest import QTest

    import srstudio.graphics2  # noqa: F401
    from srstudio.diagnostics import error_log
    from srstudio.graphics2 import qt_host
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.reference_flyers import reference_campaign_assets

    errors: dict[str, dict] = {}
    noticed: collections.Counter[str] = collections.Counter()
    trail: collections.deque[str] = collections.deque(maxlen=14)

    def broke(where: str, key: str, text: str) -> None:
        errors.setdefault(key, {"onde": where, "texto": text[-2600:], "passos": list(trail), "vezes": 0})["vezes"] += 1

    def raised(kind, value, trace) -> None:
        text = "".join(traceback.format_exception(kind, value, trace))
        place = next((f"{Path(f.filename).name}:{f.lineno}" for f in reversed(traceback.extract_tb(trace)) if "srstudio" in f.filename), "?")
        broke("python", f"{kind.__name__} {place}", text)
    sys.excepthook = raised
    kept = error_log.log_error

    def noted(directory, where, kind, value, trace):
        if where.startswith("tela do Estúdio"):
            broke("tela", str(value)[:160], str(value))
        else:
            noticed[f"{where}: {kind.__name__}: {str(value)[:120]}"] += 1
        return kept(directory, where, kind, value, trace)
    error_log.log_error = noted

    def message(kind, _context, text) -> None:
        if kind in (QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg) or re.search(r"TypeError|ReferenceError|RangeError", text):
            broke("tela", re.sub(r"\d+", "#", text)[:160], text)
    qInstallMessageHandler(message)
    QDesktopServices.openUrl = staticmethod(lambda _url: True)
    real = subprocess.Popen

    class Nothing(real):
        def __init__(self, command, *rest, **more) -> None:
            noticed[f"programa {str(command)[:80]}"] += 1
            super().__init__([sys.executable, "-c", "raise SystemExit(3)"], *rest, **{key: value for key, value in more.items() if key in ("stdin", "stdout", "stderr", "text")})
    subprocess.Popen = Nothing

    os.chdir(home)  # os nomes de arquivo sem pasta caem aqui, não no projeto
    names = ["PICANHA BOVINA", "ÁGUA DE COCO DUCOCO 1L", "ARROZ VASCONCELOS 5KG TIPO 1", "SHAMPOO SEDA 325ML", "BANANA PRATA", "CERVEJA SKOL LATA 350ML", "CAFÉ PILÃO 500G", "X" * 90, "SABÃO EM PÓ 1,6KG", "", "😀 UVA", "QUEIJO MUSSARELA"]
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [{"id": str(n), "code": str(7890000000000 + n), "name": names[n % 12], "price": f"{3 + n}.9{n % 10}", "unit": "KG" if n % 3 else "UN",
                                              **({"app_price": f"{2 + n}.90"} if n % 4 == 0 else {}), **({"limit": "6 UN"} if n % 5 == 0 else {})} for n in range(args.products)]
    campaigns = sorted({item["campaign_id"] for item in reference_campaign_assets()})
    campaign = args.campaign or rng.choice(campaigns)
    result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "city": "santa-juliana", "date": "31/12/2026 A 01/01/2027"})
    print(campaign, result.ok, result.message)
    screens = "".join(path.read_text(encoding="utf-8") for path in (ROOT / "src/srstudio/graphics2/qml").glob("*.qml"))
    brain = "".join((ROOT / "src/srstudio/graphics2" / f"{name}.py").read_text(encoding="utf-8") for name in ("command_router", "operations", "direct_edit") if (ROOT / "src/srstudio/graphics2" / f"{name}.py").is_file())
    commands = sorted(set(re.findall(r'name"?: ?"([a-z][a-z_]+)"', screens)) | set(re.findall(r'name == "([a-z_]+)"', brain)))
    more_keys = sorted(set(re.findall(r'command(?:\.get\(|\[)"([a-z_]+)"', brain)) - {"name"})
    print(len(commands), "comandos")
    watch = Watch(args.stall)
    state = {"left": args.steps, "bridge": None}

    original = qt_host.edit_slots

    def caught(base, host):
        made = original(base, host)

        class Caught(made):
            def __init__(self, *rest) -> None:
                super().__init__(*rest)
                state["bridge"], state["session"], state["router"] = self, host.session, host.router
        return Caught
    qt_host.edit_slots = caught

    def beat() -> None:
        watch.beat = time.perf_counter()
        faulthandler.dump_traceback_later(40, exit=True)  # parou de vez: mostra onde e termina

    def note(text: str) -> None:
        trail.append(text)
        watch.step = text
        if args.report:
            args.report.with_suffix(".passo").write_text("\n".join(trail), encoding="utf-8")

    def window():
        found = [item for item in QGuiApplication.topLevelWindows() if hasattr(item, "contentItem") and item.isVisible()]
        return found[0] if found else None

    def nodes() -> list[str]:
        return list(state["session"].page.nodes)

    def value(hint: str):
        ids = nodes()
        choices = {"node": lambda: rng.choice(ids) if ids else "nada", "slot": lambda: rng.choice([*state["session"].page.slots, "nada"]), "page": lambda: rng.choice([page.id for page in state["session"].document.pages] + ["nada"]),
                   "product": lambda: str(rng.randrange(args.products + 2)), "path": lambda: str(rng.choice(files)), "source": lambda: str(rng.choice(files)), "color": lambda: rng.choice(["#FF0000", "red", "lixo", "", "#12"]),
                   "campaign": lambda: rng.choice([*campaigns, "nada"]), "date": lambda: rng.choice(["31/12/2026", "lixo", "31/12/2026 A 01/01/2027", ""])}
        for key, make in choices.items():
            if key in hint:
                return [make() for _ in range(rng.randrange(0, 4))] if hint.endswith("s") else make()
        return rng.choice([0, 1, -1, .5, 1e9, True, False, None, "", "x", rng.choice(WEIRD), 40, -300])

    keys_of = {name: sorted(set(re.findall(r'(\w+)"?:', " ".join(re.findall(rf'name"?: ?"{name}"([^}}]{{0,200}})', screens))))) for name in commands}

    def act() -> None:
        win, bridge, dice = window(), state["bridge"], rng.random()
        if win is None or bridge is None:
            return
        wide, tall = max(1, win.width()), max(1, win.height())
        spot = QPoint(rng.randrange(wide), rng.randrange(tall))
        if dice < .30:
            note(f"clique {spot.x()},{spot.y()}")
            button = Qt.MouseButton.RightButton if rng.random() < .1 else Qt.MouseButton.LeftButton
            QTest.mouseClick(win, button, rng.choice((Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ShiftModifier)), spot)
            if rng.random() < .15:
                QTest.mouseDClick(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot)
        elif dice < .40:
            end = QPoint(rng.randrange(wide), rng.randrange(tall))
            note(f"arrasta {spot.x()},{spot.y()} até {end.x()},{end.y()}")
            QTest.mousePress(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, spot)
            for part in range(1, 6):
                QTest.mouseMove(win, QPoint(spot.x() + (end.x() - spot.x()) * part // 5, spot.y() + (end.y() - spot.y()) * part // 5))
            QTest.mouseRelease(win, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
        elif dice < .56:
            key, extra = rng.choice([(Qt.Key.Key_Z, "c"), (Qt.Key.Key_Z, "c"), (Qt.Key.Key_Y, "c"), (Qt.Key.Key_D, "c"), (Qt.Key.Key_A, "c"), (Qt.Key.Key_C, "c"), (Qt.Key.Key_V, "c"), (Qt.Key.Key_X, "c"), (Qt.Key.Key_G, "c"), (Qt.Key.Key_Delete, ""), (Qt.Key.Key_Escape, ""),
                                      (Qt.Key.Key_Left, ""), (Qt.Key.Key_Down, "s"), (Qt.Key.Key_Return, ""), (Qt.Key.Key_Tab, ""), (Qt.Key.Key_F, "c"), (Qt.Key.Key_Plus, "c"), (Qt.Key.Key_Minus, "c"), (Qt.Key.Key_0, "c"), (Qt.Key.Key_PageDown, ""), (Qt.Key.Key_7, ""), (Qt.Key.Key_Space, "")])
            note(f"tecla {key.name} {extra}")
            QTest.keyClick(win, key, {"c": Qt.KeyboardModifier.ControlModifier, "s": Qt.KeyboardModifier.ShiftModifier}.get(extra, Qt.KeyboardModifier.NoModifier))
        elif dice < .62:
            note("roda do mouse")
            app = QGuiApplication.instance()
            app.sendEvent(win, QWheelEvent(QPointF(spot), QPointF(spot), QPoint(0, 0), QPoint(0, rng.choice((-120, 120, 600))), Qt.MouseButton.NoButton, rng.choice((Qt.KeyboardModifier.NoModifier, Qt.KeyboardModifier.ControlModifier)), Qt.ScrollPhase.NoScrollPhase, False))
        elif dice < .67:
            section = rng.randrange(10)
            note(f"seção {section}")
            win.setProperty("studioSection", section)
        elif dice < .72 and nodes():
            node = rng.choice(nodes())
            note(f"escolhe peça {node[:12]}")
            bridge.selectNodeAdvanced(node, rng.random() < .3, rng.random() < .3)
        elif dice < .92:
            name = rng.choice(commands)
            payload = {"name": name, **{key: value(key) for key in (*keys_of[name], *rng.sample(more_keys, 2)) if rng.random() < .9}}
            note(json.dumps(payload, ensure_ascii=False, default=str)[:200])
            answer = bridge.dispatch(json.dumps(payload, default=str))
            json.loads(answer)
        elif dice < .985:
            meta, options = bridge.metaObject(), []
            for index in range(QObject.staticMetaObject.methodCount(), meta.methodCount()):
                method = meta.method(index)
                called = bytes(method.name()).decode()
                if method.methodType() == method.MethodType.Slot and called not in HARD and not called.startswith("_"):
                    options.append((called, [bytes(kind).decode() for kind in method.parameterTypes()]))
            called, kinds = rng.choice(options)
            made = [rng.choice([str(rng.choice(files)), QUrl.fromLocalFile(str(rng.choice(files))).toString(), QUrl.fromLocalFile(str(home / f"saida{rng.choice(['.pdf', '.png', '.srscene', '.psd', ''])}")).toString(), *(nodes()[:3] or ["x"]), *WEIRD[:8], "{}", "[]", "null"]) if kind == "QString"
                    else rng.randrange(-5, 900) if kind == "int" else rng.choice([0.0, -40.0, 1e7, 3.5]) if kind == "double" else rng.random() < .5 for kind in kinds]
            note(f"{called}({', '.join(map(str, made))[:120]})")
            getattr(bridge, called)(*made)
        else:
            size = rng.choice(((1366, 768), (1024, 640), (1900, 1000), (800, 600)))
            note(f"tamanho {size}")
            win.resize(*size)

    def tick() -> None:
        if state["left"] <= 0:
            finish()
            return
        if state["bridge"] is None or window() is None:
            state["lost"] = state.get("lost", 0) + 1
            if state["lost"] == 60:  # seis segundos sem janela e o programa continua rodando
                shown = [(type(item).__name__, item.title(), str(item.visibility()), item.isVisible(), item.width(), item.height()) for item in QGuiApplication.topLevelWindows()]
                broke("janela", "a janela sumiu", str(shown))
                finish()
                return
            QTimer.singleShot(100, tick)
            return
        state["lost"] = 0
        state["left"] -= 1
        QTimer.singleShot(rng.choice((0, 5, 30)), tick)
        act()

    def finish() -> None:
        watch.done = True
        bridge = state["bridge"]
        if bridge is not None:
            bridge.flushAutosave()
            if "Falha ao guardar" in bridge.status:
                broke("guardar", "o encarte não foi guardado", bridge.status)
            elif bridge.busy:
                noticed["ainda gravando ao sair"] += 1
        QTimer.singleShot(0, lambda: QGuiApplication.instance().exit(0))

    app = QGuiApplication.instance() or QGuiApplication(["quebra"])
    pulse = QTimer()
    pulse.timeout.connect(beat)
    pulse.start(20)
    QTimer.singleShot(1500, tick)
    QTimer.singleShot(2500, watch.start)
    began = time.perf_counter()
    qt_host.launch_qt_quick_editor(session.document)
    watch.done = True
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
    except ImportError:  # Windows
        peak = 0
    report = {"seed": args.seed, "encarte": campaign, "segundos": round(time.perf_counter() - began, 1), "memoria_mb": peak, "erros": errors,
              "travou": sorted(watch.stalls, key=lambda item: -item["segundos"])[:40], "anotados": dict(noticed)}
    if args.report:
        args.report.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("seed", "encarte", "segundos", "memoria_mb")}, ensure_ascii=False), "faltaram", state["left"])
    for key, item in errors.items():
        print("DETALHE", key, item["passos"], item["texto"], sep="\n")
    print("ERROS", {key: item["vezes"] for key, item in errors.items()})
    print("ANOTADOS", dict(noticed))
    print("TRAVOU", len(watch.stalls), [(item["segundos"], item["passo"][:60], item["onde"].split("|")[-1]) for item in report["travou"][:12]])
    sys.stdout.flush()
    _ = (QEvent, app)
    os._exit(1 if errors else 0)


if __name__ == "__main__":
    raise SystemExit(main())
