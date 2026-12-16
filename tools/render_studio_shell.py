#!/usr/bin/env python3
"""Abre o SR Studio de verdade e fotografa as telas, para conferir a aparência."""
from __future__ import annotations

import argparse
import os
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
SCREENS = ("Início", "Promoções", "Atacado", "Central 5.0", "Biblioteca", "SR IA", "Configurações")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    root = args.output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    home = root / "home"
    home.mkdir(exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))

    from PIL import ImageGrab

    from srstudio.app import advanced_posters, cartazes_productivity, turbo_posters
    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    app = turbo_posters.SRStudioTurboPosters()
    app.geometry("1440x860+0+0")
    app.attributes("-topmost", True)
    jobs = [(name, theme) for theme in ("light", "dark") for name in SCREENS]
    failures: list[str] = []

    def settle(milliseconds: int) -> None:
        done = app.tk.call  # mantém a janela viva enquanto os agendamentos rodam
        flag = []
        app.after(milliseconds, lambda: flag.append(done))
        while not flag:
            app.update()

    settle(1500)
    for number, (name, theme) in enumerate(jobs):
        try:
            app.set_ui_theme(theme)
            app.navigate(name)
            settle(900)
            x, y = app.winfo_rootx(), app.winfo_rooty()
            image = ImageGrab.grab((x, y, x + app.winfo_width(), y + app.winfo_height()))
            image.convert("RGB").save(root / f"shell-{theme}-{number:02d}.png")
        except Exception:  # noqa: BLE001 - a próxima tela ainda deve ser fotografada
            failures.append(f"{name} ({theme})\n{traceback.format_exc()}")
    print("\n".join(failures) or "Todas as telas abriram.")
    app.destroy()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
