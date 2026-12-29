#!/usr/bin/env python3
"""Beta 1.53: as telas da ponte com o CISS, com dados inventados (Verduras, entrar e a barra da Biblioteca)."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
import tkinter as tk
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    out = parser.parse_args().output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    home = Path(tempfile.mkdtemp())
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    from PIL import ImageGrab

    from srstudio.app.ciss_login import CissLoginWindow
    from srstudio.app.turbo_posters import SRStudioTurboPosters
    from srstudio.core.models import Product
    from srstudio.products.ciss import Item
    from srstudio.products.costs import GREENS, OFFERS
    from srstudio.products.greens_catalog import CATALOG

    app = SRStudioTurboPosters()
    app.geometry("1366x768+0+0")

    def shot(name: str) -> None:
        end = time.monotonic() + 1.2
        while time.monotonic() < end:
            app.update()
            time.sleep(.02)
        ImageGrab.grab(bbox=(0, 0, 1366, 768)).save(out / f"{name}.png")

    app.navigate("Verduras")
    shot("ponte-153-verduras-vazia")
    old, now = datetime.now() - timedelta(hours=5), datetime.now()
    items = [Item(code, f"V {name}", Decimal(400 + number * 7) / 100, Decimal(2), True) for number, (code, (name, _unit)) in enumerate(CATALOG.items())]
    app.costs.refresh(items, GREENS, made=old.isoformat(timespec="seconds"))
    news = [Item(item.code, item.name, item.retail + (Decimal("0.60") if number % 9 == 0 else 0), item.cost, True) for number, item in enumerate(items)]
    app.costs.refresh(news, GREENS, made=now.isoformat(timespec="seconds"))
    app._greens_desk = {}
    app.navigate("Verduras")
    shot("ponte-153-verduras")
    window = CissLoginWindow(app, app.ciss, lambda: None)
    shot("ponte-153-entrar")
    window.destroy()
    app.project.products.append(Product(code="1", original_name="CAFE", price="9,99"))
    app.costs.refresh([Item("1", "CAFE", Decimal(12), Decimal(11), True)], OFFERS, made=now.isoformat(timespec="seconds"))
    app._library_tab = "Planilhas"
    app.navigate("Biblioteca")
    shot("ponte-153-biblioteca")
    try:
        app.destroy()
    except tk.TclError:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
