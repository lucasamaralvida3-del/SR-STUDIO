#!/usr/bin/env python3
"""Fotografa o menu lateral novo e a abertura animada do SR Studio, para conferir o visual."""
from __future__ import annotations

import argparse
import os

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    root = args.output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    home = root / "home110"
    home.mkdir(exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    try:
        from render_studio_shell import bigger_screen
        bigger_screen()
    except Exception:  # noqa: BLE001 - a foto sai menor, mas sai
        pass
    from PIL import ImageGrab

    from srstudio.app import advanced_posters, cartazes_productivity, turbo_posters
    from srstudio.app.shell_look import OPENING_MS, Opening

    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    app = turbo_posters.SRStudioTurboPosters()
    app.geometry("1500x900+0+0")
    app.attributes("-topmost", True)
    failures: list[str] = []

    def settle(milliseconds: int) -> None:
        app.after(milliseconds, app.quit)
        app.mainloop()

    def grab(widget, name: str) -> None:
        widget.update()
        x, y = widget.winfo_rootx(), widget.winfo_rooty()
        ImageGrab.grab((x, y, x + widget.winfo_width(), y + widget.winfo_height())).convert("RGB").save(root / f"{name}.png")

    settle(1500)
    for theme in ("light", "dark"):
        for name in ("Início", "Promoções", "Configurações"):
            try:
                app.set_ui_theme(theme)
                app.navigate(name)
                settle(1800)
                grab(app, f"tela-110-{theme}-{name.lower().replace('í', 'i').replace('õ', 'o').replace('ç', 'c')}")
            except Exception:  # noqa: BLE001
                failures.append(f"{name} ({theme})\n{traceback.format_exc()}")
    # Passar o mouse num item que não está aberto.
    try:
        app.navigate("Início")
        settle(600)
        app._nav_hover(app.nav_buttons["Biblioteca"], "Biblioteca", True)
        settle(300)
        grab(app.sidebar, "tela-110-menu-passando-o-mouse")
    except Exception:  # noqa: BLE001
        failures.append(f"hover\n{traceback.format_exc()}")

    try:
        app.attributes("-topmost", False)
        opening = Opening(app, "Beta 1.10", lambda: None)
        for ms in (150, 420, 820, 1120, 1450, 1800, OPENING_MS - 50):
            opening.draw(ms)
            settle(120)
            grab(opening.window, f"tela-110-abertura-{ms:04d}")
        opening.close()
    except Exception:  # noqa: BLE001
        failures.append(f"abertura\n{traceback.format_exc()}")
    print("\n".join(failures) or "Menu e abertura fotografados.")
    app.destroy()
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
