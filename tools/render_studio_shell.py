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
