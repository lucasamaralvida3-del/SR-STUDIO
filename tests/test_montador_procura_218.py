"""Beta 2.18: o que o celular mandou com o PC fora do CISS é procurado sozinho, sem escolher um por um."""
from __future__ import annotations

import os

import pytest
from test_montador_200 import BY_NAME, CATALOG, _until, data

from srstudio.posters.promo_list import Line, ListShelf, PromoList
from srstudio.products.promo_data import PromoData

pytestmark = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
EAN = {name: ean for ean, name in CATALOG.values()}


@pytest.fixture
def root():
    import tkinter as tk
    made = tk.Tk()
    made.geometry("1200x760")
    yield made
    made.destroy()


def _arrived(tmp_path, *texts: str) -> PromoList:
    made = PromoList("fds", "2026-12-31", "2027-01-01", phone="Ana")
    made.lines = [Line(text) for text in texts]
    ListShelf(tmp_path / "listas").save(made)
    return made


def _view(root, tmp_path, service, desk=None):
    from srstudio.app import builder_view
    view = builder_view.BuilderView(root, tmp_path, service, desk={} if desk is None else desk)
    root.update()
    return view


def test_a_lista_que_chegou_so_com_codigos_e_procurada_ao_abrir(root, tmp_path, monkeypatch):
    _arrived(tmp_path, EAN["CAMPARI 998ML"], EAN["TODDY 750G ORIGINAL"], "7899999999999")
    view = _view(root, tmp_path, data(tmp_path))
    view.made.lines[0].promo, view.made.lines[0].block = "15,90", "main"
    _until(root, lambda: view.made.lines[0].ready and view.made.lines[0].checked)
    first, second, unknown = view.made.lines
    assert (first.name, first.promo, first.block, first.last_price) == ("CAMPARI 998ML", "15,90", "main", "17.90") and second.ready and not unknown.ready
    assert ListShelf(tmp_path / "listas").all()[0].lines[1].ready  # já ficou guardada
    asked = []
    monkeypatch.setattr(PromoData, "find", lambda _self, texts, tell=None: asked.append(texts) or [])
    view._look_again()
    root.update()
    assert asked == []  # o que não existe no CISS não é procurado sem parar


def test_sem_acesso_avisa_e_o_botao_procura_depois_de_entrar(root, tmp_path):
    _arrived(tmp_path, EAN["CAMPARI 998ML"], EAN["TODDY 750G ORIGINAL"])
    service, inside = data(tmp_path), [False]
    service.link.ready = lambda now=None: inside[0]
    view = _view(root, tmp_path, service)
    assert "2 produtos ainda não foram procurados" in view.status.cget("text") and not view.busy
    inside[0] = True  # entrou no CISS
    view.refresh()
    _until(root, lambda: not view.busy and all(line.ready and line.checked for line in view.made.lines))
    assert [line.name for line in view.made.lines] == ["CAMPARI 998ML", "TODDY 750G ORIGINAL"]


def test_sair_da_tela_no_meio_nao_perde_a_procura(root, tmp_path, monkeypatch):
    import threading
    _arrived(tmp_path, EAN["CAMPARI 998ML"])
    desk, go, real = {}, threading.Event(), PromoData.find
    monkeypatch.setattr(PromoData, "find", lambda self, texts, tell=None: go.wait(5) and real(self, texts, tell))
    _view(root, tmp_path, data(tmp_path), desk).destroy()
    go.set()
    again = _view(root, tmp_path, data(tmp_path), desk)
    _until(root, lambda: again.made.lines[0].ready)


def test_o_que_a_pessoa_escolheu_ou_tirou_no_meio_fica_como_ela_deixou(root, tmp_path, monkeypatch):
    import threading
    _arrived(tmp_path, EAN["CAMPARI 998ML"], EAN["TODDY 750G ORIGINAL"])
    go, service = threading.Event(), data(tmp_path)
    real = PromoData.find
    monkeypatch.setattr(PromoData, "find", lambda self, texts, tell=None: go.wait(5) and real(self, texts, tell))
    view = _view(root, tmp_path, service)
    first, second = view.made.lines
    first.fill(service.variants([BY_NAME["TODDY 370G"]]).values())
    view.made.lines.remove(second)
    go.set()
    _until(root, lambda: not view._looking)
    assert [line.name for line in view.made.lines] == ["TODDY 370G"]


def test_codigo_repetido_entra_uma_vez_so(root, tmp_path):
    _arrived(tmp_path, EAN["CAMPARI 998ML"], BY_NAME["CAMPARI 998ML"])
    view = _view(root, tmp_path, data(tmp_path))
    _until(root, lambda: not view._looking and view.made.lines[0].ready)
    assert len(view.made.lines) == 1
