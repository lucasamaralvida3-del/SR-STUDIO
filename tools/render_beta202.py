#!/usr/bin/env python3
"""Beta 2.02: a aba Scanntech e a escolha no Montador, com promoções inventadas."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests"), str(ROOT / "tools")]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--size", default="1366x768")
    args = parser.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    home = Path(tempfile.mkdtemp())
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    from PIL import ImageGrab
    from render_beta200 import _find
    from test_scanntech_202 import SECRET, Site

    from srstudio.app import builder_view, cartazes_productivity, professional_posters, scanntech_view
    from srstudio.app.turbo_posters import SRStudioTurboPosters

    professional_posters.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    app = SRStudioTurboPosters()
    width, height = (int(part) for part in args.size.split("x"))
    app.geometry(f"{args.size}+0+0")

    def wait(ready=lambda: False, seconds: float = 1.4) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end and not ready():
            app.update()
            time.sleep(.02)

    def shot(name: str) -> None:
        wait()
        ImageGrab.grab(bbox=(0, 0, width, height)).save(out / f"{name}.png")

    app.navigate("Scanntech")
    shot("202-scanntech-1-vazia")
    app.scanntech._open = Site()
    app.scanntech.login("loja", SECRET)
    view = _find(app, scanntech_view.ScanView)
    view.picker.refresh()
    wait(lambda: not view.picker.busy, 10)
    view.picker.toggle_all()
    view.picker.tree.selection_set(view.picker.marked()[-1].id)
    shot("202-scanntech-2-lista")
    view.picker.tree.selection_set("5")
    shot("202-scanntech-3-aviso")
    app.navigate("Montador")
    view = _find(app, builder_view.BuilderView)
    view.campaign.set("Segunda da Limpeza")
    view.vars["start"].set(time.strftime("%d/%m/%Y"))
    view._head_changed()
    shot("202-montador-1-caixas")
    view.choose_scan()
    window = _find(view, scanntech_view.ScanChooser)
    window.list.toggle_all()
    shot("202-montador-2-escolher")
    window.use()
    view._show_table()
    shot("202-montador-3-lista")
    app.destroy()
    print("ok", len(list(out.glob("202-*.png"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
