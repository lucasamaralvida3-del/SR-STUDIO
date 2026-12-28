"""Beta 1.47: no Cartaz manual, a faixa de produto próximo à validade e o "VÁLIDO ATÉ"."""
from __future__ import annotations

import io
import json
import os
from dataclasses import replace
from datetime import date, timedelta

import pytest
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject

from srstudio.posters import expiry_band, manual
from srstudio.posters.core import PosterKind
from srstudio.posters.legacy_bridge import LegacyPosterBridge
from srstudio.posters.manual import ManualBook, ManualPoster

TODAY = date(2026, 12, 28)
ALL = {
    "one": ManualPoster("one", "Cerveja Imperio 350ml puro malte lt", "ofertas da economia!", "2,99", unit="À LATA", validity="10/01/2027"),
    "two": ManualPoster("two", "Cerveja Skol lata 350ml", "fim de semana", "13,49", "12,99", validity="10/01/2027"),
    "club": ManualPoster("club", "Óleo de soja Vitaliv 900ml", "", "15,94", validity="10/01/2027"),
    "wholesale": ManualPoster("wholesale", "Sabonete Protex 85g", "", "5,83", "3,69", "12"),
    "sale": ManualPoster("sale", "Bolacha araruta SR", "", "14,89"),
}
CASES = [(model, limit) for model in ALL for limit in (("", "6 UN") if manual.BY_ID[model].limit_file else ("",))]


@pytest.mark.parametrize("text,label", [
    ("10/01/2027", "VÁLIDO ATÉ"), ("29/12/2026", "VÁLIDO ATÉ"), ("29/12", "VÁLIDO ATÉ"), ("dia 10/01/2027", "VÁLIDO ATÉ"), ("28/12/2026", "VÁLIDO SOMENTE"),
    ("27/12/2026", "VÁLIDO SOMENTE"), ("28/12 A 30/12/2026", "VÁLIDO DE"), ("30, 31/12 E 01/01/2027", "VÁLIDO SOMENTE"), ("", "VÁLIDO DE")])
def test_a_date_ahead_is_until_and_today_is_only(text, label):
    assert manual.validity_label(text, TODAY) == label


def test_the_powerpoint_engine_gets_the_same_words_and_the_sheet_ones_do_not_change():
    ahead = f"{date.today() + timedelta(days=9):%d/%m/%Y}"
    product = manual.to_product(replace(ALL["one"], validity=ahead))
    assert LegacyPosterBridge()._promotion_jobs([product], "")[0]["validade_rotulo"] == "VÁLIDO ATÉ"
    assert manual.preview_texts(replace(ALL["one"], validity=ahead))["SR_VALIDADE"] == ("VÁLIDO ATÉ", ahead)
    product.metadata.pop("validity_label")
    assert LegacyPosterBridge()._promotion_jobs([product], "")[0]["validade_rotulo"] == "VÁLIDO SOMENTE"


def test_yesterdays_poster_is_not_reused_when_the_words_change(tmp_path):
    from srstudio.posters.staging import PosterStagingService

    staging = PosterStagingService(tmp_path)
    product = manual.to_product(ALL["one"])
    product.metadata["validity_label"] = "VÁLIDO ATÉ"
    first = staging.signature(product, PosterKind.PROMOTION)
    product.metadata["validity_label"] = "VÁLIDO SOMENTE"
    assert staging.signature(product, PosterKind.PROMOTION) != first


@pytest.mark.parametrize("model,limit", CASES)
def test_the_band_is_black_and_covers_nothing(model, limit):
    plain = replace(ALL[model], limit=limit)
    width = 760
    image = manual.preview(replace(plain, near_expiry=True), width).convert("L")
    spot = expiry_band.spot_for(model, bool(limit))
    k = width / spot.page[0]
    x, y, w, h = spot.band
    band = image.crop(tuple(round(v * k) for v in (x, y, x + w, y + h)))
    assert band.getpixel((4, 4)) < 30 and band.getextrema()[1] > 200  # fundo preto, letra branca
    base = manual.preview(plain, width).convert("L")
    if spot.name:
        first, last, new = (round(v * k) for v in spot.name)
        assert image.crop((0, 0, width, first)).tobytes() == base.crop((0, 0, width, first)).tobytes()
        assert min(image.crop((0, new + 1, width, round(y * k) - 1)).tobytes()) > 200  # um respiro branco entre o nome e a faixa
        below = max(last, round((y + h) * k) + 1)
        assert min(image.crop((round(x * k), round((y + h) * k) + 1, round((x + w) * k), round((y + h + .8) * k))).tobytes()) > 200
    else:
        below = round((y + h) * k) + 1
        assert min(base.crop(tuple(round(v * k) for v in (x, y, x + w, y + h))).tobytes()) > 200  # já era vazio
    assert image.crop((0, below, width, image.height)).tobytes() == base.crop((0, below, width, image.height)).tobytes()


def test_off_means_the_same_poster_as_always():
    assert not ManualPoster().near_expiry
    assert manual.with_band("a imagem", ALL["one"]) == "a imagem"


@pytest.mark.parametrize("model,limit", CASES)
def test_the_pdf_keeps_the_page_and_the_letters(model, limit):
    spot = expiry_band.spot_for(model, bool(limit))
    points = 72 / 25.4
    writer = PdfWriter()
    page = writer.add_blank_page(spot.page[0] * points, spot.page[1] * points)
    content = DecodedStreamObject()
    content.set_data(b"0 0 10 10 re f % letras em vetor")
    page[NameObject("/Contents")] = content
    source = io.BytesIO()
    writer.write(source)
    made = expiry_band.on_page(PdfReader(source).pages[0], spot)
    result, target = PdfWriter(), io.BytesIO()
    result.add_page(made)
    result.add_page(made)  # cópias
    result.write(target)
    pages = PdfReader(target).pages
    assert len(pages) == 2
    for item in pages:
        assert [round(float(v), 1) for v in item.mediabox[2:]] == [round(v * points, 1) for v in spot.page]
        inside = item["/Resources"]["/XObject"]
        assert b"letras em vetor" in inside["/SRPage"].get_data()
        assert inside["/SRBand"]["/Width"] == round(spot.band[2] * 20)
        steps = item.get_contents().get_data()
        assert steps.count(b"/SRPage Do") == (3 if spot.name else 1) and steps.count(b"/SRBand Do") == 1


def test_only_the_marked_poster_of_the_list_gets_the_band(tmp_path, monkeypatch):
    monkeypatch.setattr(LegacyPosterBridge, "windows_available", staticmethod(lambda: False))
    target = tmp_path / "lista.pdf"
    manual.make_pdf([replace(ALL["one"], near_expiry=True, copies=2), ALL["sale"]], target)
    marked = ["/SRBand" in (page["/Resources"].get("/XObject") or {}) for page in PdfReader(str(target)).pages]
    assert marked == [True, True, False]


def test_the_last_posters_remember_the_mark(tmp_path):
    path = tmp_path / "cartaz-manual.json"
    ManualBook(path).remember([replace(ALL["one"], near_expiry=True), ALL["sale"]])
    assert {item.model: item.near_expiry for item in ManualBook(path).items} == {"one": True, "sale": False}
    old = [{key: value for key, value in item.items() if key != "near_expiry"} for item in json.loads(path.read_text(encoding="utf-8"))]
    path.write_text(json.dumps(old), encoding="utf-8")
    assert not any(item.near_expiry for item in ManualBook(path).items)


@pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")
def test_the_screen_has_the_choice_in_every_model(tmp_path):
    import tkinter as tk

    from srstudio.app.manual_poster_view import ManualPosterView
    from srstudio.core.models import StudioProject

    root = tk.Tk()
    try:
        root.geometry("1200x760")
        view = ManualPosterView(root, StudioProject(), tmp_path)
        for model in manual.BY_ID:
            view.choose(model)
            root.update()
            if not manual.has_band(manual.BY_ID[model]):  # o "Meio a meio" (1.48) é de verdura: não tem a faixa
                assert not view.near_box.winfo_ismapped()
                continue
            assert "PRÓXIMO À VALIDADE" in str(view.near_box.cget("text")) and view.near_box.winfo_ismapped()
        view._fill(replace(ALL["one"]))
        assert not view.current().near_expiry
        view.near_box.invoke()
        assert view.current().near_expiry
        view.add()
        assert view.items[0].near_expiry and not view.current().near_expiry  # o próximo cartaz começa sem a faixa
        view._fill(view.items[0])
        assert view.near_expiry.get()
    finally:
        root.destroy()
