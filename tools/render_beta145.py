#!/usr/bin/env python3
"""Os encartes que faltavam do Canva, desenhados pelo Qt de verdade (Beta 1.45)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
FOOD = (("ARROZ PATOSUL 5KG", 20.99), ("AÇÚCAR DELTA 5KG", 24.86), ("FLOCÃO DE MILHO SINHÁ 400G", 2.18), ("CAFÉ 3 CORAÇÕES 500G", 17.86), ("LEITE TRIANGULO INTEGRAL 1L", 2.39),
        ("ÓLEO ABC PET 900ML", 6.78), ("OVO BRANCO DE GALINHA CARTELA 30X1", 17.68), ("KIT COCA COLA 2L + KUAT GUARANÁ 2L", 12.89), ("EXTRATO DE TOMATE ELEFANTE POTE 300G", 13.64),
        ("DETERGENTE YPÊ 500ML", 5.99), ("CERVEJA HEINEKEN LT 350ML", 24.89), ("MAIONESE HEINZ TRADICIONAL 390G", 12.78))
MEAT = (("SUAN BOVINO", 18.79), ("FRANGO A PASSARINHO", 13.86), ("FÍGADO BOVINO", 18.64), ("CARNE MOÍDA", 17.76), ("LAGARTO BOVINO", 43.66), ("PERNIL SUÍNO SEM OSSO", 23.68),
        ("LINGUIÇA MISTA", 22.79), ("COSTELA GAÚCHA", 24.63), ("SALSICHA", 9.52))
BAKERY = (("BISCOITO NHOQUE", 31.64), ("BOLINHO DE ARROZ", 29.68), ("BOLO DE CHOCOLATE REDONDO GRANDE SR", 16.78), ("BROA TEMPERADA", 28.77), ("BISCOITO DA VOVÓ", 34.76), ("BOLACHA DE NATA", 33.64))
TOOLS = (("VODKA ASKOV SABORES 900ML", 18.72), ("VENTILADOR MONDIAL PRETO 40CM 110V", 229.42), ("LIQUIDIFICADOR MONDIAL PRETO L-99 110V", 136.69), ("WHISKY OLD PARR 12 ANOS 750ML", 157.86),
         ("CAMPARI BITTER 900ML", 66.74), ("CERVEJA HEINEKEN LT 350ML", 5.86), ("CAIXA DE BOMBOM GAROTO 250G", 13.87), ("CHAMPANHE CHUVA DE PRATA 660ML", 16.87))
SNACK = (("MILK SHAKE OVOMALTINE 400ML", 11.85, "Chocolate, Morango"), ("SUCO DE LARANJA NATURAL 400ML", 7.70), ("ACHOCOLATADO EXPRESSO FRADES", 6.70), ("CHOCOLATE QUENTE EUROPEU SR", 7.80), ("PÃO COM FRANGO", 11.89))
SETS = {"show-de-ofertas": (FOOD, "UN", (12, 1, 8, 6, 4, 2)), "oferta-especial": (BAKERY, "KG", (2, 1, 4, 6)), "dia-dos-pais": (TOOLS, "UN", (8, 4, 1, 2)),
        "black-friday": (FOOD, "UN", (6, 8, 10, 1, 4, 2)), "acougue-tabua": (MEAT, "KG", (4, 6, 8, 9, 1, 2)),
        "bateu-a-fome-novo": (SNACK, "UN", (1, 4, 5, 3, 2)),
        "dia-do-consumidor": (FOOD, "UN", (11, 6, 1)), "natal-de-ofertas": (FOOD, "UN", (10, 6, 1)), "ofertas-especiais-natal": (BAKERY, "KG", (2, 1, 6))}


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
    app = QGuiApplication.instance() or QGuiApplication(["render-145"])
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
                render_png(session.document, root / f"{theme}-145-{count:02d}{'c' if club else ''}-{index}.png", target_width=1080)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
