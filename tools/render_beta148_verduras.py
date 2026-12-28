#!/usr/bin/env python3
"""Beta 1.48: a aba Verduras e o "Meio a meio" do Cartaz manual, em três tamanhos de janela. Aponta o que ficou fora da vista."""
from __future__ import annotations

import argparse
import os
import shutil

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

OLD = {"101": ("VAGEM KG", "12,90"), "102": ("JILO KG", "8,99"), "103": ("PIMENTAO VERDE KG", "7,98"), "104": ("TOMATE LONGA VIDA KG", "6,49"),
       "105": ("BATATA INGLESA KG", "4,99"), "106": ("CEBOLA NACIONAL KG", "3,99"), "107": ("CENOURA KG", "5,49"), "108": ("ALFACE CRESPA UN", "2,99"),
       "109": ("ABOBORA CABOTIA KG", "3,49"), "110": ("QUIABO KG", "13,90"), "111": ("PEPINO JAPONES KG", "5,99"), "112": ("CHUCHU KG", "3,29"),
       "113": ("MANDIOCA KG", "4,79"), "114": ("REPOLHO VERDE KG", "3,19"), "115": ("BETERRABA KG", "4,59"), "200": ("BATATA PALHA YOKI 105G", "9,99"),
       "201": ("ARROZ TIO JOAO 5KG", "29,90"), "202": ("OVO BRANCO C/30", "19,90")}
NEW = {"101": "14,78", "104": "7,99", "105": "3,99", "110": "11,90", "112": "4,49"}


def report(prices: dict[str, str], when: str):
    from srstudio.products.costs import Cost, CostReport
    rows = [Cost(code, name, Decimal("1"), Decimal(prices.get(code, price).replace(",", ".")), Decimal("0")) for code, (name, price) in OLD.items()]
    return CostReport(rows, when)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    out = parser.parse_args().output_dir.resolve()
    home = out / "verduras148"
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True, exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    import render_studio_shell
    from render_beta132_medidas import inspect
    render_studio_shell.bigger_screen()
    from PIL import ImageGrab

    from srstudio import access
    from srstudio.app import professional, turbo_posters
    app = turbo_posters.SRStudioTurboPosters()
    broken: list[str] = []  # erro de verdade: a conferência falha
    tight: list[str] = []  # fora da vista ou cortado: só aponta
    app.report_callback_exception = lambda kind, error, trace: broken.append(f"{kind.__name__}: {error}")

    def settle(milliseconds: int) -> None:
        app.after(milliseconds, app.quit)
        app.mainloop()

    def find(kind, where=None):
        for child in (where or app).winfo_children():
            if type(child).__name__ == kind:
                return child
            if (inner := find(kind, child)) is not None:
                return inner
        return None

    def shot(name: str) -> None:
        settle(700)
        for problem in dict.fromkeys(inspect(app)):
            tight.append(f"{name}: {problem}")
        x, y = app.winfo_rootx(), app.winfo_rooty()
        ImageGrab.grab((x, y, x + app.winfo_width(), y + app.winfo_height())).save(out / f"beta-148-{name}.png")

    app.set_setting(opening_animation=False)
    app.attributes("-topmost", True)
    professional._show_splash(app)
    settle(2000)
    access.use(access.Person("lucas", "Lucas", "owner", access.permissions_of("owner")))
    app._paint_person()
    app.minsize(1024, 600)

    app.geometry("1366x690+0+0")
    app.navigate("Verduras")
    shot("vazia")
    app.costs.apply(report({}, "2026-12-21T08:00:00"))
    app.costs.apply(report(NEW, "2026-12-28T07:40:00"))
    for wide, tall in ((1366, 690), (1280, 660), (1920, 1000)):
        app.geometry(f"{wide}x{tall}+0+0")
        app.navigate("Verduras")
        shot(f"verduras-{wide}")
        app.navigate("Cartaz manual")
        view = find("ManualPosterView")
        view.choose("half")
        view.picker.choose_mode("all")
        for code in ("101", "102", "103"):
            if code not in view.picker.marks:
                view.picker._toggle(code)
        shot(f"manual-{wide}")
    view.picker.tree.selection_set("110")
    view.picker._place(True)
    view.picker.tree.selection_set("108")
    view.picker._place(False)
    view.add()
    shot("manual-com-lista")
    app.navigate("Verduras")
    greens = find("GreensView")
    greens.picker.tree.selection_set("104")
    greens.picker.edit()
    shot("corrigir")
    greens.picker.choose_mode("others")
    greens.picker.search.set("ovo")
    shot("falta-alguma")
    app.geometry("1366x690+0+0")
    app.navigate("Início")
    shot("inicio")
    app._greens_desk["mode"] = "all"
    app.set_ui_theme("dark")
    app.navigate("Verduras")
    shot("escuro")
    app.navigate("Cartaz manual")
    find("ManualPosterView").choose("half")
    shot("escuro-manual")
    print("APERTADO:", len(tight), *(ascii(item) for item in tight), sep="\n    ", flush=True)
    print("ERROS:", len(broken), *(ascii(item) for item in broken), sep="\n    ", flush=True)
    os._exit(1 if broken else 0)


if __name__ == "__main__":
    raise SystemExit(main())
