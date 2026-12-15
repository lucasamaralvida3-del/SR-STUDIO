#!/usr/bin/env python3
"""Renderiza os encartes fiéis com o Qt real e captura o editor (revisão visual)."""
from __future__ import annotations

import argparse
from pathlib import Path
import os
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROWS = [("ACÉM BOVINO", "32,48", "KG"), ("CARNE MOÍDA", "28,79", "KG"), ("COSTELA GAÚCHA / RIPA", "23,79", "KG"),
        ("PÃO DE FORMA PRÓ SABOR TRADICIONAL 450G", "6,99", "UN"), ("LIMÃO", "9,83", "KG"), ("ABACAXI", "6,99", "UN"),
        ("MORANGO BANDEJA", "6,67", "UN"), ("MELANCIA", "2,63", "KG"), ("MAÇÃ NACIONAL GALA", "7,83", "KG"),
        ("MANGA", "6,87", "KG"), ("ALHO A GRANEL", "22,64", "KG")]


def build(count, campaign, city="nova-ponte", date="16/12/2026", **extra):
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [
        {"id": str(i), "code": str(i), "name": n, "price": p, "unit": u, **extra}
        for i, (n, p, u) in enumerate(ROWS[:count])]
    result = GraphicsCommandRouter(session).dispatch(
        {"name": "apply_reference_promotion", "campaign_id": campaign, "city": city, "date": date})
    assert result.ok, result.message
    return session.document


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = str(root / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave")
    from PySide6.QtCore import QMetaObject, QTimer
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    from srstudio.graphics2.qt_renderer import render_png
    app = QGuiApplication.instance() or QGuiApplication(["render-reference"])
    campaigns = ("terca-verde", "quarta-cafe", "quinta-file", "ofertas-especiais")
    for count in range(1, 12):
        campaign = campaigns[count % 4]
        render_png(build(count, campaign), root / f"{count:02d}-{campaign}.png", target_width=1080)
    render_png(build(1, "quinta-file", app_price="29,90", cpf_limit="3"), root / "clube-01.png", target_width=1080)
    render_png(build(11, "terca-verde", app_price="1,49", cpf_limit="3"), root / "clube-11.png", target_width=1080)

    document = build(7, "terca-verde")
    render_png(document, root / "editor-exportado.png", target_width=1080)
    steps = iter(("editor.png", "dialogo.png"))

    def tick() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow")]
        if not windows:
            return
        name = next(steps, None)
        if name is None:
            timer.stop()
            app.quit()
            return
        if name == "dialogo.png":
            QMetaObject.invokeMethod(windows[0], "previewAutoPromotion")
            app.processEvents()
        windows[0].grabWindow().save(str(root / name))

    timer = QTimer()
    timer.setInterval(6000)
    timer.timeout.connect(tick)
    timer.start()
    launch_qt_quick_editor(document, graphics_api="software")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
