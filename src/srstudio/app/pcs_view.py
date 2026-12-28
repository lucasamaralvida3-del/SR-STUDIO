"""PCs da loja: quais computadores entram com as contas, qual recebe os pedidos do celular e como ligar mais um (Beta 1.49)."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from tkinter import messagebox, simpledialog, ttk
from typing import Any

from srstudio import access
from srstudio.app.background import run_background
from srstudio.app.design import FONT
from srstudio.mobile.cloud import CloudSync, RelayConnection

STEPS = ("Para ligar outro PC: copie o código, abra o SR Studio no outro computador, cole o código em “Ligar este PC à loja” e entre com a conta "
         "de um Dono. Depois disso, todas as contas entram nele. O código funciona como uma senha: não mande em grupo.")


def store_code(cloud: CloudSync) -> str:
    """O código que liga um PC à loja. É diferente do código do celular."""
    code = cloud.settings.get("connection", "")
    if not code:
        raise ValueError("Este PC ainda não está ligado à loja.")
    return RelayConnection.parse(code).code()


class PcsWindow(tk.Toplevel):
    def __init__(self, parent: tk.Misc, cloud: CloudSync, *, when: Callable[[Any], str]) -> None:
        super().__init__(parent)
        self.cloud, self.when = cloud, when
        self.pcs: dict[str, dict[str, Any]] = {}
        self.busy = False
        self.title("SR Studio · PCs da loja")
        self.geometry("760x480")
        self.minsize(640, 420)
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="PCs da loja", font=(FONT["family"], 18, "bold")).pack(anchor="w")
        ttk.Label(frame, text="Os pedidos do celular chegam só no PC principal.").pack(anchor="w", pady=(3, 12))
        bottom = ttk.Frame(frame)
        bottom.pack(side="bottom", fill="x")
        self.status = tk.StringVar()
        ttk.Label(bottom, textvariable=self.status, wraplength=700, justify="left").pack(anchor="w", pady=(8, 0))
        ttk.Separator(bottom).pack(fill="x", pady=(12, 10))
        self.copy = ttk.Button(bottom, text="Copiar código", style="Primary.TButton", command=self.copy_code)
        self.copy.pack(side="right", padx=(14, 0))
        ttk.Label(bottom, text=STEPS, wraplength=540, justify="left").pack(side="left", fill="x", expand=True)
        row = ttk.Frame(frame)
        row.pack(side="bottom", fill="x", pady=(10, 0))
        self.main = ttk.Button(row, text="Tornar principal", command=self.make_main)
        self.main.pack(side="left")
        self.remove = ttk.Button(row, text="Remover", command=self.take_out)
        self.remove.pack(side="left", padx=8)
        self.reload = ttk.Button(row, text="Atualizar", command=self.refresh)
        self.reload.pack(side="right")
        self.tree = ttk.Treeview(frame, columns=("name", "kind", "by", "seen"), show="headings", height=5, selectmode="browse")
        for column, title, width in (("name", "Computador", 240), ("kind", "Situação", 130), ("by", "Autorizado por", 150), ("seen", "Última entrada", 120)):
            self.tree.heading(column, text=title, anchor="w")
            self.tree.column(column, width=width, minwidth=80)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._paint())
        self._paint()
        self.refresh()

    # ---- Conversa com a loja -------------------------------------------------
    def _call(self, method: str, path: str, data: dict, done: Callable[[dict], None]) -> None:
        if self.busy:
            return
        self.busy = True
        self._paint()
        self.status.set("Comunicando com a loja…")

        def ask() -> dict:
            relay = RelayConnection.parse(store_code(self.cloud))
            return relay.call(method, path, data, self.cloud.settings.get("instance", ""), explain=True)

        def finished(result: dict) -> None:
            self.busy = False
            self.status.set("")
            done(result)
            self._paint()

        def failed(error: Exception) -> None:
            self.busy = False
            self.status.set(str(error) or "Não foi possível falar com a loja.")
            self._paint()
        run_background(self, ask, finished, failed, name="sr-pcs")

    def refresh(self, message: str = "") -> None:
        def show(result: dict) -> None:
            found = result.get("pcs")
            self.pcs = {str(pc["instance"]): pc for pc in found or []}
            self.tree.delete(*self.tree.get_children())
            for key, pc in self.pcs.items():
                self.tree.insert("", "end", iid=key, values=(self.name_of(pc), "Principal" if pc.get("main") else "Autorizado", pc.get("added_by") or "", self.when(pc.get("seen_at"))))
            self.status.set(message if found is not None else "O servidor da loja ainda aceita um PC só.")
        self._call("GET", "users", {}, show)

    @staticmethod
    def name_of(pc: dict[str, Any]) -> str:
        return (pc.get("name") or ("PC principal" if pc.get("main") else "Sem nome")) + (" (este PC)" if pc.get("mine") else "")

    def chosen(self) -> dict[str, Any] | None:
        found = self.tree.selection()
        return self.pcs.get(found[0]) if found else None

    def _paint(self) -> None:
        pc = self.chosen()
        for button in (self.main, self.remove):
            button.configure(state="normal" if pc and not pc.get("main") and not self.busy else "disabled")
        self.reload.configure(state="disabled" if self.busy else "normal")

    # ---- Ações -----------------------------------------------------------------
    def copy_code(self) -> None:
        try:
            code = store_code(self.cloud)
        except ValueError as error:
            self.status.set(str(error))
            return
        self.clipboard_clear()
        self.clipboard_append(code)
        self.status.set("Código copiado. Cole no outro PC, em “Ligar este PC à loja”.")

    def _change(self, path: str, title: str, question: str, message: str) -> None:
        pc, person = self.chosen(), access.current()
        if pc is None or self.busy:
            return
        name = self.name_of(pc)
        pin = simpledialog.askstring(title, question.format(name=name) + "\n\nDigite a sua senha para confirmar:", show="•", parent=self)
        if pin:
            self._call("POST", path, {"instance": pc["instance"], "username": person.username if person else "", "password": pin},
                       lambda _result: self.after_idle(lambda: self.refresh(message.format(name=name))))

    def make_main(self) -> None:
        self._change("pcs/main", "Tornar principal", "Os pedidos do celular passam a chegar em {name}.\nOs celulares continuam conectados.",
                     "{name} agora é o PC principal.")

    def take_out(self) -> None:
        self._change("pcs/remove", "Remover PC", "Ninguém mais entra em {name} até um Dono autorizar de novo.", "{name} foi removido.")


__all__ = ["PcsWindow", "store_code"]
