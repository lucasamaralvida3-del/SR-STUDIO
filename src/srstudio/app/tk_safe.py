"""Um temporizador esquecido não pode chamar o botão errado.

O tkinter dá a cada função um nome feito do endereço dela na memória. Quando uma tela some com um ``after`` ainda marcado, o
endereço é reaproveitado, e o temporizador velho chamava a função nova que ficou com o mesmo nome: um clique que ninguém deu.
Aqui cada nome é único, e a tela que some leva junto os temporizadores dela.

O mesmo vale para o aviso de um campo que mudou (``trace_add``): ele segurava a tela inteira na memória depois de fechada. Cada
troca de aba deixava uma cópia para trás, e depois de horas o programa ficava pesado.

E o lixo de uma tela fechada (campos, imagens, letras) só é desfeito na linha da janela. O coletor de memória roda na linha que
estiver trabalhando; se era uma tarefa em segundo plano, ela pedia à janela para apagar o campo e ficava esperando, enquanto a
janela esperava por ela: o SR Studio travava de vez, sem erro nenhum. Aqui a tarefa só anota, e a janela apaga logo depois.
"""
from __future__ import annotations

import itertools
import threading
import tkinter as tk
import weakref
from collections import deque

_numbers = itertools.count(1)
_left: deque = deque()  # (como desfazer, objeto) que o coletor achou fora da linha da janela


def _undo_left() -> None:
    while _left:
        try:
            undo, thing = _left.popleft()
        except IndexError:
            return
        try:
            undo(thing)
        except Exception:  # noqa: BLE001 - a janela dele já fechou
            pass


def _undone_by_window(kind, window: int) -> None:
    undo = kind.__del__

    def __del__(self) -> None:  # noqa: N807
        if threading.get_ident() == window:
            undo(self)
        else:
            _left.append((undo, self))
    kind.__del__ = __del__


def _tcl_kinds() -> list:
    """O que o Python desfaz chamando a janela."""
    from tkinter import font
    kinds = [getattr(tk, name, None) for name in ("Variable", "Image")] + [getattr(font, "Font", None)]
    try:
        from PIL import ImageTk
        kinds += [ImageTk.PhotoImage, ImageTk.BitmapImage]
    except ImportError:
        pass
    return [kind for kind in kinds if hasattr(kind, "__del__")]


def install() -> bool:
    """Vale para o programa todo e pode ser chamado mais de uma vez."""
    misc = getattr(tk, "Misc", None)
    if misc is None or not all(hasattr(misc, name) for name in ("_register", "after", "destroy")) or not hasattr(tk, "CallWrapper"):
        return False
    if getattr(misc, "_sr_safe", False):
        return True
    after, destroy = misc.after, misc.destroy
    window = threading.get_ident()
    for kind in _tcl_kinds():
        _undone_by_window(kind, window)

    def register(self, func, subst=None, needcleanup=1):
        call = tk.CallWrapper(func, subst, self).__call__
        plain = getattr(func, "__func__", func)
        name = f"sr{next(_numbers)}_{id(call)}{getattr(plain, '__name__', '')}"
        self.tk.createcommand(name, call)
        if needcleanup:
            if self._tclCommands is None:
                self._tclCommands = []
            self._tclCommands.append(name)
        return name

    def safe_after(self, ms, func=None, *args):
        if func is None:
            return after(self, ms)
        pending = self.__dict__.setdefault("_sr_pending", set())
        mark: list[str] = []

        def run(*values):
            pending.difference_update(mark)
            if _left:
                _undo_left()
            return func(*values)
        run.__name__ = getattr(func, "__name__", type(func).__name__)
        mark.append(after(self, ms, run, *args))
        pending.add(mark[0])
        return mark[0]

    def safe_destroy(self):
        for waiting in self.__dict__.pop("_sr_pending", ()):
            try:
                self.tk.call("after", "cancel", waiting)
            except tk.TclError:
                pass
        for variable, mode, name in self.__dict__.pop("_sr_traces", ()):
            try:
                variable.trace_remove(mode, name)
            except tk.TclError:
                pass
        destroy(self)

    created, trace_add = tk.Variable.__init__, tk.Variable.trace_add

    def variable_created(self, master=None, value=None, name=None) -> None:
        created(self, master, value, name)
        self._sr_owner = weakref.ref(master) if master is not None else None

    def safe_trace(self, mode, callback):
        name = trace_add(self, mode, callback)
        owner = getattr(callback, "__self__", None)
        if not isinstance(owner, tk.Misc):
            owner = self._sr_owner() if getattr(self, "_sr_owner", None) else None
        if owner is not None:
            owner.__dict__.setdefault("_sr_traces", []).append((self, mode, name))
        return name

    tk.Variable.__init__, tk.Variable.trace_add = variable_created, safe_trace
    misc._register = misc.register = register
    misc.after = safe_after
    misc.destroy = safe_destroy
    misc._sr_safe = True
    return True


def idle_once(widget, func) -> None:
    """Como ``after_idle``, mas o mesmo ajuste pedido dez vezes seguidas roda uma vez só."""
    waiting = widget.__dict__.setdefault("_sr_idle", set())
    name = func.__name__
    if name in waiting:
        return
    waiting.add(name)

    def run() -> None:
        waiting.discard(name)
        func()
    widget.after_idle(run)


__all__ = ["idle_once", "install"]
