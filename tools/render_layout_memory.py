#!/usr/bin/env python3
"""Renderiza todos os layouts aprendidos com o Qt real e captura o editor."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def build(campaign: str, layout: dict, names: list[str]):
    from srstudio.graphics2 import layout_memory as memory
    from srstudio.graphics2.model import GraphicsDocument, GraphicsPage
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.reference_flyers import bind_reference_product
    document = GraphicsDocument()
    if not document.pages:
        document.add_page(GraphicsPage())
    session = GraphicsSession(document)
    slots = memory.build_learned_page(session, campaign, layout["id"], city="nova-ponte", date="16 A 18/12/2026")
    for index, slot in enumerate(slots):
        product = {"id": str(index), "name": names[index % len(names)], "unit": "KG" if index % 3 == 2 else "UN",
                   "price": (2.99, 18.47, 27.86, 134.5)[index % 4]}
        if index % 4 == 1:
            product.update(club_price=round(product["price"] * .9, 2), cpf_limit=6)
        bind_reference_product(session, slot.id, product)
    return document


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave")
    from PySide6.QtCore import QMetaObject, QTimer
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2 import layout_memory as memory
    from srstudio.graphics2.product_bank import bank_root
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    from srstudio.graphics2.qt_renderer import render_png
    app = QGuiApplication.instance() or QGuiApplication(["render-layouts"])
    items = json.loads((bank_root() / "index.json").read_text(encoding="utf-8"))["items"]
    names = [item["name"] for item in items][::7]
    number, sample = 0, None
    for campaign, data in memory._memory().items():
        for layout in data["layouts"]:
            document = build(campaign, layout, names[number % 40:] + names)
            render_png(document, root / f"{number:02d}-{layout['id']}.png", target_width=1080)
            number += 1
            if layout["id"] == "fds-santa-juliana-2":
                sample = document
    sample.metadata["products"] = [{"id": str(i), "code": str(i), "name": name, "price": 9.99, "unit": "UN"}
                                   for i, name in enumerate(names[:14])]
    steps = iter(("editor.png", "dialogo.png", "galeria.png"))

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
            windows[0].setProperty("autoCampaign", "fds-ofertao")
        if name == "galeria.png":
            for item in windows[0].findChildren(object):
                if item.metaObject().className().startswith("QQuickDialog") or "Dialog" in item.metaObject().className():
                    QMetaObject.invokeMethod(item, "close")
            windows[0].setProperty("studioSection", 6)
        for _ in range(40):
            app.processEvents()
        windows[0].grabWindow().save(str(root / name))

    timer = QTimer()
    timer.setInterval(6000)
    timer.timeout.connect(tick)
    timer.start()
    launch_qt_quick_editor(sample, graphics_api="software")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
