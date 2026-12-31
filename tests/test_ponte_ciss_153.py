"""Beta 1.53: preço e custo direto do CISS pelas Ferramentas SR, com um site de mentira que responde no mesmo formato."""
from __future__ import annotations

import gc
import json
import os
import re
import threading
from datetime import datetime, timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from srstudio.core.models import Product
from srstudio.diagnostics import backup
from srstudio.posters.legacy_bridge import LegacyPosterBridge
from srstudio.products import ciss
from srstudio.products.ciss import CissError, CissLink, Item, NeedLogin, Refused, clean_address, expiry
from srstudio.products.costs import GREENS, OFFERS, Cost, CostBook, CostReport
from srstudio.products.greens import GreensBook
from srstudio.products.greens_catalog import CATALOG
from srstudio.products.live import LiveShelf, refresh_offers
from srstudio.products.shelf import ShelfBook

SRC = Path(__file__).resolve().parents[1] / "src" / "srstudio"
needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
PASSWORD = "senha-de-teste-123"
# código interno → (código de barras, nome, preço, custo)
STORE = {"900130": ("1368", "V BANANA PRATA", 5.89, 3.1), "15035": ("2001", "V TOMATE MADURO", 5.94, 0), "62311": ("2002", "V REPOLHO PICADO", 2.999, 1.5),
         "24002": ("7898929590664", "MOLHO DE TOMATE DEZ 300G ERVAS FINAS", 5.87, 1.817083), "1368": ("7890000000017", "VASSOURA PIACAVA", 19.9, 12),
         "555": ("7890000000024", "V CAMBUCI", 9.5, 4), "777": ("7890000000031", "CAFE PILAO 500G", 18.9, 14.2)}


class Site:
    """O site de mentira. ``mode`` muda a resposta das consultas."""

    def __init__(self) -> None:
        self.mode, self.asked, self.store = "", [], dict(STORE)
        self.promo, self.others, self.off = {}, {}, set()  # promoção cadastrada, outros códigos de barras e inativos
        self.chains, self.units = {}, set()  # número da cadeia de preço → (nome, códigos internos); os que não são por quilo
        site = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args) -> None:
                pass

            def _answer(self, status: int, body: object = b"", **headers: str) -> None:
                raw = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key.replace("_", "-"), value)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _handle(self) -> None:
                url, body = urlsplit(self.path), self.rfile.read(int(self.headers.get("Content-Length") or 0))
                site.asked.append((self.command, url.path, self.headers.get("Cookie") or "", body.decode("utf-8", "replace")))
                if url.path == "/entrar":
                    form = parse_qs(body.decode())
                    good = form["usuario"] == ["lucas"] and form["senha"] == [PASSWORD]
                    return self._answer(303, Location="/", Set_Cookie="sr_acesso=abc.def; HttpOnly; Path=/") if good else self._answer(200, b"<form>errado</form>")
                if self.headers.get("Cookie") != "sr_acesso=abc.def" or site.mode == "expired":
                    return self._answer(401, {"erro": "Entre de novo"})
                if site.mode == "redirect":
                    return self._answer(302, Location="http://example.com/")
                if site.mode in ("403", "500"):
                    return self._answer(int(site.mode), b"nada")
                if site.mode == "html":
                    return self._answer(200, b"<html></html>")
                if site.mode == "erro":
                    return self._answer(200, {"erro": "CISS fora do ar"})
                if url.path.endswith("/buscar") and (site.mode == "400" or site.mode == "odd" and re.search(r"[^\w ]", parse_qs(url.query)["q"][0])):
                    return self._answer(400, {"erro": "busca invalida"})
                if url.path == "/api/buscar":  # a consulta por código, no formato visto em 30/12/2026
                    asked = parse_qs(url.query)["q"][0].lstrip("0")
                    rows = [{"codigo": int(code), "produto_pai": int(code), "descricao": name, "ean": ean, "embalagem": "KG", "inativo": code in site.off, "bloqueado_venda": False,
                             "bateu": "código de barras", "lojas": [{"loja": "Santa Juliana", "preco": price, "promo": site.promo.get(code), "estoque": 1.5}]}
                            for code, (ean, name, price, _cost) in site.store.items() if asked in (code, ean) or asked in site.others.get(code, ())]
                    return self._answer(200, {"produtos": rows, "mais": False, "como": "numero"})
                if url.path.endswith("/buscar"):
                    words = parse_qs(url.query)["q"][0].upper().split()
                    rows = [{"sub": int(code), "ean": ean, "descricao": name, "inativo": False} for code, (ean, name, *_rest) in site.store.items()
                            if words[0].lstrip("0") in (code, ean) or all(word in name for word in words)]
                    return self._answer(200, {"produtos": rows})
                if url.path == "/api/promocao/ciss":
                    return self._answer(200, self._chains(body))
                rows = {}
                for number, code in enumerate(map(str, json.loads(body)["subs"])):
                    ean, name, price, cost = site.store.get(code, ("", f"V {CATALOG[code][0]}", 4.5, 2) if code in CATALOG else ("", "", None, None))
                    if name and not (site.mode == "half" and number % 2):
                        here = {"preco": price, "custo": cost, "promo": None, "fila": None}
                        if site.mode == "no-price":
                            here.pop("preco")
                        rows[code] = {"sub": int(code), "descricao": name, "inativo": False, "kg": code not in site.units, "lojas": {"2": here}}
                self._answer(200, {"produtos": rows, "lojas": {} if site.mode == "no-store" else {"2": "Santa Juliana"}, "aviso_pct": 40})

            def _chains(self, body: bytes) -> dict:
                """A conferência da planilha, no formato visto em 31/12/2026."""
                from io import BytesIO

                from openpyxl import load_workbook
                lines, seen = [], {}
                for number, (typed, name, price) in enumerate(load_workbook(BytesIO(body)).active.iter_rows(min_row=3, values_only=True), 3):
                    assert price == .01 and name
                    code = next((code for code, (ean, *_rest) in site.store.items() if str(typed) in (code, ean) and (len(str(typed)) >= 8 or site.store[code][1] == name)), "")
                    row = {"linha": number, "planilha": name, "codigo": str(typed), "situacao": "aviso" if code else "fora", "promo": price}
                    if code:
                        row |= {"sub": int(code), "barras": site.store[code][0], "ciss": site.store[code][1], "inativo": code in site.off}
                        if chain := next((key for key, (_name, codes) in site.chains.items() if code in codes), None):
                            row |= {"id_cadeia": chain, "cadeia": site.chains[chain][0]}
                            seen.setdefault(chain, []).append(code)
                    lines.append(row)
                return {"loja": "Santa Juliana", "linhas": lines, "csv": "", "cadeias": [
                    {"id": key, "nome": site.chains[key][0], "pode_toda": True, "outros": [{"sub": int(code), "barras": site.store[code][0], "codigo": site.store[code][0], "nome": site.store[code][1], "custo": 1}
                                                                                         for code in site.chains[key][1] if code not in codes]} for key, codes in seen.items()]}

            do_GET = do_POST = _handle

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def site(monkeypatch):
    gc.disable()  # o site roda em outras threads: a memória das janelas é recolhida pelo conftest, na principal
    made = Site()
    monkeypatch.setattr(ciss, "_ALLOWED", {key: (method, made.port, path) for key, (method, _port, path) in ciss._ALLOWED.items()})
    yield made
    made.server.shutdown()
    made.server.server_close()
    gc.enable()


@pytest.fixture
def link(site, tmp_path) -> CissLink:
    made = CissLink(tmp_path / "ciss.json")
    made.login("127.0.0.1", " lucas ", PASSWORD)
    site.asked.clear()
    return made


@pytest.fixture
def costs(tmp_path) -> CostBook:
    return CostBook(tmp_path / "products.sqlite3")


@pytest.fixture(autouse=True)
def _no_office(monkeypatch):
    monkeypatch.setattr(LegacyPosterBridge, "windows_available", staticmethod(lambda: False))


# ---- A trava ------------------------------------------------------------------
def test_the_program_only_knows_these_requests_and_none_of_them_writes():
    assert {key: (method, path) for key, (method, _port, path) in ciss._ALLOWED.items()} == {
        "login": ("POST", "/entrar"), "search": ("GET", "/api/precos-lojas/ceasa/buscar"), "prices": ("POST", "/api/precos-lojas/ceasa/conferir"),
        "lookup": ("GET", "/api/buscar"), "history": ("GET", "/api/historico/produto"),  # estas duas: Beta 2.0, também só leitura
        "chains": ("POST", "/api/promocao/ciss")}  # Beta 2.12: a conferência da planilha; quem grava é o ".../ciss/criar", que não existe aqui
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert not re.search(r"ceasa/mandar|precos-lojas/mandar|ciss/criar|promocao/escrita/", text), path
        assert "/api/precos-lojas" not in text or path.name == "ciss.py", path
    for name in ("products/ciss.py", "products/live.py", "app/ciss_login.py"):  # o endereço da loja não vai para o GitHub
        assert not re.search(r"\d+\.\d+\.\d+\.\d+", (SRC / name).read_text(encoding="utf-8")), name


def test_every_query_is_for_santa_juliana(link, site):
    link.prices(["900130", "0015035", "abc", "", "0"])
    assert [json.loads(body) for _method, _path, _cookie, body in site.asked] == [{"lojas": [2], "subs": [900130, 15035]}]


@pytest.mark.parametrize("text", ["8.8.8.8", "example.com", "http://sr.evil.com.br/entrar", "", "http://", "::1", "123", "a b"])
def test_the_password_never_goes_outside_the_store(text, site, tmp_path):
    with pytest.raises(ValueError, match="endereço"):
        CissLink(tmp_path / "x.json").login(text, "lucas", PASSWORD)
    assert not site.asked


def test_the_address_can_be_pasted_from_the_browser():
    assert clean_address(" http://192.168.0.9:8005/entrar?volta=/ ") == "192.168.0.9" and clean_address("10.0.0.2:8005") == "10.0.0.2"
    assert clean_address("SERVIDOR-API") == "servidor-api"


# ---- O acesso ---------------------------------------------------------------------
def test_the_password_is_not_kept_and_the_access_lasts_until_four(link, tmp_path):
    text = (tmp_path / "ciss.json").read_text(encoding="utf-8")
    assert PASSWORD not in text and json.loads(text)["user"] == "lucas" and PASSWORD not in repr(vars(link))
    assert expiry(datetime(2026, 12, 29, 8)) == datetime(2026, 12, 30, 4) and expiry(datetime(2026, 12, 30, 2)) == datetime(2026, 12, 30, 4)
    again = CissLink(tmp_path / "ciss.json")
    assert again.ready() and not again.ready(datetime.now() + timedelta(days=1)) and again.prices(["777"])
    assert "ciss.json" in backup.SECRET and all("ciss.json" not in source.items for source in backup.sources().values())
    data = json.loads(text) | {"until": "2026-01-01T04:00:00"}
    (tmp_path / "ciss.json").write_text(json.dumps(data), encoding="utf-8")
    old = CissLink(tmp_path / "ciss.json")
    assert not old.ready() and old.user == "lucas" and "abc.def" not in (tmp_path / "ciss.json").read_text(encoding="utf-8")


def test_a_wrong_password_keeps_what_was_there(site, link, tmp_path):
    with pytest.raises(NeedLogin, match="não conferem"):
        link.login("127.0.0.1", "outra", "errada")
    assert link.user == "lucas" and link.ready()
    fresh = CissLink(tmp_path / "novo.json")
    with pytest.raises(NeedLogin):
        fresh.login("127.0.0.1", "lucas", "errada")
    assert not fresh.ready() and not (tmp_path / "novo.json").exists()
    with pytest.raises(NeedLogin):
        fresh.prices(["777"])


def test_an_access_that_ended_on_the_site_asks_again(link, site, tmp_path):
    site.mode = "expired"
    with pytest.raises(NeedLogin, match="venceu"):
        link.prices(["777"])
    assert not link.ready() and "abc.def" not in (tmp_path / "ciss.json").read_text(encoding="utf-8")


# ---- As respostas -------------------------------------------------------------------
def test_prices_come_in_cents(link):
    items = link.prices(["62311", "24002", "15035"])
    assert (items["62311"].retail, items["24002"].cost, items["15035"].cost) == (Decimal("3.00"), Decimal("1.82"), Decimal("0.00"))


def test_a_scale_code_with_two_digits_is_found(link, site):
    """30/12: o código 86, da asa de frango, está certo no CISS e o programa não achava: só procurava com três dígitos ou mais."""
    site.store["901723"] = ("86", "A ASA FRANGO KG", 19.87, 11.2)
    site.store["865"] = ("7890000000999", "SABAO 865", 3, 2)
    assert [(hit.code, hit.ean) for hit in link.search("86")] == [("901723", "86")]
    assert link.offer("86")[0].name == "A ASA FRANGO KG" and link.offer("86", "ASA DE FRANGO")[0].code == "901723"
    assert link.search("8") == [] and link.search("0") == []
    site.others["777"] = ("7891234567895",)  # um dos outros códigos do mesmo produto
    assert [(hit.code, hit.ean) for hit in link.search("7891234567895")] == [("777", "7891234567895")]


def test_short_code_of_two_products_asks_which(link, site):
    site.store["86"] = ("7890000000048", "SABONETE 90G", 2.5, 1)
    site.store["901723"] = ("86", "A ASA FRANGO KG", 19.87, 11.2)
    assert {hit.code for hit in link.search("86")} == {"86", "901723"} and link.offer("86") == (None, None)
    assert link.offer("86", "ASA DE FRANGO")[0].code == "901723"


def test_a_text_the_search_refuses_is_only_not_found(link, site, tmp_path):
    """30/12, 14:29: no Montador, um texto que as Ferramentas SR recusaram (400) virava erro."""
    site.mode = "odd"
    assert [hit.code for hit in link.search("cafe, 500g*")] == ["777"]  # tenta de novo só com as palavras
    site.mode = "400"
    assert link.search("cafe pilao") == []
    with pytest.raises(Refused):
        link._ask("search", query={"q": "cafe"})
    with pytest.raises(CissError):  # entrar continua exigindo uma consulta que funcione
        CissLink(tmp_path / "outro.json").login("127.0.0.1", "lucas", PASSWORD)
    site.mode = "500"
    with pytest.raises(CissError):
        link.search("cafe pilao")


@pytest.mark.parametrize("mode", ["403", "500", "html", "erro", "half", "no-price", "no-store"])
def test_a_bad_answer_changes_nothing(mode, link, site, costs, tmp_path):
    live, book = LiveShelf(link, costs), GreensBook(tmp_path / "verduras.json")
    live.refresh(book)
    before, at = costs.shelf(), live.at
    site.mode, site.store["900130"] = mode, ("1368", "V BANANA PRATA", 1.0, 1)
    with pytest.raises(CissError):
        live.refresh(book)
    assert costs.shelf() == before and live.at == at


def test_a_redirect_is_not_followed(link, site):
    site.mode = "redirect"
    with pytest.raises(NeedLogin):
        link.search("banana")


def test_without_the_store_network_the_message_says_so(link, site):
    site.server.shutdown()
    site.server.server_close()
    with pytest.raises(CissError, match="rede da loja"):
        link.prices(["777"])
    assert link.ready()  # a rede caiu, o acesso não


# ---- Verduras --------------------------------------------------------------------------
def test_the_produce_tab_works_without_any_pdf(link, site, costs, tmp_path):
    book, live, shelves = GreensBook(tmp_path / "verduras.json"), LiveShelf(link, costs), ShelfBook(costs)
    assert live.refresh(book) == (len(CATALOG), 0)
    rows = {row.code: row for row in book.rows(shelves)}
    assert len(rows) == len(CATALOG) and rows["900130"].price == Decimal("5.89") and not any(row.changed for row in rows.values())
    site.store["900130"] = ("1368", "V BANANA PRATA", 6.49, 9)
    assert live.refresh(book)[1] == 1
    assert [row.code for row in book.rows(shelves) if row.changed] == ["900130"]
    site.store["900130"] = ("1368", "V BANANA PRATA", 6.49, 8)
    live.refresh(book)  # nova consulta, sem cartaz ainda: continua avisando
    changed = [row for row in book.rows(shelves) if row.changed]
    assert [(row.code, row.before) for row in changed] == [("900130", Decimal("5.89"))]
    book.mark_printed([("900130", Decimal("6.49"))])
    assert not any(row.changed for row in book.rows(shelves)) and live.at == shelves.report_at


def test_a_product_that_was_missing_enters_once_and_stays(link, site, costs, tmp_path):
    book, live, shelves = GreensBook(tmp_path / "verduras.json"), LiveShelf(link, costs), ShelfBook(costs)
    live.refresh(book)
    at = live.at
    found = live.search("cambuci")
    assert [(row.code, row.retail) for row in found] == [("555", Decimal("9.50"))]
    live.keep("555")
    book.pick("555", True)
    assert live.at == at and "555" in {row.code for row in book.rows(shelves)}
    site.store["555"] = ("7890000000024", "V CAMBUCI", 8, 4)
    live.refresh(book)
    assert {row.code: row.price for row in book.rows(shelves)}["555"] == Decimal("8.00")
    book.pick("900130", False)
    site.asked.clear()
    live.refresh(book)
    assert all("900130" not in body for *_rest, body in site.asked)


def test_the_cost_never_reaches_the_produce_tab(link, costs):
    live = LiveShelf(link, costs)
    assert {name for name in dir(live) if not name.startswith("_")} == {"at", "keep", "link", "refresh", "search"}
    assert not hasattr(live.search("cambuci")[0], "cost")


# ---- PDF e consulta juntos ---------------------------------------------------------------
def test_an_older_pdf_does_not_undo_the_query_but_brings_the_rest(costs):
    costs.apply(CostReport([Cost("1", "A", Decimal(1), Decimal(2), Decimal("1.5"), section="HORTIFRUTI / FRUTAS")], "2026-12-20T08:00:00"))
    costs.refresh([Item("1", "A", Decimal(3), Decimal(1), True)], GREENS, made="2026-12-29T09:00:00")
    assert costs.of(Product(code="1", price="9")).wholesale == Decimal("1.5") and costs.shelf()[0].section == "HORTIFRUTI / FRUTAS"
    costs.apply(CostReport([Cost("1", "A", Decimal(1), Decimal(2), Decimal("1.4")), Cost("2", "B", Decimal(1), Decimal(7), Decimal(0))], "2026-12-29T08:00:00"))
    assert {row.code: row.retail for row in costs.shelf()} == {"1": Decimal(3), "2": Decimal(7)} and costs.of(Product(code="1")).wholesale == Decimal("1.4")
    with pytest.raises(ValueError, match="mais antigo"):
        costs.apply(CostReport([Cost("1", "A", Decimal(1), Decimal(2), Decimal(1))], "2026-12-28T08:00:00"))


def test_a_database_from_before_keeps_its_date(tmp_path):
    import sqlite3
    path = tmp_path / "antigo.sqlite3"
    with sqlite3.connect(path) as con:
        con.executescript("""CREATE TABLE costs(code TEXT PRIMARY KEY, name TEXT NOT NULL, cost TEXT NOT NULL, retail TEXT NOT NULL, wholesale TEXT NOT NULL,
            active INTEGER NOT NULL, report_at TEXT NOT NULL);
            INSERT INTO costs VALUES('1','A','1.00','2.00','0',1,'2026-12-28T17:38:21');""")
    con.close()
    for _again in range(2):
        book = CostBook(path)
        assert book.report_at == ShelfBook(book).report_at == "2026-12-28T17:38:21" and len(book) == 1


def test_an_offer_update_does_not_touch_the_produce_date(costs):
    costs.apply(CostReport([Cost("1", "A", Decimal(1), Decimal(2), Decimal(1))], "2026-12-28T08:00:00"))
    costs.refresh([Item("9", "Z", Decimal(3), Decimal(1), True)], OFFERS)
    assert ShelfBook(costs).report_at == costs.report_at == "2026-12-28T08:00:00"


# ---- Ofertas ----------------------------------------------------------------------------
def test_the_sheet_barcode_finds_the_cost(link, costs):
    molho = Product(code="7898929590664", original_name="MOLHO DEZ ERVAS", price="1,50")
    banana = Product(code="1368", original_name="BANANA PRATA", price="2,99")  # é também o código interno da vassoura
    vassoura = Product(code="1368", original_name="VASSOURA PIAÇAVA", price="15,00")
    cafe = Product(code="777", original_name="CAFÉ PILÃO", price="16,99")
    lost = Product(code="7891111111111", original_name="NÃO EXISTE", price="1,00")
    other = Product(code="555", original_name="SABÃO EM PÓ", price="1,00")  # o código é de outro produto
    no_code = Product(original_name="SEM CÓDIGO", price="1,00")
    tomate = Product(code="15035", original_name="TOMATE", price="0,10")
    products = [molho, banana, vassoura, cafe, lost, other, no_code, tomate]
    said = []
    result = refresh_offers(link, costs, products, said.append)
    assert (result.found, result.without_cost) == (5, 1) and set(result.unknown) == {"NÃO EXISTE", "SABÃO EM PÓ", "SEM CÓDIGO"} and said
    assert [costs.of(item).cost for item in (molho, banana, vassoura, cafe)] == [Decimal("1.82"), Decimal("3.10"), Decimal("12.00"), Decimal("14.20")]
    assert costs.of(other) is None or costs.of(other).name != "V CAMBUCI"
    assert [loss.name for loss in costs.losses(products)] == ["MOLHO DEZ ERVAS", "BANANA PRATA"] and costs.of(tomate) is None


def test_the_wholesale_report_already_has_the_internal_code(link, site, costs):
    refresh_offers(link, costs, [Product(code="1368", original_name="NOME QUALQUER", source="atacado_report_782", wholesale_price="10,00")])
    assert [path for _method, path, *_rest in site.asked] == ["/api/precos-lojas/ceasa/conferir"] and costs.of(Product(code="1368")).name == "VASSOURA PIACAVA"


def test_offers_are_all_or_nothing(link, site, costs):
    ready = link.search

    def fail(text):
        if text == "777":
            raise CissError("caiu")
        return ready(text)
    link.search = fail
    with pytest.raises(CissError):
        refresh_offers(link, costs, [Product(code="7898929590664", original_name="MOLHO"), Product(code="777", original_name="CAFE PILAO")])
    assert len(costs) == 0 and not costs.updated_at(OFFERS)


# ---- Telas --------------------------------------------------------------------------------
def _until(root, ready, seconds: float = 8) -> None:
    import time
    end = time.monotonic() + seconds
    while not ready():
        assert time.monotonic() < end, "a tela não terminou"
        root.update()
        time.sleep(.01)


@needs_screen
def test_the_tab_asks_the_login_and_goes_on_alone(site, costs, tmp_path):
    import tkinter as tk

    from srstudio.app.ciss_login import CissLoginWindow
    from srstudio.app.greens_view import GreensView
    root, desk = tk.Tk(), {}
    try:
        root.geometry("1200x760")
        link = CissLink(tmp_path / "ciss.json")
        view = GreensView(root, tmp_path, ShelfBook(costs), desk=desk, live=LiveShelf(link, costs))
        root.update()
        picker = view.picker
        assert "Atualizar do CISS" in picker._nothing()
        picker.update_from_ciss()
        window = next(child for child in picker.winfo_children() if isinstance(child, CissLoginWindow))
        window.close()
        assert not picker.busy  # desistir devolve a tela
        picker.update_from_ciss()
        window = next(child for child in picker.winfo_children() if isinstance(child, CissLoginWindow))
        for key, value in (("address", "127.0.0.1"), ("user", "lucas"), ("password", "errada")):
            window.vars[key].set(value)
        window.enter()
        _until(root, lambda: not window.busy)
        assert "não conferem" in window.status.cget("text") and not window.vars["password"].get()
        window.vars["password"].set(PASSWORD)
        window.enter()
        _until(root, lambda: not picker.busy)
        assert len(picker.greens) == len(CATALOG) and picker.title.cget("text").startswith("CISS, ") and picker.mode == "all" and not picker.marks
        picker._toggle("15035")
        site.store["900130"] = ("1368", "V BANANA PRATA", 6.49, 3)
        picker.update_from_ciss()
        _until(root, lambda: not picker.busy)
        assert picker.marks == {"15035", "900130"} and picker.mode == "changed"  # a marca da pessoa fica
        picker.choose_mode("others")
        picker.search.set("cambuci")
        _until(root, lambda: picker.tree.exists("555"))
        picker.include("555")
        assert "555" in picker.marks and picker._item("555").price == Decimal("9.50")
    finally:
        root.destroy()


@needs_screen
def test_a_failure_keeps_the_last_prices_on_the_screen(link, site, costs, tmp_path, monkeypatch):
    import tkinter as tk

    from srstudio.app import greens_view
    warned = []
    monkeypatch.setattr(greens_view.messagebox, "showwarning", lambda *args, **_kwargs: warned.append(args[1]))
    LiveShelf(link, costs).refresh(GreensBook(tmp_path / "verduras.json"))
    root = tk.Tk()
    try:
        view = greens_view.GreensView(root, tmp_path, ShelfBook(costs), live=LiveShelf(link, costs))
        root.update()
        title = view.picker.title.cget("text")
        site.mode = "500"
        view.picker.update_from_ciss()
        _until(root, lambda: warned)
        assert "continuam os últimos preços" in warned[0] and view.picker.title.cget("text") == title and len(view.picker.greens) == len(CATALOG)
    finally:
        root.destroy()
