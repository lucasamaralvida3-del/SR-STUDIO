"""Beta 1.46: Ofertas do Hortifruti, sem Natal."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from test_personagem_118 import _boxes, _codes, _flyer

from srstudio.graphics2 import flyer_themes
from srstudio.graphics2 import reference_flyers as ref

NEW = "ofertas-hortifruti"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


@pytest.mark.parametrize("model", ["original", "grade"])
def test_takes_any_number_of_products(model):
    for count in (1, 2, 3, 6, 10, 11, 23):
        session, router = _flyer(NEW, count, model=model, date="26 A 28/03/2027")
        assert _codes(session) == [str(i) for i in range(count)], count
        for page in session.document.pages:
            assert page.metadata["campaign_id"] == NEW
            assert all(box.x >= -1 and box.right <= 1081 and box.bottom <= 1297 for box in _boxes(page, strip=True))
        assert router.dispatch({"name": "undo"}).ok


def test_it_is_in_the_list_with_the_other_green_ones():
    rows = {row["id"]: row for row in flyer_themes.flyer_themes()}
    assert rows[NEW]["group"] == "Terça Verde" and rows[NEW]["tag"] == "Novo" and rows[NEW]["picture"]


@pytest.mark.parametrize(("name", "campaign"), [
    ("OFERTAS DO HORTIFRUTI.xlsx", NEW), ("OFERTAS DO HORTIFRUTI NOVA PONTE 04-09.xlsx", NEW), ("HORTIFRUTI.xlsx", "terca-verde"),
    ("TERÇA VERDE OFERTAS DO HORTIFRUTI.xlsx", "terca-verde"), ("OFERTAS DO HORTIFRUTI NATAL.xlsx", "hortifruti-natal"),
    ("OFERTAS DO HORTIFRUTI RÉVEILLON.xlsx", "ofertas-hortifruti-ano-novo")])
def test_sheet_name_opens_the_right_one(name, campaign):
    assert ref.hinted_campaign(name) == campaign


def test_every_release_starts_from_the_beta_before_it():
    """A 1.46 quase saiu apontando para a 1.44: a atualização pequena é sempre feita a partir da versão anterior."""
    folder = Path(__file__).resolve().parents[1] / ".github" / "workflows"
    for path in folder.glob("beta-*-release.yml"):
        number = int(path.name.split("-")[1])
        if number < 142:
            continue
        text = path.read_text(encoding="utf-8")
        before = {200: 153}.get(number, number - 1)  # a Beta 2.0 (200) veio logo depois da 1.53
        assert set(re.findall(r"gh release download g2-beta-(\d+)", text)) == {str(before)}, path.name
        assert set(re.findall(r"--delta-base promotion/SR_STUDIO_G2_BETA_(\d+)_", text)) == {str(before)}, path.name
        assert set(re.findall(r"--beta (\d+)", text)) == {str(number)}, path.name
