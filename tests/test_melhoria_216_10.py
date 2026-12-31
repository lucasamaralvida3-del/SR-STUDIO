"""Melhoria 2.16, parte 10: o que deixava a janela principal pesada ou parada em qualquer tela."""
from __future__ import annotations

import os
import threading
import time
from datetime import date

import pytest

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


def _run(app, seconds: float) -> None:
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        app.update()
        time.sleep(.005)


@pytest.fixture
def app(tmp_path, monkeypatch):
    for name in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA"):
        monkeypatch.setenv(name, str(tmp_path))
    from srstudio.app.workspace import SRStudioWorkspace

    window = SRStudioWorkspace()
    _run(window, .6)
    yield window
    window.destroy()


@needs_screen
def test_trocar_de_tela_nao_repassa_o_programa_inteiro_varias_vezes(app, monkeypatch):
    from srstudio.app import workspace

    rounds, polish = [], workspace.polish
    monkeypatch.setattr(workspace, "polish", lambda root: (rounds.append(1), polish(root)))
    app.navigate("Configurações")
    _run(app, .8)
    assert 1 <= len(rounds) <= 4  # eram 12
    rounds.clear()
    app._nav_hover(app.nav_buttons["Biblioteca"], "Biblioteca", True)
    _run(app, .3)
    assert not rounds


@needs_screen
def test_clicar_em_um_campo_nao_le_as_configuracoes_do_disco(app, monkeypatch):
    app._sync_ui_theme_from_disk()
    reads, load = [], type(app._ui_theme_store).load
    monkeypatch.setattr(type(app._ui_theme_store), "load", lambda store: (reads.append(1), load(store))[1])
    for _ in range(20):
        app._sync_ui_theme_from_disk()
    assert not reads
    from srstudio.settings.store import SettingsStore
    app.bell = None  # o sininho só existe no programa completo
    SettingsStore(app._ui_theme_store.path).update(theme="dark")  # o Estúdio trocou o tema
    app._sync_ui_theme_from_disk()
    assert app._ui_theme == "dark"


@needs_screen
def test_projeto_recente_na_rede_desligada_nao_segura_o_inicio(app, tmp_path, monkeypatch):
    from srstudio.projects import recent

    here = tmp_path / "semana.srproject"
    here.write_text("{}", encoding="utf-8")
    app.recent.touch(here, "OFERTA DA SEMANA")
    app.recent.touch(tmp_path / "rede" / "outro.srproject", "NA REDE")
    asked, exists = [], recent._exists
    monkeypatch.setattr(recent, "_exists", lambda path: (asked.append(threading.current_thread() is threading.main_thread()), exists(path))[1])
    app.navigate("Início")
    _run(app, .6)
    assert asked and not any(asked)

    def texts(widget) -> list[str]:
        own = [str(widget.cget("text"))] if widget.winfo_class() == "Label" else []
        return own + [text for child in widget.winfo_children() for text in texts(child)]
    shown = texts(app.content)
    assert "OFERTA DA SEMANA" in shown and "NA REDE" not in shown


def test_a_mesma_validade_e_lida_uma_vez(monkeypatch):
    from srstudio.core import promo_dates

    reads, plain = [], promo_dates.plain
    monkeypatch.setattr(promo_dates, "plain", lambda text: (reads.append(1), plain(text))[1])
    found = {promo_dates.find_period("OFERTA DO TESTE 216 30/12 A 02/01", today=date(2026, 12, 31)) for _ in range(800)}
    assert len(reads) == 1 and found.pop().end == date(2027, 1, 2)
    assert promo_dates.find_period("OFERTA DO TESTE 216 30/12 A 02/01", today=date(2025, 12, 31)).end == date(2026, 1, 2)  # sem ano, depende do dia de hoje


@needs_screen
def test_janela_de_conflitos_nao_desliga_a_roda_do_mouse(app):
    from types import SimpleNamespace

    from srstudio.app.graphics2_merge_dialog import _Graphics2MergeDialog

    app.deiconify()
    before = app.bind_all("<MouseWheel>")
    assert before
    conflict = SimpleNamespace(path="product/1/price", studio="5,00", graphics2="6,00", base="4,00")
    dialog = _Graphics2MergeDialog(app, SimpleNamespace(conflicts=(conflict,), unresolved_conflicts=1))
    app.update()
    dialog.window.destroy()
    app.update()
    assert app.bind_all("<MouseWheel>") == before
