"""A aba "Mandar para o Clube" (Beta 2.12): a lista inteira, com data e hora para começar e terminar."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from datetime import datetime
from io import BytesIO
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from srstudio import access
from srstudio.app.builder_view import ChooseProducts
from srstudio.app.ciss_login import ClubLoginWindow, ask_ciss
from srstudio.app.club_photo_view import PhotoChooser
from srstudio.app.components import card
from srstudio.app.design import COLORS, FONT, LAYOUT
from srstudio.app.fitting import wrap
from srstudio.app.ui_kit import Tooltip
from srstudio.core.money import reais
from srstudio.diagnostics.day_panel import plural
from srstudio.diagnostics.error_log import explain
from srstudio.products import club, club_send
from srstudio.products.ciss import NeedLogin
from srstudio.products.club_list import MOST, ClubList, Item, from_sheet, moment, own_period, parse
from srstudio.products.club_send import CAROUSELS, ClubSender, Photo
from srstudio.products.promo_data import PromoData

SIDE, THUMB = 118, 34
EXAMPLE = ("Exemplo:\n\n7891150059900  3,49\nCoca-Cola 2L  8,99  limite 6\nAmaciante Downy 1L de 29,87 por 24,90\n\nPode ser o código de barras ou o nome. O preço é o do Clube; se vierem dois, o menor é o do Clube.")
COLUMNS = (("name", "Produto", 190, True, "w"), ("codes", "Códigos", 72, False, "center"), ("normal", "De", 60, False, "e"), ("club", "Clube", 60, False, "e"), ("limit", "Limite", 54, False, "center"),
           ("state", "Situação", 150, True, "w"))


class ClubListView(tk.Frame):
    """Duas partes no mesmo lugar: a lista colada e, depois de ler, a tabela com a conferência de cada produto."""

    def __init__(self, master: tk.Widget, data: PromoData, sender: ClubSender, *, desk: dict | None = None, toast=None) -> None:
        super().__init__(master, bg=COLORS.bg)
        self.pack(fill="both", expand=True, padx=LAYOUT["page_pad_x"], pady=(16, 14))
        self.desk = desk if desk is not None else {}
        self.toast = toast
        self.list: ClubList = self.desk.setdefault("list", ClubList(data, sender))
        self.item: Item | None = None
        self._loading = False
        self._images: list[ImageTk.PhotoImage] = []
        self._build_paste()
        self._build_table()
        self.turn(writing=not self.list.items)
        if self.list.busy == "entrar":  # saiu da aba com a janela de entrar aberta: ela fechou junto
            self.list.busy = ""
            self.show()
        if self.list.busy:  # voltou para a aba no meio do trabalho
            self.after(400, self._follow)
        elif sheet := self.desk.pop("sheet", ""):  # veio do Montador
            self.after_idle(lambda: self.open_sheet(sheet))

    # ---- Peças -----------------------------------------------------------------------
    def _label(self, master, text: str = "", *, bold: bool = False, muted: bool = False, size: int | None = None) -> tk.Label:
        return tk.Label(master, text=text, bg=COLORS.surface, fg=COLORS.text_muted if muted else COLORS.text, anchor="w", justify="left",
                        font=(FONT["family"], size or FONT["small"], "bold" if bold else "normal"))

    def _button(self, master, text: str, command, style: str = "Toolbar.TButton", tip: str = "") -> ttk.Button:
        made = ttk.Button(master, text=text, style=style, command=command)
        if tip:
            Tooltip(made, tip)
        return made

    # ---- Colar --------------------------------------------------------------------------
    def _build_paste(self) -> None:
        self.paste_part = card(self)
        self._label(self.paste_part, "Quais produtos vão para o Clube?", bold=True, size=FONT["section"]).pack(fill="x", padx=18, pady=(14, 2))
        about = self._label(self.paste_part, "O programa acha cada produto no CISS e junta todos os códigos da mesma cadeia de preço em um cadastro só. Nada vai para o Clube nesta parte.", muted=True)
        about.pack(fill="x", padx=18, pady=(0, 8))
        wrap(about)
        bottom = tk.Frame(self.paste_part, bg=COLORS.surface)
        bottom.pack(side="bottom", fill="x", padx=18, pady=(8, 14))
        self.read_button = self._button(bottom, "Procurar os produtos", self.read, "Primary.TButton")
        self.read_button.pack(side="right")
        self.paste_button = self._button(bottom, "Colar", self.paste, "Secondary.TButton", "Põe aqui o que você copiou.")
        self.paste_button.pack(side="right", padx=8)
        self.sheet_button = self._button(bottom, "Abrir planilha...", self.open_sheet, "Secondary.TButton", "Traz da planilha da promoção os produtos com preço na coluna CLUBE, com a data dela.")
        self.sheet_button.pack(side="right")
        self.back_button = self._button(bottom, "Voltar para a lista", lambda: self.turn(writing=False), "Ghost.TButton")
        self.paste_note = self._label(bottom, muted=True)
        self.paste_note.pack(side="left", fill="x", expand=True)
        wrap(self.paste_note, least=120)
        self.text = tk.Text(self.paste_part, wrap="word", height=9, relief="flat", bd=0, highlightthickness=1, highlightbackground=COLORS.border, highlightcolor=COLORS.primary,
                            bg=COLORS.surface_alt, fg=COLORS.text, insertbackground=COLORS.text, font=(FONT["family"], 12), padx=12, pady=10, undo=True)
        self.text.pack(fill="both", expand=True, padx=18)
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
        if self.list.busy:
            return
        try:
            copied = self.clipboard_get()
        except tk.TclError:
            copied = ""
        if not copied.strip():
            self.say("Não há texto copiado. Copie a lista e clique em Colar.", "warning")
            return
        self.text.insert("end" if self.desk.get("text") else "1.0", ("\n" if self.desk.get("text") else "") + copied.strip())
        self._wrote()

    # ---- Tabela ----------------------------------------------------------------------------
    def _build_table(self) -> None:
        self.table_part = tk.Frame(self, bg=COLORS.bg)
        when = card(self.table_part)
        when.pack(fill="x")
        row = tk.Frame(when, bg=COLORS.surface)
        row.pack(fill="x", padx=16, pady=(11, 3))
        self.dates = {}
        for key, text, width in (("start_day", "Começa em", 11), ("start_hour", "às", 6), ("end_day", "Termina em", 11), ("end_hour", "às", 6)):
            self._label(row, text, bold=True).pack(side="left", padx=(0 if key == "start_day" else 18 if key == "end_day" else 6, 6))
            made = tk.StringVar(self, getattr(self.list, key))
            entry = ttk.Entry(row, textvariable=made, width=width, font=(FONT["family"], 11))
            entry.pack(side="left")
            made.trace_add("write", lambda *_args, name=key, value=made: self._dated(name, value.get()))
            self.dates[key] = (made, entry)
        Tooltip(self.dates["start_day"][1], "Vazio começa na hora em que você mandar.")
        self.send_button = self._button(row, "Mandar para o Clube", self.send, "Primary.TButton")
        self.send_button.pack(side="right")
        self.stop_button = self._button(row, "Parar", self.halt, "Secondary.TButton", "Termina o produto que está indo e para.")
        self.when_note = self._label(when, muted=True)
        self.when_note.pack(fill="x", padx=16)
        wrap(self.when_note)
        self.note = self._label(when, bold=True)
        self.note.pack(fill="x", padx=16, pady=(3, 10))
        wrap(self.note)

        body = tk.Frame(self.table_part, bg=COLORS.bg)
        body.pack(fill="both", expand=True, pady=(10, 0))
        body.columnconfigure(0, weight=1)
        body.rowconfigure(0, weight=1)
        left = card(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        head = tk.Frame(left, bg=COLORS.surface)
        head.pack(fill="x", padx=16, pady=(11, 6))
        self.new_button = self._button(head, "Outra lista", self.another, tip="Limpa e começa uma lista nova.")
        self.new_button.pack(side="right")
        self.more_button = self._button(head, "Adicionar mais", lambda: self.turn(writing=True), tip="Volta ao texto para pôr mais produtos. Os que já estão na lista continuam.")
        self.more_button.pack(side="right", padx=6)
        self.again_button = self._button(head, "Conferir de novo", self.look, tip="Procura de novo no Clube o que ficou sem conferir.")
        self.title = self._label(head, bold=True, size=FONT["body"])
        self.title.pack(side="left", fill="x", expand=True)
        place = tk.Frame(left, bg=COLORS.surface)
        place.pack(fill="both", expand=True, padx=16, pady=(0, 14))
        ttk.Style(self).configure("List.Treeview", rowheight=30)
        self.tree = ttk.Treeview(place, style="List.Treeview", columns=[item[0] for item in COLUMNS], show="headings", height=6, selectmode="browse")
        for key, text, width, stretch, anchor in COLUMNS:
            self.tree.heading(key, text=text, anchor=anchor)
            self.tree.column(key, width=width, minwidth=min(width, 50), stretch=stretch, anchor=anchor)
        bar = ttk.Scrollbar(place, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        for tag, color in (("wrong", COLORS.danger), ("doubt", COLORS.warning), ("sent", COLORS.success), ("wait", COLORS.text_muted)):
            self.tree.tag_configure(tag, foreground=color)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._selected())
        self.tree.bind("<Double-1>", lambda _event: self._double())
        self.tree.bind("<Delete>", lambda _event: self.remove())
        self._build_detail(body)

    def _build_detail(self, body: tk.Frame) -> None:
        side = card(body)
        side.grid(row=0, column=1, sticky="ns")
        inner = tk.Frame(side, bg=COLORS.surface)
        inner.pack(fill="both", expand=True, padx=16, pady=12)
        self.detail = inner
        top = tk.Frame(inner, bg=COLORS.surface)
        top.pack(fill="x")
        frame = tk.Frame(top, bg="#FFFFFF", width=SIDE, height=SIDE, highlightthickness=1, highlightbackground=COLORS.border)
        frame._sr_theme_keep = True
        frame.pack(side="left")
        frame.pack_propagate(False)
        self.photo = tk.Label(frame, bg="#FFFFFF", fg="#6B7280", font=(FONT["family"], FONT["small"]), wraplength=SIDE - 20)
        self.photo._sr_theme_keep = True
        self.photo.pack(fill="both", expand=True)
        beside = tk.Frame(top, bg=COLORS.surface)
        beside.pack(side="left", fill="both", expand=True, padx=(12, 0))
        self.origin = self._label(beside, muted=True)
        self.origin.pack(fill="x")
        self.thumbs = tk.Frame(beside, bg=COLORS.surface, height=THUMB + 4)
        self.thumbs.pack(fill="x", pady=(2, 4))
        self.photo_button = self._button(beside, "Escolher foto...", self.choose_photo, "Secondary.TButton", "No banco de fotos, no computador ou copiada do Google.")
        self.photo_button.pack(fill="x")
        self.change_button = self._button(beside, "Trocar produto...", self.change, tip="Escolhe outro produto do CISS para esta linha.")
        self.change_button.pack(fill="x", pady=(5, 0))
        self.remove_button = self._button(beside, "Tirar da lista", self.remove)
        self.remove_button.pack(fill="x", pady=(5, 0))

        self.reason = self._label(inner, bold=True)
        self.reason.pack(fill="x", pady=(7, 0))
        wrap(self.reason, least=160)
        grid = tk.Frame(inner, bg=COLORS.surface)
        grid.pack(fill="x", pady=(5, 0))
        for column in range(12):
            grid.columnconfigure(column, weight=1, uniform="clube")
        self.vars: dict[str, tk.StringVar] = {}
        self.fields: dict[str, ttk.Entry | ttk.Combobox] = {}
        for key, text, row, column, span, values in (("name", "Nome no aplicativo", 0, 0, 12, None), ("normal", "Preço normal", 1, 0, 3, None), ("club", "Preço Clube", 1, 3, 3, None),
                                                    ("limit", "Limite", 1, 6, 3, None), ("unit", "Vendido por", 1, 9, 3, ("UN", "KG")), ("carousel", "Aparece em", 2, 0, 4, CAROUSELS),
                                                    ("start", "Começa (só este)", 2, 4, 4, None), ("end", "Termina (só este)", 2, 8, 4, None)):
            box = tk.Frame(grid, bg=COLORS.surface)
            box.grid(row=row, column=column, columnspan=span, sticky="new", padx=(0, 0 if column + span == 12 else 8), pady=(0, 6))
            self._label(box, text, bold=True).pack(fill="x", pady=(0, 1))
            self.vars[key] = tk.StringVar(self)
            made = ttk.Entry(box, textvariable=self.vars[key], width=6, font=(FONT["family"], 11)) if values is None else ttk.Combobox(
                box, textvariable=self.vars[key], values=values, state="readonly", width=6, font=(FONT["family"], 11))
            if values is not None:
                made.bind("<MouseWheel>", lambda _event: "break")
            made.pack(fill="x")
            self.fields[key] = made
            self.vars[key].trace_add("write", lambda *_args, name=key: self._typed(name))
        Tooltip(self.fields["limit"], "Por cliente, em unidades. Vazio é sem limite.")
        for key in ("start", "end"):
            Tooltip(self.fields[key], "Vazio usa a data da lista. Para mudar só neste produto: 05/01/2027 05:30")
        self.fields["name"].bind("<FocusOut>", lambda _event: self._put_unit(), add="+")
        for key in ("club", "limit"):
            self.fields[key].bind("<Return>", lambda _event: self._next())
        self.codes_title = self._label(inner, "Códigos que ganham o desconto", bold=True)
        self.codes_title.pack(fill="x", pady=(2, 1))
        self.extra = tk.Frame(inner, bg=COLORS.surface)
        self.extra.pack(side="bottom", fill="x")
        self.extra_text = self._label(self.extra)
        self.extra_text.configure(fg=COLORS.warning)
        self.extra_text.pack(side="left", fill="x", expand=True)
        wrap(self.extra_text, least=120)
        self.extra_button = self._button(self.extra, "Juntar", self.take_extras, "Secondary.TButton", "Põe estes códigos no mesmo cadastro.")
        self.extra_button.pack(side="right", padx=(8, 0))
        self.codes = tk.Text(inner, height=4, width=42, wrap="none", relief="flat", bd=0, highlightthickness=1, highlightbackground=COLORS.border, highlightcolor=COLORS.primary, bg=COLORS.surface_alt,
                             fg=COLORS.text, insertbackground=COLORS.text, font=(FONT["family"], 10), padx=6, pady=4)
        self.codes.pack(fill="both", expand=True, pady=(0, 6))
        self.codes.bind("<KeyRelease>", lambda _event: self._typed_codes())
        for label in (self.origin, self.reason, self.codes_title, self.extra_text):
            label.configure(width=1)  # texto comprido quebra a linha, em vez de alargar a coluna

    # ---- O que aparece ------------------------------------------------------------------------
    def turn(self, *, writing: bool) -> None:
        self.writing = writing
        (self.table_part if writing else self.paste_part).pack_forget()
        (self.paste_part if writing else self.table_part).pack(fill="both", expand=True)
        self.back_button.pack(side="right", padx=8) if writing and self.list.items else self.back_button.pack_forget()
        self.say("")
        self.show()
        if writing:
            self.text.focus_set()

    def say(self, text: str, tone: str = "muted") -> None:
        for label in (self.note, self.paste_note):
            label.configure(text=text, fg={"danger": COLORS.danger, "warning": COLORS.warning, "success": COLORS.success}.get(tone, COLORS.text_muted))

    def state_of(self, item: Item) -> tuple[str, str]:
        """(o que a coluna mostra, cor)."""
        if item.result is not None:
            if item.result.withdrawn:
                return f"Tirado do ar: confira o nº {item.result.id}", "wrong"
            return (f"No Clube, nº {item.result.id}", "sent") if not item.result.notes else (f"Foi, nº {item.result.id}. {item.result.notes[0]}", "doubt")
        if self.list.current == item.id:
            return "Mandando...", "wait"
        if item.error:
            return item.error, "wrong"
        if why := self.list.missing(item):
            return why, "wrong"
        if item.found is None:
            return "Conferindo no Clube..." if self.list.busy else "Falta conferir no Clube", "wait"
        if doubts := self.list.warnings(item):
            return doubts[0], "doubt"
        return "Pronto, atualiza o que já existe" if item.found.id else "Pronto", ""

    def show(self) -> None:
        kept, scrolled = self.item.id if self.item else "", self.tree.yview()[0]
        self.tree.delete(*self.tree.get_children())
        for item in self.list.items:
            text, tone = self.state_of(item)
            self.tree.insert("", "end", iid=item.id, tags=(tone,) if tone else (),
                             values=(item.title, len(item.codes) or "", item.normal, item.club, item.limit, text))
        keys = [item.id for item in self.list.items]
        if keys:
            self.tree.selection_set(kept if kept in keys else keys[0])
            self.tree.yview_moveto(scrolled)
        else:
            self._load(None)
        self._paint()

    def _repaint(self, item: Item | None) -> None:
        """Só a linha que mudou, para não perder o lugar enquanto a pessoa digita."""
        if item is not None and self.tree.exists(item.id):
            text, tone = self.state_of(item)
            self.tree.item(item.id, tags=(tone,) if tone else (), values=(item.title, len(item.codes) or "", item.normal, item.club, item.limit, text))
        self._paint()

    def _paint(self) -> None:
        self._show_reason()
        ready, sent = self.list.waiting(), [item for item in self.list.items if item.result is not None]
        left = len(self.list.items) - len(sent) - len(ready)
        parts = [plural(len(self.list.items), "cadastro", "cadastros")]
        parts += [f"{len(sent)} no Clube"] if sent else []
        parts += [plural(len(ready), "pronto", "prontos")] if ready else []
        parts += [f"{left} para arrumar"] if left and not self.list.busy else []
        self.title.configure(text="  ·  ".join(parts))
        self.send_button.configure(text=f"Mandar {len(ready)} para o Clube" if ready else "Mandar para o Clube")
        try:
            start, end = self.list.period()
            begin = "Começa na hora em que você mandar" if start <= datetime.now() else f"Começa {start:%d/%m/%Y às %H:%M}"
            self.when_note.configure(text=f"{begin} e termina {end:%d/%m/%Y às %H:%M}. O próprio Clube liga e desliga. Loja: só Santa Juliana.", fg=COLORS.text_muted)
        except ValueError as error:
            self.when_note.configure(text=str(error), fg=COLORS.danger)
        self._paint_buttons()

    def _paint_buttons(self) -> None:
        if not hasattr(self, "extra_button"):
            return
        free, item = not self.list.busy, self.item

        def state(widget, on: bool) -> None:
            widget.state(["!disabled"] if on else ["disabled"])
        state(self.read_button, free and bool(self.desk.get("text")))
        for button in (self.paste_button, self.sheet_button, self.back_button, self.new_button, self.more_button):
            state(button, free)
        self.text.configure(state="normal" if free else "disabled")
        again = free and any(one.code and one.found is None and one.result is None for one in self.list.items)
        self.again_button.pack(side="right", before=self.title) if again else self.again_button.pack_forget()
        state(self.send_button, free and bool(self.list.waiting()))
        self.stop_button.pack(side="right", padx=8) if self.list.busy == "mandar" else self.stop_button.pack_forget()
        edit = free and item is not None and item.result is None
        for button in (self.photo_button, self.change_button):
            state(button, edit)
        state(self.remove_button, free and item is not None)
        state(self.extra_button, edit)
        for key, field in self.fields.items():
            field.configure(state=("readonly" if key in ("carousel", "unit") else "normal") if edit else "disabled")
        for _made, entry in self.dates.values():
            state(entry, free)
        self.codes.configure(state="normal" if edit else "disabled")

    # ---- Um produto ------------------------------------------------------------------------------
    def _selected(self) -> None:
        chosen = self.tree.selection()
        self._load(next((item for item in self.list.items if chosen and item.id == chosen[0]), None))

    def _load(self, item: Item | None) -> None:
        self.item, self._loading = item, True
        try:
            for key in self.vars:
                self.vars[key].set("" if item is None else ("KG" if item.by_weight else "UN") if key == "unit" else getattr(item, key))
            self.codes.configure(state="normal")
            self.codes.delete("1.0", "end")
            if item is not None:
                self.codes.insert("1.0", "\n".join(f"{row.code}  {row.name}".rstrip() for row in item.codes))
        finally:
            self._loading = False
        self._show_photos()
        self._show_codes()
        self._show_reason()
        self._paint_buttons()

    def _show_reason(self) -> None:
        """A situação por inteiro: na tabela ela pode não caber."""
        text, tone = self.state_of(self.item) if self.item is not None else ("", "")
        if self.item is not None and tone == "doubt" and self.item.result is None:
            text = ". ".join(self.list.warnings(self.item)) + "."
        self.reason.configure(text=text, fg={"wrong": COLORS.danger, "doubt": COLORS.warning, "wait": COLORS.text_muted}.get(tone, COLORS.success))

    def _show_codes(self) -> None:
        item = self.item
        many = len(item.codes) if item else 0
        self.codes_title.configure(text=f"{plural(many, 'código', 'códigos')} com o desconto" + (f"  ·  cadeia {item.chain}" if item.chain else "") if many else "Códigos com o desconto")
        if item is not None and item.extras:
            names = "; ".join(f"{row.code} {row.name}" for row in item.extras[:3])
            self.extra_text.configure(text=f"Só no Clube antigo: {names}{f' e mais {len(item.extras) - 3}' if len(item.extras) > 3 else ''}")
            self.extra.pack(side="bottom", fill="x", before=self.codes)
        else:
            self.extra.pack_forget()

    def _typed(self, key: str) -> None:
        item = self.item
        if self._loading or item is None or item.result is not None or self.list.busy:
            return
        value = self.vars[key].get()
        if key == "unit":
            item.by_weight = value == "KG"
        else:
            setattr(item, key, value)
        if key == "name":
            item.named = True
        elif key == "carousel":
            item.shelved = True
        elif key == "limit":
            item.boxes, item.limit_note = 0, ""
        item.error = ""
        if key in ("unit", "carousel"):
            self._put_unit()
        self._repaint(item)

    def _put_unit(self) -> None:
        """Carne, verdura e padaria: quem apagar o KG ou o UN do nome vê ele voltar."""
        item = self.item
        if item is None or item.result is not None or self.list.busy or not item.code:
            return
        before = item.name
        self.list.put_unit(item)
        if item.name != before:
            self._loading = True
            try:
                self.vars["name"].set(item.name)
            finally:
                self._loading = False
            self._repaint(item)

    def _typed_codes(self) -> None:
        item = self.item
        if item is None or item.result is not None or self.list.busy:
            return
        rows = [line.split()[0] for line in self.codes.get("1.0", "end").splitlines() if line.split()]
        self.list.set_codes(item, club_send.codes_of(rows))
        self._show_codes()
        self._repaint(item)

    def take_extras(self) -> None:
        if self.item is not None and not self.list.busy:
            self.list.take_extras(self.item)
            self._load(self.item)
            self._repaint(self.item)

    def _next(self) -> None:
        """Enter no preço vai para o produto seguinte, com o preço já marcado para digitar por cima."""
        keys = [item.id for item in self.list.items]
        if self.item is not None and self.item.id in keys and keys.index(self.item.id) + 1 < len(keys):
            key = keys[keys.index(self.item.id) + 1]
            self.tree.selection_set(key)
            self.tree.see(key)
            self._selected()
            self.fields["club"].focus_set()
            self.fields["club"].select_range(0, "end")

    def _double(self) -> None:
        if self.item is None:
            return
        if self.item.result is not None:
            webbrowser.open(f"{club.SITE}/admin/discounts/without_points/{self.item.result.id}")
        elif not self.item.code:
            self.change()
        else:
            self.fields["club"].focus_set()

    def change(self) -> None:
        item = self.item
        if item is None or self.list.busy or item.result is not None:
            return

        def done(codes: list[str]) -> None:
            hit = window.options.get(codes[0]) if codes else None
            if hit is None or item not in self.list.items:
                return
            item.normal = "" if item.code else item.normal  # era o preço de outro produto
            item.note, item.named = "", False
            self._work("ciss", "Buscando a cadeia de preço no CISS...", lambda _tell: self.list.choose(item, hit), self.look, ciss=True)
        window = ChooseProducts(self, self.list.data, item.typed or item.query or item.text, item.options, [item.code] if item.code else [], done, single=True)

    def remove(self) -> None:
        if self.item is None or self.list.busy:
            return
        where = self.list.items.index(self.item)
        self.list.items.remove(self.item)
        self.item = self.list.items[min(where, len(self.list.items) - 1)] if self.list.items else None
        self.show()
        if not self.list.items:
            self.turn(writing=True)

    # ---- Foto ---------------------------------------------------------------------------------------
    def _image(self, photo: Photo, side: int) -> ImageTk.PhotoImage:
        with Image.open(BytesIO(photo.data)) as source:
            made = ImageTk.PhotoImage(source.resize((side, side), Image.Resampling.LANCZOS), master=self)
        self._images.append(made)
        return made

    def _show_photos(self) -> None:
        item, self._images = self.item, []
        for child in self.thumbs.winfo_children():
            child.destroy()
        if item is None or item.photo is None:
            self.photo.configure(image="", text="" if item is None else "Sem foto ainda" if item.found is None else "É alguma destas? Clique nela." if item.photos else "Sem foto no Clube e no banco. Escolha uma.")
            self.origin.configure(text="")
        else:
            self.photo.configure(image=self._image(item.photo, SIDE - 4), text="")
            self.origin.configure(text=item.photo.origin)
        for photo in item.photos[:4] if item is not None and (len(item.photos) > 1 or item.photo is None) else []:
            thumb = tk.Label(self.thumbs, image=self._image(photo, THUMB), bg="#FFFFFF", cursor="hand2", highlightthickness=2, highlightbackground=COLORS.primary if photo is item.photo else COLORS.border)
            thumb._sr_theme_keep = True
            thumb.pack(side="left", padx=(0, 4))
            thumb.bind("<Button-1>", lambda _event, chosen=photo: self._use_photo(chosen))
            Tooltip(thumb, photo.origin)

    def _use_photo(self, photo: Photo) -> None:
        if self.item is not None and not self.list.busy and self.item.result is None:
            self.item.photo = photo
            self._show_photos()
            self._repaint(self.item)

    def choose_photo(self) -> None:
        item = self.item
        if item is None or self.list.busy or item.result is not None:
            return

        def use(photo: Photo) -> None:
            if item in self.list.items and self.item is item:
                item.photos = [photo, *(one for one in item.photos if one.data != photo.data)]
                self._use_photo(photo)
        PhotoChooser(self, self.list.bank, item.typed or item.name, use)

    # ---- Datas ----------------------------------------------------------------------------------------
    def _dated(self, key: str, value: str) -> None:
        setattr(self.list, key, value)
        if not self._loading:
            self.say("")  # o recado pedia a data
            for item in self.list.items:
                self._repaint_row(item)
            self._paint()

    def _repaint_row(self, item: Item) -> None:
        text, tone = self.state_of(item)
        if self.tree.exists(item.id):
            self.tree.set(item.id, "state", text)
            self.tree.item(item.id, tags=(tone,) if tone else ())

    # ---- Trabalho ----------------------------------------------------------------------------------------
    def _work(self, kind: str, text: str, work, then, *, ciss: bool = False) -> None:
        """Roda fora da janela. ``then`` só depois que deu certo."""
        made = self.list
        made.busy = "entrar"  # até a tarefa começar de verdade
        self.say(text)
        self.show()

        def guarded(tell):
            made.busy, after = kind, ""  # solta a lista mesmo que a pessoa tenha trocado de aba
            try:
                return work(tell)
            except NeedLogin:
                after = "entrar"  # vai pedir o acesso e recomeçar: até lá ninguém manda de novo
                raise
            finally:
                made.busy = after

        def progress(said: str) -> None:
            self.say(said)
            for item in made.items:
                self._repaint_row(item)

        def done(result) -> None:
            self._stopped()
            then(*([result] if kind == "mandar" else []))

        def failed(error: Exception) -> None:
            self._stopped()
            self.say(explain("Mandar para o Clube", error), "danger")
        ask_ciss(self, made.link if ciss else made.sender.link, guarded, done, failed, self._stopped, progress=progress, name=f"sr-clube-{kind}", **({} if ciss else {"window": ClubLoginWindow}))

    def _stopped(self) -> None:
        self.list.busy = ""
        self.say("")
        self.show()

    def _follow(self) -> None:
        """A aba foi aberta de novo com o envio andando: acompanha pela lista, que é a mesma."""
        if self.list.busy == "entrar":  # o acesso venceu com a outra tela já fechada: ninguém ia pedir para entrar
            self._stopped()
            self.say("O acesso venceu no meio. Aperte o botão de novo para entrar e continuar.", "warning")
        elif self.list.busy:
            for item in self.list.items:
                self._repaint_row(item)
            current = next((item for item in self.list.items if item.id == self.list.current), None)
            self.say(f"Mandando: {current.name}" if current else "Conferindo a lista...")
            self.after(400, self._follow)
        else:
            self._stopped()

    def _add(self, items: list[Item], note: str = "") -> None:
        if len(self.list.items) + len(items) > MOST:
            self.say(f"São muitos produtos de uma vez. O máximo é {MOST} por lista.", "warning")
            return
        self.list.items += items
        self.desk["left"] = note
        self.turn(writing=False)
        self.find()

    def read(self) -> None:
        if self.list.busy:
            return
        items, skipped = parse(self.desk.get("text", ""))
        if not items:
            self.say("Não achei nenhum produto neste texto.", "warning")
            return
        note = f"Não usei: {'; '.join(skipped[:3])}{'...' if len(skipped) > 3 else ''}." if skipped else ""
        self.text.delete("1.0", "end")
        self._wrote()
        self._add(items, note)

    def open_sheet(self, path: str = "") -> None:
        if self.list.busy:
            return
        path = path or filedialog.askopenfilename(parent=self, title="Planilha da promoção", filetypes=[("Planilhas", "*.xlsx *.xlsm"), ("Todos", "*.*")])
        if not path:
            return
        try:
            items, days, without = from_sheet(path)
        except Exception as error:  # noqa: BLE001 - planilha estragada
            self.say(explain("Planilha para o Clube", error), "danger")
            return
        notes = [f"{plural(len(without), 'produto ficou', 'produtos ficaram')} de fora, sem preço Clube na planilha: {'; '.join(without[:3])}{'...' if len(without) > 3 else ''}."] if without else []
        if days is not None:
            first, last = days
            if not self.list.items or not self.list.end_day.strip():
                later = first > datetime.now().date()
                for key, value in (("start_day", f"{first:%d/%m/%Y}" if later else ""), ("start_hour", f"{club_send.OPENS:%H:%M}" if later else ""), ("end_day", f"{last:%d/%m/%Y}")):
                    self.dates[key][0].set(value)
            elif not self._same_days(first, last):  # a lista já tem a data de outra promoção
                for item in items:
                    if not item.end:
                        own_period(item, days)
        if own := [item for item in items if item.end]:
            ends = list(dict.fromkeys(item.end for item in own))
            notes.append(f"{plural(len(own), 'produto ficou', 'produtos ficaram')} com a data da planilha, só {'dele' if len(own) == 1 else 'deles'}: até {' e '.join(ends[:3])}.")
        self._add(items, " ".join(notes))

    def _same_days(self, first, last) -> bool:
        """A planilha vale nos mesmos dias que já estão no alto da lista."""
        today = datetime.now().date()
        try:
            start = moment(self.list.start_day, "0:00").date() if self.list.start_day.strip() else today
            return (max(start, today), moment(self.list.end_day, "0:00").date()) == (max(first, today), last)
        except ValueError:
            return False

    def find(self) -> None:
        self._work("ciss", "Procurando os produtos no CISS...", self.list.resolve, self.look, ciss=True)

    def look(self) -> None:
        if self.list.busy or not any(item.code and item.found is None and item.result is None for item in self.list.items):
            self._after_look()
            return
        self._work("clube", "Conferindo no Clube, sem mudar nada...", self.list.look, self._after_look)

    def _after_look(self) -> None:
        note = self.desk.pop("left", "")
        waiting = [item for item in self.list.items if item.result is None and self.list.missing(item)]
        if waiting and not self.list.end_day.strip():
            self.say(f"{note} Diga em cima até quando a oferta vale.".strip(), "warning")
            return
        self.say(" ".join(part for part in (note, "Clique nas linhas em vermelho para arrumar." if waiting else "Confira a lista. Nada foi para o Clube ainda.") if part), "warning" if note or waiting else "muted")

    def another(self) -> None:
        if self.list.busy:
            return
        left = [item for item in self.list.items if item.result is None]
        if left and not messagebox.askyesno("Outra lista", f"{plural(len(left), 'produto ainda não foi', 'produtos ainda não foram')} para o Clube. Limpar a lista mesmo assim?", parent=self, default="no"):
            return
        self.list.items.clear()
        self.item = None
        for key, value in (("start_day", ""), ("start_hour", ""), ("end_day", ""), ("end_hour", "23:59")):  # a data da lista passada não pode ir na nova
            self.dates[key][0].set(value)
        self.turn(writing=True)

    # ---- Mandar ---------------------------------------------------------------------------------------------
    def question(self) -> str:
        """O resumo antes de mandar, com o que merece atenção."""
        ready = self.list.waiting()
        spans = [self.list.period(item) for item in ready]
        now = datetime.now()

        def when(moment: datetime) -> str:
            return "agora" if moment <= now else f"{moment:%d/%m/%Y às %H:%M}"
        starts, ends = {when(start) for start, _end in spans}, {when(end) for _start, end in spans}
        lines = [f"Mandar {plural(len(ready), 'cadastro', 'cadastros')} para o Clube SR, só na loja de Santa Juliana?", "",
                 f"Começa: {starts.pop() if len(starts) == 1 else 'datas diferentes na lista'}", f"Termina: {ends.pop() if len(ends) == 1 else 'datas diferentes na lista'}"]
        doubts = [f"{item.name}: {note}" for item in ready for note in self.list.warnings(item, now)]
        doubts += [f"{item.name}: vai até {end:%d/%m/%Y}, mais de dois meses" for item, (_start, end) in zip(ready, spans, strict=True) if club_send.far(end)]
        if doubts:
            lines += ["", "Confira:", *(f"• {text}" for text in doubts[:6]), *([f"... e mais {len(doubts) - 6}"] if len(doubts) > 6 else [])]
        left = sum(1 for item in self.list.items if item.result is None) - len(ready)
        if left:
            lines += ["", f"{plural(left, 'produto fica', 'produtos ficam')} de fora até você arrumar."]
        return "\n".join(lines)

    def send(self) -> None:
        if self.list.busy or not self.list.waiting():
            return
        if not messagebox.askyesno("Mandar para o Clube SR", self.question(), parent=self):
            return
        if not self.list.waiting():  # a hora passou com a pergunta aberta
            self.show()
            return
        self.list.fix_dates()
        for key in ("start_day", "end_day"):
            self.dates[key][0].set(getattr(self.list, key))

        def sent(item: Item, offer) -> None:
            access.note("price_changed", f"Clube SR nº {item.result.id}: {offer.name} por R$ {reais(offer.club)}, de {offer.start:%d/%m/%Y %H:%M} até {offer.end:%d/%m/%Y %H:%M}"
                        + (" (tirado do ar)" if item.result.withdrawn else ""))
        self._work("mandar", "Mandando para o Clube...", lambda tell: self.list.send(tell, sent), self._sent)

    def halt(self) -> None:
        self.list.stop.set()
        self.say("Parando depois deste produto...")

    def _sent(self, many: int) -> None:
        wrong = [item for item in self.list.items if item.error or item.result is not None and (item.result.withdrawn or item.result.notes)]
        text = f"{plural(many, 'cadastro foi', 'cadastros foram')} para o Clube, e conferi cada um no site."
        if wrong:
            self.say(f"{text} {plural(len(wrong), 'precisa', 'precisam')} da sua atenção: veja na coluna Situação.", "warning")
        else:
            self.say(f"Pronto! {text}", "success")


__all__ = ["ClubListView"]
