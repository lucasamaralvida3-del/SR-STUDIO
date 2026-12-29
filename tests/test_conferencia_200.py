"""Beta 2.0: o cartaz contra a oferta cadastrada no CISS e o preço do Clube, antes de imprimir."""
from __future__ import annotations

import json
import os
import time
from datetime import date
from decimal import Decimal

import pytest

from srstudio.core.models import Product
from srstudio.posters import verify
from srstudio.posters.commercial import PosterCommercialValidator
from srstudio.products import ciss
from srstudio.products.ciss import CissError, CissLink, Deal, Hit, NeedLogin
from srstudio.products.club import Discount

TODAY = date(2026, 12, 30)
DEAL = Deal(date(2026, 12, 31), date(2027, 1, 1), Decimal("14.99"))
PERIOD = (date(2026, 12, 31), date(2027, 1, 1))
needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


class Link:
    def __init__(self, **deals) -> None:
        self.deals, self.asked = deals, []

    def ready(self) -> bool:
        return True

    def offer(self, code, name=""):
        self.asked.append(code)
        if "c" + code not in self.deals:
            return None, None
        return Hit("9" + code, code, name, True), self.deals["c" + code]


class Club:
    def __init__(self, **prices) -> None:
        self.prices, self.on = prices, True

    def ready(self) -> bool:
        return self.on

    def find(self, code):
        if self.prices.get("fail"):
            raise CissError("Site do Clube fora do ar.")
        return Discount("1", "X", code, Decimal(20), Decimal(self.prices["c" + code])) if "c" + code in self.prices else None


def poster(code="7890000000031", price="14,99", app=None, validity="31/12/2026 A 01/01/2027", kind=0) -> Product:
    return Product(code=code, original_name="CAFE PILAO 500G", price=price, app_price=app, validity=validity, metadata={"promotion_type": kind})


def words(notes) -> str:
    return " ".join(note[2] for note in notes)


@pytest.mark.parametrize(("price", "period", "deal", "tone", "text"), [
    ("14.99", PERIOD, DEAL, "", ""), ("13.99", PERIOD, DEAL, "ERRO", "No CISS está R$ 14,99 e no cartaz R$ 13,99"), ("14.99", PERIOD, None, "ALERTA", "ainda não está cadastrada"),
    ("14.99", (date(2027, 1, 5), date(2027, 1, 6)), DEAL, "ALERTA", "31/12 a 01/01"), ("14.99", (date(2026, 12, 31), date(2027, 1, 3)), DEAL, "ALERTA", "vale só de"),
    ("14.99", None, DEAL, "ALERTA", "ainda não está no CISS")])
def test_the_system_offer(price, period, deal, tone, text):
    notes = verify.system_notes(Decimal(price), period, deal, TODAY)
    assert (notes[0][0] if notes else "") == tone and text in words(notes)


def test_the_club_price_is_an_error_only_on_the_day():
    assert verify.club_notes(Decimal("12.99"), PERIOD, Decimal("12.99"), TODAY) == []
    assert verify.club_notes(Decimal("12.99"), PERIOD, Decimal("11.99"), TODAY)[0][0] == "ALERTA"
    assert verify.club_notes(Decimal("12.99"), PERIOD, Decimal("11.99"), date(2026, 12, 31))[0][0] == "ERRO"
    assert "Não achei" in words(verify.club_notes(Decimal("12.99"), PERIOD, None, TODAY))


def test_each_poster_is_checked_and_the_warning_reaches_the_print_gate():
    right, wrong, unknown, exclusive = poster(app="12,99"), poster("7890000000048", "9,99"), poster("7890000000055"), poster("7890000000062", "8,99", kind=3)
    link = Link(c7890000000031=DEAL, c7890000000048=DEAL)
    products = [right, wrong, unknown, exclusive, Product(original_name="SEM CODIGO", price="1,00")]
    result = verify.look(link, Club(c7890000000031="12.99", c7890000000062="8.99"), products, today=date(2026, 12, 31))
    assert result.notes[right.id] == [] and result.notes[exclusive.id] == [] and (result.wrong, result.doubts, result.club) == (1, 1, "")
    assert exclusive.code not in link.asked and len(result.notes) == 4
    verify.keep(products, result)
    status = PosterCommercialValidator().evaluate(wrong)
    assert status.overall == "ERRO" and "No CISS está R$ 14,99" in status.tooltip
    assert not any(issue.code.startswith("CISS") for issue in PosterCommercialValidator().evaluate(right).issues)
    wrong.price = Decimal("14.99")  # corrigiu o cartaz: o aviso velho não vale mais
    assert verify.notes_of(wrong) == []
    json.dumps(right.metadata[verify.KEY])


def test_the_check_does_not_change_the_flyer_project():
    from srstudio.core.models import StudioProject
    from srstudio.graphics2.legacy_sync import fingerprint_studio_project

    project = StudioProject(name="X")
    project.products.append(poster(price="9,99"))
    before = fingerprint_studio_project(project)
    verify.keep(project.products, verify.look(Link(c7890000000031=DEAL), Club(), project.products, today=TODAY))
    assert verify.notes_of(project.products[0]) and fingerprint_studio_project(project) == before


def test_without_the_club_only_that_part_is_left_out():
    club, products = Club(), [poster(app="12,99")]
    club.on = False
    result = verify.look(Link(c7890000000031=DEAL), club, products, today=TODAY)
    assert "falta entrar" in result.club and result.notes[products[0].id] == []
    assert "fora do ar" in verify.look(Link(c7890000000031=DEAL), Club(fail=True), products, today=TODAY).club


def test_the_offer_comes_from_santa_juliana_and_from_the_right_product(monkeypatch, tmp_path):
    link = CissLink(tmp_path / "ciss.json")
    shop = {"loja": "Santa Juliana", "preco": 18.9, "promo": {"nome": "FDS", "inicio": "2026-12-31", "fim": "2027-01-01", "valor": Decimal("14.99"), "valendo": False}}
    rows = [{"codigo": 1368, "ean": "7890000000017", "descricao": "VASSOURA PIACAVA", "lojas": [shop]},
            {"codigo": 900130, "ean": "1368", "descricao": "V BANANA PRATA", "lojas": [{"loja": "Outra", "promo": shop["promo"]}, {"loja": "Santa Juliana", "promo": None}]}]
    monkeypatch.setattr(link, "_ask", lambda what, query: {"produtos": rows} if what == "lookup" else {})
    assert link.offer("7890000000017") == (Hit("1368", "7890000000017", "VASSOURA PIACAVA", True), Deal(date(2026, 12, 31), date(2027, 1, 1), Decimal("14.99"), name="FDS"))
    hit, deal = link.offer("1368", "BANANA PRATA KG")
    assert hit.code == "900130" and deal is None and link.offer("1368", "SEM RELACAO") == (None, None)
    rows[0]["lojas"] = "x"
    with pytest.raises(CissError, match="diferente"):
        link.offer("1368")
    assert ciss.pick("99", "X", []) == ""


@needs_screen
def test_the_button_in_promotions(tmp_path, monkeypatch):
    monkeypatch.setenv("SR_STUDIO_SKIP_LOGIN", "1")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    from srstudio.app import cartazes_productivity, professional, professional_posters
    from srstudio.app.turbo_posters import SRStudioTurboPosters

    monkeypatch.setattr(professional_posters, "PromotionPosterModule", cartazes_productivity.CartazesProductivityPromotionPosterModule)  # como o run() faz
    app = SRStudioTurboPosters()
    try:
        wrong = poster(price="13,99")
        app.project.products.append(wrong)
        app.project.settings["poster_queues"] = {"promotion": [wrong.id]}
        app.navigate("Promoções")
        app.ciss, app.club = Link(c7890000000031=DEAL), Club()
        shown = []
        monkeypatch.setattr(app.toast, "show", lambda text, *_rest: shown.append(text))
        app._active_poster_view._check_offers()
        end = time.monotonic() + 8
        while not shown and time.monotonic() < end:
            app.update()
            time.sleep(.02)
        assert "1 cartaz diferente" in shown[0]
        assert "ERRO" in app._active_poster_view.tree.set(wrong.id, "check")
        # Sem acesso ao Clube, pergunta uma vez; quem desiste confere só o CISS.
        wrong.app_price, app.club.on, asked = Decimal("12.99"), False, []
        monkeypatch.setattr(professional, "ClubLoginWindow", lambda _parent, _link, done, cancelled: (asked.append(1), cancelled()))
        shown.clear()
        app.check_offers()
        end = time.monotonic() + 8
        while not shown and time.monotonic() < end:
            app.update()
            time.sleep(.02)
        assert asked == [1] and "falta entrar" in shown[0]
    finally:
        app.destroy()


def test_an_expired_access_asks_to_enter_again():
    class Expired(Link):
        def offer(self, code, name=""):
            raise NeedLogin("venceu")
    with pytest.raises(NeedLogin):
        verify.look(Expired(), Club(), [poster()], today=TODAY)
