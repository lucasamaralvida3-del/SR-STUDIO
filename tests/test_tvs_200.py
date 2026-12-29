"""Beta 2.0: vídeo nas TVs do meio, com data para sair. O site é de mentira."""
from __future__ import annotations

import gc
import json
import threading
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.parse import parse_qs

import pytest

from srstudio.products import tv_site
from srstudio.products.ciss import CissError, NeedLogin
from srstudio.products.tv_site import TvSite, default_until, site_name

TODAY = date(2026, 12, 29)


class Site:
    def __init__(self) -> None:
        self.rows = [{"id": "acougue.png", "nome": "Tabela", "onde": ["pontas"], "url": "/x/acougue.png"}]
        self.asked, self.where, self.reads, self.errors, self.pc = [], ["meio"], "json", [], {"tem": True, "parado": False}
        site = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args) -> None:
                pass

            def _answer(self, status: int, body: dict | None = None) -> None:
                raw = json.dumps(body or {}).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _handle(self) -> None:
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                site.asked.append((self.command, self.path))
                if self.headers.get("Cookie") != "sr=1":
                    return self._answer(401)
                if self.path == "/tv/lista":
                    return self._answer(200, {"fixas": site.rows, "pc_tvs": site.pc})
                if self.path == "/tv/fixas":
                    if site.errors:
                        return self._answer(200, {"subiu": [], "erros": site.errors})
                    name = body.split(b'filename="')[1].split(b'"')[0].decode()
                    assert b"video-de-teste" in body and b'name="arquivos"' in body
                    site.rows.append({"id": str(70 + len(site.rows)), "nome": name, "onde": site.where, "url": f"/tv/{name}"})
                    return self._answer(200, {"subiu": [name], "erros": [], "fixas": site.rows})
                kind = "json" if "json" in self.headers["Content-Type"] else "form"
                if kind != site.reads:
                    return self._answer(422)
                wanted = json.loads(body)["arquivo"] if kind == "json" else parse_qs(body.decode())["arquivo"][0]
                site.rows = [row for row in site.rows if row["id"] != wanted]
                self._answer(200, {"ok": True})

            do_GET = do_POST = _handle

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def site(monkeypatch):
    gc.disable()
    made = Site()
    monkeypatch.setattr(tv_site, "PORT", made.server.server_address[1])
    yield made
    made.server.shutdown()
    made.server.server_close()
    gc.enable()


@pytest.fixture
def tvs(site, tmp_path) -> TvSite:
    return TvSite(SimpleNamespace(cookie="sr=1", address="127.0.0.1", user="lucas"), tmp_path / "tvs.json")


@pytest.fixture
def video(tmp_path):
    path = tmp_path / "painel.mp4"
    path.write_bytes(b"video-de-teste" * 9000)
    return path


def test_the_video_goes_to_the_middle_and_leaves_on_the_day(tvs, site, video):
    told = []
    item = tvs.send(video, "Fim de Semana é aqui!", date(2026, 12, 31), told.append, TODAY)
    assert item.name.startswith("Fim-de-Semana-e-aqui-ate-31-12-") and told[-1] == 100 and len(site.rows) == 2
    again = TvSite(tvs.link, tvs.path)
    assert again.sent == [item] and again.tidy(date(2026, 12, 31)) == [] and len(site.rows) == 2
    assert again.tidy(date(2027, 1, 1)) == [item] and [row["id"] for row in site.rows] == ["acougue.png"] and TvSite(tvs.link, tvs.path).sent == []


def test_the_site_may_read_a_form(tvs, site, video):
    site.reads = "form"
    tvs.send(video, "X", TODAY, today=TODAY)
    assert len(tvs.tidy(date(2026, 12, 30))) == 1 and len(site.rows) == 1


def test_never_over_the_butcher_table(tvs, site, video):
    site.where = ["meio", "pontas"]
    with pytest.raises(CissError, match="açougue"):
        tvs.send(video, "X", TODAY, today=TODAY)
    assert [row["id"] for row in site.rows] == ["acougue.png"] and tvs.sent == []


def test_only_what_the_program_sent_is_removed(tvs, site, video):
    item = tvs.send(video, "X", TODAY, today=TODAY)
    site.rows[-1] = {"id": item.id, "nome": "video de outra pessoa", "url": "/tv/outro.mp4", "onde": ["meio"]}
    site.asked.clear()
    tvs.tidy(date(2027, 1, 1))
    assert len(site.rows) == 2 and ("POST", "/tv/fixas/tirar") not in site.asked


def test_when_it_does_not_leave_the_person_is_told(tvs, site, video):
    tvs.send(video, "X", TODAY, today=TODAY)
    site.reads = "nada"
    with pytest.raises(CissError, match="Tire pelo site"):
        tvs.tidy(date(2027, 1, 1))
    assert len(tvs.sent) == 1


def test_problems_come_in_words(tvs, site, video, tmp_path):
    with pytest.raises(ValueError, match="já passou"):
        tvs.send(video, "X", date(2026, 12, 28), today=TODAY)
    with pytest.raises(ValueError, match="MP4"):
        tvs.send(tmp_path / "nada.mp4", "X", TODAY, today=TODAY)
    site.errors = ["arquivo grande"]
    with pytest.raises(CissError, match="arquivo grande"):
        tvs.send(video, "X", TODAY, today=TODAY)
    tvs.link.cookie = ""
    with pytest.raises(NeedLogin):
        tvs.send(video, "X", TODAY, today=TODAY)
    tvs.link.cookie = "velho"
    with pytest.raises(NeedLogin, match="venceu"):
        tvs.stopped()


def test_the_computer_of_the_tvs(tvs, site):
    assert tvs.stopped() == ""
    site.pc = {"tem": True, "parado": True, "ultimo": "28/12 17:04", "pc": "ACOUGUE-201"}
    assert tvs.stopped() == "O computador das TVs (ACOUGUE-201) parou de buscar novidades: a última vez foi 28/12 17:04."


def test_the_last_day_comes_from_the_flyer():
    assert default_until("31/12/2026 A 01/01/2027", TODAY) == date(2027, 1, 1) and default_until("", TODAY) == date(2026, 12, 30) and default_until("01/12/2026", TODAY) == date(2026, 12, 30)
    assert site_name("", TODAY).startswith("Ofertas-ate-29-12-")
    assert set(tv_site._ALLOWED) == {"list", "send", "remove"}
