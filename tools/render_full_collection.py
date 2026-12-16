#!/usr/bin/env python3
"""Renderiza com o Qt real as campanhas do Beta 82 e captura a janela Montar automaticamente."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
LEARNED = ("fds-ofertao", "terca-verde-hortifruti", "muito-economia", "folia-economia", "ano-novo", "fim-de-ano", "hohoho-ofertas", "pascoa", "pescados",
           "acougue-cortes", "bateu-a-fome", "cafe-quentinho-chef", "oferta-quente")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave")
    from PySide6.QtCore import QMetaObject, QTimer
    from PySide6.QtGui import QGuiApplication
    from test_full_collection import NEW

    from srstudio.graphics2 import layout_memory, product_bank
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    from srstudio.graphics2.qt_renderer import render_png
    app = QGuiApplication.instance() or QGuiApplication(["render-collection"])
    import json
    names = [item["name"] for item in json.loads(
        (product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    cursor = number = 0

    def products(count: int) -> list[dict]:
        nonlocal cursor
        rows = []
        for _ in range(count):
            name = names[(cursor * 37) % len(names)]
            row = {"id": str(cursor), "code": f"T{cursor}", "name": name, "price": (2.99, 12.89, 45.90, 7.48)[cursor % 4],
                   "unit": "UN", "image_path": str(product_bank.find_bank_photo(name)["path"])}
            if cursor % 3 == 0:
                row.update(club_price=round(row["price"] * .9, 2), cpf_limit=6)
            rows.append(row)
            cursor += 1
        return rows

    def save(document: GraphicsDocument, page, label: str) -> None:
        nonlocal number
        single = GraphicsDocument.from_dict({**document.to_dict(), "pages": [], "active_page_id": ""})
        single.pages, single.active_page_id = [page], page.id
        render_png(single, root / f"{number:02d}-{label}.png", target_width=1080)
        number += 1

    sample = None
    for campaign in (*NEW, *LEARNED):
        learned = layout_memory.is_learned_campaign(campaign)
        sizes = sorted({layout["count"] for layout in layout_memory._memory()[campaign]["layouts"]})[-1:] if learned \
            else (11, 4)
        for size in sizes:
            session = GraphicsSession(GraphicsDocument())
            session.document.metadata["products"] = products(size)
            result = GraphicsCommandRouter(session).dispatch({
                "name": "apply_reference_promotion", "campaign_id": campaign, "city": "santa-juliana",
                "date": "16 A 18/12/2026", "model": "original"})
            assert result.ok, result.message
            sample = sample or session
            save(session.document, session.document.pages[0], campaign)
    # Planilha grande separada por categoria, nos três tipos de montagem.
    from srstudio.graphics2.product_categories import category_of_name
    picked: list[str] = []
    for category, amount in (("cesta", 16), ("higiene", 7), ("limpeza", 8), ("bebidas", 6), ("acougue", 5)):
        found = [name for name in names if category_of_name(name) == category]
        picked += [found[(i * 11) % len(found)] for i in range(amount)]
    for campaign, model in (("ofertas-economia", "original"), ("ofertas-fim-de-semana", "grade"), ("muito-economia", "")):
        session = GraphicsSession(GraphicsDocument())
        session.document.metadata["products"] = [
            {"id": str(i), "code": f"C{i}", "name": name, "price": (2.99, 12.89, 45.90, 7.48)[i % 4], "unit": "UN",
             "image_path": str(product_bank.find_bank_photo(name)["path"])} for i, name in enumerate(dict.fromkeys(picked))]
        result = GraphicsCommandRouter(session).dispatch({
            "name": "apply_reference_promotion", "campaign_id": campaign, "model": model, "by_category": True,
            "city": "santa-juliana", "date": "16 A 18/12/2026"})
        assert result.ok, result.message
        sample = session
        for page in session.document.pages:
            print(campaign, page.name)
            save(session.document, page, f"categoria-{campaign}")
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
