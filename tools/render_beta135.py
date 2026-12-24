#!/usr/bin/env python3
"""A frase da validade em cada tema, com um dia só e com um período (Beta 1.35), desenhada pelo Qt de verdade."""
from __future__ import annotations

import argparse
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
    from PIL import Image
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2 import layout_memory as memory
    from srstudio.graphics2 import reference_flyers as ref
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.qt_renderer import render_png
    app = QGuiApplication.instance() or QGuiApplication(["render-135"])
    assert app is not None
    pictures: dict[str, list] = {"um-dia": [], "periodo": []}
    for campaign in (*ref.CAMPAIGN_STYLE, *memory.learned_campaigns()):
        for name, date in (("um-dia", "24/12/2026"), ("periodo", "21 A 23/12/2026")):
            session = GraphicsSession(GraphicsDocument())
            session.document.metadata["products"] = [{"id": str(n), "code": f"T{n}", "name": f"PRODUTO {n}", "price": 9.9 + n, "unit": "KG"} for n in range(6)]
            made = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "city": "nova-ponte", "date": date, "model": "original"})
            assert made.ok, (campaign, made.message)
            target = root / "tema.png"
            render_png(session.document, target, target_width=1080)
            page = session.document.pages[0]
            box = page.node(page.metadata["campaign_date_node"]).rect
            x, y = max(0, min(1080 - 320, box.x + box.width / 2 - 160)), max(0, min(1350 - 320, box.y + box.height / 2 - 160))
            pictures[name].append(Image.open(target).convert("RGB").crop((int(x), int(y), int(x) + 320, int(y) + 320)))
            if campaign == "quinta-file-natal" and name == "um-dia":
                Image.open(target).convert("RGB").save(root / "frase-135-quinta-natal.png")
    for name, crops in pictures.items():
        sheet = Image.new("RGB", (9 * 325, -(-len(crops) // 9) * 325))
        for index, crop in enumerate(crops):
            sheet.paste(crop, (index % 9 * 325, index // 9 * 325))
        sheet.save(root / f"frase-135-{name}.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
