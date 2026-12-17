"""Layouts do painel: lugares, desenho sem quadro branco e troca na aba TV."""
from __future__ import annotations

import pytest
from PIL import Image, ImageChops
from test_lead_and_tv_beta97 import _flyer
from test_sheet_sections_beta88 import isolated_home  # noqa: F401
from test_tv_studio_beta100 import SIZE, _do, _keys
from test_wall_beta99 import fake_drawing

from srstudio.graphics2 import tv_desk, tv_layouts, tv_plan, wall_export
from srstudio.graphics2 import wall_video as video
from srstudio.graphics2.tv_layouts import LAYOUTS, PAD, plan_of

EVERY = [(key, count) for key, layout in LAYOUTS.items() for count in range(1, layout.most + 1)]


def _wall(router, layout: str, count: int = 0):
    walls = tv_plan.plan_walls(router.session.document)
    items = [item for wall in walls for item in wall.items][: count or LAYOUTS[layout].most]
    return wall_export.Wall(walls[0].page, items, layout=layout)


def _cast(router, tmp_path, layout: str, count: int = 0) -> video.Cast:
    return video.Cast(router.session.document, [_wall(router, layout, count)], video.Stage(SIZE), tmp_path, bank=video.preview_bank(), sharp=1 / 6)


@pytest.mark.parametrize(("layout", "count"), EVERY)
def test_every_offer_has_a_place_inside_one_tv(layout: str, count: int) -> None:
    plan = plan_of(layout, count)
    assert {spot.item for spot in plan.spots} == set(range(count))
    for spot in plan.spots:
        r = spot.rect
        assert r.x >= 0 and r.y >= 0 and r.right <= wall_export.WIDTH + 1 and r.bottom <= wall_export.HEIGHT + 1
        assert int(r.x // wall_export.TV) == int((r.right - 1) // wall_export.TV)
    for one, a in enumerate(plan.spots):
        for b in plan.spots[one + 1:]:
            assert a.rect.right <= b.rect.x + 1 or b.rect.right <= a.rect.x + 1 or a.rect.bottom <= b.rect.y + 1 or b.rect.bottom <= a.rect.y + 1
    arts = [(x, x + wall_export.ART_W) for x in plan.arts]
    assert all(spot.kind == "hero" or spot.rect.right <= left + 1 or spot.rect.x >= right - 1 for spot in plan.spots for left, right in arts)
    screens = {int(spot.rect.x // wall_export.TV) for spot in plan.spots} | {int(x // wall_export.TV) for x in plan.arts}
    assert screens == {0, 1, 2}  # nenhuma TV fica vazia


@pytest.mark.parametrize("layout", tuple(LAYOUTS))
def test_layout_draws_every_layer_and_only_the_card_grid_is_white(tmp_path, monkeypatch, layout: str) -> None:
    fake_drawing(monkeypatch)
    cast = _cast(_flyer(tmp_path, 24), tmp_path, layout)
    scene = cast.scene(0)
    assert len(scene.pieces) == len(plan_of(layout, len(cast.walls[0].items)).spots)
    for piece in scene.pieces:
        assert piece.price.getchannel("A").getbbox() and piece.photo.getchannel("A").getbbox()
        assert piece.card.size == piece.photo.size == piece.price.size
        if piece.rect is not None:
            assert piece.box[0] >= (piece.rect.x - PAD - 2) / 6 and piece.box[2] <= (piece.rect.right + PAD + 8) / 6
    image = wall_export.compose(scene).convert("L")
    white = image.histogram()[250:]
    share = sum(white) / (image.width * image.height)
    assert share > .15 if layout == "cartoes" else share < .10


@pytest.mark.parametrize("layout", tuple(LAYOUTS))
def test_every_layout_works_with_every_kind_of_movement(tmp_path, monkeypatch, layout: str) -> None:
    fake_drawing(monkeypatch)
    router = _flyer(tmp_path, 24)
    walls, bank = [_wall(router, layout)], video.preview_bank()
    for style in ("risco", "cutelo", "baralho", "neon", "domino", "trio", "festa", "gelada", "holofote", "gigante", "esteira"):
        for photo in ("solta",) if style != "risco" else tv_plan.PHOTOS:
            program = video.make_program(router.session.document, video.Stage(SIZE), tmp_path, bank=bank, sharp=1 / 6, walls=walls,
                                         options={**tv_plan.OPTIONS, "layout": layout, "style": style, "photo": photo})
            for segment in program.segments[:8]:
                for share in (.2, .6):
                    assert program.frame(segment.start + int(segment.frames * share)).size == SIZE


def test_photo_of_the_highlight_is_free_fills_the_tv_or_sits_on_white(tmp_path, monkeypatch) -> None:
    from srstudio.graphics2.tv_motion import GIANTS, Look
    fake_drawing(monkeypatch)
    cast = _cast(_flyer(tmp_path, 11), tmp_path, "solto")
    tv = (SIZE[0] // 3, 0, 2 * SIZE[0] // 3, SIZE[1])

    def white(image) -> float:
        part = image.crop(tv).convert("L")
        return part.histogram()[255] / (part.width * part.height)
    for name, (_label, draw) in GIANTS.items():
        if name == "pertinho":
            continue  # a foto fica na primeira TV
        frames = {mode: draw(Look(cast.stage), cast.giant(0, 0, "", mode), 3.0) for mode in tv_plan.PHOTOS}
        assert white(frames["quadro"]) > .08 > white(frames["solta"]), name
    photo = cast.giant(0, 0, "", "tela").photo
    assert photo.image.width >= SIZE[0] // 3 - 1 and photo.image.height == SIZE[1] and photo.image.getchannel("A").getextrema() == (255, 255)


def test_white_around_a_photo_is_removed_and_the_product_stays() -> None:
    photo = Image.new("RGBA", (400, 300), "#FFFFFF")
    photo.paste("#BB2211", (100, 80, 300, 220))
    photo.paste("#FFFFFF", (180, 130, 220, 170))  # branco de dentro do produto fica
    cut = video._cut(photo)
    assert abs(cut.width - 200) < 14 and abs(cut.height - 140) < 14
    assert cut.getpixel((cut.width // 2, cut.height // 2)) == (255, 255, 255, 255)
    scene = Image.effect_noise((300, 200), 90).convert("RGBA")
    assert video._cut(scene).size == (300, 200)
    assert video._cut(Image.new("RGBA", (50, 50), (0, 0, 0, 0))) is None


def test_changing_the_layout_divides_the_screens_and_keeps_the_choices(tmp_path) -> None:
    router = _flyer(tmp_path, 24)
    everything = sorted(sum(_keys(router), []))
    first = _keys(router)[0]
    _do(router, "tv_lead", key=first[3])
    _do(router, "tv_set", values={"layout": "duplas"})
    screens = _keys(router)
    assert screens[0][0] == first[3] and max(map(len, screens)) <= 6 and sorted(sum(screens, [])) == everything
    _do(router, "tv_set", values={"layout": "cheia"})
    walls = tv_plan.plan_walls(router.session.document)
    assert max(len(wall.items) for wall in walls) == 3 and all(wall.layout == "cheia" for wall in walls)
    _do(router, "tv_set", values={"layout": "solto"})
    assert len(_keys(router)) <= len(screens) and _keys(router)[0][0] == first[3]


def test_a_layout_with_one_offer_per_tv_has_no_automatic_highlight(tmp_path) -> None:
    router = _flyer(tmp_path, 9)
    _do(router, "tv_set", values={"layout": "cheia"})
    assert all(wall.giants == [] for wall in tv_plan.plan_walls(router.session.document))
    key = _keys(router)[0][1]
    _do(router, "tv_giant", key=key)
    assert [wall.keys[i] for wall in tv_plan.plan_walls(router.session.document) for i in wall.giants] == [key]


def test_desk_lists_layouts_and_places(tmp_path) -> None:
    router = _flyer(tmp_path, 24)
    for layout in LAYOUTS:
        _do(router, "tv_set", values={"layout": layout}) if layout != "solto" else None
        desk = tv_desk.desk(router.session.document)
        assert desk["options"]["layout"] == layout and desk["most"] == LAYOUTS[layout].most
        assert [item["key"] for item in desk["screens"][0]["items"]] == _keys(router)[0]
    assert len(desk["layouts"]) == len(LAYOUTS) >= 10 and len(desk["photos"]) == 3


def test_still_panel_comes_out_in_the_chosen_layout(tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    router = _flyer(tmp_path, 9)
    images = []
    for layout in ("solto", "tabela"):
        _do(router, "tv_set", values={"layout": layout, "pace": "calma"})
        folder, count = wall_export.export_wall(router.session.document, tmp_path)
        files = sorted(folder.glob("*.png"))
        assert len(files) == count == len(tv_plan.plan_walls(router.session.document))
        with Image.open(files[0]) as opened:
            assert opened.size == (5760, 1080)
            images.append(opened.convert("RGB"))
    assert ImageChops.difference(*images).getbbox() is not None


def test_offer_without_photo_still_shows_name_and_price(tmp_path) -> None:
    kit = tv_layouts.Kit(1 / 6, "#470000")
    texts = {"name": "ACÉM BOVINO", "currency": "R$", "integer": "37", "cents": ",86", "unit": "KG"}
    for layout in LAYOUTS:
        if layout != "cartoes":
            spot = plan_of(layout, LAYOUTS[layout].most).spots[-1]
            piece = tv_layouts.spot_piece(layout, kit, spot.rect, tv_layouts.Offer(texts, None), 0, kind=spot.kind)
            assert piece.photo.getchannel("A").getbbox() is None and piece.price.getchannel("A").getbbox() and piece.card.getchannel("A").getbbox()
