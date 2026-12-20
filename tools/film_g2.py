#!/usr/bin/env python3
"""Parte do filme: o Estúdio de Encartes aberto na tela, com o mouse passando pelos menus."""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tools")]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    out = parser.parse_args().output_dir.resolve()
    os.environ["SR_STUDIO_G2_AUTOSAVE_ROOT"] = str(out / "autosave-filme")
    from PySide6.QtCore import QPointF, QTimer
    from PySide6.QtGui import QGuiApplication

    import film_input as hand
    from srstudio.graphics2 import product_bank
    from srstudio.graphics2.command_router import GraphicsCommandRouter
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    from srstudio.graphics2.product_categories import category_of_name
    from srstudio.graphics2.qt_host import launch_qt_quick_editor

    app = QGuiApplication.instance() or QGuiApplication(["filme"])
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    picked = [name for name in names if category_of_name(name) == "acougue"][:9]
    session = GraphicsSession(GraphicsDocument())
    prices = (49.84, 37.86, 32.86, 18.76, 27.83, 54.63, 23.65, 26.84, 23.89)
    session.document.metadata["products"] = [
        {"id": str(i), "code": f"T{i}", "name": name, "original_name": name, "price": prices[i % len(prices)], "retail_price": round(prices[i % len(prices)] * 1.12, 2),
         "unit": "KG", "image_path": str(product_bank.find_bank_photo(name)["path"])}
        for i, name in enumerate(picked)]
    result = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": "quinta-file", "city": "santa-juliana", "date": "19/12/2026", "model": "original"})
    if not result.ok:
        print("encarte de exemplo:", result.message)
    log: list[str] = []

    def settle(seconds: float) -> None:
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            time.sleep(.01)

    def find(window, name: str):
        waiting = [window.contentItem()]
        while waiting:
            item = waiting.pop(0)
            if not item.isVisible():
                continue
            if item.objectName() == name:
                return item
            waiting += item.childItems()
        return None

    def spot(item) -> tuple[int, int]:
        point = item.mapToGlobal(QPointF(item.width() / 2, item.height() / 2))
        return round(point.x()), round(point.y())

    def press(window, name: str, wait: float = 2.4, close: str = "") -> bool:
        item = find(window, name)
        if item is None or item.width() <= 0:
            log.append(f"sem {name}")
            return False
        hand.glide(spot(item), .7, app.processEvents)
        settle(.3)
        hand.click()
        settle(wait)
        if close == "esc":
            hand.key(hand.VK_ESCAPE)
            settle(.9)
        elif close == "again":
            again = find(window, name)
            if again is not None:
                hand.glide(spot(again), .3, app.processEvents)
                hand.click()
                settle(.9)
        return True

    def tour() -> None:
        windows = [w for w in QGuiApplication.topLevelWindows() if hasattr(w, "grabWindow") and w.isVisible()]
        if not windows:
            QTimer.singleShot(400, tour)
            return
        window = windows[0]
        try:
            window.showMaximized()
            window.requestActivate()
            settle(4.0)
            window.grabWindow().save(str(out / "filme-estudio.png"))
            page = find(window, "pageViewport")
            if page is not None:  # passeia pelo encarte e escolhe um produto
                x, y = spot(page)
                for dx, dy in ((-180, -120), (120, -60), (-60, 90)):
                    hand.glide((x + dx, y + dy), .6, app.processEvents)
                    settle(.35)
                hand.click()
                settle(1.6)
            press(window, "checkButton", 2.6, "again")
            press(window, "effectsButton", 2.6, "again")
            press(window, "exportButton", 2.8, "esc")
            press(window, "talkButton", 2.4, "esc")
            settle(1.5)
        except Exception as error:  # noqa: BLE001 - o filme segue até o fim
            log.append(f"{type(error).__name__}: {error}")
        print("passos que faltaram:", log, flush=True)
        app.quit()
        QTimer.singleShot(400, lambda: os._exit(0))  # o estúdio fecha de vez, sem esperar mais nada

    QTimer.singleShot(1200, tour)
    launch_qt_quick_editor(session.document, graphics_api="software")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
