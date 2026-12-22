"""Janela do SR Studio: sempre aberta na tela inteira (Beta 1.20)."""
from __future__ import annotations

import tkinter as tk


def maximize(window: tk.Misc) -> bool:
    """Maximiza de verdade, com a barra do Windows à vista. Fora do Windows usa o atributo do X11."""
    try:
        window.state("zoomed")
        return True
    except tk.TclError:
        pass
    try:
        window.attributes("-zoomed", True)
        return True
    except tk.TclError:
        return False


def show_maximized(window: tk.Misc) -> None:
    """Mostra a janela escondida já maximizada e na frente."""
    try:
        window.deiconify()
        maximize(window)
        window.lift()
        window.focus_force()
    except tk.TclError:
        pass
