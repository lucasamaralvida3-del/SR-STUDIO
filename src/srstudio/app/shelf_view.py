"""Planilhas guardadas: achar uma oferta antiga e usar de novo (Beta 1.26)."""
from __future__ import annotations

import shutil
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from srstudio.app.components import card
from srstudio.app.design import COLORS, FONT
from srstudio.app.manual_poster_view import open_file
from srstudio.diagnostics.error_log import explain
from srstudio.importers.shelf import KINDS, Sheet, SheetShelf
from srstudio.posters.core import PosterKind


class ShelfView(tk.Frame):
    """``app`` é a janela do SR Studio: ela importa a planilha escolhida."""

    def __init__(self, master: tk.Widget, app, shelf: SheetShelf) -> None:
        super().__init__(master, bg=COLORS.bg)
        self.app, self.shelf = app, shelf
        self.rows: list[Sheet] = []
        panel = card(self)
        panel.pack(fill="both", expand=True)
        top = tk.Frame(panel, bg=COLORS.surface)
        top.pack(fill="x", padx=16, pady=(13, 8))
        tk.Label(top, text="Planilhas guardadas", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["section"], "bold")).pack(side="left")
        self.count = tk.Label(top, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]))
        self.count.pack(side="left", padx=(10, 0), pady=(4, 0))
        self.kinds = {"Todas": "", **{label: key for key, label in KINDS.items()}}
        self.kind = ttk.Combobox(top, values=list(self.kinds), state="readonly", width=12)
        self.kind.set("Todas")
        self.kind.pack(side="right")
        self.kind.bind("<<ComboboxSelected>>", lambda _event: self.refresh())
        self.query = tk.StringVar(self)
        entry = ttk.Entry(top, textvariable=self.query, width=30)
        entry.pack(side="right", padx=(0, 8))
        entry.bind("<KeyRelease>", lambda _event: self.refresh())
        tk.Label(top, text="Procurar", bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"])).pack(side="right", padx=(0, 6))

        bottom = tk.Frame(panel, bg=COLORS.surface)
        bottom.pack(side="bottom", fill="x", padx=16, pady=(9, 13))  # antes da tabela: em tela baixa quem encolhe é ela
        middle = tk.Frame(panel, bg=COLORS.surface)
        middle.pack(fill="both", expand=True, padx=16)
        columns = (("day", "Oferta de", 90, False), ("title", "Enunciado", 330, True), ("validity", "Validade", 170, False), ("products", "Produtos", 75, False),
                   ("kind", "Usada em", 90, False), ("name", "Arquivo", 230, True))
        self.table = ttk.Treeview(middle, columns=[item[0] for item in columns], show="headings", height=4, selectmode="browse")
        for key, title, width, stretch in columns:
            self.table.heading(key, text=title, anchor="w")
            self.table.column(key, width=width, minwidth=60, stretch=stretch, anchor="w")
        scroll = ttk.Scrollbar(middle, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.table.pack(side="left", fill="both", expand=True)
        self.table.bind("<<TreeviewSelect>>", lambda _event: self._enable())
        self.table.bind("<Double-1>", lambda _event: self._posters())

        self.buttons = [ttk.Button(bottom, text=text, style=style, command=command) for text, style, command in (
            ("Fazer os cartazes", "Primary.TButton", self._posters), ("Usar no encarte", "Secondary.TButton", self._flyer),
            ("Abrir", "Secondary.TButton", self._open), ("Salvar uma cópia", "Secondary.TButton", self._copy), ("Tirar da lista", "Ghost.TButton", self._remove))]
        for made in self.buttons:
            made.pack(side="left", padx=(0, 8))
        self.refresh()

    def refresh(self) -> None:
        self.rows = self.shelf.list(self.query.get(), self.kinds[self.kind.get()])
        self.table.delete(*self.table.get_children())
        for index, sheet in enumerate(self.rows):
            self.table.insert("", "end", iid=str(index), values=(f"{sheet.day:%d/%m/%Y}", sheet.title, sheet.validity, sheet.products or "", KINDS.get(sheet.kind, ""), sheet.name))
        asked = bool(self.query.get().strip()) or self.kind.get() != "Todas"
        self.count.configure(text=f"{len(self.rows)} encontrada{'s' if len(self.rows) != 1 else ''}" if asked or self.rows
                             else "A partir de agora, cada planilha importada fica aqui.")
        self._enable()

    def chosen(self) -> Sheet | None:
        picked = self.table.selection()
        return self.rows[int(picked[0])] if picked and int(picked[0]) < len(self.rows) else None

    def _enable(self) -> None:
        sheet = self.chosen()
        for made in self.buttons:
            made.state(["!disabled"] if sheet is not None else ["disabled"])
        if sheet is not None and Path(sheet.name).suffix.lower() == ".pdf":
            self.buttons[1].state(["disabled"])  # relatório do Atacado não monta encarte

    def _posters(self) -> None:
        if (sheet := self.chosen()) is None:
            return
        kind = PosterKind.WHOLESALE if sheet.kind == "wholesale" else PosterKind.PROMOTION
        self.app.navigate("Atacado" if kind == PosterKind.WHOLESALE else "Promoções")
        self.app._read_poster_source(kind, self.shelf.path(sheet))

    def _flyer(self) -> None:
        if (sheet := self.chosen()) is not None:
            self.app.import_campaign(self.shelf.path(sheet))

    def _open(self) -> None:
        if (sheet := self.chosen()) is None:
            return
        path = self.shelf.path(sheet)
        if not open_file(path):
            messagebox.showinfo("Planilhas guardadas", str(path), parent=self)

    def _copy(self) -> None:
        if (sheet := self.chosen()) is None:
            return
        target = filedialog.asksaveasfilename(parent=self, title="Salvar uma cópia", initialfile=sheet.name, defaultextension=Path(sheet.name).suffix)
        if target:
            try:
                shutil.copyfile(self.shelf.path(sheet), target)
            except (OSError, shutil.SameFileError) as exc:  # aberta no Excel, pendrive tirado, disco cheio
                messagebox.showerror("Salvar uma cópia", explain("Planilhas guardadas", exc), parent=self)
                return
            self.app.toast.show("Cópia salva.", "success")

    def _remove(self) -> None:
        sheet = self.chosen()
        if sheet is not None and messagebox.askyesno("Tirar da lista", f"Tirar “{sheet.title}” das planilhas guardadas?\n\nO arquivo original, na pasta de onde você "
                                                     "importou, não é apagado.", parent=self):
            self.shelf.remove(sheet)
            self.refresh()


__all__ = ["ShelfView"]
