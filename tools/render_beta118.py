#!/usr/bin/env python3
"""Capas com personagem desenhadas pelo Qt de verdade e a prévia de Montar automaticamente (Beta 1.18)."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave")
    from PySide6.QtCore import QMetaObject, QTimer
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2 import product_bank
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.flyer_figures import page_figure
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    from srstudio.graphics2.qt_renderer import render_png
    app = QGuiApplication.instance() or QGuiApplication(["render-118"])
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]

    def build(campaign: str, count: int) -> GraphicsSession:
        session = GraphicsSession(GraphicsDocument())
        session.document.metadata["products"] = [
            {"id": str(i), "code": f"T{i}", "name": names[(i * 37) % len(names)], "price": round(2.99 + i * 3.1, 2),
             "unit": "KG" if i % 3 == 0 else "UN"} for i in range(count)]
        result = GraphicsCommandRouter(session).dispatch({
            "name": "apply_reference_promotion", "campaign_id": campaign, "city": "santa-juliana", "date": "23/12/2026", "model": "original"})
        assert result.ok, result.message
        assert page_figure(session.document.pages[0]), campaign
        return session

    for campaign, count in (("fim-de-semana-natal", 21), ("quarta-cafe-natal", 21), ("cafe-quentinho", 16), ("ano-novo", 14)):
        document = build(campaign, count).document
        for index, page in enumerate(document.pages[:2]):
            single = GraphicsDocument.from_dict({**document.to_dict(), "pages": [], "active_page_id": ""})
            single.pages, single.active_page_id = [page], page.id
            render_png(single, root / f"capa-118-{campaign}-{index}.png", target_width=1080)

    # A janela Montar automaticamente mostra a capa na frente.
    steps = iter(("editor", "previa", "janela"))

    def tick() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow")]
        if not windows:
            return
        name = next(steps, None)
        if name is None:
            timer.stop()
            app.quit()
            return
        if name == "previa":
            QMetaObject.invokeMethod(windows[0], "previewAutoPromotion")
            return
        if name == "janela":
            windows[0].setProperty("autoCampaign", "quarta-cafe-natal")
        for _ in range(40):
            app.processEvents()
        windows[0].grabWindow().save(str(root / f"capa-118-tela-{name}.png"))

    timer = QTimer()
    timer.setInterval(5000)
    timer.timeout.connect(tick)
    timer.start()
    launch_qt_quick_editor(build("quarta-cafe-natal", 21).document, graphics_api="software")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
