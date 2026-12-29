#!/usr/bin/env python3
"""Beta 2.0: as telas novas com dados inventados."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
import tkinter as tk
from decimal import Decimal
from pathlib import Path

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "tests")]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--size", default="1366x768")
    args = parser.parse_args()
    out = args.output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    home = Path(tempfile.mkdtemp())
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    from datetime import date

    from PIL import ImageGrab
    from test_montador_200 import CATALOG, Club, Store

    from srstudio.app import builder_view, cartazes_productivity, professional_posters
    from srstudio.app.turbo_posters import SRStudioTurboPosters
    from srstudio.posters.price_form import pages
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

    shot("super-200-inicio")
    app.promo_data = PromoData(Store(), Club(), Memory(home / "a.json"))
    app.navigate("Montador")
    shot("super-200-montador-1-lista")
    view = _find(app, builder_view.BuilderView)
    view.vars["start"].set("31/12")
    view.vars["end"].set("01/01")
    view.text.insert("1.0", "Água de Coco Ducoco Blend 1lt\nMaionese Hellmanns 500gr\nSh. Seda\nLeite cond. Δ 395gr\nPaçoca Hem 750gr\nCampari 998ml\nArroz Vasconcelos\nLentilha Kodilar 500gr\nToddy 750gr")
    view.find()
    wait(lambda: not view.busy and all(line.checked for line in view.made.lines if line.ready) and view.made.lines, 15)
    shot("super-200-montador-2-produtos")
    view.tree.selection_set(view.made.lines[2].id)
    view.choose()
    shot("super-200-montador-3-sabores")
    window = _find(view, builder_view.ChooseProducts)
    window._use()
    wait(lambda: not view.busy and view.made.lines[2].checked, 10)
    ready = [line for line in view.made.lines if line.ready]
    for line, (promo, club) in zip(ready, (("15,90", "14,90"), ("9,50", ""), ("12,90", ""), ("10,80", ""), ("17,90", "18,90")), strict=False):
        line.promo, line.club = promo, club
    view._show()
    view.start_prices()
    view.cell_value.set("16,9")
    shot("super-200-montador-4-precos")
    view._close_cell(keep=False)
    view.tree.selection_set(ready[1].id)
    shot("super-200-montador-5-aviso")
    from datetime import timedelta

    from srstudio.app.results_view import ResultsWindow
    from srstudio.products.ciss import Deal as Past

    for number, (code, (_ean, name)) in enumerate(list(CATALOG.items())[:18]):
        sold, price = (("34", "16"), ("12", "15"), ("28", "11"))[number % 3]
        day = date.today() - timedelta(days=40 + number)
        app.promo_data.results.learn(code, name, [Past(day, day + timedelta(days=1), Decimal(price), Decimal(10), Decimal(sold), Decimal("11.5"), normal=Decimal(20))])
    view.results()
    window = _find(view, ResultsWindow)
    window.tree.selection_set(next(iter(window.rows)))
    window._toggle(next(iter(window.rows)))
    shot("super-200-resultados")
    window.destroy()
    pages(view.made)[0].save(out / "super-200-folha.png")
    from srstudio.core.models import Product
    from srstudio.posters import verify
    from srstudio.products.ciss import Deal, Hit
    from srstudio.products.club import Discount

    class Offers(Store):
        def ready(self):
            return True

        def offer(self, code, name=""):
            return Hit(code, code, name, True), Deal(date(2026, 12, 31), date(2027, 1, 1), Decimal("15.90"))

    class Members(Club):
        def find(self, code):
            return Discount("1", "", code, Decimal(20), Decimal("13.90"))

    view._keep = lambda: None
    names = [name for _ean, name in list(CATALOG.values())[:14]]
    items = [Product(code=str(7890000000000 + number), original_name=name, price="15,90" if number % 4 else "14,90", app_price="13,90" if number % 3 == 0 else None,
                     validity="31/12/2026 A 01/01/2027", source="promotion_workbook") for number, name in enumerate(names)]
    app.project.products.extend(items)
    app.project.settings["poster_queues"] = {"promotion": [item.id for item in items]}
    verify.keep(items, verify.look(Offers(), Members(), items))
    app.navigate("Promoções")
    shot("super-200-conferencia")
    from test_loja_toda_200 import GOODS, Link

    from srstudio.products.costs import Cost, CostReport

    app.costs.apply(CostReport([Cost(code, name, Decimal(1), Decimal(price), Decimal(0), True, section) for code, name, price, section in GOODS], "2026-12-20T08:00:00"))
    app.ciss = Link()
    app.ciss.now.update({"101": Decimal("26.90"), "201": Decimal("8.90"), "301": Decimal("42.00")})
    app._greens_desk = {"side": "store"}
    app.navigate("Verduras")
    from srstudio.app.greens_view import GreensView

    greens = _find(app, GreensView)
    greens.picker.update_from_ciss()
    wait(lambda: not greens.picker.busy, 8)
    shot("super-200-loja-toda")
    assert CATALOG
    try:
        app.destroy()
    except tk.TclError:
        pass
    return 0


def _find(parent, kind):
    for child in parent.winfo_children():
        if isinstance(child, kind):
            return child
        if (found := _find(child, kind)) is not None:
            return found
    return None


if __name__ == "__main__":
    raise SystemExit(main())
