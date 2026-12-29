"""Bandejas: de qual impressora e de qual bandeja sai cada folha, A4 e A5, em Promoções e no Cartaz manual (Beta 1.52)."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from pathlib import Path
from tkinter import ttk

from srstudio.app.background import run_background
from srstudio.app.design import COLORS, FONT
from srstudio.app.look import polish
from srstudio.app.print_window import band, center, take_over, zoom_of
from srstudio.diagnostics.error_log import explain
from srstudio.posters import printing

ANY_TRAY = "A impressora escolhe"
HINTS = {"A4": "Folha grande, da bandeja normal", "A5": "Folha pequena, da bandeja multi"}


def _label(master: tk.Misc, size: int = 9, *, bold: bool = False, color: str = COLORS.text, **options) -> tk.Label:
    return tk.Label(master, bg=master.cget("bg"), fg=color, font=(FONT["family"], size, "bold" if bold else "normal"), justify="left", anchor="w", **options)


class _Paper:
    """Uma linha da janela: o papel, a impressora, a bandeja e o ajuste do driver."""

    def __init__(self, window: TraysWindow, master: tk.Misc, paper: str) -> None:
        self.window, self.paper = window, paper
        self.raw = b""
        self.trays: list[tuple[int, str]] = []
        self.printer, self.tray, self.note = tk.StringVar(window), tk.StringVar(window), tk.StringVar(window)
        box = tk.Frame(master, bg=COLORS.surface, highlightthickness=1, highlightbackground=COLORS.border, padx=18, pady=14)
        box.pack(fill="x", pady=(0, 12))
        box.columnconfigure(1, weight=1)
        title = tk.Frame(box, bg=COLORS.surface)
        title.grid(row=0, column=0, columnspan=3, sticky="ew", pady=(0, 10))
        _label(title, 14, bold=True, text=paper).pack(side="left")
        _label(title, color=COLORS.text_muted, text=HINTS[paper]).pack(side="left", padx=(10, 0), pady=(3, 0))
        _label(box, bold=True, text="Impressora").grid(row=1, column=0, sticky="w", padx=(0, 10))
        self.printer_box = ttk.Combobox(box, textvariable=self.printer, state="readonly", width=44)
        self.printer_box.grid(row=1, column=1, columnspan=2, sticky="ew")
        _label(box, bold=True, text="Bandeja").grid(row=2, column=0, sticky="w", padx=(0, 10), pady=(8, 0))
        self.tray_box = ttk.Combobox(box, textvariable=self.tray, state="readonly")
        self.tray_box.grid(row=2, column=1, sticky="ew", pady=(8, 0))
        self.more = ttk.Button(box, text="Mais ajustes...", style="Ghost.TButton", command=self.preferences)
        self.more.grid(row=2, column=2, padx=(8, 0), pady=(8, 0))
        _label(box, color=COLORS.warning, textvariable=self.note, wraplength=round(500 * zoom_of(window))).grid(row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        for field, event in ((self.printer_box, self._other_printer), (self.tray_box, self._other_tray)):
            field.bind("<<ComboboxSelected>>", event)
            field.bind("<MouseWheel>", lambda _event: "break")

    def show(self, printer: str, raw: bytes, found: list[tuple[int, str]], note: str = "") -> None:
        self.printer.set(printer)
        self.raw, self.trays = raw, found
        chosen = dict(found).get(printing.tray_of(raw))
        self.tray_box.configure(values=[name for _code, name in found] if found else [ANY_TRAY])
        self.tray.set(chosen or (ANY_TRAY if not found else ""))
        if raw and printing.paper_of(raw) != printing.PAPERS[self.paper]:
            note = f"Atenção: nos ajustes da impressora o papel não está em {self.paper}."
        elif not note and found and not chosen:
            note = "Escolha a bandeja."
        self.note.set(note)

    def _other_printer(self, _event=None) -> None:
        self.window.read({self.paper: self.printer.get()})

    def _other_tray(self, _event=None) -> None:
        code = next((code for code, name in self.trays if name == self.tray.get()), None)
        if code is not None and self.raw:
            self.raw = printing.with_paper(self.raw, self.paper, code)
            self.note.set("")

    def preferences(self) -> None:
        """Os ajustes do próprio driver: para impressora que só aceita a bandeja por lá."""
        try:
            changed = printing.printer_preferences(int(self.window.wm_frame(), 16), printing.PrinterChoice(self.printer.get(), self.raw))
        except (printing.PrintingError, ValueError, tk.TclError) as error:
            self.note.set(explain("Bandejas", error))
            return
        if changed is not None:
            self.show(self.printer.get(), changed.devmode, self.trays)

    @property
    def ready(self) -> bool:
        return bool(self.printer.get() and self.raw and self.tray.get())


class TraysWindow(tk.Toplevel):
    def __init__(self, parent: tk.Misc, data_dir: Path, *, message: str = "", on_saved: Callable[[], None] | None = None,
                 area: str = "Promoções") -> None:
        super().__init__(parent)
        self.data_dir, self.on_saved = Path(data_dir), on_saved
        self.busy = False
        self.title("SR Studio · Bandejas da impressora")
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.configure(bg=COLORS.bg)
        wide = round(560 * zoom_of(self))
        band(self, "De onde sai cada folha", "Escolha uma vez: o SR Studio lembra nas próximas", area).pack(fill="x")
        frame = tk.Frame(self, bg=COLORS.bg, padx=20, pady=18)
        frame.pack(fill="both", expand=True)
        if message:
            tk.Label(frame, text=message, bg=COLORS.warning_soft, fg=COLORS.warning, font=(FONT["family"], 9, "bold"), wraplength=wide - 24, justify="left", anchor="w",
                     padx=12, pady=9).pack(fill="x", pady=(0, 12))
        self.papers = {paper: _Paper(self, frame, paper) for paper in printing.PAPERS}
        self.status = tk.StringVar(self)
        _label(frame, color=COLORS.text_muted, textvariable=self.status, wraplength=wide).pack(fill="x")
        row = tk.Frame(frame, bg=COLORS.bg)
        row.pack(fill="x", pady=(8, 0))
        self.save_button = ttk.Button(row, text="Guardar", style="Primary.TButton", command=self.save)
        self.save_button.pack(side="right")
        ttk.Button(row, text="Cancelar", style="Ghost.TButton", command=self.destroy).pack(side="right", padx=8)
        self.bind("<Escape>", lambda _event: self.destroy())
        center(self, parent)
        self.after(30, lambda: polish(self))
        self.read(dict.fromkeys(printing.PAPERS, ""))
        take_over(self)

    def read(self, wanted: dict[str, str]) -> None:
        """Pergunta ao Windows, fora da janela: impressora de rede pode demorar. "" = a guardada ou a principal."""
        if self.busy:
            return
        self._set_busy(True, "Conferindo a impressora...")

        def work() -> tuple[list[str], dict[str, tuple[str, bytes, list[tuple[int, str]], str]]]:
            installed, rows = printing.printers(), {}
            for paper, asked in wanted.items():
                saved = printing.load_paper(self.data_dir, paper)
                name, raw = asked, b""
                if not asked and saved.printer in installed:
                    name, raw = saved.printer, saved.devmode
                if not name:
                    main = printing.resolve(printing.load_choice(self.data_dir))
                    name, main_raw = main.printer, main.devmode
                else:
                    main_raw = b""
                found, note = printing.trays(name), ""
                if not raw:
                    if printing.offers(name, paper):
                        try:
                            raw = printing.paper_settings(name, paper, main_raw, printing.guess_tray(paper, found))
                        except printing.PrintingError as error:
                            note = str(error)
                    else:
                        note = f"Esta impressora não tem o papel {paper} na lista dela."
                rows[paper] = (name, raw, found, note)
            return installed, rows

        def done(result) -> None:
            installed, rows = result
            for paper, line in self.papers.items():
                line.printer_box.configure(values=installed)
                if paper in rows:
                    line.show(*rows[paper])
            self._set_busy(False)

        run_background(self, work, done, lambda error: self._set_busy(False, explain("Bandejas", error)), name="sr-bandejas")

    def _set_busy(self, busy: bool, text: str = "") -> None:
        self.busy = busy
        self.status.set(text)
        self.save_button.state(["disabled"] if busy else ["!disabled"])

    def save(self) -> None:
        ready = [line for line in self.papers.values() if line.ready]
        if not ready:
            self.status.set("Escolha a impressora e a bandeja.")
            return
        try:
            for line in ready:
                printing.save_paper(self.data_dir, line.paper, printing.PrinterChoice(line.printer.get(), line.raw))
        except OSError as error:
            self.status.set(explain("Bandejas", error))
            return
        if self.on_saved is not None:
            self.on_saved()
        self.destroy()


__all__ = ["ANY_TRAY", "TraysWindow"]
