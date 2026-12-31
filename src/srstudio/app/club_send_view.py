"""A conferência antes de mandar um produto para o Clube SR (Beta 2.03): foto, códigos, preços, loja e datas na mesma janela."""
from __future__ import annotations

import tkinter as tk
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from tkinter import filedialog, ttk

from PIL import Image, ImageTk

from srstudio import access
from srstudio.app.ciss_login import ClubLoginWindow, ask_ciss
from srstudio.app.design import COLORS, FONT
from srstudio.app.fitting import wrap
from srstudio.app.ui_kit import Tooltip
from srstudio.core.money import reais
from srstudio.diagnostics.day_panel import plural
from srstudio.diagnostics.error_log import explain
from srstudio.posters.manual import ManualPoster, money
from srstudio.products import club, club_send
from srstudio.products.ciss import CissError, CissLink, bare
from srstudio.products.club_list import Item, set_limit
from srstudio.products.club_photos import PhotoBank
from srstudio.products.club_send import CAROUSELS, ClubSender, Found, Offer, Photo, Result, Unsure
from srstudio.products.club_shelf import LOOSE, shelf_of, with_unit

SIDE = 210
THUMB = 46
NEAR = "PRODUTO PRÓXIMO À VALIDADE"


@dataclass(slots=True)
class Facts:
    code: str = ""
    normal: Decimal | None = None
    by_weight: bool = False
    options: list[tuple[str, str]] = field(default_factory=list)  # código e nome no CISS, quando o cartaz veio sem código
    found: Found | None = None
    photo: Photo | None = None  # do banco de fotos do SR Studio
    note: str = ""


def gather(sender: ClubSender, ciss: CissLink | None, poster: ManualPoster, code: str) -> Facts:
    """O que dá para preencher sozinho. O CISS só ajuda: sem ele, a pessoa digita o código e o preço normal."""
    code = bare(code)
    facts = Facts(code, money(poster.price) if poster.model == "two" else None, poster.unit == "KG")
    if ciss is not None and ciss.ready():
        try:
            hit = None
            if code:
                hit, _deal = ciss.offer(code, poster.name)
            else:
                hits = [item for item in ciss.search(poster.name) if item.active]
                hit = hits[0] if len(hits) == 1 else next((item for item in hits if item.name == poster.name.strip().upper()), None)
                facts.options = [(item.ean or item.code, item.name) for item in hits]
            if hit is not None:
                item = ciss.prices([hit.code]).get(hit.code)
                if item is not None and item.by_weight:
                    facts.by_weight = True
                if not code or code == hit.code and hit.ean and not facts.by_weight:
                    facts.code = hit.ean or hit.code
                if facts.normal is None and item is not None and item.retail > 0:
                    facts.normal = item.retail
        except CissError:
            facts.note = "O CISS não respondeu: confira o preço normal."
    if facts.code:
        facts.found = sender.look(facts.code)
        facts.photo = bank_photo(poster.name, facts.code)
    return facts


def bank_photo(name: str, code: str) -> Photo | None:
    return PhotoBank().exact([name], [code])


class ClubSendWindow(tk.Toplevel):
    """Nada sai antes do botão. Depois de mandar, a janela mostra o que foi conferido no site."""

    def __init__(self, parent, sender: ClubSender, poster: ManualPoster, *, ciss: CissLink | None = None, desk: dict | None = None, done: Callable[[Result], None] | None = None) -> None:
        super().__init__(parent)
        self.sender, self.poster, self.ciss, self.done = sender, poster, ciss, done
        self.desk = desk if desk is not None else {}
        self.busy, self.found, self.looked, self.result = False, None, "", None
        self.photos: list[Photo] = []
        self.chosen: Photo | None = None
        self._images: list[ImageTk.PhotoImage] = []
        self.title("SR Studio · Mandar para o Clube SR")
        self.transient(parent.winfo_toplevel())
        self.configure(bg=COLORS.surface)
        top = parent.winfo_toplevel()
        width, height = 820, 650
        self.geometry(f"{width}x{height}+{top.winfo_rootx() + max(0, (top.winfo_width() - width) // 2)}+{max(0, top.winfo_rooty() + (top.winfo_height() - height) // 3)}")
        self.minsize(760, 630)
        club_price = poster.second if poster.model == "two" else poster.price
        name = " ".join(poster.name.upper().split())
        about = f"{name} - {NEAR}"
        self.vars = {key: tk.StringVar(self, value) for key, value in (
            ("code", poster.code), ("name", name), ("about", about if len(about) <= club_send.ABOUT_MAX else name), ("normal", reais(money(poster.price)) if poster.model == "two" else ""),
            ("club", reais(money(club_price))), ("limit", self._limit(poster.limit)),
            ("unit", "KG" if poster.unit == "KG" else "UN"), ("carousel", shelf_of(name)))}
        self._build()
        self.bind("<Escape>", lambda _event: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.vars["code"].trace_add("write", lambda *_args: self._paint())
        self._show_photos()
        self._paint()
        self.lift()
        self.after(60, self.look)

    @staticmethod
    def _limit(text: str) -> str:
        """O Clube conta em unidades: limite em caixas fica em branco para a pessoa dizer quantas são."""
        made = Item("")
        set_limit(made, text)
        return "" if made.boxes else made.limit or "0"

    # ---- Tela ------------------------------------------------------------------------
    def _label(self, master, text: str, *, bold: bool = False, muted: bool = False, size: int | None = None) -> tk.Label:
        return tk.Label(master, text=text, bg=COLORS.surface, fg=COLORS.text_muted if muted else COLORS.text, anchor="w", justify="left",
                        font=(FONT["family"], size or FONT["small"], "bold" if bold else "normal"))

    def _build(self) -> None:
        bar = tk.Frame(self, bg=COLORS.surface)
        bar.pack(side="bottom", fill="x", padx=22, pady=(4, 16))
        self.send_button = ttk.Button(bar, text="Mandar para o Clube SR", style="Primary.TButton", command=self.send)
        self.send_button.pack(side="right")
        self.cancel_button = ttk.Button(bar, text="Cancelar", style="Ghost.TButton", command=self.close)
        self.cancel_button.pack(side="right", padx=8)
        self.site_button = ttk.Button(bar, text="Abrir no site", style="Ghost.TButton", command=self.open_site)
        self.status = self._label(self, "", bold=True)
        self.status.pack(side="bottom", fill="x", padx=22, pady=(4, 6))
        wrap(self.status)

        head = tk.Frame(self, bg=COLORS.surface)
        head.pack(fill="x", padx=22, pady=(16, 10))
        self._label(head, "Mandar para o Clube SR", bold=True, size=16).pack(fill="x")
        self.about = self._label(head, "", muted=True)
        self.about.pack(fill="x", pady=(2, 0))
        wrap(self.about)

        body = tk.Frame(self, bg=COLORS.surface)
        body.pack(fill="both", expand=True, padx=22)
        body.columnconfigure(1, weight=1)
        side = tk.Frame(body, bg=COLORS.surface)
        side.grid(row=0, column=0, sticky="n", padx=(0, 20))
        self._label(side, "Foto no aplicativo", bold=True).pack(fill="x", pady=(0, 3))
        frame = tk.Frame(side, bg="#FFFFFF", width=SIDE, height=SIDE, highlightthickness=1, highlightbackground=COLORS.border)
        frame._sr_theme_keep = True
        frame.pack()
        frame.pack_propagate(False)
        self.photo = tk.Label(frame, bg="#FFFFFF", fg="#6B7280", font=(FONT["family"], FONT["small"]), wraplength=SIDE - 30)
        self.photo._sr_theme_keep = True
        self.photo.pack(fill="both", expand=True)
        self.origin = self._label(side, "", muted=True)
        self.origin.pack(fill="x", pady=(4, 4))
        self.thumbs = tk.Frame(side, bg=COLORS.surface)
        self.thumbs.pack(fill="x")
        self.pick_button = ttk.Button(side, text="Escolher foto...", style="Secondary.TButton", command=self.pick_photo)
        self.pick_button.pack(fill="x", pady=(8, 0))

        grid = tk.Frame(body, bg=COLORS.surface)
        grid.grid(row=0, column=1, sticky="new")
        for column in range(12):
            grid.columnconfigure(column, weight=1, uniform="clube")
        self.widgets: list[ttk.Widget] = []

        def place(text: str, row: int, column: int, span: int, make) -> tk.Widget:
            box = tk.Frame(grid, bg=COLORS.surface)
            box.grid(row=row, column=column, columnspan=span, sticky="new", padx=(0, 10), pady=(0, 7))
            label = self._label(box, text, bold=True)
            label.pack(fill="x", pady=(0, 2))
            widget = make(box)
            widget.pack(fill="x")
            self.widgets.append(widget)
            widget.title = label
            return widget

        def entry(key: str):
            return lambda box: ttk.Entry(box, textvariable=self.vars[key], font=(FONT["family"], 11))

        def choice(key: str, values):
            def make(box):
                made = ttk.Combobox(box, textvariable=self.vars[key], values=values, state="readonly", font=(FONT["family"], 11))
                made.bind("<MouseWheel>", lambda _event: "break")
                return made
            return make

        self.code_box = place("Código de barras", 0, 0, 8, lambda box: ttk.Combobox(box, textvariable=self.vars["code"], font=(FONT["family"], 11)))
        self.code_box.bind("<Return>", lambda _event: self.look())
        self.code_box.bind("<<ComboboxSelected>>", self._option)
        self.code_box.bind("<MouseWheel>", lambda _event: "break")
        self.look_button = ttk.Button(grid, text="Procurar", style="Secondary.TButton", command=self.look)
        self.look_button.grid(row=0, column=8, columnspan=4, sticky="sew", padx=(0, 10), pady=(0, 7))
        place("Nome no aplicativo", 1, 0, 12, entry("name"))
        place("Descrição", 2, 0, 12, entry("about"))
        place("Preço normal", 3, 0, 4, entry("normal"))
        place("Preço Clube", 3, 4, 4, entry("club"))
        limit = place("Limite por cliente", 3, 8, 4, entry("limit"))
        Tooltip(limit, "0 é sem limite.")
        place("Aparece em", 4, 0, 8, choice("carousel", CAROUSELS))
        place("Vendido por", 4, 8, 4, choice("unit", ("UN", "KG")))

        def family(box):
            made = tk.Text(box, height=3, wrap="word", relief="flat", bd=0, highlightthickness=1, highlightbackground=COLORS.border, highlightcolor=COLORS.primary, bg=COLORS.surface_alt,
                           fg=COLORS.text, insertbackground=COLORS.text, font=(FONT["family"], 10), padx=6, pady=4)
            made.bind("<KeyRelease>", lambda _event: self._count())
            return made
        self.codes = place("Códigos que ganham o desconto", 5, 0, 12, family)
        self.fixed = self._label(grid, "", muted=True)
        self.fixed.grid(row=6, column=0, columnspan=12, sticky="ew", padx=(0, 10))
        wrap(self.fixed)

    def _count(self) -> None:
        many = len(self._typed_codes())
        self.codes.title.configure(text="Códigos que ganham o desconto" + (f" ({plural(many, 'código', 'códigos')})" if many else ""))

    def _typed_codes(self) -> tuple[str, ...]:
        return club_send.codes_of(self.codes.get("1.0", "end"))

    def _say(self, text: str, tone: str = "muted") -> None:
        self.status.configure(text=text, fg={"danger": COLORS.danger, "warning": COLORS.warning, "success": COLORS.success}.get(tone, COLORS.text_muted))

    def _paint(self) -> None:
        right = self.found is not None and bare(self.vars["code"].get()) == self.looked
        if self.result is not None:
            return
        for button, on in ((self.send_button, right), (self.look_button, True), (self.pick_button, True)):
            button.state(["!disabled"] if on and not self.busy else ["disabled"])
        if self.found is None:
            self.about.configure(text="Confira tudo antes. Nada vai para o Clube enquanto você não apertar o botão.")
        elif self.found.id:
            self.about.configure(text=f"Este produto já foi pelo SR Studio. Vai atualizar o mesmo cadastro (nº {self.found.id}).")
        else:
            self.about.configure(text="Primeira vez deste produto. Vai criar um cadastro novo; os antigos não são mexidos.")
        try:
            start, end = club_send.period(self.poster.validity)
            begin = "já" if start <= datetime.now() else f"em {start:%d/%m/%Y às %H:%M}"
            self.fixed.configure(text=f"Loja: só Santa Juliana.  Começa {begin} e termina em {end:%d/%m/%Y às %H:%M}.", fg=COLORS.text)
        except ValueError as error:
            self.fixed.configure(text=str(error), fg=COLORS.danger)

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self.busy = busy
        self._say(text)
        self._paint()

    def _lock(self, on: bool) -> None:
        """Enquanto manda, os campos ficam presos: o que está na tela é o que foi."""
        for widget in self.widgets:
            free = "readonly" if isinstance(widget, ttk.Combobox) and widget is not self.code_box else "normal"
            widget.configure(state="disabled" if on else free)

    def _unlock(self) -> None:
        self._lock(False)
        self._set_busy(False)

    # ---- Foto -------------------------------------------------------------------------
    def _image(self, photo: Photo, side: int) -> ImageTk.PhotoImage:
        with Image.open(BytesIO(photo.data)) as source:
            made = ImageTk.PhotoImage(source.resize((side, side), Image.Resampling.LANCZOS), master=self)
        self._images.append(made)
        return made

    def _show_photos(self) -> None:
        self._images = []
        for child in self.thumbs.winfo_children():
            child.destroy()
        if self.chosen is None:
            self.photo.configure(image="", text="Nenhuma foto ainda. Escolha uma do computador.")
            self.origin.configure(text="")
        else:
            self.photo.configure(image=self._image(self.chosen, SIDE - 4), text="")
            self.origin.configure(text=self.chosen.origin)
        for photo in self.photos[:4] if len(self.photos) > 1 else []:
            thumb = tk.Label(self.thumbs, image=self._image(photo, THUMB), bg="#FFFFFF", cursor="hand2", highlightthickness=2,
                             highlightbackground=COLORS.primary if photo is self.chosen else COLORS.border)
            thumb._sr_theme_keep = True
            thumb.pack(side="left", padx=(0, 4))
            thumb.bind("<Button-1>", lambda _event, item=photo: self._use_photo(item))
            Tooltip(thumb, photo.origin)

    def _use_photo(self, photo: Photo) -> None:
        if not self.busy and self.result is None:
            self.chosen = photo
            self._show_photos()

    def pick_photo(self, path: str = "") -> None:
        if self.busy:
            return
        path = path or filedialog.askopenfilename(parent=self, title="Foto do produto", filetypes=[("Fotos", "*.jpg *.jpeg *.png *.webp *.bmp"), ("Todos", "*.*")])
        if not path:
            return
        try:
            photo = Photo(club_send.square(Path(path).read_bytes()), "Do computador")
        except (OSError, ValueError) as error:
            self._say(explain("Foto para o Clube", error), "danger")
            return
        self.photos = [photo, *(item for item in self.photos if item.origin != photo.origin)]
        self._use_photo(photo)

    # ---- Procurar -----------------------------------------------------------------------
    def _option(self, _event=None) -> None:
        self.vars["code"].set(self.vars["code"].get().split(" ")[0])
        self.look()

    def look(self) -> None:
        if self.busy or self.result is not None:
            return
        code = self.vars["code"].get()
        if code.strip() and not bare(code):
            self._say("O código de barras tem só números.", "danger")
            return
        self.found = None
        self._set_busy(True, "Procurando no Clube, sem mudar nada...")
        ask_ciss(self, self.sender.link, lambda: gather(self.sender, self.ciss, self.poster, code), self._looked, self._failed, self.destroy, name="sr-clube-procurar", window=ClubLoginWindow)

    def _looked(self, facts: Facts) -> None:
        self.busy = False
        self.code_box.configure(values=[f"{code}  {name}" for code, name in facts.options])
        if facts.normal is not None and (not self.vars["normal"].get().strip() or self.poster.model != "two"):
            self.vars["normal"].set(reais(facts.normal))
        self.vars["unit"].set("KG" if facts.by_weight else self.vars["unit"].get())
        if facts.found is None:
            self._paint()
            self._say("Este cartaz está sem código. Escolha o produto na lista do código." if facts.options else "Digite ou bipe o código de barras do produto e aperte Procurar.", "warning")
            self.code_box.focus_set()
            return
        self.found, self.looked = facts.found, bare(facts.code)
        self.vars["code"].set(self.looked)
        self.codes.delete("1.0", "end")
        self.codes.insert("1.0", "; ".join(facts.found.codes))
        self._count()
        own = [photo for photo in self.photos if photo.origin == "Do computador"]
        self.photos = [*own, *facts.found.photos, *([facts.photo] if facts.photo else [])]
        self.chosen = next(iter(self.photos), None)
        self._show_photos()
        self._paint()
        notes = [facts.note] if facts.note else []
        if facts.found.running:
            notes.append(f"Já tem oferta antiga deste produto valendo no Clube: {'; '.join(facts.found.running[:2])}. Ela continua lá; desligue no site se não quiser as duas.")
        known = (*((facts.found.mine,) if facts.found.mine else ()), *facts.found.olds)
        if shelf := next((name for old in known for name in CAROUSELS if club_send.plain(name) == club_send.plain(old.carousel) and name not in LOOSE), ""):
            self.vars["carousel"].set(shelf)
        self._put_unit()
        if not self.vars["limit"].get().strip():
            before = next((old.limit for old in known if old.limit), 0)
            self.vars["limit"].set(str(before or ""))
            notes.append(f"O limite do cartaz está em caixas. Coloquei {before} unidades, o último do Clube: confira." if before else "O limite do cartaz está em caixas. Escreva quantas unidades são.")
        if self.chosen is None:
            notes.append("Não achei foto deste produto no Clube nem no banco. Escolha uma.")
        self._say(" ".join(notes), "warning")

    def _failed(self, error: Exception) -> None:
        if isinstance(error, Unsure):
            self.found = None  # a próxima tentativa procura antes de mandar
        self._lock(False)
        self._set_busy(False)
        self._say(explain("Clube SR", error), "danger")

    # ---- Mandar --------------------------------------------------------------------------
    def _put_unit(self) -> None:
        """Carne, verdura e padaria: KG ou UN no fim do nome, e na descrição que começa com ele."""
        before = " ".join(self.vars["name"].get().upper().split())
        after = with_unit(before, self.vars["unit"].get() == "KG", self.vars["carousel"].get(), club_send.NAME_MAX)
        if after != before:
            about = " ".join(self.vars["about"].get().split())
            self.vars["name"].set(after)
            if about.upper().startswith(before) and len(about) + len(after) - len(before) <= club_send.ABOUT_MAX:
                self.vars["about"].set(after + about[len(before):])

    def offer(self) -> Offer:
        self._put_unit()
        values = {key: " ".join(variable.get().split()) for key, variable in self.vars.items()}
        start, end = club_send.period(self.poster.validity)
        if not values["limit"].isdigit():
            raise ValueError("O limite por cliente é só o número. 0 é sem limite.")
        codes = self._typed_codes()
        made = Offer(values["name"], values["about"], codes if self.looked in codes else (self.looked, *codes), money(values["normal"]) or Decimal(0), money(values["club"]) or Decimal(0),
                     start, end, int(values["limit"]), values["unit"] == "KG", values["carousel"])
        if missing := club_send.problems(made):
            raise ValueError(" ".join(missing))
        return made

    def send(self) -> None:
        if self.busy or self.result is not None or self.found is None or bare(self.vars["code"].get()) != self.looked:
            return
        try:
            offer = self.offer()
            if self.chosen is None:
                raise ValueError("Escolha a foto do produto.")
        except ValueError as error:
            self._say(str(error), "danger")
            return
        if club_send.far(offer.end) and self.desk.get("far") != self.poster.validity:
            self.desk["far"] = self.poster.validity
            self._say(f"A oferta vai até {offer.end:%d/%m/%Y}. Está certo? Se estiver, aperte de novo.", "warning")
            return
        found = self.found
        photo = None if found.id and self.chosen in found.photos else self.chosen.data
        self._set_busy(True, "Mandando para o Clube...")
        self._lock(True)
        ask_ciss(self, self.sender.link, lambda tell: self.sender.send(offer, found, photo, tell), lambda result: self._sent(result, offer), self._failed, self._unlock,
                 progress=lambda text: self._say(text), name="sr-clube-mandar", window=ClubLoginWindow)

    def _sent(self, result: Result, offer: Offer) -> None:
        self.busy, self.result = False, result
        access.note("price_changed", f"Clube SR nº {result.id}: {offer.name} por R$ {reais(offer.club)} até {offer.end:%d/%m/%Y}" + (" (tirado do ar)" if result.withdrawn else ""))
        for widget in self.widgets:
            widget.configure(state="disabled")
        for button in (self.look_button, self.pick_button):
            button.state(["disabled"])
        self.send_button.pack_forget()
        self.cancel_button.configure(text="Fechar", style="Primary.TButton")
        self.site_button.pack(side="right", padx=8)
        if result.withdrawn:
            self._say(" ".join(result.notes) + f" Confira o cadastro nº {result.id} no site.", "danger")
        elif result.notes:
            self._say(f"Foi para o Clube (cadastro nº {result.id}), mas confira: " + " ".join(result.notes), "warning")
        else:
            self._say(f"Pronto! Está no Clube SR, cadastro nº {result.id}. Conferi no site: preço, loja, data, códigos e foto certos.", "success")
        if self.done is not None:
            self.done(result)

    def open_site(self) -> None:
        if self.result is not None:
            webbrowser.open(f"{club.SITE}/admin/discounts/without_points/{self.result.id}")

    def close(self) -> None:
        if not self.busy:
            self.destroy()


__all__ = ["ClubSendWindow", "Facts", "bank_photo", "gather"]
