"""Beta 1.41: fotos de produto dos encartes do Canva no banco, cada par nome/foto conferido no olho."""
from __future__ import annotations

import json
from hashlib import sha256

import pytest

from srstudio.graphics2.product_bank import bank_root, find_bank_photo


def test_every_name_has_its_photo_and_nothing_is_loose() -> None:
    items = json.loads((bank_root() / "index.json").read_text(encoding="utf-8"))["items"]
    names = [item["name"] for item in items]
    assert len(items) == len(set(names)) == 1215
    files = {path.name for path in (bank_root() / "images").glob("*.webp")}
    assert {item["image"] for item in items} <= files and len(files) == 1202
    for item in items:
        assert sha256((bank_root() / "images" / item["image"]).read_bytes()).hexdigest() == item["sha256"], item["name"]


@pytest.mark.parametrize("name", [
    "ENERGETICO RED BULL LATA 250ML", "RED BULL 250ML LT", "BATATA PRINGLES 109G", "CAIXINHA DE BOMBONS NESTLÉ ESPECIALIDADES 220G", "SHAMPOO SEDA 300/ 325ML",
    "FEIJÃO CARIOCA VASCONCELOS 1KG", "KIT GUARANÁ ANTÁRCTICA 2L + PEPSI 2L", "BEBIDA WHISKY WHITE HORSE 1L", "SALAMINHO ITALIANO SADIA 275G",
    "LÁPIS DE COR STARSCHOOL 12 CORES", "VENTILADOR DE COLUNA MALLORY PRETO 40CM 110V", "HAMBÚRGUER CASEIRO SR 95G", "ÁGUIA SANITÁRIA CANDURA 5L"])
def test_new_photos_are_found(name) -> None:
    assert find_bank_photo(name), name


@pytest.mark.parametrize("name", [
    "HIDRATANTE MONANGE 400ML",  # a foto do encarte era a de 200 ml
    "MILHO VERDE PREDILECTA SACHÊ 170G",  # a foto era de outra marca
    "TOALHAS UMEDECIDA MUNDO BITA 140UN",  # a foto era a de 120
    "CERVEJA IMPÉRIO PURO MALTE GARRAFA 275ML",  # a foto era a Ultra
    "EMPANADO DE FRANGO AUROGGETS CROCANTE 900G"])  # a mesma foto aparecia em dois pesos
def test_photo_that_did_not_match_the_name_stayed_out(name) -> None:
    assert not find_bank_photo(name), name
