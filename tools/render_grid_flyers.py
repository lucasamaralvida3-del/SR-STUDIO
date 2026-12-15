#!/usr/bin/env python3
"""Renderiza o modelo Grade com o Qt real, a partir de uma planilha, e captura o editor."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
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
    from test_real_sheet_and_grid import _session, _sheet

    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    from srstudio.graphics2.qt_renderer import render_png
    app = QGuiApplication.instance() or QGuiApplication(["render-grid"])
    number = 0
    sample = None
    for campaign in ("terca-verde", "quarta-cafe", "quinta-file", "ofertas-especiais"):
        session = _session()
        session.import_product_catalog(str(_sheet(root / "planilha.xlsx")))
        if campaign != "terca-verde":
            for index, product in enumerate(session.document.metadata["products"]):
                if index % 3 == 0:
                    product.update(club_price=round(float(product["price"]) * .9, 2), cpf_limit=6)
        result = GraphicsCommandRouter(session).dispatch({
            "name": "apply_reference_promotion", "campaign_id": campaign, "model": "grade", "auto_highlight": True})
        assert result.ok, result.message
        sample = sample or session
        pages = session.document.pages if campaign == "terca-verde" else session.document.pages[:3]
        for page in pages:
            document = GraphicsDocument.from_dict({**session.document.to_dict(), "pages": [], "active_page_id": ""})
            document.pages = [page]
            document.active_page_id = page.id
            render_png(document, root / f"{number:02d}-{campaign}.png", target_width=1080)
            number += 1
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
        for _ in range(40):
            app.processEvents()
        windows[0].grabWindow().save(str(root / name))

    timer = QTimer()
    timer.setInterval(6000)
    timer.timeout.connect(tick)
    timer.start()
    launch_qt_quick_editor(sample.document, graphics_api="software")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
