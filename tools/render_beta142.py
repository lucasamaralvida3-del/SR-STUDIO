#!/usr/bin/env python3
"""Volta às Aulas, laranja e verde, desenhado pelo Qt de verdade (Beta 1.42)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
NAMES = (("CADERNOS TURMA DA BELA BROCHURA 80F", 12.83), ("CANETA BIC CRISTAL FINA 3X1", 8.71), ("LAPIS COR FABER 120112+2AR 12X1 OF", 18.74),
         ("CADERNOS MÁXIMA DE 1 MATERIA 96F", 13.78), ("REGUA POLIEST 30CM DECOR ACRIMET", 3.68), ("LAPIS COR STARSCHOOL 12 CORES", 13.89),
         ("TESOURA MUNDIAL 21CM", 21.89), ("BORRACHA MERCUR PACK CLEAR 2X1", 4.29), ("CADERNOS MÁXIMA DE 10 MATERIAS 200F", 123.69))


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
    app = QGuiApplication.instance() or QGuiApplication(["render-142"])
    for theme in ("volta-as-aulas", "volta-as-aulas-verde"):
        for count, date, club in ((6, "24 A 31/01/2027", False), (3, "30/01/2027", False), (1, "24 A 31/01/2027", False), (5, "24 A 31/01/2027", True), (9, "24 A 31/01/2027", False)):
            session = GraphicsSession(GraphicsDocument())
            session.document.metadata["products"] = [
                {"id": str(i), "code": f"T{i}", "name": name, "price": price, "unit": "UN", "image_path": str((find_bank_photo(name) or {}).get("path") or ""),
                 **({"app_price": round(price * .9, 2), "cpf_limit": 3} if club and i % 2 == 0 else {})} for i, (name, price) in enumerate(NAMES[:count])]
            result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": theme, "city": "nova-ponte", "date": date})
            assert result.ok, result.message
            for index, page in enumerate(session.document.pages, 1):
                session.document.active_page_id = page.id
                render_png(session.document, root / f"{theme}-142-{count}{'c' if club else ''}-{index}.png", target_width=1080)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
