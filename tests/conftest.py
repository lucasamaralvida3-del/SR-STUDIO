"""Cada teste que abre uma janela Tk precisa soltá-la na thread que a criou.

O programa tem uma janela só, do início ao fim. Nos testes são dezenas: se uma
janela fechada for recolhida pela memória durante um teste com threads, o Tcl
encerra o processo inteiro.
"""
from __future__ import annotations

import gc
import os
import threading
import time
import traceback

import pytest

try:
    import tkinter
except ImportError:
    tkinter = None

# O programa pede login ao abrir; os testes que abrem o SR Studio inteiro pulam a tela (só funciona fora do instalado).
os.environ.setdefault("SR_STUDIO_SKIP_LOGIN", "1")

if os.name == "nt":
    # No Estúdio, o Qt com tela liga o COM na thread principal e só desliga ao sair. O "offscreen" dos testes não liga: uma janela Tk que ligava e
    # desligava deixava solto o atalho que o Qt guarda para o idioma do Windows, e a próxima janela do Estúdio derrubava o Python inteiro.
    import ctypes

    ctypes.windll.ole32.OleInitialize(None)

_closed: list[int] = []

if tkinter is not None:
    _destroy = tkinter.Tk.destroy

    def _tracked_destroy(self) -> None:
        _closed.append(1)
        _destroy(self)

    tkinter.Tk.destroy = _tracked_destroy

    # Nas máquinas do GitHub, de vez em quando o Windows não deixa ler o init.tcl do próprio Python, e o teste caía antes de começar.
    _open = tkinter.Tk.__init__

    def _open_again(self, *args, **kwargs) -> None:
        for wait in (.5, 1.5, None):
            try:
                return _open(self, *args, **kwargs)
            except tkinter.TclError as exc:
                if wait is None or "Can't find a usable" not in str(exc):
                    raise
                time.sleep(wait)

    tkinter.Tk.__init__ = _open_again

    # O Tk só escreve no terminal o erro de um clique, e o teste passava. Um erro assim chegou à loja na 2.02.
    _clicks: list[str] = []

    def _noted(self, kind, value, trace) -> None:
        _clicks.append("".join(traceback.format_exception(kind, value, trace)))

    tkinter.Tk.report_callback_exception = _noted

    @pytest.fixture(autouse=True)
    def _no_error_in_a_click():
        _clicks.clear()
        yield
        found, _clicks[:] = list(_clicks), []
        assert not found, "Erro dentro de um clique ou aviso da tela:\n" + "\n".join(found[:3])


@pytest.hookimpl(trylast=True)
def pytest_runtest_logfinish(nodeid, location) -> None:
    if _closed:
        _closed.clear()
        for thread in threading.enumerate():  # a tarefa ainda segura a janela fechada e, ao acabar, a soltaria na thread dela
            if getattr(thread, "_sr_background", False):
                thread.join(10)
        gc.collect()


def pytest_terminal_summary(terminalreporter) -> None:
    """Na conferência do GitHub, o nome do teste que falhou aparece no resumo, sem abrir o registro inteiro."""
    if not os.environ.get("GITHUB_ACTIONS"):
        return
    for kind in ("failed", "error"):
        for report in terminalreporter.stats.get(kind, []):
            reason = str(getattr(getattr(report.longrepr, "reprcrash", None), "message", report.longrepr))[-600:]
            terminalreporter.write_line("::error::" + f"{report.nodeid}: {reason}".replace("%", "%25").replace("\r", "").replace("\n", "%0A"))
