#!/usr/bin/env python3
"""Beta 2.06: o código do produto no Cartaz manual, com um CISS de mentira."""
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
    parser.add_argument("--theme", default="")
    args = parser.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    home = Path(tempfile.mkdtemp())
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    from PIL import ImageGrab
    from render_beta200 import _find
    from test_codigo_manual_206 import Store

    from srstudio.app import cartazes_productivity, manual_poster_view, professional_posters
    from srstudio.app.turbo_posters import SRStudioTurboPosters
    from srstudio.posters.manual import ManualPoster

    professional_posters.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    app = SRStudioTurboPosters()
    app.ciss = Store()
    width, height = (int(part) for part in args.size.split("x"))
    app.geometry(f"{args.size}+0+0")
    if args.theme:
        app.set_ui_theme(args.theme)
    suffix = f"-{args.theme}" if args.theme else ""

    def wait(seconds: float = 1.2) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.update()
            time.sleep(.02)

    app.open_manual_poster(ManualPoster("one", campaign="OFERTA ESPECIAL", validity="05/01/2027"))
    wait()
    for name, model, code in (("1-vazio", "one", ""), ("2-achou", "one", "86"), ("3-escolher", "two", "7"), ("4-meio", "half", "86"), ("5-nao-achou", "club", "999")):
        view = _find(app, manual_poster_view.ManualPosterView)
        view.choose(model)
        if code:
            view.code_text.set(code)
            view.by_code()
        wait()
        ImageGrab.grab(bbox=(0, 0, width, height)).save(out / f"206-{name}{suffix}.png")
    app.destroy()
    print("ok", len(list(out.glob("206-*.png"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
