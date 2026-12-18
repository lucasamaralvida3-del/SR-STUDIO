"""Aba TV: Clube, promoção e limite por CPF aparecem em todos os layouts, não só nos cartões."""
from __future__ import annotations

import pytest
from PIL import Image
from test_flyer_check_beta91 import _built
from test_sheet_sections_beta88 import _sheet, isolated_home  # noqa: F401
from test_tv_studio_beta100 import SIZE
from test_wall_beta99 import fake_drawing

from srstudio.graphics2 import tv_plan, wall_export
from srstudio.graphics2 import wall_video as video
from srstudio.graphics2.tv_layouts import LAYOUTS, Kit, Offer, Sheet, Spot, plan_of, spot_piece
from srstudio.graphics2.tv_type import caption_rows, captions, info_pill, price_block, promo_plate

HEADER = ["CODIGO", "ENTRADA", "PRODUTO", "VENDA", "PROMOÇÃO", "CLUBE", "LIMITE"]
ROWS = [(300, "KG", "PICANHA BOVINA", 89.9, 69.9, 64.9, 2), (301, "UN", "ARROZ TIO JOAO 5KG", 30.0, 24.9, None, 3),
        (302, "UN", "CAFE PILAO 500G", 22.0, 17.9, None, None), (303, "UN", "OLEO SOJA 900ML", 9.0, 7.49, 6.99, None)]
EXTRA = [(310 + i, "UN", f"FEIJAO MARCA{i} 1KG", 9.0, 7.0 - i * .1, None, None) for i in range(8)]


@pytest.fixture
def cast_of(tmp_path, monkeypatch):
    fake_drawing(monkeypatch)
    router = _built(_sheet(tmp_path / "a.xlsx", (("OFERTAS DA ECONOMIA SANJU 14 A 15/12/2026", HEADER, ROWS + EXTRA),)))
    walls = tv_plan.plan_walls(router.session.document)
    items = [item for wall in walls for item in wall.items]

    def make(layout: str) -> video.Cast:
        wall = wall_export.Wall(walls[0].page, items[: LAYOUTS[layout].most], layout=layout)
        return video.Cast(router.session.document, [wall], video.Stage(SIZE), tmp_path, bank=video.preview_bank(), sharp=1 / 6)
    return make


def _by_name(cast: video.Cast) -> dict[str, dict[str, str]]:
    return {texts["name"]: texts for texts in (cast.texts(0, place) for place in range(len(cast.walls[0].items)))}


def test_texts_carry_club_promotion_and_limit_like_the_flyer(cast_of) -> None:
    texts = _by_name(cast_of("solto"))
    picanha = next(value for name, value in texts.items() if "PICANHA" in name)
    assert (picanha["integer"], picanha["cents"]) == ("64", ",90") and picanha["promo"] == "69,90" and picanha["promo_unit"] == "KG"
    assert picanha["limit"] == "LIMITE 2 KG POR CPF"
    arroz = next(value for name, value in texts.items() if "ARROZ" in name)
    assert arroz["promo"] == "" and arroz["limit"] == "LIMITE 3 UN POR CPF"
    oleo = next(value for name, value in texts.items() if "OLEO" in name)
    assert oleo["promo"] == "7,49" and oleo["promo_unit"] == "CADA" and oleo["limit"] == ""
    cafe = next(value for name, value in texts.items() if "CAFE" in name)
    assert caption_rows(cafe) == 0 and promo_plate(cafe, 50, "#401010", "#FFFFFF") is None and info_pill(cafe, 30, "#401010", "#FFFFFF") is None
    assert captions(picanha) == ("NO CLUBE SR", "LIMITE 2 KG POR CPF") and captions(oleo) == ("NO CLUBE SR", "")
    assert captions(arroz) == ("", "LIMITE 3 UN POR CPF")


def test_encarte_pieces_promotion_plate_and_club_seal() -> None:
    """Como no encarte: plaquinha "NA PROMOÇÃO" (79 x 48) com o preço em miniatura e o selo do Clube e do limite."""
    texts = {"promo": "31,77", "promo_unit": "CADA", "limit": "LIMITE 2 UN POR CPF"}
    plate = promo_plate(texts, 96, "#FFD23F", "#105594")
    assert plate.height == 96 and plate.width >= 96 * 79 / 48 - 1
    seal = info_pill(texts, 30, "#FFD23F", "#105594")
    line = info_pill(texts, 30, "#FFD23F", "#105594", one_line=True)
    assert seal.height > line.height and line.width > seal.width
    assert info_pill(texts, 30, "#FFD23F", "#105594", width=120).width <= 121
    plain = price_block({"currency": "R$", "integer": "29", "cents": ",86", "unit": "CADA", **texts}, 400, 200, "#000000")
    noted = price_block({"currency": "R$", "integer": "29", "cents": ",86", "unit": "CADA", **texts}, 400, 200, "#000000", notes=True)
    assert noted.height > plain.height  # o preço do layout fica limpo; as linhas pequenas só quando pedidas


@pytest.mark.parametrize("layout", [key for key in LAYOUTS if key != "cartoes"])
def test_every_layout_draws_the_tag_and_keeps_it_inside_the_tv(layout: str) -> None:
    kit = Kit(1 / 6, "#7A1F1F")
    photo = Image.new("RGBA", (300, 400), (200, 40, 40, 255))
    base = {"name": "PICANHA BOVINA", "currency": "R$", "integer": "64", "cents": ",90", "unit": "KG", "promo_unit": "KG"}
    for spot in plan_of(layout, LAYOUTS[layout].most).spots:
        plain = spot_piece(layout, kit, spot, Offer({**base, "promo": "", "limit": ""}, photo))
        full = spot_piece(layout, kit, spot, Offer({**base, "promo": "69,90", "limit": "LIMITE 2 KG POR CPF"}, photo))
        before, after = plain.price.getchannel("A").histogram()[0], full.price.getchannel("A").histogram()[0]
        assert after < before, (layout, spot.kind)  # a etiqueta acrescentou desenho na camada do preço
        assert full.box == plain.box


def test_giant_and_card_back_show_the_tag_too(cast_of) -> None:
    cast = cast_of("cartoes")
    names = [cast.texts(0, place)["name"] for place in range(len(cast.walls[0].items))]
    picanha, cafe = (next(i for i, name in enumerate(names) if word in name) for word in ("PICANHA", "CAFE"))
    tall, short = cast.giant(0, picanha).digits.image, cast.giant(0, cafe).digits.image
    def colored(image) -> int:  # o preço é branco; a plaquinha e o selo têm a cor da campanha
        return sum(1 for r, g, b, a in image.getdata() if a > 200 and min(r, g, b) < 200)
    assert colored(tall) > 50 and colored(short) == 0


def test_sheet_adds_pieces_and_tells_where() -> None:
    sheet = Sheet(Kit(1 / 6, "#7A1F1F"), plan_of("solto", 3).spots[1].rect)
    kit = sheet.kit
    assert sheet.add(None, 0, 0) is None
    assert kit.plate({"promo": "", "limit": "LIMITE 1 UN POR CPF"}, 100, "#FFD23F", "#000000") is None
    assert kit.info({"promo": "", "limit": "LIMITE 1 UN POR CPF"}, 30, "#FFD23F", "#000000") is not None
    assert kit.mini_star({"promo": "7,49", "promo_unit": "CADA"}, 200, "#FFD23F", "#000000") is not None
    at = sheet.add(kit.plate({"promo": "7,49", "promo_unit": "CADA"}, 100, "#FFD23F", "#000000"), 3000, 500, ax=1.0, ay=1.0)
    assert at is not None and abs(at.right - 3000) < 1 and abs(at.bottom - 500) < 1
    assert isinstance(Spot(0, plan_of("solto", 3).spots[1].rect), Spot)
