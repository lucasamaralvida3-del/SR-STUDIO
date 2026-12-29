"""Beta 2.0: o preço do Clube, lido de um site de mentira que responde como o do aplicativo da loja."""
from __future__ import annotations

import gc
import re
import threading
from datetime import datetime
from decimal import Decimal
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest

from srstudio.products import club
from srstudio.products.ciss import CissError, NeedLogin
from srstudio.products.club import ClubLink, ClubPrice, Discount

SRC = Path(__file__).resolve().parents[1] / "src" / "srstudio"
PASSWORD = "senha-de-teste-456"
FORM = b'<form method="post"><input type="hidden" name="token" value="t0k"><input type="email" name="admin[email]"><input type="password" name="admin[password]"></form>'
LIST = """<table><tr><th>ID</th><th>NOME</th><th>C\u00d3DIGO</th><th>PRE\u00c7O</th><th>PROMO</th><th>STATUS</th></tr>
<tr><td>#777</td><td>CAFE PILAO 1KG</td><td>17890000000031</td><td>R$ 40,00</td><td>R$ 35,00</td><td><a href="/admin/discounts/change-status/777">Ativo</a></td></tr>
<tr><td>#183969</td><td>CAFE PILAO 500G</td><td>7890000000031</td><td>R$ 18,90</td><td>R$ 14,99</td><td><a href="/admin/discounts/change-status/183969">Ativo</a>
<select><option>7890000000031</option></select></td></tr></table>"""
LOG = """<table><tr><th>Data</th><th>Quem</th><th>Pre\u00e7o</th><th>Pre\u00e7o final</th><th>Limite</th></tr>
<tr><td>05 de Novembro de 2026, 08:10</td><td>admin</td><td>R$ 18,90</td><td>R$ 15,49</td><td>0</td></tr>
<tr><td>23 de Dezembro de 2026, 07:42</td><td>admin</td><td>R$ 18,90</td><td>R$ 14,99</td><td>0</td></tr></table>"""


@pytest.fixture
def site(monkeypatch):
    gc.disable()
    asked: list[tuple[str, str, dict, str]] = []
    state = {"mode": ""}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args) -> None:
            pass

        def _answer(self, status: int, body: bytes = b"", **headers: str) -> None:
            self.send_response(status)
            for key, value in headers.items():
                self.send_header(key.replace("_", "-"), value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _handle(self) -> None:
            url, body = urlsplit(self.path), self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode()
            asked.append((self.command, url.path, parse_qs(url.query), body))
            if url.path == "/admin/login":
                if self.command == "GET":
                    return self._answer(200, FORM, Set_Cookie="sessao=nova; Path=/")
                form = parse_qs(body)
                if form["admin[password]"] == [PASSWORD] and form["token"] == ["t0k"]:
                    return self._answer(302, Location="/admin", Set_Cookie="sessao=entrou; Path=/")
                return self._answer(422 if state["mode"] == "422" else 200, FORM)
            if "sessao=entrou" not in (self.headers.get("Cookie") or "") or state["mode"] == "expired":
                return self._answer(302, Location="/admin/login")
            if state["mode"] == "odd":
                return self._answer(200, b"<html>manutencao</html>")
            self._answer(200, (LOG if "price-logs" in url.path else LIST).encode())

        do_GET = do_POST = _handle

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(club, "SITE", f"http://127.0.0.1:{server.server_address[1]}")
    yield asked, state
    server.shutdown()
    server.server_close()
    gc.enable()


@pytest.fixture
def link(site, tmp_path) -> ClubLink:
    made = ClubLink(tmp_path / "clube.json")
    made.login(" loja@exemplo.com ", PASSWORD)
    site[0].clear()
    return made


def test_only_four_requests_and_none_changes_a_discount():
    assert club._ALLOWED == {"form": ("GET", "/admin/login"), "login": ("POST", "/admin/login"), "list": ("GET", "/admin/discounts/without_points"), "log": ("GET", "/admin/discounts/price-logs/{id}")}
    for path in SRC.rglob("*.py"):
        assert not re.search(r"change-status|discounts/(edit|new|destroy|update)", path.read_text(encoding="utf-8")), path


def test_the_last_club_price_comes_from_the_right_product(link, site):
    asked, _state = site
    assert link.find("07890000000031") == Discount("183969", "CAFE PILAO 500G", "7890000000031", Decimal("18.90"), Decimal("14.99"))
    assert link.last("7890000000031") == ClubPrice(datetime(2026, 12, 23, 7, 42), Decimal("18.90"), Decimal("14.99"))
    assert {path for _method, path, _query, _body in asked} == {"/admin/discounts/without_points", "/admin/discounts/price-logs/183969"}
    assert all(method == "GET" for method, *_rest in asked) and asked[0][2]["by_shop_store"] == ["200594"]
    assert link.find("999") is None and link.find("") is None


def test_the_password_is_not_kept(link):
    text = link.path.read_text(encoding="utf-8")
    assert PASSWORD not in text and "loja@exemplo.com" in text and ClubLink(link.path).ready()


@pytest.mark.parametrize("mode", ["", "422"])
def test_wrong_password(site, tmp_path, mode):
    site[1]["mode"] = mode
    made = ClubLink(tmp_path / "clube.json")
    with pytest.raises(NeedLogin, match="não conferem"):
        made.login("loja@exemplo.com", "errada")
    assert not made.ready() and not made.path.exists()


def test_the_access_ends_and_a_strange_page_does_not_become_a_price(link, site):
    site[1]["mode"] = "odd"
    with pytest.raises(CissError, match="diferente"):
        link.last("7890000000031")
    site[1]["mode"] = "expired"
    with pytest.raises(NeedLogin, match="venceu"):
        link.last("7890000000031")
    assert not link.ready()
