#!/usr/bin/env python3
"""Captura a tela do editor com a placa de vídeo (ou emulação) para conferir a ordem foto < preço."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
NAMES = ("BEBIDA LÁCTEA PULSI 480G", "IOGURTE TREVINHO 320G", "REQUEIJÃO CREMOSO RÁDIO TRADICIONAL 200G",
         "SUCO DEL VALLE FRUT 1L", "BOLACHA DANIX 130G", "CAFÉ 3 CORAÇÕES 500G", "ARROZ SMART 5KG",
         "LEITE CAMPONESA 1L INTEGRAL", "LEITE TRIANGULO 1L INTEGRAL", "ROSQUINHA FLAMBOYANT COCO 600G", "ACÉM")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--graphics-api", default="auto")
    args = parser.parse_args()
    root = args.output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    os.environ["APPDATA"] = os.environ["LOCALAPPDATA"] = str(root / "appdata")
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(root / "autosave")
    from PySide6.QtCore import Q_ARG, QMetaObject, QObject, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import qmlContext
    from PySide6.QtQuick import QQuickItem

    from srstudio.graphics2 import product_bank
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.qt_host import launch_qt_quick_editor
    app = QGuiApplication.instance() or QGuiApplication(["layers"])
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [
        {"id": str(i), "code": f"L{i}", "name": name, "price": (3.99, 6.64, 8.73, 4.86)[i % 4], "unit": "UN",
         "app_price": (3.79, None, 8.49, 4.66)[i % 4],
         "image_path": str((product_bank.find_bank_photo(name) or {}).get("path", ""))} for i, name in enumerate(NAMES)]
    ticks = {"n": 0}

    def bridge_of(window):
        return qmlContext(window).contextProperty("sceneBridge")

    def command(window, **payload) -> None:
        bridge = qmlContext(window).contextProperty("sceneBridge")
        bridge.dispatch(json.dumps(payload))

    def tick() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow")]
        if not windows:
            return
        window = windows[0]
        ticks["n"] += 1
        n = ticks["n"]
        view = next((item for item in window.findChildren(QQuickItem)
                     if item.metaObject().className().startswith("QQuickFlickable")
                     and float(item.property("contentHeight") or 0) > 1100
                     and float(item.property("width") or 0) > 500), None)
        if n > 1:
            window.grabWindow().save(str(root / f"editor-{args.graphics_api}-{n}.png"))
        # Mesma sequência da loja: montar com a janela aberta, rolar, trocar o zoom e montar de novo.
        if n == 1:
            print("api", window.rendererInterface().graphicsApi(), "view", view is not None)
            command(window, name="apply_reference_promotion", campaign_id="quarta-cafe", model="original")
        elif n == 2 and view is not None:
            page = session.document.active_page
            command(window, name="select", node_id=next(iter(page.slots.values())).node_by_role["image"])
        elif n == 3:
            page = session.document.active_page
            command(window, name="select", node_id=next(iter(page.slots.values())).node_by_role["name"])
            window.setProperty("studioSection", 2)
        elif n == 4:
            window.setProperty("studioSection", 1)
            command(window, name="apply_library_layout", layout_id="pptx:pescados-2")
        elif n == 5:
            command(window, name="add_page")
            command(window, name="add_library_slot", library_id="sr:card", x=300, y=300)
            command(window, name="add_library_slot", library_id="sr:strip-4")
        elif n == 6:
            names = (("OFERTAS DA LIMPEZA SANJU", "DETERGENTE"), ("OFERTAS DA ECONOMIA SANJU", "ARROZ"),
                     ("OFERTA DAS CERVEJAS", "CERVEJA"))
            session.document.metadata["products"] = [
                {"id": f"{k}-{i}", "code": f"{k}{i}", "name": f"{word} MARCA{i}", "price": 2.5 + i, "unit": "UN",
                 "metadata": {"section": title, "section_number": k}}
                for k, (title, word) in enumerate(names) for i in range(5)]
            QMetaObject.invokeMethod(window, "previewAutoPromotion")
        elif n == 7:
            QMetaObject.invokeMethod(window, "confirmAutoPromotion")
            for item in window.findChildren(QObject, "autoPromotionDialog"):
                QMetaObject.invokeMethod(item, "close")
            page = session.document.active_page
            command(window, name="select", node_id=next(iter(page.slots.values())).node_by_role["price_reais"])
        elif n == 8:
            page = session.document.pages[-2]
            command(window, name="select_page", page_id=page.id)
            window.setProperty("studioSection", 2)
        elif n == 9:
            from srstudio.graphics2.layout_swap import layout_options
            command(window, name="swap_page_layout", layout_id=layout_options(session.page)["layouts"][-2]["id"])
        elif n == 10:
            # Conferência com um preço digitado errado e um produto fora da planilha.
            window.setProperty("studioSection", 0)
            command(window, name="select_page", page_id=session.document.pages[0].id)
            slots = [x for x in session.page.slots.values() if x.product_id]
            session.document.metadata["products"] = [dict(x.metadata["original_product_snapshot"]) for x in slots[:-1]]
            command(window, name="edit_text", node_id=slots[0].node_by_role["price_reais"], text="9")
            command(window, name="clear_selection")
            window.setProperty("showCheck", True)
        elif n == 11:
            command(window, name="clear_selection")
            QMetaObject.invokeMethod(bridge_of(window), "setUiTheme", Q_ARG(str, "dark"))
        elif n == 12:
            QMetaObject.invokeMethod(bridge_of(window), "setUiTheme", Q_ARG(str, "light"))
            window.setProperty("showCheck", False)
            page = session.document.pages[-2]
            command(window, name="select_page", page_id=page.id)
            slot = next(iter(session.page.slots.values()))
            command(window, name="select", node_id=slot.node_by_role["name"])
            window.setProperty("dragHoverPage", session.document.pages[-1].id)
        elif n == 13:
            window.setProperty("dragHoverPage", "")
            QMetaObject.invokeMethod(window, "openExport")
        elif n == 14:
            timer.stop()
            app.quit()

    timer = QTimer()
    timer.setInterval(6000)
    timer.timeout.connect(tick)
    timer.start()
    launch_qt_quick_editor(session.document, graphics_api=args.graphics_api)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
