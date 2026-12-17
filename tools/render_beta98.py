#!/usr/bin/env python3
"""Copiar estilo: janela com a foto marcada, janela inicial e encartes no estilo copiado, com o Qt real."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata98")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave98")
    from PySide6.QtCore import Q_ARG, QMetaObject, QObject, Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from test_style_copy_beta98 import flyer_photo

    from srstudio.graphics2 import product_bank, style_copy
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.export_output import export_png
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_categories import category_of_name
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    app = QGuiApplication.instance() or QGuiApplication(["beta98"])
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    picked = [name for name in names if category_of_name(name) == "acougue"][:9]
    rows = [{"id": str(i), "code": f"T{i}", "name": name, "original_name": name, "price": (12.89, 45.90, 7.48, 129.90)[i % 4],
             "retail_price": 150.0, "unit": ("KG", "UN")[i % 2], "image_path": str(product_bank.find_bank_photo(name)["path"])}
            for i, name in enumerate(picked)]

    def flyer(campaign: str, count: int = 9):
        session = GraphicsSession(GraphicsDocument())
        session.document.metadata["products"] = [dict(row) for row in rows[:count]]
        result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": campaign, "city": "santa-juliana",
                                                          "date": "17/12/2026", "model": "original"})
        assert result.ok, result.message
        return session
    made = []
    kinds = (("Super Sexta", "", 3, 3, {}), ("Festival de Preços", "", 2, 3, {"size": (1000, 1500), "background": "#FFD400", "fill": "#E30613", "ink": "#FFFFFF", "spot": "center", "pill": True}),
             ("Noite de Ofertas", "sr:logo:123", 3, 2, {"background": "#1B1464", "card": "", "fill": "#F7931E", "ink": "#1B1464"}),
             ("Ofertas do Dia", "", 3, 3, {"background": "#FFFFFF", "card": "", "fill": None, "ink": "#D0021B", "spot": "center"}))
    for number, (name, seal, columns, lines, changes) in enumerate(kinds):
        photo = flyer_photo(root / f"foto-{number}.jpg", columns, lines, **changes)
        style_id = style_copy.save_style({**style_copy.read_photo(photo), "name": name, "title": "", "seal": seal, "name_place": "top"})
        made.append((photo, style_id))
        for count in (columns * lines, 1) if number == 0 else (columns * lines,):
            session = flyer(style_id, min(count, 9))
            for index, page in enumerate(session.document.pages):
                assert page.metadata["campaign_id"] == style_id
                export_png(session.document, root / f"estilo-{number}-{count}-{index}.png", page_index=index, target_width=1080)
    session = flyer("quinta-file")
    steps = iter(("inicio", "conferir", "usado", "depois"))
    failures: list[str] = []

    def tick() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow")]
        if not windows:
            return
        step = next(steps, None)
        window = windows[0]
        dialog = window.findChild(QObject, "styleCopyDialog")
        if step is None:
            timer.stop()
            app.quit()
            return
        if step == "inicio":
            window.setProperty("studioSection", 2)
            QMetaObject.invokeMethod(window, "copyStyle", Qt.DirectConnection, Q_ARG("QVariant", False))
        elif step == "conferir":
            QMetaObject.invokeMethod(dialog, "read", Qt.DirectConnection, Q_ARG("QVariant", made[0][0].as_uri()))
            QMetaObject.invokeMethod(dialog, "change", Qt.DirectConnection, Q_ARG("QVariant", "name"), Q_ARG("QVariant", "Sexta do Açougue"))
            QMetaObject.invokeMethod(dialog, "refresh", Qt.DirectConnection)
        elif step == "usado":
            def seen() -> list:
                return [p["metadata"].get("campaign_id") for p in window.property("scene").toVariant()["pages"]]
            QMetaObject.invokeMethod(dialog, "save", Qt.DirectConnection, Q_ARG("QVariant", True))
            print("logo depois de salvar", seen())
            for turn in range(6):
                app.processEvents()
                print("volta", turn, seen())
            QMetaObject.invokeMethod(window, "refreshScene", Qt.DirectConnection)
            print("pedindo de novo", seen())
        for _ in range(80):
            app.processEvents()
        window.grabWindow().save(str(root / f"tela-estilo-{step}.png"))
        problem = str(dialog.property("problem") or "")
        if problem:
            failures.append(f"{step}: {problem}")
        shown = window.property("scene").toVariant()
        print(step, [p["metadata"].get("campaign_id") for p in shown["pages"]], shown["editor"]["undo_label"], session.history.undo_label)
        if step == "depois":
            campaign = str(session.page.metadata.get("campaign_id"))
            if not campaign.startswith("estilo-sexta-do-acougue") or dialog.property("opened"):
                failures.append(f"o estilo salvo não foi usado: {campaign}")
            if "Sexta do Açougue" not in json.dumps(window.property("libraryCatalog").toVariant(), ensure_ascii=False):
                failures.append("o estilo novo não apareceu na biblioteca de layouts")

    timer = QTimer()
    timer.setInterval(5000)
    timer.timeout.connect(tick)
    timer.start()
    launch_qt_quick_editor(session.document, graphics_api="software")
    print("falhas:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
