"""Gerenciamento de contas móveis na loja configurada no SR Studio."""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

from srstudio.mobile.cloud import CloudSync, RelayConnection


class MobileUsersWindow(tk.Toplevel):
    def __init__(self, parent, cloud: CloudSync) -> None:
        super().__init__(parent)
        self.cloud = cloud
        self.title("SR Studio · Usuários do Mobile")
        self.geometry("680x520")
        self.minsize(570, 450)
        self.busy = False

        frame = ttk.Frame(self, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Usuários do Mobile", font=("Segoe UI", 18, "bold")).pack(anchor="w")
        ttk.Label(frame, text="Contas desta loja para acessar o aplicativo Android.").pack(anchor="w", pady=(3, 16))
        self.tree = ttk.Treeview(frame, columns=("username", "name", "role", "active"), show="headings", height=7)
        for column, title, width in (("username", "Usuário", 140), ("name", "Nome", 190),
                                     ("role", "Perfil", 130), ("active", "Acesso", 90)):
            self.tree.heading(column, text=title)
            self.tree.column(column, width=width, minwidth=80)
        self.tree.pack(fill="both", expand=True)

        form = ttk.Frame(frame)
        form.pack(fill="x", pady=(16, 0))
        self.username = tk.StringVar()
        self.display_name = tk.StringVar()
        self.password = tk.StringVar()
        self.role = tk.StringVar(value="operator")
        for column, label, variable in ((0, "Usuário", self.username), (1, "Nome", self.display_name),
                                         (2, "PIN (4+ dígitos)", self.password)):
            ttk.Label(form, text=label).grid(row=0, column=column, sticky="w", padx=(0, 10))
            ttk.Entry(form, textvariable=variable, show="•" if column == 2 else "").grid(
                row=1, column=column, sticky="ew", padx=(0, 10), pady=(4, 0),
            )
            form.columnconfigure(column, weight=1)
        ttk.Label(form, text="Perfil").grid(row=2, column=0, sticky="w", pady=(12, 0))
        ttk.Combobox(form, textvariable=self.role, values=("operator", "manager"), state="readonly").grid(
            row=3, column=0, sticky="ew", pady=(4, 0),
        )
        self.status = tk.StringVar(value="Conecte o PC à fila HTTPS para gerenciar as contas.")
        ttk.Label(frame, textvariable=self.status).pack(anchor="w", pady=(12, 8))
        actions = ttk.Frame(frame)
        actions.pack(fill="x")
        self.create = ttk.Button(actions, text="Criar ou redefinir senha", command=self._save_user, style="Primary.TButton")
        self.create.pack(side="left")
        self.disable = ttk.Button(actions, text="Desativar selecionado", command=self._disable_user)
        self.disable.pack(side="left", padx=8)
        self.reload = ttk.Button(actions, text="Atualizar", command=self.refresh)
        self.reload.pack(side="right")
        self.refresh()

    def _call(self, method: str, path: str, data: dict, done) -> None:
        if self.busy:
            return
        code = self.cloud.settings.get("connection", "")
        instance = self.cloud.settings.get("instance", "")
        if not code or not instance:
            self.status.set("Configure a conexão HTTPS do PC em Solicitações Android.")
            return
        self.busy = True
        self.status.set("Comunicando com a loja…")
        for button in (self.create, self.disable, self.reload):
            button.configure(state="disabled")

        def worker() -> None:
            try:
                result = RelayConnection.parse(code).call(method, path, data, instance)
                error = ""
            except (OSError, ValueError) as exc:
                result, error = None, str(exc)
            self.after(0, lambda: self._finish(result, error, done))

        threading.Thread(target=worker, name="sr-mobile-users", daemon=True).start()

    def _finish(self, result, error: str, done) -> None:
        self.busy = False
        for button in (self.create, self.disable, self.reload):
            button.configure(state="normal")
        if error:
            self.status.set(error)
        else:
            done(result)

    def refresh(self) -> None:
        def show(result) -> None:
            self.tree.delete(*self.tree.get_children())
            for user in result.get("users", []):
                self.tree.insert("", "end", iid=user["username"], values=(
                    user["username"], user["display_name"],
                    "Gestor" if user["role"] == "manager" else "Operador",
                    "Ativo" if user["active"] else "Desativado",
                ))
            self.status.set(f"{len(result.get('users', []))} usuário(s) cadastrado(s).")
        self._call("GET", "users", {}, show)

    def _save_user(self) -> None:
        username = self.username.get().strip().lower()
        display = self.display_name.get().strip()
        password = self.password.get()
        if len(username) < 3 or not display or not password.isascii() or not password.isdecimal() or not 4 <= len(password) <= 72:
            self.status.set("Informe usuário, nome e PIN numérico de 4 a 72 dígitos.")
            return
        data = {"username": username, "display_name": display, "password": password, "role": self.role.get()}
        self.password.set("")
        self._call("POST", "users", data, lambda _result: self.refresh())

    def _disable_user(self) -> None:
        selected = self.tree.selection()
        if selected and messagebox.askyesno("Desativar acesso", f"Desativar {selected[0]}?", parent=self):
            self._call("POST", "users/disable", {"username": selected[0]}, lambda _result: self.refresh())
