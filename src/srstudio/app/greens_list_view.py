"""Colar lista: a mensagem com as plaquinhas que faltam vira a lista pronta para imprimir (Beta 2.07)."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Iterable
from datetime import datetime
from pathlib import Path
from tkinter import messagebox, ttk

from srstudio.app.builder_view import ChooseProducts
from srstudio.app.ciss_login import ask_ciss
from srstudio.app.design import COLORS, FONT
from srstudio.app.fitting import wrap
from srstudio.app.greens_view import poster_of, printed_prices, units_right
from srstudio.app.ui_kit import Tooltip
from srstudio.diagnostics.day_panel import plural
from srstudio.diagnostics.error_log import explain
from srstudio.posters import manual
from srstudio.posters.manual import ManualPoster
from srstudio.products.ciss import Hit, bare
from srstudio.products.greens import Green, GreensBook
from srstudio.products.greens_list import MOST, Asked, ListReader, expand, parse
from srstudio.products.live import LiveShelf
from srstudio.products.match import Memory
from srstudio.products.shelf import ShelfBook

EXAMPLE = "Exemplo:\n\nBanana prata 2\nTomate\nLimão\nMamão formosa\n\nPode colar a mensagem do WhatsApp do jeito que veio."
CHOOSE = "Escolher..."


class GreensListPage(tk.Frame):
    """Duas partes no mesmo lugar: o texto colado e, depois de ler, a tabela com a quantidade de cada."""

    pick_note = "Cole a lista ao lado"

    def __init__(self, master: tk.Widget, book: GreensBook, shelves: ShelfBook, live: LiveShelf, memory: Path, desk: dict, *, on_change: Callable[[], None]) -> None:
        super().__init__(master, bg=COLORS.surface)
        self.book, self.shelves, self.live, self.desk, self.on_change = book, shelves, live, desk, on_change
        self.reader = desk.get("reader") or ListReader(book, shelves, live, Memory(memory))
        self.reader.book = book  # as correções de nome feitas na outra página valem aqui
        self.rows: list[Asked] = desk.setdefault("rows", [])
        self.busy = False
        self._typed = ""
        self._build_paste()
        self._build_table()
        if self.rows:
            self.reader.load()
        self._turn(writing=not self.rows)

    # ---- Colar -------------------------------------------------------------------
    def _button(self, master, text: str, command, style: str = "Toolbar.TButton", tip: str = "") -> ttk.Button:
        made = ttk.Button(master, text=text, style=style, command=command)
        if tip:
            Tooltip(made, tip)
        return made

    def _build_paste(self) -> None:
        self.paste_part = tk.Frame(self, bg=COLORS.surface)
        tk.Label(self.paste_part, text="Cole a lista das plaquinhas que faltam", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["body"], "bold"), anchor="w").pack(fill="x", padx=16, pady=(12, 2))
        about = tk.Label(self.paste_part, text="O programa acha cada verdura e busca o preço de agora no CISS. Se a pessoa escrever a quantidade, ela já vem.", bg=COLORS.surface,
                         fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w", justify="left")
        about.pack(fill="x", padx=16, pady=(0, 8))
        wrap(about)
        bottom = tk.Frame(self.paste_part, bg=COLORS.surface)
        bottom.pack(side="bottom", fill="x", padx=16, pady=(8, 12))
        self.read_button = self._button(bottom, "Ler a lista", self.read, "Primary.TButton")
        self.read_button.pack(side="right")
        self.paste_button = self._button(bottom, "Colar", self.paste, "Secondary.TButton", "Põe aqui o que você copiou, e já lê.")
        self.paste_button.pack(side="right", padx=8)
        self.back_button = self._button(bottom, "Voltar para a lista", lambda: self._turn(writing=False), "Ghost.TButton")
        self.paste_note = tk.Label(bottom, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w", justify="left")
        self.paste_note.pack(side="left", fill="x", expand=True)
        wrap(self.paste_note, least=120)
        self.text = tk.Text(self.paste_part, wrap="word", height=6, relief="flat", bd=0, highlightthickness=1, highlightbackground=COLORS.border, highlightcolor=COLORS.primary,
                            bg=COLORS.surface_alt, fg=COLORS.text, insertbackground=COLORS.text, font=(FONT["family"], 12), padx=12, pady=10, undo=True)
        self.text.pack(fill="both", expand=True, padx=16)
        self.text.insert("1.0", self.desk.get("text", ""))
        self.text.bind("<<Modified>>", self._wrote)
        self.text.bind("<Control-Return>", lambda _event: self.read() or "break")
        self.ghost = tk.Label(self.text, text=EXAMPLE, bg=COLORS.surface_alt, fg=COLORS.text_subtle, font=(FONT["family"], 12), justify="left", cursor="xterm")
        self.ghost.bind("<Button-1>", lambda _event: self.text.focus_set())
        self._wrote()

    def _wrote(self, _event=None) -> None:
        self.text.edit_modified(False)
        self.desk["text"] = written = self.text.get("1.0", "end").strip()
        self.ghost.place_forget() if written else self.ghost.place(x=0, y=0)
        self._paint_buttons()

    def paste(self) -> None:
        if self.busy:
            return
        try:
            copied = self.clipboard_get()
        except tk.TclError:
            copied = ""
        if not copied.strip():
            self._say("Não há texto copiado. Copie a mensagem e clique em Colar.", "warning")
            return
        self.text.delete("1.0", "end")
        self.text.insert("1.0", copied.strip())
        self._wrote()
        self.read()

    # ---- Tabela ---------------------------------------------------------------------
    def _build_table(self) -> None:
        self.table_part = tk.Frame(self, bg=COLORS.surface)
        top = tk.Frame(self.table_part, bg=COLORS.surface)
        top.pack(fill="x", padx=16, pady=(10, 6))
        self.new_button = self._button(top, "Outra lista", self.another, "Secondary.TButton", "Limpa e cola uma lista nova.")
        self.new_button.pack(side="right")
        self.edit_button = self._button(top, "Mudar o texto", lambda: self._turn(writing=True), tip="Volta ao texto colado. As quantidades e as escolhas continuam.")
        self.edit_button.pack(side="right", padx=6)
        self.again_button = self._button(top, "Atualizar preços", self.read, tip="Busca de novo os preços no CISS.")
        self.again_button.pack(side="right")
        self.title = tk.Label(top, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["body"], "bold"), anchor="w", justify="left")
        self.title.pack(side="left", fill="x", expand=True)
        self.note = tk.Label(self.table_part, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w", justify="left")
        self.note.pack(fill="x", padx=16, pady=(0, 6))
        wrap(self.note)

        bottom = tk.Frame(self.table_part, bg=COLORS.surface)
        bottom.pack(side="bottom", fill="x", padx=16, pady=(6, 12))
        self.all_buttons = []
        tk.Label(bottom, text="Todas com", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["small"])).pack(side="left", padx=(0, 6))
        for amount in (1, 2, 3, 4):
            made = self._button(bottom, str(amount), lambda number=amount: self.set_all(number), tip=f"{plural(amount, 'plaquinha', 'plaquinhas')} de cada")
            made.configure(width=3)
            made.pack(side="left", padx=(0, 4))
            self.all_buttons.append(made)
        self.change_button = self._button(bottom, "Trocar produto", lambda: self.choose(self._selected()), tip="Escolhe outro produto para esta linha. O programa lembra na próxima vez.")
        self.change_button.pack(side="right")

        place = tk.Frame(self.table_part, bg=COLORS.surface)
        place.pack(fill="both", expand=True, padx=16)
        columns = (("text", "Na lista", 130, True, "w"), ("name", "Produto no CISS", 190, True, "w"), ("price", "Preço", 104, False, "w"), ("less", "", 40, False, "center"),
                   ("amount", "Quantas", 74, False, "center"), ("more", "", 40, False, "center"))
        ttk.Style(self).configure("List.Treeview", rowheight=30)  # linhas altas: o − e o + são clicados
        self.tree = ttk.Treeview(place, style="List.Treeview", columns=[item[0] for item in columns], show="headings", height=6, selectmode="browse")
        for key, text, width, stretch, anchor in columns:
            self.tree.heading(key, text=text, anchor=anchor)
            self.tree.column(key, width=width, minwidth=min(width, 60), stretch=stretch, anchor=anchor)
        bar = ttk.Scrollbar(place, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("open", foreground=COLORS.warning)
        self.tree.tag_configure("off", foreground=COLORS.text_subtle)
        self.tree.bind("<ButtonRelease-1>", self._clicked)
        self.tree.bind("<Motion>", self._point)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._paint_buttons())
        self.tree.bind("<Key>", self._key)
        self.tree.bind("<Return>", lambda _event: self.choose(self._selected()) or "break")

    def _turn(self, *, writing: bool) -> None:
        """Mostra o texto ou a tabela."""
        self.writing = writing
        (self.table_part if writing else self.paste_part).pack_forget()
        (self.paste_part if writing else self.table_part).pack(fill="both", expand=True)
        self.back_button.pack(side="right", before=self.paste_note) if writing and self.rows else self.back_button.pack_forget()
        self.show()
        if writing:
            self.paste_note.configure(text="")
            self.text.focus_set()

    def _say(self, text: str, tone: str = "muted") -> None:
        for label in (self.note, self.paste_note):
            label.configure(text=text, fg={"danger": COLORS.danger, "warning": COLORS.warning, "success": COLORS.success}.get(tone, COLORS.text_muted))

    def green(self, row: Asked) -> Green | None:
        return self.reader.known.get(row.code)

    def show(self) -> None:
        kept, scrolled = self._selected(), self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        for index, row in enumerate(self.rows):
            item = self.green(row)
            values = (row.text, CHOOSE, "", "", "", "") if item is None else (
                row.text, item.name, f"R$ {manual.reais(item.price)} {'cada' if item.unit == 'UN' else item.unit.lower()}", "−", row.amount if row.amount or not row.printed else "Saiu", "+")
            self.tree.insert("", "end", iid=str(index), values=values, tags=("open",) if item is None else ("off",) if not row.amount else ())
        if kept and self.tree.exists(kept):
            self.tree.selection_set(kept)
        self.tree.yview_moveto(scrolled)
        self._paint()
        self.on_change()

    def _paint(self) -> None:
        ready = [row for row in self.rows if self.green(row) is not None]
        total = sum(row.amount for row in ready)
        at = self.live.at
        made = datetime.fromisoformat(at) if at else None
        when = "preço do relatório" if made is None else f"CISS {made:%H:%M}" if made.date() == datetime.now().date() else f"CISS de {made:%d/%m}"
        self.title.configure(text=f"{plural(total, 'plaquinha', 'plaquinhas')}  ·  {when}")
        self._paint_buttons()

    def _paint_buttons(self) -> None:
        if not hasattr(self, "tree"):
            return
        def state(button, on) -> None:
            button.state(["!disabled"] if on and not self.busy else ["disabled"])
        state(self.read_button, bool(self.desk.get("text")))
        state(self.change_button, bool(self._selected()))
        for button in (self.paste_button, self.back_button, self.new_button, self.edit_button, self.again_button, *self.all_buttons):
            state(button, True)
        self.text.configure(state="disabled" if self.busy else "normal")

    def set_busy(self, busy: bool) -> None:
        self.busy = busy
        self._paint_buttons()

    # ---- Ler --------------------------------------------------------------------------
    def read(self) -> None:
        """Lê o texto e busca os preços de agora. Sem o CISS, usa os últimos e avisa de quando são."""
        if self.busy:
            return
        asked, skipped = parse(self.desk.get("text", ""))
        if not asked:
            self._say("Não achei nenhuma verdura neste texto.", "warning")
            return
        before = list(self.rows)
        self.set_busy(True)
        self._say("Buscando os preços no CISS...")

        def work(tell):
            self.reader.refresh()
            return self.reader.read(asked, before, tell=tell)

        def done(rows: list[Asked]) -> None:
            self._done(rows, skipped)

        def failed(error: Exception) -> None:
            reason = explain("Verduras", error)
            rows = self.reader.read(asked, before, online=False)
            if not any(row.code for row in rows):
                self.set_busy(False)
                self._say(reason, "danger")
                return
            self._done(rows, skipped)
            self._say(f"{reason} Estes preços podem ter mudado: confira antes de imprimir.", "danger")

        def stop() -> None:
            self.set_busy(False)
            self._say("")

        ask_ciss(self, self.live.link, work, done, failed, stop, progress=self._say, name="sr-verduras-lista")

    def _done(self, rows: list[Asked], skipped: list[str]) -> None:
        self.set_busy(False)
        self.rows[:] = rows
        self.desk["reader"] = self.reader
        self._turn(writing=False)
        self._note(skipped)

    def _note(self, skipped: Iterable[str] = ()) -> None:
        waiting = [row.text for row in self.rows if self.green(row) is None]
        parts = [f"Falta escolher: {', '.join(waiting[:4])}{'...' if len(waiting) > 4 else ''}. Clique em Escolher."] if waiting else []
        skipped = list(skipped)
        if skipped:
            parts.append(f"Não usei: {'; '.join(skipped[:3])}{'...' if len(skipped) > 3 else ''}.")
        self._say(" ".join(parts) or "Confira os produtos e escolha quantas de cada. Depois é só imprimir.", "warning" if waiting else "muted")

    def another(self) -> None:
        if self.busy:
            return
        self.rows.clear()
        self.text.delete("1.0", "end")
        self._wrote()
        self._say("")
        self._turn(writing=True)

    # ---- Quantas ------------------------------------------------------------------------
    def _selected(self) -> str:
        chosen = self.tree.selection()
        return chosen[0] if chosen else ""

    def _point(self, event) -> None:
        """A mãozinha em cima do que se clica."""
        key = self.tree.identify_row(event.y)
        hand = key and (self.tree.identify_column(event.x) in ("#4", "#6") or self.green(self.rows[int(key)]) is None)
        self.tree.configure(cursor="hand2" if hand else "")

    def _clicked(self, event) -> None:
        key = self.tree.identify_row(event.y)
        if not key or self.busy or self.tree.identify_region(event.x, event.y) != "cell":
            return
        column = self.tree.identify_column(event.x)
        if self.green(self.rows[int(key)]) is None:
            self.choose(key)
        elif column in ("#4", "#6"):
            self.add(key, 1 if column == "#6" else -1)

    def _key(self, event) -> str | None:
        """Com a linha escolhida: + e − mudam, e o número digitado vira a quantidade."""
        key = self._selected()
        if not key or self.busy or self.green(self.rows[int(key)]) is None:
            return None
        if event.char in ("+", "="):
            self.add(key, 1)
        elif event.char == "-":
            self.add(key, -1)
        elif event.char.isdigit():
            self.set_amount(key, int(event.char))
        else:
            return None
        return "break"

    def add(self, key: str, step: int) -> None:
        self.set_amount(key, self.rows[int(key)].amount + step)

    def set_amount(self, key: str, amount: int) -> None:
        row = self.rows[int(key)]
        row.amount, row.printed = max(0, min(MOST, amount)), False
        self.show()

    def set_all(self, amount: int) -> None:
        for row in self.rows:
            row.amount, row.printed = amount, False
        self.show()

    # ---- Escolher -------------------------------------------------------------------------
    def search(self, text: str) -> list[Hit]:
        """O que a janela de escolher procura: as verduras e, se precisar, a loja toda."""
        return [Hit(item.code, "", item.name, True) for item in self.reader.search(text)]

    def choose(self, key: str) -> None:
        if not key or self.busy:
            return
        row = self.rows[int(key)]

        def done(codes: list[str]) -> None:
            if row not in self.rows or not codes:
                return
            twin = next((item for item in self.rows if item is not row and item.code == codes[0]), None)
            row.code = codes[0]
            self.reader.learn(row.text, codes[0])
            if twin is not None:  # já estava na lista com outro nome
                row.amount = max(row.amount, twin.amount)
                self.rows.remove(twin)
            self.show()
            self._note()

        options = [Hit(item.code, "", item.name, True) for code in row.options if (item := self.reader.known.get(code))]
        ChooseProducts(self, self, "" if bare(row.text) else row.text, options, [row.code] if row.code else [], done, single=True)

    # ---- Para a tela de imprimir --------------------------------------------------------------
    def chosen(self) -> list[tuple[Green, int]]:
        return [(item, row.amount) for row in self.rows if row.amount and (item := self.green(row)) is not None]

    def posters(self) -> list[ManualPoster]:
        return [] if self.writing else [poster_of(top, below, copies) for top, below, copies in expand(self.chosen())]

    def units_right(self, batch: Iterable[ManualPoster]) -> bool:
        waiting = [row.text for row in self.rows if self.green(row) is None]
        if waiting and not messagebox.askyesno("Falta escolher", f"Ainda não têm produto escolhido e não vão sair:\n\n{chr(10).join(waiting[:12])}\n\nContinuar sem {'ela' if len(waiting) == 1 else 'elas'}?",
                                               parent=self, default="no"):
            return False
        greens = [item for item, _amount in self.chosen()]
        if not units_right(self, self.book, greens, batch):
            return False
        for item in greens:
            item.doubt = False
        return True

    def printed(self, batch: Iterable[ManualPoster]) -> None:
        """O que saiu fica com zero, para não imprimir duas vezes; se precisar de mais, é só apertar +."""
        prices = printed_prices(batch)
        self.book.mark_printed(prices)
        codes = {code for code, _price in prices}
        for row in self.rows:
            if row.code in codes and row.amount:
                row.amount, row.printed = 0, True
        self.show()
        self._say(f"Pronto: {plural(len(codes), 'produto saiu', 'produtos saíram')} no papel. Se precisar de mais, aperte + na linha.", "success")


__all__ = ["GreensListPage"]
