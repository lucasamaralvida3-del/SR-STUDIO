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
from srstudio.graphics2.tv_type import deal_block, deal_lines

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
    assert deal_lines(cafe) == []
    assert [line for line, _strong in deal_lines(picanha)] == ["NA PROMOÇÃO R$ 69,90 KG", "LIMITE 2 KG POR CPF", "NO CLUBE SR"]
    assert deal_lines(picanha, below=True)[0] == ("NO CLUBE SR", True)


def test_tag_only_when_there_is_something_to_say() -> None:
    plain = {"promo": "", "limit": ""}
    assert deal_block(plain, 400, 50, "#401010", "#FFFFFF", "#FFD23F") is None
    tag = deal_block({"promo": "7,49", "promo_unit": "CADA", "limit": "LIMITE 3 UN POR CPF"}, 300, 40, "#401010", "#FFFFFF", "#FFD23F")
    assert tag.width <= 302 and tag.height >= 3 * 40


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
    assert tall.height > short.height * 1.1


def test_sheet_helper_reports_nothing_without_tag() -> None:
    sheet = Sheet(Kit(1 / 6, "#7A1F1F"), plan_of("solto", 3).spots[1].rect)
    assert sheet.deal_size(Offer({"promo": "", "limit": ""}, None), 400, 40) == (0.0, 0.0)
    assert sheet.deal(Offer({"promo": "", "limit": "LIMITE 1 UN POR CPF"}, None), 3000, 500, 400, 40)[1] > 0
    assert isinstance(Spot(0, plan_of("solto", 3).spots[1].rect), Spot)
