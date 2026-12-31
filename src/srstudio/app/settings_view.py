"""As opções de Configurações (Beta 1.20). Cada uma muda o programa na hora, sem reiniciar."""
from __future__ import annotations

import tkinter as tk
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from srstudio import __release_label__, __version_name__
from srstudio.app.background import run_background
from srstudio.app.components import card, divider
from srstudio.app.design import COLORS, FONT
from srstudio.app.fitting import wrap
from srstudio.app.manual_poster_view import open_file
from srstudio.app.sounds import LABELS as SOUND_LABELS
from srstudio.diagnostics import backup
from srstudio.diagnostics.cache_care import FOLDERS, poster_cache_size, prune_posters
from srstudio.updater.old_versions import copies_size, prune_versions
from srstudio.diagnostics.error_log import NAME as ERROR_LOG, explain

STAY = {"short": .6, "normal": 1.0, "long": 1.9}
STAY_LABELS = {"short": "Curto", "normal": "Normal", "long": "Longo"}
AUTOSAVE = (15, 30, 60, 120, 300)
START_PAGES = ("Início", "Promoções", "Atacado", "Montador", "Cartaz manual", "Verduras", "Scanntech", "Clube SR", "Encartes Studio", "Central 5.0")


def section(parent: tk.Widget, title: str) -> tk.Frame:
    body = card(parent)
    body.pack(fill="x", pady=(0, 12))
    tk.Label(body, text=title, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["section"], "bold")).pack(anchor="w", padx=16, pady=(12, 2))
    return body


def row(body: tk.Frame, title: str, detail: str, *, line: bool = True) -> tk.Frame:
    """Uma linha: nome e explicação à esquerda; devolve o lado direito, onde entra o controle."""
    if line:
        divider(body).pack(fill="x", padx=16)
    outer = tk.Frame(body, bg=COLORS.surface)
    outer.pack(fill="x", padx=16, pady=9)
    right = tk.Frame(outer, bg=COLORS.surface)
    right.pack(side="right", padx=(12, 0))
    words = tk.Frame(outer, bg=COLORS.surface)
    words.pack(side="left", fill="x", expand=True)
    tk.Label(words, text=title, bg=COLORS.surface, fg=COLORS.text, font=(FONT["family"], FONT["body"], "bold"), anchor="w").pack(fill="x")
    label = tk.Label(words, text=detail, bg=COLORS.surface, fg=COLORS.text_muted, font=(FONT["family"], FONT["small"]), anchor="w", justify="left", wraplength=330)
    label.pack(fill="x", pady=(1, 0))
    wrap(label, words, least=120)
    right.detail = label
    return right


def choice(parent: tk.Frame, options: list[tuple[object, str]], now: object, picked: Callable[[object], object], *, width: int = 13) -> ttk.Combobox:
    labels = [label for _value, label in options]
    box = ttk.Combobox(parent, values=labels, state="readonly", width=width)
    box.set(next((label for value, label in options if value == now), labels[0]))
    box.bind("<<ComboboxSelected>>", lambda _event: picked(options[box.current()][0]))
    box.bind("<MouseWheel>", lambda _event: "break")  # rolar a tela não pode trocar uma opção sem querer
    box.pack(side="left")
    return box


def button(parent: tk.Frame, text: str, command: Callable[[], object]) -> ttk.Button:
    made = ttk.Button(parent, text=text, style="Secondary.TButton", command=command)
    made.pack(side="left", padx=(6, 0))
    return made


def megabytes(size: int) -> str:
    if size >= 1073741824:
        return f"{size / 1073741824:.1f} GB".replace(".", ",")
    return f"{size / 1048576:.0f} MB" if size >= 1048576 else "nada" if not size else "menos de 1 MB"


def look_and_notices(app, body: tk.Frame) -> None:
    settings = app._ui_theme_settings
    dark = app._ui_theme == "dark"
    button(row(body, "Aparência", "Modo noturno no SR Studio e no Estúdio de Encartes", line=False),
           "Usar modo claro" if dark else "Ativar modo noturno", lambda: app.set_ui_theme("light" if dark else "dark"))
    sound = row(body, "Som das notificações", "Toca quando chega um aviso ou um pedido do celular")

    def pick_sound(level: object) -> None:
        app.set_setting(notification_sound=level)
        app.toast.sounder.ring("success", now=True)

    choice(sound, list(SOUND_LABELS.items()), settings.notification_sound, pick_sound)
    button(sound, "Ouvir", lambda: app.toast.sounder.ring("request", now=True))
    choice(row(body, "Tempo do aviso na tela", "Depois ele continua guardado no sininho"), list(STAY_LABELS.items()), settings.notification_time,
           lambda value: app.set_setting(notification_time=value))
    choice(row(body, "Tela ao entrar", "A primeira tela depois do usuário e do PIN"), [(name, app.shown_page(name)) for name in START_PAGES],
           settings.start_page, lambda value: app.set_setting(start_page=value), width=20)
    choice(row(body, "Animação de abertura", "Ao abrir o SR Studio e o Estúdio de Encartes"), [(True, "Ligada"), (False, "Desligada")],
           settings.opening_animation, lambda value: app.set_setting(opening_animation=value))
    choice(row(body, "Fundo das fotos", "Ao importar uma foto de produto, no SR Studio e no Estúdio de Encartes"), [(True, "Tirar sozinho"), (False, "Deixar como veio")],
           settings.auto_cutout, lambda value: app.set_setting(auto_cutout=value))


def posters(app, body: tk.Frame) -> None:
    settings = app._ui_theme_settings
    folder = row(body, "Pasta dos PDFs", settings.pdf_folder or "O Windows abre a última pasta usada")

    def pick_folder() -> None:
        chosen = filedialog.askdirectory(parent=app, title="Pasta dos PDFs de cartaz", initialdir=settings.pdf_folder or None)
        if chosen:
            app.set_setting(pdf_folder=str(Path(chosen)))
            folder.detail.configure(text=str(Path(chosen)))

    button(folder, "Escolher", pick_folder)
    phrase = row(body, "Enunciado do Cartaz manual", "O que já vem escrito em um cartaz novo")
    value = tk.StringVar(app, value=settings.manual_campaign)
    entry = ttk.Entry(phrase, textvariable=value, width=24)
    entry._value = value  # sem isto o Tk esquece a variável
    entry.pack(side="left")

    def keep(_event=None) -> None:
        text = " ".join(value.get().split())[:60]
        if text != app._ui_theme_settings.manual_campaign:
            app.set_setting(manual_campaign=text)

    entry.bind("<FocusOut>", keep)
    entry.bind("<Return>", keep)
    entry.bind("<Destroy>", keep)


def files(app, body: tk.Frame) -> None:
    settings = app._ui_theme_settings

    def said(seconds: int) -> str:
        return f"{seconds} segundos" if seconds < 60 else "1 minuto" if seconds == 60 else f"{seconds // 60} minutos"

    choice(row(body, "Salvamento automático", "De quanto em quanto tempo o projeto aberto é guardado", line=False), [(value, said(value)) for value in AUTOSAVE],
           settings.autosave_every, lambda value: app.set_setting(autosave_every=value))
    button(row(body, "Dados do SR Studio", str(app.data_dir)), "Abrir pasta", lambda: open_file(app.data_dir) or _where(app, app.data_dir))
    space = row(body, "Cartazes prontos guardados", "Calculando o espaço...")

    def measure() -> None:
        run_background(space, lambda: poster_cache_size(app.data_dir / "cache"),
                       lambda size: space.detail.configure(text=f"Ocupam {megabytes(size)}. São cópias para abrir rápido; se precisar, o cartaz é refeito." if size
                                                               else "Nenhuma cópia guardada agora."),
                       lambda _error: space.detail.configure(text="Cópias para abrir rápido"), name="sr-medir-cache")

    def clean() -> None:
        if not messagebox.askyesno("Cartazes prontos", "Apagar as cópias prontas dos cartazes?\n\nOs PDFs que você salvou não são apagados. "
                                   "O próximo cartaz de cada produto demora um pouco mais, porque será refeito.", parent=app):
            return

        def done(result) -> None:
            app.toast.show(f"Espaço liberado: {megabytes(result[1])}.", "success")
            measure()

        run_background(space, lambda: prune_posters(app.data_dir / "cache", days=0), done, name="sr-limpar-cartazes")

    button(space, "Limpar", clean)
    measure()
    versions = row(body, "Versões antigas do programa", "Calculando o espaço...")

    def measure_versions() -> None:
        run_background(versions, copies_size,
                       lambda size: versions.detail.configure(text=f"Ocupam {megabytes(size)}. São guardadas a cada atualização; as velhas saem sozinhas." if size
                                                                  else "Nenhuma guardada agora."),
                       lambda _error: versions.detail.configure(text="Guardadas a cada atualização; as velhas saem sozinhas"), name="sr-medir-versoes")

    def clean_versions() -> None:
        if not messagebox.askyesno("Versões antigas", "Apagar as cópias das versões antigas do programa?\n\nA versão instalada, seus encartes, "
                                   "fotos e a cópia de segurança não são apagados.", parent=app):
            return

        def done(result) -> None:
            app.toast.show(f"Espaço liberado: {megabytes(result[1])}.", "success")
            measure_versions()

        run_background(versions, lambda: prune_versions(everything=True), done, name="sr-versoes-antigas")

    button(versions, "Limpar", clean_versions)
    measure_versions()
    log = app.data_dir / "logs" / ERROR_LOG
    errors = row(body, "Registro de erros", f"Último em {datetime.fromtimestamp(log.stat().st_mtime):%d/%m/%Y %H:%M}" if log.is_file() else "Nenhum erro registrado")
    if log.is_file():
        button(errors, "Abrir", lambda: open_file(log) or _where(app, log))


def safety(app, body: tk.Frame) -> None:
    """Cópia de segurança: onde fica, quando foi a última e como voltar."""
    settings = app._ui_theme_settings
    place = row(body, "Pasta da cópia", settings.backup_folder or "Escolha um pendrive, outro disco ou uma pasta de nuvem", line=False)
    state = row(body, "Uma cópia por dia", "", line=True)

    def told() -> None:
        now = app._ui_theme_settings
        place.detail.configure(text=now.backup_folder or "Escolha um pendrive, outro disco ou uma pasta de nuvem")
        last = f"Última em {datetime.fromisoformat(now.backup_last):%d/%m/%Y}." if now.backup_last else "Nenhuma ainda."
        state.detail.configure(text=f"{last} Leva encartes, produtos, histórico, modelos, ajustes e fotos. A senha e a conexão da loja não vão." if now.backup_folder
                               else "Desligada: escolha a pasta para começar.")
        copy.configure(state="normal" if now.backup_folder else "disabled")
        back.configure(state="normal" if now.backup_folder and backup.copies(now.backup_folder) else "disabled")

    def make() -> None:
        copy.configure(state="disabled", text="Copiando...")

        def ended() -> None:
            if copy.winfo_exists():  # a cópia continua se a pessoa for para outra tela
                copy.configure(text="Copiar agora")
                told()

        if not app.run_backup(ended):
            ended()

    def pick() -> None:
        chosen = filedialog.askdirectory(parent=app, title="Pasta da cópia de segurança", initialdir=settings.backup_folder or None, mustexist=True)
        if chosen:
            app.set_setting(backup_folder=str(Path(chosen)), backup_last="")
            make()

    def restore() -> None:
        now = app._ui_theme_settings.backup_folder
        chosen = filedialog.askopenfilename(parent=app, title="Qual cópia voltar", filetypes=[("Cópia do SR Studio", "*.zip")],
                                            initialdir=str(backup.copies(now)[0].parent) if backup.copies(now) else now)
        if not chosen:
            return
        try:
            about = backup.describe(chosen)
        except ValueError as exc:
            messagebox.showwarning("Voltar uma cópia", explain("Cópia de segurança", exc), parent=app)
            return
        if messagebox.askyesno("Voltar uma cópia", f"Cópia de {about}.\n\nOs dados de agora são trocados pelos dela. Antes, o SR Studio guarda como está hoje, "
                               "para dar para desfazer.\n\nA troca acontece na próxima vez que você abrir o SR Studio. Continuar?", parent=app, default="no"):
            backup.ask_to_restore(chosen)
            messagebox.showinfo("Voltar uma cópia", "Pronto. Feche o SR Studio e o Estúdio e abra de novo.", parent=app)

    button(place, "Escolher", pick)
    copy = button(state, "Copiar agora", make)
    back = button(state, "Voltar uma cópia", restore)
    told()


def about(body: tk.Frame) -> None:
    channel = "Beta" if __version_name__.lower().startswith("beta") else "Estável" if __version_name__ else "Em desenvolvimento"
    for index, (title, value, detail) in enumerate((("Versão", __version_name__ or __release_label__, "Instalada neste computador"),
                                                    ("Canal", channel, "De onde este computador recebe as atualizações"))):
        tk.Label(row(body, title, detail, line=bool(index)), text=value, bg=COLORS.surface_alt, fg=COLORS.text, font=(FONT["family"], FONT["small"], "bold"),
                 padx=10, pady=6).pack()


def _where(app, path: Path) -> None:
    messagebox.showinfo("SR Studio", str(path), parent=app)


__all__ = ["AUTOSAVE", "FOLDERS", "START_PAGES", "STAY", "about", "files", "look_and_notices", "megabytes", "posters", "safety", "section"]
