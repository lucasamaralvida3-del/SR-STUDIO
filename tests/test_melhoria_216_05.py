"""Beta 2.16, revisão do Clube: preço de mil reais, código curto, produto sem preço no CISS, falha no meio do envio e a lista grande. Tudo com sites de mentira."""
from __future__ import annotations

import os

import pytest
from test_mandar_clube_212 import COKE, Bank, listed, shop  # noqa: F401 - ``shop`` é a loja de mentira

from srstudio.products.club_list import parse

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


# ---- Preço ------------------------------------------------------------------------------
@pytest.mark.parametrize(("line", "query", "normal", "price"), [
    ("TV LG 50 R$ 1.299,90", "TV LG 50", "", "1299,90"), ("TV LG 50 1.299,90", "TV LG 50", "", "1299,90"), ("Fogao R$ 1.299", "Fogao", "", "1299,00"), ("TV R$ 1 299,90", "TV", "", "1299,90"),
    ("Air fryer de R$ 1.499,00 por R$ 1.299,90", "Air fryer", "1499,00", "1299,90"), ("Cafe R$18,9", "Cafe", "", "18,90"), ("Coca 2L por R$8", "Coca 2L", "", "8,00"), ("Coca 2L 8.99", "Coca 2L", "", "8,99"),
    ("Papel aluminio 7,50M 4,99", "Papel aluminio 7,50M", "", "4,99")])
def test_a_price_of_a_thousand_is_not_cut(line, query, normal, price):
    item = parse(line)[0][0]
    assert (item.query, item.normal, item.club) == (query, normal, price)  # "R$ 1.299,90" virava 1,29


def test_a_price_that_is_not_clear_is_left_for_the_person():
    assert parse("Leite R$ 3,999")[0][0].club == ""
