"""Entrar nas Ferramentas SR para ler preço e custo do CISS (Beta 1.53). A senha é usada uma vez e não é guardada."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import ttk
from typing import Any

from srstudio.app.background import run_background
from srstudio.app.design import COLORS, FONT
from srstudio.diagnostics.error_log import explain
from srstudio.products.ciss import CissLink, NeedLogin


class CissLoginWindow(tk.Toplevel):
    """``done()`` roda depois de entrar; ``cancelled()``, se a pessoa desistir."""

    window_title = "SR Studio · Entrar no CISS"
    heading = "Entrar nas Ferramentas SR"
    about = "Use o mesmo usuário e senha do site. Vale até as 4h da manhã. O SR Studio não guarda a senha e só consulta: não muda nada no CISS."
    fields = (("address", "Endereço do site (só na primeira vez)", ""), ("user", "Usuário", ""), ("password", "Senha", "•"))

    def __init__(self, parent, link: CissLink, done: Callable[[], None], cancelled: Callable[[], None] | None = None) -> None:
        super().__init__(parent)
        self.link, self.done, self.cancelled = link, done, cancelled
        self.busy = False
        self._root()._sr_ciss_login = self  # a tarefa que entra não pode ser a última a soltar a janela: o Tk é da thread principal
        self.title(self.window_title)
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.configure(bg=COLORS.surface)
        body = tk.Frame(self, bg=COLORS.surface, padx=30, pady=24)
        body.pack()
        tk.Label(body, text=self.heading, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 17, "bold")).pack(anchor="w")
        tk.Label(body, text=self.about, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], 10), wraplength=380, justify="left").pack(anchor="w", pady=(4, 12))
        self.vars = {key: tk.StringVar(self, "" if key == "password" else getattr(link, key)) for key, _text, _show in self.fields}
        self.entries: dict[str, ttk.Entry] = {}
        for key, text, show in self.fields:
            tk.Label(body, text=text, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 10, "bold")).pack(anchor="w", pady=(6, 2))
            self.entries[key] = ttk.Entry(body, textvariable=self.vars[key], show=show, width=44, font=(FONT["family"], FONT["body"]))
            self.entries[key].pack(fill="x")
            self.entries[key].bind("<Return>", lambda _event: self.enter())
        self.status = tk.Label(body, bg=COLORS.surface, fg=COLORS.danger, font=(FONT["family"], 9, "bold"), wraplength=380, justify="left")
        self.status.pack(anchor="w", pady=(10, 0))
        buttons = tk.Frame(body, bg=COLORS.surface)
        buttons.pack(fill="x", pady=(10, 0))
        self.button = ttk.Button(buttons, text="Entrar", style="Primary.TButton", command=self.enter)
        self.button.pack(side="left")
        ttk.Button(buttons, text="Cancelar", command=self.close).pack(side="left", padx=10)
        self.update_idletasks()
        top = parent.winfo_toplevel()
        self.geometry(f"+{top.winfo_rootx() + max(0, (top.winfo_width() - self.winfo_reqwidth()) // 2)}"
                      f"+{top.winfo_rooty() + max(0, (top.winfo_height() - self.winfo_reqheight()) // 3)}")
        self.bind("<Escape>", lambda _event: self.close())
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.lift()
        next((entry for key, entry in self.entries.items() if not self.vars[key].get()), self.entries["password"]).focus_set()

    def enter(self) -> None:
        if self.busy:
            return
        self._busy(True)
        values = [self.vars[key].get() for key, _text, _show in self.fields]
        self.vars["password"].set("")

        def entered(_result) -> None:
            self.destroy()
            self.done()

        def failed(error: Exception) -> None:
            self._busy(False)
            self.status.configure(text=explain("Entrar no CISS", error), fg=COLORS.danger)
            self.entries["password"].focus_set()

        run_background(self, lambda: self.link.login(*values), entered, failed, name="sr-ciss-entrar")

    def _busy(self, busy: bool) -> None:
        self.busy = busy
        self.button.state(["disabled"] if busy else ["!disabled"])
        self.status.configure(text="Entrando..." if busy else "", fg=COLORS.text_muted)

    def close(self) -> None:
        self.destroy()
        if self.cancelled:
            self.cancelled()


class ScanLoginWindow(CissLoginWindow):
    window_title = "SR Studio · Entrar na Scanntech"
    heading = "Entrar no Clube de Promoções"
    about = ("Use o usuário e a senha do site da Scanntech. A senha fica só na memória até o SR Studio fechar, e nunca é gravada. O programa só consulta: não aceita nem "
             "rejeita nenhuma promoção.")
    fields = (("user", "Usuário", ""), ("password", "Senha", "•"))


class ClubLoginWindow(CissLoginWindow):
    window_title = "SR Studio · Entrar no Clube"
    heading = "Entrar no site do Clube"
    about = "Use o e-mail e a senha do painel do aplicativo da loja. O SR Studio não guarda a senha e só lê os preços. Ele só cadastra um produto quando você manda, no Cartaz manual."
    fields = (("user", "E-mail", ""), ("password", "Senha", "•"))


def ask_ciss(widget: tk.Misc, link: CissLink, work: Callable[..., Any], done: Callable[[Any], None], failed: Callable[[Exception], None],
             cancelled: Callable[[], None], *, progress: Callable[[Any], None] | None = None, name: str, window: type[CissLoginWindow] = CissLoginWindow) -> None:
    """Faz a consulta fora da janela. Sem acesso, ou se ele venceu no meio, pede o login e recomeça sozinho."""
    def start() -> None:
        run_background(widget, work, done, problem, progress=progress, name=name)

    def login() -> None:
        window(widget, link, start, cancelled)

    def problem(error: Exception) -> None:
        login() if isinstance(error, NeedLogin) else failed(error)

    start() if link.ready() else login()


__all__ = ["CissLoginWindow", "ClubLoginWindow", "ScanLoginWindow", "ask_ciss"]
