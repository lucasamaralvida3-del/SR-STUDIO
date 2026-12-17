"""Aba TV sem travar: a prévia não recomeça à toa, só redesenha o que mudou e aguenta uso apressado."""
from __future__ import annotations

import random
import threading
import time
from pathlib import Path

import pytest
from PIL import ImageChops
from test_lead_and_tv_beta97 import _flyer
from test_sheet_sections_beta88 import isolated_home  # noqa: F401
from test_tv_studio_beta100 import QML, SIZE, _do, _keys, _Screen
from test_wall_beta99 import _Frames, fake_drawing

from srstudio.graphics2 import tv_player, tv_plan, tv_styles
from srstudio.graphics2 import wall_video as video
from srstudio.graphics2.model import GraphicsDocument
from srstudio.graphics2.tv_layouts import LAYOUTS


@pytest.fixture
def router(tmp_path):
    return _flyer(tmp_path, 24)


def _make(document, tmp_path, bank=None, **options):
    return video.make_program(document, video.Stage(SIZE), tmp_path, bank=bank or video.preview_bank(), sharp=1 / 6,
                              options=options or video.panel_options(document))


def _same(first, second) -> bool:
    return ImageChops.difference(first, second).getbbox() is None


# ---- O que é redesenhado ------------------------------------------------------
@pytest.mark.parametrize("layout", [key for key in LAYOUTS if key != "cartoes"])
def test_a_swap_draws_only_the_two_offers_again(router, tmp_path, monkeypatch, layout: str) -> None:
    fake_drawing(monkeypatch)
    drawn = []
    piece = video.spot_piece
    monkeypatch.setattr(video, "spot_piece", lambda name, kit, spot, offer: drawn.append(offer.texts["name"]) or piece(name, kit, spot, offer))
    _do(router, "tv_set", values={"layout": layout})
    bank = video.preview_bank()
    _make(router.session.document, tmp_path, bank).cast.act(0)
    keys = _keys(router)[0]
    drawn.clear()
    _do(router, "tv_swap", key=keys[-1], other=keys[-2])
    _make(router.session.document, tmp_path, bank).cast.act(0)
    assert len(set(drawn)) <= 2, drawn


def test_the_same_picture_comes_out_with_or_without_the_saved_pieces(router, tmp_path, monkeypatch) -> None:
    """Sorteia escolhas, desfaz e refaz. O que sai do guardado é igual ao que sai desenhando do zero."""
    fake_drawing(monkeypatch)
    chance, bank = random.Random(11), video.preview_bank()
    for step in range(40):
        walls = _keys(router)
        keys = [key for wall in walls for key in wall]
        kind = chance.choice(("layout", "estilo", "por tela", "trocar", "mudar", "destaque", "gigante", "tirar", "voltar", "desfazer", "refazer", "automatico"))
        if kind == "layout":
            _do(router, "tv_set", values={"layout": chance.choice([*LAYOUTS])})
        elif kind == "estilo":
            _do(router, "tv_set", values={"style": chance.choice([*tv_styles.STYLES]), "who": chance.choice(("todas", "destaques", "nenhuma"))})
        elif kind == "por tela":
            _do(router, "tv_set", values={"per_wall": chance.randint(3, 11)})
        elif kind == "trocar":
            router.dispatch({"name": "tv_swap", "key": chance.choice(keys), "other": chance.choice(keys)})
        elif kind == "mudar":
            router.dispatch({"name": "tv_move", "key": chance.choice(keys), "screen": chance.randint(0, len(walls))})
        elif kind in ("destaque", "gigante"):
            router.dispatch({"name": "tv_lead" if kind == "destaque" else "tv_giant", "key": chance.choice(keys), "on": chance.random() < .7})
        elif kind == "tirar" and len(keys) > 4:
            _do(router, "tv_hide", key=chance.choice(keys))
        elif kind == "voltar":
            for key in tv_plan.saved(router.session.document).get("hidden") or []:
                _do(router, "tv_show", key=key)
        elif kind == "automatico":
            router.dispatch({"name": "tv_reset"})
        else:
            router.dispatch({"name": "undo" if kind == "desfazer" else "redo"})
        document = router.session.document
        GraphicsDocument.from_dict(document.to_dict())
        shown = [key for wall in _keys(router) for key in wall]
        assert len(shown) == len(set(shown)), kind
        kept, fresh = _make(document, tmp_path, bank), _make(document, tmp_path)
        number = chance.randrange(kept.total)
        assert _same(kept.frame(number), fresh.frame(number)), (step, kind, number)


def test_the_ready_screen_is_never_changed_by_another_style(router, tmp_path, monkeypatch) -> None:
    """Miniatura e prévia usam a mesma tela guardada: uma não pode mexer na outra."""
    fake_drawing(monkeypatch)
    cast = _make(router.session.document, tmp_path).cast
    turned, plain = cast.act(0, "virar", "todas"), cast.act(0, "zoom", "nenhuma")
    assert turned.backs and turned.rounds and not plain.backs and not plain.rounds
    assert cast.act(0, "virar", "todas").backs == turned.backs and turned.full is plain.full


# ---- Escolhas desfazíveis sem copiar o encarte ---------------------------------
def test_choices_are_one_undo_each_and_leave_the_pages_alone(router) -> None:
    session = router.session
    start, pages = session.document.to_dict(), session.document.pages
    _do(router, "tv_set", values={"style": "neon"})
    assert session.document.pages is pages
    _do(router, "tv_hide", key=_keys(router)[0][1])
    end = session.document.to_dict()
    assert router.dispatch({"name": "undo"}).ok and router.dispatch({"name": "undo"}).ok
    assert session.document.to_dict() == start
    assert router.dispatch({"name": "redo"}).ok and router.dispatch({"name": "redo"}).ok
    assert session.document.to_dict() == end


def test_a_refused_choice_changes_nothing(router) -> None:
    before, undo = router.session.document.to_dict(), router.session.history.undo_label
    assert not router.dispatch({"name": "tv_lead", "key": "nao-existe"}).ok
    assert router.session.document.to_dict() == before and router.session.history.undo_label == undo


# ---- Prévia -------------------------------------------------------------------
def test_preview_keeps_going_when_nothing_changed_and_when_offers_move(router, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    screen = _Screen()
    player = screen.player
    try:
        player.load(router.session.document.to_dict())
        player.seek(6.4)
        screen.wait(lambda: screen.frames and screen.frames[-1][1] == pytest.approx(6.4, abs=.05))
        program = player.program
        player.load(router.session.document.to_dict())
        time.sleep(.3)
        assert player.program is program and len(screen.ready) == 1
        keys = _keys(router)[0]
        _do(router, "tv_swap", key=keys[3], other=keys[4])
        player.load(router.session.document.to_dict())
        screen.wait(lambda: len(screen.ready) == 2)
        screen.wait(lambda: player.program is not program)
        assert player.position == pytest.approx(6.4 * tv_styles.FPS, abs=1.5)
    finally:
        player.stop()


def test_a_frozen_moment_is_drawn_once(router, tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    _do(router, "tv_set", values={"effect": "nenhum"})
    program = _make(router.session.document, tmp_path)
    reading = next(s for s in program.segments if s.kind == "leitura")
    first, last = reading.start, reading.start + reading.frames - 1
    assert program.still(first) == program.still(last) is not None
    assert _same(program.frame(first), program.frame(last))
    moving = next(s for s in program.segments if s.kind == "entrada")
    assert program.still(moving.start) is None
    _do(router, "tv_set", values={"effect": "neve"})
    assert _make(router.session.document, tmp_path).still(first) is None


def test_a_photo_that_does_not_open_only_warns(router, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    picture, broken = video.Cast._picture, _keys(router)[0][2]

    def fail(cast, number, place):
        if tv_plan.plan_walls(router.session.document)[number].keys[place] == broken:
            raise OSError("arquivo sumiu")
        return picture(cast, number, place)
    monkeypatch.setattr(video.Cast, "_picture", fail)
    screen = _Screen()
    try:
        screen.player.load(router.session.document.to_dict())
        screen.player.play(True)
        screen.wait(lambda: any(info.get("missing") for info in screen.ready) and len(screen.frames) > 10)
        assert not screen.problems
    finally:
        screen.player.stop()


def test_a_missing_photo_still_stops_the_recording(router, tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    monkeypatch.setattr(video.Cast, "_picture", lambda *_args: (_ for _ in ()).throw(OSError("arquivo sumiu")))
    with pytest.raises(OSError, match="sumiu"):
        video.export_wall_video(router.session.document, tmp_path / "painel", writer=_Frames, size=SIZE)


def test_preview_survives_a_hurry(router, monkeypatch) -> None:
    """Trocas, pulos, pausas e saídas da aba sem esperar nada ficar pronto."""
    fake_drawing(monkeypatch)
    chance, screen = random.Random(3), _Screen()
    player = screen.player
    try:
        for _ in range(60):
            kind = chance.randrange(7)
            if kind < 2:
                _do(router, "tv_set", values={"layout": chance.choice([*LAYOUTS]), "style": chance.choice([*tv_styles.STYLES])})
                player.load(router.session.document.to_dict())
            elif kind == 2:
                player.seek(chance.uniform(0, 200))
            elif kind == 3:
                player.play(chance.random() < .7)
            elif kind == 4:
                player.show(chance.choice(("normal", "animado")), chance.randint(0, 9))
            elif kind == 5:
                player.hide()
                player.load(router.session.document.to_dict())
            else:
                player.rest(chance.random() < .5)
            time.sleep(chance.choice((0, 0, .01, .05)))
        player.rest(False)
        player.show("animado", 0)
        player.load(router.session.document.to_dict())
        player.play(True)
        count = len(screen.frames)
        screen.wait(lambda: len(screen.frames) > count + 10)
        assert not screen.problems
    finally:
        player.stop()


def test_a_slow_computer_gets_a_smaller_preview(router, monkeypatch) -> None:
    fake_drawing(monkeypatch)
    monkeypatch.setattr(tv_player, "SLOW", 0.0)
    screen = _Screen()
    player = screen.player
    player.light = (640, 120)
    try:
        player.load(router.session.document.to_dict())
        player.seek(1.0)
        player.play(True)
        screen.wait(lambda: bool(screen.frames) and screen.frames[-1][2].size == (640, 120))
        assert not screen.problems
    finally:
        player.stop()


# ---- Guardados por duas linhas -------------------------------------------------
def test_the_same_piece_is_drawn_once_by_two_threads() -> None:
    bank, made = video.Bank({"peca": 4}), []

    def slow():
        made.append(1)
        time.sleep(.05)
        return object()
    results: list = []
    threads = [threading.Thread(target=lambda: results.append(bank.get("peca", "a", slow))) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(made) == 1 and len(set(map(id, results))) == 1
    for key in "bcdef":
        bank.get("peca", key, object)
    assert len(bank.kept["peca"]) == 4 and not bank.has("peca", "a")


# ---- Cancelar ------------------------------------------------------------------
def test_canceling_leaves_no_file_behind(router, tmp_path, monkeypatch) -> None:
    fake_drawing(monkeypatch)

    class Stop(Exception):
        pass

    def progress(percent: int, _text: str) -> None:
        if percent >= 5:
            raise Stop
    (tmp_path / "saida").mkdir()
    with pytest.raises(Stop):
        video.export_wall_video(router.session.document, tmp_path / "saida" / "painel", writer=_Frames, size=SIZE, progress=progress)
    assert not list((tmp_path / "saida").iterdir())


def test_the_hidden_flyer_waits_and_its_keys_are_off_in_the_tab() -> None:
    host = Path(tv_plan.__file__).with_name("qt_host.py").read_text(encoding="utf-8")
    assert "if self._tv_open:" in host and "_Canceled" in host
    editor = (QML / "GraphicsEditor.qml").read_text(encoding="utf-8")
    for keys in ("StandardKey.Delete", "StandardKey.Copy", "StandardKey.Paste", '"Ctrl+D"', '"Ctrl+G"', '"Ctrl+Shift+G"', '"Ctrl+K"'):
        line = next(line for line in editor.splitlines() if f"sequence: {keys};" in line)
        assert "studioSection !== 9" in line, keys
    tab = (QML / "TvStudio.qml").read_text(encoding="utf-8")
    assert "onTvChanged" in tab and "onSceneChanged" not in tab
