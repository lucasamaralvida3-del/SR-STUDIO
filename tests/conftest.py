"""Cada teste que abre uma janela Tk precisa soltá-la na thread que a criou.

O programa tem uma janela só, do início ao fim. Nos testes são dezenas: se uma
janela fechada for recolhida pela memória durante um teste com threads, o Tcl
encerra o processo inteiro.
"""
from __future__ import annotations

import gc

import pytest

try:
    import tkinter
except ImportError:
    tkinter = None

_closed: list[int] = []

if tkinter is not None:
    _destroy = tkinter.Tk.destroy

    def _tracked_destroy(self) -> None:
        _closed.append(1)
        _destroy(self)

    tkinter.Tk.destroy = _tracked_destroy


@pytest.hookimpl(trylast=True)
def pytest_runtest_logfinish(nodeid, location) -> None:
    if _closed:
        _closed.clear()
        gc.collect()
