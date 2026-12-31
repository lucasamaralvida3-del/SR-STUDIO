"""Beta 2.16, lado do celular, das TVs e das tarefas de fundo: nada some calado e nada fica preso depois de um erro."""
from __future__ import annotations

import json
import os
from datetime import date
from types import SimpleNamespace

import pytest
from test_celular_listas_200 import EAN, desk, job, sheet  # noqa: F401 - desk é a mesa de teste
from test_tvs_200 import TODAY, site, tvs, video  # noqa: F401 - o site das TVs de mentira

from srstudio.app.morning import Morning
from srstudio.products import tv_site
from srstudio.products.ciss import CissError
from srstudio.products.tv_site import TvSite

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


# ---- Lista do celular com o disco cheio ou o arquivo preso ------------------------------
def test_lista_do_celular_espera_quando_nao_da_para_gravar(desk, tmp_path, monkeypatch):  # noqa: F811
    assert desk.run(job(), sheet(tmp_path, [EAN["CAMPARI 998ML"]]))["ok"]
    from srstudio.posters.promo_list import ListShelf, PromoList
    aberta = PromoList("fds", id="a1b2c3d4e5f6")  # a mesma lista aberta no Montador
    gravar = ListShelf.save

    def preso(*_args):
        raise PermissionError("arquivo em uso")
    monkeypatch.setattr(ListShelf, "save", preso)
    assert desk.take(aberta) == [] and aberta.lines == []
    assert len(list(desk.inbox.glob("*.json"))) == 1  # o celular já ouviu "1 produto no Montador": não pode sumir
    monkeypatch.setattr(ListShelf, "save", gravar)
    [(texto, lista)] = desk.take(aberta)
    assert "mandou 1 produto" in texto and lista is aberta and len(lista.lines) == 1
    assert not list(desk.inbox.glob("*.json"))


def test_pedido_estragado_nao_prende_os_outros(desk, tmp_path):  # noqa: F811
    desk.inbox.mkdir(parents=True)
    (desk.inbox / "0.json").write_text("{", encoding="utf-8")
    os.utime(desk.inbox / "0.json", (1, 1))
    assert desk.run(job(), sheet(tmp_path, [EAN["CAMPARI 998ML"]]))["ok"]
    assert len(desk.take()) == 1 and not list(desk.inbox.glob("*.json"))


# ---- Conferência da gôndola com a Loja toda aberta ---------------------------------------
@needs_screen
def test_gondola_aparece_na_loja_toda_aberta_e_nao_se_perde(tmp_path, monkeypatch):
    monkeypatch.setenv("SR_STUDIO_SKIP_LOGIN", "1")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    from decimal import Decimal

    from test_loja_toda_200 import GOODS

    from srstudio.app.turbo_posters import SRStudioTurboPosters
    from srstudio.products.costs import Cost, CostReport

    app = SRStudioTurboPosters()
    try:
        app.costs.apply(CostReport([Cost(code, name, Decimal(1), Decimal(price), Decimal(0), True, section) for code, name, price, section in GOODS], "2026-12-20T08:00:00"))
        app._init_mobile(app.data_dir / "android-requests")
        app.open_prices("store")
        app.update()
        abertas = [app.content]
        while not hasattr(tela := abertas.pop(0), "picker"):
            abertas += tela.winfo_children()
        assert [item.code for item in tela.picker.greens] == []
        app.phone_lists.inbox.mkdir(parents=True, exist_ok=True)
        (app.phone_lists.inbox / "1.json").write_text(json.dumps({"who": "Ana", "labels": ["101"]}), encoding="utf-8")
        app._take_phone_lists()
        assert [item.code for item in tela.picker.greens] == ["101"]
        tela.picker.book.rename("102", "CAFE", "UN")  # qualquer correção na tela grava o arquivo inteiro
        saved = json.loads((app.data_dir / "precos-da-loja.json").read_text(encoding="utf-8"))
        assert saved["picked"] == {"101": True} and saved["names"] == {"102": "CAFE"}
    finally:
        app.destroy()


# ---- Banco de fotos ----------------------------------------------------------------------
@pytest.mark.parametrize(("state", "again"), [("offline", 1), ("partial", 1), ("current", 0), ("updated", 0)])
def test_banco_de_fotos_tenta_de_novo_sozinho(state, again):
    from srstudio.app.turbo_posters import SRStudioTurboPosters as App

    marcados = []
    app = SimpleNamespace(_image_bank_sync_active=True, after=lambda wait, action: marcados.append((wait, action)), _start_image_bank_cloud_sync=object())
    App._finish_image_bank_cloud_sync(app, SimpleNamespace(state=state, downloaded=0, remote_version=1, local_version=1, total=3))
    assert len(marcados) == again and all(wait >= 60000 and action is app._start_image_bank_cloud_sync for wait, action in marcados)
