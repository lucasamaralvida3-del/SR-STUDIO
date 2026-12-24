#!/usr/bin/env python3
"""Abre o SR Studio de verdade e fotografa as telas, para conferir a aparência."""
from __future__ import annotations

import argparse
import os

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
SCREENS = ("Início", "Promoções", "Atacado", "Central 5.0", "Banco de Produtos", "Banco de Imagens", "Planilhas", "Modelos",
           "Validação", "Exportação", "Encartes Studio", "SR IA", "Configurações")
EXTRA = ("fotos: sem foto", "fotos: busca", "fotos: revisar")


def view_of(app):
    """A tela aberta no programa, por dentro da página que rola."""
    found = app.content.winfo_children()[0]
    while type(found).__name__ in ("ScrollPage", "Canvas", "Frame"):
        found = found.winfo_children()[0]
    return found


def bigger_screen() -> None:
    """O computador do CI abre em 1024x768; a janela do Studio não cabe nisso."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    class Mode(ctypes.Structure):
        _fields_ = [("name", wintypes.WCHAR * 32), ("spec", wintypes.WORD), ("driver", wintypes.WORD), ("size", wintypes.WORD),
                    ("extra", wintypes.WORD), ("fields", wintypes.DWORD), ("union", ctypes.c_byte * 16),
                    ("color", ctypes.c_short), ("duplex", ctypes.c_short), ("yres", ctypes.c_short), ("tt", ctypes.c_short),
                    ("collate", ctypes.c_short), ("form", wintypes.WCHAR * 32), ("logpixels", wintypes.WORD),
                    ("bits", wintypes.DWORD), ("width", wintypes.DWORD), ("height", wintypes.DWORD),
                    ("flags", wintypes.DWORD), ("frequency", wintypes.DWORD), ("rest", wintypes.DWORD * 8)]
    mode = Mode(size=ctypes.sizeof(Mode), fields=0x80000 | 0x100000, width=1920, height=1080)
    print("Resolução 1920x1080:", ctypes.windll.user32.ChangeDisplaySettingsW(ctypes.byref(mode), 0))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--themes", default="light,dark")
    args = parser.parse_args()
    root = args.output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    home = root / "home"
    home.mkdir(exist_ok=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))

    bigger_screen()
    from PIL import ImageGrab

    from srstudio.app import advanced_posters, cartazes_productivity, turbo_posters
    advanced_posters.base.PromotionPosterModule = cartazes_productivity.CartazesProductivityPromotionPosterModule
    advanced_posters.base.WholesalePosterModule = cartazes_productivity.CartazesProductivityWholesalePosterModule
    app = turbo_posters.SRStudioTurboPosters()
    app.geometry("1500x900+0+0")
    app.attributes("-topmost", True)
    jobs = [(name, theme) for theme in args.themes.split(",") for name in (*SCREENS, *EXTRA)]
    failures: list[str] = []

    def settle(milliseconds: int) -> None:
        app.after(milliseconds, app.quit)  # o mesmo laço do programa de verdade
        app.mainloop()

    def find(widget, kind):
        if type(widget).__name__ == kind:
            return widget
        return next((found for child in widget.winfo_children() if (found := find(child, kind))), None)

    def open_extra(name: str) -> None:
        if name.endswith("sem foto"):
            app.show_missing_photos()
            return
        app.navigate("Banco de Imagens")
        settle(1200)
        gallery = find(app, "StudioGalleryView")
        if name.endswith("busca"):
            gallery._search_for("cerveja")
            gallery._pick(3)
        else:
            gallery.on_review()

    from srstudio.core.models import Product
    app.project.products.extend(
        Product(code=str(100 + i), original_name=name, price=price)
        for i, (name, price) in enumerate((("ABACATE KG", "6.99"), ("PICANHA BOVINA KG", "59.90"), ("CERVEJA SKOL LATA 350ML", "3.49"),
                                           ("BISCOITO MARCA NOVA 90G", "2.99"), ("REFRIGERANTE SEM FOTO 2L", "7.49"))))
    settle(1500)
    for number, (name, theme) in enumerate(jobs):
        try:
            app.set_ui_theme(theme)
            open_extra(name) if name in EXTRA else app.navigate(name)
            settle(2200)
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
