"""Beta 2.09: trocar de tela com um menu aberto travava ou fechava o SR Studio no Windows."""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from srstudio.app import menu_guard

ROOT = Path(__file__).resolve().parents[1]


class Window:
    def __init__(self) -> None:
        self.later = []

    def after(self, _wait, work) -> None:
        self.later.append(work)


def test_fecha_o_menu_antes_e_troca_a_tela_depois(monkeypatch):
    state, window, went = [True], Window(), []
    monkeypatch.setattr(menu_guard, "menu_open", lambda: state[0])
    monkeypatch.setattr(menu_guard, "close_menu", lambda: state.__setitem__(0, False))

    def go() -> None:
        if not menu_guard.after_menu(window, go):
            went.append("tela")
    go()
    assert went == [] and len(window.later) == 1
    window.later.pop()()
    assert went == ["tela"] and not window.later


def test_a_troca_de_tela_passa_pela_guarda(monkeypatch):
    from srstudio.app import turbo_posters

    asked = []
    monkeypatch.setattr(turbo_posters, "after_menu", lambda _window, again: asked.append(again) or True)
    turbo_posters.SRStudioTurboPosters.navigate(object(), "Atacado")  # com menu aberto, nada é desmontado agora
    assert len(asked) == 1


@pytest.mark.skipif(os.name != "nt", reason="o menu é do Windows")
def test_no_windows_a_tela_troca_com_o_menu_aberto():
    ran = subprocess.run([sys.executable, str(ROOT / "tools" / "check_menu_guard.py")], capture_output=True, text=True, timeout=100)
    assert ran.returncode == 0 and "terminou 25" in ran.stdout, ran.stdout + ran.stderr
