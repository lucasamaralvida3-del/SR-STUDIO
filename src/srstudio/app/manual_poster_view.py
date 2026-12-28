"""Cartaz manual: a tela para escolher o modelo, preencher e imprimir (Beta 1.20)."""
from __future__ import annotations

import os
import tkinter as tk
from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from srstudio.diagnostics.error_log import explain
from srstudio.access import note
from srstudio.app.background import run_background
from srstudio.app.components import card
from srstudio.app.design import COLORS, FONT, LAYOUT
from srstudio.app.fitting import wrap
from srstudio.app.ui_kit import Tooltip
from srstudio.diagnostics.day_panel import plural, search_prices
from srstudio.posters import made, manual, printing
from srstudio.posters.manual import MODELS, ManualBook, ManualPoster

KEPT_FIELDS = ("model", "campaign", "validity")  # o que continua preenchido no próximo cartaz
SAMPLES = {
    "one": ManualPoster("one", "CAFÉ 500G", "OFERTA", "14,99", validity="24/12/2026"),
    "two": ManualPoster("two", "CAFÉ 500G", "OFERTA", "14,99", "12,99", validity="24/12/2026"),
    "club": ManualPoster("club", "CAFÉ 500G", "", "12,99", validity="24/12/2026"),
    "wholesale": ManualPoster("wholesale", "CAFÉ 500G", "", "14,99", "12,99", "6"),
    "sale": ManualPoster("sale", "CAFÉ 500G", "", "14,99"),
}


class ManualPosterView(tk.Frame):
    def __init__(self, master: tk.Widget, project, data_dir: Path, *, toast=None, settings=None, start: ManualPoster | None = None,
                 on_settings: Callable[..., object] | None = None, desk: dict | None = None) -> None:
        super().__init__(master, bg=COLORS.bg)
        self.pack(fill="both", expand=True, padx=LAYOUT["page_pad_x"], pady=(16, 14))
        self.project, self.data_dir, self.toast = project, Path(data_dir), toast
        self.settings, self.on_settings = settings, on_settings
        self.book = ManualBook(self.data_dir / "cartaz-manual.json")
        # A mesa fica com o programa: ir a outra tela e voltar não perde a lista nem o cartaz começado.
        self.desk = desk if desk is not None else {}
        self.items: list[ManualPoster] = self.desk.setdefault("items", [])
        self.busy = False
        self._loading = True
        self._strict = False  # depois de tentar gerar, os campos que faltam ficam marcados até serem preenchidos
        self._preview_after = None
        self._photos: dict[str, ImageTk.PhotoImage] = {}
        self._matches: list = []
        self._picked_code = ("", "")  # o código só vale enquanto o nome for o do produto escolhido
        first = start or self.desk.get("now") or ManualPoster(campaign=getattr(settings, "manual_campaign", "") or "OFERTA ESPECIAL")
        self.vars = {key: tk.StringVar(self) for key in ("name", "campaign", "price", "second", "quantity", "unit", "validity", "limit", "copies")}
        self.near_expiry = tk.BooleanVar(self, value=False)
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
        for variable in (*self.vars.values(), self.near_expiry):
            variable.trace_add("write", self._changed)
        self._fill(first)
        self._show_list()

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
            thumb.pack(side="left", padx=(12, 10), pady=9)
            words = tk.Frame(box, bg=COLORS.surface, cursor="hand2")
            words.pack(side="left", fill="x", expand=True, padx=(0, 8))
            name = tk.Label(words, text=model.name, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["body"], "bold"), anchor="w", cursor="hand2")
            name.pack(fill="x")
            detail = tk.Label(words, text=model.detail, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["micro"]), anchor="w",
                              justify="left", wraplength=150, cursor="hand2")
            detail.pack(fill="x")
            words.bind("<Configure>", lambda event, label=detail: label.configure(wraplength=max(60, event.width - 4)))
            wrap(name, words)
            parts = [box, thumb, words, name, detail]
            for part in parts:
                part.bind("<Button-1>", lambda _event, key=model.id: self.choose(key))
            self.model_cards[model.id] = (box, parts)

    def choose(self, model: str) -> None:
        """Troca o modelo sem perder o que já foi digitado."""
        if model not in self.model_cards or self.busy:
            return
        self.model = model
        self._paint_models()
        self._build_form()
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
        grid = tk.Frame(self.form, bg=COLORS.surface)
        grid.pack(fill="x", padx=16, pady=(12, 14))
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

        def entry(name: str, size: int = 11):
            return lambda box: ttk.Entry(box, textvariable=self.vars[name], font=(FONT["family"], size))

        name_box = field("name", 0, 0, 42, entry("name", 13))
        self.name_entry = name_box
        self.matches = tk.Listbox(name_box.master, height=4, relief="flat", bd=0, activestyle="none", bg=COLORS.surface_alt, fg=COLORS.text,
                                  selectbackground=COLORS.primary, selectforeground=COLORS.text_on_primary, highlightthickness=1,
                                  highlightbackground=COLORS.border, font=(FONT["family"], FONT["body"]))
        self.matches.bind("<<ListboxSelect>>", self._use_match)
        name_box.bind("<KeyRelease>", self._look_up)
        name_box.bind("<Escape>", lambda _event: self.matches.pack_forget())
        name_box.bind("<Down>", self._enter_matches)
        self.again = field("again", 0, 42, 18, lambda box: ttk.Combobox(box, state="readonly", font=(FONT["family"], 11), width=12))
        self.again.bind("<<ComboboxSelected>>", self._use_again)
        self.again.bind("<MouseWheel>", lambda _event: "break")
        self._show_again()
        row = 1
        if "campaign" in spec.fields:
            field("campaign", row, 0, 60, entry("campaign"))
            row += 1
        numbers = [name for name in ("price", "second", "quantity") if name in spec.fields]
        span = 60 // (len(numbers) + 2)
        for index, name in enumerate(numbers):
            field(name, row, index * span, span, entry(name, 13))
        units = field("unit", row, len(numbers) * span, span, lambda box: ttk.Combobox(box, textvariable=self.vars["unit"], values=manual.UNITS, state="readonly", font=(FONT["family"], 13), width=9))
        units.bind("<MouseWheel>", lambda _event: "break")
        field("copies", row, (len(numbers) + 1) * span, span, lambda box: ttk.Spinbox(box, textvariable=self.vars["copies"], from_=1, to=manual.MAX_COPIES, font=(FONT["family"], 13), width=6))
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
        self.near_box.grid(row=row, column=0, columnspan=60, sticky="w", padx=5, pady=(6, 0))
        self.hint = tk.Label(self.form, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w", justify="left", wraplength=640)
        self.hint.pack(fill="x", padx=21, pady=(0, 10))

    def _changed(self, *_args) -> None:
        if self._loading:
            return
        if self._preview_after is not None:
            self.after_cancel(self._preview_after)
        self._preview_after = self.after(45, self._show_preview)

    def current(self) -> ManualPoster:
        values = {key: variable.get() for key, variable in self.vars.items()}
        name, code = self._picked_code
        return ManualPoster.from_dict({**values, "model": self.model, "near_expiry": bool(self.near_expiry.get()), "code": code if values["name"].strip() == name else ""})

    def _fill(self, poster: ManualPoster) -> None:
        self._loading = True
        self._strict = False
        self.model = poster.model
        for key, variable in self.vars.items():
            value = str(getattr(poster, key))
            if key in ("campaign", "validity") and not value and key not in poster.spec.fields:
                continue  # o modelo não usa este campo: fica guardado para quando voltar a um que usa
            variable.set(value)
        self.near_expiry.set(poster.near_expiry)
        self._picked_code = (poster.name.strip(), poster.code)
        self._loading = False
        self._paint_models()
        self._build_form()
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
        poster.campaign = poster.campaign or now.campaign or getattr(self.settings, "manual_campaign", "")
        poster.validity = poster.validity or now.validity
        poster.copies = now.copies
        self._fill(poster)

    # ---- Fazer de novo -----------------------------------------------------
    def _show_again(self) -> None:
        self.again.configure(values=[f"{item.name}  ·  {item.spec.name}" for item in self.book.items] or ["Nenhum cartaz feito ainda"])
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
        self.preview_note.bind("<Configure>", lambda event: self.preview_note.configure(wraplength=max(120, event.width - 4)))
        self.paper = tk.Label(panel, bg=COLORS.surface_alt, bd=0)
        self.paper._sr_theme_keep = True
        self.paper.pack(fill="both", expand=True, padx=16)
        self.paper.bind("<Configure>", lambda _event: self._changed())

    def _show_preview(self) -> None:
        self._preview_after = None
        poster = self.desk["now"] = self.current()
        try:
            self._put(manual.preview(poster, self._paper_width(manual.model_path(poster))))
            self.preview_note.configure(text="Acompanha o que você digita. O cartaz sai no modelo oficial do PowerPoint.")
        except (OSError, ValueError, KeyError) as error:
            self.preview_note.configure(text=f"Não deu para desenhar a prévia: {explain('Cartaz manual', error)}")
        self._show_hint(poster)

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
            self.hint.configure(text="Digite o nome ou escolha um produto da planilha, que já vem com o preço." if not poster.name.strip()
                                else "Cartaz pronto para sair." if not missing else "", fg=COLORS.text_muted)
        self._paint_buttons()

    def _real_preview(self) -> None:
        """A mesma arte que vai para o papel, feita pelo PowerPoint."""
        poster = self.current()
        if self.busy:
            return
        if manual.problems(poster):
            self._show_hint(poster, strict=True)
            return
        from srstudio.posters.staging import PosterStagingService

        self._set_busy(True, "Abrindo o modelo no PowerPoint...")

        def work():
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
            width = self._paper_width(manual.model_path(poster))
            self._put(image.resize((width, round(image.height * width / image.width)), Image.Resampling.LANCZOS))
            self.preview_note.configure(text="Esta é a arte do PowerPoint, igual à do papel.")

        def failed(error: Exception) -> None:
            self._set_busy(False)
            self.preview_note.configure(text=f"O PowerPoint não abriu o modelo: {str(error).strip().splitlines()[0][:180] if str(error).strip() else 'sem detalhe'}")

        run_background(self, work, done, failed, name="sr-cartaz-manual-previa")

    # ---- Lista --------------------------------------------------------------
    def _build_list(self, left: tk.Frame) -> None:
        panel = card(left)
        panel.pack(fill="both", expand=True, pady=(12, 0))
        top = tk.Frame(panel, bg=COLORS.surface)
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

    def _show_list(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for index, item in enumerate(self.items):
            second = f" / {item.second}" if "second" in item.spec.fields else ""
            self.tree.insert("", "end", iid=str(index), values=(item.name, item.spec.name, f"R$ {item.price}{second}", item.copies))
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
        self._fill(ManualPoster(**{key: getattr(now, key) for key in KEPT_FIELDS}))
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
        """A lista mais o cartaz que está na tela, quando ele está completo."""
        now = self.current()
        return [*self.items, *([] if manual.problems(now) else [now])]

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
        self.status.configure(text=text)
        self._paint_buttons()

    def _ready(self) -> list[ManualPoster]:
        """Confere antes de gerar. Um cartaz pela metade na tela não pode sumir calado do lote."""
        if self.busy:
            return []
        now = self.current()
        started = any(str(getattr(now, key)).strip() for key in ("name", "price", "second"))
        if manual.problems(now) and (started or not self.items):
            self._show_hint(now, strict=True)
            return []
        batch = self.batch()
        doubts = [f"{item.name}: {note_}" for item in batch for note_ in manual.cautions(item)]
        if doubts and not messagebox.askyesno("Confira antes", "\n".join(doubts[:8]) + "\n\nGerar assim mesmo?", parent=self):
            return []
        return batch

    def save(self) -> None:
        batch = self._ready()
        if not batch:
            return
        folder = Path(getattr(self.settings, "pdf_folder", "") or "")
        path = filedialog.asksaveasfilename(parent=self, title="Salvar cartaz", initialfile=manual.file_name(batch), defaultextension=".pdf",
                                            filetypes=[("PDF", "*.pdf")], **({"initialdir": str(folder)} if str(folder) != "." and folder.is_dir() else {}))
        if path:
            self._generate(batch, Path(path), lambda pdf: self._say(f"{self._amount(batch)} em {pdf.name}.", "success"))

    def print_now(self, choose: bool = False) -> None:
        if not printing.available():
            messagebox.showinfo("Imprimir", "A impressão direta funciona no Windows.", parent=self)
            return
        batch = self._ready()
        if not batch:
            return
        try:
            saved = printing.load_choice(self.data_dir)
            if choose:
                try:
                    start = printing.resolve(saved)
                except printing.PrintingError:
                    start = saved
                choice = printing.choose_printer(int(self.winfo_toplevel().wm_frame(), 16), start)
                if choice is None:
                    return
                printing.save_choice(self.data_dir, choice)
            else:
                choice = printing.resolve(saved)
        except printing.PrintingError as error:
            messagebox.showerror("Imprimir", explain("Cartaz manual", error), parent=self)
            return
        folder = self.data_dir / "cartazes-manuais"
        self._generate(batch, folder / manual.file_name(batch), lambda pdf: self._send(pdf, choice, batch))

    @staticmethod
    def _amount(batch: list[ManualPoster]) -> str:
        return plural(sum(item.copies for item in batch), "cartaz", "cartazes")

    def _generate(self, batch: list[ManualPoster], target: Path, then: Callable[[Path], None]) -> None:
        self._set_busy(True, f"Montando {self._amount(batch)}...")

        def work() -> list[str]:
            warnings = manual.make_pdf(batch, target)
            try:
                made.record(self.data_dir, target, [item.name for item in batch], sum(item.copies for item in batch), warnings=warnings)
            except OSError:
                pass  # sem a ficha o cartaz só não aparece na Central
            made.prune_manual(self.data_dir / "cartazes-manuais")
            return warnings

        def done(warnings: list[str]) -> None:
            self._set_busy(False)
            self.book.remember(batch)
            self._show_again()
            self.items.clear()
            self._show_list()
            if warnings:
                messagebox.showwarning("Confira o cartaz", "\n\n".join(warnings[:5]), parent=self)
            then(target)

        def failed(error: Exception) -> None:
            self._set_busy(False, "O cartaz não foi gerado.")
            messagebox.showerror("Cartaz manual", explain("Cartaz manual", error), parent=self)

        run_background(self, work, done, failed, name="sr-cartaz-manual")

    def _send(self, pdf: Path, choice, batch: list[ManualPoster]) -> None:
        self._set_busy(True, f"Enviando para {choice.printer}...")

        def done(sent: int) -> None:
            self._set_busy(False)
            note("poster_printed", f"Cartaz manual: {', '.join(item.name for item in batch)[:200]}")
            self._say(f"{plural(sent, 'folha enviada', 'folhas enviadas')} para {choice.printer}.", "success")

        def failed(error: Exception) -> None:
            self._set_busy(False, "A impressão não foi enviada.")
            self._say(explain("Cartaz manual", error) if isinstance(error, printing.PrintingError) else f"Não deu para imprimir: {explain('Cartaz manual', error)}", "danger")

        run_background(self, lambda: printing.print_pdf(pdf, choice, title="Cartaz manual SR Studio"), done, failed, name="sr-imprimir-manual")

    def _say(self, text: str, tone: str) -> None:
        self.status.configure(text=text)
        if self.toast is not None:
            self.toast.show(text, tone, 4200)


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
