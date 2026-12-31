"""Beta 2.12: a lista inteira para o Clube SR. O CISS e o Clube são de mentira; nenhum teste fala com os de verdade."""
from __future__ import annotations

import gc
import os
import tkinter as tk
from datetime import date, datetime, timedelta

import pytest
from clube_de_mentira import PASSWORD, FakeClub, picture
from test_montador_200 import _until
from test_ponte_ciss_153 import PASSWORD as CISS_PASSWORD
from test_ponte_ciss_153 import Site

from srstudio import access
from srstudio.app import club_list_view, tutorial_view
from srstudio.products import ciss, club, club_list
from srstudio.products.ciss import CissError, CissLink, Hit
from srstudio.products.club import ClubLink
from srstudio.products.club_list import ClubList, from_sheet, moment, parse
from srstudio.products.club_send import ClubSender, Photo, square
from srstudio.products.match import Memory
from srstudio.products.promo_data import PromoData

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
STORE = {"100": ("7500000000100", "AMACIANTE DOWNY 1L ALFAZEMA", 29.87, 19), "101": ("7500000000101", "AMACIANTE DOWNY 1L BRISA", 29.87, 19), "102": ("7500000000102", "AMACIANTE DOWNY 1L LIRIO", 29.87, 19),
         "200": ("7500000000200", "REFRIGERANTE COCA COLA 2L", 11.99, 8), "300": ("1368", "V BANANA PRATA", 5.89, 3)}
ALFAZEMA, BRISA, LIRIO, COKE = (STORE[key][0] for key in ("100", "101", "102", "200"))
OTHER = "7500000000999"


@pytest.fixture
def shop(monkeypatch, tmp_path):
    gc.disable()
    made, app = Site(), FakeClub()
    made.store = dict(STORE)
    made.chains, made.units = {1258: ("AMACIANTE DOWNY 1L", ["100", "101", "102"])}, {"100", "101", "102", "200"}
    monkeypatch.setattr(ciss, "_ALLOWED", {key: (method, made.port, path) for key, (method, _port, path) in ciss._ALLOWED.items()})
    monkeypatch.setattr(club, "SITE", app.url)
    link, clube = CissLink(tmp_path / "ciss.json"), ClubLink(tmp_path / "clube.json")
    link.login("127.0.0.1", "lucas", CISS_PASSWORD)
    clube.login("loja@exemplo.com", PASSWORD)
    app.asked.clear()
    made.app, made.link = app, link
    made.data = PromoData(link, clube, Memory(tmp_path / "aprendida.json"))
    made.sender = ClubSender(clube, tmp_path / "clube-enviados.json")
    yield made
    made.server.shutdown()
    made.server.server_close()
    app.close()
    gc.enable()


class Bank:
    """O banco de fotos, com ou sem a foto de todo mundo."""

    def __init__(self, has: bool = True, like: int = 0) -> None:
        self.has, self.many = has, like

    def refresh(self) -> None:
        pass

    def exact(self, _names, _codes=()):
        return Photo(square(picture()), "Do banco de imagens") if self.has else None

    def like(self, name: str) -> list[Photo]:
        return [Photo(square(picture()), f"Parecida: {name} {number}", False) for number in range(self.many)]


def listed(shop, text: str, *, photo: bool = True) -> ClubList:
    made = ClubList(shop.data, shop.sender, Bank(photo))
    made.items = parse(text)[0]
    made.end_day = f"{date.today() + timedelta(days=5):%d/%m/%Y}"
    made.resolve()
    made.look()
    return made


# ---- A lista --------------------------------------------------------------------------
@pytest.mark.parametrize(("line", "query", "normal", "price", "limit"), [
    ("7891150059900 Sabonete Lux 85g 3,99", "7891150059900", "", "3,99", ""), ("[31/12, 08:20] Lucas: Coca Cola 2L de 9,99 por 8,49 limite 6", "Coca Cola 2L", "9,99", "8,49", "6"),
    ("- Leite Camponesa 1,75L R$ 5", "Leite Camponesa 1,75L", "", "5,00", ""), ("Skol lata 350ml 2.99 lim 12un", "Skol lata 350ml", "", "2,99", "12"), ("183", "183", "", "", "")])
def test_each_line_brings_product_price_and_limit(line, query, normal, price, limit):
    (item,), skipped = parse(line)
    assert (item.query, item.normal, item.club, item.limit, skipped) == (query, normal, price, limit, [])


def test_talk_is_left_out_and_many_prices_are_not_guessed():
    items, skipped = parse("Bom dia\n\nLista do clube:\n7891150059900\tSABONETE\t1,80\t3,89\t3,59\t3,29")
    assert len(items) == 1 and items[0].club == "" and "Escreva o preço Clube" in items[0].note  # o menor da linha podia ser o custo
    assert skipped == ["Bom dia", "Lista do clube:"]


def test_dates_as_people_write():
    today = date(2026, 12, 31)
    assert moment("05/01", "5:30", today=today) == datetime(2027, 1, 5, 5, 30) == moment("5/1/27", "0530", today=today)
    assert moment("31/12", "8h", today=today) == datetime(2026, 12, 31, 8) and moment("31/12/2026", "8h30") == datetime(2026, 12, 31, 8, 30)
    for day, hour in (("31/02/2027", "5:30"), ("amanhã", "5:30"), ("05/01/2027", "25:00"), ("05/01/2027", "")):
        with pytest.raises(ValueError, match="Não entendi"):
            moment(day, hour)


def test_the_sheet_brings_the_club_price_and_the_dates(tmp_path):
    from openpyxl import Workbook
    book = Workbook()
    for row in (["OFERTA FIM DE SEMANA SANJU 08 A 10/01/2027"], ["CÓDIGO", "ENTRADA", "PRODUTOS", "CUSTO", "VENDA", "PROMOÇÃO", "CLUBE", "LIMITE"],
                [int(COKE), "CADA", "COCA COLA 2L", 8, 11.99, 9.99, 8.99, "6 UN"], [int(ALFAZEMA), "CADA", "DOWNY 1L", 19, 29.87, None, 24.9, None], [int(BRISA), "CADA", "SEM CLUBE", 19, 29.87, 25, None, None],
                [int(LIRIO), "CADA", "PRECO IGUAL", 19, 29.87, 25, 25, None]):
        book.active.append(row)
    book.save(tmp_path / "OFERTA 08-01-2027.xlsx")
    items, days, without = from_sheet(tmp_path / "OFERTA 08-01-2027.xlsx")
    assert [(item.query, item.typed, item.normal, item.club, item.limit) for item in items] == [
        (COKE, "COCA COLA 2L", "9,99", "8,99", "6"), (ALFAZEMA, "DOWNY 1L", "", "24,90", ""), (LIRIO, "PRECO IGUAL", "", "25,00", "")]
    assert days == (date(2027, 1, 8), date(2027, 1, 10)) and without == ["SEM CLUBE"]


# ---- A cadeia de preço ---------------------------------------------------------------------
def test_the_chain_comes_from_ciss_and_nothing_is_written_there(shop):
    linked = shop.link.chains([Hit("100", ALFAZEMA, "AMACIANTE DOWNY 1L ALFAZEMA", True), Hit("200", COKE, "REFRIGERANTE COCA COLA 2L", True), Hit("300", "1368", "V BANANA PRATA", True)])
    assert linked["100"].chain.name == "AMACIANTE DOWNY 1L" and {row.ean for row in linked["100"].chain.members} == {ALFAZEMA, BRISA, LIRIO}
    assert linked["200"].chain is None and linked["300"].member.ean == "1368"
    assert {(method, path) for method, path, *_rest in shop.asked if "promocao" in path} == {("POST", "/api/promocao/ciss")}


def test_a_different_answer_is_an_error_and_not_a_product_without_chain(shop, monkeypatch):
    monkeypatch.setattr(shop.link, "_ask", lambda *_args, **_kwargs: {"linhas": [{"sub": 100}]})
    with pytest.raises(CissError, match="cadeia"):
        shop.link.chains([Hit("100", ALFAZEMA, "X", True)])


def test_one_code_of_the_chain_brings_them_all_into_one_registration(shop):
    made = listed(shop, f"{BRISA} 24,90\nCoca Cola 2L 8,99 limite 6")
    downy, coke = made.items
    assert (downy.name, downy.normal, downy.chain) == ("AMACIANTE DOWNY 1L SABORES", "29,87", "AMACIANTE DOWNY 1L") and {row.code for row in downy.codes} == {ALFAZEMA, BRISA, LIRIO}
    assert [row.code for row in coke.codes] == [COKE] and not coke.by_weight
    assert not shop.app.writes()  # até aqui, só olhou
    assert made.send() == 2
    records = list(shop.app.records.values())
    assert [set(row["codes"].split(";")) for row in records] == [{ALFAZEMA, BRISA, LIRIO}, {COKE}] and all(row["stores"] == ["200594"] for row in records)
    assert (records[1]["normal"], records[1]["club"], records[1]["limit"]) == ("11,99", "8,99", "6") and made.waiting() == []


def test_two_flavours_with_the_same_price_are_one_and_with_two_prices_the_person_decides(shop):
    assert len(listed(shop, f"{ALFAZEMA} 24,90\n{BRISA} 24,90\n{LIRIO}").items) == 1
    two = listed(shop, f"{ALFAZEMA} 24,90\n{BRISA} 22,90")
    assert len(two.items) == 2 and all("O mesmo código está em" in two.missing(item) for item in two.items) and two.waiting() == []


def test_a_name_that_is_several_flavours_is_accepted_only_when_they_are_one_chain(shop):
    (item,) = listed(shop, "Amaciante Downy 1L 24,90").items
    assert len(item.codes) == 3
    shop.chains = {}
    made = listed(shop, "Amaciante Downy 1L 24,90")
    assert made.items[0].code == "" and made.missing(made.items[0]) == "Escolha o produto" and len(made.items[0].options) == 3
    made.choose(made.items[0], made.items[0].options[0])
    assert len(made.items[0].codes) == 1


# ---- O Clube antigo só confere ------------------------------------------------------------------
def test_the_old_registration_gives_name_photo_and_tells_what_is_left_out(shop):
    shop.others["101"] = ["7500000000555"]  # outro código de barras da Brisa
    shop.app.add(77, name="AMACIANTE DOWNY 1L", codes=f"{LIRIO};{ALFAZEMA};7500000000555;{OTHER}", image=picture("blue"))
    made = listed(shop, f"{ALFAZEMA} 24,90", photo=False)
    (item,) = made.items
    assert item.name == "AMACIANTE DOWNY 1L" and item.photo.origin == "Do cadastro antigo"
    assert {row.code for row in item.codes} == {ALFAZEMA, BRISA, LIRIO, "7500000000555"}  # o da Brisa entrou sozinho
    assert [row.code for row in item.extras] == [OTHER] and "1 código que não está" in made.warnings(item)[0]  # este a pessoa decide
    made.take_extras(item)
    assert item.ready_codes[0] == ALFAZEMA and OTHER in item.ready_codes and made.waiting() == [item]
    made.send()
    assert shop.app.records[77]["club"] == "8,00" and set(shop.app.records) == {77, 300000}  # o antigo não foi tocado


def test_the_second_list_updates_the_same_registration(shop):
    listed(shop, f"{BRISA} 24,90").send()
    made = listed(shop, f"{LIRIO} 22,90")  # outro sabor da mesma cadeia
    assert made.items[0].found.id == "300000" and made.items[0].photo.origin == "Já está no Clube"
    made.send()
    assert list(shop.app.records) == [300000] and shop.app.records[300000]["club"] == "22,90"


def test_scheduling_over_an_offer_on_the_air_is_said(shop):
    listed(shop, f"{BRISA} 24,90").send()
    made = listed(shop, f"{BRISA} 22,90")
    assert made.warnings(made.items[0]) == []
    made.start_day, made.start_hour = f"{date.today() + timedelta(days=2):%d/%m/%Y}", "05:30"
    assert "já está no ar por R$ 24,90" in made.warnings(made.items[0])[0]


# ---- Data e hora -------------------------------------------------------------------------------------
def test_day_and_hour_of_the_list_and_of_one_product(shop):
    made = listed(shop, f"{BRISA} 24,90\n{COKE} 8,99")
    first, last = date.today() + timedelta(days=1), date.today() + timedelta(days=3)
    made.start_day, made.start_hour, made.end_day, made.end_hour = f"{first:%d/%m/%Y}", "06:15", f"{last:%d/%m/%Y}", "20:00"
    made.items[1].end = f"{last + timedelta(days=1):%d/%m/%Y} 21:30"
    made.send()
    one, two = shop.app.records.values()
    assert (one["start"], one["end"]) == (f"{first}T06:15", f"{last}T20:00") and (two["start"], two["end"]) == (f"{first}T06:15", f"{last + timedelta(days=1)}T21:30")
    assert all(item.result.notes == () for item in made.items)


def test_dates_that_cannot_go(shop):
    made = ClubList(shop.data, shop.sender)
    now = datetime(2026, 12, 31, 14, 0)
    with pytest.raises(ValueError, match="até quando"):
        made.period(now=now)
    made.end_day = "30/12/2026"
    with pytest.raises(ValueError, match="já passou"):
        made.period(now=now)
    made.end_day, made.start_day, made.start_hour = "05/01/2027", "31/12/2026", "08:00"
    assert made.period(now=now) == (now, datetime(2027, 1, 5, 23, 59))  # a hora já passou: começa agora
    made.start_day = "06/01/2027"
    with pytest.raises(ValueError, match="termina antes"):
        made.period(now=now)


# ---- Mandar ------------------------------------------------------------------------------------------------
def test_what_is_missing_stays_and_the_others_go(shop):
    made = listed(shop, f"{BRISA}\n{COKE} 8,99\nprodutoquenaoexiste 5,00\n{'V BANANA PRATA'} 9,99")
    said = [made.missing(item) for item in made.items]
    assert said[0] == "Falta o preço Clube" and said[1] == "" and said[2] == "Escolha o produto" and "menor que o preço normal" in said[3] and made.items[3].by_weight
    assert made.send() == 1 and len(shop.app.records) == 1 and [item.result is None for item in made.items] == [True, False, True, True]
    assert made.send() == 0  # apertar de novo não repete


def test_after_three_errors_in_a_row_it_stops_and_nothing_is_repeated(shop):
    shop.chains = {}
    made = listed(shop, f"{ALFAZEMA} 24,90\n{BRISA} 24,90\n{LIRIO} 24,90\n{COKE} 8,99")
    shop.app.mode = "refuse"
    with pytest.raises(CissError, match="Parei depois de 3"):
        made.send()
    assert len(shop.app.writes()) == 3 and [bool(item.error) for item in made.items] == [True, True, True, False] and made.current == ""
    shop.app.mode = ""
    assert made.send() == 4 and len(shop.app.records) == 4


def test_a_lost_answer_is_looked_for_before_sending_again(shop):
    made = listed(shop, f"{COKE} 8,99")
    shop.app.mode = "lost-answer"
    made.send()
    assert made.items[0].found is None and made.items[0].error and made.waiting() == []
    shop.app.mode = ""
    made.look()
    assert made.items[0].found.id == "300000" and made.send() == 1 and len(shop.app.records) == 1


def test_codes_already_in_two_of_ours_are_said(shop):
    chains, shop.chains = shop.chains, {}
    listed(shop, f"{ALFAZEMA} 24,90").send()
    listed(shop, f"{BRISA} 24,90").send()
    shop.chains = chains
    made = listed(shop, f"{LIRIO} 22,90")
    assert "Códigos em 2 cadastros do SR Studio" in made.missing(made.items[0])
    made.set_codes(made.items[0], [LIRIO, BRISA])
    assert made.missing(made.items[0]) == ""


# ---- A aba ------------------------------------------------------------------------------------------------------
@pytest.fixture
def root():
    made = tk.Tk()
    made.geometry("1320x820")
    yield made
    made.destroy()


def pick(view, path) -> None:
    view.list.bank.ranked = lambda *_args: []
    view.choose_photo()
    next(child for child in view.winfo_children() if isinstance(child, tk.Toplevel)).from_file(str(path))


@needs_screen
def test_from_the_pasted_list_to_the_club(root, shop, monkeypatch, tmp_path):
    notes, asked, desk = [], [], {}
    monkeypatch.setattr(access, "note", lambda *args: notes.append(args))
    monkeypatch.setattr(club_list, "PhotoBank", lambda: Bank(False))
    monkeypatch.setattr(club_list_view.messagebox, "askyesno", lambda _title, text, **_kwargs: asked.append(text) or True)
    view = club_list_view.ClubListView(root, shop.data, shop.sender, desk=desk)
    view.text.insert("1.0", f"Bom dia\n{BRISA}\n{COKE} 8,99")
    view._wrote()
    view.read()
    _until(root, lambda: not view.list.busy and all(item.found for item in view.list.items) and view.list.items)
    _until(root, lambda: "Não usei: Bom dia" in view.note.cget("text"))
    assert view.send_button.instate(["disabled"])
    view.dates["end_day"][0].set(f"{date.today() + timedelta(days=3):%d/%m/%Y}")
    assert "só Santa Juliana" in view.when_note.cget("text")
    view.vars["club"].set("24,90")
    (tmp_path / "foto.png").write_bytes(picture())
    pick(view, tmp_path / "foto.png")
    view._next()
    assert view.item.codes[0].code == COKE and view.vars["club"].get() == "8,99" and "Falta a foto" in view.tree.set(view.item.id, "state")
    pick(view, tmp_path / "foto.png")
    assert "Mandar 2" in view.send_button.cget("text") and not shop.app.writes()
    view.send()
    _until(root, lambda: not view.list.busy and all(item.result for item in view.list.items))
    root.update()
    assert "Mandar 2 cadastros" in asked[0] and "Santa Juliana" in asked[0] and len(shop.app.records) == 2 and len(notes) == 2
    _until(root, lambda: "Pronto! 2 cadastros" in view.note.cget("text"))
    view.destroy()  # trocou de aba e voltou: a lista continua
    again = club_list_view.ClubListView(root, shop.data, shop.sender, desk=desk)
    assert "2 no Clube" in again.title.cget("text") and again.send_button.instate(["disabled"])
    again.another()
    assert again.writing and again.list.end_day == "" and not again.list.items


@needs_screen
def test_saying_no_sends_nothing_and_leaving_the_tab_does_not_stop_the_sending(root, shop, monkeypatch):
    monkeypatch.setattr(access, "note", lambda *_args: None)
    monkeypatch.setattr(club_list, "PhotoBank", Bank)
    desk = {}
    view = club_list_view.ClubListView(root, shop.data, shop.sender, desk=desk)
    view.list.items = listed(shop, f"{BRISA} 24,90\n{COKE} 8,99").items
    view.dates["end_day"][0].set(f"{date.today() + timedelta(days=3):%d/%m/%Y}")
    view.turn(writing=False)
    monkeypatch.setattr(club_list_view.messagebox, "askyesno", lambda *_args, **_kwargs: False)
    view.send()
    root.update()
    assert not shop.app.writes() and not view.list.busy
    monkeypatch.setattr(club_list_view.messagebox, "askyesno", lambda *_args, **_kwargs: True)
    view.send()
    _until(root, lambda: bool(view.list.current))
    view.destroy()
    again = club_list_view.ClubListView(root, shop.data, shop.sender, desk=desk)
    _until(root, lambda: not again.list.busy and len(shop.app.records) == 2)
    _until(root, lambda: "2 no Clube" in again.title.cget("text"))


@needs_screen
def test_the_access_ending_asks_to_enter_and_nothing_can_be_sent_twice_meanwhile(root, shop, monkeypatch):
    desk = {}
    view = club_list_view.ClubListView(root, shop.data, shop.sender, desk=desk)
    view.list.items = listed(shop, f"{COKE} 8,99").items
    view.dates["end_day"][0].set(f"{date.today() + timedelta(days=3):%d/%m/%Y}")
    view.turn(writing=False)
    monkeypatch.setattr(club_list_view.messagebox, "askyesno", lambda *_args, **_kwargs: True)
    shop.app.mode = "expired"
    view.send()
    _until(root, lambda: any(isinstance(child, tk.Toplevel) for child in view.winfo_children()))
    assert view.list.busy == "entrar" and view.send_button.instate(["disabled"]) and not shop.app.writes()
    view.destroy()
    again = club_list_view.ClubListView(root, shop.data, shop.sender, desk=desk)
    assert again.list.busy == "" and not again.send_button.instate(["disabled"])


def test_the_tab_is_in_the_menu_only_for_who_changes_prices():
    from srstudio.app.design import NAV_SECTIONS, PAGE_META
    from srstudio.app.turbo_posters import PAGE_PERMISSIONS
    assert "Clube SR" in dict(NAV_SECTIONS)["CRIAR"] and PAGE_META["Clube SR"][0] == "Mandar para o Clube" and PAGE_PERMISSIONS["Clube SR"] == "prices"
    assert any(step.target == "Clube SR" for step in tutorial_view.STEPS)
