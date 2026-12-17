#!/usr/bin/env python3
"""Teste de esforço da aba TV com a interface de verdade: mede travadas da tela, engasgos da prévia e memória."""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from random import Random

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def memory() -> float:
    """Memória do processo em MB."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD), *((name, ctypes.c_size_t) for name in "abcdefgh")]
        counters = Counters(ctypes.sizeof(Counters))
        ctypes.windll.kernel32.GetCurrentProcess.restype = wintypes.HANDLE
        ctypes.windll.psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.windll.kernel32.GetCurrentProcess(), ctypes.byref(counters), counters.cb)
        return counters.b / 1e6
    with open("/proc/self/statm", encoding="ascii") as handle:
        return int(handle.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1e6


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--products", type=int, default=90)
    parser.add_argument("--actions", type=int, default=60)
    parser.add_argument("--output", type=Path, required=True)
    options = parser.parse_args()
    home = options.output.resolve().parent / "esforco"
    home.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(home)
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(home / "autosave")
    from PySide6.QtCore import QMetaObject, QObject, Qt, QTimer, Slot
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2 import product_bank
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    app = QGuiApplication.instance() or QGuiApplication(["esforco"])
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    rows = []
    for name in names[:: max(1, len(names) // options.products)][: options.products]:
        found = product_bank.find_bank_photo(name)
        rows.append({"id": str(len(rows)), "code": f"E{len(rows)}", "name": name, "original_name": name, "price": 5 + len(rows) * 1.37,
                     "unit": ("KG", "UN")[len(rows) % 2], "image_path": str(found["path"]) if found else ""})
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = rows
    result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "quinta-file", "city": "santa-juliana",
                                                      "date": "17/12/2026", "model": "grade"})
    assert result.ok, result.message
    print("páginas", len(session.document.pages), "produtos", len(rows))

    class Watch(QObject):
        def __init__(self) -> None:
            super().__init__()
            self.beat, self.gaps, self.frames, self.action = time.perf_counter(), [], [], "abrir"
            self.worst: dict[str, float] = {}

        def tick(self) -> None:
            now = time.perf_counter()
            gap = (now - self.beat) * 1000
            self.beat = now
            self.gaps.append(gap)
            self.worst[self.action] = max(self.worst.get(self.action, 0.0), gap)

        @Slot(int, float)
        def frame(self, _number: int, _seconds: float) -> None:
            self.frames.append(time.perf_counter())

    watch, chance, report = Watch(), Random(4), {"memoria": []}
    def spy() -> None:
        """Quando a tela demora a responder, anota onde cada linha está. ``cego``: ninguém rodou Python nesse tempo."""
        import traceback
        last, noted = time.perf_counter(), 0.0
        while not state.get("over"):
            time.sleep(.02)
            now = time.perf_counter()
            blind, last = now - last, now
            if now - watch.beat > .12 and watch.beat != noted and state["step"] > 0:
                noted = watch.beat
                places = {names.name: " < ".join(f"{f.name}:{f.lineno}" for f in reversed(traceback.extract_stack(sys._current_frames()[names.ident])[-7:]))
                          for names in threading.enumerate() if names.ident in sys._current_frames() and names.name != "espiao"}
                stalls.append({"passo": state["step"], "acao": watch.action, "cego_ms": round(blind * 1000), **places})

    stalls: list[dict] = []
    heart = QTimer()
    heart.setTimerType(Qt.TimerType.PreciseTimer)
    heart.setInterval(5)
    heart.timeout.connect(watch.tick)
    state = {"step": -1, "bridge": None}

    def tab(window):
        return window.findChild(QObject, "tvStudio")

    def send(window, command: dict) -> None:
        window.setProperty("stressCommand", json.dumps(command))
        bridge = state["bridge"]
        bridge.dispatch(json.dumps(command))

    layouts = ["solto", "tabela", "blocos", "duplas", "faixas", "prateleira", "discos", "xadrez", "feirao", "centro", "cartoes", "cheia"]
    styles = ["neon", "risco", "cortina", "baralho", "trio", "festa", "esteira", "gigante", "mosaico", "brasa"]

    def act(window) -> None:
        from srstudio.graphics2 import tv_plan
        document = state["session"]().document
        walls = tv_plan.plan_walls(document)
        keys = [key for wall in walls for key in wall.keys]
        kind = ("layout", "estilo", "destaque", "trocar", "gigante", "por tela", "desfazer", "tirar", "pular", "parado")[state["step"] % 10]
        watch.action = kind
        if kind == "layout":
            send(window, {"name": "tv_set", "values": {"layout": layouts[(state["step"] // 10) % len(layouts)]}})
        elif kind == "estilo":
            send(window, {"name": "tv_set", "values": {"style": styles[(state["step"] // 10) % len(styles)]}})
        elif kind == "destaque":
            send(window, {"name": "tv_lead", "key": chance.choice(keys)})
        elif kind == "trocar":
            send(window, {"name": "tv_swap", "key": keys[0], "other": chance.choice(keys[1:])})
        elif kind == "gigante":
            send(window, {"name": "tv_giant", "key": chance.choice(keys), "on": True})
        elif kind == "por tela":
            send(window, {"name": "tv_set", "values": {"per_wall": chance.choice((5, 8, 11))}})
        elif kind == "desfazer":
            state["bridge"].undo()
        elif kind == "tirar":
            send(window, {"name": "tv_hide", "key": chance.choice(keys)})
        elif kind == "pular":
            state["bridge"].tvSeek(chance.uniform(0, 60))

    def step() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow")]
        if not windows:
            return
        window = windows[0]
        if state["bridge"] is None:
            from PySide6.QtQml import qmlContext
            state["bridge"] = qmlContext(window).contextProperty("sceneBridge")
            state["session"] = lambda: state["bridge"].stressSession() if hasattr(state["bridge"], "stressSession") else HOLDER["session"]
            state["bridge"].tvFrame.connect(watch.frame, Qt.ConnectionType.QueuedConnection)
            watch.beat = time.perf_counter()
            heart.start()
            threading.Thread(target=spy, name="espiao", daemon=True).start()
            return
        state["step"] += 1
        if state["step"] == 0:
            watch.action = "abrir a aba"
            window.setProperty("studioSection", 9)
            timer.setInterval(6000)
            return
        timer.setInterval(1500)
        if state["step"] % 10 == 0:
            report["memoria"].append(round(memory()))
        if state["step"] > options.actions:
            closing(window, state["step"] - options.actions)
            return
        act(window)

    HOLDER: dict = {}
    from srstudio.graphics2 import qt_host
    original = qt_host.GraphicsCommandRouter

    def remember(found):
        HOLDER["session"] = found
        return original(found)
    qt_host.GraphicsCommandRouter = remember  # type: ignore[assignment]

    folder = Path(tempfile.mkdtemp(prefix="sr-esforco-"))

    def closing(window, part: int) -> None:
        """Depois do esforço: gravar, desistir no meio e voltar ao encarte."""
        bridge = state["bridge"]
        if part == 1:
            watch.action = "gravar"
            bridge.exportWallVideo(str(folder), "")
            timer.setInterval(6000)
        elif part == 2:
            report["dava para cancelar"] = bool(bridge.property("canCancel"))
            bridge.cancelFileJob()
        elif part == 3:
            report["cancelado"] = not bridge.property("busy") and "cancelada" in str(bridge.property("status")) and not list(folder.iterdir())
            state["scenes"] = 0
            bridge.sceneChanged.connect(lambda: state.update(scenes=state["scenes"] + 1))
            watch.action = "voltar ao encarte"
            window.setProperty("studioSection", 0)
            timer.setInterval(2500)
        else:
            timer.stop()
            report["encarte atualizado uma vez ao voltar"] = state["scenes"] == 1
            finish()

    def finish() -> None:
        frames = [(b - a) * 1000 for a, b in zip(watch.frames, watch.frames[1:], strict=False)]
        frames.sort()
        state["over"] = True
        report["travadas"] = stalls[:24]
        report.update({
            "tela: maior travada por ação (ms)": {key: round(value) for key, value in sorted(watch.worst.items(), key=lambda item: -item[1])},
            "tela: travadas acima de 100 ms": sum(gap > 100 for gap in watch.gaps), "tela: acima de 300 ms": sum(gap > 300 for gap in watch.gaps),
            "prévia: quadros": len(watch.frames), "prévia: pausa típica (ms)": round(frames[len(frames) // 2]) if frames else None,
            "prévia: engasgos acima de 120 ms": sum(gap > 120 for gap in frames), "prévia: acima de 400 ms": sum(gap > 400 for gap in frames),
            "prévia: tempo parado em engasgos (s)": round(sum(gap for gap in frames if gap > 120) / 1000, 1), "prévia: maior (ms)": round(frames[-1]) if frames else None})
        text = json.dumps(report, ensure_ascii=False, indent=1)
        options.output.write_text(text, encoding="utf-8")
        print(text)
        state["code"] = 0 if report["dava para cancelar"] and report["cancelado"] and report["encarte atualizado uma vez ao voltar"] else 1
        QMetaObject.invokeMethod(app, "quit", Qt.ConnectionType.QueuedConnection)

    timer = QTimer()
    timer.setInterval(2500)
    timer.timeout.connect(step)
    timer.start()
    launch_qt_quick_editor(session.document, graphics_api="software")
    return int(state.get("code", 1))


if __name__ == "__main__":
    raise SystemExit(main())
