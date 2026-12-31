#!/usr/bin/env python3
"""Hora da Gelada do Ano Novo, de 1 a 12 produtos, desenhada pelo Qt de verdade (Beta 2.11)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
NEW = "hora-da-gelada-ano-novo"
DRINKS = (("CERVEJA HEINEKEN LT 350ML", 5.34), ("CERVEJA SKOL LATA 350ML", 2.99), ("CHAMPANHE CHUVA DE PRATA 660ML", 16.87), ("BEB CAMPARI BITTER MILANO 998ML", 66.74),
          ("CERVEJA BRAHMA CHOPP LATA 350ML", 3.29), ("CERVEJA ANTARCTICA LATA 350ML", 2.99), ("REFRIGERANTE COCA-COLA 2L", 10.98), ("VODKA SMIRNOFF 998ML", 39.9),
          ("ENERGÉTICO RED BULL 250ML", 8.99), ("CERVEJA AMSTEL LATA 350ML", 3.58), ("CERVEJA SPATEN LONG NECK 355ML", 5.99), ("ÁGUA DE COCO DUCOCO 1L", 9.98))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_bank import find_bank_photo
    from srstudio.graphics2.qt_renderer import render_png
    app = QGuiApplication.instance() or QGuiApplication(["render-211"])
    for count in range(1, 13):
        session = GraphicsSession(GraphicsDocument())
        rows = []
        for index in range(count):
            name, price = DRINKS[index]
            found = find_bank_photo(name)
            rows.append({"id": str(index), "code": f"T{index}", "name": name, "price": price, "unit": "UN",
                         **({"club_price": round(price * .9, 2), "cpf_limit": 6} if index % 3 == 0 else {}), **({"image_path": str(found["path"])} if found else {})})
        session.document.metadata["products"] = rows
        result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": NEW, "city": "santa-juliana",
                                                          "date": "31/12/2026" if count % 2 else "30 A 31/12/2026"})
        assert result.ok, result.message
        for number in range(len(session.document.pages)):
            render_png(session.document, root / f"gelada-211-{count:02d}-{number + 1}.png", page_index=number, target_width=1080)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
