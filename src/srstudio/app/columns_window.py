"""Apontar as colunas de uma planilha com outros nomes no cabeçalho (Beta 1.23)."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk

from srstudio.app.design import COLORS, FONT
from srstudio.importers.columns import FIELDS, UnknownColumns, learn

NONE = "Não tem"
ASKED = ("name", "promo_price", "app_price", "retail_price", "unit", "code", "limit")


def choices_problem(choices: dict[str, str]) -> str:
    """O que falta para dar para importar; vazio quando está bom."""
    if not choices.get("name"):
        return "Escolha a coluna do produto."
    if not (choices.get("promo_price") or choices.get("app_price")):
        return "Escolha a coluna do preço da promoção ou do preço do Clube."
    used = [header for header in choices.values() if header]
    if len(used) != len(set(used)):
        return "A mesma coluna está em dois lugares."
    return ""


class ColumnsWindow(tk.Toplevel):
    """``done()`` roda depois de guardar: a importação recomeça e já entende a planilha."""

    def __init__(self, parent, unknown: UnknownColumns, done: Callable[[], None]) -> None:
        super().__init__(parent)
        self.unknown, self.done = unknown, done
        self.title("SR Studio · Colunas da planilha")
        self.transient(parent)
        self.resizable(False, False)
        self.configure(bg=COLORS.surface)
        body = tk.Frame(self, bg=COLORS.surface, padx=30, pady=24)
        body.pack()
        tk.Label(body, text="Quais são as colunas?", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 17, "bold")).pack(anchor="w")
        tk.Label(body, text=f"Esta planilha usa outros nomes (aba “{unknown.sheet}”, linha {unknown.row}). Aponte uma vez: o SR Studio lembra nas próximas.",
                 bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], 10), wraplength=440, justify="left").pack(anchor="w", pady=(4, 16))
        rows = tk.Frame(body, bg=COLORS.surface)
        rows.pack(fill="x")
        rows.columnconfigure(1, weight=1)
        known = dict(unknown.known)
        self.picked = {}
        for number, field in enumerate(ASKED):
            tk.Label(rows, text=FIELDS[field], bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 10, "bold"), anchor="w").grid(
                row=number, column=0, sticky="w", pady=5, padx=(0, 18))
            self.picked[field] = tk.StringVar(value=known.get(field, NONE))
            ttk.Combobox(rows, textvariable=self.picked[field], values=[NONE, *unknown.headers], state="readonly", width=34).grid(row=number, column=1, sticky="ew", pady=5)
        self.status = tk.StringVar()
        tk.Label(body, textvariable=self.status, bg=COLORS.surface, fg=COLORS.danger, font=(FONT["family"], 9, "bold"), wraplength=440, justify="left").pack(anchor="w", pady=(10, 0))
        buttons = tk.Frame(body, bg=COLORS.surface)
        buttons.pack(fill="x", pady=(10, 0))
        ttk.Button(buttons, text="Usar estas colunas", style="Primary.TButton", command=self._save).pack(side="left")
        ttk.Button(buttons, text="Cancelar", command=self.destroy).pack(side="left", padx=10)
        self.update_idletasks()
        x = parent.winfo_rootx() + max(0, (parent.winfo_width() - self.winfo_reqwidth()) // 2)
        y = parent.winfo_rooty() + max(0, (parent.winfo_height() - self.winfo_reqheight()) // 3)
        self.geometry(f"+{x}+{y}")
        self.bind("<Escape>", lambda _event: self.destroy())
        self.lift()

    def choices(self) -> dict[str, str]:
        return {field: "" if variable.get() == NONE else variable.get() for field, variable in self.picked.items()}

    def _save(self) -> None:
        choices = self.choices()
        problem = choices_problem(choices)
        if problem:
            self.status.set(problem)
            return
        learn({field: header for field, header in choices.items() if header})
        self.destroy()
        self.done()


__all__ = ["ColumnsWindow", "choices_problem"]
