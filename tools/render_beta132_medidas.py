#!/usr/bin/env python3
"""Beta 1.32: cada tela do programa em três tamanhos de janela. Aponta botão fora da vista e palavra cortada."""
from __future__ import annotations

import argparse
import os

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
import sys
import tkinter as tk
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
CLICKS = ("Button", "TButton", "Entry", "TEntry", "TCombobox", "Checkbutton", "TCheckbutton", "Radiobutton", "TRadiobutton", "Spinbox", "TSpinbox", "Menubutton", "TMenubutton")


def words(widget) -> str:
    for option in ("text", "label"):
        try:
            text = str(widget.cget(option) or "").strip()
        except tk.TclError:
            text = ""
        if text:
            return text.replace("\n", " ")[:40]
    kept = getattr(widget, "text", None) or getattr(widget, "_text", None) or getattr(widget, "label", None)
    return str(kept).replace("\n", " ")[:40] if isinstance(kept, str) and kept else ""


def inspect(top) -> list[str]:
    """O que a pessoa não alcança: sem espaço, atrás da borda ou com a palavra cortada."""
    problems: list[str] = []

    def look(widget, box, rolls: bool) -> None:
        for child in widget.winfo_children():
            if isinstance(child, (tk.Toplevel, tk.Menu)):
                continue
            kind, name = child.winfo_class(), words(child)
            clickable = kind in CLICKS or bool(child.bind("<Button-1>") or child.bind("<ButtonRelease-1>"))
            if not child.winfo_ismapped():
                if clickable and child.winfo_manager() in ("pack", "grid", "place") and widget.winfo_viewable() and widget.winfo_height() > 1 and widget.winfo_width() > 1:
                    problems.append(f"sem espaço: {kind} {name!r}")
                continue
            left, up = child.winfo_rootx(), child.winfo_rooty()
            right, down = left + child.winfo_width(), up + child.winfo_height()
            seen = (max(left, box[0]), max(up, box[1]), min(right, box[2]), min(down, box[3]))
            area = max(1, (right - left) * (down - up))
            part = max(0, seen[2] - seen[0]) * max(0, seen[3] - seen[1]) / area
            if clickable and not rolls and part < .6 and area > 60:
                problems.append(f"fora da vista {part:.0%}: {kind} {name!r}")
            if clickable and child.winfo_height() < child.winfo_reqheight() * .75:
                problems.append(f"espremido {child.winfo_height()}/{child.winfo_reqheight()}: {kind} {name!r}")
            if name and kind in ("Label", "TLabel", "Button", "TButton", "Checkbutton", "TCheckbutton") and child.winfo_reqwidth() > child.winfo_width() + 4 and child.winfo_width() > 1:
                problems.append(f"cortado {child.winfo_width()}/{child.winfo_reqwidth()}: {kind} {name!r}")
            moves = isinstance(child, tk.Canvas) and bool(str(child.cget("yscrollcommand")) or str(child.cget("scrollregion")))
            look(child, (left, up, right, down) if moves or rolls else seen, rolls or moves)
    look(top, (top.winfo_rootx(), top.winfo_rooty(), top.winfo_rootx() + top.winfo_width(), top.winfo_rooty() + top.winfo_height()), False)
    return problems


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    out = parser.parse_args().output_dir.resolve()
    home = out / "medidas132"
    home.mkdir(parents=True, exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    import render_studio_shell
    render_studio_shell.bigger_screen()
    from PIL import ImageGrab

    from srstudio import access
    from srstudio.app import advanced_posters, cartazes_productivity, professional, turbo_posters
    from srstudio.core.models import Product
    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    app = turbo_posters.SRStudioTurboPosters()

    def settle(milliseconds: int) -> None:
        app.after(milliseconds, app.quit)
        app.mainloop()
    app.set_setting(opening_animation=False)
    app.attributes("-topmost", True)
    professional._show_splash(app)
    settle(2500)
    access.use(access.Person("lucas", "Lucas", "owner", access.permissions_of("owner")))
    app._paint_person()
    day = "24/12/2026"
    app.project.products.extend(Product(id=str(n), code=str(100 + n), original_name=f"PRODUTO DE NOME COMPRIDO NUMERO {n} 500G", price=str(4 + n) + ".99", validity=day, metadata={"promotion_type": 1}) for n in range(14))
    app.project.settings["poster_queues"] = {"promotion": [str(n) for n in range(14)], "wholesale": [str(n) for n in range(6)]}
    total = 0
    pages = ["Início", "Promoções", "Atacado", "Cartaz manual", "Banco de Produtos", "Banco de Imagens", "Planilhas", "Modelos", "Central 5.0", "Configurações"]
    app.minsize(1024, 600)  # como em uma tela pequena
    plain = float(app.tk.call("tk", "scaling"))
    for wide, tall, zoom in ((1280, 660, 1), (1366, 690, 1), (1920, 1000, 1), (1920, 1000, 1.25), (1920, 1000, 1.5)):
        app.tk.call("tk", "scaling", plain * zoom)  # o Windows em 125% ou 150%: a letra cresce, a janela não
        if os.name == "nt":
            app.state("normal")
        app.geometry(f"{wide}x{tall}+0+0")
        settle(500)
        for name in pages:
            try:
                app.navigate(name)
                settle(900)
                found = list(dict.fromkeys(inspect(app)))
            except Exception:  # noqa: BLE001
                traceback.print_exc()
                found = ["a tela não abriu"]
            total += len(found)
            print(f"{wide}x{tall} {zoom:.0%} real {app.winfo_width()}x{app.winfo_height()} {ascii(name)}: {len(found)}", *(ascii(item) for item in found[:14]), sep="\n    ", flush=True)
            if wide == 1280 or zoom == 1.5:
                x, y = app.winfo_rootx(), app.winfo_rooty()
                slug = "".join(char for char in name.lower() if char.isascii() and char.isalnum())
                ImageGrab.grab((x, y, x + app.winfo_width(), y + app.winfo_height())).save(out / f"noite-132-m{wide}-{slug}.png")
    print("MEDIDAS:", total, flush=True)
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    raise SystemExit(main())
