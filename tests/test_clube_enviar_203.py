"""Beta 2.03: mandar o produto próximo à validade para o Clube SR. O site é de mentira; nenhum teste fala com o de verdade."""
from __future__ import annotations

import gc
import json
import os
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from io import BytesIO

import pytest
from clube_de_mentira import PASSWORD, FakeClub, picture
from PIL import Image
from test_montador_200 import _until

from srstudio import access
from srstudio.core.models import StudioProject
from srstudio.posters.manual import ManualPoster
from srstudio.products import club, club_send
from srstudio.products.ciss import CissError, Hit, Item, NeedLogin
from srstudio.products.club import ClubLink
from srstudio.products.club_send import ClubSender, Offer, Unsure, codes_of, far, period, problems, square

NOW = datetime(2026, 12, 30, 10, 12)
MILK, SKIM = "7891000000011", "7891000000028"
START, END = datetime(2026, 12, 30, 10, 12), datetime(2027, 1, 5, 23, 59)


def offer(**changes) -> Offer:
    return Offer(**{"name": "IOGURTE MORANGO 850G", "about": "IOGURTE MORANGO 850G", "codes": (MILK,), "normal": Decimal("12.90"), "club": Decimal("7.99"), "start": START, "end": END} | changes)


@pytest.fixture
def site(monkeypatch):
    gc.disable()
    made = FakeClub()
    monkeypatch.setattr(club, "SITE", made.url)
    yield made
    made.close()
    gc.enable()


@pytest.fixture
def sender(site, tmp_path) -> ClubSender:
    link = ClubLink(tmp_path / "clube.json")
    link.login("loja@exemplo.com", PASSWORD)
    site.asked.clear()
    return ClubSender(link, tmp_path / "clube-enviados.json")


def first_time(sender, **changes):
    found = sender.look(MILK, NOW)
    return sender.send(offer(**changes), found, picture(), now=NOW)


# ---- As travas ---------------------------------------------------------------------
def test_only_these_requests_exist():
    base = "/admin/discounts/without_points"
    assert club_send._ALLOWED == {"list": ("GET", base), "blank": ("GET", base + "/new"), "open": ("GET", base + "/{id}/edit"),
                                  "create": ("POST", base), "update": ("POST", base + "/{id}")}
    assert all(path == base or method == "GET" or "{id}" in path for method, path in club_send._ALLOWED.values())


def test_the_first_time_creates_a_new_one_only_in_santa_juliana(sender, site):
    site.add(149075, name="IOGURTE ANTIGO", codes=f"{MILK};{SKIM}", image=picture("blue"))
    found = sender.look(MILK, NOW)
    assert (found.id, found.codes, found.before, found.running) == ("", (MILK, SKIM), ("149075",), ())
    assert not site.writes()  # olhar não muda nada
    result = sender.send(offer(codes=found.codes, limit=6, carousel="Frios"), found, found.photos[0].data, now=NOW)
    assert (result.id, result.new, result.notes, result.withdrawn) == ("300000", True, (), False)
    made = site.records[300000]
    assert made["stores"] == ["200594"] and (made["normal"], made["club"], made["codes"]) == ("12,90", "7,99", f"{MILK};{SKIM}")
    assert (made["start"], made["end"], made["limit"], made["days"], made["free"], made["kind"], made["unit"], made["carousel"], made["type"]) == (
        "2026-12-30T10:12", "2027-01-05T23:59", "6", "7", True, "1", "5", "3972", "1")
    assert Image.open(BytesIO(made["image"])).size == (400, 400)
    assert site.records[149075]["club"] == "8,00" and site.records[149075]["name"] == "IOGURTE ANTIGO"  # o antigo não foi tocado
    assert site.sent["discount[discount_promo_codes_attributes][0][codes]"] == [""] and site.sent["discount[pdv_price]"] == ["0"] and site.sent["discount[auto_rescue]"] == ["0", "1"]
    assert site.sent["discount[discount_price_schedules_attributes][0][price]"] == [""] and site.sent["commit"] == ["Salvar"] and "button" not in site.sent


def test_the_second_time_updates_the_same_one_and_keeps_the_photo(sender, site):
    first_time(sender)
    before = site.records[300000]["image"]
    again = ClubSender(sender.link, sender.book.path)
    found = again.look(MILK, NOW)
    assert found.id == "300000" and found.codes == (MILK,) and found.photos[0].origin == "Já está no Clube"
    result = again.send(offer(club=Decimal("6.49")), found, None, now=NOW)
    assert (result.id, result.new, result.notes) == ("300000", False, ()) and list(site.records) == [300000]
    assert site.records[300000]["club"] == "6,49" and site.records[300000]["image"] == before
    again.send(offer(), again.look(MILK, NOW), picture("green"), now=NOW)
    assert site.records[300000]["image"] != before


def test_the_price_label_is_only_preco_until_the_page_script_runs(sender, site):
    """Na 2.03 o envio parava em "Não achei o campo preco unitario": o rótulo só vira "Preço Unitário" depois que a tela abre."""
    blank = site._form(None, None)
    assert ">" + '<abbr title="required">*</abbr> Preço</label>' in blank and "Preço Unitário" not in blank
    page = club_send._Page(blank.replace("</abbr> Preço<", "</abbr> Preço Unitário<", 1).encode())
    assert page.get("normal").name == "discount[price]" == club_send._Page(blank.encode()).get("normal").name
    assert first_time(sender).notes == ()


def test_old_photo_comes_in_full_size_or_the_small_one(sender, site):
    site.add(1, name="ANTIGO", codes=MILK, image=picture())
    assert sender.look(MILK, NOW).photos
    site.photo = "thumb"
    assert sender.look(MILK, NOW).photos
    site.photo = "nenhuma"
    assert sender.look(MILK, NOW).photos == []


def test_an_old_one_is_never_changed(sender, site):
    site.add(149075, name="ANTIGO", codes=MILK, image=picture())
    with pytest.raises(CissError, match="não foi feito pelo SR Studio"):
        sender.send(offer(), club_send.Found("149075", (MILK,)), None, now=NOW)
    assert not site.writes()


def test_weight_product_goes_by_kilo_with_the_scale_code(sender, site):
    site.add(1, name="LEITE", codes="7896000001830")  # a busca do site aceita pedaço de código
    found = sender.look("183", NOW)
    assert found.codes == ("183",) and found.photos == []
    sender.send(offer(name="CARNE MOÍDA KG", codes=("183",), by_weight=True), found, picture(), now=NOW)
    assert (site.records[300000]["unit"], site.records[300000]["kind"], site.records[300000]["name"]) == ("2", "1", "CARNE MOÍDA KG")


def test_deleted_on_the_site_becomes_the_first_time_again(sender, site):
    first_time(sender)
    site.records.clear()
    found = sender.look(MILK, NOW)
    assert found.id == "" and sender.book.get(MILK) is None
    assert sender.send(offer(), found, picture(), now=NOW).new


def test_same_code_never_ends_up_in_two_of_ours(sender, site):
    first_time(sender, codes=(MILK, SKIM))
    other = sender.look("999", NOW)
    with pytest.raises(CissError, match="outro cadastro do SR Studio"):
        sender.send(offer(codes=("999", SKIM)), other, picture(), now=NOW)
    assert len(site.writes()) == 1


# ---- Quando algo dá errado -----------------------------------------------------------
def test_when_the_form_changes_nothing_is_sent(sender, site):
    found = sender.look(MILK, NOW)
    site.mode = "drop-label"
    with pytest.raises(CissError, match="mudou"):
        sender.send(offer(), found, picture(), now=NOW)
    assert not site.writes() and sender.book.get(MILK) is None


def test_the_reason_of_the_site_is_shown(sender, site):
    found = sender.look(MILK, NOW)
    site.mode = "refuse"
    with pytest.raises(CissError, match="não aceitou o cadastro: Nome já está em uso"):
        sender.send(offer(), found, picture(), now=NOW)
    assert sender.book.get(MILK) is None and not site.records
    assert "Nome já está em uso" in (sender.book.path.parent / "logs" / club_send.ANSWER).read_text(encoding="utf-8")


def test_lost_answer_does_not_create_a_second_one(sender, site):
    site.add(149075, name="ANTIGO", codes=MILK, image=picture())
    found = sender.look(MILK, NOW)
    site.mode = "lost-answer"
    with pytest.raises(Unsure, match="Mande de novo"):
        sender.send(offer(), found, picture(), now=NOW)
    site.mode = ""
    found = sender.look(MILK, NOW)
    assert found.id == "300000"
    assert not sender.send(offer(club=Decimal("6.99")), found, None, now=NOW).new and sorted(site.records) == [149075, 300000]


@pytest.mark.parametrize(("mode", "what"), [("wrong-price", "o preço Clube"), ("both-stores", "a loja")])
def test_wrong_price_or_store_is_taken_off_the_air(sender, site, mode, what):
    found = sender.look(MILK, NOW)
    site.mode = mode
    result = sender.send(offer(start=datetime.now().replace(second=0, microsecond=0), end=datetime(2099, 1, 5, 23, 59)), found, picture(), now=NOW)
    assert result.withdrawn and what in result.notes[0]
    assert datetime.fromisoformat(site.records[300000]["end"]) < datetime.now()


def test_price_by_store_made_on_the_site_stops_the_update(sender, site):
    first_time(sender)
    site.records[300000]["special"] = "5,55"
    with pytest.raises(CissError, match="preço por loja.*5,55"):
        sender.send(offer(), sender.look(MILK, NOW), None, now=NOW)
    assert len(site.writes()) == 1


def test_turned_off_on_the_site_is_said(sender, site):
    first_time(sender)
    site.records[300000]["on"] = False
    assert "desligado" in sender.send(offer(), sender.look(MILK, NOW), None, now=NOW).notes[0]


def test_an_old_offer_still_running_is_said(sender, site):
    site.add(1, name="IOGURTE", codes=MILK, start="2026-12-28T05:30", end="2027-01-02T15:30")
    site.add(2, name="DESLIGADO", codes=MILK, start="2026-12-28T05:30", end="2027-01-02T15:30", on=False)
    assert sender.look(MILK, NOW).running == ("IOGURTE, até 02/01",)


def test_access_ended(sender, site):
    site.mode = "expired"
    with pytest.raises(NeedLogin, match="venceu"):
        sender.look(MILK, NOW)
    assert not sender.ready()


def test_the_site_opening_another_page_is_not_a_missing_product(sender, site):
    """30/12, 13:59: a lista foi desviada para a página inicial e o aviso dizia que o cadastro não existia mais."""
    site.mode = "moved-once"
    assert sender.look(MILK, NOW).id == ""
    first_time(sender)
    site.mode = "moved"
    with pytest.raises(NeedLogin, match="Entre de novo"):
        sender.look(MILK, NOW)
    assert sender.book.get(MILK)["id"] == "300000"  # não esquece o cadastro por causa disso
    assert not sender.ready()


def test_a_deleted_one_may_also_open_the_home_page(sender, site):
    first_time(sender)
    site.records.clear()
    site.mode = "gone-home"
    assert sender.look(MILK, NOW).id == "" and sender.book.get(MILK) is None and sender.ready()


def test_the_answer_may_already_bring_the_number(sender, site):
    site.mode = "to-show"
    assert first_time(sender).id == "300000"


def test_broken_book_stops_instead_of_repeating(sender, site):
    sender.book.path.write_text("{", encoding="utf-8")
    with pytest.raises(CissError, match="Nada foi mandado"):
        sender.look(MILK, NOW)


def test_the_book_has_no_password_nor_access(sender):
    first_time(sender)
    text = sender.book.path.read_text(encoding="utf-8")
    assert PASSWORD not in text and "entrou" not in text and json.loads(text)["cadastros"][0]["by"] == "loja@exemplo.com"


# ---- O que vai -------------------------------------------------------------------------
@pytest.mark.parametrize(("text", "start", "end"), [
    ("05/01/2027", NOW, END), ("30/12 A 05/01/2027", NOW, END), ("ATÉ 05/01/2027", NOW, END),
    ("02/01 A 05/01/2027", datetime(2027, 1, 2, 5, 30), END), ("30/12/2026", NOW, datetime(2026, 12, 30, 23, 59))])
def test_the_validity_of_the_poster_is_the_one_used(text, start, end):
    assert period(text, NOW) == (start, end)


@pytest.mark.parametrize("text", ["", "enquanto durar", "29/12/2026"])
def test_validity_that_cannot_be_used(text):
    with pytest.raises(ValueError, match="validade"):
        period(text, NOW)


def test_what_is_missing():
    assert problems(offer()) == []
    for changes, word in (({"name": " "}, "nome"), ({"name": "A" * 61}, "60"), ({"codes": ()}, "código"), ({"club": Decimal(0)}, "Clube"), ({"normal": Decimal(0)}, "normal"),
                          ({"club": Decimal("12.90")}, "menor"), ({"end": START}, "termina")):
        assert word in problems(offer(**changes))[0]
    assert far(datetime(2027, 12, 30), NOW.date()) and not far(END, NOW.date())
    assert codes_of(f"0{MILK}; {SKIM}\n{MILK}, x") == (MILK, SKIM)


def test_photo_is_square_and_a_bad_file_is_refused():
    image = Image.open(BytesIO(square(picture("red", (100, 900)))))
    assert image.size == (400, 400) and image.getpixel((2, 200))[1] > 240 and image.getpixel((200, 200))[1] < 40
    with pytest.raises(ValueError, match="JPG ou PNG"):
        square(b"isto nao e foto")


def test_missing_photo_or_price_never_reaches_the_site(sender, site):
    found = sender.look(MILK, NOW)
    with pytest.raises(ValueError, match="foto"):
        sender.send(offer(), found, None, now=NOW)
    with pytest.raises(ValueError, match="menor"):
        sender.send(offer(club=Decimal("20")), found, picture(), now=NOW)
    assert not site.writes()


def test_every_write_is_santa_juliana(sender, site):
    first_time(sender)
    sender.send(offer(), sender.look(MILK, NOW), None, now=NOW)
    assert site.sent["discount[shop_store_ids][]"] == ["200594"]
    assert not any(re.search("change", path) for _method, path in site.asked)


# ---- A tela ------------------------------------------------------------------------------
needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
DAY = date.today() + timedelta(days=5)


class FakeCiss:
    def ready(self) -> bool:
        return True

    def offer(self, code, _name=""):
        return (Hit("501", MILK, "IOGURTE MORANGO 850G", True), None) if code in (MILK, "501") else (None, None)

    def search(self, _text):
        return [Hit("501", MILK, "IOGURTE MORANGO 850G", True), Hit("502", SKIM, "IOGURTE MORANGO 170G", True)]

    def prices(self, codes):
        return {code: Item(code, "IOGURTE MORANGO 850G", Decimal("12.90"), Decimal("7"), True) for code in codes}


@pytest.fixture
def root():
    import tkinter as tk
    made = tk.Tk()
    made.geometry("1200x760")
    yield made
    made.destroy()


def poster(**changes) -> ManualPoster:
    return ManualPoster(**{"model": "club", "name": "Iogurte Morango 850g", "price": "7,99", "validity": f"{DAY:%d/%m/%Y}", "limit": "6 UN", "code": MILK, "near_expiry": True} | changes)


@needs_screen
def test_the_button_only_exists_with_near_expiry_marked(root, sender, tmp_path, monkeypatch):
    from srstudio.app.manual_poster_view import ManualPosterView
    view = ManualPosterView(root, StudioProject(name="x"), tmp_path, start=poster(near_expiry=False), sender=sender)

    def shown() -> bool:
        view._show_preview()
        return bool(view.club_button.winfo_manager())
    assert not shown()
    view.near_expiry.set(True)
    assert shown()
    view.choose("sale")  # sem data da promoção
    assert not shown()
    view.choose("two")
    assert shown()
    monkeypatch.setattr(access, "can", lambda permission: permission != "prices")
    assert not shown()
    view.sender = None
    assert not shown()


@needs_screen
def test_from_the_poster_to_the_club_and_back_again(root, sender, site, tmp_path, monkeypatch):
    from srstudio.app import club_send_view
    monkeypatch.setattr(club_send_view, "bank_photo", lambda *_args: None)
    monkeypatch.setattr(access, "note", lambda *args: notes.append(args))
    notes, desk = [], {}
    window = club_send_view.ClubSendWindow(root, sender, poster(), ciss=FakeCiss(), desk=desk)
    _until(root, lambda: window.found is not None and not window.busy)
    assert window.vars["normal"].get() == "12,90" and window.vars["club"].get() == "7,99" and window.vars["limit"].get() == "6" and "Escolha uma" in window.status.cget("text")
    assert "PRÓXIMO À VALIDADE" in window.vars["about"].get() and "só Santa Juliana" in window.fixed.cget("text") and f"{DAY:%d/%m/%Y} às 23:59" in window.fixed.cget("text")
    window.send()
    assert "Escolha a foto" in window.status.cget("text") and not site.writes()
    (tmp_path / "foto.png").write_bytes(picture())
    window.pick_photo(str(tmp_path / "foto.png"))
    window.codes.insert("end", f"; {SKIM}")
    window.send()
    _until(root, lambda: window.result is not None)
    assert "Pronto" in window.status.cget("text") and site.records[300000]["codes"] == f"{MILK};{SKIM}" and site.records[300000]["stores"] == ["200594"]
    assert notes[0][0] == "price_changed" and "IOGURTE MORANGO 850G por R$ 7,99" in notes[0][1]
    window.send()  # apertar de novo não manda outra vez
    assert len(site.writes()) == 1
    window.close()
    again = club_send_view.ClubSendWindow(root, sender, poster(price="6,99"), ciss=FakeCiss(), desk=desk)
    _until(root, lambda: again.found is not None and not again.busy)
    assert "300000" in again.about.cget("text") and again.chosen.origin == "Já está no Clube"
    before = site.records[300000]["image"]
    again.send()
    _until(root, lambda: again.result is not None)
    assert list(site.records) == [300000] and site.records[300000]["club"] == "6,99" and site.records[300000]["image"] == before


@needs_screen
def test_poster_without_code_asks_for_the_product(root, sender, site, monkeypatch):
    from srstudio.app import club_send_view
    monkeypatch.setattr(club_send_view, "bank_photo", lambda *_args: None)
    window = club_send_view.ClubSendWindow(root, sender, poster(code="", name="IOGURTE MORANGO"), ciss=FakeCiss())
    _until(root, lambda: not window.busy and "sem código" in window.status.cget("text"))
    assert window.send_button.instate(["disabled"]) and len(window.code_box.cget("values")) == 2
    window.vars["code"].set(window.code_box.cget("values")[1])
    window._option()
    _until(root, lambda: window.found is not None and not window.busy)
    assert window.looked == SKIM and window.send_button.instate(["!disabled"])
    window.vars["code"].set(MILK)  # mudou o código: tem que procurar de novo
    assert window.send_button.instate(["disabled"])
    window.send()
    assert not site.writes()


@needs_screen
def test_after_a_lost_answer_the_window_looks_before_sending(root, sender, site, monkeypatch):
    from srstudio.app import club_send_view
    site.add(1, name="ANTIGO", codes=f"{MILK};{SKIM}", image=picture("blue"))
    monkeypatch.setattr(club_send_view, "bank_photo", lambda *_args: None)
    window = club_send_view.ClubSendWindow(root, sender, poster(), ciss=FakeCiss())
    _until(root, lambda: window.found is not None and not window.busy)
    assert window.chosen.origin == "Do cadastro antigo" and "(2 códigos)" in window.codes.title.cget("text")
    site.mode = "lost-answer"
    window.send()
    _until(root, lambda: window.found is None and not window.busy)
    assert window.send_button.instate(["disabled"])
    site.mode = ""
    window.look()
    _until(root, lambda: window.found is not None and not window.busy)
    assert window.found.id == "300000"


def test_ciss_out_does_not_stop_the_sending(sender):
    from srstudio.app.club_send_view import gather

    class Out(FakeCiss):
        def offer(self, *_args):
            raise CissError("fora")
    facts = gather(sender, Out(), poster(name="PRODUTO SEM FOTO QUALQUER"), MILK)
    assert facts.found is not None and facts.normal is None and "preço normal" in facts.note
    assert gather(sender, FakeCiss(), poster(), "501").code == MILK  # do código interno para o de barras
    assert gather(sender, None, poster(model="two", second="7,99", price="10,00"), MILK).normal == Decimal("10.00")
