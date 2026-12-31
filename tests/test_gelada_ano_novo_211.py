"""Beta 2.11: Hora da Gelada com a logo dourada, com os mesmos modelos da versão de Natal."""
from __future__ import annotations

import json

import pytest
from PIL import Image, ImageChops

from srstudio.graphics2 import layout_memory as memory
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.flyer_themes import flyer_themes
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.reference_flyers import hinted_campaign

NEW, OLD = "hora-da-gelada-ano-novo", "hora-da-gelada-natal"


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))


FIXED = ("image", "name", "integer", "cents", "unit", "club")


def test_os_mesmos_modelos_do_natal():
    new, old = (memory._memory()[key]["layouts"] for key in (NEW, OLD))
    assert sorted(len(item["slots"]) for item in new) == list(range(1, 11))
    for mine, usual in zip(new, old, strict=True):
        assert mine["texts"] == usual["texts"]
        assert [[slot[key] for key in FIXED] for slot in mine["slots"]] == [[slot[key] for key in FIXED] for slot in usual["slots"]]
        assert mine["background"] != usual["background"] and mine["ground"] == NEW


def test_a_promocao_fica_a_esquerda_da_tampinha_na_altura_do_preco():
    """Pedido de 31/12/2026: em cima da tampinha ficava feio."""
    for layout in memory._memory()[NEW]["layouts"]:
        for slot in layout["slots"]:
            price, promo = slot["integer"], slot["promo"]
            cap = max((plate for plate in slot["plates"] if "art" in plate), key=lambda plate: plate["z"])
            pieces = [plate for plate in slot["plates"] if plate.get("when") == "promo"]
            top, bottom = min(plate["rect"][1] for plate in pieces), max(plate["rect"][1] + plate["rect"][3] for plate in pieces)
            assert (top + bottom) / 2 == pytest.approx(price["cy"], abs=.1)
            assert max(plate["rect"][0] + plate["rect"][2] for plate in pieces) <= cap["rect"][0] + cap["rect"][2] * .08
            assert min(plate["rect"][0] for plate in pieces) >= 0
            for text in promo.values():
                assert text["cx"] + text["w"] / 2 < cap["rect"][0] + 4 and top <= text["cy"] <= bottom
            assert promo["integer"]["box"][0] + promo["integer"]["box"][1] / 2 < cap["rect"][0] + 8
            assert slot["image_z"] < min(plate["z"] for plate in pieces) and max(plate["z"] for plate in pieces) < cap["z"] < price["z"]
            if slot.get("limit"):
                assert slot["limit"]["cy"] + slot["limit"]["w"] / 2 <= top


def test_no_fundo_so_a_logo_mudou_e_ela_e_dourada():
    for mine, usual in zip(memory._memory()[NEW]["layouts"], memory._memory()[OLD]["layouts"], strict=True):
        new, old = (Image.open(memory._art_path(item["background"])).convert("RGB") for item in (mine, usual))
        assert new.size == old.size
        changed = ImageChops.difference(new, old).point(lambda value: 255 if value > 48 else 0).getbbox()
        assert changed[0] >= 1100 and changed[1] >= 10 and changed[2] <= 1500 and changed[3] <= 356
        inside = list(new.crop((1106, 16, 1494, 352)).getdata())
        assert not sum(blue > red + 60 for red, _green, blue in inside)  # nada do azul antigo
        assert sum(red > 200 and green > 130 and blue < 110 for red, green, blue in inside) > 5000


@pytest.mark.parametrize("count", (1, 2, 5, 8, 12))
def test_o_encarte_sai_com_todos_os_produtos(count):
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [{"id": str(n), "code": str(n), "name": f"CERVEJA {n} LATA 350ML", "price": 2.99 + n, "unit": "UN"} for n in range(count)]
    answer = GraphicsCommandRouter(session).dispatch({"name": "apply_reference_promotion", "campaign_id": NEW, "city": "santa-juliana", "date": "31/12/2026"})
    assert answer.ok, answer.message
    texts = " ".join(node.text for page in session.document.pages for node in page.nodes.values() if node.visible and node.text)
    assert all(f"CERVEJA {n}" in texts.replace("\n", " ") for n in range(count))
    assert "SANTA JULIANA" in texts and "31/12/2026" in texts


def test_aparece_em_bebidas_com_miniatura_e_data():
    row = next(item for item in flyer_themes() if item["id"] == NEW)
    assert "Ano Novo" in row.values() and "Hora da Gelada" in row.values()
    root = memory.memory_root()
    plates, labels = (json.loads((root / name).read_text(encoding="utf-8")) for name in ("date_plates.json", "date_labels.json"))
    for layout in memory._memory()[NEW]["layouts"]:
        assert (root / "thumbs" / f"{layout['id']}.webp").is_file()
        assert plates[layout["id"]] and labels[layout["id"]]["art"] == layout["background"]


@pytest.mark.parametrize(("name", "expected"), [("HORA DA GELADA ANO NOVO.xlsx", NEW), ("HORA DA GELADA RÉVEILLON.xlsx", NEW), ("HORA DA GELADA NATAL.xlsx", OLD), ("HORA DA GELADA.xlsx", "hora-da-gelada"), ("ANO NOVO.xlsx", "ano-novo")])
def test_o_nome_da_planilha_escolhe(name, expected):
    assert hinted_campaign(name) == expected
