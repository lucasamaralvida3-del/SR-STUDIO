"""Beta 2.0: o que cada promoção deu, o que vale repetir e o texto do WhatsApp."""
from __future__ import annotations

import os
from datetime import date, timedelta
from decimal import Decimal

import pytest
from test_montador_200 import BY_NAME, Club, Store, _until

from srstudio.posters.promo_list import Line, ListShelf, PromoList, Variant
from srstudio.posters.share_text import nice_name, whatsapp
from srstudio.products.ciss import CissError, CissLink, Deal
from srstudio.products.match import Memory
from srstudio.products.promo_data import PromoData
from srstudio.products.results import FAIR, GOOD, TRAFFIC, WEAK, ResultBook, outcome_of

TODAY = date(2026, 12, 29)
needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


def deal(price="15", cost="10", normal="20", sold="30", usual="10", start=date(2026, 12, 1), days=1) -> Deal:
    return Deal(start, start + timedelta(days=days), Decimal(price), Decimal(cost), None if sold is None else Decimal(sold), None if usual is None else Decimal(usual), normal=Decimal(normal))


@pytest.mark.parametrize(("made", "kind", "gain", "words"), [
    (deal(), GOOD, "50.00", "vendeu 3 vezes o normal e sobrou R$ 50,00 a mais"), (deal(price="11"), TRAFFIC, "-70.00", "a menos por dia"), (deal(sold="11"), WEAK, "-45.00", "só deu desconto"),
    (deal(sold="14", price="19"), FAIR, "26.00", "1,4 vezes"), (deal(cost="0"), GOOD, "", "3 vezes o normal."), (deal(usual="0"), GOOD, "150.00", "antes quase não vendia")])
def test_what_a_promotion_gave(made, kind, gain, words):
    found = outcome_of("1", "CAFE", made)
    assert (found.kind, found.gain) == (kind, gain) and words in found.text


def test_without_sales_there_is_no_result():
    assert outcome_of("1", "X", deal(sold=None)) is None and outcome_of("1", "X", deal(sold="0", usual="0")) is None


def test_the_memory_keeps_the_newest_finished_promotion(tmp_path):
    book = ResultBook(tmp_path / "resultados.json")
    book.learn("1", "CAFE", [deal(start=date(2026, 12, 28), days=3, sold="99"), deal(start=date(2026, 12, 1), sold="25"), deal(start=date(2026, 11, 1))], TODAY)
    book.learn("2", "ARROZ", [], TODAY)
    book.learn("3", "SABAO", [deal(start=date(2026, 12, 20), sold="60")], TODAY)
    book.save()
    again = ResultBook(book.path)
    assert again.found == book.found and again.found["1"].sold == "25" and "2" not in again.found
    assert [item.code for item in again.rows(GOOD)] == ["3", "1"] and [item.code for item in again.suggest((), TODAY)] == ["1"] and again.suggest({"1"}, TODAY) == []
    assert again.missing([("1", "2026-12-02"), ("2", "2026-12-29"), ("9", "2026-12-01")]) == ["2", "9"]
    book.path.write_text('{"seen": {}, "found": [{"code": 1}]}', encoding="utf-8")
    assert ResultBook(book.path).found == {}


def test_the_site_answer_brings_the_price_of_that_time(tmp_path, monkeypatch):
    link = CissLink(tmp_path / "ciss.json")
    row = {"inicio": "2026-12-01", "fim": "2026-12-02", "preco_promo": Decimal("15"), "preco_normal": Decimal("20"), "custo": Decimal("10"), "vendeu_dia": Decimal("30.5"), "antes_dia": 10}
    monkeypatch.setattr(link, "_ask", lambda _what, query: {"promocoes": [row]})
    [found] = link.deals("77")
    assert (found.normal, found.sold_day, found.usual_day) == (Decimal("20.00"), Decimal("30.5"), Decimal(10))


def test_what_already_came_is_kept_when_the_site_falls(tmp_path):
    class Falls(Store):
        def deals(self, code):
            if code == "2":
                raise CissError("fora do ar")
            return [deal()]
    data = PromoData(Falls(), Club(), Memory(tmp_path / "a.json"), results=ResultBook(tmp_path / "r.json"))
    with pytest.raises(CissError):
        data.learn([("1", "CAFE"), ("2", "ARROZ")])
    assert "1" in ResultBook(tmp_path / "r.json").found


# ---- WhatsApp ------------------------------------------------------------------------
def line(name, promo="", club="", unit="UN", limit="") -> Line:
    made = Line(name)
    made.fill([Variant("1", "", name, "20", "7.77")])
    made.promo, made.club, made.unit, made.limit = promo, club, unit, limit
    return made


def test_the_text_for_whatsapp_has_no_cost():
    made = PromoList("fds", "2026-12-31", "2027-01-01", lines=[line("ARROZ VASCONCELOS 5KG TP1", "24,90", "23,90"), line("COSTELA BOVINA", "29,9", unit="KG", limit="3"),
                                                               line("SABAO DE COCO", club="4,99"), Line("não achado")])
    text = whatsapp(made)
    assert text.startswith("🛒 *FIM DE SEMANA*\n📅 De 31/12 a 01/01\n") and "✅ Arroz Vasconcelos 5kg TP1: *R$ 24,90* (no Clube *R$ 23,90*)" in text
    assert "✅ Costela Bovina: *R$ 29,90* o kg · limite 3" in text and "✅ Sabao de Coco: *R$ 4,99* no Clube" in text and "7,77" not in text and "não achado" not in text
    with pytest.raises(ValueError):
        whatsapp(PromoList("fds", "", "", lines=[line("X", "1,00")]))


@pytest.mark.parametrize(("name", "nice"), [("COCA COLA 2,5L", "Coca Cola 2,5L"), ("LEITE UHT DELTA 1L INTEGRAL", "Leite UHT Delta 1L Integral"), ("OLEO SOJA ABC 900ML", "Oleo Soja Abc 900ml"), ("CREME DE LEITE 200G", "Creme de Leite 200g")])
def test_names_in_lower_case(name, nice):
    assert nice_name(name) == nice


# ---- Tela --------------------------------------------------------------------------------
@needs_screen
def test_the_results_window_teaches_and_adds_to_the_list(tmp_path, monkeypatch):
    import tkinter as tk

    from srstudio.app import builder_view, results_view

    class Sold(Store):
        def deals(self, code):
            return [deal(start=date.today() - timedelta(days=30))]
    monkeypatch.setattr(results_view.messagebox, "showwarning", lambda *args, **_kwargs: pytest.fail(str(args)))
    root = tk.Tk()
    try:
        root.geometry("1200x760")
        old = PromoList("fds", (date.today() - timedelta(days=30)).isoformat(), (date.today() - timedelta(days=29)).isoformat())
        code = BY_NAME["CAMPARI 998ML"]
        made = Line("campari")
        made.fill([Variant(code, "", "CAMPARI 998ML", "20", "10")])
        old.lines, old.saved = [made], "x"
        ListShelf(tmp_path / "listas").save(old)
        view = builder_view.BuilderView(root, tmp_path, PromoData(Sold(), Club(), Memory(tmp_path / "a.json"), results=ResultBook(tmp_path / "r.json")), desk={})
        view.results()
        window = next(child for child in view.winfo_children() if isinstance(child, results_view.ResultsWindow))
        assert not window.rows and "Buscar resultados" in window.empty.cget("text")
        window.ask()
        _until(root, lambda: not window.busy)
        assert list(window.rows) == [code] and window.tree.set(code, "times") == "3"
        window.ask()
        assert "em dia" in window.note.cget("text")
        window._toggle(code)
        window._use()
        _until(root, lambda: not view.busy and view.made.lines and view.made.lines[0].checked)
        assert view.made.lines[0].codes == {code}
        view.tree.selection_set(view.made.lines[0].id)
        view._paint_row()
        assert "3 vezes o normal" in view.issue.cget("text")
        view.vars["start"].set("31/12/2026")
        view.vars["end"].set("01/01/2027")
        view.made.lines[0].promo = "18,90"
        view.copy_text()
        assert "Campari 998ml: *R$ 18,90*" in root.clipboard_get()
    finally:
        root.destroy()
