#!/usr/bin/env python3
"""Hora da Gelada · Natal desenhada pelo Qt de verdade, com a lista do original e com casos difíceis (Beta 1.28)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

NATAL = "hora-da-gelada-natal"
# (nome, preço, preço do Clube, limite, unidade)
DRINKS = (
    ("CERVEJA ANTÁRCTICA BOA PILSEN 18X1 LT 350ML", 3.29, 2.99, 6, "LATA"), ("CERVEJA SKOL LATA 18X1 350ML", 3.29, 2.99, 6, "LATA"),
    ("CERVEJA HEINEKEN LATA 12X1 350ML", 4.99, None, 1, "LATA"), ("CERVEJA BRAHMA ZERO LATA 12X1 350ML", 3.58, None, 0, "LATA"),
    ("CERVEJA IMPÉRIO LAGER LONG NECK 275ML", 3.86, None, 6, "GARRAFA"), ("CERVEJA CORONA EXTRA LN 330ML", 5.99, 5.49, 6, "UN"),
    ("CERVEJA PURO MALTE 350ML", 2.79, None, 0, "LATA"), ("VODKA ORLOFF 1L", 34.90, 29.90, 2, "UN"),
    ("REFRIGERANTE COCA COLA 2L", 9.99, None, 0, "UN"), ("ENERGETICO RED BULL 250ML ORIGINAL", 7.99, 6.99, 12, "UN"))
HARD = (
    ("CAFÉ TORRADO E MOÍDO TRADICIONAL EXTRA FORTE PILÃO ALMOFADA 500G", 1299.90, 1199.90, 5, "KG", "REQUEIJÃO"),
    ("LEITE CONDENSADO ITAMBÉ LATA 395G", 7.99, 6.89, 3, "UN", ""), ("GELO MEDIO SR", 129.90, None, 0, "PCT", ""),
    ("COCADA TENERE 500G", 12.99, 11.49, 6, "UN", ""))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave")
    from PySide6.QtCore import QMetaObject, QTimer
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2 import layout_memory as memory
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument, GraphicsPage
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_bank import find_bank_photo
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    from srstudio.graphics2.qt_renderer import render_png
    from srstudio.graphics2.reference_flyers import bind_reference_product
    app = QGuiApplication.instance() or QGuiApplication(["render-128"])

    def product(index: int, row) -> dict:
        name, price, club, limit, unit = row[:5]
        found = find_bank_photo((row[5:] or ("",))[0] or name)
        return {"id": str(index), "code": f"T{index}", "name": name, "price": price, "unit": unit,
                **({"club_price": club} if club else {}), **({"cpf_limit": limit} if limit else {}),
                **({"image_path": str(found["path"])} if found else {})}

    def flyer(count: int) -> GraphicsSession:
        session = GraphicsSession(GraphicsDocument())
        session.document.metadata["products"] = [product(i, DRINKS[i % len(DRINKS)]) for i in range(count)]
        result = GraphicsCommandRouter(session).dispatch({
            "name": "apply_reference_promotion", "campaign_id": NATAL, "city": "nova-ponte", "date": "23 A 24/02/2026", "model": "original"})
        assert result.ok, result.message
        return session

    def one(layout: dict, rows, name: str) -> None:
        document = GraphicsDocument(pages=[GraphicsPage()])
        session = GraphicsSession(document)
        slots = memory.build_learned_page(session, NATAL, layout["id"], city="santa-juliana", date="23 A 24/12/2026")
        assert len(document.pages) == 1
        for index, slot in enumerate(slots):
            assert bind_reference_product(session, slot.id, product(index, rows[index % len(rows)]))
        render_png(document, root / f"gelada-128-{name}.png", target_width=1080)

    for layout in memory._memory()[NATAL]["layouts"]:
        rows = DRINKS[3:] if layout["count"] == 1 else DRINKS
        one(layout, rows, f"{layout['count']:02d}")
        one(layout, HARD, f"{layout['count']:02d}-dificil")

    from srstudio.graphics2.wall_export import export_wall
    for count in (1, 5, 8):  # o painel de três TVs
        folder, _made = export_wall(flyer(count).document, root / "tv")
        for number, path in enumerate(sorted(folder.glob("*.png")), 1):
            path.replace(root / f"gelada-128-tv-{count}-{number}.png")

    # A janela Montar automaticamente com o tema escolhido e o encarte aberto no Estúdio.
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
            windows[0].setProperty("autoCampaign", NATAL)
        for _ in range(40):
            app.processEvents()
        windows[0].grabWindow().save(str(root / f"gelada-128-tela-{name}.png"))

    timer = QTimer()
    timer.setInterval(5000)
    timer.timeout.connect(tick)
    timer.start()
    launch_qt_quick_editor(flyer(9).document, graphics_api="software")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
