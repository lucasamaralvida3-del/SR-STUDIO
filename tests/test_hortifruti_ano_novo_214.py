"""Beta 2.14: Ofertas do Hortifruti com a logo dourada, igual à de sempre no resto."""
from __future__ import annotations

import pytest
from PIL import Image, ImageChops
from test_personagem_118 import _boxes, _codes, _flyer

from srstudio.graphics2 import date_label, flyer_themes
from srstudio.graphics2 import reference_flyers as ref

NEW, OLD = "ofertas-hortifruti-ano-novo", "ofertas-hortifruti"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


def test_so_a_logo_mudou_e_ela_e_dourada():
    new, old = (Image.open(ref._campaign_asset(key, "background")["path"]).convert("RGB") for key in (NEW, OLD))
    changed = ImageChops.difference(new, old).point(lambda value: 255 if value > 48 else 0).getbbox()
    assert changed[0] >= 76 and changed[1] >= 8 and changed[2] <= 498 and changed[3] <= 308
    pixels = list(new.crop((96, 18, 474, 296)).getdata())
    assert not any(blue > 200 and red < 60 for red, _green, blue in pixels) and sum(red > 200 and 130 < green < 210 and blue < 110 for red, green, blue in pixels) > 3000
    assert ref._campaign_asset(NEW, "seal")["sha256"] == ref._campaign_asset(OLD, "seal")["sha256"]


@pytest.mark.parametrize("model", ["original", "grade"])
def test_os_mesmos_estilos_para_qualquer_quantidade(model):
    for count in (1, 2, 3, 5, 6, 8, 10, 11, 23):
        session, _router = _flyer(NEW, count, model=model, date="31/12/2026")
        usual, _other = _flyer(OLD, count, model=model, date="31/12/2026")
        assert _codes(session) == [str(i) for i in range(count)]
        for page, same in zip(session.document.pages, usual.document.pages, strict=True):
            assert page.metadata["campaign_id"] == NEW
            assert [(box.x, box.y, box.right, box.bottom) for box in _boxes(page, strip=True)] == [(box.x, box.y, box.right, box.bottom) for box in _boxes(same, strip=True)]
            assert any(node.metadata.get(date_label.NODE) or node.metadata.get("campaign_date_label") for node in page.nodes.values())  # "somente dia"


def test_esta_na_lista_com_a_etiqueta_ano_novo():
    rows = {row["id"]: row for row in flyer_themes.flyer_themes()}
    assert (rows[NEW]["group"], rows[NEW]["name"], rows[NEW]["tag"]) == ("Terça Verde", "Ofertas do Hortifruti", "Ano Novo") and rows[NEW]["picture"] and rows[NEW]["seal"]


@pytest.mark.parametrize(("name", "campaign"), [("OFERTAS DO HORTIFRUTI ANO NOVO.xlsx", NEW), ("OFERTAS DO HORTIFRUTI.xlsx", OLD), ("TERÇA VERDE ANO NOVO.xlsx", "terca-verde-ano-novo")])
def test_o_nome_da_planilha_abre_ele(name, campaign):
    assert ref.hinted_campaign(name) == campaign
