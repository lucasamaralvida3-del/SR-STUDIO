#!/usr/bin/env python3
"""Ofertas do Hortifruti · Natal desenhada pelo Qt de verdade (Beta 1.36)."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

NATAL = "hortifruti-natal"
MEAT = (
    ("MELANCIA", 2.58), ("MORANGO TRADICIONAL BANDEJA", 9.86), ("UVA VITORIA SEM SEMENTE 500G", 7.89), ("ABACAXI", 7.86), ("ALHO A GRANEL", 22.86),
    ("BANANA NANICA", 2.99), ("BATATA DOCE", 3.78), ("MAÇÃ NACIONAL GALA", 7.86), ("CENOURA", 3.42), ("PIMENTÃO VERDE", 7.84), ("TOMATE PERA", 8.87),
    ("LARANJA PERA", 2.89))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave")
    from PySide6.QtCore import QMetaObject, QTimer
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_bank import find_bank_photo
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    from srstudio.graphics2.qt_renderer import render_png
    app = QGuiApplication.instance() or QGuiApplication(["render-136"])

    def flyer(count: int, *, start: int = 0, club: bool = False, model: str = "original") -> GraphicsSession:
        session = GraphicsSession(GraphicsDocument())
        rows = []
        for index in range(count):
            name, price = MEAT[(start + index) % len(MEAT)]
            found = find_bank_photo(name)
            rows.append({"id": str(index), "code": f"T{index}", "name": name, "price": price, "unit": "KG",
                         **({"club_price": round(price * .9, 2), "cpf_limit": 5} if club and index % 2 == 0 else {}),
                         **({"image_path": str(found["path"])} if found else {})})
        session.document.metadata["products"] = rows
        result = GraphicsCommandRouter(session).dispatch({
            "name": "apply_reference_promotion", "campaign_id": NATAL, "city": "nova-ponte", "date": "24/12/2026" if count % 2 else "21 A 23/12/2026", "model": model})
        assert result.ok, result.message
        return session

    for count in range(1, 11):
        document = flyer(count, start=11 if count == 1 else 0, club=count in (4, 7)).document
        render_png(document, root / f"horti-136-{count:02d}.png", target_width=1080)
    render_png(flyer(1, club=True, model="grade").document, root / "horti-136-11-clube.png", target_width=1080)
    second = flyer(18).document
    second.pages = second.pages[1:]
    second.active_page_id = second.pages[0].id
    render_png(second, root / "horti-136-12-segunda.png", target_width=1080)

    from srstudio.graphics2.wall_export import export_wall
    for count in (1, 8):  # o painel de três TVs
        folder, _made = export_wall(flyer(count).document, root / "tv")
        for number, path in enumerate(sorted(folder.glob("*.png")), 1):
            path.replace(root / f"horti-136-tv-{count}-{number}.png")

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
        windows[0].grabWindow().save(str(root / f"horti-136-tela-{name}.png"))

    timer = QTimer()
    timer.setInterval(5000)
    timer.timeout.connect(tick)
    timer.start()
    launch_qt_quick_editor(flyer(18).document, graphics_api="software")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
