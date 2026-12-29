"""Montador: do caderno (ou da foto) à planilha de promoção (Beta 2.0).

Um caminho só: escrever ou fotografar, conferir os produtos, imprimir para quem põe o preço, colocar o preço com a conferência na hora, salvar e ir
para Promoções. A lista se guarda sozinha a cada mudança.
"""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import date, timedelta
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from srstudio.app.background import run_background
from srstudio.app.ciss_login import ClubLoginWindow, ask_ciss
from srstudio.app.components import card
from srstudio.app.design import COLORS, FONT, LAYOUT
from srstudio.app.manual_poster_view import open_file
from srstudio.app.results_view import ResultsWindow
from srstudio.app.ui_kit import Tooltip
from srstudio.core.money import reais
from srstudio.core.promo_dates import find_period
from srstudio.diagnostics.day_panel import plural
from srstudio.diagnostics.error_log import explain
from srstudio.importers.photo_list import PHOTOS, Reading, ReaderKey, read_photo
from srstudio.importers.shelf import SheetShelf
from srstudio.posters import price_form, printing, share_text
from srstudio.posters.promo_list import CAMPAIGNS, Issue, Line, ListShelf, PromoList, amount, check, file_name, problems, repeat, same_price, span, twins, write_sheet
from srstudio.products.ciss import Hit
from srstudio.products.match import Found
from srstudio.products.promo_data import PromoData

COLUMNS = (("state", "", 34, False), ("name", "Produto", 246, True), ("unit", "Un.", 44, False), ("cost", "Custo", 68, False), ("retail", "Venda", 68, False), ("last", "Últ. sistema", 108, False),
           ("last_club", "Últ. Clube", 108, False), ("promo", "Promoção", 92, False), ("club", "Clube", 76, False), ("limit", "Limite", 54, False), ("margin", "Sobra", 62, False))
EDITABLE = {"name": "name", "promo": "promo", "club": "club", "limit": "limit"}
PRICES = ("promo", "club")
MARKS = {"danger": "✖", "warning": "!", "info": "✓", "": "✓", "wait": "?"}


def day_text(iso: str) -> str:
    try:
        return f"{date.fromisoformat(iso):%d/%m/%Y}"
    except ValueError:
        return ""


def read_day(text: str) -> str:
    """"31/12" ou "31/12/2026" vira data; perto da virada do ano, 02/01 é do ano que vem."""
    found = find_period(f"DIA {text.strip()}") if text.strip() else None
    if found is None:
        return ""
    day = found.start
    if text.count("/") < 2 and day < date.today() - timedelta(days=60):
        day = day.replace(year=day.year + 1)
    return day.isoformat()


def documents() -> Path:
    return Path.home() / "Documents" / "SR Studio" / "Promoções"


class ChooseProducts(tk.Toplevel):
    """Escolher o produto de uma escrita; marcar vários junta os sabores em um cartaz só."""

    def __init__(self, parent, data: PromoData, text: str, options: list[Hit], marked: list[str], done: Callable[[list[str]], None]) -> None:
        super().__init__(parent)
        self.data, self.done = data, done
        self.options = {hit.code: hit for hit in options}
        self.marked = [code for code in marked if code in self.options]
        self.title("SR Studio · Escolher o produto")
        self.transient(parent.winfo_toplevel())
        self.configure(bg=COLORS.surface)
        top = parent.winfo_toplevel()
        self.geometry(f"620x520+{top.winfo_rootx() + max(0, (top.winfo_width() - 620) // 2)}+{top.winfo_rooty() + max(0, (top.winfo_height() - 520) // 3)}")
        body = tk.Frame(self, bg=COLORS.surface, padx=22, pady=18)
        body.pack(fill="both", expand=True)
        tk.Label(body, text=text, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 16, "bold"), wraplength=560, justify="left").pack(anchor="w")
        tk.Label(body, text="Clique no produto certo. Se forem vários sabores com o mesmo preço, marque todos: sai um cartaz só.", bg=COLORS.surface, fg=COLORS.text_muted,
                 font=(FONT["family"], FONT["small"]), wraplength=560, justify="left").pack(anchor="w", pady=(3, 10))
        self.search = tk.StringVar(self, text)
        entry = ttk.Entry(body, textvariable=self.search, font=(FONT["family"], FONT["body"]))
        entry.pack(fill="x")
        entry.bind("<KeyRelease>", lambda _event: self._typed())
        self.note = tk.Label(body, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w")
        self.note.pack(fill="x", pady=(4, 4))
        bottom = tk.Frame(body, bg=COLORS.surface)
        bottom.pack(side="bottom", fill="x", pady=(12, 0))
        self.use = ttk.Button(bottom, style="Primary.TButton", command=self._use)
        self.use.pack(side="left")
        ttk.Button(bottom, text="Cancelar", command=self.destroy).pack(side="left", padx=10)
        place = tk.Frame(body, bg=COLORS.surface)
        place.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(place, columns=("mark", "name", "code"), show="headings", selectmode="browse")
        for key, title, width, stretch in (("mark", "", 36, False), ("name", "Produto no CISS", 360, True), ("code", "Código", 140, False)):
            self.tree.heading(key, text=title, anchor="w")
            self.tree.column(key, width=width, stretch=stretch, anchor="center" if key == "mark" else "w")
        bar = ttk.Scrollbar(place, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<ButtonRelease-1>", lambda event: self._toggle(self.tree.identify_row(event.y)))
        self.tree.bind("<space>", lambda _event: self._toggle(self.tree.focus()) or "break")
        self.bind("<Return>", lambda _event: self._use())
        self.bind("<Escape>", lambda _event: self.destroy())
        self._after = None
        self._show()
        if not self.options:
            self.note.configure(text="Não achei sozinho. Escreva de outro jeito, ou bipe o código de barras.")
        entry.focus_set()

    def _show(self) -> None:
        self.tree.delete(*self.tree.get_children())
        for code, hit in sorted(self.options.items(), key=lambda row: row[0] not in self.marked):
            self.tree.insert("", "end", iid=code, values=("☑" if code in self.marked else "☐", hit.name, hit.ean or code))
        self.use.configure(text="Usar este" if len(self.marked) < 2 else f"Usar os {len(self.marked)}")
        self.use.state(["!disabled"] if self.marked else ["disabled"])

    def _toggle(self, code: str) -> None:
        if code in self.options:
            self.marked.remove(code) if code in self.marked else self.marked.append(code)
            self._show()

    def _typed(self) -> None:
        if self._after is not None:
            self.after_cancel(self._after)
        self._after = self.after(450, self._ask)

    def _ask(self) -> None:
        self._after = None
        text = self.search.get().strip()
        if len(text) < 3:
            return
        self.note.configure(text="Procurando no CISS...")

        def done(hits: list[Hit]) -> None:
            if text != self.search.get().strip():
                return
            kept = {code: self.options[code] for code in self.marked}
            self.options = {**kept, **{hit.code: hit for hit in hits}}
            self.note.configure(text="" if hits else "Não achei. Tente só a marca, ou o código de barras.")
            self._show()

        run_background(self, lambda: self.data.search(text), done, lambda error: self.note.configure(text=explain("Montador", error)), name="sr-montador-busca")

    def _use(self) -> None:
        if self.marked:
            marked = list(self.marked)
            self.destroy()
            self.done(marked)


class ReaderKeyWindow(tk.Toplevel):
    """A chave gratuita do Google, para ler letra de mão."""

    STEPS = ("1. Abra aistudio.google.com/apikey e entre com a sua conta Google.", "2. Clique em Criar chave de API. Não ative cobrança: o gratuito basta.", "3. Copie a chave e cole aqui.")

    def __init__(self, parent, key: ReaderKey) -> None:
        super().__init__(parent)
        self.key = key
        self.title("SR Studio · Leitor de fotos")
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.configure(bg=COLORS.surface)
        body = tk.Frame(self, bg=COLORS.surface, padx=28, pady=22)
        body.pack()
        tk.Label(body, text="Ler letra de mão", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 17, "bold")).pack(anchor="w")
        tk.Label(body, text="Código de barras o SR Studio lê sozinho. Para a lista escrita à mão ele usa o Gemini, do Google, que é grátis. "
                 "No nível gratuito o Google pode usar as fotos enviadas para melhorar os produtos dele.", bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], 10),
                 wraplength=430, justify="left").pack(anchor="w", pady=(4, 10))
        for step in self.STEPS:
            tk.Label(body, text=step, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 10), wraplength=430, justify="left").pack(anchor="w", pady=2)
        self.value = tk.StringVar(self)
        entry = ttk.Entry(body, textvariable=self.value, show="•", width=52)
        entry.pack(fill="x", pady=(10, 0))
        self.status = tk.Label(body, bg=COLORS.surface, fg=COLORS.success if key.value else COLORS.text_muted, font=(FONT["family"], 9, "bold"), wraplength=430, justify="left",
                               text="Já tem uma chave guardada neste computador." if key.value else "A chave fica só neste computador.")
        self.status.pack(anchor="w", pady=(8, 0))
        buttons = tk.Frame(body, bg=COLORS.surface)
        buttons.pack(fill="x", pady=(12, 0))
        ttk.Button(buttons, text="Guardar", style="Primary.TButton", command=self.save).pack(side="left")
        if key.value:
            ttk.Button(buttons, text="Apagar a chave", command=self.erase).pack(side="left", padx=8)
        ttk.Button(buttons, text="Fechar", command=self.destroy).pack(side="left", padx=8)
        self.bind("<Escape>", lambda _event: self.destroy())
        entry.focus_set()

    def save(self) -> None:
        try:
            if not self.value.get().strip():
                raise ValueError("Cole a chave no campo.")
            self.key.save(self.value.get())
        except (ValueError, OSError) as error:
            self.status.configure(text=explain("Leitor de fotos", error), fg=COLORS.danger)
            return
        self.destroy()

    def erase(self) -> None:
        self.key.save("")
        self.destroy()


class BuilderView(tk.Frame):
    """``desk`` fica com o programa: ir a outra aba e voltar não perde nada."""

    def __init__(self, master: tk.Widget, data_dir: Path, data: PromoData, *, sheets: SheetShelf | None = None, toast=None, desk: dict | None = None,
                 on_posters: Callable[[Path], None] | None = None, on_studio: Callable[[Path], None] | None = None) -> None:
        super().__init__(master, bg=COLORS.bg)
        self.pack(fill="both", expand=True, padx=LAYOUT["page_pad_x"], pady=(16, 14))
        self.data_dir, self.data, self.sheets, self.toast, self.on_posters = Path(data_dir), data, sheets, toast, on_posters
        self.on_studio = on_studio
        self.desk = desk if desk is not None else {}
        self.shelf = ListShelf(self.data_dir / "listas")
        self.key = ReaderKey(self.data_dir / "leitor.json")
        self.options: dict[str, Found] = self.desk.setdefault("options", {})  # o que o CISS sugeriu para cada linha em dúvida
        self.made: PromoList = self.desk.get("list") or self._last_open()
        self.busy = False
        self.pricing = False
        self._cell: tuple[str, str] | None = None
        self._build()
        self._load()

    def _last_open(self) -> PromoList:
        """A lista que ficou pela metade; se a última já virou planilha, uma nova."""
        last = next(iter(self.shelf.all()), None)
        return last if last is not None and not last.saved else PromoList()

    # ---- Peças -------------------------------------------------------------------
    def _build(self) -> None:
        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self._build_head()
        self.stage = tk.Frame(self, bg=COLORS.bg)
        self.stage.grid(row=1, column=0, sticky="nsew", pady=(10, 0))
        self.stage.columnconfigure(0, weight=1)
        self.stage.rowconfigure(0, weight=1)
        self._build_entry()
        self._build_table()
        self._build_actions()

    def _build_head(self) -> None:
        head = card(self)
        head.grid(row=0, column=0, sticky="ew")
        row = tk.Frame(head, bg=COLORS.surface)
        row.pack(fill="x", padx=16, pady=11)

        def label(text: str) -> None:
            tk.Label(row, text=text, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"], "bold")).pack(side="left", padx=(0, 5))
        label("Promoção")
        self.campaigns = {item.label: key for key, item in CAMPAIGNS.items()}
        self.campaign = ttk.Combobox(row, values=list(self.campaigns), state="readonly", width=21, font=(FONT["family"], FONT["body"]))
        self.campaign.pack(side="left", padx=(0, 6))
        self.campaign.bind("<<ComboboxSelected>>", lambda _event: self._head_changed())
        self.campaign.bind("<MouseWheel>", lambda _event: "break")
        self.vars = {key: tk.StringVar(self) for key in ("title", "start", "end")}
        self.title_entry = ttk.Entry(row, textvariable=self.vars["title"], width=18, font=(FONT["family"], FONT["body"]))
        self.dates = {}
        for key, text in (("start", "De"), ("end", "até")):
            label(text)
            entry = self.dates[key] = ttk.Entry(row, textvariable=self.vars[key], width=11, font=(FONT["family"], FONT["body"]))
            entry.pack(side="left", padx=(0, 6))
            entry.bind("<FocusOut>", lambda _event: self._head_changed())
            entry.bind("<Return>", lambda _event: self._head_changed())
        self.title_entry.bind("<FocusOut>", lambda _event: self._head_changed())
        Tooltip(self.dates["start"], "Escreva o dia e o mês, como 31/12. O ano entra sozinho.")
        ttk.Button(row, text="Nova lista", style="Toolbar.TButton", command=self.new).pack(side="right")
        self.open_button = ttk.Menubutton(row, text="Abrir ou repetir", style="Toolbar.TButton")
        self.open_button.pack(side="right", padx=6)
        self.open_menu = tk.Menu(self.open_button, tearoff=False, postcommand=self._fill_menu)
        self.open_button.configure(menu=self.open_menu)
        results = ttk.Button(row, text="Resultados", style="Toolbar.TButton", command=self.results)
        results.pack(side="right")
        Tooltip(results, "O que vendeu mais nas últimas promoções, o que só deu desconto e o que vale repetir.")

    def _build_entry(self) -> None:
        panel = self.entry = card(self.stage)
        tk.Label(panel, text="Quais produtos entram?", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 15, "bold")).pack(anchor="w", padx=18, pady=(14, 0))
        tk.Label(panel, text="Um por linha: nome, código do CISS ou código de barras. Pode bipar, colar do WhatsApp ou mandar a foto do caderno.", bg=COLORS.surface, fg=COLORS.text_muted,
                 font=(FONT["family"], FONT["small"])).pack(anchor="w", padx=18, pady=(2, 8))
        tools = tk.Frame(panel, bg=COLORS.surface)
        tools.pack(side="bottom", fill="x", padx=18, pady=(8, 14))
        self.find_button = ttk.Button(tools, text="Achar os produtos", style="Primary.TButton", command=self.find)
        self.find_button.pack(side="right")
        self.back_button = ttk.Button(tools, text="Voltar para a lista", style="Toolbar.TButton", command=self._show_table)
        self.photo_button = ttk.Button(tools, text="Ler fotos...", style="Secondary.TButton", command=self.photos)
        self.photo_button.pack(side="left")
        Tooltip(self.photo_button, "Foto do código de barras, da lista impressa ou do caderno. Pode escolher várias.")
        reader = ttk.Button(tools, text="Leitor de fotos", style="Toolbar.TButton", command=lambda: ReaderKeyWindow(self, self.key))
        reader.pack(side="left", padx=8)
        Tooltip(reader, "A chave gratuita do Google, para ler letra de mão.")
        self.entry_note = tk.Label(panel, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"], "bold"), anchor="w", justify="left", wraplength=900)
        self.entry_note.pack(side="bottom", fill="x", padx=18)
        place = tk.Frame(panel, bg=COLORS.surface)
        place.pack(fill="both", expand=True, padx=18)
        self.text = tk.Text(place, height=8, wrap="none", undo=True, relief="flat", bg=COLORS.surface_alt, fg=COLORS.text, insertbackground=COLORS.text, padx=12, pady=10,
                            font=(FONT["family"], 12), highlightthickness=1, highlightbackground=COLORS.border_strong, highlightcolor=COLORS.primary)
        bar = ttk.Scrollbar(place, orient="vertical", command=self.text.yview)
        self.text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.text.bind("<Control-Return>", lambda _event: self.find() or "break")

    def _build_table(self) -> None:
        panel = self.table = card(self.stage)
        top = tk.Frame(panel, bg=COLORS.surface)
        top.pack(fill="x", padx=16, pady=(10, 6))
        self.heading = tk.Label(top, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["body"], "bold"), anchor="w")
        self.heading.pack(side="left", fill="x", expand=True)
        self.club_button = ttk.Button(top, text="Entrar no Clube", style="Toolbar.TButton", command=self._club)
        Tooltip(self.club_button, "Para mostrar também o último preço do Clube. O SR Studio só lê: não muda nada no site.")
        self.add_button = ttk.Button(top, text="＋ Produtos", style="Toolbar.TButton", command=self._show_entry)
        self.add_button.pack(side="right")
        self.refresh_button = ttk.Button(top, text="Atualizar do CISS", style="Toolbar.TButton", command=self.refresh)
        self.refresh_button.pack(side="right", padx=6)
        Tooltip(self.refresh_button, "Busca de novo o custo, a venda e a última promoção.")
        bottom = tk.Frame(panel, bg=COLORS.surface)
        bottom.pack(side="bottom", fill="x", padx=16, pady=(6, 11))
        self.row_buttons = []
        for text, command, tip in (("Escolher produto...", self.choose, "Troca o produto desta linha, ou junta vários sabores em um cartaz só."), ("KG / UN", self.swap_unit, "Troca a unidade do cartaz."),
                                   ("Tirar", self.remove, "Tira a linha da lista.")):
            button = ttk.Button(bottom, text=text, style="Toolbar.TButton", command=command)
            button.pack(side="left", padx=(0, 6))
            Tooltip(button, tip)
            self.row_buttons.append(button)
        self.issue = tk.Label(bottom, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"], "bold"), anchor="w", justify="left", wraplength=560)
        self.issue.pack(side="left", fill="x", expand=True, padx=(8, 0))
        place = self.place = tk.Frame(panel, bg=COLORS.surface)
        place.pack(fill="both", expand=True, padx=16)
        self.tree = ttk.Treeview(place, columns=[item[0] for item in COLUMNS], show="headings", height=6, selectmode="browse")
        for key, title, width, stretch in COLUMNS:
            self.tree.heading(key, text=title, anchor="w" if key == "name" else "center")
            self.tree.column(key, width=width, minwidth=min(width, 60), stretch=stretch, anchor="w" if key == "name" else "center")
        bar = ttk.Scrollbar(place, orient="vertical", command=self._scrolled)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("danger", foreground=COLORS.danger)
        self.tree.tag_configure("warning", foreground=COLORS.warning)
        self.tree.tag_configure("wait", foreground=COLORS.text_muted, background=COLORS.surface_alt)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._paint_row())
        self.tree.bind("<ButtonRelease-1>", self._clicked)
        self.tree.bind("<Double-1>", self._double)
        self.tree.bind("<Return>", lambda _event: self._edit(self._selected(), "promo"))
        self.tree.bind("<Delete>", lambda _event: self.remove())
        self.tree.bind("<MouseWheel>", lambda _event: self._close_cell(keep=True), add="+")
        self.cell_value = tk.StringVar(self)
        self.cell = ttk.Entry(self.tree, textvariable=self.cell_value, justify="center", font=(FONT["family"], FONT["small"], "bold"))
        self.cell.bind("<Return>", lambda _event: self._next_cell(1))
        self.cell.bind("<Tab>", lambda _event: self._next_cell(1))
        self.cell.bind("<Shift-Tab>", lambda _event: self._next_cell(-1))
        self.cell.bind("<Down>", lambda _event: self._next_row(1))
        self.cell.bind("<Up>", lambda _event: self._next_row(-1))
        self.cell.bind("<Escape>", lambda _event: self._close_cell(keep=False))
        self.cell.bind("<FocusOut>", lambda _event: self._close_cell(keep=True))

    def _build_actions(self) -> None:
        bar = tk.Frame(self, bg=COLORS.bg)
        bar.grid(row=2, column=0, sticky="ew", pady=(12, 0))
        self.save_button = ttk.Button(bar, text="Salvar planilha", style="Primary.TButton", command=self.save)
        self.save_button.pack(side="right")
        self.price_button = ttk.Button(bar, text="Colocar preços", style="Secondary.TButton", command=self.start_prices)
        self.price_button.pack(side="right", padx=8)
        self.print_button = ttk.Button(bar, text="Imprimir para pôr preço", style="Secondary.TButton", command=self.print_form)
        self.print_button.pack(side="right")
        self.pdf_button = ttk.Button(bar, text="PDF", style="Toolbar.TButton", command=self.save_form)
        self.pdf_button.pack(side="right", padx=(0, 8))
        self.share_button = ttk.Menubutton(bar, text="Divulgar", style="Toolbar.TButton")
        self.share_button.pack(side="right", padx=(0, 8))
        menu = tk.Menu(self.share_button, tearoff=False)
        menu.add_command(label="Copiar texto para o WhatsApp", command=self.copy_text)
        menu.add_command(label="Cartazes em Promoções", command=lambda: self._send(self.on_posters))
        menu.add_command(label="Encarte e vídeo das TVs no Estúdio", command=lambda: self._send(self.on_studio))
        self.share_button.configure(menu=menu)
        Tooltip(self.share_button, "Cartazes, encarte, vídeo e texto, tudo da mesma lista.")
        self.status = tk.Label(bar, bg=COLORS.bg, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w", justify="left", wraplength=520)
        self.status.pack(side="left", fill="x", expand=True)

    # ---- A lista ---------------------------------------------------------------------
    def _load(self) -> None:
        self.desk["list"] = self.made
        self.campaign.set(self.made.spec.label)
        self.vars["title"].set(self.made.title)
        for key in ("start", "end"):
            self.vars[key].set(day_text(getattr(self.made, key)))
        self._title_field()
        self._show_table() if self.made.lines else self._show_entry()

    def _title_field(self) -> None:
        if self.made.campaign == "outra":
            self.title_entry.pack(side="left", padx=(0, 6), after=self.campaign)
        else:
            self.title_entry.pack_forget()

    def _head_changed(self) -> None:
        self.made.campaign = self.campaigns.get(self.campaign.get(), "outra")
        self.made.title = self.vars["title"].get().strip()
        for key in ("start", "end"):
            day = read_day(self.vars[key].get())
            setattr(self.made, key, day)
            if day:
                self.vars[key].set(day_text(day))
        if self.made.start and not self.made.end:
            self.made.end = self.made.start
            self.vars["end"].set(day_text(self.made.end))
        self._title_field()
        self._keep()
        self._paint()

    def _keep(self) -> None:
        self.desk["list"] = self.made
        if not self.made.lines:
            return
        try:
            self.shelf.save(self.made)
        except OSError as error:
            self._say(explain("Montador", error))

    def new(self) -> None:
        self._close_cell(keep=True)
        self.made = PromoList(self.made.campaign)
        self.options.clear()
        self.text.delete("1.0", "end")
        self.entry_note.configure(text="")
        self._load()

    def open(self, made: PromoList) -> None:
        self.made = made
        self.options.clear()
        self._load()

    def phone_changed(self, lists: list[PromoList]) -> None:
        """O celular mudou alguma lista. A tela vazia abre a que chegou; a que está aberta só se redesenha."""
        if self.busy:
            return
        if any(made is self.made for made in lists):
            self._close_cell(keep=True)
            self._load()
        elif lists and not self.made.lines and not self.text.get("1.0", "end").strip():
            self.open(lists[-1])

    def _fill_menu(self) -> None:
        self.open_menu.delete(0, "end")
        lists = self.shelf.all()

        def name(made: PromoList) -> str:
            return f"{made.label} · {span(*made.days) if made.days else 'sem data'} · {plural(len(made.lines), 'produto', 'produtos')}"
        for title, action in (("Continuar", self.open), ("Repetir com data nova", lambda made: self.open(self._again(made)))):
            menu = tk.Menu(self.open_menu, tearoff=False)
            for made in lists[:18]:
                menu.add_command(label=name(made), command=lambda made=made, action=action: action(made))
            self.open_menu.add_cascade(label=title, menu=menu, state="normal" if lists else "disabled")
        menu = tk.Menu(self.open_menu, tearoff=False)
        rows = self.sheets.list("", "promotion")[:18] if self.sheets is not None else []
        for sheet in rows:
            menu.add_command(label=f"{sheet.title[:60]} · {sheet.day:%d/%m}", command=lambda sheet=sheet: self.from_sheet(self.sheets.path(sheet)))
        self.open_menu.add_cascade(label="Repetir uma planilha guardada", menu=menu, state="normal" if rows else "disabled")

    def _again(self, old: PromoList) -> PromoList:
        made = repeat(old)
        self.after(50, self.refresh)
        return made

    def from_sheet(self, path: Path) -> None:
        """Os produtos de uma planilha que já passou por Promoções."""
        from srstudio.posters.importers import PromotionWorkbookImporter
        try:
            products = PromotionWorkbookImporter().import_file(path).products
        except Exception as error:  # noqa: BLE001 - planilha estragada não derruba a tela
            messagebox.showwarning("Montador", explain("Montador", error), parent=self)
            return
        self.new()
        self.text.insert("1.0", "\n".join(product.code if len(product.code) >= 8 else product.name for product in products))
        self.find()

    def results(self) -> None:
        if not self.busy:
            ResultsWindow(self, self.data, self.shelf.all(), {code for line in self.made.lines for code in line.codes}, self._add_codes)

    def _add_codes(self, codes: list[str]) -> None:
        """Os produtos marcados na janela de resultados, já com o preço e o custo de agora."""
        self._close_cell(keep=True)
        self._set_busy(True)

        def done(variants) -> None:
            self._set_busy(False)
            added = []
            for code in codes:
                if code in variants:
                    line = Line(variants[code].name)
                    line.fill([variants[code]])
                    added.append(line)
            self.made.lines += added
            self._keep()
            self._show_table()
            self._say(f"{plural(len(added), 'produto entrou', 'produtos entraram')} na lista." + (" Os outros não estão mais ativos no CISS." if len(added) < len(codes) else ""))
            self._lasts(added)
        self._ask(lambda tell: self.data.variants(codes, tell), done, progress=self._say, name="sr-montador-sugestoes")

    # ---- Entrada ----------------------------------------------------------------------
    def _show_entry(self) -> None:
        self._close_cell(keep=True)
        self.table.grid_forget()
        self.entry.grid(row=0, column=0, sticky="nsew")
        self.back_button.pack(side="right", padx=8) if self.made.lines else self.back_button.pack_forget()
        self.text.focus_set()
        self._paint()

    def _show_table(self) -> None:
        self.entry.grid_forget()
        self.table.grid(row=0, column=0, sticky="nsew")
        self._show()

    def photos(self, paths: tuple[str, ...] = ()) -> None:
        paths = paths or filedialog.askopenfilenames(parent=self, title="Fotos da lista ou dos códigos", filetypes=[("Fotos", " ".join(f"*{kind}" for kind in PHOTOS)), ("Todos", "*.*")])
        if paths and not self.busy:
            self.read([Path(path) for path in paths])

    def read(self, photos: list) -> None:
        """Lê as fotos (caminho ou bytes do celular) e põe o texto na caixa, para a pessoa conferir."""
        key = self.key.value
        self._set_busy(True)

        def work(tell) -> list[Reading | Exception]:
            found: list[Reading | Exception] = []
            for number, photo in enumerate(photos, 1):
                tell(f"Lendo a foto {number} de {len(photos)}...")
                try:
                    found.append(read_photo(photo, key))
                except Exception as error:  # noqa: BLE001 - uma foto ruim não perde as outras
                    found.append(error)
            return found

        def done(found: list[Reading | Exception]) -> None:
            self._set_busy(False)
            good = [item for item in found if isinstance(item, Reading)]
            self._put([text for item in good for text in item.items])
            for item in good:
                self._title_dates(item.title)
            notes = [f"{plural(sum(len(item.items) for item in good), 'produto lido', 'produtos lidos')}. Confira antes de procurar."] if good else []
            if doubts := [text for item in good for text in item.doubts]:
                notes.append("Em dúvida: " + ", ".join(doubts[:8]) + ("..." if len(doubts) > 8 else "") + ".")
            if crossed := [text for item in good for text in item.crossed]:
                notes.append("Riscado, ficou de fora: " + ", ".join(crossed[:5]) + ".")
            notes += list(dict.fromkeys(explain("Leitor de fotos", item) for item in found if not isinstance(item, Reading)))
            self.entry_note.configure(text="  ".join(notes))

        run_background(self, work, done, lambda error: (self._set_busy(False), self.entry_note.configure(text=explain("Leitor de fotos", error))),
                       progress=lambda text: self.entry_note.configure(text=text), name="sr-montador-fotos")

    def _put(self, texts: list[str]) -> None:
        now = self.text.get("1.0", "end").strip()
        self.text.delete("1.0", "end")
        self.text.insert("1.0", "\n".join([*([now] if now else []), *texts]) + ("\n" if now or texts else ""))

    def _title_dates(self, title: str) -> None:
        """"31 a 01/01" no topo do caderno: preenche as datas, se ainda estão em branco."""
        if self.made.start or not title:
            return
        import re
        numbers = re.search(r"(\d{1,2})(?:/(\d{1,2}))?\s*(?:a|à|e|-|ate|até)\s*(\d{1,2})/(\d{1,2})", title, re.IGNORECASE)
        if not numbers:
            return
        first, month, last, end_month = numbers.groups()
        month = month or (end_month if int(first) <= int(last) else str(int(end_month) - 1 or 12))
        for key, text in (("start", f"{first}/{month}"), ("end", f"{last}/{end_month}")):
            self.vars[key].set(text)
        self._head_changed()

    def find(self) -> None:
        texts = [" ".join(line.split()) for line in self.text.get("1.0", "end").splitlines()]
        texts = [text for text in texts if text]
        if self.busy:
            return
        if not texts:
            self.entry_note.configure(text="Escreva ou leia os produtos primeiro.")
            return
        self._head_changed()
        self._set_busy(True)

        def done(rows: list[tuple[Line, Found]]) -> None:
            self._set_busy(False)
            known = {code for line in self.made.lines for code in line.codes}
            again = []
            for line, found in rows:
                if line.codes and line.codes <= known:
                    again.append(line.name)
                    continue
                known |= line.codes
                if not line.ready:
                    self.options[line.id] = found
                self.made.lines.append(line)
            self.text.delete("1.0", "end")
            self.entry_note.configure(text="")
            self._keep()
            self._show_table()
            waiting = sum(not line.ready for line in self.made.lines)
            if again:
                self._say(f"Já estava na lista: {', '.join(again[:4])}.")
            elif waiting:
                self._say(f"Falta escolher {plural(waiting, 'produto', 'produtos')}: dê dois cliques na linha com ?.")
            self._lasts([line for line, _found in rows])

        self._ask(lambda tell: self.data.find(texts, tell), done, progress=lambda text: self.entry_note.configure(text=text), name="sr-montador-achar")

    def _ask(self, work, done, *, progress=None, name: str) -> None:
        def stop() -> None:
            self._set_busy(False)
            self.entry_note.configure(text="")

        def failed(error: Exception) -> None:
            stop()
            messagebox.showwarning("Montador", explain("Montador", error), parent=self)
        ask_ciss(self, self.data.link, work, done, failed, stop, progress=progress, name=name)

    # ---- Consultas ----------------------------------------------------------------------
    def _lasts(self, lines: list[Line]) -> None:
        """A última promoção chega depois, sem segurar a tela."""
        waiting = [line for line in lines if line.ready and not line.checked]
        if not waiting:
            return
        made = self.made

        def done(problem) -> None:
            if self.made is not made:
                return
            self._keep()
            self._show()
            note = problem.ciss or problem.club or ("" if self.data.club.ready() else "Entre no Clube para ver também o último preço dele.")
            if note or self.status.cget("text").startswith("Buscando"):
                self._say(note)
        run_background(self, lambda tell: self.data.lasts(waiting, made.start, tell), done, lambda error: self._say(explain("Montador", error)),
                       progress=self._say, name="sr-montador-ultimas")

    def refresh(self) -> None:
        if self.busy or not self.made.lines:
            return
        self._set_busy(True)

        def done(changed: int) -> None:
            self._set_busy(False)
            for line in self.made.lines:
                line.checked = False
            self._keep()
            self._show()
            self._say(f"{plural(changed, 'produto mudou', 'produtos mudaram')} de custo ou de venda." if changed else "Custo e venda estão iguais.")
            self._lasts(self.made.lines)
        self._ask(lambda: self.data.refresh(self.made), done, name="sr-montador-atualizar")

    def _club(self) -> None:
        def entered() -> None:
            for line in self.made.lines:
                line.checked = False
            self._paint()
            self._lasts(self.made.lines)
        ClubLoginWindow(self, self.data.club, entered)

    # ---- Tabela -----------------------------------------------------------------------------
    def _line(self, key: str) -> Line | None:
        return next((line for line in self.made.lines if line.id == key), None)

    def _scrolled(self, *move) -> None:
        self._close_cell(keep=True)
        self.tree.yview(*move)

    def _selected(self) -> str:
        chosen = self.tree.selection()
        return chosen[0] if chosen else ""

    @staticmethod
    def _worst(issues: list[Issue]) -> str:
        return next((tone for tone in ("danger", "warning", "info") if any(issue.tone == tone for issue in issues)), "")

    def _values(self, line: Line) -> tuple[tuple, str]:
        if not line.ready:
            return (MARKS["wait"], line.text, *("",) * (len(COLUMNS) - 2)), "wait"
        priced = bool(line.promo.strip() or line.club.strip())
        tone = self._worst(check(line)) if priced else ""

        def last(price: str, when: str) -> str:
            value = amount(price)
            return ("—" if line.checked else "") if value is None else f"{reais(value)} · {when[8:10]}/{when[5:7]}"
        name = f"{line.name}  ({len(line.variants)} códigos)" if len(line.variants) > 1 else line.name
        if line.until:
            name += f"  → até {day_text(line.until)[:5]}"
        if line.covered:
            name += "  → cartaz na outra lista"
        margin = line.margin
        return (MARKS[tone] if priced else "", name, line.unit, reais(line.cost) if line.cost > 0 else "—", reais(line.retail) if line.retail > 0 else "—", last(line.last_price, line.last_when),
                last(line.last_club, line.last_club_when), line.promo, line.club, line.limit, "" if margin is None else f"{margin * 100:.0f}%"), tone if tone in ("danger", "warning") else ""

    def _show(self) -> None:
        kept = self._selected()
        self.tree.delete(*self.tree.get_children())
        for line in self.made.lines:
            values, tag = self._values(line)
            self.tree.insert("", "end", iid=line.id, values=values, tags=(tag,) if tag else ())
        if kept and self.tree.exists(kept):
            self.tree.selection_set(kept)
        self._paint()

    def _update_row(self, line: Line) -> None:
        values, tag = self._values(line)
        if self.tree.exists(line.id):
            self.tree.item(line.id, values=values, tags=(tag,) if tag else ())
        self._paint()

    def _paint(self) -> None:
        lines = self.made.lines
        ready = [line for line in lines if line.ready]
        priced = [line for line in ready if line.lowest is not None]
        margin = self.made.average_margin
        parts = [plural(len(lines), "produto", "produtos")]
        if len(ready) < len(lines):
            parts.append(f"{len(lines) - len(ready)} para escolher")
        if priced:
            parts.append(f"{len(priced)} com preço")
        if margin is not None:
            parts.append(f"sobra em média {margin * 100:.0f}% do preço")
        if self.made.approval:
            parts.append(f"aprovada por {self.made.approval}")
        self.heading.configure(text="  ·  ".join(parts))
        if self.data.club.ready():
            self.club_button.pack_forget()
        else:
            self.club_button.pack(side="right", padx=(6, 0))
        table = bool(self.table.winfo_manager())
        for button in (self.print_button, self.price_button, self.pdf_button):
            button.state(["!disabled"] if ready and table and not self.busy else ["disabled"])
        self.share_button.state(["!disabled"] if priced and table and not self.busy else ["disabled"])
        self.save_button.state(["!disabled"] if priced and table and not self.busy else ["disabled"])
        for button in (self.find_button, self.photo_button, self.refresh_button, self.add_button, self.open_button):
            button.state(["disabled"] if self.busy else ["!disabled"])
        self._paint_row()

    def _paint_row(self) -> None:
        line = self._line(self._selected())
        for button in self.row_buttons:
            button.state(["!disabled"] if line is not None and not self.busy else ["disabled"])
        if line is None:
            self.issue.configure(text="")
            return
        priced = bool(line.promo.strip() or line.club.strip())
        issues = check(line) if priced or not line.ready else []
        tone = self._worst(issues)
        color = {"danger": COLORS.danger, "warning": COLORS.warning}.get(tone, COLORS.text_muted if issues or not priced else COLORS.success)
        past = self.data.results.found.get(line.variants[0].code) if line.ready else None
        note = [issue.text for issue in issues] or (["Preço certo."] if priced else [])
        self.issue.configure(text="  ".join([*note, *([past.text] if past is not None and tone != "danger" else [])]), fg=color)

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        self._paint()

    def _say(self, text: str) -> None:
        self.status.configure(text=text)

    # ---- Linhas ----------------------------------------------------------------------------------
    def _clicked(self, event) -> None:
        if self.pricing and self.tree.identify_region(event.x, event.y) == "cell":
            column = COLUMNS[int(self.tree.identify_column(event.x)[1:]) - 1][0]
            if column in (*PRICES, "limit"):
                self._edit(self.tree.identify_row(event.y), column)

    def _double(self, event) -> str | None:
        key = self.tree.identify_row(event.y)
        if not key or (line := self._line(key)) is None:
            return None
        column = COLUMNS[int(self.tree.identify_column(event.x)[1:]) - 1][0]
        if not line.ready:
            self.choose()
        elif column == "unit":
            self.swap_unit()
        else:
            self._edit(key, column if column in EDITABLE else "promo")
        return "break"

    def choose(self) -> None:
        line = self._line(self._selected())
        if line is None or self.busy:
            return
        found = self.options.get(line.id)
        options = [Hit(item.code, item.ean, item.name, True) for item in line.variants] or (found.options if found else [])
        marked = [item.code for item in line.variants] or (found.several if found else [])

        def done(codes: list[str]) -> None:
            self._set_busy(True)

            def filled(variants) -> None:
                self._set_busy(False)
                chosen = [variants[code] for code in codes if code in variants]
                if not chosen:
                    self._say("Este produto está inativo no CISS.")
                    return
                line.fill(chosen)
                self.options.pop(line.id, None)
                if line.text:
                    self.data.memory.learn(line.text, codes)
                self._keep()
                self._show()
                self._lasts([line])
                following = next((item for item in self.made.lines if not item.ready), None)
                if following is not None:
                    self.tree.selection_set(following.id)
                    self.tree.see(following.id)
            self._ask(lambda: self.data.variants(codes), filled, name="sr-montador-escolher")
        ChooseProducts(self, self.data, line.text or line.name, options, marked, done)

    def swap_unit(self) -> None:
        if (line := self._line(self._selected())) is not None and line.ready:
            line.unit = "UN" if line.unit == "KG" else "KG"
            self._keep()
            self._update_row(line)

    def remove(self) -> None:
        line = self._line(self._selected())
        if line is None or self.busy or self._cell:
            return
        self.made.lines.remove(line)
        self.options.pop(line.id, None)
        self._keep()
        self._show() if self.made.lines else self._show_entry()

    # ---- Preços --------------------------------------------------------------------------------------
    def start_prices(self) -> None:
        """Põe o cursor no primeiro preço que falta; Enter anda sozinho."""
        self.pricing = True
        self._say("Digite e aperte Enter. Enter vazio pula.")
        first = "club" if self.made.campaign == "clube" else "promo"
        line = next((line for line in self.made.lines if line.ready and not getattr(line, first).strip()), None) or next((line for line in self.made.lines if line.ready), None)
        if line is not None:
            self._edit(line.id, first)

    def _edit(self, key: str, column: str) -> None:
        self._close_cell(keep=True)
        line = self._line(key)
        if line is None or not line.ready or column not in EDITABLE or self.busy:
            return
        self.tree.selection_set(key)
        self.tree.see(key)
        self.tree.update_idletasks()
        box = self.tree.bbox(key, column)
        if not box:
            return
        self._cell = key, column
        self.cell_value.set(getattr(line, EDITABLE[column]))
        self.cell.configure(justify="left" if column == "name" else "center")
        self.cell.place(x=box[0], y=box[1] - 5, width=box[2], height=box[3] + 10)
        self.cell.focus_set()
        self.cell.select_range(0, "end")
        self.cell.icursor("end")

    def _close_cell(self, *, keep: bool) -> None:
        if self._cell is None:
            return
        (key, column), self._cell = self._cell, None
        self.cell.place_forget()
        line = self._line(key)
        text = " ".join(self.cell_value.get().split())
        if line is None or not keep or text == getattr(line, EDITABLE[column]) or column == "name" and not text:
            return
        if column in PRICES and (value := amount(text)) is not None:
            text = reais(value)
        setattr(line, EDITABLE[column], text.upper() if column == "name" else text)
        if column in PRICES:
            line.until = line.covered = ""
        self._keep()
        self._update_row(line)

    def _next_cell(self, step: int) -> str:
        if self._cell is None:
            return "break"
        key, column = self._cell
        self._close_cell(keep=True)
        ready = [line.id for line in self.made.lines if line.ready]
        steps = [(line, name) for line in ready for name in (("club",) if self.made.campaign == "clube" else PRICES)]
        if (key, column) in steps:
            place = steps.index((key, column)) + step
            if 0 <= place < len(steps):
                self._edit(*steps[place])
            else:
                self._finished()
        else:
            self.tree.focus_set()
        return "break"

    def _next_row(self, step: int) -> str:
        if self._cell is None:
            return "break"
        key, column = self._cell
        self._close_cell(keep=True)
        ready = [line.id for line in self.made.lines if line.ready]
        place = ready.index(key) + step
        if 0 <= place < len(ready):
            self._edit(ready[place], column)
        return "break"

    def _finished(self) -> None:
        self.tree.focus_set()
        wrong = [line for line in self.made.lines if self._worst(check(line)) == "danger"]
        if wrong:
            self.tree.selection_set(wrong[0].id)
            self.tree.see(wrong[0].id)
            self._say(f"{plural(len(wrong), 'produto precisa', 'produtos precisam')} de atenção: estão em vermelho.")
        else:
            self._say("Tudo conferido. Clique em Salvar planilha.")

    # ---- Papel ------------------------------------------------------------------------------------------
    def print_form(self) -> None:
        if not printing.available():
            self.save_form()
            return
        try:
            choice = printing.resolve(printing.load_choice(self.data_dir))
        except printing.PrintingError as error:
            messagebox.showerror("Imprimir", explain("Montador", error), parent=self)
            return
        self._set_busy(True)

        def work() -> int:
            pdf = price_form.make_pdf(self.made, self.data_dir / "listas" / "para-preco.pdf")
            return printing.print_pdf(pdf, choice, title="Lista para pôr preço")

        def done(sent: int) -> None:
            self._set_busy(False)
            self.made.printed = date.today().isoformat()
            self._keep()
            self._say(f"{plural(sent, 'folha enviada', 'folhas enviadas')} para {choice.where}. Quando os preços voltarem, clique em Colocar preços.")
        run_background(self, work, done, self._print_failed, name="sr-montador-imprimir")

    def _print_failed(self, error: Exception) -> None:
        self._set_busy(False)
        messagebox.showerror("Imprimir", explain("Montador", error), parent=self)

    def save_form(self, path: str = "") -> None:
        path = path or filedialog.asksaveasfilename(parent=self, title="Lista para pôr preço", initialfile=Path(file_name(self.made)).with_suffix(".pdf").name, defaultextension=".pdf",
                                                    filetypes=[("PDF", "*.pdf")])
        if path:
            try:
                open_file(price_form.make_pdf(self.made, path))
            except OSError as error:
                self._print_failed(error)

    # ---- Salvar ---------------------------------------------------------------------------------------------
    def save(self) -> None:
        self._close_cell(keep=True)
        self._head_changed()
        if stop := problems(self.made):
            messagebox.showinfo("Falta pouco", "\n\n".join(stop[:4]), parent=self)
            return
        wrong = [(line, issue) for line in self.made.lines if not line.covered for issue in check(line) if issue.tone == "danger"]
        if wrong:
            lines = [f"{line.name}: {issue.text}" for line, issue in wrong]
            if not messagebox.askyesno("Confira antes de salvar", "\n".join(lines[:10]) + (f"\n... e mais {len(lines) - 10}" if len(lines) > 10 else "") + "\n\nSalvar assim mesmo?", parent=self, default="no"):
                self.tree.selection_set(wrong[0][0].id)
                self.tree.see(wrong[0][0].id)
                return
        self._join_posters()
        folder = documents()
        target = folder / file_name(self.made)
        if self.made.saved and Path(self.made.saved).parent.is_dir():
            target = Path(self.made.saved).parent / target.name
        try:
            write_sheet(self.made, target)
        except (OSError, ValueError) as error:
            messagebox.showerror("Salvar planilha", explain("Montador", error), parent=self)
            return
        self.made.saved = str(target)
        self._keep()
        self._show()
        self._say(f"Planilha salva: {target}")
        if self.on_posters is not None and messagebox.askyesno("Planilha salva", f"{target.name}\n\nFicou em Documentos, SR Studio, Promoções.\n\nQuer ir para a tela de imprimir os cartazes?", parent=self):
            self.on_posters(target)

    # ---- Divulgar -----------------------------------------------------------------------------------------------
    def copy_text(self) -> None:
        self._close_cell(keep=True)
        self._head_changed()
        try:
            text = share_text.whatsapp(self.made)
        except ValueError as error:
            messagebox.showinfo("Falta pouco", str(error), parent=self)
            return
        self.clipboard_clear()
        self.clipboard_append(text)
        self._say("Texto copiado. Abra o WhatsApp e cole.")

    def _send(self, where: Callable[[Path], None] | None) -> None:
        """Leva a planilha já salva; sem salvar, ela não existe ainda."""
        saved = Path(self.made.saved) if self.made.saved else None
        if saved is None or not saved.is_file():
            messagebox.showinfo("Falta pouco", "Clique primeiro em Salvar planilha.", parent=self)
        elif where is not None:
            where(saved)

    def _join_posters(self) -> None:
        """O mesmo produto em duas promoções seguidas, com o mesmo preço: um cartaz só resolve."""
        last = self.made.days[1]
        # Só com a lista que vem depois: o cartaz da que veio antes já saiu com a data dela.
        same = [(line, other, match) for line, other, match in twins(self.made, self.shelf.all())
                if not (line.covered or match.covered or line.until) and other.days[1] > last and same_price(line, match)]
        if not same:
            return
        other = same[0][1]
        same = [row for row in same if row[1].id == other.id]
        names = "\n".join(f"{line.name} · {line.promo or line.club}" for line, _other, _match in same[:8])
        if messagebox.askyesno("Um cartaz só", f"Estes produtos também estão em {other.label} ({span(*other.days)}), com o mesmo preço:\n\n{names}\n\n"
                               f"Fazer um cartaz só, válido até {other.days[1]:%d/%m}?", parent=self):
            for line, _other, match in same:
                line.until, match.covered = other.end, self.made.id
            self.shelf.save(other)


__all__ = ["BuilderView", "ChooseProducts", "ReaderKeyWindow", "documents", "read_day"]
