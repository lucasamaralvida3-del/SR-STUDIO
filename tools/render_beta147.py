#!/usr/bin/env python3
""""CADA" no lugar de "UN", desenhado pelo Qt de verdade (Beta 1.47)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
GOODS = (("BISCOITO RECHEADO PASSATEMPO 130G", 2.41), ("CREME LEITE TP PIRACANJUBA 200G", 14.47), ("ACHOCOLATADO EM PO 3 CORACOES CHOCOLATTO 700G", 15.68), ("MOLHO TOMATE PALISTINHA 300G", 1.47),
         ("ROSQUINHA MABEL 600G LEITE", 27.99), ("REFRIGERANTE GUARANA ANTARTICA 2L", 7.57)) * 2
SETS = {"segunda-limpeza": (GOODS, "UN", (6, 10)), "fds-ofertao": (GOODS, "UN", (2, 11)), "hora-da-gelada": (GOODS, "UN", (7,)), "cafe-quentinho": (GOODS, "UN", (5,)), "black-friday": (GOODS, "UN", (6,))}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--only", nargs="+", default=list(SETS))
    options = parser.parse_args()
    root = options.output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_bank import find_bank_photo
    from srstudio.graphics2.qt_renderer import render_png
    app = QGuiApplication.instance() or QGuiApplication(["render-147"])
    for theme in options.only:
        goods, unit, counts = SETS[theme]
        for turn, count in enumerate((*counts, -counts[0])):
            club, count = count < 0, abs(count)  # a última repete a primeira página, com preço do Clube
            session = GraphicsSession(GraphicsDocument())
            rows = [goods[i % len(goods)] for i in range(count)]
            session.document.metadata["products"] = [
                {"id": str(i), "code": f"T{i}", "name": name, "price": price, "unit": unit, "image_path": str((find_bank_photo(name) or {}).get("path") or ""),
                 **({"app_price": round(price * .9, 2), "cpf_limit": 3} if club and i % 2 == 0 else {}), **({"flavors": more[0]} if more else {})} for i, (name, price, *more) in enumerate(rows)]
            result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": theme, "city": "nova-ponte", "date": "26 A 28/03/2027" if turn % 2 else "15/03/2027"})
            assert result.ok, result.message
            for index, page in enumerate(session.document.pages, 1):
                session.document.active_page_id = page.id
                render_png(session.document, root / f"{theme}-147-{count:02d}{'c' if club else ''}-{index}.png", target_width=1080)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
