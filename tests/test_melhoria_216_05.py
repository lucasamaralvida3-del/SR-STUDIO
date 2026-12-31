"""Beta 2.16, revisão do Clube: preço de mil reais, código curto, produto sem preço no CISS, falha no meio do envio e a lista grande. Tudo com sites de mentira."""
from __future__ import annotations

import os
import tkinter as tk
from datetime import date, datetime, timedelta

import pytest
from clube_de_mentira import picture
from test_mandar_clube_212 import COKE, Bank, listed, shop  # noqa: F401 - ``shop`` é a loja de mentira

from srstudio.products import club_send
from srstudio.products.ciss import CissError
from srstudio.products.club_list import ClubList, Code, Item, parse
from srstudio.products.club_send import Found, Photo, SentBook, square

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


# ---- O produto do CISS -----------------------------------------------------------------------
def test_a_short_code_of_another_product_is_not_taken(shop):  # noqa: F811
    shop.store["1368"] = ("7890000000017", "VASSOURA PIACAVA", 19.9, 12)  # o código interno dela é o de balança da banana
    banana = shop.store.pop("300")
    made = ClubList(shop.data, shop.sender, Bank())
    made.end_day = f"{date.today() + timedelta(days=5):%d/%m/%Y}"
    made.items = [Item("BANANA PRATA", query="1368", typed="BANANA PRATA", club="4,99")]  # como vem da planilha
    made.resolve()
    (item,) = made.items
    assert item.code == "" and "o código 1368 é VASSOURA PIACAVA" in item.error and made.waiting() == []
    made.choose(item, item.options[0])  # a pessoa ainda pode dizer que é ele
    assert item.code == "1368" and item.error == ""
    del shop.store["1368"]
    shop.store["300"] = banana
    made.items = [Item("BANANA PRATA", query="1368", typed="BANANA PRATA", club="4,99")]
    made.resolve()
    assert made.items[0].code == "300"


def test_without_the_price_of_ciss_the_kilo_is_not_forgotten(shop, monkeypatch):  # noqa: F811
    monkeypatch.setattr(shop.link, "prices", lambda _codes: {})
    shop.store["300"] = ("1368", "PICANHA BOVINA", 59.9, 30)
    made = listed(shop, "PICANHA BOVINA 49,90")
    made.items[0].normal = "59,90"
    assert any("por KG ou UN" in text for text in made.warnings(made.items[0]))
    made.items = [Item("PICANHA BOVINA KG", query="1368", typed="PICANHA BOVINA KG", club="49,90")]
    made.resolve()
    assert made.items[0].by_weight and made.items[0].name == "PICANHA BOVINA KG"  # virava "PICANHA BOVINA UN"


# ---- Falha no meio ------------------------------------------------------------------------------
def test_when_only_the_checking_fails_it_does_not_say_nothing_went(shop, monkeypatch):  # noqa: F811
    made, look = listed(shop, f"{COKE} 8,99"), shop.sender._ids

    def out(code):
        if shop.app.writes():
            raise CissError("Não consegui falar com o site do Clube. Confira a internet. Nada foi mandado.")
        return look(code)
    monkeypatch.setattr(shop.sender, "_ids", out)
    made.send()
    (item,) = made.items
    assert len(shop.app.records) == 1 and "recebeu o produto" in item.error and "Nada foi mandado" not in item.error and item.found is None
    monkeypatch.setattr(shop.sender, "_ids", look)
    made.look()
    assert item.found.id == "300000" and made.send() == 1 and len(shop.app.records) == 1


def test_one_erased_on_the_site_can_be_sent_again(shop):  # noqa: F811
    listed(shop, f"{COKE} 8,99").send()
    made = listed(shop, f"{COKE} 7,99")
    shop.app.records.clear()
    made.send()
    (item,) = made.items
    assert "apagado no site" in item.error and item.found is None  # antes repetia o mesmo erro para sempre
    made.look()
    assert made.send() == 1 and [row["club"] for row in shop.app.records.values()] == ["7,99"]


def test_a_refused_update_does_not_change_what_we_know(shop):  # noqa: F811
    listed(shop, f"{COKE} 8,99").send()
    made = listed(shop, f"{COKE} 5,55")
    shop.app.mode = "refuse"
    made.send()
    row = shop.sender.book.get(COKE)
    assert row["price"] == "8.99" and row["id"] == "300000" and shop.app.records[300000]["club"] == "8,99"


# ---- Lista grande -----------------------------------------------------------------------------------
def test_the_book_is_read_again_only_when_it_changes(tmp_path, monkeypatch):
    book, opened = SentBook(tmp_path / "x.json"), []
    real = club_send.json.loads
    monkeypatch.setattr(club_send.json, "loads", lambda text: opened.append(1) or real(text))
    assert book.get("7891") is None and book.owners(["7891"]) == []
    one = book.put(None, codes=["7891", "7892"], price="8.99")
    two = book.put(None, codes=["7892"], price="7.99")
    assert book.get("07892") == two and book.owners(["7892", "7891"]) == [one, two]
    opened.clear()
    for _ in range(50):
        book.get("7891")
    assert opened == []
    for price in ("1.11", "2.22", "3.33"):  # mesmo tamanho e no mesmo instante
        one = book.put(one, price=price)
        assert book.get("7891")["price"] == price
    SentBook(book.path).drop(one)  # outro mexeu no arquivo
    assert book.get("7891") is None
    book.path.unlink()
    assert book.get("7892") is None


@needs_screen
def test_a_key_in_a_list_of_150_does_not_open_the_file_each_time(shop, monkeypatch):  # noqa: F811
    from srstudio.app import club_list_view
    now, photo, opened = datetime.now(), Photo(square(picture()), "x"), []
    shop.sender.book._write([{"key": str(n), "id": str(n), "codes": [f"79{n:08}"], "name": "X", "price": "8", "normal": "10", "start": now.isoformat(), "end": now.isoformat()} for n in range(300)])
    root = tk.Tk()
    try:
        view = club_list_view.ClubListView(root, shop.data, shop.sender, desk={})
        view.list.items = [Item(f"PRODUTO {n}", code=str(n + 1), name=f"PRODUTO {n}", codes=[Code(f"78{n:08}")], normal="10,00", club="8,00", found=Found(), photo=photo, photos=[photo]) for n in range(150)]
        view.dates["end_day"][0].set(f"{now + timedelta(days=3):%d/%m/%Y}")
        view.turn(writing=False)
        root.update()
        real = club_send.json.loads
        monkeypatch.setattr(club_send.json, "loads", lambda text: opened.append(1) or real(text))
        view.vars["club"].set("7,99")
        view.dates["end_hour"][0].set("20:00")
        assert opened == [] and "Mandar 150" in view.send_button.cget("text")  # eram mais de 700
    finally:
        root.destroy()
