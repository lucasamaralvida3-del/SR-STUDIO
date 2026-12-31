"""Janela principal: o que não levava a nada ou ficava velho na tela."""
from __future__ import annotations

import os
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk
from types import SimpleNamespace

import pytest

from srstudio import access

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("SR_STUDIO_SKIP_LOGIN", "1")
    for name in ("HOME", "USERPROFILE", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(tmp_path))
    from srstudio.app import turbo_posters

    made = turbo_posters.SRStudioTurboPosters()
    made.deiconify()
    made.update()
    yield made
    made.destroy()


def wait(app, ready, seconds: float = 8) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.update()
        if ready():
            return True
        time.sleep(.02)
    return False


def press(widget, keys: str) -> None:
    widget.focus_force()
    widget.update()
    widget.event_generate(keys)
    widget.update()


def words(widget) -> list[str]:
    found = [str(widget.cget("text"))] if isinstance(widget, (tk.Label, tk.Button, ttk.Button)) else []
    return found + [text for child in widget.winfo_children() for text in words(child)]


# ---- Atalhos ---------------------------------------------------------------------------------
@needs_screen
def test_o_atalho_funciona_com_o_caps_lock_ligado(app, monkeypatch):
    from srstudio.app import turbo_posters

    asked = []
    monkeypatch.setattr(turbo_posters.filedialog, "askopenfilename", lambda **_k: asked.append("abrir") or "")
    for keys in ("<Control-o>", "<Control-O>"):
        press(app, keys)
    assert asked == ["abrir", "abrir"]


@needs_screen
def test_o_atalho_nao_apaga_nem_escreve_no_campo(app, monkeypatch):
    from srstudio.app import turbo_posters

    monkeypatch.setattr(turbo_posters.filedialog, "askopenfilename", lambda **_k: "")
    window = tk.Toplevel(app)
    for make in (tk.Entry, ttk.Entry, ttk.Combobox, ttk.Spinbox, tk.Spinbox, tk.Text):
        field = make(window)
        field.pack()
        text = isinstance(field, tk.Text)
        field.insert("1.0" if text else 0, "ARROZ 5KG")
        for keys in ("<Control-k>", "<Control-i>", "<Control-o>"):
            field.mark_set("insert", "1.3") if text else field.icursor(3)
            press(field, keys)
        assert (field.get("1.0", "end-1c") if text else field.get()) == "ARROZ 5KG", make


@needs_screen
def test_o_atalho_nao_troca_o_projeto_no_meio_da_importacao(app, monkeypatch):
    from srstudio.app import turbo_posters

    monkeypatch.setattr(turbo_posters.messagebox, "showinfo", lambda *_a, **_k: None)
    monkeypatch.setattr(app, "_show_graphics2_studio_entrypoint", lambda: None)
    go, project = threading.Event(), app.project
    app.workflow = SimpleNamespace(import_source=lambda _path: go.wait(8) and SimpleNamespace(message=""))
    app.import_source(chosen=Path("oferta.xlsx"))
    press(app.grab_current(), "<Control-n>")
    go.set()
    assert wait(app, lambda: not app._importing_source) and app.project is project


@needs_screen
def test_na_tela_de_login_os_atalhos_esperam_o_pin(app, monkeypatch):
    from srstudio.app import turbo_posters

    monkeypatch.setattr(turbo_posters, "_login_skipped", lambda: False)
    monkeypatch.setattr(access, "current", lambda: None)
    opened = []
    monkeypatch.setattr(app, "navigate", opened.append)
    press(app, "<Control-Key-3>")
    assert opened == []


# ---- Busca (Ctrl+K) --------------------------------------------------------------------------
@needs_screen
def test_a_busca_acha_com_e_sem_acento_e_leva_a_todas_as_telas(app):
    for text, found in (("preço", "view.central"), ("PRECO", "view.central"), ("configurações", "view.settings"), ("impressora", "view.settings"), ("início", "view.home"),
                        ("inicio", "view.home"), ("solicitações", "mobile.requests")):
        assert found in [command.id for command in app.commands.search(text)], text
    app.commands.execute("view.settings")
    assert app._active_nav == "Configurações"


@needs_screen
def test_a_busca_abre_projeto_recente_e_nao_empilha_janelas(app, tmp_path, monkeypatch):
    app.recent.touch(tmp_path / "quinta file.srproject", "Quinta Filé")
    app.open_palette()
    first = app._palette
    app.open_palette()
    assert not first.winfo_exists() and app._palette.winfo_exists()
    opened = []
    monkeypatch.setattr(app, "_open_project_path", opened.append)
    app._palette.entry.insert(0, "file")
    app._palette.refresh()
    app._palette._execute_selected()
    assert [path.name for path in opened] == ["quinta file.srproject"]
