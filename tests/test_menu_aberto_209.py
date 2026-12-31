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


# ---- Travamento de vez: o lixo de uma tela fechada recolhido fora da janela ----------------------
LOCKED = """
import gc, sys, threading, time, tkinter as tk
import tkinter.font as tkfont
from PIL import Image, ImageTk
sys.path.insert(0, {src!r})
if {safe!r}:
    from srstudio.app import tk_safe
    tk_safe.install()
root = tk.Tk()
names = []


def mess():
    class Screen:
        pass
    gone = Screen()
    gone.me = gone  # só o coletor desfaz este nó, e ele roda na linha que estiver trabalhando
    gone.kept = [tk.StringVar(root, "a"), tk.PhotoImage(master=root, width=2, height=2), ImageTk.PhotoImage(Image.new("RGB", (4, 4)), master=root), tkfont.Font(root=root, size=9)]
    names.append(str(gone.kept[1]))


def go():
    gc.disable()
    mess()
    worker = threading.Thread(target=gc.collect, daemon=True)
    worker.start()
    worker.join()  # como o ``start`` da linha nova: a janela espera e não atende ninguém
    print("passou", flush=True)
    root.after(50, end)


def end():
    print("soltou" if names[0] not in root.tk.call("image", "names") else "ficou", flush=True)
    root.destroy()
root.after(50, go)
root.mainloop()
"""


@pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
def test_lixo_de_tela_fechada_nao_trava_a_janela():
    code = LOCKED.format(src=str(ROOT / "src"), safe=True)
    ran = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30)
    assert ran.stdout.split() == ["passou", "soltou"], ran.stdout + ran.stderr


@pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
def test_sem_a_protecao_a_janela_trava_de_vez():
    """Prova que o teste de cima vê o defeito: se um dia o Python resolver isto, a proteção pode sair."""
    with pytest.raises(subprocess.TimeoutExpired):
        subprocess.run([sys.executable, "-c", LOCKED.format(src=str(ROOT / "src"), safe=False)], capture_output=True, text=True, timeout=8)


def test_foto_estragada_nao_fica_guardada_no_banco(tmp_path):
    from PIL import Image, UnidentifiedImageError

    from srstudio.images.library import ImageLibrary

    library = ImageLibrary(tmp_path / "banco")
    bad = tmp_path / "ruim.png"
    bad.write_bytes(b"\x89PNG lixo")
    with pytest.raises(UnidentifiedImageError):
        library.import_image(bad, product_key="x")
    assert not list(library.assets_dir.iterdir())
    Image.new("RGB", (20, 10), "red").save(tmp_path / "boa.png")
    assert library.import_image(tmp_path / "boa.png", product_key="x").width == 20


def test_planilha_no_lugar_da_foto_da_recado(monkeypatch):
    from types import SimpleNamespace

    from srstudio.app import image_bank_view as module

    def refuse(*_args, **_kwargs):
        raise ValueError("Formato de imagem não suportado: .xlsx")
    told = []
    monkeypatch.setattr(module.messagebox, "showwarning", lambda _title, text, **_more: told.append(text))
    monkeypatch.setattr(module.photo_cutout, "wanted", lambda _path: False)
    view = SimpleNamespace(library=SimpleNamespace(import_image=refuse, normalize_product_key=str), _notify_changed=lambda: told.append("mudou"), _refresh=lambda: told.append("mudou"))
    module.ImageBankView._import(view, "lista.xlsx", "ARROZ")
    assert len(told) == 1 and "não é uma foto" in told[0]
