"""Tela que rola quando não cabe. Em monitor menor (ou com o Windows em 125%) o fim da tela ficava cortado, sem como chegar nele."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from srstudio.app.design import COLORS

OWN_WHEEL = {"Treeview", "Text", "Listbox", "TCombobox", "ComboboxPopdown", "TSpinbox", "Spinbox"}


class ScrollPage(tk.Frame):
    """Monte a tela em ``body``. Cabendo inteira, nada muda: sem barra, e o que estica continua esticando."""

    def __init__(self, master: tk.Widget) -> None:
        super().__init__(master, bg=COLORS.bg)
        self.canvas = tk.Canvas(self, bg=COLORS.bg, highlightthickness=0, bd=0, yscrollincrement=24)
        self.canvas.pack(fill="both", expand=True)
        self._holder = tk.Frame(self.canvas, bg=COLORS.bg)
        self._holder.columnconfigure(0, weight=1)
        self._holder.rowconfigure(0, weight=1)
        self.body = tk.Frame(self._holder, bg=COLORS.bg)
        self.body.grid(row=0, column=0, sticky="nsew")
        self._window = self.canvas.create_window((0, 0), window=self._holder, anchor="nw")
        self._bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self._bar.set)
        self.canvas.bind("<Configure>", self._fit)
        self._holder.bind("<Configure>", self._measure)
        root = self._root()
        if not getattr(root, "_sr_page_wheel", False):  # uma vez por janela: a roda procura a tela debaixo do mouse
            root._sr_page_wheel = True
            root.bind_all("<MouseWheel>", _wheel, add="+")

    def _fit(self, event) -> None:
        self.canvas.itemconfigure(self._window, width=event.width)
        self._holder.rowconfigure(0, minsize=event.height)
        self._measure()

    def _measure(self, _event=None) -> None:
        height = self._holder.winfo_reqheight()
        self.canvas.configure(scrollregion=(0, 0, self._holder.winfo_width(), height))
        if self.overflows():
            self._bar.place(relx=1, rely=0, relheight=1, anchor="ne")
        else:
            self._bar.place_forget()
            self.canvas.yview_moveto(0)

    def overflows(self) -> bool:
        return self._holder.winfo_reqheight() > self.canvas.winfo_height() + 1

    def turn(self, delta: int) -> None:
        if self.overflows():
            self.canvas.yview_scroll((-int(delta / 120) or (-1 if delta > 0 else 1)) * 3, "units")


def _wheel(event) -> None:
    try:
        if event.widget.winfo_class() in OWN_WHEEL:
            return
        widget = event.widget.winfo_containing(event.x_root, event.y_root)
        while widget is not None and not isinstance(widget, ScrollPage):
            if widget.winfo_class() in OWN_WHEEL:
                return
            widget = widget.master
        if widget is not None:
            widget.turn(event.delta)
    except (tk.TclError, AttributeError, KeyError):  # a lista de um seletor não é uma peça do tkinter
        return


__all__ = ["ScrollPage"]
