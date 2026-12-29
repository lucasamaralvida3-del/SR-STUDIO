"""Loja toda: a lista do que mudou de preço em cada setor, dentro da aba Verduras (Beta 2.0)."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from srstudio.app.ciss_login import ask_ciss
from srstudio.app.design import COLORS, FONT
from srstudio.app.greens_view import GreensPicker
from srstudio.app.ui_kit import Tooltip
from srstudio.products.store_prices import EVERY


class StorePicker(GreensPicker):
    modes = (("changed", "Trocar na loja"), ("others", "Falta algum?"))
    whole = "changed"
    title_empty = "Preços da loja"
    nothing_live = "Importe uma vez o relatório 208, em PDF: ele traz os produtos e os setores.\nDepois é só clicar em Atualizar do CISS."
    nothing_found = "Nenhum produto com este nome para trocar."
    drop_text, drop_tip = "Já está certo", "A etiqueta desta loja já tem o preço novo: tira da lista, sem imprimir."
    update_tip = "Busca agora os preços do setor escolhido. Só consulta: não muda nada no CISS."

    def _build(self) -> None:
        super()._build()
        row = tk.Frame(self, bg=COLORS.surface)
        row.pack(fill="x", padx=16, pady=(0, 6), before=self.table)
        tk.Label(row, text="Setor", bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"], "bold")).pack(side="left", padx=(0, 8))
        self.sector = ttk.Combobox(row, state="readonly", font=(FONT["family"], FONT["body"]), width=30)
        self.sector.pack(side="left")
        self.sector.bind("<<ComboboxSelected>>", lambda _event: self.choose_sector(self.sector.get()))
        self.sector.bind("<MouseWheel>", lambda _event: "break")
        Tooltip(self.sector, "A consulta de um setor leva poucos segundos. A da loja inteira pode levar alguns minutos.")

    def reload(self) -> None:
        names = self.book.sectors(self.shelves)
        self.book.sector = self.desk.get("sector", EVERY) if self.desk.get("sector") in names else EVERY
        self.sector.configure(values=names)
        self.sector.set(self.book.sector)
        super().reload()

    def choose_sector(self, name: str) -> None:
        if self.busy:
            self.sector.set(self.book.sector)
            return
        self.desk["sector"] = name
        self.marks.clear()
        self.reload()
        self.marks.update(item.code for item in self.greens if item.changed)
        self.show()
        self.on_change()

    def set_busy(self, busy: bool) -> None:
        super().set_busy(busy)
        self.sector.configure(state="disabled" if busy else "readonly")

    def _ask(self, shown, done, failed, stop) -> None:
        def say(text: str) -> None:
            self.title.configure(text=text)
        ask_ciss(self, self.live.link, lambda tell: self.live.refresh(self.book, shown, tell), done, failed, stop, progress=say, name="sr-loja-ciss")

    @staticmethod
    def _state(item) -> str:
        return "Produto novo" if item.before is None else GreensPicker._state(item)

    def _quiet(self) -> str:
        return "Nada para trocar neste setor." if self.book.sector != EVERY else "Nada para trocar. Escolha um setor e clique em Atualizar do CISS."

    def drop(self) -> None:
        if (item := self._item(self._selected())) is not None and not self.busy:
            self.book.mark_printed([(item.code, item.price)])
            self._close_editor()
            self.reload()


__all__ = ["StorePicker"]
