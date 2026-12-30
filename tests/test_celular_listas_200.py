"""Beta 2.0: as listas de promoção pelo celular. O custo não pode aparecer em nada que vai para o servidor."""
from __future__ import annotations

import json
import os
from datetime import date, timedelta
from decimal import Decimal

import pytest
from openpyxl import Workbook
from test_montador_200 import BY_NAME, CATALOG, Club, Store

from srstudio.importers.photo_list import Reading
from srstudio.mobile import lists as module
from srstudio.mobile.jobs import JobWorker
from srstudio.mobile.lists import PhoneLists
from srstudio.posters.promo_list import Line, ListShelf, PromoList, Variant
from srstudio.products.ciss import Deal, Hit, Item
from srstudio.products.costs import CostBook
from srstudio.products.match import Memory
from srstudio.products.promo_data import PromoData

COST = "13.37"
GROUP = "a1b2c3d4e5f6"
needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
EAN = {name: ean for ean, name in CATALOG.values()}


class Ciss(Store):
    def __init__(self) -> None:
        super().__init__()
        self.cost, self.on, self.offers = Decimal(COST), True, {}

    def ready(self, now=None):
        return self.on

    def offer(self, code, name=""):
        code = next((key for key, (ean, _name) in CATALOG.items() if code in (key, ean)), "")
        return (Hit(code, CATALOG[code][0], CATALOG[code][1], True), self.offers.get(code)) if code else (None, None)


@pytest.fixture
def desk(tmp_path) -> PhoneLists:
    return PhoneLists(tmp_path, PromoData(Ciss(), Club(), Memory(tmp_path / "a.json")), CostBook(tmp_path / "products.sqlite3"))


def sheet(tmp_path, *rows):
    book = Workbook()
    for row in rows:
        book.active.append(row)
    path = tmp_path / "pedido.xlsx"
    book.save(path)
    return path


def job(what="lista", number=1, approved=False, kind="flyer", **params):
    base = {"campaign_id": f"sr:{what}", "city": "", "date": "", "note": GROUP}
    if kind == "photo":
        base = {"name": "Caderno", "code": f"SR:CADERNO:{GROUP}", "white": False}
    return {"id": f"00000000-0000-0000-0000-{number:012d}", "kind": kind, "params": {**base, **params}, "display_name": "Ana", "approved": approved}


def priced(desk, promo="18,90", club="") -> PromoList:
    code = BY_NAME["CAMPARI 998ML"]
    made = PromoList("fds", "2026-12-31", (date.today() + timedelta(days=9)).isoformat(), id=GROUP)
    line = Line("campari")
    line.fill([Variant(code, CATALOG[code][0], "CAMPARI 998ML", "20", COST)])
    line.promo, line.club = promo, club
    made.lines = [line]
    desk.shelf.save(made)
    return made


# ---- Lista ----------------------------------------------------------------------------
def test_scanned_products_become_a_list(desk, tmp_path):
    answer = desk.run(job(city="terca", date="31/12/2026 A 01/01/2027"), sheet(tmp_path, [EAN["CAMPARI 998ML"]], [EAN["TODDY 750G ORIGINAL"]], ["Paçoca Hem 750gr"], [EAN["CAMPARI 998ML"]]))
    assert answer == {"ok": True, "message": "3 produtos no Montador. Para escolher no PC: Paçoca Hem 750gr."}
    [(text, made)] = desk.take()
    assert text == "Ana mandou 3 produtos para a lista Terça Verde." and (made.id, made.campaign, made.start, made.end) == (GROUP, "terca", "2026-12-31", "2027-01-01")
    assert [line.ready for line in made.lines] == [True, True, False] and made.lines[0].last_price == "17.90"
    desk.run(job(number=2), sheet(tmp_path, [EAN["CAMPARI 998ML"]], [EAN["TODDY 370G"]]))  # segunda leva da mesma lista
    assert len(desk.take()[0][1].lines) == 4 and len(ListShelf(tmp_path / "listas").all()) == 1 and desk.take() == []


def test_the_open_list_is_the_one_that_changes(desk, tmp_path):
    open_now = priced(desk)
    desk.run(job(), sheet(tmp_path, [EAN["TODDY 370G"]]))
    [(_text, made)] = desk.take(open_now)
    assert made is open_now and len(open_now.lines) == 2


def test_without_the_ciss_the_names_wait(desk, tmp_path):
    desk.data.link.on = False
    answer = desk.run(job(), sheet(tmp_path, ["Campari 998ml"]))
    assert answer["ok"] and "precisa entrar no CISS" in answer["message"]
    assert [(line.text, line.ready) for line in desk.take()[0][1].lines] == [("Campari 998ml", False)]


def test_the_notebook_photos_go_to_the_same_list(desk, tmp_path, monkeypatch):
    readings = [Reading(title="31 a 01/01", items=["Campari 998ml"], doubts=[]), Reading(title="", items=["Toddy 370g", "Rei Café"], doubts=["Rei Café"])]
    monkeypatch.setattr(module, "read_photo", lambda _file, _key: readings.pop(0))
    assert desk.run(job(kind="photo"), tmp_path / "foto.jpg")["ok"]
    assert "Confira a leitura de: Rei Café" in desk.run(job(kind="photo", number=2), tmp_path / "foto.jpg")["message"]
    assert len(desk.take()) == 2 and len(desk.shelf.all()[0].lines) == 3


# ---- Preço e aprovação ----------------------------------------------------------------------
def test_prices_from_the_phone_are_checked_and_the_cost_is_not_told(desk, tmp_path):
    made = priced(desk, "")
    key = made.lines[0].id
    answer = desk.run(job("precos"), sheet(tmp_path, [key, "12,5", "", "2"], ["outra", "1,00", "", ""]))
    assert answer["message"] == "1 preço colocado. Confira: CAMPARI 998ML: abaixo do custo."
    [(text, back)] = desk.take()
    assert "colocou os preços" in text and (back.lines[0].promo, back.lines[0].limit) == ("12,50", "2")
    assert "Tudo certo" in desk.run(job("precos", 2), sheet(tmp_path, [key, "18.9", "17,90", ""]))["message"]
    desk.take()
    assert not desk.run(job("precos", 3), sheet(tmp_path, [key, "abc", "", ""]))["ok"]


def test_who_approves_approves_what_was_seen(desk, tmp_path):
    made = priced(desk)
    assert "não inclui aprovar" in desk.run(job("aprovar", date=made.mark), None)["message"]
    assert "mudou" in desk.run(job("aprovar", approved=True, date="velho"), None)["message"]
    assert desk.run(job("aprovar", approved=True, date=made.mark), None)["ok"]
    assert "aprovou" in desk.take()[0][0]
    back = desk.shelf.all()[0]
    assert back.approval.startswith("Ana, ") and desk.board()["lists"][0]["state"] == "aprovada"
    back.lines[0].promo = "17,90"
    assert back.approval == ""  # mudou o preço: precisa aprovar de novo
    desk.run(job("aprovar", 2, approved=True, date=made.mark), None)
    assert "a lista mudou aqui no PC" in desk.take(back)[0][0] and back.approval == ""


def test_a_list_without_price_is_not_approved(desk):
    made = priced(desk, "")
    assert "Falta preço" in desk.run(job("aprovar", approved=True, date=made.mark), None)["message"]
    assert "não está mais no PC" in desk.run(job("aprovar", approved=True, note="ffffffffffff"), None)["message"]


# ---- Gôndola -----------------------------------------------------------------------------------
def test_the_shelf_price_is_checked(desk, tmp_path):
    today = date.today()
    desk.data.link.offers[BY_NAME["TODDY 370G"]] = Deal(today, today, Decimal("15.00"))
    rows = [[EAN["CAMPARI 998ML"], "18,90"], [EAN["TODDY 370G"], "15,00"], [EAN["CELEBRATE 660ML"], ""], ["7899999999999", "1,00"]]
    answer = desk.run(job("gondola"), sheet(tmp_path, *rows))
    assert answer["message"] == ("1 diferente. CAMPARI 998ML: 18,90, certo 20,00. 1 certo. CELEBRATE 660ML: 20,00. 1 não achei no CISS. Os errados estão em Loja toda, prontos para imprimir.")
    picked = []
    assert "conferiu a gôndola" in desk.take(None, picked.extend)[0][0] and picked == [BY_NAME["CAMPARI 998ML"]]


# ---- O quadro ------------------------------------------------------------------------------------
def test_the_board_never_has_the_cost(desk, tmp_path, monkeypatch):
    priced(desk, "12,50")
    desk.costs.refresh([Item("9", "CAFE", Decimal("19.90"), Decimal(COST), True)], "loja")
    desk.ended = ("ARROZ 5KG",)
    board = desk.board()
    row = board["lists"][0]["lines"][0]
    assert row["note"] == "abaixo do custo" and row["retail"] == "20,00" and board["ended"] == ["ARROZ 5KG"] and board["montador"] == 1
    said = json.dumps(board, ensure_ascii=False)
    assert "13,37" not in said and "13.37" not in said and '"cost"' not in said and '"margin"' not in said
    monkeypatch.setattr(desk, "_make_board", lambda: pytest.fail("nada mudou"))
    assert desk.board() is board


def test_every_answer_is_free_of_the_cost(desk, tmp_path):
    made = priced(desk, "")
    said = [desk.run(job(), sheet(tmp_path, [EAN["CAMPARI 998ML"]])), desk.run(job("precos", 2), sheet(tmp_path, [made.lines[0].id, "13,40", "13,00", ""])), desk.run(job("gondola", 3), sheet(tmp_path, [EAN["CAMPARI 998ML"], "1,00"]))]
    assert all(answer["ok"] for answer in said) and "13,37" not in str(said) and "13.37" not in str(said)


def test_a_big_board_fits_the_server(desk):
    for number in range(5):
        made = PromoList("fds", "2026-12-31", "2099-01-01", id=f"{number:012x}")
        for index in range(200):
            line = Line("x")
            line.fill([Variant(str(index), "", "PRODUTO COM NOME COMPRIDO PARA OCUPAR ESPACO NO QUADRO DA LOJA 500G", "20", COST)])
            made.lines.append(line)
        desk.shelf.save(made)
    board = desk.board()
    assert 0 < len(board["lists"]) < 5 and len(json.dumps(board, ensure_ascii=False).encode()) <= module.LARGEST


def test_the_board_goes_with_the_options_only_when_it_changes(desk):
    sent = []

    class Relay:
        def call(self, _method, path, data, _instance, explain=False):
            sent.append((path, data))
            return {"job": None}
    worker = JobWorker(options=lambda: {"campaigns": [1]}, local=desk)
    worker.poll(Relay(), "pc")
    worker.poll(Relay(), "pc")
    priced(desk)
    worker.poll(Relay(), "pc")
    assert [data.get("options", {}).get("campaigns") for _path, data in sent] == [[1], None, [1]] and sent[0][1]["fresh"] and "fresh" not in sent[2][1]
    assert len(sent[2][1]["options"]["lists"]) == 1


def test_the_flyer_orders_keep_going_to_the_studio(desk):
    assert not desk.handles({"kind": "flyer", "params": {"campaign_id": "terca-verde"}}) and not desk.handles({"kind": "photo", "params": {"code": "789"}})
    assert desk.handles(job()) and desk.handles(job(kind="photo"))
    assert not desk.run(job("outra-coisa"), None)["ok"]


@needs_screen
def test_the_open_montador_shows_what_arrived(tmp_path, desk):
    import tkinter as tk

    from srstudio.app.builder_view import BuilderView
    root, memory = tk.Tk(), {}
    try:
        view = BuilderView(root, tmp_path, desk.data, desk=memory)
        desk.run(job(), sheet(tmp_path, [EAN["CAMPARI 998ML"]]))
        view.phone_changed([made for _text, made in desk.take(memory["list"])])
        root.update()
        assert view.made.id == GROUP and view.table.winfo_manager() and len(view.tree.get_children()) == 1
        desk.run(job("precos", 2), sheet(tmp_path, [view.made.lines[0].id, "18,90", "", ""]))
        view.phone_changed([made for _text, made in desk.take(memory["list"])])
        assert view.tree.set(view.made.lines[0].id, "promo") == "18,90"
    finally:
        root.destroy()


# ---- Beta 2.01: as partes da planilha e as cervejas da última -----------------------------------
def test_each_product_goes_to_the_part_chosen_on_the_phone(desk, tmp_path):
    answer = desk.run(job(city="segunda"), sheet(tmp_path, [EAN["CAMPARI 998ML"], "cervejas", "18,90", "17.9", "6CX"], [EAN["TODDY 370G"], "limpeza"], [EAN["TODDY 750G ORIGINAL"], "inventada"], [EAN["CELEBRATE 660ML"]]))
    assert answer["ok"]
    [(_text, made)] = desk.take()
    assert [(row.block, row.promo, row.club, row.limit) for row in made.lines] == [("cervejas", "18,90", "17,90", "6CX"), ("limpeza", "", "", ""), ("", "", "", ""), ("", "", "", "")]
    assert "Ana mandou 4 produtos" in made.phone
    [row] = [row for row in desk.board()["lists"] if row["id"] == GROUP]
    assert row["campaign"] == "segunda" and [line["part"] for line in row["lines"]] == ["Limpeza", "Economia", "Economia", "Cervejas"]


def test_the_notebook_photo_carries_the_part(desk, tmp_path, monkeypatch):
    monkeypatch.setattr(module, "read_photo", lambda _file, _key: Reading(title="", items=["Campari 998ml"], doubts=[]))
    code = f"SR:CADERNO:{GROUP}:00"
    assert len(code) <= 30 and desk.run(job(kind="photo", code=code), tmp_path / "foto.jpg")["ok"]
    [(_text, made)] = desk.take()
    assert (made.campaign, made.lines[0].block) == ("segunda", "limpeza")


def test_the_board_offers_the_beers_of_the_last_promotion_without_the_cost(desk):
    assert desk.board()["beers"] == {}
    made = priced(desk, "18,90", "17,90")
    made.lines[0].name, made.lines[0].limit = "CERVEJA CAMPARI LT", "6CX"
    desk.shelf.save(made)
    board = desk.board()
    assert board["beers"]["rows"] == [{"code": EAN["CAMPARI 998ML"], "name": "CERVEJA CAMPARI LT", "promo": "18,90", "club": "17,90", "limit": "6CX"}] and board["beers"]["where"].startswith("Fim de Semana, 31/12")
    parts = {row["id"]: [part["name"] for part in row.get("parts", [])] for row in board["campaigns_list"]}
    assert parts["segunda"] == ["Limpeza", "Economia", "Cervejas"] and parts["terca"] == [] and parts["fds"] == ["Fim de Semana", "Cervejas"]
    assert "13,37" not in json.dumps(board) and "13.37" not in json.dumps(board)
