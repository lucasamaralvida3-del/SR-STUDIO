"""Contas da loja, entrada neste PC e o registro de quem fez o quê."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import datetime
from tkinter import messagebox, ttk
from typing import Any

from srstudio import access
from srstudio.app.background import run_background
from srstudio.app.design import COLORS, FONT
from srstudio.mobile.cloud import CloudSync, RelayConnection

NOT_CONNECTED = "Configure a conexão HTTPS do PC em Solicitações Android."


def _relay(cloud: CloudSync) -> tuple[RelayConnection, str]:
    code, instance = cloud.settings.get("connection", ""), cloud.settings.get("instance", "")
    if not code or not instance:
        raise ValueError(NOT_CONNECTED)
    return RelayConnection.parse(code), instance


def _actor() -> str:
    person = access.current()
    return person.username if person else ""


def _center(window: tk.Toplevel, parent: tk.Misc) -> None:
    window.update_idletasks()
    x = parent.winfo_rootx() + max(0, (parent.winfo_width() - window.winfo_reqwidth()) // 2)
    y = parent.winfo_rooty() + max(0, (parent.winfo_height() - window.winfo_reqheight()) // 3)
    window.geometry(f"+{x}+{y}")


class SignIn(tk.Toplevel):
    """Usuário e PIN. ``done(pessoa)`` é chamado quando entra; fechar a janela chama ``closed``."""

    def __init__(self, parent, cloud: CloudSync, door: access.Door, done: Callable[[access.Person], None], *, closed: Callable[[], None] | None = None,
                 title: str = "Quem está usando?", text: str = "Entre com a mesma conta do aplicativo.") -> None:
        super().__init__(parent)
        self.cloud, self.door, self.done, self.closed = cloud, door, done, closed
        self.title("SR Studio")
        self.transient(parent)
        self.resizable(False, False)
        self.configure(bg=COLORS.surface)
        self.protocol("WM_DELETE_WINDOW", self._close)
        body = tk.Frame(self, bg=COLORS.surface, padx=30, pady=24)
        body.pack()
        tk.Label(body, text=title, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 17, "bold")).pack(anchor="w")
        tk.Label(body, text=text, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], 10), wraplength=320, justify="left").pack(anchor="w", pady=(3, 16))
        self.username, self.pin, self.status = tk.StringVar(value=door.last), tk.StringVar(), tk.StringVar()
        for label, variable, show in (("Usuário", self.username, ""), ("PIN", self.pin, "•")):
            tk.Label(body, text=label, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], 9, "bold")).pack(anchor="w")
            entry = ttk.Entry(body, textvariable=variable, show=show, width=40)
            entry.pack(fill="x", pady=(4, 12))
            entry.bind("<Return>", lambda _event: self._enter())
            if show:
                self.pin_entry = entry
            else:
                self.user_entry = entry
        tk.Label(body, textvariable=self.status, bg=COLORS.surface, fg=COLORS.danger, font=(FONT["family"], 9), wraplength=320, justify="left").pack(anchor="w")
        self.button = ttk.Button(body, text="Entrar", style="Primary.TButton", command=self._enter)
        self.button.pack(fill="x", pady=(10, 0))
        _center(self, parent)
        (self.pin_entry if door.last else self.user_entry).focus_set()

    def _close(self) -> None:
        self.destroy()
        if self.closed is not None:
            self.closed()

    def _enter(self) -> None:
        if str(self.button.cget("state")) == "disabled":
            return
        username, pin = self.username.get(), self.pin.get()
        self.button.configure(state="disabled")
        self.status.set("")

        def ask(data: dict[str, Any]) -> dict[str, Any]:
            relay, instance = _relay(self.cloud)
            return relay.call("POST", "login", data, instance, explain=True)

        def failed(error: Exception) -> None:
            self.button.configure(state="normal")
            self.pin.set("")
            self.status.set(str(error) or "Não foi possível entrar.")
            self.pin_entry.focus_set()

        def entered(person: access.Person) -> None:
            self.destroy()
            self.done(person)
        run_background(self, lambda: self.door.enter(username, pin, ask), entered, failed, name="sr-sign-in")


class UsersWindow(tk.Toplevel):
    """Contas da loja: nível, exceções por pessoa, PIN e os dois ajustes de segurança."""

    def __init__(self, parent, cloud: CloudSync, door: access.Door, *, on_door: Callable[[], None] | None = None) -> None:
        super().__init__(parent)
        self.cloud, self.door, self.on_door = cloud, door, on_door
        self.users: dict[str, dict[str, Any]] = {}
        self.busy = False
        self.title("SR Studio · Contas e acesso")
        self.geometry("940x640")
        self.minsize(860, 600)
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Contas e acesso", font=(FONT["family"], 18, "bold")).pack(anchor="w")
        ttk.Label(frame, text="A mesma conta vale para o aplicativo e, se você quiser, para entrar neste PC.").pack(anchor="w", pady=(3, 12))
        area = ttk.Frame(frame)
        area.pack(fill="both", expand=True)
        area.columnconfigure(0, weight=3)
        area.columnconfigure(1, weight=2)
        area.rowconfigure(0, weight=1)

        left = ttk.Frame(area)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 18))
        self.tree = ttk.Treeview(left, columns=("name", "username", "role", "active", "seen"), show="headings")
        for column, title, width in (("name", "Nome", 130), ("username", "Usuário", 100), ("role", "Nível", 90), ("active", "Acesso", 80), ("seen", "Última entrada", 110)):
            self.tree.heading(column, text=title, anchor="w")
            self.tree.column(column, width=width, minwidth=70)
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<<TreeviewSelect>>", lambda _event: self._show())
        row = ttk.Frame(left)
        row.pack(fill="x", pady=(10, 0))
        self.disable = ttk.Button(row, text="Desativar conta", command=self._disable_user)
        self.disable.pack(side="left")
        ttk.Button(row, text="Ver o registro", command=lambda: LogWindow(self, self.cloud)).pack(side="left", padx=8)
        self.reload = ttk.Button(row, text="Atualizar", command=self.refresh)
        self.reload.pack(side="right")

        form = ttk.Frame(area)
        form.grid(row=0, column=1, sticky="nsew")
        self.heading = tk.StringVar(value="Conta nova")
        ttk.Label(form, textvariable=self.heading, font=(FONT["family"], 13, "bold")).pack(anchor="w", pady=(0, 8))
        self.display_name, self.username, self.pin = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.entries = {}
        for key, label, variable in (("name", "Nome", self.display_name), ("username", "Usuário (sem espaço)", self.username), ("pin", "PIN de 4 números ou mais", self.pin)):
            ttk.Label(form, text=label).pack(anchor="w")
            self.entries[key] = ttk.Entry(form, textvariable=variable, show="•" if key == "pin" else "")
            self.entries[key].pack(fill="x", pady=(3, 8))
        ttk.Label(form, text="Nível").pack(anchor="w")
        self.level = tk.StringVar(value=access.LEVELS["operator"][0])
        box = ttk.Combobox(form, textvariable=self.level, values=[label for label, _text in access.LEVELS.values()], state="readonly")
        box.pack(fill="x", pady=(3, 2))
        box.bind("<<ComboboxSelected>>", lambda _event: self._level_changed())
        self.level_text = tk.StringVar()
        ttk.Label(form, textvariable=self.level_text, wraplength=310, justify="left").pack(anchor="w", pady=(0, 8))
        ttk.Label(form, text="O que esta pessoa pode", font=(FONT["family"], 10, "bold")).pack(anchor="w")
        self.checks = {key: tk.BooleanVar() for key in access.PERMISSIONS}
        boxes = ttk.Frame(form)
        boxes.pack(fill="x")
        for number, (key, label) in enumerate(access.PERMISSIONS.items()):  # duas colunas: cabe em tela de notebook
            ttk.Checkbutton(boxes, text=label, variable=self.checks[key]).grid(row=number // 2, column=number % 2, sticky="w", padx=(0, 12), pady=1)
        buttons = ttk.Frame(form)
        buttons.pack(fill="x", pady=(10, 0))
        self.save = ttk.Button(buttons, text="Criar conta", command=self._save_user, style="Primary.TButton")
        self.save.pack(side="left")
        ttk.Button(buttons, text="Conta nova", command=self._new).pack(side="left", padx=8)

        ttk.Separator(frame).pack(fill="x", pady=(14, 10))
        self.require_account = tk.BooleanVar()
        self.app_switch = ttk.Checkbutton(frame, text="O aplicativo só aceita quem tem conta (bloqueia versões antigas, sem entrada)", variable=self.require_account, command=self._change_app)
        self.app_switch.pack(anchor="w")
        self.ask_here = tk.BooleanVar(value=door.asks)
        self.pc_switch = ttk.Checkbutton(frame, text="Pedir usuário e PIN ao abrir o SR Studio neste PC", variable=self.ask_here, command=self._change_door)
        self.pc_switch.pack(anchor="w", pady=(4, 0))
        self.status = tk.StringVar(value="")
        ttk.Label(frame, textvariable=self.status, wraplength=880, justify="left").pack(anchor="w", pady=(10, 0))
        self._level_changed()
        self._fit()
        self.refresh()

    def _fit(self) -> None:
        """Do tamanho do que tem dentro, sem passar da tela."""
        self.update_idletasks()
        height = min(max(640, self.winfo_reqheight()), self.winfo_screenheight() - 80)
        self.geometry(f"940x{height}")
        self.minsize(860, min(height, 600))

    # ---- Conversa com a loja -------------------------------------------------------
    def _call(self, method: str, path: str, data: dict, done) -> None:
        if self.busy:
            return
        self._hold(True)
        self.status.set("Comunicando com a loja…")

        def ask():
            relay, instance = _relay(self.cloud)
            return relay.call(method, path, data, instance, explain=True)

        def finished(result) -> None:
            self._hold(False)
            self.status.set("")
            done(result)

        def failed(error: Exception) -> None:
            self._hold(False)
            self.status.set(str(error) or "Não foi possível falar com a loja.")
            self.require_account.set(bool(self.__dict__.get("_require", False)))
        run_background(self, ask, finished, failed, name="sr-mobile-users")

    def _hold(self, busy: bool) -> None:
        self.busy = busy
        for button in (self.save, self.disable, self.reload, self.app_switch, self.pc_switch):
            button.configure(state="disabled" if busy else "normal")

    def refresh(self, *, message: str = "") -> None:
        def show(result) -> None:
            self.users = {str(user["username"]): user for user in result.get("users", [])}
            self._require = bool(result.get("require_account"))
            self.require_account.set(self._require)
            chosen = self.tree.selection()
            self.tree.delete(*self.tree.get_children())
            for name, user in self.users.items():
                role = str(user.get("role") or "")
                level = access.LEVELS.get(role, (role, ""))[0] + (" *" if user.get("grants") else "")
                self.tree.insert("", "end", iid=name, values=(user["display_name"], name, level, "Ativo" if user["active"] else "Desativado", _when(user.get("last_login"))))
            if chosen and chosen[0] in self.users:
                self.tree.selection_set(chosen[0])
            count = len(self.users)
            self.status.set(message or (f"{count} conta{'s' if count != 1 else ''}. O asterisco marca quem tem permissões diferentes do nível." if count else "Crie a primeira conta. Comece pelo Dono."))
            if not count:
                self.level.set(access.LEVELS["owner"][0])
                self._level_changed()
        self._call("GET", "users", {}, show)

    # ---- Formulário -------------------------------------------------------------------
    def _role(self) -> str:
        return next(key for key, (label, _text) in access.LEVELS.items() if label == self.level.get())

    def _level_changed(self) -> None:
        role = self._role()
        self.level_text.set(access.LEVELS[role][1] + ".")
        for key, value in access.permissions_of(role).items():
            self.checks[key].set(value)

    def _new(self) -> None:
        self.tree.selection_remove(*self.tree.selection())
        for variable in (self.display_name, self.username, self.pin):
            variable.set("")
        self.entries["username"].configure(state="normal")
        self.level.set(access.LEVELS["operator"][0])
        self._level_changed()
        self.heading.set("Conta nova")
        self.save.configure(text="Criar conta")
        self.entries["name"].focus_set()

    def _show(self) -> None:
        chosen = self.tree.selection()
        user = self.users.get(chosen[0]) if chosen else None
        if user is None:
            return
        self.heading.set(f"Conta de {user['display_name']}")
        self.display_name.set(user["display_name"])
        self.username.set(chosen[0])
        self.entries["username"].configure(state="disabled")
        self.pin.set("")
        role = user["role"] if user.get("role") in access.LEVELS else "operator"
        self.level.set(access.LEVELS[role][0])
        self._level_changed()
        for key, value in access.permissions_of(role, user.get("grants")).items():
            self.checks[key].set(value)
        self.save.configure(text="Salvar mudanças" if user["active"] else "Reativar e salvar")

    def _save_user(self) -> None:
        username, display, pin = self.username.get().strip().lower(), " ".join(self.display_name.get().split()), self.pin.get()
        known = self.users.get(username)
        if len(username) < 3 or not display:
            self.status.set("Informe o nome e um usuário com pelo menos 3 letras.")
            return
        if (pin or known is None) and not (pin.isascii() and pin.isdecimal() and 4 <= len(pin) <= 72):
            self.status.set("O PIN precisa ter pelo menos 4 números.")
            return
        role = self._role()
        usual = access.permissions_of(role)
        grants = {key: bool(variable.get()) for key, variable in self.checks.items() if bool(variable.get()) != usual[key]}
        data = {"username": username, "display_name": display, "role": role, "grants": grants, "actor": _actor()}
        if pin:
            data["password"] = pin
        self.pin.set("")

        def saved(_result) -> None:
            if pin or role != (known or {}).get("role"):
                self.door.forget(username)
            self.refresh(message=f"{display}: {access.LEVELS[role][0]}. " + ("Já pode entrar com o PIN." if pin else "A mudança já vale no aplicativo."))
            self._new()
        self._call("POST", "users", data, saved)

    def _disable_user(self) -> None:
        chosen = self.tree.selection()
        if not chosen:
            self.status.set("Escolha uma conta na lista.")
            return
        name = self.users[chosen[0]]["display_name"]
        if messagebox.askyesno("Desativar conta", f"{name} sai do aplicativo na hora e não entra mais. Dá para reativar depois.\n\nDesativar?", parent=self):
            def gone(_result) -> None:
                self.door.forget(chosen[0])
                self.refresh(message=f"A conta de {name} foi desativada.")
            self._call("POST", "users/disable", {"username": chosen[0], "actor": _actor()}, gone)

    # ---- Ajustes -------------------------------------------------------------------------
    def _change_app(self) -> None:
        wanted = bool(self.require_account.get())

        def saved(_result) -> None:
            self._require = wanted
            self.status.set("Só entra no aplicativo quem tem conta." if wanted else "Aplicativos antigos voltam a funcionar sem conta.")
        self._call("POST", "settings", {"require_account": wanted, "actor": _actor()}, saved)

    def _change_door(self) -> None:
        wanted = bool(self.ask_here.get())
        self.ask_here.set(not wanted)  # só muda de verdade depois de confirmar

        def confirmed(person: access.Person) -> None:
            if not person.permissions.get("users"):
                self.status.set("Só quem cuida das contas pode mudar isso. Entre com uma conta de Dono.")
                return
            self.door.set_asks(wanted)
            self.ask_here.set(wanted)
            access.use(person if wanted else None)
            self.status.set("Na próxima vez que abrir, o SR Studio vai pedir usuário e PIN." if wanted else "Este PC não pede mais usuário.")
            access.note("settings", "Este PC passou a pedir usuário" if wanted else "Este PC deixou de pedir usuário")
            if self.on_door is not None:
                self.on_door()
        # Confirma com o PIN de um Dono: ninguém fica trancado do lado de fora.
        SignIn(self, self.cloud, self.door, confirmed, title="Confirme com o seu PIN", text="Use uma conta de Dono. Assim você tem certeza de que consegue entrar depois.")


def _when(value: object) -> str:
    try:
        moment = datetime.fromisoformat(str(value).replace("Z", "+00:00")).astimezone()
    except ValueError:
        return "Nunca entrou" if not value else str(value)
    return moment.strftime("%d/%m %H:%M")


class LogWindow(tk.Toplevel):
    """Quem fez o quê, do mais novo para o mais antigo."""

    def __init__(self, parent, cloud: CloudSync) -> None:
        super().__init__(parent)
        self.cloud, self.rows, self.busy = cloud, [], False
        self.title("SR Studio · Registro")
        self.geometry("820x560")
        self.minsize(640, 400)
        frame = ttk.Frame(self, padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Registro", font=(FONT["family"], 18, "bold")).pack(anchor="w")
        ttk.Label(frame, text="O que foi feito no aplicativo e neste PC nos últimos seis meses.").pack(anchor="w", pady=(3, 12))
        bar = ttk.Frame(frame)
        bar.pack(fill="x", pady=(0, 8))
        ttk.Label(bar, text="Mostrar").pack(side="left")
        self.filter = tk.StringVar(value="Tudo")
        box = ttk.Combobox(bar, textvariable=self.filter, values=["Tudo", *sorted(set(access.ACTIONS.values()))], state="readonly", width=28)
        box.pack(side="left", padx=8)
        box.bind("<<ComboboxSelected>>", lambda _event: self._paint())
        ttk.Button(bar, text="Atualizar", command=lambda: self.load(fresh=True)).pack(side="right")
        self.more = ttk.Button(bar, text="Mais antigos", command=self.load)
        self.more.pack(side="right", padx=8)
        table = ttk.Frame(frame)
        table.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(table, columns=("at", "who", "action", "detail", "source"), show="headings")
        for column, title, width, stretch in (("at", "Quando", 100, False), ("who", "Quem", 130, False), ("action", "O quê", 150, False), ("detail", "Detalhe", 300, True), ("source", "Onde", 60, False)):
            self.tree.heading(column, text=title, anchor="w")
            self.tree.column(column, width=width, minwidth=50, stretch=stretch)
        scroll = ttk.Scrollbar(table, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        self.status = tk.StringVar(value="Buscando…")
        ttk.Label(frame, textvariable=self.status).pack(anchor="w", pady=(8, 0))
        self.load(fresh=True)

    def load(self, *, fresh: bool = False) -> None:
        if self.busy:
            return
        self.busy = True
        before = {} if fresh or not self.rows else {"before": self.rows[-1]["id"]}

        def ask():
            relay, instance = _relay(self.cloud)
            if fresh:  # o que este PC ainda não mandou entra antes
                access.send_notes(lambda rows: relay.call("POST", "log", {"events": rows}, instance))
            return relay.call("POST", "log/list", before, instance, explain=True)

        def show(result) -> None:
            self.busy = False
            found = list(result.get("log") or [])
            self.rows = found if fresh else [*self.rows, *found]
            self.more.configure(state="normal" if len(found) == 100 else "disabled")
            self._paint()

        def failed(error: Exception) -> None:
            self.busy = False
            self.status.set(str(error) or "Não foi possível buscar o registro.")
        run_background(self, ask, show, failed, name="sr-log")

    def _paint(self) -> None:
        wanted = self.filter.get()
        self.tree.delete(*self.tree.get_children())
        shown = 0
        for row in self.rows:
            action = access.ACTIONS.get(str(row.get("action")), str(row.get("action")))
            if wanted not in ("Tudo", action):
                continue
            shown += 1
            self.tree.insert("", "end", iid=str(row["id"]), values=(_when(row.get("at")), row.get("display_name") or "Este PC", action, row.get("detail") or "", "PC" if row.get("source") == "pc" else "App"))
        self.status.set(f"{shown} de {len(self.rows)} anotações carregadas." if self.rows else "Nada anotado ainda.")


__all__ = ["LogWindow", "SignIn", "UsersWindow"]
