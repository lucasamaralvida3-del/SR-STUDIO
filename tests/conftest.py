"""Cada teste que abre uma janela Tk precisa soltá-la na thread que a criou.

O programa tem uma janela só, do início ao fim. Nos testes são dezenas: se uma
janela fechada for recolhida pela memória durante um teste com threads, o Tcl
encerra o processo inteiro.
"""
from __future__ import annotations

import gc
import os
import threading

import pytest

try:
    import tkinter
except ImportError:
    tkinter = None

# O programa pede login ao abrir; os testes que abrem o SR Studio inteiro pulam a tela (só funciona fora do instalado).
os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")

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
        for thread in threading.enumerate():  # a tarefa ainda segura a janela fechada e, ao acabar, a soltaria na thread dela
            if getattr(thread, "_sr_background", False):
                thread.join(10)
        gc.collect()
