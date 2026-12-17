"""Efeitos especiais do painel: cenário vivo, foto viva, 3D, duelo, carrinho, assinatura; e a gravação mais rápida."""
from __future__ import annotations

import time
from types import SimpleNamespace

import pytest
from PIL import Image, ImageChops, ImageStat
from test_lead_and_tv_beta97 import _flyer
from test_sheet_sections_beta88 import isolated_home  # noqa: F401
from test_tv_studio_beta100 import QML, SIZE, _do, _keys
from test_wall_beta99 import _Frames, fake_drawing

from srstudio.graphics2 import tv_plan, tv_scenery, tv_shows, video_export, video_gpu
from srstudio.graphics2 import wall_video as video
from srstudio.graphics2.tv_desk import SPECIAL_NAMES, desk
from srstudio.graphics2.tv_motion import Stage

ALL_ON = {"scene": "auto", "alive": True, "leap": True, "duel": True, "cart": True, "brand": True, "brand_text": "Sempre perto"}


@pytest.fixture
def router(tmp_path):
    return _flyer(tmp_path, 24)


def _program(router, tmp_path, **options):
    document = router.session.document
    return video.make_program(document, Stage(SIZE), tmp_path, bank=video.preview_bank(), sharp=1 / 6, options={**video.panel_options(document), **options})


def _same(first, second) -> bool:
    return ImageChops.difference(first, second).getbbox() is None


def _at(program, kind: str, seconds: float):
    segment = next(s for s in program.segments if s.kind == kind)
    return program.frame(segment.start + int(seconds * video_export.FPS))


# ---- Ligar e desligar -----------------------------------------------------------
def test_everything_starts_off_and_off_is_the_same_panel_as_before(router, tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    chosen = tv_plan.options(router.session.document)
    assert not any(chosen[key] for key in (*tv_plan.SPECIALS, "scene"))
    before = _program(router, tmp_path)
    _do(router, "tv_set", values=ALL_ON)
    assert desk(router.session.document)["options"]["duel"] is True
    _do(router, "tv_set", values={"scene": "", **dict.fromkeys(tv_plan.SPECIALS, False)})
    after = _program(router, tmp_path)
    assert [s.label for s in before.segments] == [s.label for s in after.segments] and before.total == after.total
    for number in range(0, before.total, 97):
        assert _same(before.frame(number), after.frame(number))


def test_each_effect_adds_only_its_own_part(router, tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    plain = [s.kind for s in _program(router, tmp_path).segments]
    for key, kinds in (("duel", ["duelo"]), ("cart", ["carrinho"]), ("brand", ["assinatura", "assinatura"]), ("leap", []), ("alive", [])):
        found = [s.kind for s in _program(router, tmp_path, **{key: True}).segments]
        assert sorted(found) == sorted([*plain, *kinds]), key
    assert [s.kind for s in _program(router, tmp_path, scene="brasa").segments] == plain
    both = _program(router, tmp_path, brand=True).segments
    assert both[0].kind == both[-1].kind == "assinatura"


@pytest.mark.parametrize("style", ("risco", "trio", "baralho", "gigante", "esteira", "neon"))
def test_all_effects_together_fit_every_kind_of_style(router, tmp_path, monkeypatch, style: str) -> None:
    fake_drawing(monkeypatch)
    program = _program(router, tmp_path, style=style, **ALL_ON)
    for segment in program.segments:
        for share in (.1, .5, .95):
            frame = program.frame(segment.start + int(segment.frames * share))
            assert frame.size == SIZE and frame.mode == "RGB"
    list(job() for job in program.jobs(0))


def test_strange_saved_values_fall_back_to_off(router) -> None:
    router.session.document.metadata["tv"] = {"options": {"scene": "vulcao", "leap": 3, "brand_text": "  a   b " + "x" * 90}}
    chosen = tv_plan.options(router.session.document)
    assert chosen["scene"] == "" and chosen["leap"] is True and chosen["brand_text"].startswith("a b x") and len(chosen["brand_text"]) == 40


# ---- Cenário ---------------------------------------------------------------------
@pytest.mark.parametrize("kind", [key for key in tv_scenery.SCENES if key != "auto"])
def test_scenery_moves_but_never_over_the_offers(router, tmp_path, monkeypatch, kind: str) -> None:
    fake_drawing(monkeypatch)
    program = _program(router, tmp_path, scene=kind, effect="nenhum")
    cover = program.cast.cover(0).image.getchannel("A").point(lambda v: 255 if v == 255 else 0)
    early, late = _at(program, "leitura", .1), _at(program, "leitura", 1.2)
    moved = ImageChops.difference(early, late).convert("L")
    assert moved.getbbox() is not None, "parado"
    assert ImageStat.Stat(moved, cover).extrema[0][1] == 0, "passou na frente de uma oferta"
    assert _same(_at(program, "leitura", .1), early)


def test_scenery_follows_the_campaign_then_the_products() -> None:
    def page(name):
        return SimpleNamespace(metadata={"campaign_id": name})
    for name, kind in (("quinta-file", "brasa"), ("hora-da-gelada", "gelo"), ("natal-economia", "natal"), ("limpeza-natal", "natal"), ("terca-verde-hortifruti", "folhas"),
                       ("ano-novo", "fogos"), ("pescados", "mar"), ("limpeza", "espuma"), ("cafe-quentinho", "cafe"), ("folia-economia", "festa")):
        assert tv_scenery.scene_for(page(name), []) == kind, name
    beer = [{"product": {"name": "CERVEJA BRAHMA 350ML"}}, {"product": {"name": "REFRIGERANTE COCA COLA 2L"}}, {"product": {"name": "ARROZ 5KG"}}]
    assert tv_scenery.scene_for(page("xyz"), beer) == "gelo"
    assert tv_scenery.scene_for(page("xyz"), [{"product": {"name": "ARROZ TIPO 1 5KG"}}]) == "luzes"


def test_photo_behaves_like_the_product() -> None:
    for name, kind in (("CERVEJA SKOL LATA", "gotas"), ("CAFÉ PILÃO 500G", "vapor"), ("PÃO DE QUEIJO", "vapor"), ("PICANHA BOVINA", "brilho"), ("DETERGENTE YPÊ", "brilho")):
        assert tv_scenery.living(name) == kind, name


# ---- Duelo e carrinho ---------------------------------------------------------------
def test_duel_has_two_offers_and_the_newest_choice_wins(router) -> None:
    document = router.session.document
    walls = tv_plan.plan_walls(document)
    pair = tv_plan.duel_pair(document, walls)
    assert len(set(pair)) == 2
    keys = _keys(router)[0]
    for key in (keys[3], keys[4], keys[5]):
        _do(router, "tv_duel", key=key)
    document = router.session.document
    assert tv_plan.options(document)["duel"] is True and document.metadata["tv"]["duel"] == [keys[4], keys[5]]
    shown = desk(document)
    assert [row["key"] for screen in shown["screens"] for row in screen["items"] if row["duel"]] == [keys[4], keys[5]] and len(shown["duel"]) == 2
    _do(router, "tv_hide", key=keys[5])
    assert router.session.document.metadata["tv"]["duel"] == [keys[4]]
    assert len(tv_plan.duel_pair(router.session.document, tv_plan.plan_walls(router.session.document))) == 2
    _do(router, "tv_duel", key=keys[4], on=False)
    assert "duel" not in router.session.document.metadata["tv"]


def test_one_offer_alone_has_no_duel(tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    router = _flyer(tmp_path, 3)
    for key in _keys(router)[0][1:]:
        _do(router, "tv_hide", key=key)
    program = _program(router, tmp_path, **ALL_ON)
    assert "duelo" not in [s.kind for s in program.segments] and "carrinho" in [s.kind for s in program.segments]
    program.frame(program.total // 2)


def test_cart_takes_the_leads_first_and_keeps_each_offer_inside_one_tv(router) -> None:
    walls = tv_plan.plan_walls(router.session.document)
    picks = tv_plan.cart_picks(walls)
    assert len(picks) == len(set(picks)) == 9 and [place for _n, place in picks[:len(walls)]] == [wall.giants[0] for wall in walls]
    for count in range(1, 10):
        places = tv_shows.cart_places(count)
        assert len(places) == count and all(120 < x % 1920 < 1800 for x in places)


def test_specials_do_not_flash(router, tmp_path, monkeypatch) -> None:
    """Segurança de quem tem epilepsia: nenhum efeito clareia e escurece a tela mais de três vezes por segundo."""
    fake_drawing(monkeypatch)
    program = _program(router, tmp_path, **{**ALL_ON, "scene": "fogos"})
    for kind in ("assinatura", "duelo", "carrinho", "gigante"):
        segment = next(s for s in program.segments if s.kind == kind)
        light = [ImageStat.Stat(program.frame(n).convert("L")).mean[0] for n in range(segment.start, segment.start + segment.frames, 2)]
        for start in range(0, max(1, len(light) - 15)):
            window, swings, way = light[start:start + 15], 0, 0
            low = high = window[0]
            for value in window:
                low, high = min(low, value), max(high, value)
                if value > low + 25 and way <= 0:
                    swings, way, high = swings + 1, 1, value
                elif value < high - 25 and way >= 0:
                    swings, way, low = swings + 1, -1, value
            assert swings <= 6, kind


# ---- Gravação -------------------------------------------------------------------------
def test_frames_come_in_order_and_equal_ones_are_drawn_once() -> None:
    drawn = []

    def draw(number: int) -> int:
        time.sleep(.002 * (number % 3))
        drawn.append(number)
        return number
    assert list(video_export.drawn_together(40, draw, None, 4)) == list(range(40))
    drawn.clear()
    got = list(video_export.drawn_together(20, draw, lambda n: "parado" if 5 <= n < 15 else None, 4))
    assert got == [*range(5), *([5] * 10), *range(15, 20)] and len(drawn) == 11


def test_a_failure_while_drawing_stops_everything() -> None:
    def draw(number: int) -> int:
        if number == 7:
            raise ValueError("parou")
        return number
    with pytest.raises(ValueError, match="parou"):
        list(video_export.drawn_together(50, draw, None, 3))


def test_recording_in_parallel_is_the_same_film(router, tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    _do(router, "tv_set", values={**ALL_ON, "per_wall": 11})
    monkeypatch.setattr(video, "Queued", lambda disk: disk)

    class Keep(_Frames):
        def __init__(self, path, size) -> None:
            super().__init__(path, size)
            self.all: list = []

        def write(self, image) -> None:
            super().write(image)
            self.all.append(image.resize((160, 30)))
    _Frames.made.clear()
    video.export_wall_video(router.session.document, tmp_path / "painel", writer=Keep, size=SIZE)
    film = _Frames.made[-1].all
    program = video.make_program(router.session.document, Stage(SIZE), tmp_path, options=video.panel_options(router.session.document))
    assert len(film) == program.total
    for number in range(0, program.total, 61):
        assert _same(film[number], program.frame(number).resize((160, 30))), number


def test_a_card_that_fails_midway_gives_the_job_to_the_processor(router, tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    Broken = type("ExternalError", (Exception,), {"__module__": "av.error"})
    used = []

    def writer(path, size, codec=""):
        used.append(codec)
        made = _Frames(path, size)
        if codec:
            def fail(_image):
                raise Broken("placa")
            made.write = fail
        return made
    path, _seconds = video.export_wall_video(router.session.document, tmp_path / "painel", writer=writer, size=SIZE, codec="h264_qsv")
    assert used == ["h264_qsv", ""] and path.is_file()


def test_only_an_approved_card_is_used(monkeypatch) -> None:
    monkeypatch.delenv("SR_STUDIO_VIDEO_CPU", raising=False)
    monkeypatch.setitem(__import__("sys").modules, "av", SimpleNamespace(codecs_available={"h264_nvenc", "h264_qsv", "libx264"}))
    asked = []

    def check(codec, size):
        asked.append(codec)
        return codec == "h264_qsv"
    monkeypatch.setattr(video_gpu, "_approved", check)
    monkeypatch.setattr(video_gpu, "_found", {})
    assert video_gpu.best_codec((3840, 2160)) == "h264_qsv" == video_gpu.best_codec((3840, 2160)) and asked == ["h264_nvenc", "h264_qsv"]
    monkeypatch.setattr(video_gpu, "_found", {})
    monkeypatch.setattr(video_gpu, "_approved", lambda *_a: False)
    assert video_gpu.best_codec((3840, 2160)) == ""
    assert video_gpu.probe_main(["nada", "1", "1"]) != 0 and video_gpu.probe_main([]) != 0


def test_recorded_colors_are_right(tmp_path) -> None:
    av = pytest.importorskip("av")
    disk = video_export.Mp4Writer(tmp_path / "cor.mp4", (320, 180))
    for number in range(6):
        disk.write(disk.prepare(Image.new("RGB", (320, 180), (200, 30 + number * 20, 60))))
    disk.close()
    with av.open(str(tmp_path / "cor.mp4")) as box:
        got = [frame.to_image().getpixel((160, 90)) for frame in box.decode(video=0)]
    assert len(got) == 6 and all(abs(pixel[1] - (30 + n * 20)) < 8 and abs(pixel[0] - 200) < 8 for n, pixel in enumerate(got))


def test_the_tab_shows_every_effect() -> None:
    tab = (QML / "TvStudio.qml").read_text(encoding="utf-8")
    assert set(SPECIAL_NAMES) == set(tv_plan.SPECIALS)
    for word in ('"tvShelfEffects"', '"tvEffectsOff"', '"tvSpecial_"', '"tvDuel"', '"tvGpu"', '"tvScene_"'):
        assert word in tab, word


@pytest.mark.parametrize("pixels", ("yuv420p", "nv12"))
def test_half_the_rows_make_the_same_picture(tmp_path, pixels: str) -> None:
    """Desenhar 1080 linhas e repetir cada uma dá, na TV de 1080 linhas, a mesma imagem."""
    pytest.importorskip("av")
    disk = video_export.Mp4Writer(tmp_path / "linhas.mp4", (640, 320))
    disk.pixels = pixels
    half = Image.linear_gradient("L").resize((640, 160)).convert("RGB")
    half.paste("#E3262E", (100, 40, 300, 90))
    half.paste("#0B3BD6", (320, 70, 600, 130))
    got = disk.prepare(half).to_image()
    assert got.size == (640, 320)
    back = got.resize((640, 160), Image.Resampling.BOX)
    assert max(ImageStat.Stat(ImageChops.difference(back, half)).mean) < 2.5
    disk.abort()
