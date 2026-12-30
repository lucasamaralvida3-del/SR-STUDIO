"""O resultado das promoções que já passaram e o que vale repetir, dentro do Montador (Beta 2.0)."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import date
from decimal import Decimal
from tkinter import messagebox, ttk

from srstudio.app.ciss_login import ask_ciss
from srstudio.app.design import COLORS, FONT
from srstudio.core.money import reais
from srstudio.diagnostics.day_panel import plural
from srstudio.diagnostics.error_log import explain
from srstudio.posters.promo_list import PromoList
from srstudio.products.promo_data import PromoData
from srstudio.products.results import GOOD, TITLES, TRAFFIC, WEAK, Outcome

VIEWS = (("suggest", "Sugestões"), (GOOD, "Vale repetir"), (TRAFFIC, "Sobrou menos"), (WEAK, "Só deu desconto"), ("", "Tudo"))
COLUMNS = (("mark", "", 34, False), ("name", "Produto", 270, True), ("when", "Quando", 66, False), ("price", "Preço", 74, False), ("usual", "Vendia/dia", 84, False), ("sold", "Vendeu/dia", 88, False),
           ("times", "Vezes", 58, False), ("gain", "Sobrou/dia", 92, False))
EMPTY = {"suggest": "Ainda não há sugestão. Clique em Buscar resultados: o SR Studio aprende com as promoções que já terminaram.",
         "": "Nenhum resultado ainda. Clique em Buscar resultados."}


def _amount(text: str) -> str:
    return f"{Decimal(text):.1f}".replace(".", ",").removesuffix(",0")


class ResultsWindow(tk.Toplevel):
    def __init__(self, parent, data: PromoData, lists: list[PromoList], inside: set[str], add: Callable[[list[str]], None]) -> None:
        super().__init__(parent)
        self.data, self.lists, self.inside, self.add = data, lists, inside, add
        self.view, self.busy = "suggest", False
        self.marked: list[str] = []
        self.rows: dict[str, Outcome] = {}
        self.title("SR Studio · Resultado das promoções")
        self.transient(parent.winfo_toplevel())
        self.configure(bg=COLORS.surface)
        top = parent.winfo_toplevel()
        self.geometry(f"900x580+{top.winfo_rootx() + max(0, (top.winfo_width() - 900) // 2)}+{top.winfo_rooty() + max(0, (top.winfo_height() - 580) // 3)}")
        self.minsize(720, 420)
        body = tk.Frame(self, bg=COLORS.surface, padx=22, pady=16)
        body.pack(fill="both", expand=True)
        head = tk.Frame(body, bg=COLORS.surface)
        head.pack(fill="x")
        self.ask_button = ttk.Button(head, text="Buscar resultados", style="Secondary.TButton", command=self.ask)
        self.ask_button.pack(side="right")
        tk.Label(head, text="O que deu certo nas promoções", bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 16, "bold")).pack(side="left")
        row = tk.Frame(body, bg=COLORS.surface)
        row.pack(fill="x", pady=(10, 8))
        self.chips: dict[str, tk.Label] = {}
        for key, text in VIEWS:
            chip = tk.Label(row, text=text, padx=10, pady=5, cursor="hand2", font=(FONT["family"], FONT["small"], "bold"))
            chip.pack(side="left", padx=(0, 6))
            chip.bind("<Button-1>", lambda _event, which=key: self.choose(which))
            self.chips[key] = chip
        bottom = tk.Frame(body, bg=COLORS.surface)
        bottom.pack(side="bottom", fill="x", pady=(10, 0))
        self.use = ttk.Button(bottom, text="Pôr na lista", style="Primary.TButton", command=self._use)
        self.use.pack(side="left")
        ttk.Button(bottom, text="Fechar", command=self.destroy).pack(side="left", padx=10)
        self.note = tk.Label(bottom, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"], "bold"), anchor="w", justify="left", wraplength=560)
        self.note.pack(side="left", fill="x", expand=True)
        place = tk.Frame(body, bg=COLORS.surface)
        place.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(place, columns=[item[0] for item in COLUMNS], show="headings", selectmode="browse")
        for key, title, width, stretch in COLUMNS:
            self.tree.heading(key, text=title, anchor="w" if key == "name" else "center")
            self.tree.column(key, width=width, stretch=stretch, anchor="w" if key == "name" else "center")
        bar = ttk.Scrollbar(place, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<ButtonRelease-1>", lambda event: self._toggle(self.tree.identify_row(event.y)))
        self.tree.bind("<space>", lambda _event: self._toggle(self.tree.focus()) or "break")
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._explain())
        self.empty = tk.Label(place, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["body"]), wraplength=460)
        self.bind("<Escape>", lambda _event: self.destroy())
        self.show()

    def _found(self) -> list[Outcome]:
        book = self.data.results
        return book.suggest(self.inside) if self.view == "suggest" else book.rows(self.view)

    def choose(self, view: str) -> None:
        self.view = view
        self.show()

    def show(self) -> None:
        for key, chip in self.chips.items():
            chip.configure(bg=COLORS.primary if key == self.view else COLORS.primary_soft, fg=COLORS.text_on_primary if key == self.view else COLORS.primary)
        self.rows = {item.code: item for item in self._found()}
        self.tree.delete(*self.tree.get_children())
        for code, item in self.rows.items():
            mark = "na lista" if code in self.inside else "☑" if code in self.marked else "☐"
            gain = f"{'+' if Decimal(item.gain) > 0 else '-'} R$ {reais(abs(Decimal(item.gain)))}" if item.gain else "—"
            self.tree.insert("", "end", iid=code, values=("✓" if mark == "na lista" else mark, item.name, f"{date.fromisoformat(item.start):%d/%m}", f"R$ {reais(Decimal(item.price))}",
                                                          _amount(item.usual), _amount(item.sold), _amount(str(item.times)) if item.times is not None else "novo", gain))
        if self.rows:
            self.empty.place_forget()
        else:
            self.empty.configure(text=EMPTY.get(self.view, "Nenhum produto aqui."))
            self.empty.place(relx=.5, rely=.5, anchor="center")
        self._paint()

    def _paint(self) -> None:
        self.use.configure(text=f"Pôr {plural(len(self.marked), 'produto', 'produtos')} na lista" if self.marked else "Pôr na lista")
        self.use.state(["!disabled"] if self.marked and not self.busy else ["disabled"])
        self.ask_button.state(["disabled"] if self.busy else ["!disabled"])

    def _explain(self) -> None:
        chosen = self.tree.selection()
        if chosen and (item := self.rows.get(chosen[0])) is not None and not self.busy:
            self.note.configure(text=f"{TITLES[item.kind]}. {item.text}")

    def _toggle(self, code: str) -> None:
        if code in self.rows and code not in self.inside:
            self.marked.remove(code) if code in self.marked else self.marked.append(code)
            self.tree.set(code, "mark", "☑" if code in self.marked else "☐")
            self._paint()

    def ask(self) -> None:
        """Consulta os produtos das listas que já terminaram e que ainda não têm resultado."""
        today = date.today().isoformat()
        ended = [(item.code, item.name, made.end) for made in self.lists if made.end and made.end < today for line in made.lines if not line.scan for item in line.variants[:1]]
        missing = set(self.data.results.missing((code, end) for code, _name, end in ended))
        todo = list({code: name for code, name, _end in ended if code in missing}.items())
        if not todo:
            self.note.configure(text="Já está tudo em dia. O resultado de uma promoção aparece depois que ela termina.")
            return
        self.busy = True
        self._paint()

        def stop() -> None:
            self.busy = False
            self.note.configure(text="")
            self._paint()

        def done(count: int) -> None:
            stop()
            self.show()
            self.note.configure(text=f"{plural(count, 'produto consultado', 'produtos consultados')}.")

        def failed(error: Exception) -> None:
            stop()
            self.show()
            messagebox.showwarning("Resultado das promoções", explain("Montador", error), parent=self)
        ask_ciss(self, self.data.link, lambda tell: self.data.learn(todo, tell), done, failed, stop, progress=lambda text: self.note.configure(text=text), name="sr-resultados")

    def _use(self) -> None:
        if self.marked:
            marked = [self.data.results.found[code].code for code in self.marked if code in self.data.results.found]
            self.destroy()
            self.add(marked)


__all__ = ["ResultsWindow"]
