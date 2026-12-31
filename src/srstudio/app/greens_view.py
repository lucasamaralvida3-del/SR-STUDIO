"""Verduras: os cartazes "Meio a meio" com os preços do CISS, pela consulta direta (Beta 1.53) ou pelo relatório 208 (Beta 1.48).

``GreensPicker`` é a lista de marcar; ela também aparece no Cartaz manual, embaixo do modelo "Meio a meio".
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable, Iterable
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from srstudio.app.background import run_background
from srstudio.app.ciss_login import ask_ciss
from srstudio.app.components import card
from srstudio.app.design import COLORS, FONT, LAYOUT
from srstudio.app.poster_output import PosterOutput
from srstudio.app.ui_kit import Tooltip
from srstudio.diagnostics.day_panel import plural
from srstudio.diagnostics.error_log import explain
from srstudio.posters import halves, live_preview, manual
from srstudio.posters.manual import ManualPoster
from srstudio.products.ciss import bare
from srstudio.products.greens import Green, GreensBook, fold
from srstudio.products.live import LiveShelf
from srstudio.products.shelf import Shelf, ShelfBook
from srstudio.products.store_prices import StoreBook

ON, OFF = "☑", "☐"
MODES = (("changed", "Mudou de preço"), ("all", "Todas"), ("others", "Falta alguma?"))


def posters_of(greens: Iterable[Green], *, repeat: bool = False, copies: int = 1) -> list[ManualPoster]:
    """As folhas "Meio a meio" dos produtos marcados, dois a dois."""
    return [poster_of(top, below, copies) for top, below in halves.pairs(greens, repeat=repeat)]


def poster_of(top: Green, below: Green, copies: int = 1) -> ManualPoster:
    poster = ManualPoster("half", name=top.name, price=manual.reais(top.price), unit=top.unit, code=top.code, copies=copies, repeat=below is top)
    if below is not top:
        poster.below_name, poster.below_price, poster.below_unit, poster.below_code = below.name, manual.reais(below.price), below.unit, below.code
    return poster


def units_right(parent: tk.Misc, book: GreensBook, greens: Iterable[Green], batch: Iterable[ManualPoster]) -> bool:
    """Antes do primeiro cartaz de um produto com unidade duvidosa, pergunta. O "sim" fica guardado."""
    unsure = {item.code for item in greens if item.doubt}
    found = {code: (name, unit) for code, name, unit, _price in parts_of(batch) if code in unsure}
    if not found:
        return True
    lines = [f"{name}: {'CADA' if unit == 'UN' else unit}" for name, unit in found.values()]
    more = f"\n... e mais {len(lines) - 14}" if len(lines) > 14 else ""
    if not messagebox.askyesno("Confira a unidade", "O relatório não diz se estes são por quilo ou por unidade. No cartaz vai sair assim:\n\n"
                               + "\n".join(lines[:14]) + more + "\n\nEstá certo? Se não, clique em Não e use Corrigir.", parent=parent):
        return False
    book.confirm((code, unit) for code, (_name, unit) in found.items())
    return True


def parts_of(batch: Iterable[ManualPoster]) -> list[tuple[str, str, str, str]]:
    """(código, nome, unidade, preço) de cada metade dos cartazes "Meio a meio"."""
    parts = []
    for poster in batch:
        if poster.spec.id == "half":
            parts.append((poster.code, poster.name, poster.unit, poster.price))
            if not poster.repeat:
                parts.append((poster.below_code, poster.below_name, poster.below_unit, poster.below_price))
    return parts


def printed_prices(batch: Iterable[ManualPoster]) -> list[tuple[str, Decimal]]:
    """(código, preço) de cada verdura que saiu num cartaz "Meio a meio"."""
    return [(code, amount) for code, _name, _unit, price in parts_of(batch) if code and (amount := manual.money(price)) is not None]


FONT_NOTE = "Prévia com uma letra parecida: a fonte Algerian, do modelo da loja, não está neste computador."


def font_right(parent: tk.Misc, batch: Iterable[ManualPoster]) -> bool:
    """O "Meio a meio" sai com a Algerian, a letra do arquivo original. Se ela falta neste computador, avisa antes de gastar papel."""
    if not any(item.spec.id == "half" for item in batch) or not halves.font_missing():
        return True
    return messagebox.askyesno("Falta a fonte do cartaz", "A fonte Algerian, a mesma do seu arquivo original, não foi encontrada neste computador. O cartaz pode sair "
                               "com outra letra.\n\nPara trazer: abra o PowerPoint com internet, escreva uma palavra e escolha Algerian na lista de fontes. "
                               "O Office baixa sozinho. Depois volte aqui.\n\nGerar assim mesmo?", parent=parent, default="no")


class GreensPicker(tk.Frame):
    """A lista das verduras do 208, para marcar quais viram cartaz."""

    modes = MODES
    pick_note = "Marque os produtos na lista"
    whole = "all"  # a lista completa, para onde a tela vai quando nada mudou
    title_empty = "Verduras da loja"
    nothing_live = "Clique em Atualizar do CISS para buscar as verduras da loja.\nSem rede, use o relatório 208 em PDF."
    nothing_found = "Nenhuma verdura com este nome."
    drop_text, drop_tip = "Não é verdura", "Tira da lista. O programa lembra na próxima vez."
    update_tip = "Busca agora o preço das verduras da loja, sem PDF. Só consulta: não muda nada no CISS."

    def __init__(self, master: tk.Widget, book: GreensBook, shelves: ShelfBook, desk: dict, *, on_change: Callable[[], None],
                 on_place: Callable[[Green, bool], None] | None = None, start_marked: bool = True, live: LiveShelf | None = None) -> None:
        super().__init__(master, bg=COLORS.surface)
        self.book, self.shelves, self.desk, self.live = book, shelves, desk, live
        self._found: dict[str, list[Shelf]] = {}  # o que o CISS respondeu em "Falta alguma?", por texto buscado
        self._find_after = None
        self._find_note = ""
        self.on_change, self.on_place = on_change, on_place
        self.busy = False
        self.greens: list[Green] = []
        self.marks: set[str] = desk.setdefault("marks", set())
        self.prices: dict = desk.setdefault("prices", {})  # preço mudado só para este cartaz, até o próximo relatório
        self.mode = desk.get("mode", "changed")
        self._start_marked = start_marked
        self._editing = ""
        self.search = tk.StringVar(self)
        self.repeat = tk.BooleanVar(self, value=desk.get("repeat", False))
        self.copies = tk.StringVar(self, value=str(desk.get("copies", 1)))
        self._build()
        self.reload()
        self.search.trace_add("write", lambda *_: self._searched())
        for variable in (self.repeat, self.copies):
            variable.trace_add("write", lambda *_: self._options_changed())

    # ---- Peças ---------------------------------------------------------------
    def _build(self) -> None:
        top = tk.Frame(self, bg=COLORS.surface)
        top.pack(fill="x", padx=16, pady=(10, 6))
        main = "Primary.TButton" if self.on_place is None else "Toolbar.TButton"
        self.import_button = ttk.Button(top, text="Importar relatório 208" if self.live is None else "PDF 208", style=main if self.live is None else "Toolbar.TButton", command=self.import_report)
        self.update_button = ttk.Button(top, text="Atualizar do CISS", style=main, command=self.update_from_ciss)
        if self.live is not None:
            self.update_button.pack(side="right", padx=(6, 0))
            Tooltip(self.update_button, self.update_tip)
            Tooltip(self.import_button, "Reserva, para quando a rede ou o site da loja estiver fora: importa o relatório 208 em PDF.")
        self.import_button.pack(side="right")
        self.title = tk.Label(top, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["body"], "bold"), anchor="w", justify="left")
        self.title.pack(side="left", fill="x", expand=True)

        tools = tk.Frame(self, bg=COLORS.surface)
        tools.pack(fill="x", padx=16, pady=(0, 6))
        self.chips: dict[str, tk.Label] = {}
        for key, _text in self.modes:
            chip = tk.Label(tools, padx=7, pady=4, cursor="hand2", font=(FONT["family"], FONT["small"], "bold"))
            chip.pack(side="left", padx=(0, 6))
            chip.bind("<Button-1>", lambda _event, mode=key: self.choose_mode(mode))
            self.chips[key] = chip
        Tooltip(self.chips["others"], "Procura em todos os produtos. Clique no que faltou para ele entrar na lista.")
        self.all_button = ttk.Button(tools, text="Marcar todas", style="Toolbar.TButton", width=13, command=self.mark_all)
        self.all_button.pack(side="right")
        self.find = ttk.Entry(tools, textvariable=self.search, width=8, font=(FONT["family"], FONT["body"]))
        self.find.pack(side="left", fill="x", expand=True, padx=(4, 6))
        Tooltip(self.find, "Buscar pelo nome ou pelo código")
        self.ghost = tk.Label(self.find, text="Buscar", bg=COLORS.surface, fg=COLORS.text_subtle, font=(FONT["family"], FONT["small"]), cursor="xterm", padx=0, pady=0)
        self.ghost.bind("<Button-1>", lambda _event: self.find.focus_set())
        for event in ("<FocusIn>", "<FocusOut>"):
            self.find.bind(event, lambda _event: self._ghost(), add="+")

        bottom = self.bottom = tk.Frame(self, bg=COLORS.surface)
        bottom.pack(side="bottom", fill="x", padx=16, pady=(6, 12))
        ttk.Spinbox(bottom, textvariable=self.copies, from_=1, to=manual.MAX_COPIES, width=4, font=(FONT["family"], FONT["body"])).pack(side="right")
        tk.Label(bottom, text="Cópias", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["small"])).pack(side="right", padx=(12, 5))
        box = ttk.Checkbutton(bottom, text="Repetir embaixo", variable=self.repeat, cursor="hand2")
        box.pack(side="right")
        Tooltip(box, "Cada verdura ocupa a folha inteira, igual nas duas metades. Desligado, saem dois produtos por folha.")

        self.row_buttons = []
        if self.on_place is None:
            chosen = [("Corrigir", self.edit, "Muda o nome, a unidade ou o preço que sai no cartaz. O nome e a unidade ficam guardados."),
                      (self.drop_text, self.drop, self.drop_tip)]
        else:
            chosen = [("Pôr em cima", lambda: self._place(True), "Leva para a metade de cima do cartaz."),
                      ("Pôr embaixo", lambda: self._place(False), "Leva para a metade de baixo do cartaz.")]
        for text, command, tip in chosen:
            button = ttk.Button(bottom, text=text, style="Toolbar.TButton", command=command)
            button.pack(side="left", padx=(0, 6))
            Tooltip(button, tip)
            self.row_buttons.append(button)
        self._build_editor()

        place = self.table = tk.Frame(self, bg=COLORS.surface)
        place.pack(fill="both", expand=True, padx=16)
        columns = (("mark", "", 34, False), ("name", "Produto", 230, True), ("unit", "Unidade", 80, False), ("price", "Preço", 90, False), ("state", "Situação", 150, True))
        self.tree = ttk.Treeview(place, columns=[item[0] for item in columns], show="headings", height=4 if self.on_place is None else 3, selectmode="browse")
        for key, text, width, stretch in columns:
            self.tree.heading(key, text=text, anchor="w")
            self.tree.column(key, width=width, minwidth=34, stretch=stretch, anchor="center" if key == "mark" else "w")
        bar = ttk.Scrollbar(place, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.heading("mark", text=OFF, anchor="center", command=self.mark_all)
        self.tree.bind("<ButtonRelease-1>", self._clicked)
        self.tree.bind("<Double-1>", lambda event: self.edit() if self.tree.identify_row(event.y) else None)
        self.tree.bind("<space>", lambda _event: self._toggle(self._selected()) or "break")
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._paint_buttons())
        self.empty = tk.Label(place, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["body"]), justify="center", wraplength=420)

    def _build_editor(self) -> None:
        self.editor = tk.Frame(self, bg=COLORS.surface_alt)
        self.edit_vars = {key: tk.StringVar(self) for key in ("name", "unit", "price")}
        inner = tk.Frame(self.editor, bg=COLORS.surface_alt)
        inner.pack(fill="x", padx=10, pady=8)
        self.edit_name = ttk.Entry(inner, textvariable=self.edit_vars["name"], font=(FONT["family"], FONT["body"]))
        ttk.Button(inner, text="Cancelar", style="Toolbar.TButton", command=self._close_editor).pack(side="right")
        ttk.Button(inner, text="Guardar", style="Secondary.TButton", command=self.keep).pack(side="right", padx=6)
        price = ttk.Entry(inner, textvariable=self.edit_vars["price"], width=8, font=(FONT["family"], FONT["body"]))
        price.pack(side="right")
        units = ttk.Combobox(inner, textvariable=self.edit_vars["unit"], values=manual.UNITS, state="readonly", width=10, font=(FONT["family"], FONT["body"]))
        units.pack(side="right", padx=6)
        units.bind("<MouseWheel>", lambda _event: "break")
        self.edit_name.pack(side="left", fill="x", expand=True)
        for widget in (self.edit_name, price):
            widget.bind("<Return>", lambda _event: self.keep())
            widget.bind("<Escape>", lambda _event: self._close_editor())

    # ---- Dados ---------------------------------------------------------------
    def reload(self) -> None:
        self.greens = self.book.rows(self.shelves)
        if self.mode == "changed" and self.greens and all(item.first for item in self.greens):  # primeiro relatório: não há o que comparar
            self.mode = self.desk["mode"] = self.whole
        report = self.shelves.report_at if len(self.shelves) else ""
        if report != self.desk.get("report"):  # relatório novo: começa marcado o que precisa de cartaz
            self.desk["report"] = report
            self.prices.clear()
            self.marks.clear()
            if self._start_marked:
                self.marks.update(item.code for item in self.greens if item.changed)
        for item in self.greens:
            if item.code in self.prices:
                item.price = self.prices[item.code]
        self.marks &= {item.code for item in self.greens}
        self.show()
        self.on_change()

    def _visible(self) -> list[Green]:
        text = self.search.get()
        if self.mode == "others":
            live = self.book.outside(self._found.get(fold(text), ()), (item.code for item in self.greens))
            fresh = {item.code for item in live}
            return live + [item for item in self.book.others(self.shelves, text) if item.code not in fresh]
        words = fold(text).split()
        # O que está marcado continua à vista em "Mudou de preço", mesmo quando o preço não mudou.
        return [item for item in self.greens if (self.mode == "all" or item.changed or item.code in self.marks)
                and (item.code == text.strip() or all(word in fold(item.name) for word in words))]

    def chosen(self) -> list[Green]:
        return [item for item in self.greens if item.code in self.marks]

    def posters(self) -> list[ManualPoster]:
        return posters_of(self.chosen(), repeat=self.repeat.get(), copies=manual._copies(self.copies.get()))

    def printed(self, batch: Iterable[ManualPoster]) -> None:
        """Guarda o preço que saiu no papel: a verdura só volta a ser avisada quando ele mudar de novo."""
        prices = printed_prices(batch)
        if prices:
            self.book.mark_printed(prices)
            self.marks -= {code for code, _price in prices}
            self.reload()

    def units_right(self, batch: Iterable[ManualPoster]) -> bool:
        unsure = any(item.doubt for item in self.greens)
        right = units_right(self, self.book, self.greens, batch)
        if right and unsure:
            self.reload()
        return right

    # ---- Desenho ---------------------------------------------------------------
    @staticmethod
    def _state(item: Green) -> str:
        if item.before is None:
            return "Sem cartaz ainda"
        return "Preço igual" if not item.changed else f"Era R$ {manual.reais(item.before)}"

    def show(self) -> None:
        kept = self._selected()
        rows = self._visible()
        self._ghost()
        self.tree.delete(*self.tree.get_children())
        for item in rows:
            mark = "+" if self.mode == "others" else ON if item.code in self.marks else OFF
            state = "Clique para pôr na lista" if self.mode == "others" else self._state(item)
            self.tree.insert("", "end", iid=item.code, values=(mark, item.name, ("CADA" if item.unit == "UN" else item.unit) + ("  ?" if item.doubt else ""), f"R$ {manual.reais(item.price)}", state))
        if kept and self.tree.exists(kept):
            self.tree.selection_set(kept)
        if rows:
            self.empty.place_forget()
        else:
            self.empty.configure(text=self._nothing())
            self.empty.place(relx=.5, rely=.55, anchor="center")
        self._paint()

    def _ghost(self) -> None:
        """A palavra "Buscar" dentro do campo vazio."""
        if self.search.get() or self.focus_get() is self.find:
            self.ghost.place_forget()
        else:
            self.ghost.place(x=7, rely=.5, anchor="w")

    def _nothing(self) -> str:
        if not len(self.shelves):
            return ("Importe o relatório 208 do CISS (Listagem de Preço Varejo/Atacado com Custo), em PDF.\nAs verduras aparecem aqui sozinhas." if self.live is None
                    else self.nothing_live)
        if self.mode == "others":
            return "Escreva na busca o produto que faltou." if not self.search.get().strip() else self._find_note or "Não achei este produto."
        if self.search.get().strip():
            return self.nothing_found
        return self._quiet()

    def _quiet(self) -> str:
        return "Nenhum preço mudou desde o último cartaz. Veja em \"Todas\"." if self.greens else "Não achei verduras neste relatório. Procure em \"Falta alguma?\"."

    def _paint(self) -> None:
        stamp = self.shelves.report_at if len(self.shelves) else ""
        direct = self.live is not None and bool(stamp) and self.live.at == stamp
        when = (f"CISS, {datetime.fromisoformat(stamp):%d/%m às %H:%M}" if direct else f"Relatório 208 de {datetime.fromisoformat(stamp):%d/%m/%Y às %H:%M}") if stamp else ""
        amounts = {"changed": sum(item.changed for item in self.greens), "all": len(self.greens)}
        for key, text in self.modes:
            active = key == self.mode
            self.chips[key].configure(text=f"{text} ({amounts[key]})" if key in amounts else text, bg=COLORS.primary if active else COLORS.primary_soft,
                                      fg=COLORS.text_on_primary if active else COLORS.primary)
        marked = len(self.chosen())
        picked = f"  ·  {plural(marked, 'marcada', 'marcadas')}" if marked else ""
        self.title.configure(text=f"{when}{picked}" if when else "Verduras do relatório 208" if self.live is None else self.title_empty)
        self._all_on = self.mode != "others" and bool(rows := self._visible()) and all(item.code in self.marks for item in rows)
        self.all_button.configure(text="Desmarcar" if self._all_on else "Marcar todas")
        self.tree.heading("mark", text=ON if self._all_on else OFF)
        self._paint_buttons()

    def _paint_buttons(self) -> None:
        ready = bool(self._selected()) and self.mode != "others" and not self.busy
        for button in self.row_buttons:
            button.state(["!disabled"] if ready else ["disabled"])
        self.all_button.state(["disabled"] if self.busy or self.mode == "others" or not self.tree.get_children() else ["!disabled"])
        for button in (self.import_button, self.update_button):
            button.state(["disabled"] if self.busy else ["!disabled"])

    def set_busy(self, busy: bool) -> None:
        self.busy = busy
        self._paint_buttons()

    # ---- Marcar ----------------------------------------------------------------
    def choose_mode(self, mode: str) -> None:
        if mode == "others" or self.mode == "others":
            self.search.set("")
        self.mode = self.desk["mode"] = mode
        self._close_editor()
        self.show()
        if mode == "others":
            self.find.focus_set()

    def _selected(self) -> str:
        chosen = self.tree.selection()
        return chosen[0] if chosen else ""

    def _item(self, code: str) -> Green | None:
        return next((item for item in self.greens if item.code == code), None)

    def _clicked(self, event) -> None:
        code = self.tree.identify_row(event.y)
        if not code or self.tree.identify_region(event.x, event.y) != "cell":
            return
        if self.mode == "others":
            self.include(code)
        else:
            self._toggle(code)

    def _toggle(self, code: str) -> None:
        if not code or self.busy or self.mode == "others":
            return
        self.marks.symmetric_difference_update({code})
        self.tree.set(code, "mark", ON if code in self.marks else OFF)
        self._paint()
        self.on_change()

    def mark_all(self) -> None:
        """Marca as que estão à vista; se já estão todas marcadas, desmarca."""
        if self.busy or self.mode == "others":
            return
        seen = {item.code for item in self._visible()}
        if self._all_on:
            self.marks -= seen
        else:
            self.marks |= seen
        self.show()
        self.on_change()

    def _options_changed(self) -> None:
        self.desk["repeat"], self.desk["copies"] = self.repeat.get(), manual._copies(self.copies.get())
        self._paint()
        self.on_change()

    def _place(self, top: bool) -> None:
        item = self._item(self._selected())
        if item is not None and self.on_place is not None:
            self.marks.discard(item.code)  # foi para o cartaz de cima da tela: não sai duas vezes
            self.show()
            self.on_place(item, top)

    # ---- Corrigir ----------------------------------------------------------------
    def edit(self) -> None:
        item = self._item(self._selected())
        if item is None or self.busy or self.mode == "others":
            return
        self._editing = item.code
        for key, value in (("name", item.name), ("unit", item.unit), ("price", manual.reais(item.price))):
            self.edit_vars[key].set(value)
        self.editor.pack(side="bottom", fill="x", padx=16, pady=(6, 0), after=self.bottom)
        self.edit_name.focus_set()

    def _close_editor(self) -> None:
        self._editing = ""
        self.editor.pack_forget()

    def keep(self) -> None:
        item, price = self._item(self._editing), manual.money(self.edit_vars["price"].get())
        if item is None:
            return
        if price is None or not self.edit_vars["name"].get().strip():
            messagebox.showinfo("Corrigir", "Confira o nome e o preço (exemplo: 5,99).", parent=self)
            return
        if price != item.price:
            self.prices[item.code] = price
        self.book.rename(item.code, self.edit_vars["name"].get(), self.edit_vars["unit"].get())
        self._close_editor()
        self.reload()

    def drop(self) -> None:
        if (code := self._selected()) and not self.busy:
            self.book.pick(code, False)
            self._close_editor()
            self.reload()

    def include(self, code: str) -> None:
        if self.live is not None:
            self.live.keep(code)
        self.book.pick(code, True)
        self.marks.add(code)
        self.greens = self.book.rows(self.shelves)
        self.mode = self.desk["mode"] = self.whole
        self.search.set("")
        self.reload()
        if self.tree.exists(code):
            self.tree.selection_set(code)
            self.tree.see(code)

    # ---- CISS ------------------------------------------------------------------------
    def update_from_ciss(self) -> None:
        """Os preços de agora. O que a pessoa já marcou ou corrigiu continua, menos o preço corrigido de quem mudou no CISS."""
        if self.busy or self.live is None:
            return
        self.set_busy(True)
        self.title.configure(text="Consultando o CISS...")
        marks, prices, base = set(self.marks), dict(self.prices), {shelf.code: shelf.retail for shelf in self.shelves.rows()}
        shown = [item.code for item in self.greens]

        def done(_result) -> None:
            self.set_busy(False)
            self._found.clear()
            now = {shelf.code: shelf.retail for shelf in self.shelves.rows()}
            self.desk["report"] = self.shelves.report_at
            self.prices.clear()
            self.prices.update({code: price for code, price in prices.items() if now.get(code) == base.get(code)})
            self.mode = self.desk["mode"] = "changed"
            self.greens = self.book.rows(self.shelves)
            self.marks.clear()
            self.marks |= marks | ({item.code for item in self.greens if item.changed and (item.code not in base or now[item.code] != base[item.code])} if self._start_marked else set())
            self.reload()
            if self.mode == "changed" and not any(item.changed for item in self.greens):
                self.choose_mode(self.whole)

        def stop() -> None:
            self.set_busy(False)
            self._paint()

        def failed(error: Exception) -> None:
            stop()
            messagebox.showwarning("Atualizar do CISS", explain("Verduras", error), parent=self)

        self._ask(shown, done, failed, stop)

    def _ask(self, shown, done, failed, stop) -> None:
        ask_ciss(self, self.live.link, lambda: self.live.refresh(self.book, shown), done, failed, stop, name="sr-verduras-ciss")

    def _searched(self) -> None:
        """Em "Falta alguma?", espera a pessoa parar de escrever e procura no CISS também."""
        if self._find_after is not None:
            self.after_cancel(self._find_after)
            self._find_after = None
        self._find_note = ""
        text = self.search.get()
        if self.mode == "others" and self.live is not None and (len(fold(text)) >= 3 or bare(text)) and fold(text) not in self._found:
            if self.live.link.ready():
                self._find_note = "Procurando no CISS..."
                self._find_after = self.after(400, lambda: self._find(text))
            else:
                self._find_note = "Não achei nos últimos preços. Clique em Atualizar do CISS para entrar e procurar em toda a loja."
        self.show()

    def _find(self, text: str) -> None:
        self._find_after = None

        def answer(note: str, rows: list[Shelf] | None = None) -> None:
            if rows is not None:
                self._found[fold(text)] = rows
            if self.mode == "others" and fold(self.search.get()) == fold(text):
                self._find_note = note
                self.show()

        run_background(self, lambda: self.live.search(text), lambda rows: answer("Não achei este produto no CISS.", rows),
                       lambda error: answer(explain("Verduras", error)), name="sr-verduras-busca")

    # ---- Relatório -----------------------------------------------------------------
    def import_report(self, path: str = "") -> None:
        path = path or filedialog.askopenfilename(parent=self, title="Relatório 208 do CISSPoder", filetypes=[("Relatório 208 (PDF)", "*.pdf")])
        if not path or self.busy:
            return
        self.set_busy(True)
        self.title.configure(text="Lendo o relatório 208...")

        def done(_result) -> None:
            self.set_busy(False)
            self.mode = self.desk["mode"] = "changed"
            self.reload()
            if not any(item.changed for item in self.greens):
                self.choose_mode(self.whole)

        def failed(error: Exception) -> None:
            self.set_busy(False)
            self._paint()
            messagebox.showwarning("Relatório 208", explain("Verduras", error), parent=self)

        run_background(self, lambda: self.shelves.read(path), done, failed, name="sr-verduras-208")


class GreensView(PosterOutput, tk.Frame):
    """A aba Verduras: importar o 208, marcar e imprimir."""

    output_title = "Verduras"
    output_words = ("folha", "folhas")

    def __init__(self, master: tk.Widget, data_dir: Path, shelves: ShelfBook, *, toast=None, settings=None, desk: dict | None = None,
                 live: LiveShelf | None = None, store: tuple | None = None) -> None:
        super().__init__(master, bg=COLORS.bg)
        self.pack(fill="both", expand=True, padx=LAYOUT["page_pad_x"], pady=(16, 14))
        self.data_dir, self.toast, self.settings = Path(data_dir), toast, settings
        self.busy = False
        self.page = 0
        self.sheets: list[ManualPoster] = []
        self._preview_after = None
        self.columnconfigure(0, weight=3, uniform="verduras")
        self.columnconfigure(1, weight=2, uniform="verduras")
        self.rowconfigure(0, weight=1)
        self._build_preview()
        self._left = card(self)
        self._left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        self._desk, self._store = desk if desk is not None else {}, store
        self._greens = shelves, live
        self.tabs: dict[str, tk.Label] = {}
        pages = [("greens", "Verduras", "Os cartazes das verduras, dois por folha.")]
        if live is not None:
            pages.append(("list", "Colar lista", "Cole a lista de plaquinhas que chegou no celular: os preços vêm do CISS."))
        if store is not None:
            pages.append(("store", "Loja toda", "O que mudou de preço nos outros setores e ainda está com o preço velho."))
        if len(pages) > 1:
            row = tk.Frame(self._left, bg=COLORS.surface)
            row.pack(fill="x", padx=16, pady=(12, 0))
            for key, text, tip in pages:
                tab = tk.Label(row, text=text, padx=14, pady=6, cursor="hand2", font=(FONT["family"], FONT["body"], "bold"))
                tab.pack(side="left", padx=(0, 6))
                tab.bind("<Button-1>", lambda _event, which=key: self.switch(which))
                Tooltip(tab, tip)
                self.tabs[key] = tab
        self.picker: GreensPicker | None = None
        self.switch(side if (side := self._desk.get("side", "greens")) in self.tabs else "greens")
        self._build_actions()

    def switch(self, side: str) -> None:
        """Troca entre as verduras e a loja toda. O que estava marcado em cada uma continua lá."""
        if self.busy or self.picker is not None and self.picker.busy:
            return
        if self.picker is not None:
            self.picker.destroy()
        self._desk["side"] = side
        for key, tab in self.tabs.items():
            tab.configure(bg=COLORS.primary if key == side else COLORS.primary_soft, fg=COLORS.text_on_primary if key == side else COLORS.primary)
        if side == "store":
            from srstudio.app.store_prices_view import StorePicker

            self.picker = StorePicker(self._left, StoreBook(self.data_dir / "precos-da-loja.json"), self._store[0], self._desk.setdefault("store", {}), on_change=self._changed, live=self._store[1])
        elif side == "list":
            from srstudio.app.greens_list_view import GreensListPage

            shelves, live = self._greens
            self.picker = GreensListPage(self._left, GreensBook(self.data_dir / "verduras.json"), shelves, live, self.data_dir / "verduras-lista.json",
                                         self._desk.setdefault("list", {}), on_change=self._changed)
        else:
            shelves, live = self._greens
            self.picker = GreensPicker(self._left, GreensBook(self.data_dir / "verduras.json"), shelves, self._desk, on_change=self._changed, live=live)
        self.picker.pack(fill="both", expand=True)
        self._changed()

    def _build_actions(self) -> None:
        bar = tk.Frame(self, bg=COLORS.bg)
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        self.print_button = ttk.Button(bar, text="Imprimir", style="Primary.TButton", command=self.print_now)
        self.print_button.pack(side="right")
        self.printer_button = ttk.Button(bar, text="Impressora...", style="Ghost.TButton", command=lambda: self.print_now(choose=True))
        self.printer_button.pack(side="right", padx=8)
        self.save_button = ttk.Button(bar, text="Salvar PDF", style="Ghost.TButton", command=self.save)
        self.save_button.pack(side="right")
        self.status = tk.Label(bar, bg=COLORS.bg, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w")
        self.status.pack(side="left", fill="x", expand=True)
        self._paint_buttons()

    def _build_preview(self) -> None:
        panel = card(self)
        panel.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        top = tk.Frame(panel, bg=COLORS.surface)
        top.pack(fill="x", padx=16, pady=(12, 8))
        self.preview_title = tk.Label(top, text="Prévia", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["section"], "bold"))
        self.preview_title.pack(side="left")
        self.real = ttk.Button(top, text="Ver pelo PowerPoint", style="Ghost.TButton", command=self._real_preview)
        self.real.pack(side="right")
        turn = tk.Frame(panel, bg=COLORS.surface)
        turn.pack(side="bottom", fill="x", padx=16, pady=(6, 12))
        self.back = ttk.Button(turn, text="◀", width=3, style="Toolbar.TButton", command=lambda: self.turn(-1))
        self.back.pack(side="left")
        self.next = ttk.Button(turn, text="▶", width=3, style="Toolbar.TButton", command=lambda: self.turn(1))
        self.next.pack(side="right")
        self.preview_note = tk.Label(turn, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]))
        self.preview_note.pack(side="left", fill="x", expand=True)
        self.paper = tk.Label(panel, bg=COLORS.surface_alt, bd=0)
        self.paper._sr_theme_keep = True
        self.paper.pack(fill="both", expand=True, padx=16)
        self.paper.bind("<Configure>", lambda _event: self._changed())

    # ---- Prévia ---------------------------------------------------------------
    def _changed(self) -> None:
        if self._preview_after is not None:
            self.after_cancel(self._preview_after)
        self._preview_after = self.after(45, self._show_preview)

    def turn(self, step: int) -> None:
        self.page += step
        self._show_preview()

    def _paper_width(self) -> int:
        slide = live_preview.read_slide(halves.model())
        room_w, room_h = max(200, self.paper.winfo_width() - 24), max(260, self.paper.winfo_height() - 24)
        return max(160, min(room_w, int(room_h * slide.width / slide.height), 760))

    def _show_preview(self) -> None:
        self._preview_after = None
        if getattr(self, "picker", None) is None:
            return
        self.sheets = self.picker.posters()
        self.page = max(0, min(self.page, len(self.sheets) - 1))
        poster = self.sheets[self.page] if self.sheets else ManualPoster("half", unit="KG")
        try:
            self._put(manual.preview(poster, self._paper_width()))
        except (OSError, ValueError, KeyError) as error:
            self.preview_note.configure(text=f"Não deu para desenhar a prévia: {explain('Verduras', error)}")
            return
        self.preview_note.configure(text=f"Folha {self.page + 1} de {len(self.sheets)}" if self.sheets else self.picker.pick_note)
        if not self.busy and halves.font_missing():
            self.status.configure(text=FONT_NOTE)
        self._paint_buttons()

    def _put(self, image: Image.Image) -> None:
        framed = Image.new("RGB", (image.width + 2, image.height + 2), COLORS.border_strong)
        framed.paste(image, (1, 1))
        self._photo = ImageTk.PhotoImage(framed, master=self)
        self.paper.configure(image=self._photo)

    def _real_preview(self) -> None:
        """A mesma folha que vai para o papel, feita pelo PowerPoint."""
        if self.busy or not self.sheets:
            return
        poster, page = self.sheets[self.page], self.page
        self._set_busy(True, "Abrindo o modelo no PowerPoint...")

        def done(image) -> None:
            self._set_busy(False)
            width = self._paper_width()
            self._put(image.resize((width, round(image.height * width / image.width)), Image.Resampling.LANCZOS))
            self.preview_note.configure(text=f"Folha {page + 1}, do jeito que sai no papel")

        def failed(error: Exception) -> None:
            self._set_busy(False)
            self._say(f"O PowerPoint não abriu o modelo: {str(error).strip().splitlines()[0][:180] if str(error).strip() else 'sem detalhe'}", "danger")

        run_background(self, lambda: halves.picture(manual.sheet_of(poster)), done, failed, name="sr-verduras-previa")

    # ---- Saída -------------------------------------------------------------------
    def _paint_buttons(self) -> None:
        if not hasattr(self, "print_button"):
            return
        total = sum(item.copies for item in self.sheets)
        self.print_button.configure(text="Imprimir" if not total else f"Imprimir {plural(total, 'folha', 'folhas')}")
        for button in (self.print_button, self.printer_button, self.save_button, self.real):
            button.state(["disabled"] if self.busy or not self.sheets else ["!disabled"])
        self.back.state(["!disabled"] if self.page > 0 else ["disabled"])
        self.next.state(["!disabled"] if self.page < len(self.sheets) - 1 else ["disabled"])

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self.busy = busy
        self.picker.set_busy(busy)
        self.status.configure(text=text)
        self._paint_buttons()

    def batch(self) -> list[ManualPoster]:
        return [] if self.busy else self.picker.posters()

    def save(self) -> None:
        if (batch := self.batch()) and self.picker.units_right(batch) and font_right(self, batch):
            self.save_batch(batch)

    def print_now(self, choose: bool = False) -> None:
        if self.can_print() and (batch := self.batch()) and self.picker.units_right(batch) and font_right(self, batch):
            self.print_batch(batch, choose=choose)

    def _out(self, batch: list[ManualPoster]) -> None:
        self.picker.printed(batch)


__all__ = ["FONT_NOTE", "GreensPicker", "GreensView", "font_right", "parts_of", "poster_of", "posters_of", "printed_prices", "units_right"]
