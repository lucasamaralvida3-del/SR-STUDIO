"""Encarte animado: movimento, peças e arquivo final."""
from __future__ import annotations

import pytest
from PIL import Image
from test_lead_and_tv_beta97 import _flyer
from test_sheet_sections_beta88 import isolated_home  # noqa: F401

from srstudio.graphics2 import video_export as video


def _scene(products: int = 4) -> video.Scene:
    page = Image.new("RGB", (216, 270), "#224466")
    sprites = [video.Sprite(Image.new("RGBA", (60, 40), "yellow"), 150, 40, kind="seal")]
    for number in range(products):
        sprites += [video.Sprite(Image.new("RGBA", (50, 40), "white"), 40 + number * 45, 150, kind="photo"),
                    video.Sprite(Image.new("RGBA", (30, 20), "red"), 50 + number * 45, 165, kind="price")]
    scene = video.Scene(page, page.copy(), sprites)
    video.schedule(scene, list(range(products)))
    return scene


def test_each_offer_enters_in_turn_and_the_price_lands_after_the_photo() -> None:
    scene = _scene()
    photos = [s for s in scene.sprites if s.kind == "photo"]
    prices = [s for s in scene.sprites if s.kind == "price"]
    assert [s.start for s in photos] == sorted(s.start for s in photos)
    assert all(price.start > photo.start for photo, price in zip(photos, prices, strict=True))
    assert video.pose(prices[0], prices[0].start - .01, scene, 0) is None
    assert video.pose(prices[0], prices[0].start + .001, scene, 0)[0] > 1.8
    assert video.pose(prices[0], prices[0].start + video.SLAM + .5, scene, 0)[:2] == (1.0, 1.0)
    assert video.pose(photos[0], photos[0].start + video.ENTER, scene, 0)[:2] == pytest.approx((1.0, 1.0))


def test_frames_have_the_size_of_the_screen_and_the_last_hold_is_complete() -> None:
    scene = _scene()
    size = (216, 384)
    made = list(video.frames(scene, size, Image.new("RGB", size, "black"), (0, 57)))
    assert len(made) == round(scene.duration * video.FPS) and {f.size for f in made} == {size}
    hold = made[round((scene.settled + .25) * video.FPS)]
    assert hold.getpixel((50, 57 + 165)) == (255, 0, 0) and hold.getpixel((150, 57 + 40)) == (255, 255, 0)


class _Recorder:
    made: list = []

    def __init__(self, path, size) -> None:
        self.path, self.size, self.count, self.closed = path, size, 0, False
        path.write_bytes(b"x")
        _Recorder.made.append(self)

    def write(self, image) -> None:
        assert image.size == self.size
        self.count += 1

    def close(self) -> None:
        self.closed = True

    def abort(self) -> None:
        self.closed = True


def test_failure_leaves_no_half_video(tmp_path, monkeypatch) -> None:
    router = _flyer(tmp_path, 7)
    monkeypatch.setattr(video, "build_scene", lambda *_a: (_ for _ in ()).throw(RuntimeError("sem memória")))
    target = tmp_path / "saida"
    target.mkdir()
    with pytest.raises(RuntimeError):
        video.export_video(router.session.document, target / "encarte.mp4", writer=_Recorder)
    assert list(target.iterdir()) == []


def test_empty_flyer_is_explained(tmp_path) -> None:
    from srstudio.graphics2.model import GraphicsDocument
    with pytest.raises(ValueError, match="Monte o encarte"):
        video.export_video(GraphicsDocument(), tmp_path / "a.mp4", writer=_Recorder)


def test_pieces_put_together_are_the_flyer(tmp_path) -> None:
    pytest.importorskip("PySide6")
    from PIL import ImageChops

    from srstudio.graphics2.export_output import export_png
    router = _flyer(tmp_path, 7)
    document = router.session.document
    before = document.to_dict()
    scene = video.build_scene(document, document.pages[0], 540, tmp_path)
    assert scene.products == 7 and sum(s.kind == "photo" for s in scene.sprites) == 7 and scene.sprites[0].kind == "seal"
    canvas = scene.final.copy()
    for sprite in scene.sprites:
        if sprite.kind != "photo":
            video._draw(canvas, sprite, (1.0, 1.0, 0.0, 0.0), (0, 0))
    export_png(document, tmp_path / "inteiro.png", page_index=0, target_width=540)
    whole = Image.open(tmp_path / "inteiro.png").convert("RGB")
    difference = ImageChops.difference(canvas, whole).convert("L").point(lambda v: 255 if v > 40 else 0)
    assert sum(difference.histogram()[255:]) < 540 * 675 * .01
    assert document.to_dict() == before


def test_mp4_opens_in_any_phone(tmp_path) -> None:
    av = pytest.importorskip("av")
    pytest.importorskip("PySide6")
    router = _flyer(tmp_path, 4)
    seen = []
    path, seconds = video.export_video(router.session.document, tmp_path / "encarte", video_format="feed", progress=lambda p, _t: seen.append(p))
    assert path.name == "encarte.mp4" and seen == sorted(seen) and not list(tmp_path.glob(".*parte*"))
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        assert (stream.width, stream.height, stream.codec_context.pix_fmt, stream.codec_context.name) == (1080, 1350, "yuv420p", "h264")
        assert float(container.duration / av.time_base) == pytest.approx(seconds, abs=.2)
