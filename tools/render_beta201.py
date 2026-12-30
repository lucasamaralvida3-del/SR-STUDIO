#!/usr/bin/env python3
"""Beta 2.01: o Montador com uma caixa por parte, as cervejas da última e o aviso da Central, com dados inventados."""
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
    from test_montador_200 import BY_NAME, Club, Store, line, promo

    from srstudio.app import builder_view, cartazes_productivity, professional_posters
    from srstudio.app.turbo_posters import SRStudioTurboPosters
    from srstudio.posters.promo_list import ListShelf
    from srstudio.products.match import Memory
    from srstudio.products.promo_data import PromoData

    professional_posters.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    app = SRStudioTurboPosters()
    width, height = (int(part) for part in args.size.split("x"))
    app.geometry(f"{args.size}+0+0")

    def wait(ready=lambda: False, seconds: float = 1.2) -> None:
        end = time.monotonic() + seconds
        while time.monotonic() < end and not ready():
            app.update()
            time.sleep(.02)

    def shot(name: str) -> None:
        wait()
        ImageGrab.grab(bbox=(0, 0, width, height)).save(out / f"{name}.png")

    app.promo_data = PromoData(Store(), Club(), Memory(home / "a.json"))
    shelf = ListShelf(app.data_dir / "listas")
    codes = [BY_NAME[name] for name in ("CAMPARI 998ML", "TODDY 370G", "CELEBRATE 660ML")]
    last = promo("fds", "2026-12-25", "2026-12-27", *(line(name, price, price, code=code, cost="2", retail="3.99", limit="6CX")
                                                       for name, price, code in zip(("CERVEJA AMSTEL 350ML LT", "CERVEJA HEINEKEN 350ML LT", "CERVEJA KAISER 350ML LT"), ("18,90", "17,90", "16,90"), codes, strict=True)))
    last.saved = "x.xlsx"
    shelf.save(last)
    arrived = promo("segunda", "2027-01-04", "2027-01-05", line("AMACIANTE YPE 2L", code="21"), line("ARROZ PATOSUL 5KG", code="22"))
    arrived.phone = "Ana mandou 2 produtos para a lista Segunda da Limpeza, 30/12 às 07:16."
    shelf.save(arrived)
    app.navigate("Central 5.0")
    shot("201-central")
    app.open_phone_list()
    shot("201-lista-do-celular")
    view = _find(app, builder_view.BuilderView)
    view.new()
    shot("201-montador-vazio")
    view.vars["start"].set("04/01")
    view.vars["end"].set("05/01")
    view._head_changed()
    view.boxes["limpeza"].insert("1.0", "Sh. Seda\nAlvejante Bak 1,5lt")
    view.boxes["economia"].insert("1.0", "Maionese Hellmanns 500gr\nLentilha Kodilar 500gr\nToddy 750gr")
    view.use_last_beers()
    wait(lambda: not view.busy, 10)
    shot("201-cervejas-da-ultima")
    view.find()
    wait(lambda: not view.busy and all(item.checked for item in view.made.lines if item.ready), 15)
    view.tree.selection_set(view._ordered()[1].id)
    shot("201-partes")
    app.destroy()
    print("ok", sorted(path.name for path in out.glob("201-*.png")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
