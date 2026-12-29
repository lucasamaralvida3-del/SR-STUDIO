#!/usr/bin/env python3
"""Beta 1.52: a janela Imprimir de Promoções e do Cartaz manual (folhas A4 e A5, confirmação e bandejas), com uma impressora de mentira."""
from __future__ import annotations

import argparse
import os
import shutil

os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")
import struct
import sys
import threading
import tkinter as tk
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))
SAMSUNG = "Samsung M332x 382x 402x Series"
TRAYS = [(15, "Seleção automática"), (1, "Bandeja 1"), (4, "Bandeja multi-uso"), (5, "Alimentação manual")]


def fake_driver(printing, trays: list[tuple[int, str]]) -> None:
    """Responde como o driver: guarda o papel e a bandeja pedidos."""
    def devmode(_printer: str, saved: bytes = b"") -> bytes:
        raw = bytearray(228)
        struct.pack_into("<HH", raw, 68, 220, 8)
        return saved or bytes(raw)
    printing.available = lambda: True
    printing.printers = lambda: [SAMSUNG, "Microsoft Print to PDF"]
    printing.default_printer = lambda: SAMSUNG
    printing._printer_devmode = devmode
    printing.trays = lambda _printer: trays
    printing.offers = lambda _printer, _paper: True


def watch(seconds: int) -> None:
    """Se a tela travar, a conferência diz onde parou em vez de esperar o limite de tempo."""
    main_thread = threading.get_ident()

    def stuck() -> None:
        where = "".join(traceback.format_stack(sys._current_frames()[main_thread])[-8:])
        print("::error::Travou em " + ascii(where).replace("%", "%25"), flush=True)
        os._exit(3)
    timer = threading.Timer(seconds, stuck)
    timer.daemon = True
    timer.start()


def main() -> int:
    watch(240)
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    out = parser.parse_args().output_dir.resolve()
    home = out / "folhas152"
    shutil.rmtree(home, ignore_errors=True)
    home.mkdir(parents=True)
    os.environ.update(APPDATA=str(home), LOCALAPPDATA=str(home), HOME=str(home), USERPROFILE=str(home))
    import render_studio_shell
    from render_beta132_medidas import inspect
    render_studio_shell.bigger_screen()
    from PIL import ImageGrab

    from srstudio.app import professional, turbo_posters
    from srstudio.app.print_window import PrintWindow
    from srstudio.app.trays_view import TraysWindow
    from srstudio.posters import printing
    fake_driver(printing, TRAYS)
    app = turbo_posters.SRStudioTurboPosters()
    broken: list[str] = []
    tight: list[str] = []
    app.report_callback_exception = lambda kind, error, _trace: broken.append(f"{kind.__name__}: {error}")

    def settle(milliseconds: int) -> None:
        app.after(milliseconds, app.quit)
        app.mainloop()

    def shot(name: str, window: tk.Misc | None = None) -> None:
        if window is not None:
            window.attributes("-topmost", True)
            window.lift()
        settle(700)
        tight.extend(f"{name}: {problem}" for problem in dict.fromkeys(inspect(window or app)))
        x, y = app.winfo_rootx(), app.winfo_rooty()
        ImageGrab.grab((x, y, x + app.winfo_width(), y + app.winfo_height())).save(out / f"beta-152-{name}.png")

    app.set_setting(opening_animation=False)
    app.attributes("-topmost", True)
    professional._show_splash(app)
    settle(2000)
    sent: list[printing.PrinterChoice] = []
    for theme, wide, tall in (("light", 1366, 690), ("dark", 1366, 690), ("light", 1024, 600)):
        app.set_ui_theme(theme)
        app.geometry(f"{wide}x{tall}+0+0")
        app.navigate("Promoções")
        settle(500)
        name = f"{'escuro' if theme == 'dark' else 'claro'}-{wide}"
        window = PrintWindow(app, home, "12 plaquinhas", sent.append)
        settle(400)
        window.pages["A5"].light(True)
        shot(f"folhas-{name}", window)
        for paper in ("A5", "A4"):
            window.choose(paper)
            shot(f"confirmar-{paper}-{name}", window)
            window.show("sheets")
        window.open_trays()
        trays = next(child for child in window.winfo_children() if isinstance(child, TraysWindow))
        shot(f"bandejas-{name}", trays)
        trays.destroy()
        window.destroy()
    app.navigate("Cartaz manual")
    settle(500)
    window = PrintWindow(app, home, "3 cartazes", sent.append, area="Cartaz manual")
    settle(400)
    shot("manual", window)
    window.destroy()
    fake_driver(printing, [(257, "Cassete A"), (258, "Cassete B")])
    window = PrintWindow(app, home, "1 cartaz", sent.append, area="Cartaz manual")
    settle(400)
    shot("sem-reconhecer", window)
    window.choose("A5")
    trays = next(child for child in window.winfo_children() if isinstance(child, TraysWindow))
    shot("escolher-bandeja", trays)
    if sent:
        broken.append("imprimiu sem confirmar")
    print("APERTADO:", len(tight), *(ascii(item) for item in tight), sep="\n    ", flush=True)
    print("ERROS:", len(broken), *(ascii(item) for item in broken), sep="\n    ", flush=True)
    os._exit(1 if broken else 0)


if __name__ == "__main__":
    raise SystemExit(main())
