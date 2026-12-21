#!/usr/bin/env python3
"""Beta 1.14: os botões Imprimir e Impressora... em Promoções e Atacado, e as impressoras que o Windows mostra."""
from __future__ import annotations

import argparse
import os

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    out = parser.parse_args().output_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    home = out / "home114"
    home.mkdir(exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))

    import render_studio_shell
    render_studio_shell.bigger_screen()
    from tkinter import ttk

    from PIL import ImageGrab

    from srstudio.app import advanced_posters, cartazes_productivity, turbo_posters
    from srstudio.posters import printing

    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    app = turbo_posters.SRStudioTurboPosters()
    app.geometry("1500x900+0+0")
    app.attributes("-topmost", True)
    failures: list[str] = []

    def settle(milliseconds: int) -> None:
        app.after(milliseconds, app.quit)
        app.mainloop()

    def buttons(widget) -> list[str]:
        found = [str(widget.cget("text"))] if isinstance(widget, ttk.Button) else []
        for child in widget.winfo_children():
            found += buttons(child)
        return found

    print("Impressoras neste Windows:", printing.printers(), "| padrão:", printing.default_printer(), flush=True)
    settle(1200)
    for name, slug in (("Promoções", "promocoes"), ("Atacado", "atacado")):
        app.navigate(name)
        settle(1800)
        texts = buttons(app.content)
        print(name, [text for text in texts if "mprim" in text], flush=True)
        if "Imprimir" not in texts or "Impressora..." not in texts:
            failures.append(f"{name}: faltam os botões Imprimir e Impressora...")
        if "Imprimir último PDF" in texts:
            failures.append(f"{name}: o botão antigo continua na tela")
        x, y = app.winfo_rootx(), app.winfo_rooty()
        ImageGrab.grab((x, y, x + app.winfo_width(), y + app.winfo_height())).save(out / f"imprimir-114-{slug}.png")
    print("\n".join(failures) or "Imprimir e Impressora... nas duas abas.", flush=True)
    app.destroy()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
