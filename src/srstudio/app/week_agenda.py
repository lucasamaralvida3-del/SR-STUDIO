"""Faixa da semana na tela inicial."""
from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from tkinter import messagebox, ttk

from srstudio.diagnostics.error_log import explain
from srstudio.app.components import card, pill
from srstudio.app.design import COLORS, FONT
from srstudio.graphics2.flyer_log import read_log
from srstudio.workflows.week_plan import DAYS, STATES, PlannedFlyer, build_agenda, load_plan, plan_path, save_plan, week_start


class WeekAgenda(tk.Frame):
    """Um cartão por encarte da semana; clicar leva ao próximo passo dele."""

    def __init__(self, master: tk.Widget, data_dir: Path, products: Callable[[], list], *, on_import: Callable[[], None],
                 on_open_studio: Callable[[], None], today: Callable[[], date] = date.today) -> None:
        super().__init__(master, bg=COLORS.bg)
        self.path = plan_path(data_dir)
        self.products = products
        self.on_import = on_import
        self.on_open_studio = on_open_studio
        self.today = today
        self.offset = 0
        self.items = []
        self.refresh()

    def refresh(self) -> None:
        for child in self.winfo_children():
            child.destroy()
        today = self.today()
        start = week_start(today) + timedelta(weeks=self.offset)
        plan = load_plan(self.path)
        self.items = build_agenda(plan, read_log(), self.products(), today, start)
        top = tk.Frame(self, bg=COLORS.bg)
        top.pack(fill="x", pady=(0, 7))
        end = start + timedelta(days=6)
        title = "Encartes desta semana" if not self.offset else "Encartes da próxima semana" if self.offset == 1 else "Encartes da semana"
        tk.Label(top, text=title, bg=COLORS.bg, fg=COLORS.text, font=(FONT["family"], 12, "bold")).pack(side="left")
        tk.Label(top, text=f"{start:%d/%m} a {end:%d/%m}", bg=COLORS.bg, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"])).pack(side="left", padx=10)
        for text, command in (("Editar", self._edit), ("Próxima", lambda: self._move(1)), ("Anterior", lambda: self._move(-1))):
            tk.Button(top, text=text, command=command, relief="flat", bd=0, padx=11, pady=5, cursor="hand2", bg=COLORS.primary_soft, fg=COLORS.text,
                      activebackground=COLORS.primary_soft_hover, activeforeground=COLORS.text,
                      font=(FONT["family"], FONT["small"])).pack(side="right", padx=(6, 0))
        row = tk.Frame(self, bg=COLORS.bg)
        row.pack(fill="x")
        if not self.items:
            box = card(row)
            box.pack(fill="x")
            tk.Label(box, text="Nenhum encarte combinado. Use Editar para montar a sua semana.", bg=COLORS.surface, fg=COLORS.text_muted,
                     font=(FONT["family"], FONT["small"])).pack(anchor="w", padx=16, pady=14)
            return
        for column, item in enumerate(self.items):
            row.columnconfigure(column, weight=1, uniform="agenda")
            self._card(row, item, item.day == today).grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 5, 0 if column == len(self.items) - 1 else 5))

    def _card(self, parent: tk.Widget, item, is_today: bool) -> tk.Frame:
        text, tone = STATES[item.state]
        box = card(parent)
        box.configure(cursor="hand2")
        if is_today:
            box.configure(highlightbackground=COLORS.primary, highlightthickness=2)
        head = tk.Frame(box, bg=COLORS.surface)
        head.pack(fill="x", padx=14, pady=(12, 4))
        day = f"{DAYS[item.day.weekday()]}, {item.day:%d/%m}" + (" (hoje)" if is_today else "")
        tk.Label(head, text=day, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["micro"], "bold")).pack(side="left")
        tk.Label(box, text=item.flyer.name, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 11, "bold"), anchor="w", justify="left",
                 wraplength=190).pack(fill="x", padx=14)
        line = tk.Frame(box, bg=COLORS.surface)
        line.pack(fill="x", padx=14, pady=(7, 3))
        pill(line, text, tone).pack(side="left")
        tk.Label(box, text=item.detail, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["micro"]), anchor="w", justify="left",
                 wraplength=190).pack(fill="x", padx=14, pady=(0, 12))

        def bind(widget: tk.Widget) -> None:
            widget.bind("<Button-1>", lambda _e: self._open(item))
            for child in widget.winfo_children():
                bind(child)
        bind(box)
        return box

    def _move(self, weeks: int) -> None:
        self.offset += weeks
        self.refresh()

    def _open(self, item) -> None:
        if item.state == "done":
            if item.folder and Path(item.folder).is_dir() and hasattr(os, "startfile"):
                os.startfile(item.folder)  # noqa: S606 - pasta que o próprio programa criou
            else:
                self.on_open_studio()
        elif item.state == "started":
            self.on_open_studio()
        else:
            self.on_import()

    # --------------------------------------------------------------- edição
    def _edit(self) -> None:
        dialog = tk.Toplevel(self)
        dialog.title("Encartes da semana")
        dialog.transient(self.winfo_toplevel())
        dialog.configure(bg=COLORS.surface)
        dialog.resizable(False, False)
        tk.Label(dialog, text="Quais encartes você faz toda semana?", bg=COLORS.surface, fg=COLORS.text,
                 font=(FONT["family"], 12, "bold")).pack(anchor="w", padx=20, pady=(18, 2))
        tk.Label(dialog, text="Use no nome as palavras do título da planilha, por exemplo: Quinta Filé.", bg=COLORS.surface, fg=COLORS.text_muted,
                 font=(FONT["family"], FONT["small"])).pack(anchor="w", padx=20, pady=(0, 10))
        body = tk.Frame(dialog, bg=COLORS.surface)
        body.pack(fill="x", padx=20)
        rows: list[tuple[tk.Frame, tk.StringVar, ttk.Combobox, list[str], str]] = []

        def add(flyer: PlannedFlyer) -> None:
            line = tk.Frame(body, bg=COLORS.surface)
            line.pack(fill="x", pady=3)
            name = tk.StringVar(value=flyer.name)
            ttk.Entry(line, textvariable=name, width=34).pack(side="left")
            day = ttk.Combobox(line, values=DAYS, state="readonly", width=11)
            day.current(flyer.weekday)
            day.pack(side="left", padx=8)
            entry = (line, name, day, flyer.campaigns, flyer.name)
            ttk.Button(line, text="Tirar", style="Toolbar.TButton", command=lambda: (rows.remove(entry), line.destroy())).pack(side="left")
            rows.append(entry)

        for flyer in load_plan(self.path):
            add(flyer)
        bottom = tk.Frame(dialog, bg=COLORS.surface)
        bottom.pack(fill="x", padx=20, pady=18)
        ttk.Button(bottom, text="Acrescentar encarte", command=lambda: add(PlannedFlyer("", 5))).pack(side="left")

        def save() -> None:
            # Nome trocado é outro encarte: deixa de valer a campanha ligada ao nome antigo.
            plan = [PlannedFlyer(name.get().strip(), day.current(), campaigns if name.get().strip() == old else [])
                    for _line, name, day, campaigns, old in rows if name.get().strip()]
            try:
                save_plan(self.path, plan)
            except OSError as error:
                messagebox.showerror("Encartes da semana", f"Não consegui salvar.\n\n{explain('Encartes da semana', error)}", parent=dialog)
                return
            dialog.destroy()
            self.refresh()

        ttk.Button(bottom, text="Salvar", style="Primary.TButton", command=save).pack(side="right")
        ttk.Button(bottom, text="Cancelar", command=dialog.destroy).pack(side="right", padx=8)
        dialog.update_idletasks()
        root = self.winfo_toplevel()
        dialog.geometry(f"+{root.winfo_rootx() + max(0, (root.winfo_width() - dialog.winfo_reqwidth()) // 2)}+{root.winfo_rooty() + 120}")
        dialog.grab_set()
