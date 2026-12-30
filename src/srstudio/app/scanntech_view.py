"""As promoções aceitas na Scanntech (Beta 2.02): a aba, com o cartaz de cada uma, e a escolha das que entram no Montador."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from tkinter import messagebox, ttk

from srstudio.app.ciss_login import ScanLoginWindow, ask_ciss
from srstudio.app.components import card
from srstudio.app.design import COLORS, FONT, LAYOUT
from srstudio.app.fitting import wrap
from srstudio.app.greens_view import GreensView
from srstudio.app.ui_kit import Tooltip
from srstudio.core.models import to_decimal
from srstudio.core.money import reais
from srstudio.diagnostics.day_panel import plural
from srstudio.diagnostics.error_log import explain
from srstudio.posters import live_preview, manual
from srstudio.posters.manual import ManualPoster
from srstudio.products.scanntech import Offer, ScanLink

COLUMNS = (("mark", "", 34, False), ("name", "Produto", 250, True), ("price", "Preço", 70, False), ("limit", "Limite", 60, False), ("until", "Validade", 104, False))
HEADLINE = "OFERTA ESPECIAL"


def poster_of(offer: Offer, headline: str = HEADLINE) -> ManualPoster:
    words = offer.name.split()
    unit = "À LATA" if "LATA" in words else "À GARRAFA" if "LN" in words else "UN"
    return ManualPoster("one", offer.name, headline, reais(offer.price) if offer.price else "", unit=unit, validity=offer.validity, limit=offer.limit_text, code=offer.codes[0] if offer.codes else "")


class ScanList(tk.Frame):
    """A lista com a marca de cada promoção. ``desk`` guarda as marcas enquanto o programa está aberto."""

    def __init__(self, master: tk.Widget, link: ScanLink, desk: dict, on_change: Callable[[], None], *, last: date | None = None) -> None:
        super().__init__(master, bg=COLORS.surface)
        self.link, self.on_change, self.last = link, on_change, last  # ``last``: o fim da promoção da loja, para avisar da que termina antes
        self.marks: set[str] = desk.setdefault("marks", set())
        self.busy = False
        top = tk.Frame(self, bg=COLORS.surface)
        top.pack(fill="x", padx=16, pady=(12, 0))
        tk.Label(top, text="Aceitas na Scanntech", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["section"], "bold")).pack(side="left")
        self.update_button = ttk.Button(top, text="Atualizar da Scanntech", style="Secondary.TButton", command=self.refresh)
        self.update_button.pack(side="right")
        Tooltip(self.update_button, "Só consulta: não aceita nem rejeita nenhuma promoção no site.")
        line = tk.Frame(self, bg=COLORS.surface)
        line.pack(fill="x", padx=16, pady=(6, 8))
        tk.Label(line, text="Loja", bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"], "bold")).pack(side="left", padx=(0, 6))
        self.store = ttk.Combobox(line, state="readonly", width=32, font=(FONT["family"], FONT["small"]))
        self.store.pack(side="left")
        self.store.bind("<<ComboboxSelected>>", lambda _event: self._store_changed())
        self.store.bind("<MouseWheel>", lambda _event: "break")
        self.all_button = ttk.Button(line, text="Marcar todas", style="Toolbar.TButton", command=self.toggle_all)
        self.all_button.pack(side="right")
        self.note = tk.Label(self, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w", justify="left")
        self.note.pack(fill="x", padx=16)
        self.about = tk.Label(self, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w", justify="left")
        self.about.pack(side="bottom", fill="x", padx=16, pady=(8, 12))
        wrap(self.about)
        place = tk.Frame(self, bg=COLORS.surface)
        place.pack(fill="both", expand=True, padx=16, pady=(6, 0))
        self.tree = ttk.Treeview(place, columns=[item[0] for item in COLUMNS], show="headings", height=8, selectmode="browse")
        for key, title, width, stretch in COLUMNS:
            self.tree.heading(key, text=title, anchor="w" if key == "name" else "center")
            self.tree.column(key, width=width, minwidth=min(width, 60), stretch=stretch, anchor="w" if key == "name" else "center")
        bar = ttk.Scrollbar(place, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.tag_configure("warning", foreground=COLORS.warning)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._describe())
        self.tree.bind("<ButtonRelease-1>", self._clicked)
        self.tree.bind("<space>", lambda _event: self._toggle(self.selected()) or "break")
        self.show()

    # ---- O que mostra ---------------------------------------------------------------
    def offers(self) -> list[Offer]:
        return self.link.current()

    def selected(self) -> Offer | None:
        chosen = self.tree.selection()
        return next((offer for offer in self.offers() if chosen and offer.id == chosen[0]), None)

    def marked(self) -> list[Offer]:
        return [offer for offer in self.offers() if offer.id in self.marks]

    def warnings(self, offer: Offer) -> list[str]:
        found = offer.warnings()
        if (other := self.link.repeated(offer)) is not None:
            found.append(f"Repetida: o mesmo código está em outra promoção aceita, por {reais(other.price)}.")
        if offer.days[0] > date.today():
            found.append(f"Começa em {offer.days[0]:%d/%m}.")
        if self.last is not None and offer.days[1] < self.last:
            found.append(f"Termina em {offer.days[1]:%d/%m}, antes da sua promoção ({self.last:%d/%m}).")
        return found

    def show(self) -> None:
        offers, kept = self.offers(), self.tree.selection()
        self.marks &= {offer.id for offer in offers}
        self.tree.delete(*self.tree.get_children())
        for offer in offers:
            first, last = offer.days
            self.tree.insert("", "end", iid=offer.id, tags=("warning",) if self.warnings(offer) else (),
                             values=("☑" if offer.id in self.marks else "☐", offer.name, reais(offer.price) if offer.price else "—", offer.limit_text or "—", f"{first:%d/%m} a {last:%d/%m}"))
        if kept and self.tree.exists(kept[0]):
            self.tree.selection_set(kept[0])
        self.store.configure(values=list(self.link.stores.values()))
        self.store.set(self.link.stores.get(self.link.store, ""))
        self.store.state(["!disabled"] if self.link.stores and not self.busy else ["disabled"])
        self.all_button.configure(text="Desmarcar todas" if offers and len(self.marked()) == len(offers) else "Marcar todas")
        self.all_button.state(["!disabled"] if offers and not self.busy else ["disabled"])
        if not self.busy:
            self.note.configure(text=self._when(offers))
        self._describe()

    def _when(self, offers: list[Offer]) -> str:
        if not self.link.at:
            return "Clique em Atualizar da Scanntech para trazer as promoções que a loja aceitou."
        at = datetime.fromisoformat(self.link.at)
        count = plural(len(offers), "promoção aceita", "promoções aceitas") if offers else "Nenhuma promoção aceita nesta loja"
        return f"{count}. Consulta de {'hoje' if at.date() == date.today() else f'{at:%d/%m}'} às {at:%H:%M}."

    def _describe(self) -> None:
        offer = self.selected()
        if offer is None:
            self.about.configure(text="Clique no quadradinho para marcar. Clique no nome para ver os detalhes.", fg=COLORS.text_muted)
            return
        notes = self.warnings(offer)
        parts, total = [offer.author], to_decimal(offer.total) if offer.total else None
        if offer.pack > 1 and total:
            parts.append(f"caixa com {offer.pack} por R$ {reais(total)}")
        if offer.deal and total:
            parts.append(f"{offer.deal.lower()}, paga R$ {reais(total)}")
        if offer.usual:
            parts.append(f"preço normal na loja: {reais(offer.usual)}")
        parts.append(f"código {', '.join(offer.codes[:3])}{'...' if len(offer.codes) > 3 else ''}")
        self.about.configure(text="  ".join(notes) or " · ".join(part for part in parts if part), fg=COLORS.warning if notes else COLORS.text_muted)

    # ---- Marcar ---------------------------------------------------------------------
    def _clicked(self, event) -> None:
        if self.tree.identify_region(event.x, event.y) == "cell" and self.tree.identify_column(event.x) == "#1":
            key = self.tree.identify_row(event.y)
            self._toggle(next((offer for offer in self.offers() if offer.id == key), None))

    def _toggle(self, offer: Offer | None) -> None:
        if offer is None or self.busy:
            return
        self.marks ^= {offer.id}
        self.show()
        self.on_change()

    def toggle_all(self) -> None:
        """Marca as que não têm aviso: a repetida mais cara e a que só vale com cartão ficam para a pessoa decidir."""
        offers = self.offers()
        if len(self.marked()) == len(offers):
            self.marks.clear()
        else:
            clean = {offer.id for offer in offers if not self.warnings(offer)}
            self.marks |= clean if clean - self.marks else {offer.id for offer in offers}
        self.show()
        self.on_change()

    # ---- Consulta --------------------------------------------------------------------
    def refresh(self) -> None:
        if self.busy:
            return
        self._set_busy(True, "Consultando a Scanntech...")

        def stop() -> None:
            self._set_busy(False)

        def done(_offers) -> None:
            stop()
            self.on_change()

        def failed(error: Exception) -> None:
            stop()
            messagebox.showwarning("Scanntech", explain("Scanntech", error), parent=self)
        ask_ciss(self, self.link, self.link.refresh, done, failed, stop, progress=lambda text: self.note.configure(text=text), name="sr-scanntech", window=ScanLoginWindow)

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self.busy = busy
        self.update_button.state(["disabled"] if busy else ["!disabled"])
        self.show()
        if text:
            self.note.configure(text=text)

    def _store_changed(self) -> None:
        code = next((code for code, name in self.link.stores.items() if name == self.store.get()), 0)
        if code == self.link.store or self.busy:
            return
        ready = self.link.choose_store(code)
        self.show()
        self.on_change()
        if not ready:
            self.refresh()


class ScanChooser(tk.Toplevel):
    """As aceitas, para marcar as que entram na planilha."""

    def __init__(self, parent, link: ScanLink, already: set[str], last: date | None, done: Callable[[list[Offer]], None]) -> None:
        super().__init__(parent)
        self.done = done
        self.title("SR Studio · Promoções da Scanntech")
        self.transient(parent.winfo_toplevel())
        self.configure(bg=COLORS.surface)
        top = parent.winfo_toplevel()
        self.geometry(f"760x560+{top.winfo_rootx() + max(0, (top.winfo_width() - 760) // 2)}+{top.winfo_rooty() + max(0, (top.winfo_height() - 560) // 3)}")
        bar = tk.Frame(self, bg=COLORS.surface)
        bar.pack(side="bottom", fill="x", padx=16, pady=(0, 14))
        self.use_button = ttk.Button(bar, text="Usar as marcadas", style="Primary.TButton", command=self.use)
        self.use_button.pack(side="right")
        ttk.Button(bar, text="Cancelar", style="Ghost.TButton", command=self.destroy).pack(side="right", padx=8)
        self.list = ScanList(self, link, {"marks": set(already)}, self._changed, last=last)
        self.list.pack(fill="both", expand=True)
        self.bind("<Escape>", lambda _event: self.destroy())
        self._changed()
        if not link.at or link.at[:10] != date.today().isoformat():
            self.after(80, self.list.refresh)  # de ontem: já busca as de hoje

    def _changed(self) -> None:
        if hasattr(self, "list"):
            many = len(self.list.marked())
            self.use_button.configure(text=f"Usar {plural(many, 'marcada', 'marcadas')}" if many else "Usar as marcadas")

    def use(self) -> None:
        if not self.list.busy:
            chosen = self.list.marked()
            self.destroy()
            self.done(chosen)


class ScanView(GreensView):
    """A aba Scanntech: ver as ativas, marcar e imprimir o cartaz com preço, validade e limite."""

    output_title = "Scanntech"
    output_words = ("cartaz", "cartazes")

    def __init__(self, master: tk.Widget, data_dir: Path, link: ScanLink, *, toast=None, settings=None, desk: dict | None = None, on_edit: Callable[[ManualPoster], None] | None = None) -> None:
        tk.Frame.__init__(self, master, bg=COLORS.bg)
        self.pack(fill="both", expand=True, padx=LAYOUT["page_pad_x"], pady=(16, 14))
        self.data_dir, self.toast, self.settings, self.link, self.on_edit = Path(data_dir), toast, settings, link, on_edit
        self.desk = desk if desk is not None else {}
        self.busy, self.page, self.sheets, self.picker = False, 0, [], None
        self._preview_after = None
        self.columnconfigure(0, weight=3, uniform="scanntech")
        self.columnconfigure(1, weight=2, uniform="scanntech")
        self.rowconfigure(0, weight=1)
        self._build_preview()
        self.real.pack_forget()
        left = card(self)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        head = tk.Frame(left, bg=COLORS.surface)
        head.pack(side="bottom", fill="x", padx=16, pady=(0, 12))
        tk.Label(head, text="Enunciado do cartaz", bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"], "bold")).pack(side="left", padx=(0, 6))
        self.headline = tk.StringVar(self, self.desk.get("headline", HEADLINE))
        ttk.Entry(head, textvariable=self.headline, width=26, font=(FONT["family"], FONT["body"])).pack(side="left")
        self.headline.trace_add("write", lambda *_args: self._changed())
        self.edit_button = ttk.Button(head, text="Mudar este cartaz...", style="Toolbar.TButton", command=self.edit)
        self.edit_button.pack(side="right")
        Tooltip(self.edit_button, "Abre o cartaz da prévia no Cartaz manual, já preenchido, para trocar nome, preço ou limite.")
        self.picker = ScanList(left, link, self.desk, self._changed)
        self.picker.pack(fill="both", expand=True)
        self.picker.tree.bind("<<TreeviewSelect>>", lambda _event: self._look(), add="+")
        self._build_actions()
        self._changed()

    # ---- Cartazes ------------------------------------------------------------------------
    def posters(self) -> list[ManualPoster]:
        headline = " ".join(self.headline.get().split()) or HEADLINE
        return [poster_of(offer, headline) for offer in self.picker.marked()]

    def _look(self) -> None:
        """Clicar em uma promoção mostra o cartaz dela, marcada ou não."""
        offer = self.picker.selected()
        keys = [item.id for item in self.picker.marked()]
        if offer is not None and offer.id in keys:
            self.page = keys.index(offer.id)
        self._changed()

    def _paper_width(self) -> int:
        slide = live_preview.read_slide(manual.model_path(ManualPoster("one", limit="1")))
        room_w, room_h = max(200, self.paper.winfo_width() - 24), max(260, self.paper.winfo_height() - 24)
        return max(160, min(room_w, int(room_h * slide.width / slide.height), 760))

    def _shown(self) -> ManualPoster:
        offer = self.picker.selected()
        if offer is not None and offer.id not in self.picker.marks:
            return poster_of(offer, " ".join(self.headline.get().split()) or HEADLINE)
        return self.sheets[self.page] if self.sheets else ManualPoster("one", campaign=HEADLINE)

    def _show_preview(self) -> None:
        self._preview_after = None
        if self.picker is None:
            return
        self.desk["headline"] = self.headline.get()
        self.sheets = self.posters()
        self.page = max(0, min(self.page, len(self.sheets) - 1))
        poster = self._shown()
        try:
            self._put(manual.preview(poster, self._paper_width()))
        except (OSError, ValueError, KeyError) as error:
            self.preview_note.configure(text=f"Não deu para desenhar a prévia: {explain('Scanntech', error)}")
            return
        inside = bool(self.sheets) and poster is self.sheets[self.page]
        self.preview_note.configure(text=f"Cartaz {self.page + 1} de {len(self.sheets)}" if inside else "Não está marcado para imprimir" if poster.name else "Marque as promoções na lista")
        self.edit_button.state(["!disabled"] if poster.name and self.on_edit is not None else ["disabled"])
        self._paint_buttons()

    def turn(self, step: int) -> None:
        self.page = max(0, min(self.page + step, len(self.sheets) - 1))
        marked = self.picker.marked()
        if marked:
            self.picker.tree.selection_set(marked[self.page].id)
        self._changed()

    def edit(self) -> None:
        if self.on_edit is not None and (poster := self._shown()).name:
            self.on_edit(poster)

    # ---- Saída ----------------------------------------------------------------------------
    def _paint_buttons(self) -> None:
        super()._paint_buttons()
        if hasattr(self, "print_button") and self.sheets:
            self.print_button.configure(text=f"Imprimir {plural(len(self.sheets), 'cartaz', 'cartazes')}")

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self.busy = busy
        self.status.configure(text=text)
        self._paint_buttons()

    def batch(self) -> list[ManualPoster]:
        return [] if self.busy or self.picker.busy else self.posters()

    def _sure(self) -> bool:
        """O que o cliente pode reclamar no caixa é perguntado antes de sair no papel."""
        doubts = [f"{offer.name}: {note}" for offer in self.picker.marked() for note in self.picker.warnings(offer)]
        if not doubts:
            return True
        return messagebox.askyesno("Confira antes de imprimir", "\n\n".join(doubts[:6]) + (f"\n\n... e mais {len(doubts) - 6}" if len(doubts) > 6 else "") + "\n\nFazer os cartazes assim mesmo?", parent=self, default="no")

    def save(self) -> None:
        if (batch := self.batch()) and self._sure():
            self.save_batch(batch)

    def print_now(self, choose: bool = False) -> None:
        if self.can_print() and (batch := self.batch()) and self._sure():
            self.print_batch(batch, choose=choose)

    def _out(self, batch: list[ManualPoster]) -> None:
        """Os cartazes saíram; as marcas continuam, para imprimir de novo se precisar."""


__all__ = ["ScanChooser", "ScanList", "ScanView", "poster_of"]
