#!/usr/bin/env python3
"""Beta 2.07: colar a lista das plaquinhas nas Verduras, com um CISS de mentira."""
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
MESSAGE = """[16:20, 30/12/2026] Hortifruti: Boa tarde, faltando plaquinha:
*Banana prata* 2
tomate
limões
2x mamão formosa
Batata inglesa (3)
abobra cabotia
repolho roxo e verde
cebola
uva vitória 500g
cambuci
Obrigado"""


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
    from test_ponte_ciss_153 import PASSWORD, Site

    from srstudio.app.greens_view import GreensView
    from srstudio.app.turbo_posters import SRStudioTurboPosters
    from srstudio.products import ciss

    site = Site()
    ciss._ALLOWED = {key: (method, site.port, path) for key, (method, _port, path) in ciss._ALLOWED.items()}
    app = SRStudioTurboPosters()
    app.ciss.login("127.0.0.1", "lucas", PASSWORD)
    width, height = (int(part) for part in args.size.split("x"))
    app.geometry(f"{args.size}+0+0")
    if args.theme:
        app.set_ui_theme(args.theme)
    suffix = f"-{args.theme}" if args.theme else ""

    def shot(name: str, seconds: float = 1.2) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.update()
            time.sleep(.02)
        ImageGrab.grab(bbox=(0, 0, width, height)).save(out / f"207-{name}{suffix}.png")

    app._greens_desk = {"side": "list"}
    app.navigate("Verduras")
    shot("1-colar")
    page = _find(app, GreensView).picker
    app.clipboard_clear()
    app.clipboard_append(MESSAGE)
    page.paste()
    end = time.monotonic() + 15
    while page.busy and time.monotonic() < end:
        app.update()
        time.sleep(.02)
    assert not page.busy and len(page.rows) == 11, page.rows
    shot("2-lista")
    page.choose("1")
    shot("3-escolher")
    next(child for child in page.winfo_children() if child.winfo_class() == "Toplevel")._toggle("15035")
    page.add("1", 1)
    shot("4-pronta")
    page._turn(writing=True)
    shot("5-texto")
    page._turn(writing=False)
    page.printed(page.posters()[:3])
    shot("6-saiu")
    app.destroy()
    site.server.shutdown()
    print("ok", len(list(out.glob("207-*.png"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
