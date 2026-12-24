"""Trabalho demorado fora da janela, com o resultado de volta na janela.

O Tk só pode ser usado pela thread que abriu a janela. Chamar ``after`` de outra
thread funciona quase sempre e às vezes trava ou perde o aviso, deixando a tela
presa em "verificando...". Aqui a outra thread só coloca o resultado numa fila;
quem mexe na tela é sempre a própria janela.
"""
from __future__ import annotations

import queue
import sys
import threading
from collections.abc import Callable
from typing import Any

POLL_MS = 70


class _Mailbox:
    def __init__(self, root) -> None:
        self.root = root
        self.items: queue.Queue[tuple[Any, Callable[[], None], bool]] = queue.Queue()
        self.pending = 0
        self.polling = False

    def watch(self) -> None:
        self.pending += 1
        if not self.polling:
            self.polling = True
            self.root.after(POLL_MS, self._poll)

    def _poll(self) -> None:
        while True:
            try:
                widget, action, last = self.items.get_nowait()
            except queue.Empty:
                break
            self.pending -= last
            try:
                alive = bool(widget.winfo_exists())
            except Exception:  # noqa: BLE001 - a tela já foi fechada
                alive = False
            if alive:
                try:
                    action()
                except Exception:  # noqa: BLE001 - um aviso com erro não pode parar os próximos
                    self.root.report_callback_exception(*sys.exc_info())
        if self.pending > 0:
            self.root.after(POLL_MS, self._poll)
        else:
            self.polling = False


def run_background(widget, work: Callable[..., Any], done: Callable[[Any], None],
                   failed: Callable[[Exception], None] | None = None, *,
                   progress: Callable[[Any], None] | None = None, name: str = "sr-background") -> threading.Thread:
    """Chame da janela. ``work`` roda fora dela; ``done`` ou ``failed`` rodam nela, se ainda existir.

    Com ``progress``, ``work`` recebe uma função para avisar o andamento.
    """
    root = widget._root()
    mailbox = root.__dict__.get("_sr_mailbox")
    if mailbox is None:
        mailbox = root._sr_mailbox = _Mailbox(root)
    mailbox.watch()

    def run() -> None:
        try:
            if progress is None:
                result = work()
            else:
                result = work(lambda value: mailbox.items.put((widget, lambda: progress(value), False)))
        except Exception as exc:  # noqa: BLE001 - o erro volta para a tela
            error = exc
            mailbox.items.put((widget, lambda: failed(error) if failed else _raise(error), True))
        else:
            mailbox.items.put((widget, lambda: done(result), True))

    thread = threading.Thread(target=run, name=name, daemon=True)
    thread._sr_background = True  # segura a janela até acabar; os testes esperam por ela antes de trocar de janela
    thread.start()
    return thread


def _raise(error: Exception) -> None:
    raise error
