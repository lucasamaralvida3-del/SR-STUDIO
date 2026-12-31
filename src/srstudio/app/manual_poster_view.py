"""Cartaz manual: a tela para escolher o modelo, preencher e imprimir (Beta 1.20)."""
from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from tkinter import messagebox, ttk

from PIL import Image, ImageTk

from srstudio import access
from srstudio.app.background import run_background
from srstudio.app.ciss_login import ask_ciss
from srstudio.app.components import card
from srstudio.app.design import COLORS, FONT, LAYOUT
from srstudio.app.fitting import wrap
from srstudio.app.greens_view import FONT_NOTE, GreensPicker, font_right, printed_prices
from srstudio.app.poster_output import PosterOutput
from srstudio.app.ui_kit import Tooltip
from srstudio.diagnostics.day_panel import plural, search_prices
from srstudio.diagnostics.error_log import explain
from srstudio.posters import halves, manual
from srstudio.posters.manual import MODELS, ManualBook, ManualPoster
from srstudio.products.ciss import bare
from srstudio.products.greens import Green, GreensBook
from srstudio.products.shelf import ShelfBook

KEPT_FIELDS = ("model", "campaign", "validity")  # o que continua preenchido no próximo cartaz
SAMPLES = {
    "one": ManualPoster("one", "CAFÉ 500G", "OFERTA", "14,99", validity="24/12/2026"),
    "two": ManualPoster("two", "CAFÉ 500G", "OFERTA", "14,99", "12,99", validity="24/12/2026"),
    "club": ManualPoster("club", "CAFÉ 500G", "", "12,99", validity="24/12/2026"),
    "wholesale": ManualPoster("wholesale", "CAFÉ 500G", "", "14,99", "12,99", "6"),
    "sale": ManualPoster("sale", "CAFÉ 500G", "", "14,99"),
    "half": ManualPoster("half", "VAGEM", price="14,78", unit="KG", below_name="JILÓ", below_price="8,99"),
}


class ManualPosterView(PosterOutput, tk.Frame):
    output_title = "Cartaz manual"
    ask_sheet = True

    def __init__(self, master: tk.Widget, project, data_dir: Path, *, toast=None, settings=None, start: ManualPoster | None = None,
                 on_settings: Callable[..., object] | None = None, desk: dict | None = None, shelves: ShelfBook | None = None, live=None,
                 sender=None, ciss=None) -> None:
        super().__init__(master, bg=COLORS.bg)
        self.pack(fill="both", expand=True, padx=LAYOUT["page_pad_x"], pady=(16, 14))
        self.project, self.data_dir, self.toast = project, Path(data_dir), toast
        self.settings, self.on_settings = settings, on_settings
        self.book = ManualBook(self.data_dir / "cartaz-manual.json")
        # A mesa fica com o programa: ir a outra tela e voltar não perde a lista nem o cartaz começado.
        self.desk = desk if desk is not None else {}
        self.items: list[ManualPoster] = self.desk.setdefault("items", [])
        self.live = live  # as verduras direto do CISS (1.53)
        self.sender, self.ciss = sender, ciss  # mandar para o Clube SR (2.03)
        self.shelves, self.greens = shelves, GreensBook(self.data_dir / "verduras.json")
        self.picker: GreensPicker | None = None  # as verduras do 208, só no "Meio a meio"
        self._from_greens: list[ManualPoster] = []
        self._placed: dict[str, str] = self.desk.setdefault("placed", {})  # código da verdura → preço que a lista pôs no cartaz
        self.busy = False
        self._loading = True
        self._strict = False  # depois de tentar gerar, os campos que faltam ficam marcados até serem preenchidos
        self._preview_after = None
        self._answer: tuple[Image.Image | None, str] | None = None  # a arte (ou o erro) do PowerPoint, até alguma coisa mudar
        self._photos: dict[str, ImageTk.PhotoImage] = {}
        self._matches: list = []
        self._picked_code = self._picked_below = ("", "")  # o código só vale enquanto o nome for o do produto escolhido
        first = start or self.desk.get("now") or ManualPoster(campaign=getattr(settings, "manual_campaign", "") or "OFERTA ESPECIAL")
        self.vars = {key: tk.StringVar(self) for key in ("name", "campaign", "price", "second", "quantity", "unit", "validity", "limit", "copies",
                                                               "below_name", "below_price", "below_unit")}
        self.code_text, self._code_note = tk.StringVar(self), ("", "muted")
        self._code_rows: list = []
        self.near_expiry = tk.BooleanVar(self, value=False)
        self.repeat = tk.BooleanVar(self, value=False)
        self.model = first.model

        # O nome da tela já está na barra de cima: aqui o espaço é do cartaz, para caber também em tela pequena.
        self.models = tk.Frame(self, bg=COLORS.bg)
        self.models.pack(fill="x", pady=(0, 12))
        self.model_cards: dict[str, tuple[tk.Frame, list[tk.Widget]]] = {}
        self._build_models()

        body = tk.Frame(self, bg=COLORS.bg)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3, uniform="manual")
        body.columnconfigure(1, weight=2, uniform="manual")
        body.rowconfigure(0, weight=1)
        left = tk.Frame(body, bg=COLORS.bg)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        self.form = card(left)
        self.form.pack(fill="x")
        self._build_actions(left)
        self._build_list(left)
        self._build_preview(body)
        for variable in (*self.vars.values(), self.near_expiry, self.repeat):
            variable.trace_add("write", self._changed)
        self._fill(first)
        self._show_list()
        self._follow_prices()

    # ---- Modelos ----------------------------------------------------------
    def _build_models(self) -> None:
        for column, model in enumerate(MODELS):
            self.models.columnconfigure(column, weight=1, uniform="modelos")
            box = card(self.models)
            box.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 5, 0 if column == len(MODELS) - 1 else 5))
            box.configure(cursor="hand2", highlightthickness=2)
            thumb = tk.Label(box, bg=COLORS.surface, bd=0, cursor="hand2")
            try:
                image = manual.preview(SAMPLES[model.id], 180).resize((46, 64), Image.Resampling.LANCZOS)
                frame = Image.new("RGB", (48, 66), COLORS.border_strong)
                frame.paste(image, (1, 1))
                self._photos[model.id] = ImageTk.PhotoImage(frame, master=self)
                thumb.configure(image=self._photos[model.id])
            except (OSError, ValueError, KeyError):
                pass  # sem a miniatura o modelo continua escolhível pelo nome
            thumb.pack(side="left", padx=(8, 8), pady=9)
            words = tk.Frame(box, bg=COLORS.surface, cursor="hand2")
            words.pack(side="left", fill="x", expand=True, padx=(0, 4))
            name = tk.Label(words, text=model.name, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["body"], "bold"), anchor="w", cursor="hand2")
            name.pack(fill="x")
            detail = tk.Label(words, text=model.detail, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["micro"]), anchor="w",
                              justify="left", wraplength=150, cursor="hand2")
            detail.pack(fill="x")
            wrap(detail, words)
            wrap(name, words)
            parts = [box, thumb, words, name, detail]
            for part in parts:
                part.bind("<Button-1>", lambda _event, key=model.id: self.choose(key))
            self.model_cards[model.id] = (box, parts)

    def choose(self, model: str) -> None:
        """Troca o modelo sem perder o que já foi digitado."""
        if model not in self.model_cards or self.busy:
            return
        if "half" in (model, self.model) and model != self.model and not self.vars["name"].get().strip():
            self.vars["unit"].set("KG" if model == "half" else "UN")  # verdura é por quilo
        self.model = model
        self._paint_models()
        self._build_form()
        self._show_list()
        self._changed()

    def _paint_models(self) -> None:
        for key, (box, parts) in self.model_cards.items():
            chosen = key == self.model
            box.configure(highlightbackground=COLORS.primary if chosen else COLORS.border, highlightcolor=COLORS.primary if chosen else COLORS.border)
            for part in parts:  # a cor de dentro também muda: no modo noturno só a borda quase não aparece
                part.configure(bg=COLORS.primary_soft if chosen else COLORS.surface)

    # ---- Campos -----------------------------------------------------------
    def _build_form(self) -> None:
        for child in self.form.winfo_children():
            if not getattr(child, "_sr_corner", False):
                child.destroy()
        spec = manual.BY_ID[self.model]
        if self.ciss is not None:
            self._build_code()
        grid = tk.Frame(self.form, bg=COLORS.surface)
        grid.pack(fill="x", padx=16, pady=(4 if self.ciss is not None else 12, 14))
        for column in range(60):  # 60 divide certo por 3, 4 e 5 campos na mesma linha
            grid.columnconfigure(column, weight=1, uniform="campos")
        self.field_labels: dict[str, tk.Label] = {}

        def field(name: str, row: int, column: int, span: int, make) -> tk.Widget:
            box = tk.Frame(grid, bg=COLORS.surface)
            box.grid(row=row, column=column, columnspan=span, sticky="new", padx=5, pady=4)
            text = {"copies": "Cópias", "again": "Fazer de novo"}.get(name) or manual.label_of(spec, name)
            label = tk.Label(box, text=text, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["small"], "bold"), anchor="w")
            label.pack(fill="x", pady=(0, 3))
            self.field_labels[name] = label
            widget = make(box)
            widget.pack(fill="x")
            return widget

        def entry(name: str, size: int = 11, width: int = 20):
            return lambda box: ttk.Entry(box, textvariable=self.vars[name], font=(FONT["family"], size), width=width)

        def units(name: str, size: int = 13):
            def make(box: tk.Frame) -> tk.Widget:
                chosen = ttk.Combobox(box, textvariable=self.vars[name], values=manual.UNITS, state="readonly", font=(FONT["family"], size), width=9)
                chosen.bind("<MouseWheel>", lambda _event: "break")
                return chosen
            return make

        def copies(box: tk.Frame) -> tk.Widget:
            return ttk.Spinbox(box, textvariable=self.vars["copies"], from_=1, to=manual.MAX_COPIES, font=(FONT["family"], 13), width=6)

        half = "below" in spec.fields
        name_box = field("name", 0, 0, 24 if half else 42, entry("name", 13))
        self.name_entry = name_box
        self.matches = tk.Listbox(name_box.master, height=4, relief="flat", bd=0, activestyle="none", bg=COLORS.surface_alt, fg=COLORS.text,
                                  selectbackground=COLORS.primary, selectforeground=COLORS.text_on_primary, highlightthickness=1,
                                  highlightbackground=COLORS.border, font=(FONT["family"], FONT["body"]))
        self.matches.bind("<<ListboxSelect>>", self._use_match)
        name_box.bind("<KeyRelease>", self._look_up)
        name_box.bind("<Escape>", lambda _event: self.matches.pack_forget())
        name_box.bind("<Down>", self._enter_matches)
        self.again = field("again", 0, 45 if half else 42, 15 if half else 18, lambda box: ttk.Combobox(box, state="readonly", font=(FONT["family"], 11), width=12))
        self.again.bind("<<ComboboxSelected>>", self._use_again)
        self.again.bind("<MouseWheel>", lambda _event: "break")
        self._show_again()
        row = 1
        if "campaign" in spec.fields:
            field("campaign", row, 0, 60, entry("campaign"))
            row += 1
        numbers = [name for name in ("price", "second", "quantity") if name in spec.fields]
        span = 60 // (len(numbers) + 2)
        if half:  # duas linhas iguais, como na folha: em cima e embaixo
            field("price", 0, 24, 10, entry("price", 13, 7))
            field("unit", 0, 34, 11, units("unit"))
            self.below = [field("below_name", 1, 0, 24, entry("below_name", 13)), field("below_price", 1, 24, 10, entry("below_price", 13, 7)),
                          field("below_unit", 1, 34, 11, units("below_unit"))]
            field("copies", 1, 45, 15, copies)
        else:
            for index, name in enumerate(numbers):
                field(name, row, index * span, span, entry(name, 13))
            field("unit", row, len(numbers) * span, span, units("unit"))
            field("copies", row, (len(numbers) + 1) * span, span, copies)
        row += 1
        if "validity" in spec.fields:
            dates = field("validity", row, 0, 30, entry("validity"))
            chips = tk.Frame(dates.master, bg=COLORS.surface)
            chips.pack(fill="x", pady=(5, 0))
            for text, value in manual.quick_dates():
                chip = tk.Label(chips, text=text, bg=COLORS.primary_soft, fg=COLORS.primary, padx=7, pady=3, cursor="hand2",
                                font=(FONT["family"], FONT["micro"], "bold"))
                chip.pack(side="left", padx=(0, 5))
                chip.bind("<Button-1>", lambda _event, date=value: self.vars["validity"].set(date))
                Tooltip(chip, value)
            limit = field("limit", row, 30, 30, entry("limit"))
            tk.Label(limit.master, text="Só se tiver. Exemplo: 6 UN", bg=COLORS.surface, fg=COLORS.text_subtle, font=(FONT["family"], FONT["micro"]),
                     anchor="w").pack(fill="x", pady=(5, 0))
            row += 1
        self.near_box = ttk.Checkbutton(grid, text="Avisar no cartaz: PRODUTO PRÓXIMO À VALIDADE", variable=self.near_expiry, cursor="hand2")
        if manual.has_band(spec):
            self.near_box.grid(row=row, column=0, columnspan=38, sticky="w", padx=5, pady=(6, 0))
        self.club_button = ttk.Button(grid, text="Mandar para o Clube SR...", style="Secondary.TButton", command=self.to_club)
        self.club_button.grid(row=row, column=38, columnspan=22, sticky="e", padx=5, pady=(6, 0))
        Tooltip(self.club_button, "Abre a conferência: foto, códigos, preço e data. Só na loja de Santa Juliana.")
        self._paint_club()
        self.repeat_box = ttk.Checkbutton(grid, text="Repetir o mesmo embaixo", variable=self.repeat, cursor="hand2", command=self._paint_below)
        if half:
            self.repeat_box.grid(row=row, column=0, columnspan=24, sticky="w", padx=5, pady=(6, 0))
            self._paint_below()
        self.hint = tk.Label(grid if half else self.form, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w", justify="left", wraplength=640)
        if half:  # ao lado, para sobrar altura para a lista das verduras
            self.hint.grid(row=row, column=24, columnspan=36, sticky="ew", padx=5, pady=(6, 0))
            self.hint.configure(wraplength=300)
            wrap(self.hint, least=120)
        else:
            self.hint.pack(fill="x", padx=21, pady=(0, 10))

    def _build_code(self) -> None:
        """Bipar ou digitar o código: o nome e o preço vêm do sistema."""
        line = tk.Frame(self.form, bg=COLORS.surface)
        line.pack(fill="x", padx=21, pady=(12, 0))
        tk.Label(line, text="Código do produto", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["small"], "bold")).pack(side="left", padx=(0, 8))
        self.code_entry = ttk.Entry(line, textvariable=self.code_text, font=(FONT["family"], 12), width=14)
        self.code_entry.pack(side="left")
        self.code_entry.bind("<Return>", lambda _event: self.by_code() or "break")
        self.code_entry.bind("<FocusIn>", lambda _event: self.code_entry.after_idle(self.code_entry.select_range, 0, "end"))
        self.code_button = ttk.Button(line, text="Buscar", style="Secondary.TButton", command=self.by_code)
        self.code_button.pack(side="left", padx=(8, 10))
        self.code_note = tk.Label(line, bg=COLORS.surface, font=(FONT["family"], FONT["small"]), anchor="w", justify="left", wraplength=300)
        self.code_note.pack(side="left", fill="x", expand=True)
        wrap(self.code_note, least=120)
        self.code_matches = tk.Listbox(self.form, height=3, relief="flat", bd=0, activestyle="none", bg=COLORS.surface_alt, fg=COLORS.text, selectbackground=COLORS.primary,
                                       selectforeground=COLORS.text_on_primary, highlightthickness=1, highlightbackground=COLORS.border, font=(FONT["family"], FONT["body"]))
        self.code_matches.bind("<<ListboxSelect>>", self._use_code_match)
        self._say_code(*self._code_note)

    def _say_code(self, text: str, tone: str = "muted") -> None:
        self._code_note = (text, tone)
        if self.ciss is not None:
            self.code_note.configure(text=text or "Bipe ou digite e aperte Enter: o nome e o preço vêm do sistema.",
                                     fg={"danger": COLORS.danger, "warning": COLORS.warning, "success": COLORS.success}.get(tone, COLORS.text_muted))

    def by_code(self) -> None:
        if self.ciss is None or self.busy:
            return
        code = bare(self.code_text.get())
        self.code_matches.pack_forget()
        if not code or code == "0":
            self._say_code("Digite só os números do código.", "danger")
            return
        self._say_code("Procurando no sistema...")

        def done(rows: list) -> None:
            if bare(self.code_text.get()) != code:
                return  # já bipou outro
            self._code_rows = rows
            if len(rows) == 1:
                self.use_system(*rows[0])
            elif rows:
                self.code_matches.delete(0, "end")
                for hit, item, deal in rows:
                    self.code_matches.insert("end", f"  {hit.name}   ·   R$ {manual.reais(manual.system_price(item, deal)[0])}")
                self.code_matches.pack(fill="x", padx=21, pady=(6, 0), after=self.code_entry.master)
                self._say_code("Mais de um produto usa este código. Escolha embaixo.", "warning")
            else:
                self._say_code(f"Não achei o código {code} no sistema.", "danger")

        ask_ciss(self, self.ciss, lambda: manual.from_system(self.ciss, code), done, lambda error: self._say_code(explain("Cartaz manual", error), "danger"),
                 lambda: self._say_code(""), name="sr-manual-codigo")

    def _use_code_match(self, _event=None) -> None:
        if chosen := self.code_matches.curselection():
            self.code_matches.pack_forget()
            self.use_system(*self._code_rows[chosen[0]])

    def use_system(self, hit, item, deal) -> None:
        """Põe no cartaz o produto do sistema. O preço é o da promoção que vale hoje; sem promoção, o de venda."""
        poster, note = manual.with_system(self.current(), hit, item, deal, bare(self.code_text.get()))
        self._code_note = note
        self._fill(poster)
        self.code_entry.focus_set()

    def _paint_below(self) -> None:
        for widget in self.below:
            free = "readonly" if isinstance(widget, ttk.Combobox) else "normal"
            widget.configure(state="disabled" if self.repeat.get() else free)

    def _paint_club(self) -> None:
        """O botão só existe com "próximo à validade" marcado, em modelo que tem a data da promoção."""
        show = self.sender is not None and self.near_expiry.get() and "validity" in manual.BY_ID[self.model].fields and access.can("prices")
        self.club_button.grid() if show else self.club_button.grid_remove()

    def to_club(self) -> None:
        poster = self.current()
        if self.busy or not poster.near_expiry:
            return
        if manual.problems(poster):
            self._show_hint(poster, strict=True)
            return
        from srstudio.app.club_send_view import ClubSendWindow

        ClubSendWindow(self, self.sender, poster, ciss=self.ciss, desk=self.desk.setdefault("clube", {}))

    def _changed(self, *_args) -> None:
        if self._loading:
            return
        self._answer = None
        self._draw_soon()

    def _draw_soon(self) -> None:
        if self._preview_after is not None:
            self.after_cancel(self._preview_after)
        self._preview_after = self.after(45, self._show_preview)

    def current(self) -> ManualPoster:
        values = {key: variable.get() for key, variable in self.vars.items()}
        (name, code), (below, below_code) = self._picked_code, self._picked_below
        if manual.same_product(name, values["name"]):
            name = values["name"].strip()  # só acertou a escrita: continua sendo o mesmo produto
        return ManualPoster.from_dict({**values, "model": self.model, "near_expiry": bool(self.near_expiry.get()), "repeat": bool(self.repeat.get()),
                                       "code": code if values["name"].strip() == name else "",
                                       "below_code": below_code if values["below_name"].strip() == below else ""})

    def _fill(self, poster: ManualPoster) -> None:
        self._loading = True
        self._strict = False
        self._answer = None
        self.model = poster.model
        for key, variable in self.vars.items():
            value = str(getattr(poster, key))
            if key in ("campaign", "validity") and not value and key not in poster.spec.fields:
                continue  # o modelo não usa este campo: fica guardado para quando voltar a um que usa
            variable.set(value)
        self.near_expiry.set(poster.near_expiry)
        self.repeat.set(poster.repeat)
        self._picked_code = (poster.name.strip(), poster.code)
        if poster.code != bare(self.code_text.get()):
            self._code_note = ("", "muted")
        self.code_text.set(poster.code)
        self._picked_below = (poster.below_name.strip(), poster.below_code)
        self._loading = False
        self._paint_models()
        self._build_form()
        self._show_list()
        self._show_preview()

    # ---- Produtos da planilha ------------------------------------------------
    def _look_up(self, event=None) -> None:
        if event is not None and event.keysym in ("Escape", "Return", "Tab", "Up", "Down", "Shift_L", "Shift_R"):
            return
        text = self.vars["name"].get().strip()
        self._matches = search_prices(self.project, text, 12) if len(text) >= 2 else []
        if not self._matches or (len(self._matches) == 1 and self._matches[0].product.name == text):
            self.matches.pack_forget()
            return
        self.matches.delete(0, "end")
        for row in self._matches:
            price = manual.reais(row.main)
            second = manual.reais(row.second)
            self.matches.insert("end", f"  {row.product.name}   ·   {row.origin}" + (f"   ·   R$ {price}" if price else "") + (f" / R$ {second}" if second else ""))
        self.matches.configure(height=min(4, len(self._matches)))
        self.matches.pack(fill="x", pady=(4, 0))

    def _enter_matches(self, _event=None) -> str:
        if self.matches.winfo_manager():
            self.matches.focus_set()
            self.matches.selection_clear(0, "end")
            self.matches.selection_set(0)
            self.matches.bind("<Return>", self._use_match)
        return "break"

    def _use_match(self, _event=None) -> None:
        chosen = self.matches.curselection()
        if not chosen or chosen[0] >= len(self._matches):
            return
        row = self._matches[chosen[0]]
        poster = manual.from_product(row.product, wholesale=row.wholesale)
        now = self.current()
        if now.spec.id == "half":  # só a metade de cima muda; o modelo e o produto de baixo ficam
            now.name, now.code, now.unit = poster.name, poster.code, poster.unit
            now.price = manual.reais(row.product.retail_price or row.product.price) if row.wholesale else poster.price
            self._fill(now)
            return
        poster.campaign = poster.campaign or now.campaign or getattr(self.settings, "manual_campaign", "")
        poster.validity = poster.validity or now.validity
        poster.copies = now.copies
        self._fill(poster)

    # ---- Fazer de novo -----------------------------------------------------
    def _show_again(self) -> None:
        self.again.configure(values=[f"{manual.name_of(item)}  ·  {item.spec.name}" for item in self.book.items] or ["Nenhum cartaz feito ainda"])
        self.again.set("Últimos cartazes")

    def _use_again(self, _event=None) -> None:
        index = self.again.current()
        self.again.set("Últimos cartazes")
        if 0 <= index < len(self.book.items) and not self.busy:
            self._fill(ManualPoster.from_dict(asdict(self.book.items[index])))

    # ---- Prévia -------------------------------------------------------------
    def _build_preview(self, body: tk.Frame) -> None:
        panel = card(body)
        panel.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        top = tk.Frame(panel, bg=COLORS.surface)
        top.pack(fill="x", padx=16, pady=(12, 8))
        tk.Label(top, text="Prévia", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["section"], "bold")).pack(side="left")
        self.real = ttk.Button(top, text="Ver pelo PowerPoint", style="Ghost.TButton", command=self._real_preview)
        self.real.pack(side="right")
        self.preview_note = tk.Label(panel, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w", justify="left", wraplength=420)
        self.preview_note.pack(side="bottom", fill="x", padx=16, pady=(6, 12))
        wrap(self.preview_note, least=120)
        self.paper = tk.Label(panel, bg=COLORS.surface_alt, bd=0)
        self.paper._sr_theme_keep = True
        self.paper.pack(fill="both", expand=True, padx=16)
        self.paper.bind("<Configure>", lambda _event: self._loading or self._draw_soon())

    def _show_preview(self) -> None:
        self._preview_after = None
        poster = self.desk["now"] = self.current()
        if not poster.code and self._picked_code[1] and bare(self.code_text.get()) == self._picked_code[1]:
            self.code_text.set("")  # escreveu outro produto por cima: o código não é mais o dele
            self._say_code("")
        self._paint_club()
        try:
            shown = self._shown(poster)
            self._put(manual.preview(shown, self._paper_width(manual.model_path(shown))))
            self.preview_note.configure(text="Acompanha o que você digita. O cartaz sai no modelo oficial do PowerPoint." if shown is poster
                                        else "A primeira folha das verduras marcadas na lista.")
            if shown.spec.id == "half" and halves.font_missing():
                self.preview_note.configure(text=FONT_NOTE)
            if self._answer is not None:  # só o tamanho da janela mudou: a resposta do PowerPoint continua à vista
                self._show_answer(shown, *self._answer)
        except (OSError, ValueError, KeyError) as error:
            self.preview_note.configure(text=f"Não deu para desenhar a prévia: {explain('Cartaz manual', error)}")
        self._show_hint(poster)

    def _show_answer(self, poster: ManualPoster, image: Image.Image | None, text: str) -> None:
        self._answer = image, text
        if image is not None:
            width = self._paper_width(manual.model_path(poster))
            self._put(image.resize((width, round(image.height * width / image.width)), Image.Resampling.LANCZOS))
        self.preview_note.configure(text=text)

    @staticmethod
    def _started(poster: ManualPoster) -> bool:
        keys = ("name", "price", "second") + (("below_name", "below_price") if poster.spec.id == "half" and not poster.repeat else ())
        return any(str(getattr(poster, key)).strip() for key in keys)

    def _marked(self) -> list[ManualPoster]:
        """As folhas das verduras marcadas embaixo; só contam com o "Meio a meio" escolhido."""
        return self.picker.posters() if self.picker is not None and self.model == "half" else []

    def _shown(self, poster: ManualPoster) -> ManualPoster:
        """O cartaz da prévia: o que está sendo digitado ou, com os campos vazios, a primeira folha marcada na lista."""
        return poster if self._started(poster) else next(iter(self._marked()), poster)

    def _paper_width(self, model: Path) -> int:
        from srstudio.posters.live_preview import read_slide

        slide = read_slide(model)
        room_w, room_h = max(200, self.paper.winfo_width() - 24), max(260, self.paper.winfo_height() - 24)
        return max(160, min(room_w, int(room_h * slide.width / slide.height), 760))

    def _put(self, image: Image.Image) -> None:
        framed = Image.new("RGB", (image.width + 2, image.height + 2), COLORS.border_strong)
        framed.paste(image, (1, 1))
        self._photo = ImageTk.PhotoImage(framed, master=self)
        self.paper.configure(image=self._photo)

    def _show_hint(self, poster: ManualPoster, *, strict: bool = False) -> None:
        missing = manual.problems(poster)
        strict = self._strict = bool(missing) and (strict or self._strict)
        for name, label in self.field_labels.items():
            label.configure(fg=COLORS.danger if strict and name in missing else COLORS.text)
        notes = [] if missing else manual.cautions(poster)
        if strict and missing:
            self.hint.configure(text="  ".join(missing.values()), fg=COLORS.danger)
        elif notes:
            self.hint.configure(text="Atenção: " + " ".join(notes), fg=COLORS.warning)
        else:
            empty = ("Digite os dois produtos, ou marque as verduras na lista de baixo." if poster.spec.id == "half"
                     else "Digite o nome ou escolha um produto da planilha, que já vem com o preço.")
            self.hint.configure(text=empty if not poster.name.strip()
                                else "Cartaz pronto para sair." if not missing else "", fg=COLORS.text_muted)
        self._paint_buttons()

    def _real_preview(self) -> None:
        """A mesma arte que vai para o papel, feita pelo PowerPoint."""
        poster = self._shown(self.current())
        if self.busy:
            return
        if manual.problems(poster):
            self._show_hint(poster, strict=True)
            return
        from srstudio.posters.staging import PosterStagingService

        self._set_busy(True, "Abrindo o modelo no PowerPoint...")

        def work():
            if poster.spec.id == "half":
                return halves.picture(manual.sheet_of(poster))
            staging = PosterStagingService()
            product = manual.to_product(poster)
            artifact = staging.stage_many([product], poster.spec.kind).artifacts
            if not artifact or not artifact[0].valid:
                raise RuntimeError(artifact[0].error if artifact else "O PowerPoint não devolveu o cartaz.")
            with Image.open(artifact[0].path) as source:
                image = source.convert("RGB")
            image.thumbnail((900, 1260), Image.Resampling.LANCZOS)
            return manual.with_band(image, poster)

        def done(image) -> None:
            self._set_busy(False)
            self._show_answer(poster, image, "Esta é a arte do PowerPoint, igual à do papel.")

        def failed(error: Exception) -> None:
            self._set_busy(False)
            self._show_answer(poster, None, f"O PowerPoint não abriu o modelo: {str(error).strip().splitlines()[0][:180] if str(error).strip() else 'sem detalhe'}")

        run_background(self, work, done, failed, name="sr-cartaz-manual-previa")

    # ---- Lista --------------------------------------------------------------
    def _build_list(self, left: tk.Frame) -> None:
        panel = self.panel = card(left)
        panel.pack(fill="both", expand=True, pady=(12, 0))
        top = self.list_top = tk.Frame(panel, bg=COLORS.surface)
        top.pack(fill="x", padx=16, pady=(10, 6))
        self.list_title = tk.Label(top, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["body"], "bold"), anchor="w")
        self.list_buttons = []
        for text, command in (("Esvaziar", self._empty), ("Tirar", self._take_out), ("Editar", self._edit)):
            button = ttk.Button(top, text=text, style="Toolbar.TButton", command=command)
            button.pack(side="right", padx=(6, 0))
            self.list_buttons.append(button)
        self.list_title.pack(side="left", fill="x", expand=True)  # depois dos botões: em janela estreita quem encurta é a frase
        columns = (("name", "Produto", 230, True), ("model", "Modelo", 130, True), ("price", "Preço", 110, False), ("copies", "Cópias", 55, False))
        self.tree = ttk.Treeview(panel, columns=[item[0] for item in columns], show="headings", height=3, selectmode="browse")
        for key, title, width, stretch in columns:
            self.tree.heading(key, text=title, anchor="w")
            self.tree.column(key, width=width, minwidth=50, stretch=stretch, anchor="w")
        self.tree.pack(fill="both", expand=True, padx=16, pady=(0, 12))
        self.tree.bind("<Double-1>", lambda _event: self._edit())
        self.tree.bind("<Delete>", lambda _event: self._take_out())

    def _show_panel(self) -> None:
        """No "Meio a meio" a parte de baixo é das verduras do relatório; a lista só divide o lugar quando tem cartaz nela."""
        half = self.model == "half" and self.shelves is not None
        if half and self.picker is None:
            self.picker = GreensPicker(self.panel, self.greens, self.shelves, self.desk.setdefault("verduras", {}), on_change=self._greens_changed,
                                       on_place=self._place, start_marked=False, live=self.live)
        for part in (self.list_top, self.tree, self.picker):
            if part is not None:
                part.pack_forget()
        if not half or self.items:
            self.list_top.pack(fill="x", padx=16, pady=(10, 6))
            self.tree.configure(height=min(3, len(self.items)) if half else 3)
            self.tree.pack(fill="x" if half else "both", expand=not half, padx=16, pady=(0, 12))
        if half:
            self.picker.pack(fill="both", expand=True)

    def _place(self, green: Green, top: bool) -> None:
        """Leva a verdura escolhida para a metade de cima ou de baixo do cartaz."""
        now = self.current()
        self._placed[green.code] = manual.reais(green.price)
        if top:
            now.name, now.price, now.unit, now.code = green.name, manual.reais(green.price), green.unit, green.code
        else:
            now.below_name, now.below_price, now.below_unit, now.below_code = green.name, manual.reais(green.price), green.unit, green.code
            now.repeat = False
        self._fill(now)

    def _greens_changed(self) -> None:
        self._changed()
        if self.picker is not None:
            self._follow_prices()

    def _follow_prices(self) -> None:
        """O preço que veio da lista das verduras acompanha a lista, aqui ou na aba Verduras. O que a pessoa digitou por cima fica."""
        if not self._placed or self.shelves is None or self.busy:
            return
        greens = self.picker.greens if self.picker is not None else self.greens.rows(self.shelves)
        fresh = {item.code: item for item in greens if item.code in self._placed and manual.reais(item.price) != self._placed[item.code]}
        if not fresh:
            return
        now, moved = self.current(), {}
        for poster in (*self.items, now):
            for code_key, price_key in (("code", "price"), ("below_code", "below_price")):
                item = fresh.get(getattr(poster, code_key))
                if item is not None and getattr(poster, price_key) == self._placed[item.code]:
                    setattr(poster, price_key, manual.reais(item.price))
                    moved[item.name] = f"{item.name} R$ {manual.reais(item.price)}"
        self._placed.update({code: manual.reais(item.price) for code, item in fresh.items()})
        if moved:
            self._fill(now)
            self.status.configure(text=f"Preço novo no cartaz: {', '.join(moved.values())}.")

    def _show_list(self) -> None:
        if not hasattr(self, "tree"):
            return
        self._show_panel()
        self.tree.delete(*self.tree.get_children())
        for index, item in enumerate(self.items):
            second = f" / {item.second}" if "second" in item.spec.fields else f" / {item.below_price}" if item.spec.id == "half" and not item.repeat else ""
            self.tree.insert("", "end", iid=str(index), values=(manual.name_of(item), item.spec.name, f"R$ {item.price}{second}", item.copies))
        self._paint_buttons()

    def add(self) -> None:
        poster = self.current()
        if self.busy:
            return
        if manual.problems(poster):
            self._show_hint(poster, strict=True)
            return
        self.items.append(poster)
        self._show_list()
        self._clear_form()

    def _clear_form(self) -> None:
        now = self.current()
        self._fill(ManualPoster(**{key: getattr(now, key) for key in KEPT_FIELDS}, unit="KG" if now.spec.id == "half" else "UN"))
        self.name_entry.focus_set()

    def _picked(self) -> int | None:
        chosen = self.tree.selection()
        return int(chosen[0]) if chosen and not self.busy else None

    def _edit(self) -> None:
        index = self._picked()
        if index is not None:
            now, chosen = self.current(), self.items[index]
            if manual.problems(now):
                self.items.pop(index)
            else:
                self.items[index] = now  # o cartaz pronto que estava na tela troca de lugar com o escolhido
            self._fill(chosen)
            self._show_list()

    def _take_out(self) -> None:
        index = self._picked()
        if index is not None:
            self.items.pop(index)
            self._show_list()

    def _empty(self) -> None:
        if not self.busy and self.items and messagebox.askyesno("Cartaz manual", f"Tirar {plural(len(self.items), 'cartaz', 'cartazes')} da lista?", parent=self):
            self.items.clear()
            self._show_list()

    def batch(self) -> list[ManualPoster]:
        """A lista, mais o cartaz que está na tela quando ele está completo, mais as verduras marcadas."""
        now = self.current()
        return [*self.items, *([] if manual.problems(now) else [now]), *self._marked()]

    # ---- Saída ---------------------------------------------------------------
    def _build_actions(self, left: tk.Frame) -> None:
        bar = tk.Frame(left, bg=COLORS.bg)
        bar.pack(fill="x", pady=(12, 0))
        self.add_button = ttk.Button(bar, text="Juntar à lista", style="Secondary.TButton", command=self.add)
        self.add_button.pack(side="left")
        Tooltip(self.add_button, "Guarda este cartaz e limpa os campos para o próximo. Todos saem juntos.")
        self.print_button = ttk.Button(bar, text="Imprimir", style="Primary.TButton", command=self.print_now)
        self.print_button.pack(side="right")
        self.printer_button = ttk.Button(bar, text="Impressora...", style="Ghost.TButton", command=lambda: self.print_now(choose=True))
        self.printer_button.pack(side="right", padx=8)
        self.save_button = ttk.Button(bar, text="Salvar PDF", style="Ghost.TButton", command=self.save)
        self.save_button.pack(side="right")
        self.status = tk.Label(bar, bg=COLORS.bg, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w")
        self.status.pack(side="left", padx=12, fill="x", expand=True)

    def _paint_buttons(self) -> None:
        if not hasattr(self, "tree"):
            return
        batch = self.batch()
        total = sum(item.copies for item in batch)
        self.print_button.configure(text="Imprimir" if total <= 1 else f"Imprimir {total} cartazes")
        self.list_title.configure(text=f"Na lista: {plural(len(self.items), 'cartaz', 'cartazes')}" if self.items
                                  else "Vai fazer vários? Junte à lista e imprima de uma vez.")
        for button in self.list_buttons:
            button.state(["!disabled"] if self.items and not self.busy else ["disabled"])

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self.busy = busy
        for button in (self.add_button, self.print_button, self.printer_button, self.save_button, self.real):
            button.state(["disabled"] if busy else ["!disabled"])
        if self.picker is not None:  # só aqui: a prévia, ao redesenhar, soltava os botões no meio da consulta ao CISS
            self.picker.set_busy(busy)
        self.status.configure(text=text)
        self._paint_buttons()

    def _ready(self) -> list[ManualPoster]:
        """Confere antes de gerar. Um cartaz pela metade na tela não pode sumir calado do lote."""
        if self.busy:
            return []
        now = self.current()
        self._from_greens = self._marked()
        if manual.problems(now) and (self._started(now) or not (self.items or self._from_greens)):
            self._show_hint(now, strict=True)
            return []
        batch = self.batch()
        doubts = [f"{manual.name_of(item)}: {note_}" for item in batch for note_ in manual.cautions(item)]
        if doubts and not messagebox.askyesno("Confira antes", "\n".join(doubts[:8]) + "\n\nGerar assim mesmo?", parent=self):
            return []
        return batch if (self.picker is None or self.picker.units_right(batch)) and font_right(self, batch) else []

    def save(self) -> None:
        if batch := self._ready():
            self.save_batch(batch)

    def print_now(self, choose: bool = False) -> None:
        if not self.can_print():
            return
        if batch := self._ready():
            self.print_batch(batch, choose=choose)

    def _made(self, batch: list[ManualPoster]) -> None:
        self.book.remember(item for item in batch if item not in self._from_greens)
        self._show_again()

    def _out(self, batch: list[ManualPoster]) -> None:
        self.items.clear()  # só depois de sair: com a impressora desligada, a lista sumia
        self._show_list()
        if self.picker is not None:
            self.picker.printed(batch)
        else:
            self.greens.mark_printed(printed_prices(batch))


def open_file(path: Path) -> bool:
    """Abre no programa padrão do Windows."""
    if os.name != "nt" or not Path(path).exists():
        return False
    try:
        os.startfile(str(path))
        return True
    except OSError:
        return False


__all__ = ["ManualPosterView", "open_file"]
