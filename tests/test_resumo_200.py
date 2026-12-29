"""Beta 2.0: o resumo da manhã na Central."""
from __future__ import annotations

import os
import time
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

import pytest
from test_loja_toda_200 import GOODS, Link

from srstudio.app import morning as module
from srstudio.app.morning import Morning
from srstudio.core.models import Product
from srstudio.posters import verify
from srstudio.products.ciss import CissError
from srstudio.products.costs import Cost, CostBook, CostReport
from srstudio.products.store_prices import StoreBook, StoreShelf

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


class Tvs:
    def __init__(self) -> None:
        self.gone, self.state, self.late, self.fail = [], "", [], False

    def tidy(self):
        if self.fail:
            raise CissError("Não consegui tirar.")
        return self.gone

    def stopped(self):
        return self.state

    def expired(self):
        return self.late


@pytest.fixture
def app(tmp_path):
    costs = CostBook(tmp_path / "products.sqlite3")
    costs.apply(CostReport([Cost(code, name, Decimal(1), Decimal(price), Decimal(0), True, section) for code, name, price, section in GOODS], "2026-12-20T08:00:00"))
    link = Link()
    link.address = "10.0.0.2"
    return SimpleNamespace(ciss=link, costs=costs, store_shelf=StoreShelf(costs), data_dir=tmp_path, tv_site=Tvs(), project=SimpleNamespace(settings={}, products=[]))


def keys(items) -> list[str]:
    return [item.key for item in items]


def test_what_changed_and_what_left_the_tvs(app):
    desk = Morning(app)
    StoreBook(app.data_dir / "precos-da-loja.json").start(app.store_shelf)
    assert keys(desk.items([])) == []
    app.ciss.now["15035"] = Decimal("7.50")
    app.tv_site.gone, app.tv_site.state = [object()], "O computador das TVs parou de buscar novidades."
    desk._tv = desk.collect(prices=True)
    app.costs.refresh([SimpleNamespace(code="101", name="ARROZ VASCONCELOS 5KG", retail=Decimal("26.90"), cost=Decimal(1), active=True)], "loja")
    wrong = Product(code="1", original_name="CAFE", price="1,00")
    verify.keep([wrong], verify.Checked({wrong.id: [("ERRO", "sale", "No CISS está outro preço.")]}))
    found = desk.items([wrong])
    assert keys(found) == ["greens", "store", "offers_wrong", "tv_out", "tv_stopped"]
    assert "TOMATE" in found[0].detail.upper() and found[1].title == "1 preço para trocar na loja" and "ligado" in found[4].detail


def test_without_the_login_the_central_asks(app):
    app.ciss.ready = lambda: False
    app.tv_site.late = [object(), object()]
    [item] = Morning(app).items([])
    assert item.key == "ciss_login" and item.tone == "warning" and "2 vídeos já deviam" in item.detail
    app.ciss.address = ""  # quem nunca usou o CISS neste PC não é incomodado
    assert Morning(app).items([]) == []


def test_a_video_that_did_not_leave_is_said(app):
    app.tv_site.fail, app.tv_site.late = True, [object()]
    assert keys(Morning(app)._tvs()) == ["tv_late"]


def test_it_runs_once_a_day_and_looks_at_the_tvs_again(app, monkeypatch):
    ran, shown = [], []
    app.toast = SimpleNamespace(show=lambda text, *_rest: shown.append(text))
    app.check_offers = lambda quiet: ran.append("cartazes")
    monkeypatch.setattr(module, "run_background", lambda _app, work, done, _failed, name: (ran.append("resumo"), done(work())))
    app.tv_site.state = "Parou."
    desk = Morning(app)
    desk.tick()
    desk.tick()
    assert ran == ["resumo", "cartazes"] and len(shown) == 1 and "as TVs estão paradas" in shown[0]
    desk._tv_at = time.monotonic() - module.TV_EVERY - 1
    desk.tick()
    assert ran == ["resumo", "cartazes", "resumo"] and len(shown) == 1 and desk.day == date.today().isoformat()


@needs_screen
def test_the_central_opens_each_thing(tmp_path, monkeypatch):
    monkeypatch.setenv("SR_STUDIO_SKIP_LOGIN", "1")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    from srstudio.app import central_view
    from srstudio.app.turbo_posters import SRStudioTurboPosters

    app = SRStudioTurboPosters()
    try:
        app.ciss.address = "10.0.0.2"
        app.navigate("Central 5.0")
        app.update()
        page = app._central_page
        assert "ciss_login" in keys(page._items())
        asked = []
        monkeypatch.setattr(central_view, "CissLoginWindow", lambda _parent, link, done: asked.append((link, done)))
        page.act("ciss_login")
        assert asked[0][0] is app.ciss
        page.act("store")
        app.update()
        assert app._active_nav == "Verduras" and app._greens_desk["side"] == "store"
        app.refresh_central()
    finally:
        app.destroy()
