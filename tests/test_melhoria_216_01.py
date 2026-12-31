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

    # A consulta de verdade ao Banco SR começa 0,9 s depois e escreve na barra lateral no meio do teste.
    monkeypatch.setattr(turbo_posters.SRStudioTurboPosters, "_start_image_bank_cloud_sync", lambda _self: None)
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


# ---- Central ---------------------------------------------------------------------------------
@needs_screen
def test_a_central_aberta_acompanha_os_pedidos_do_celular(app, monkeypatch):
    from srstudio.app import central_view

    monkeypatch.setattr(central_view, "WATCH_MS", 60)
    waiting = [{"status": "pending"}]
    monkeypatch.setattr(app, "_mobile_receiver", SimpleNamespace(store=SimpleNamespace(list=lambda: waiting), stop=lambda: None))
    app.navigate("Central 5.0")
    assert "Pedidos de cartaz do celular" in words(app._central_page.today)
    waiting.clear()
    app.sidebar_status.configure(text="Banco SR v9")
    assert wait(app, lambda: "Pedidos de cartaz do celular" not in words(app._central_page.today) and "Banco SR v9" in words(app._central_page.computer), 4)


@needs_screen
def test_entrar_no_ciss_de_novo_no_mesmo_dia_tira_o_cartao(app, monkeypatch):
    from srstudio.app import central_view

    ready, asked = [False], []
    app.ciss.address = "10.0.0.2"
    monkeypatch.setattr(type(app.ciss), "ready", lambda _self: ready[0])
    monkeypatch.setattr(app.morning, "tick", lambda: None)  # o resumo de hoje já rodou
    monkeypatch.setattr(central_view, "CissLoginWindow", lambda _parent, _link, done: asked.append(done))
    app.navigate("Central 5.0")
    page = app._central_page
    assert "Entre no CISS para o resumo de hoje" in words(page.today)
    page.act("ciss_login")
    ready[0] = True
    asked[0]()
    assert "Entre no CISS para o resumo de hoje" not in words(page.today)


@needs_screen
def test_a_conferencia_dos_cartazes_chega_na_central_aberta(app, monkeypatch):
    from srstudio.app import professional
    from srstudio.core.models import Product
    from srstudio.posters import verify

    product = Product(code="1", original_name="CAFE", price="1,00")
    app.project.products.append(product)
    app.project.settings["poster_queues"] = {"promotion": [product.id]}
    app.navigate("Central 5.0")
    result = verify.Checked({product.id: [("ERRO", "sale", "No CISS está outro preço.")]})
    monkeypatch.setattr(professional, "run_background", lambda _app, _work, done, *_a, **_k: done(result))
    app.check_offers(quiet=True)
    assert "1 cartaz diferente do CISS" in words(app._central_page.today)


# ---- Tela que continuava velha ---------------------------------------------------------------
@needs_screen
def test_projeto_novo_ja_nasce_sem_o_selo_de_alterado(app, monkeypatch):
    from srstudio.app import workspace
    from srstudio.core.models import Product

    monkeypatch.setattr(workspace.messagebox, "askyesno", lambda *_a, **_k: True)
    app.project.products.append(Product(code="1", original_name="CAFE", price="1,00"))
    app._mark_changed()
    assert "Alterado" in app.dirty_label.cget("text")
    app.new_project()
    assert "Salvo" in app.dirty_label.cget("text")


@needs_screen
def test_o_projeto_salvo_aparece_nos_recentes_do_inicio(app, tmp_path, monkeypatch):
    from srstudio.app import workspace

    app.project.name = "Quinta Filé"
    app.navigate("Início")
    monkeypatch.setattr(workspace.filedialog, "asksaveasfilename", lambda **_k: str(tmp_path / "quinta.srproject"))
    app.save_project()
    app.update()
    assert any("quinta.srproject" in text for text in words(app.content))


@needs_screen
def test_o_som_do_menu_do_nome_aparece_em_configuracoes_e_guarda_o_volume(app):
    def shown(widget) -> list[str]:
        return ([widget.get()] if isinstance(widget, ttk.Combobox) else []) + [text for child in widget.winfo_children() for text in shown(child)]

    app.set_setting(notification_sound="low")
    app.navigate("Configurações")
    for expected, saved in (("Desligado", "off"), ("Baixo", "low")):
        next(option for option in app._profile_options() if option.text == "Som das notificações").command()
        assert expected in shown(app.content) and app._ui_theme_store.load().notification_sound == saved


# ---- Sininho ---------------------------------------------------------------------------------
def test_os_avisos_de_uma_pessoa_nao_passam_para_a_outra(tmp_path):
    from srstudio.app.notices import NoticeBook

    book = NoticeBook(tmp_path)
    book.add("info", "Antes do login")
    book.use("Ana")
    book.add("info", "Da Ana")
    book.leave()
    book.add("info", "Na tela de login")
    book.use("Bruno")
    assert [item.text for item in book.items] == ["Na tela de login"]
    book.use("Ana")
    assert [item.text for item in book.items] == ["Da Ana", "Antes do login"]


@needs_screen
def test_o_aviso_que_chega_com_o_painel_aberto_aparece_nele(app):
    app.toast.book.clear()
    app.bell.toggle()
    app.toast.book.add("info", "Chegou agora")
    assert len(app.bell.panel.rows) == 1 and app.toast.book.unseen == 0
    app.bell.close()
