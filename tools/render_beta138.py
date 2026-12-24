#!/usr/bin/env python3
"""Réveillon de Ofertas e os temas com logo dourada, desenhados pelo Qt de verdade (Beta 1.38)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

NAMES = (("ARROZ PATOSUL 5KG", 21.87), ("FEIJÃO CARIOCA CAIAPÓ 1KG", 7.89), ("AZEITE GALLO EXTRA VIRGEM 500ML", 31.86), ("CAFÉ 3 CORAÇÕES 500G", 26.94),
         ("EXTRATO DE TOMATE ELEFANTE POTE 300G", 6.74), ("AZEITONA TIO PACO VD 500G", 16.78), ("CREME DE LEITE ITAMBÉ TP 200G", 3.86), ("DETERGENTE YPÊ 500ML", 2.28),
         ("CERVEJA HEINEKEN LT 350ML", 5.34), ("CHAMPANHE CHUVA DE PRATA 660ML", 16.87), ("CAIXA DE BOMBOM GAROTO 250G", 13.87), ("BEB CAMPARI BITTER MILANO 998ML", 66.74))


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
    from srstudio.graphics2.reference_flyers import NEW_YEAR
    app = QGuiApplication.instance() or QGuiApplication(["render-138"])

    def flyer(campaign: str, count: int, date: str, *, model: str = "original", club: bool = False) -> GraphicsDocument:
        session = GraphicsSession(GraphicsDocument())
        rows = []
        for index in range(count):
            name, price = NAMES[index % len(NAMES)]
            found = find_bank_photo(name)
            rows.append({"id": str(index), "code": f"T{index}", "name": name, "price": price, "unit": "UN",
                         **({"club_price": round(price * .9, 2), "cpf_limit": 5} if club and index % 2 == 0 else {}),
                         **({"image_path": str(found["path"])} if found else {})})
        session.document.metadata["products"] = rows
        result = GraphicsCommandRouter(session).dispatch({
            "name": "apply_reference_promotion", "campaign_id": campaign, "city": "nova-ponte", "date": date, "model": model})
        assert result.ok, result.message
        return session.document

    for count in (1, 2, 3, 4, 6, 9, 10, 11):
        render_png(flyer("reveillon-ofertas", count, "31/12/2026" if count % 2 else "28 A 31/12/2026", club=count in (4, 9)), root / f"reveillon-138-{count:02d}.png", target_width=1080)
    render_png(flyer("reveillon-ofertas", 8, "31/12/2026", model="grade"), root / "reveillon-138-grade.png", target_width=1080)
    for key in NEW_YEAR:
        render_png(flyer(f"{key}-ano-novo", 10, "28 A 31/12/2026" if key == "ofertas-fim-de-semana" else "30/12/2026"), root / f"dourado-138-{key}.png", target_width=1080)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
