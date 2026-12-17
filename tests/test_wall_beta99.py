"""Painel de 3 TVs: distribuição, medidas, imagem parada e vídeo."""
from __future__ import annotations

import pytest
from PIL import Image
from test_lead_and_tv_beta97 import _flyer
from test_sheet_sections_beta88 import isolated_home  # noqa: F401

from srstudio.graphics2 import layout_memory as memory
from srstudio.graphics2 import wall_export as wall
from srstudio.graphics2 import wall_video as video
from srstudio.graphics2.campaign_change import change_campaign


def test_walls_share_the_products_and_never_pass_eleven() -> None:
    assert wall.split_walls(33) == [11, 11, 11] and wall.split_walls(12) == [6, 6] and wall.split_walls(0) == []
    for total in range(1, 80):
        sizes = wall.split_walls(total)
        assert sum(sizes) == total and max(sizes) <= 11 and max(sizes) - min(sizes) <= 1


@pytest.mark.parametrize("count", range(11))
def test_no_card_falls_on_the_seam_between_two_tvs(count: int) -> None:
    cells = wall.cells(count)
    assert len(cells) == count == sum(wall.SHARE[count])
    plate = 9 * wall.SCALE  # a plaqueta passa um pouco da moldura
    for cell in cells:
        assert int(cell.x // wall.TV) == int((cell.right + plate) // wall.TV) and cell.x % wall.TV >= wall.MARGIN - 1
        assert cell.y >= 40 and cell.bottom <= 1040
    for one, a in enumerate(cells):
        for b in cells[one + 1:]:
            assert a.right <= b.x or b.right <= a.x or a.bottom <= b.y or b.bottom <= a.y
    arts = wall.art_places(count)
    assert all(x // wall.TV == (x + wall.ART_W - 1) // wall.TV for x in arts)
    assert not any(cell.x < x + wall.ART_W and cell.right > x for cell in cells for x in arts)


def test_full_wall_uses_the_measures_of_the_store_panel() -> None:
    first = [(round(c.x), round(c.y), round(c.width), round(c.height)) for c in wall.cells(10)[:4]]
    assert first == [(904, 40, 976, 486), (904, 554, 976, 486), (1960, 40, 906, 486), (2894, 40, 906, 486)]


def test_every_product_once_and_the_chosen_lead_opens_the_wall(tmp_path) -> None:
    document = _flyer(tmp_path, 7).session.document
    walls = wall.plan_walls(document)
    codes = [item["product"]["code"] for w in walls for item in w.items]
    expected = [s.metadata["original_product_snapshot"]["code"] for p in document.pages for s in p.slots.values() if s.product_id]
    assert sorted(codes) == sorted(expected) and len(walls) == len(wall.split_walls(len(expected)))


@pytest.mark.parametrize("campaign", ("quinta-file", "terca-verde", "fds-ofertao", "natal-economia", "ano-novo"))
def test_wall_document_has_art_without_offers_and_cards_in_place(tmp_path, campaign: str) -> None:
    session = _flyer(tmp_path, 7).session
    if campaign != "quinta-file":
        change_campaign(session, campaign)
    before = session.document.to_dict()
    planned = wall.plan_walls(session.document)[0]
    made = wall.wall_document(session.document, planned)
    assert session.document.to_dict() == before  # o encarte aberto não muda
    art, board = made.pages
    assert not art.slots and any(node.kind.value == "image" for node in art.nodes.values())
    assert len(board.slots) == len(planned.items) - 1 + len(wall.art_places(len(planned.items) - 1))
    card, photo, price = wall.layers_of(board)
    assert len(photo) == len(board.slots) and not card & price and not photo & (card | price)
    for slot in board.slots.values():
        assert slot.node_by_role["name"] in card and slot.node_by_role["price_reais"] in price
    if memory.is_learned_campaign(campaign):
        assert art.metadata["campaign_id"] == campaign and wall.date_of(art)


def _fake_scene(_document, planned, _folder) -> wall.Scene:
    base = Image.new("RGB", (wall.WIDTH, wall.HEIGHT), "#301010")
    scene = wall.Scene(base, base.copy(), color="#470000")
    places = [(x + 22, 432, 820, 578) for x in wall.art_places(len(planned.items) - 1)]
    places += [(round(c.x), round(c.y), round(c.width), round(c.height)) for c in wall.cells(len(planned.items) - 1)]
    for x, y, w, h in places:
        box = (x - 10, y - 10, x + w + 10, y + h + 10)
        size = (box[2] - box[0], box[3] - box[1])
        card, photo, price = (Image.new("RGBA", size, (0, 0, 0, 0)) for _ in range(3))
        card.paste("#FFFFFF", (10, 10, 10 + w, 10 + h))
        photo.paste("#CC3322", (w // 3, h // 3, 2 * w // 3, 2 * h // 3))
        price.paste("#470000", (w - 230, h - 120, w + 10, h + 10))
        scene.pieces.append(wall.Piece(box, card, photo, price))
    return scene


def _fake_giant(_document, _wall, _item, scene, stage, _folder) -> video.Giant:
    def part(size, color, x, y):
        return stage.sprite(Image.new("RGBA", size, color), x, y)
    return video.Giant(stage.fit(scene.backdrop), part((1800, 960), "#FFFFFF", 1980, 60), part((900, 300), "#EEEEEE", 400, 350),
                       part((900, 600), "#CC3322", 2400, 240), part((1500, 700), "#470000", 4000, 190), None)


class _Frames:
    made: list = []

    def __init__(self, path, size) -> None:
        self.size, self.first, self.last, self.count = size, None, None, 0
        path.write_bytes(b"x")
        _Frames.made.append(self)

    def write(self, image) -> None:
        assert image.size == self.size and image.mode == "RGB"
        self.first = self.first or image.copy()
        self.last, self.count = image, self.count + 1

    def close(self) -> None:
        pass

    abort = close


@pytest.mark.parametrize("style", tuple(video.STYLES))
def test_video_repeats_without_a_jump_and_lasts_what_it_says(tmp_path, monkeypatch, style: str) -> None:
    from PIL import ImageChops
    monkeypatch.setattr(video, "build_scene", _fake_scene)
    monkeypatch.setattr(video, "build_giant", _fake_giant)
    monkeypatch.setattr(video, "FPS", 10)
    monkeypatch.setattr(video, "SPEED", 18)
    monkeypatch.setattr(video, "_belt_cards", lambda _d, _w, items, wide, tall, _f: [
        Image.new("RGBA", (round(wide) + 28, round(tall) + 28), (0, (i * 9) % 255, 90, 255)) for i in range(len(items))])
    document = _flyer(tmp_path, 7).session.document
    percents = []
    size = (960, 180)
    target, seconds = video.export_wall_video(document, tmp_path / "painel", style=style, writer=_Frames, size=size,
                                              progress=lambda percent, _text: percents.append(percent))
    made = _Frames.made[-1]
    assert target == tmp_path / "painel.mp4" and target.is_file()
    assert made.count == round(video.seconds_of(style, wall.plan_walls(document)) * 10) and seconds == made.count / 10
    assert percents == sorted(percents) and percents[-1] <= 99
    changed = ImageChops.difference(made.first, made.last).convert("L").point(lambda v: 255 if v > 60 else 0)
    assert changed.histogram()[255] < .16 * size[0] * size[1]


def test_failure_leaves_nothing_behind(tmp_path, monkeypatch) -> None:
    document = _flyer(tmp_path, 7).session.document
    target = tmp_path / "saida"
    target.mkdir()

    def broken(*_args):
        raise RuntimeError("sem memória")
    monkeypatch.setattr(video, "build_scene", broken)
    monkeypatch.setattr(wall, "build_scene", broken)
    with pytest.raises(RuntimeError):
        video.export_wall_video(document, target / "painel.mp4", writer=_Frames)
    with pytest.raises(RuntimeError):
        wall.export_wall(document, target)
    assert list(target.iterdir()) == []


def test_empty_flyer_explains_what_is_missing(tmp_path) -> None:
    from srstudio.graphics2.model import GraphicsDocument
    for run in (lambda: wall.export_wall(GraphicsDocument(), tmp_path), lambda: video.export_wall_video(GraphicsDocument(), tmp_path / "a.mp4")):
        with pytest.raises(ValueError, match="Monte o encarte"):
            run()


def test_real_drawing_matches_the_size_of_the_panel(tmp_path) -> None:
    pytest.importorskip("PySide6")
    document = _flyer(tmp_path, 7).session.document
    folder, count = wall.export_wall(document, tmp_path)
    files = sorted(folder.glob("*.png"))
    assert len(files) == count == len(wall.plan_walls(document))
    with Image.open(files[0]) as image:
        assert image.size == (5760, 1080) and image.mode == "RGB"
        assert image.getpixel((2000, 300)) == (255, 255, 255)  # dentro de um cartão
