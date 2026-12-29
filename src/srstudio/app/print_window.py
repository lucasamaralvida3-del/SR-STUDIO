"""Imprimir em Promoções e no Cartaz manual: a pessoa clica na folha (A4 ou A5) e confirma antes de mandar para a impressora (Beta 1.52)."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import ttk

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from srstudio.app import shell_look
from srstudio.app.background import run_background
from srstudio.app.design import COLORS, FONT
from srstudio.app.look import _rgb, polish, rounded
from srstudio.diagnostics.error_log import explain
from srstudio.posters import printing

SHEETS = {"A4": (210, 297), "A5": (148, 210)}  # milímetros: na tela a proporção é a de verdade
USUAL = {"A4": "Bandeja normal", "A5": "Bandeja multi"}
_MARGIN = 14  # em volta da folha, para a sombra


def zoom_of(widget: tk.Misc) -> float:
    """Quanto o Windows aumenta a tela (1 = 100%), para o desenho crescer junto com as letras."""
    return min(2.0, max(1.0, widget.winfo_fpixels("1i") / 96))


def band(window: tk.Misc, title: str, detail: str, area: str) -> tk.Frame:
    """A faixa azul-marinho do menu, com o ícone da área."""
    frame = tk.Frame(window, bg=shell_look.NAVY, padx=22, pady=15)
    frame._sr_theme_keep = True  # type: ignore[attr-defined]
    size = round(44 * zoom_of(window))
    photo = shell_look.keep_photo(frame, ("print-tile", area, size), lambda: shell_look.solid_tile(area, shell_look.tone_of(area), size))
    if photo is not None:
        tk.Label(frame, image=photo, bg=shell_look.NAVY, bd=0).pack(side="left", padx=(0, 14))
    words = tk.Frame(frame, bg=shell_look.NAVY)
    words.pack(side="left", fill="x", expand=True)
    tk.Label(words, text=title, bg=shell_look.NAVY, fg=shell_look.TEXT, font=(FONT["family"], 15, "bold"), anchor="w").pack(fill="x")
    tk.Label(words, text=detail, bg=shell_look.NAVY, fg=shell_look.TEXT_SOFT, font=(FONT["family"], 9), anchor="w").pack(fill="x")
    return frame


def center(window: tk.Toplevel, parent: tk.Misc) -> None:
    window.update_idletasks()
    top = parent.winfo_toplevel()
    wide, tall = window.winfo_reqwidth(), window.winfo_reqheight()
    x = top.winfo_rootx() + (top.winfo_width() - wide) // 2
    y = top.winfo_rooty() + (top.winfo_height() - tall) // 3
    window.geometry(f"+{max(0, min(x, window.winfo_screenwidth() - wide))}+{max(0, min(y, window.winfo_screenheight() - tall - 60))}")


def take_over(window: tk.Toplevel, tries: int = 40) -> None:
    """Enquanto a janela está aberta, a de trás espera (assim a seleção não muda no meio).

    O Tk recusa enquanto a janela não apareceu: tenta de novo daqui a pouco, sem parar o programa esperando.
    """
    try:
        window.grab_set()
        window.focus_set()
    except tk.TclError:
        if tries:
            window.after(50, lambda: take_over(window, tries - 1))


def sheet_image(paper: str, scale: float, chosen: bool) -> Image.Image:
    """A folha branca com o nome no meio. ``scale`` = pontos na tela por milímetro."""
    width, height = (round(side * scale) for side in SHEETS[paper])
    full = (width + _MARGIN * 2, height + _MARGIN * 2)
    shadow = Image.new("L", full, 0)
    ImageDraw.Draw(shadow).rounded_rectangle((_MARGIN, _MARGIN + 3, _MARGIN + width, _MARGIN + height + 3), 6, fill=120 if chosen else 70)
    image = Image.new("RGBA", full, (*_rgb(COLORS.primary if chosen else "#0B1C3F"), 0))
    image.putalpha(shadow.filter(ImageFilter.GaussianBlur(5)))
    page = rounded(width, height, 6, (255, 255, 255, 255), (*_rgb(COLORS.primary if chosen else COLORS.border_strong), 255))
    if chosen:  # borda de 2 pontos, como o cartão escolhido no Exportar do Estúdio
        page.alpha_composite(rounded(width - 2, height - 2, 5, (*_rgb(COLORS.surface_hover), 255), (*_rgb(COLORS.primary), 255)), (1, 1))
    ink = COLORS.primary if chosen else COLORS.text
    name = shell_look.title_image(paper, round(height * .27), ink)
    if name is None:
        name = Image.new("RGBA", (width, round(height * .3)), (0, 0, 0, 0))
        ImageDraw.Draw(name).text((width / 2, name.height / 2), paper, fill=ink, anchor="mm", font=ImageFont.load_default(round(height * .24)))
    page.alpha_composite(name, ((width - name.width) // 2, (height - name.height) // 2))
    image.alpha_composite(page, (_MARGIN, _MARGIN))
    return image


class Sheet(tk.Label):
    """Uma folha que se clica (ou se escolhe com Tab e Enter)."""

    def __init__(self, parent: tk.Misc, paper: str, scale: float, command: Callable[[str], None] | None = None) -> None:
        super().__init__(parent, bg=COLORS.surface, bd=0)
        self.paper = paper
        self.photos = {lit: shell_look.keep_photo(self, ("sheet", paper, round(scale, 3), lit), lambda lit=lit: sheet_image(paper, scale, lit)) for lit in (False, True)}
        self.light(command is None)
        if command is None:
            return
        self.configure(cursor="hand2", takefocus=1)
        for event, lit in (("<Enter>", True), ("<FocusIn>", True), ("<Leave>", False), ("<FocusOut>", False)):
            self.bind(event, lambda _event, lit=lit: self.light(lit))
        for event in ("<Button-1>", "<Return>", "<space>"):
            self.bind(event, lambda _event: command(paper))

    def light(self, lit: bool) -> None:
        self.configure(image=self.photos[lit])


class PrintWindow(tk.Toplevel):
    """Primeiro as folhas, depois a confirmação. ``send(escolha)`` só roda no botão azul da confirmação."""

    def __init__(self, parent: tk.Misc, data_dir: Path, many: str, send: Callable[[printing.PrinterChoice], None], *, area: str = "Promoções") -> None:
        super().__init__(parent)
        self.data_dir, self.many, self.send, self.area = Path(data_dir), many, send, area
        self.found: dict[str, printing.PrinterChoice | Exception] = {}
        self.paper = ""
        self.title("SR Studio · Imprimir")
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.configure(bg=COLORS.bg)
        zoom = zoom_of(self)
        self.scale = max(.45, min(.95 * zoom, (self.winfo_screenheight() - 90 - 345 * zoom) / SHEETS["A4"][1]))  # em tela baixa a folha encolhe
        band(self, f"Imprimir {area[0].lower()}{area[1:]}", f"{many} para imprimir", area).pack(fill="x")
        body = tk.Frame(self, bg=COLORS.bg, padx=20, pady=18)
        body.pack(fill="both", expand=True)
        self.card = tk.Frame(body, bg=COLORS.surface, highlightthickness=1, highlightbackground=COLORS.border, padx=26, pady=20)
        self.card.pack(fill="both", expand=True)
        self.card.columnconfigure(0, weight=1)
        self.card.rowconfigure(0, weight=1)
        self.foot = tk.Frame(body, bg=COLORS.bg)
        self.foot.pack(fill="x", pady=(14, 0))
        self._build_sheets()
        self._build_confirm()
        self.steps = {"sheets": self.sheets, "confirm": self.confirm}
        for step in self.steps.values():
            step.grid(row=0, column=0, sticky="nsew")
        self.update_idletasks()  # as duas partes têm o mesmo tamanho: a janela não pula ao trocar
        self.card.columnconfigure(0, minsize=max(step.winfo_reqwidth() for step in self.steps.values()))
        self.card.rowconfigure(0, minsize=max(step.winfo_reqheight() for step in self.steps.values()))
        self.show("sheets")
        self.bind("<Escape>", lambda _event: self.show("sheets") if self.paper else self.destroy())
        center(self, parent)
        self.after(30, lambda: polish(self))
        self.look_up()
        take_over(self)

    # ---- As duas partes ------------------------------------------------------
    def _words(self, parent: tk.Misc, size: int, *, bold: bool = False, color: str = COLORS.text, **options) -> tk.Label:
        return tk.Label(parent, bg=COLORS.surface, fg=color, font=(FONT["family"], size, "bold" if bold else "normal"), justify="left", anchor="w", **options)

    def _build_sheets(self) -> None:
        self.sheets = tk.Frame(self.card, bg=COLORS.surface)
        self._words(self.sheets, 15, bold=True, text="Em qual folha?").pack(fill="x")
        self._words(self.sheets, 9, color=COLORS.text_muted, text="Clique na folha. Antes de imprimir, o SR Studio pede para confirmar.").pack(fill="x", pady=(2, 10))
        row = tk.Frame(self.sheets, bg=COLORS.surface)
        row.pack()
        self.pages: dict[str, Sheet] = {}
        self.captions: dict[str, tk.Label] = {}
        for column, paper in enumerate(SHEETS):
            self.pages[paper] = Sheet(row, paper, self.scale, self.choose)
            self.pages[paper].grid(row=0, column=column, sticky="s", padx=round(22 * self.scale))
            self.captions[paper] = tk.Label(row, text=USUAL[paper], bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], 9), width=24, height=2,
                                            wraplength=round(180 * self.scale), justify="center", anchor="n")
            self.captions[paper].grid(row=1, column=column, sticky="n", pady=(2, 0))

    def _build_confirm(self) -> None:
        self.confirm = tk.Frame(self.card, bg=COLORS.surface)
        self.confirm.columnconfigure(1, weight=1)
        self.confirm.rowconfigure(0, weight=1)
        self.chosen_place = tk.Frame(self.confirm, bg=COLORS.surface)
        self.chosen_place.grid(row=0, column=0, padx=(0, 20))
        words = tk.Frame(self.confirm, bg=COLORS.surface)
        words.grid(row=0, column=1, sticky="ew")
        room = round(265 * zoom_of(self))
        self.question = self._words(words, 20, bold=True, wraplength=room)
        self.question.pack(fill="x")
        self.count = self._words(words, 12, bold=True, text=self.many)
        self.count.pack(fill="x", pady=(2, 0))
        self.where = self._words(words, 10, color=COLORS.text_muted, wraplength=room)
        self.where.pack(fill="x", pady=(6, 14))
        self.warning = tk.Label(words, bg=COLORS.warning_soft, fg=COLORS.warning, font=(FONT["family"], 9, "bold"), wraplength=room - 24, justify="left", anchor="w", padx=12, pady=10)
        self.warning.pack(fill="x")

    def show(self, name: str) -> None:
        for key, step in self.steps.items():
            if key != name:
                step.grid_remove()
        self.steps[name].grid()
        if name == "sheets":
            self.paper = ""
        for child in self.foot.winfo_children():
            child.destroy()
        if name == "sheets":
            ttk.Button(self.foot, text="Bandejas...", style="Ghost.TButton", command=self.open_trays).pack(side="left")
            ttk.Button(self.foot, text="Cancelar", style="Ghost.TButton", command=self.destroy).pack(side="right")
            self.focus_set()
        else:
            self.go = ttk.Button(self.foot, text=f"Imprimir em {self.paper}", style="Primary.TButton", command=self._send)
            self.go.pack(side="right")
            ttk.Button(self.foot, text="Voltar", style="Ghost.TButton", command=lambda: self.show("sheets")).pack(side="right", padx=8)

    # ---- A escolha -----------------------------------------------------------
    def choose(self, paper: str) -> None:
        if isinstance(self.found.get(paper), printing.PaperSetupNeeded):
            self.open_trays(str(self.found[paper]))
            return
        self.paper = paper
        for child in self.chosen_place.winfo_children():
            child.destroy()
        Sheet(self.chosen_place, paper, self.scale * .9).pack()
        self.show("confirm")
        self._paint_confirm()

    def _paint_confirm(self) -> None:
        if not self.paper:
            return
        found = self.found.get(self.paper)
        ready = isinstance(found, printing.PrinterChoice)
        self.question.configure(text=f"Imprimir em {self.paper}?")
        if ready:
            tray = found.tray or USUAL[self.paper]
            self.where.configure(text=f"{found.printer}\n{tray}")
            self.warning.configure(text=f"Confira se a folha {self.paper} está na bandeja certa.")
        elif found is None:
            self.where.configure(text="Procurando a impressora...")
            self.warning.configure(text=f"Confira se a folha {self.paper} está na bandeja.")
        else:
            self.where.configure(text="")
            self.warning.configure(text=explain("Cartazes", found))
        self.go.state(["!disabled"] if ready else ["disabled"])

    def _send(self) -> None:
        found = self.found.get(self.paper)
        if isinstance(found, printing.PrinterChoice):
            self.destroy()  # a janela some antes: um segundo clique não imprime em dobro
            self.send(found)

    # ---- A impressora --------------------------------------------------------
    def look_up(self) -> None:
        """Pergunta ao Windows fora da janela: impressora de rede pode demorar para responder."""
        folder = self.data_dir
        self.found = {}

        def work() -> dict[str, printing.PrinterChoice | Exception]:
            result: dict[str, printing.PrinterChoice | Exception] = {}
            for paper in SHEETS:
                try:
                    result[paper] = printing.for_paper(folder, paper)
                except Exception as error:  # noqa: BLE001 - o motivo aparece na folha, sem derrubar a janela
                    result[paper] = error
            return result

        run_background(self, work, self._found, lambda error: self._found(dict.fromkeys(SHEETS, error)), name="sr-papel")

    def _found(self, found: dict[str, printing.PrinterChoice | Exception]) -> None:
        self.found = found
        for paper, caption in self.captions.items():
            result = found[paper]
            if isinstance(result, printing.PrinterChoice):
                caption.configure(text=result.tray or USUAL[paper], fg=COLORS.text_muted)
            else:
                caption.configure(text="Escolher a bandeja" if isinstance(result, printing.PaperSetupNeeded) else "Impressora não encontrada", fg=COLORS.warning)
        self._paint_confirm()
        if self.paper and isinstance(found[self.paper], printing.PaperSetupNeeded):
            message = str(found[self.paper])
            self.show("sheets")
            self.open_trays(message)

    def open_trays(self, message: str = "") -> None:
        from srstudio.app.trays_view import TraysWindow

        window = TraysWindow(self, self.data_dir, message=message, on_saved=self.look_up, area=self.area)
        window.bind("<Destroy>", lambda event: self._trays_closed() if event.widget is window else None, add="+")

    def _trays_closed(self) -> None:
        try:
            if self.winfo_exists():
                self.grab_set()
                self.focus_set()
        except tk.TclError:
            return  # as duas estão fechando juntas


__all__ = ["SHEETS", "PrintWindow", "Sheet", "band", "center", "sheet_image", "take_over", "zoom_of"]
