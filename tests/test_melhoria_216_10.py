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
