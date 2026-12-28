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
from srstudio.app.pcs_view import PcsWindow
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


class PinWindow(tk.Toplevel):
    """Trocar a própria senha. No primeiro uso começa pela pergunta; pelo menu do perfil, vai direto aos campos."""

    WIDTH = 400

    def __init__(self, parent, door: access.Door, person: access.Person, ask: Callable[[dict[str, Any]], object], *, typed: str = "",
                 done: Callable[[str], None] | None = None) -> None:
        super().__init__(parent)
        self.door, self.person, self.ask, self.typed, self.done = door, person, ask, typed, done
        self.owner, self.busy = parent, False
        self.title("SR Studio · Sua senha")
        self.transient(parent)
        self.resizable(False, False)
        self.configure(bg=COLORS.surface)
        self.body = tk.Frame(self, bg=COLORS.surface, padx=34, pady=28)
        self.body.pack()
        self.current, self.new, self.again, self.status = (tk.StringVar() for _ in range(4))
        self.bind("<Escape>", lambda _event: self.destroy())
        if typed:
            self._question()
        else:
            self._form()
        try:
            self.grab_set()
        except tk.TclError:  # a janela ainda não apareceu: continua por cima, sem travar o resto
            pass
        self.lift()

    def _clear(self) -> None:
        for child in self.body.winfo_children():
            child.destroy()

    def _text(self, text: str, *, size: int = 10, color: str = "", weight: str = "normal", pady=(0, 0)) -> tk.Label:
        label = tk.Label(self.body, text=text, bg=COLORS.surface, fg=color or COLORS.text, font=(FONT["family"], size, weight), wraplength=self.WIDTH, justify="left", anchor="w")
        label.pack(fill="x", pady=pady)
        return label

    def _question(self) -> None:
        self._clear()
        self._text(f"Olá, {self.person.display_name}!", size=18, weight="bold")
        self._text("É a sua primeira vez aqui, e a senha que você usou foi criada por quem cuida das contas. Quer trocar por uma só sua?",
                   size=11, pady=(8, 20))
        row = tk.Frame(self.body, bg=COLORS.surface)
        row.pack(fill="x")
        self.yes = ttk.Button(row, text="Trocar minha senha", style="Primary.TButton", command=self._form)
        self.yes.pack(side="left")
        self.no = ttk.Button(row, text="Agora não", command=self._keep)
        self.no.pack(side="left", padx=10)
        self._text("Dá para trocar depois: clique no seu nome, no canto de cima.", size=9, color=COLORS.text_muted, pady=(18, 0))
        _center(self, self.owner)
        self.yes.focus_set()

    def _form(self) -> None:
        self._clear()
        self._text("Trocar minha senha", size=18, weight="bold", pady=(0, 14))
        self.entries: list[ttk.Entry] = []
        rows = [("Senha nova (só números, 4 ou mais)", self.new), ("Repita a senha nova", self.again)]
        if not self.typed:
            rows.insert(0, ("Senha atual", self.current))
        for label, variable in rows:
            self._text(label, size=9, weight="bold")
            entry = ttk.Entry(self.body, textvariable=variable, show="•", width=44)
            entry.pack(fill="x", pady=(4, 12))
            entry.bind("<Return>", lambda _event: self._save())
            self.entries.append(entry)
        tk.Label(self.body, textvariable=self.status, bg=COLORS.surface, fg=COLORS.danger, font=(FONT["family"], 9, "bold"),
                 wraplength=self.WIDTH, justify="left", anchor="w").pack(fill="x")
        row = tk.Frame(self.body, bg=COLORS.surface)
        row.pack(fill="x", pady=(8, 0))
        self.save = ttk.Button(row, text="Salvar senha", style="Primary.TButton", command=self._save)
        self.save.pack(side="left")
        ttk.Button(row, text="Cancelar", command=self.destroy).pack(side="left", padx=10)
        self._text("Vale também no aplicativo do celular, que vai pedir a senha nova. Se esquecer, quem cuida das contas cria outra para você.",
                   size=9, color=COLORS.text_muted, pady=(16, 0))
        _center(self, self.owner)
        self.entries[0].focus_set()

    def _keep(self) -> None:
        """Fica com a senha recebida e não pergunta de novo. Sem internet, pergunta na próxima entrada."""
        data = {"username": self.person.username, "password": self.typed, "keep": True}
        owner, ask = self.owner, self.ask
        self.destroy()
        run_background(owner, lambda: ask(data), lambda _result: None, lambda _error: None, name="sr-keep-pin")

    def _save(self) -> None:
        if self.busy:
            return
        old, new, again = self.typed or self.current.get(), self.new.get(), self.again.get()
        self.busy = True
        self.save.configure(state="disabled")
        self.status.set("")

        def failed(error: Exception) -> None:
            self.busy = False
            self.save.configure(state="normal")
            self.status.set("Sem internet agora. A senha não mudou; tente de novo daqui a pouco." if isinstance(error, ConnectionError)
                            else str(error) or "Não foi possível trocar a senha.")

        def saved(_result) -> None:
            self.destroy()
            if self.done is not None:
                self.done(new)
        run_background(self, lambda: self.door.change_pin(self.person, old, new, again, self.ask), saved, failed, name="sr-change-pin")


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
        ttk.Button(row, text="PCs da loja", command=lambda: PcsWindow(self, self.cloud, when=_when)).pack(side="left")
        self.reload = ttk.Button(row, text="Atualizar", command=self.refresh)
        self.reload.pack(side="right")

        form = ttk.Frame(area)
        form.grid(row=0, column=1, sticky="nsew")
        self.heading = tk.StringVar(value="Conta nova")
        ttk.Label(form, textvariable=self.heading, font=(FONT["family"], 13, "bold")).pack(anchor="w", pady=(0, 8))
        self.display_name, self.username, self.pin = tk.StringVar(), tk.StringVar(), tk.StringVar()
        self.entries = {}
        self.pin_label = tk.StringVar(value="PIN de 4 números ou mais")
        for key, label, variable in (("name", "Nome", self.display_name), ("username", "Usuário (sem espaço)", self.username), ("pin", "", self.pin)):
            ttk.Label(form, **({"textvariable": self.pin_label} if key == "pin" else {"text": label})).pack(anchor="w")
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
        ttk.Label(frame, text="O SR Studio pede usuário e PIN toda vez que abre. O PC lembra só o último usuário; o PIN é digitado sempre.",
                  wraplength=880, justify="left").pack(anchor="w", pady=(4, 0))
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
        for button in (self.save, self.disable, self.reload, self.app_switch):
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
        self.pin_label.set("PIN de 4 números ou mais")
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
        self.pin_label.set("PIN novo, se a pessoa perdeu a senha")
        if user.get("given_pin"):
            self.status.set(f"{user['display_name']} ainda usa a senha que você criou.")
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


__all__ = ["LogWindow", "PinWindow", "SignIn", "UsersWindow"]
