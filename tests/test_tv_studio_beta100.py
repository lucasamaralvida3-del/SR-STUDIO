"""Aba TV: escolhas do painel, estilos, linha do tempo e prévia."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest
from PIL import Image, ImageChops
from test_lead_and_tv_beta97 import _flyer
from test_sheet_sections_beta88 import isolated_home  # noqa: F401
from test_wall_beta99 import fake_drawing

from srstudio.graphics2 import tv_desk, tv_motion, tv_player, tv_plan, tv_styles
from srstudio.graphics2 import wall_video as video
from srstudio.graphics2.tv_layouts import LAYOUTS

SIZE = (960, 180)
QML = Path(tv_plan.__file__).with_name("qml")


@pytest.fixture
def router(tmp_path):
    return _flyer(tmp_path, 24)


def _keys(router) -> list[list[str]]:
    return [wall.keys for wall in tv_plan.plan_walls(router.session.document)]


def _do(router, name: str, **values):
    result = router.dispatch({"name": name, **values})
    assert result.ok, result.message
    return result


def _program(router, tmp_path, **options):
    return video.make_program(router.session.document, video.Stage(SIZE), tmp_path, bank=video.preview_bank(), sharp=1 / 6,
                              options={**tv_plan.OPTIONS, **options})


# ---- Escolhas ---------------------------------------------------------------
def test_every_offer_is_on_one_screen_and_the_lead_takes_the_three_tvs(router) -> None:
    walls = tv_plan.plan_walls(router.session.document)
    keys = [key for wall in walls for key in wall.keys]
    assert len(keys) == len(set(keys)) == len(tv_plan.offers(router.session.document))
    assert all(wall.giants == [0] and len(wall.items) == len(wall.keys) <= 11 for wall in walls)


def test_lead_giant_hide_and_show_can_be_undone(router) -> None:
    start = router.session.document.to_dict()
    first = _keys(router)[0]
    _do(router, "tv_lead", key=first[3])
    assert _keys(router)[0][0] == first[3] and sorted(_keys(router)[0]) == sorted(first)
    assert tv_plan.plan_walls(router.session.document)[0].giants == [0]
    _do(router, "tv_giant", key=first[5])
    wall = tv_plan.plan_walls(router.session.document)[0]
    assert [wall.keys[i] for i in wall.giants] == [first[3], first[5]]
    _do(router, "tv_giant", key=first[3], on=False)
    _do(router, "tv_hide", key=first[4])
    assert first[4] not in sum(_keys(router), []) and len(tv_plan.offers(router.session.document)) == len(sum(_keys(router), [])) + 1
    _do(router, "tv_show", key=first[4])
    assert first[4] in sum(_keys(router), [])
    for _ in range(5):
        assert router.session.undo()
    assert router.session.document.to_dict()["metadata"] == start["metadata"]


def test_swap_and_move_between_screens(router) -> None:
    _do(router, "tv_set", values={"per_wall": 6})
    before = _keys(router)
    a, b = before[0][1], before[1][2]
    _do(router, "tv_swap", key=a, other=b)
    after = _keys(router)
    assert after[0][1] == b and after[1][2] == a
    _do(router, "tv_move", key=b, screen=1)
    assert _keys(router)[1][-1] == b and b not in _keys(router)[0]
    _do(router, "tv_move", key=b, screen=len(_keys(router)))
    assert _keys(router)[-1] == [b]
    _do(router, "tv_reset")
    assert _keys(router) == before


def test_full_screen_refuses_one_more_and_explains(router) -> None:
    keys = _keys(router)
    full = next(n for n, screen in enumerate(keys) if len(screen) == 11) if any(len(s) == 11 for s in keys) else None
    if full is None:
        other = [k for screen in keys[1:] for k in screen]
        for key in other[: 11 - len(keys[0])]:
            _do(router, "tv_move", key=key, screen=0)
        full = 0
    key = next(k for n, screen in enumerate(_keys(router)) if n != full for k in screen)
    before = router.session.document.to_dict()
    result = router.dispatch({"name": "tv_move", "key": key, "screen": full})
    assert not result.ok and "11 ofertas" in result.message and router.session.document.to_dict() == before


def test_the_last_offer_cannot_leave_the_panel(tmp_path) -> None:
    router = _flyer(tmp_path, 2)
    keys = sum(_keys(router), [])
    _do(router, "tv_hide", key=keys[0])
    assert not router.dispatch({"name": "tv_hide", "key": keys[1]}).ok and _keys(router) == [[keys[1]]]


def test_offer_that_enters_the_flyer_later_also_gets_a_screen(router) -> None:
    keys = _keys(router)
    _do(router, "tv_swap", key=keys[0][1], other=keys[0][2])
    plan = router.session.document.metadata["tv"]
    missing = plan["screens"][-1].pop()
    plan["screens"][0].append("não existe mais")
    found = sum(_keys(router), [])
    assert missing in found and "não existe mais" not in found and len(found) == len(set(found))


def test_strange_saved_values_fall_back_to_the_defaults(router) -> None:
    router.session.document.metadata["tv"] = {"options": {"style": "não sei", "accent": "azul", "per_wall": 99, "giant": 3, "effect": "lava", "who": None, "x": 1}}
    chosen = tv_plan.options(router.session.document)
    assert chosen == {**tv_plan.OPTIONS}
    assert not router.dispatch({"name": "tv_set", "values": {"x": 1}}).ok
    assert not router.dispatch({"name": "tv_outro"}).ok


def test_new_style_arrives_whole_and_the_tuning_of_the_old_one_goes_away(router) -> None:
    _do(router, "tv_set", values={"style": "neon", "effect": "neve"})
    assert tv_styles.resolved(tv_plan.options(router.session.document)).effect == "neve"
    _do(router, "tv_set", values={"style": "brasa"})
    assert tv_styles.resolved(tv_plan.options(router.session.document)).effect == "brasas"
    _do(router, "tv_set", values={"style": "risco"})
    assert "options" not in router.session.document.metadata.get("tv", {})


# ---- Estilos ------------------------------------------------------------------
def test_at_least_fifteen_card_styles_made_of_known_pieces() -> None:
    cards = {key: style for key, style in tv_styles.STYLES.items() if style.kind == "cartoes"}
    assert len(cards) >= 15 and len({(s.transition, s.entrance, s.turns, s.giant) for s in cards.values()}) == len(cards)
    for style in tv_styles.STYLES.values():
        assert style.transition in tv_motion.TRANSITIONS and style.entrance in tv_motion.ENTRANCES and style.giant in tv_motion.GIANTS
        assert style.turns in tv_motion.TURNS and style.effect in (*tv_motion.Effect.KINDS, "nenhum") and style.label and style.detail
    used = [{getattr(s, part) for s in cards.values()} for part in ("transition", "entrance", "turns", "giant")]
    assert used[0] == set(tv_motion.TRANSITIONS) and used[2] == set(tv_motion.TURNS) and used[3] == set(tv_motion.GIANTS)


@pytest.mark.parametrize("style", tuple(tv_styles.STYLES))
def test_any_frame_can_be_drawn_alone_and_is_always_the_same(router, tmp_path, monkeypatch, style: str) -> None:
    fake_drawing(monkeypatch)
    program = _program(router, tmp_path, style=style, opening=True)
    wanted = [segment.start + int(segment.frames * share) for segment in program.segments for share in (.05, .3, .9)][:40]
    first = {number: program.frame(number) for number in wanted}
    assert all(image.size == SIZE and image.mode == "RGB" for image in first.values())
    for number in reversed(wanted):
        assert ImageChops.difference(program.frame(number), first[number]).getbbox() is None
    assert program.chapters()[0]["label"] == "Abertura"
    assert sum(chapter["seconds"] for chapter in program.chapters()) == pytest.approx(program.seconds)


@pytest.mark.parametrize("count", (1, 2, 3, 4, 8))
def test_few_products_work_in_every_piece(tmp_path, monkeypatch, count: int) -> None:
    fake_drawing(monkeypatch)
    router = _flyer(tmp_path, count)
    for style in ("risco", "trio", "baralho", "cortina", "neon", "gigante", "esteira"):
        for who in tv_plan.WHO:
            program = _program(router, tmp_path, style=style, who=who)
            for segment in program.segments:
                program.frame(segment.start + segment.frames // 2)
                program.frame(segment.start + segment.frames - 1)


def test_turns_planned_match_the_cards_of_the_screen(tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    for count in range(1, 12):
        router = _flyer(tmp_path, count)
        program = _program(router, tmp_path)
        for number in range(len(program.cast.walls)):
            assert program.cast.rounds(number, "todas") == len(program.cast.act(number, "crescer", "todas").rounds)


def test_chosen_giants_appear_in_the_video_in_order(router, tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    keys = _keys(router)[0]
    for key in (keys[4], keys[2]):
        _do(router, "tv_giant", key=key)
    program = _program(router, tmp_path)
    wall = program.cast.walls[0]
    names = [segment.label for segment in program.segments if segment.kind == "gigante" and segment.screen == 0]
    assert names == [program.cast.name(0, place) for place in wall.giants] and len(names) == 3


def test_screen_never_flashes_more_than_three_times_a_second(router, tmp_path, monkeypatch) -> None:
    """Clarão na loja inteira faz mal a quem tem epilepsia: conta as trocas bruscas de brilho da tela toda."""
    fake_drawing(monkeypatch)
    for style in ("neon", "explosao", "cutelo", "turbo", "roleta"):
        program = _program(router, tmp_path, style=style)
        light = [sum(program.frame(n).convert("L").resize((1, 1), Image.Resampling.BOX).tobytes()) for n in range(min(program.total, 520))]
        for start in range(0, len(light) - 30, 10):
            turns, extreme, way = 0, light[start], 0
            for value in light[start:start + 30]:
                if way <= 0 and value - extreme > 26 or way >= 0 and extreme - value > 26:
                    way, extreme, turns = (1 if value > extreme else -1), value, turns + 1
                elif way * (value - extreme) > 0:
                    extreme = value
            assert turns <= 6, (style, start)


# ---- Retrato para a tela e prévia ------------------------------------------------
def test_desk_shows_offers_where_they_are_on_the_panel(router) -> None:
    desk = json.loads(json.dumps(tv_desk.desk(router.session.document)))
    assert len(desk["styles"]) == len(tv_styles.STYLES) and not desk["own_screens"] and not desk["started"]
    for screen, keys in zip(desk["screens"], _keys(router), strict=True):
        assert [item["key"] for item in screen["items"]] == keys and screen["items"][0]["lead"] and screen["items"][0]["giant"] == 1
        for item in screen["items"]:
            assert item["name"] and item["price"].startswith("R$ ") and 0 <= item["x"] and item["x"] + item["w"] <= 1 and item["y"] + item["h"] <= 1
    _do(router, "tv_hide", key=_keys(router)[0][1])
    desk = tv_desk.desk(router.session.document)
    assert desk["own_screens"] and len(desk["hidden"]) == 1


def test_surprise_is_always_a_valid_combination(router) -> None:
    for seed in range(60):
        _do(router, "tv_set", values=tv_desk.surprise(seed))
        chosen = tv_plan.options(router.session.document)
        assert all(chosen[key] for key in ("transition", "entrance", "turns", "giant", "effect", "accent"))


def test_empty_flyer_has_an_empty_desk() -> None:
    from srstudio.graphics2.model import GraphicsDocument
    assert tv_desk.desk(GraphicsDocument())["screens"] == []


class _Screen:
    """Faz o papel da tela: pega cada quadro assim que ele fica pronto."""

    def __init__(self) -> None:
        self.frames, self.ready, self.thumbs, self.problems = [], [], set(), []
        self.news = threading.Condition()
        self.player = tv_player.Player(on_frame=self._frame, on_ready=self._add(self.ready.append), on_thumb=self._add(lambda style, _n: self.thumbs.add(style)),
                                       on_problem=self._add(self.problems.append), size=SIZE)

    def _add(self, keep):
        def call(*values):
            with self.news:
                keep(*values)
                self.news.notify_all()
        return call

    def _frame(self, number, seconds):
        self._add(self.frames.append)((number, seconds, self.player.image()))

    def wait(self, test) -> None:
        with self.news:
            assert self.news.wait_for(test, timeout=60), (len(self.frames), self.problems)


def test_preview_plays_seeks_and_changes_style(router, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    screen = _Screen()
    player = screen.player
    try:
        player.load(router.session.document.to_dict())
        player.play(True)
        screen.wait(lambda: len(screen.frames) > 8 and screen.thumbs == {*tv_styles.STYLES, *(f"layout-{key}" for key in LAYOUTS)})
        assert screen.ready[0]["chapters"] and screen.frames[-1][2].size == SIZE
        assert player.thumbs["neon"].size == (tv_player.THUMB[0] * tv_player.SHOTS, tv_player.THUMB[1])
        player.play(False)
        player.seek(6.0)
        screen.wait(lambda: screen.frames[-1][1] == pytest.approx(6.0, abs=.05))
        chapter = player.program.at(180)[0]
        _do(router, "tv_set", values={"style": "cortina"})
        player.load(router.session.document.to_dict())
        screen.wait(lambda: len(screen.ready) == 2)
        screen.wait(lambda: screen.frames[-1][1] != pytest.approx(6.0, abs=.01))
        assert player.program.style.transition == "cortina" and player.program.at(int(player.position))[0] == chapter
        count = len(screen.frames)
        player.show("normal", 0)
        screen.wait(lambda: len(screen.frames) > count)
        assert ImageChops.difference(screen.frames[-1][2], player.program.cast.act(0).full).getbbox() is None
        assert not screen.problems
    finally:
        player.stop()


def test_preview_error_becomes_a_message_and_the_next_load_works(router, monkeypatch) -> None:
    from srstudio.graphics2.model import GraphicsDocument
    fake_drawing(monkeypatch)
    screen = _Screen()
    try:
        screen.player.load(GraphicsDocument().to_dict())
        screen.wait(lambda: bool(screen.problems))
        assert "Monte o encarte" in screen.problems[0]
        screen.player.load(router.session.document.to_dict())
        screen.wait(lambda: bool(screen.ready) and bool(screen.frames))
    finally:
        screen.player.stop()


def test_tab_is_on_the_rail_and_talks_only_to_slots_that_exist() -> None:
    import re
    editor, tab = ((QML / name).read_text(encoding="utf-8") for name in ("GraphicsEditor.qml", "TvStudio.qml"))
    assert 'title:"TV", section:9' in editor and "TvStudio {" in editor and (QML / "icons" / "tv.png").is_file() and (QML / "icons" / "tv-claro.png").is_file()
    host = Path(tv_plan.__file__).with_name("qt_host.py").read_text(encoding="utf-8")
    for name in set(re.findall(r"sceneBridge\.(\w+)", tab)):
        assert re.search(rf"def {name}\(|{name} = Signal", host), name
    for name in set(re.findall(r'"name": "(tv_\w+)"', tab)):
        assert f'"{name}": lambda' in Path(tv_plan.__file__).with_name("command_router.py").read_text(encoding="utf-8"), name


def test_page_drawn_in_memory_has_the_same_pixels_as_the_png(router, tmp_path) -> None:
    pytest.importorskip("PySide6")
    from srstudio.graphics2.export_output import draw_page, export_png
    document = router.session.document
    for transparent in (False, True):
        export_png(document, tmp_path / "pagina.png", target_width=540, transparent=transparent)
        with Image.open(tmp_path / "pagina.png") as opened:
            expected = opened.convert("RGBA" if transparent else "RGB")
        assert ImageChops.difference(draw_page(document, 0, 540, transparent=transparent), expected).getbbox() is None


def test_frames_are_recorded_in_order_and_a_write_error_reaches_the_person() -> None:
    from srstudio.graphics2.video_export import Queued

    class Disk:
        def __init__(self, room: int) -> None:
            self.room, self.frames, self.ended = room, [], ""

        def write(self, image) -> None:
            if len(self.frames) == self.room:
                raise OSError("disco cheio")
            self.frames.append(image)

        def close(self) -> None:
            self.ended = "pronto"

        def abort(self) -> None:
            self.ended = "apagado"
    disk = Disk(100)
    output = Queued(disk)
    for number in range(50):
        output.write(number)
    output.close()
    assert disk.frames == list(range(50)) and disk.ended == "pronto"
    disk = Disk(5)
    output = Queued(disk)
    with pytest.raises(OSError, match="disco cheio"):
        for number in range(50):
            output.write(number)
        output.close()
    output.abort()
    assert disk.ended == "apagado" and len(disk.frames) == 5
