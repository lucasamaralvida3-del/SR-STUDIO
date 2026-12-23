#!/usr/bin/env python3
"""Estúdio simples, excluir páginas e o painel da TV da Beta 1.22, com o Qt de verdade e cliques de verdade."""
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
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata122")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave122")
    from PIL import Image
    from PySide6.QtCore import QMetaObject, QPoint, QPointF, QSettings, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtTest import QTest

    from srstudio.graphics2 import product_bank, qt_host, tv_plan, wall_video
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    app = QGuiApplication.instance() or QGuiApplication(["render-122"])
    QSettings("SRStudio", "GraphicsEditor").remove("advancedTools")
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    failures: list[str] = []

    def flyer(campaign: str, count: int, **more) -> GraphicsSession:
        session = GraphicsSession(GraphicsDocument())
        session.document.metadata["products"] = [
            {"id": str(i), "code": f"T{i}", "name": names[(i * 37) % len(names)], "price": round(2.99 + i * 3.1, 2), "unit": "KG" if i % 3 == 0 else "UN"}
            for i in range(count)]
        result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "city": "santa-juliana",
                                                          "date": "23/12/2026", "model": "original", **more})
        assert result.ok, result.message
        return session

    # Painel da TV: o carrinho, os layouts novos e a validade em campanhas claras e escuras.
    def sheet(items, name: str) -> None:
        board = Image.new("RGB", (1600, 304 * len(items)), "white")
        for place, image in enumerate(items):
            board.paste(image.resize((1600, 300), Image.Resampling.LANCZOS), (0, 304 * place))
        board.save(root / f"tela-122-{name}.png")
    document, stage = flyer("quarta-cafe-natal", 9).document, wall_video.Stage((3840, 720))
    started = time.time()
    program = wall_video.make_program(document, stage, root, options={**tv_plan.OPTIONS, "cart": True}, sharp=2 / 3)
    scene = next(s for s in program.segments if s.kind == "carrinho")
    sheet([program.frame(scene.start + round(scene.frames * share)) for share in (.18, .42, .66, .88)], "tv-carrinho")
    print("carrinho", round(time.time() - started, 1), "s")
    found = []
    for campaign, layout in (("quarta-cafe-natal", "mercado"), ("ofertas-economia", "podio"), ("quinta-file", "vidro"), ("bebidas", "solto"), ("fim-de-ano", "faixas")):
        try:
            session = flyer(campaign, 9)
        except AssertionError:
            session = flyer("quarta-cafe", 9)
        assert GraphicsCommandRouter(session).dispatch({"name": "tv_set", "values": {"layout": layout}}).ok
        program = wall_video.make_program(session.document, stage, root, options={**tv_plan.OPTIONS, "layout": layout}, sharp=2 / 3)
        found.append(program.frame(next(s.start for s in program.segments if s.kind == "leitura")))
    sheet(found, "tv-layouts")
    found = []
    for style in ("comercial", "cinema", "impacto", "rapida"):
        program = wall_video.make_program(document, stage, root, options={**tv_plan.OPTIONS, "style": style}, sharp=2 / 3)
        enter, giant = (next(s for s in program.segments if s.kind == kind) for kind in ("entrada", "gigante"))
        found += [program.frame(enter.start + 14), program.frame(giant.start + giant.frames - 20)]
    sheet(found, "tv-estilos")

    # A janela do Estúdio, com cliques. Desfazer troca o documento: as conferências olham a sessão da janela.
    first = flyer("quarta-cafe-natal", 60)
    total = len(first.document.pages)
    live: list[GraphicsSession] = []

    class Watched(GraphicsSession):
        def __init__(self, *values, **more) -> None:
            super().__init__(*values, **more)
            live.append(self)
    qt_host.GraphicsSession = Watched

    def pages() -> list:
        return live[0].document.pages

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

    def click(name: str, button=Qt.LeftButton):
        def act(window) -> None:
            item = find(window, name)
            if item is None:
                failures.append(f"não achei {name}")
                return
            at: QPoint = item.mapToScene(QPointF(item.property("width") / 2, item.property("height") / 2)).toPoint()
            QTest.mouseMove(window, at)
            QTest.mouseClick(window, button, Qt.NoModifier, at)
        return act

    def shot(name: str):
        return lambda window: window.grabWindow().save(str(root / f"tela-122-{name}.png"))

    def section(number: int):
        return lambda window: window.setProperty("studioSection", number)

    def check(what: str, test):
        def act(_window) -> None:
            ok = bool(test())
            print("ok " if ok else "FALHOU", what)
            if not ok:
                failures.append(what)
        return act

    def call(name: str, method: str):
        return lambda window: QMetaObject.invokeMethod(next(child for child in window.findChildren(object) if child.objectName() == name), method)
    marks = [total]
    steps = iter((
        shot("simples"), check("sem Slots nem Camadas no modo simples", lambda: find(windows()[0], "rail_1") is None and find(windows()[0], "rail_7") is None),
        click("helpButton"), shot("ajuda"), call("studioHelp", "close"),
        click("rail_6"), shot("fundos"), lambda window: find(window, "campaignGallery").setProperty("search", "terca verde"), click("campaign_terca-verde"), shot("campanha-trocada"),
        check("a campanha mudou em todas as páginas", lambda: {p.metadata.get("campaign_id") for p in pages()} == {"terca-verde"}),
        click("rail_4"), click("readyText_oferta"), shot("textos"),
        click("rail_0"), lambda _w: marks.append(len(pages())), click("pageDeleteButton-0"), shot("pagina-excluida"),
        check("uma página a menos", lambda: len(pages()) == marks[-1] - 1),
        click("noticeUndo"), shot("desfeito"),
        click("deleteAllButton"), shot("excluir-todas"), click("deleteAllConfirm"), shot("encarte-vazio"),
        check("ficou uma página em branco", lambda: len(pages()) == 1 and not pages()[0].nodes),
        click("noticeUndo"), check("tudo voltou", lambda: len(pages()) == marks[-1]),
        click("rail_8"), shot("projeto"), click("advancedToggle"), shot("avancado"),
        check("Slots e Camadas no modo avançado", lambda: find(windows()[0], "rail_1") is not None and find(windows()[0], "rail_7") is not None),
        click("advancedToggle"), section(9), lambda _w: None, shot("tv")))

    def windows():
        return [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow") and w.isVisible()]

    def tick() -> None:
        found = windows()
        if not found:
            return
        step = next(steps, None)
        if step is None:
            timer.stop()
            app.quit()
            return
        try:
            step(found[0])
        except Exception as exc:
            failures.append(f"{type(exc).__name__}: {exc}")
        for _ in range(12):
            app.processEvents()

    timer = QTimer()
    timer.setInterval(1500)
    timer.timeout.connect(tick)
    timer.start()
    qt_host.launch_qt_quick_editor(first.document, graphics_api="software")
    QSettings("SRStudio", "GraphicsEditor").remove("advancedTools")
    print("falhas:", failures or "nenhuma")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
