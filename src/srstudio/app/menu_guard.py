"""Trocar de tela com um menu aberto fechava o SR Studio na hora, sem aviso.

No Windows o menu do botão direito é do próprio sistema, e ele fica esperando a escolha. Se nessa hora uma tarefa que terminou
(uma planilha importada, por exemplo) desmonta a tela dona do menu, o sistema mexe em um menu que não existe mais e derruba o
programa. Aqui o menu é fechado primeiro, e a troca de tela acontece logo depois.
"""
from __future__ import annotations

import os

_IN_MENU = 0x4 | 0x8 | 0x10  # menu, menu da janela e menu solto


def _user32():
    import ctypes
    return ctypes.WinDLL("user32")


def menu_open() -> bool:
    """Chame da linha da janela."""
    if os.name != "nt":
        return False
    import ctypes
    from ctypes import wintypes

    class Info(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD), ("active", wintypes.HWND), ("focus", wintypes.HWND), ("capture", wintypes.HWND),
                    ("menu", wintypes.HWND), ("moving", wintypes.HWND), ("caret", wintypes.HWND), ("place", wintypes.RECT)]
    info = Info(size=ctypes.sizeof(Info))
    try:
        return bool(_user32().GetGUIThreadInfo(ctypes.WinDLL("kernel32").GetCurrentThreadId(), ctypes.byref(info))) and bool(info.flags & _IN_MENU)
    except OSError:
        return False


def close_menu() -> None:
    if os.name == "nt":
        _user32().EndMenu()


def after_menu(widget, again) -> bool:
    """``True`` quando havia um menu aberto: ele foi fechado, e ``again`` roda assim que o Windows terminar com ele."""
    if not menu_open():
        return False
    close_menu()
    widget.after(40, again)
    return True


__all__ = ["after_menu", "close_menu", "menu_open"]
