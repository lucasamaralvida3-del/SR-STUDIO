"""Beta 2.15: carne, verdura e padaria só vão para o Clube com KG ou UN no fim do nome."""
from __future__ import annotations

import os
import tkinter as tk
from dataclasses import replace
from datetime import date, timedelta

import pytest
from test_clube_enviar_203 import offer
from test_mandar_clube_212 import Bank, listed, shop  # noqa: F401 - ``shop`` é a loja de mentira

from srstudio.products import club_list
from srstudio.products.ciss import CissError
from srstudio.products.club_send import problems
from srstudio.products.club_shelf import with_unit

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


@pytest.mark.parametrize(("name", "by_weight", "carousel", "made"), [
    ("Picanha Bovina", True, "", "PICANHA BOVINA KG"), ("V BANANA PRATA", True, "", "V BANANA PRATA KG"), ("ALFACE CRESPA", False, "", "ALFACE CRESPA UN"), ("PAO FRANCES", True, "", "PAO FRANCES KG"),
    ("A ASA FRANGO", True, "", "A ASA FRANGO KG"), ("PICANHA KG", True, "", "PICANHA KG"), ("ABACAXI KG", False, "", "ABACAXI UN"), ("ABACAXI UND", False, "", "ABACAXI UND"),
    ("LINGUICA SADIA 1 KG", False, "", "LINGUICA SADIA 1 KG UN"), ("PAO DE BATATA C/ 10 UN", False, "", "PAO DE BATATA C/ 10 UN"), ("COCA COLA 2L", False, "Bebidas", "COCA COLA 2L"),
    ("MUSSARELA", True, "", "MUSSARELA KG"), ("CESTA DA FEIRA", False, "Hortifruti", "CESTA DA FEIRA UN"), ("", True, "", ""), ("PICANHA " + "X" * 70, True, "", "PICANHA " + "X" * 49 + " KG")])
def test_the_name_ends_with_how_it_is_sold(name, by_weight, carousel, made):
    assert with_unit(name, by_weight, carousel) == made and len(made) <= 60
    assert with_unit(made, by_weight, carousel) == made  # passar de novo não repete


def test_the_lock_is_in_the_sending_itself():
    meat = offer(name="PICANHA BOVINA", by_weight=True)
    assert problems(meat) == ["O nome de carne, verdura e padaria precisa terminar em KG."]
    assert problems(replace(meat, name="PICANHA BOVINA KG")) == [] and "terminar em UN" in problems(replace(meat, name="PICANHA BOVINA KG", by_weight=False))[0]
    assert problems(offer(name="ARROZ 5KG")) == []


def test_the_list_puts_it_alone_also_over_the_old_name(shop):  # noqa: F811
    shop.app.add(77, name="BANANA PRATA", codes="1368")
    made = listed(shop, "V BANANA PRATA 4,99")
    assert made.items[0].name == "BANANA PRATA KG"
    made.items[0].name = "BANANA DA BOA"  # a pessoa apagou o KG
    made.send()
    assert shop.app.records[300000]["name"] == "BANANA DA BOA KG" and shop.app.records[300000]["unit"] == "2"


def test_nothing_goes_around_the_lock(shop):  # noqa: F811
    with pytest.raises((ValueError, CissError), match="terminar em KG"):
        shop.sender.send(offer(name="PICANHA", by_weight=True), shop.sender.look("1368"), b"x")
    assert not shop.app.writes()


@needs_screen
def test_in_the_tab_the_unit_follows_and_comes_back(shop, monkeypatch):  # noqa: F811
    from srstudio.app import club_list_view
    monkeypatch.setattr(club_list, "PhotoBank", Bank)
    root = tk.Tk()
    try:
        view = club_list_view.ClubListView(root, shop.data, shop.sender, desk={})
        view.list.items = listed(shop, "V BANANA PRATA 4,99").items
        view.dates["end_day"][0].set(f"{date.today() + timedelta(days=3):%d/%m/%Y}")
        view.turn(writing=False)
        view._selected()
        assert view.vars["name"].get().endswith(" KG")
        view.vars["unit"].set("UN")
        assert view.vars["name"].get().endswith(" UN") and "KG" not in view.vars["name"].get()
        view.vars["name"].set("BANANA")
        view._put_unit()
        assert view.vars["name"].get() == "BANANA UN" and view.tree.set(view.item.id, "name") == "BANANA UN"
    finally:
        root.destroy()
