"""Beta 2.16: os defeitos provados que ficaram fora do limite de cada parte."""
from __future__ import annotations

from datetime import datetime

import pytest
from test_mandar_clube_212 import ALFAZEMA, BRISA, COKE, LIRIO, listed, shop  # noqa: F401 - ``shop`` é a loja de mentira

from srstudio.products.ciss import CissError


def _changed_by_the_site(shop, **wrong):  # noqa: F811
    """O site aceita e grava outra coisa."""
    real = shop.app._write

    def write(web, path, body, answer):
        made = real(web, path, body, answer)
        for row in shop.app.records.values():
            if row["club"] != "0,01":
                row.update(wrong)
        return made
    shop.app._write = write


def test_unidade_errada_sai_do_ar_e_limite_errado_e_avisado(shop):  # noqa: F811
    _changed_by_the_site(shop, limit="0")
    made = listed(shop, f"{COKE} 8,99 limite 6")
    made.send()
    assert not made.items[0].result.withdrawn and "limite por cliente ficou diferente" in made.items[0].result.notes[0]
    _changed_by_the_site(shop, unit="2")
    made = listed(shop, f"{COKE} 7,99")
    made.send()
    assert made.items[0].result.withdrawn and "a unidade" in made.items[0].result.notes[0]


def test_site_gravando_errado_para_a_lista(shop):  # noqa: F811
    shop.chains = {}
    made = listed(shop, f"{ALFAZEMA} 24,90\n{BRISA} 24,90\n{LIRIO} 24,90\n{COKE} 8,99")
    shop.app.mode = "wrong-price"
    with pytest.raises(CissError, match="tirados do ar"):
        made.send()
    assert [item.result is not None for item in made.items] == [True, True, True, False]


def test_a_data_confirmada_nao_pula_um_ano(shop):  # noqa: F811
    made = listed(shop, f"{COKE} 8,99")
    made.end_day, made.items[0].end = "05/01", "06/01 20:00"
    made.fix_dates(datetime(2026, 12, 31, 23, 50))
    assert made.end_day == "05/01/2027" and made.items[0].end == "06/01/2027 20:00"
    with pytest.raises(ValueError, match="já passou"):
        made.period(now=datetime(2027, 1, 7, 8, 0))


def test_trocar_a_loja_da_scanntech_sem_entrar_nao_diz_que_nao_ha_promocao(tmp_path):
    from srstudio.products.scanntech import ScanLink
    link = ScanLink(tmp_path / "scanntech.json")
    link.at = "2026-12-31T10:00:00"
    assert not link.choose_store(3221) and link.at == "" and link.current() == []


def test_aviso_novo_com_o_painel_ja_fechado_nao_da_erro(tmp_path):
    import tkinter as tk

    from srstudio.app.notices import Bell, NoticeBook
    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("sem tela")
    try:
        book = NoticeBook(tmp_path / "avisos.json")
        bell = Bell(tk.Frame(root), book, lambda: "light")
        bell.canvas.pack()
        bell.toggle()
        bell.panel.window.destroy()  # fechada pelo Windows, sem passar pelo programa
        book.add("info", "Chegou um pedido", title="Celular")
        assert book.unseen == 1  # ninguém viu: continua contando no sino
        bell.toggle()
        assert bell._open()  # e o primeiro clique já abre
    finally:
        root.destroy()
