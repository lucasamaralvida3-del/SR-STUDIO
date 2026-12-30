"""Beta 2.06: no Cartaz manual, digitar ou bipar o código traz o nome e o preço do sistema."""
from __future__ import annotations

import os
from datetime import date, timedelta
from decimal import Decimal

import pytest
from test_montador_200 import _until

from srstudio.core.models import StudioProject
from srstudio.posters import manual
from srstudio.posters.manual import ManualPoster
from srstudio.products.ciss import CissError, Deal, Hit, Item

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
TODAY = date(2026, 12, 30)
WING = Hit("901723", "86", "A ASA FRANGO KG", True)
MILK = Hit("501", "7891000000011", "IOGURTE MORANGO 850G", True)


def item(hit: Hit, retail: str = "19.87", kg: bool = False) -> Item:
    return Item(hit.code, hit.name, Decimal(retail), Decimal("1"), True, kg)


def deal(start: int, end: int, price: str = "15.99") -> Deal:
    return Deal(TODAY + timedelta(days=start), TODAY + timedelta(days=end), Decimal(price))


def fill(model: str = "one", hit: Hit = WING, offer: Deal | None = None, *, kg: bool = True, typed: str = "86", **old):
    return manual.with_system(ManualPoster(model, campaign="OFERTA", validity="01/01/2027", **old), hit, item(hit, kg=kg), offer, typed, TODAY)


def test_without_promotion_it_is_the_selling_price():
    poster, (note, _tone) = fill()
    assert (poster.name, poster.unit, poster.price, poster.code, poster.validity, poster.campaign) == ("ASA FRANGO", "KG", "19,87", "86", "01/01/2027", "OFERTA")
    assert "não há promoção" in note


def test_the_promotion_of_today_wins_and_brings_its_date():
    poster, (note, _tone) = fill(offer=deal(-2, 6))
    assert (poster.price, poster.validity) == ("15,99", "05/01/2027") and "vale até 05/01" in note and "19,87" in note
    assert fill("sale", offer=deal(0, 0))[0].price == "15,99"


def test_a_promotion_that_ended_or_did_not_start_is_not_used():
    assert fill(offer=deal(-9, -1))[0].price == "19,87"
    poster, (note, _tone) = fill(offer=deal(3, 9))
    assert poster.price == "19,87" and "começa em 02/01" in note


def test_the_system_price_never_becomes_the_club_price():
    poster, (note, tone) = fill("club", price="9,99")
    assert poster.price == "" and "19,87" in note and tone == "warning"
    assert fill("two", second="9,99", limit="6 UN")[0].second == ""  # o Clube do produto anterior não fica
    assert fill("wholesale", offer=deal(-1, 1), second="9,99", quantity="6")[0].price == "19,87"


@pytest.mark.parametrize(("name", "kg", "shown"), [("A ASA FRANGO KG", True, "ASA FRANGO"), ("V BANANA PRATA", True, "BANANA PRATA"), ("V ALFACE UN", False, "ALFACE UN"),
                                                    ("A GRANEL 1KG", False, "A GRANEL 1KG"), ("VASSOURA PIACAVA", False, "VASSOURA PIACAVA")])
def test_the_name_loses_only_the_letter_of_the_sector(name, kg, shown):
    assert manual.shown_name(name, by_weight=kg) == shown


def test_same_product_when_only_the_writing_changed():
    assert manual.same_product("ASA FRANGO", "Asa de frango temperada") and not manual.same_product("ASA FRANGO", "ARROZ 5KG") and not manual.same_product("ASA", "")


class Store:
    def __init__(self) -> None:
        self.rows, self.fail = {"86": [(WING, None)], "501": [(MILK, None)], "7": [(WING, None), (MILK, None)]}, None

    def ready(self) -> bool:
        return True

    def exact(self, code):
        if self.fail:
            raise self.fail
        return self.rows.get(code, [])

    def prices(self, codes):
        return {code: item(WING, kg=True) if code == WING.code else item(MILK, "12.90") for code in codes}


@pytest.fixture
def view(tmp_path):
    import tkinter as tk

    from srstudio.app.manual_poster_view import ManualPosterView
    root = tk.Tk()
    root.geometry("1200x760")
    made = ManualPosterView(root, StudioProject(name="x"), tmp_path, ciss=Store())
    made.pack(fill="both", expand=True)
    root.update()
    yield made
    root.destroy()


def ask(view, code: str) -> None:
    view.code_text.set(code)
    view.by_code()
    _until(view, lambda: not view.code_note.cget("text").startswith("Procurando"))


@needs_screen
def test_typing_the_code_fills_the_poster(view):
    ask(view, "086")
    assert (view.vars["name"].get(), view.vars["price"].get(), view.vars["unit"].get()) == ("ASA FRANGO", "19,87", "KG") and view.current().code == "86"
    view.vars["name"].set("ASA DE FRANGO")  # acertar a escrita não perde o código
    view._show_preview()
    assert view.current().code == "86" and view.code_text.get() == "86"
    view.vars["name"].set("ARROZ 5KG")  # outro produto
    view._show_preview()
    assert view.current().code == "" and view.code_text.get() == ""


@needs_screen
def test_unknown_code_error_and_letters_change_nothing(view):
    ask(view, "86")
    for code, words in (("999", "Não achei o código 999"), ("abc", "só os números")):
        ask(view, code)
        assert words in view.code_note.cget("text") and view.vars["name"].get() == "ASA FRANGO"
    view.ciss.fail = CissError("fora do ar")
    ask(view, "501")
    assert "fora do ar" in view.code_note.cget("text") and view.vars["name"].get() == "ASA FRANGO"


@needs_screen
def test_a_code_of_two_products_lets_the_person_choose(view):
    ask(view, "7")
    assert view.code_matches.size() == 2 and view.code_matches.winfo_manager() and not view.vars["name"].get()
    view.code_matches.selection_set(1)
    view._use_code_match()
    assert view.vars["name"].get() == "IOGURTE MORANGO 850G" and view.current().code == "7891000000011" and not view.code_matches.winfo_manager()


@needs_screen
def test_the_field_stays_when_the_model_changes(view):
    for model in ("two", "club", "wholesale", "sale", "half", "one"):
        view.choose(model)
        view.update()
        ask(view, "86")
        assert view.vars["name"].get() == "ASA FRANGO" and view.vars["price"].get() == ("" if model == "club" else "19,87"), model
