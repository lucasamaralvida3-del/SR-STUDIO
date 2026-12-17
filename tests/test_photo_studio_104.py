"""Editar foto: a mesa de edição, a fila de trabalho, o motor e a troca no encarte."""
from __future__ import annotations

import threading
import time
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from test_photo_clearance import _flyer, _photos
from test_sheet_sections_beta88 import isolated_home  # noqa: F401

from srstudio.graphics2 import photo_desk, photo_engine
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.direct_edit import original_photo
from srstudio.graphics2.photo_desk import PRESETS, TONES, PhotoDesk, automatic, toned
from srstudio.graphics2.photo_host import ACTIONS, PhotoWorker

QML = Path(photo_desk.__file__).with_name("qml")
engine = pytest.mark.skipif(not photo_engine.available(), reason="motor de foto não compilado aqui")


@pytest.fixture
def photo(tmp_path) -> Path:
    """Um pote vermelho em cima de uma mesa com textura, e uma etiqueta amarela ao lado."""
    image = Image.effect_noise((480, 360), 18).convert("RGB")
    image = ImageChops.add(image, Image.new("RGB", image.size, (38, 24, 8)))
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((60, 90, 220, 300), 26, fill=(196, 34, 30))
    pen.rectangle((90, 150, 190, 230), fill=(245, 240, 230))
    pen.rectangle((330, 60, 400, 110), fill=(250, 220, 30))
    path = tmp_path / "pote.png"
    image.filter(ImageFilter.GaussianBlur(.6)).save(path)
    return path


def _near(pixel, color, slack=40) -> bool:
    return all(abs(a - b) <= slack for a, b in zip(pixel[:3], color, strict=True))


# ---- A mesa, sem o motor -----------------------------------------------------------
def test_lasso_keep_and_undo_never_touch_the_original_file(photo) -> None:
    before = photo.read_bytes()
    desk = PhotoDesk(photo)
    assert not desk.changed
    desk.select_lasso([(50, 80), (230, 80), (230, 310), (50, 310)])
    desk.keep()
    alpha = desk.state.pixels.getchannel("A")
    assert alpha.getpixel((140, 200)) == 255 and alpha.getpixel((365, 85)) == 0 and desk.changed
    assert desk.undo() == "Deixar só a seleção" and desk.undo() == "Selecionar com o laço"
    assert not desk.changed and desk.undo() == ""
    assert desk.redo() == "Selecionar com o laço" and desk.state.selection is not None
    assert photo.read_bytes() == before


def test_selection_can_grow_shrink_and_join(photo) -> None:
    desk = PhotoDesk(photo)
    with pytest.raises(ValueError, match="Selecione"):
        desk.select_lasso([(1, 1), (9, 1), (9, 9)], "tirar")
    desk.select_lasso([(100, 100), (200, 100), (200, 200), (100, 200)])
    area = lambda: sum(desk.state.selection.histogram()[128:])  # noqa: E731
    first = area()
    desk.select_edge(grow=5)
    assert area() > first
    desk.select_edge(grow=-5)
    assert abs(area() - first) < 60
    desk.select_lasso([(250, 100), (300, 100), (300, 150), (250, 150)], "somar")
    assert area() > first + 2000
    desk.select_lasso([(90, 90), (210, 90), (210, 210), (90, 210)], "tirar")
    assert area() < 3000
    desk.select_invert()
    assert desk.state.selection.getpixel((10, 10)) == 255
    desk.select_none()
    for action in (desk.fill, desk.cut, desk.keep, desk.tone_here):
        with pytest.raises(ValueError, match="Selecione"):
            action()


def test_eraser_and_restore_brushes(photo) -> None:
    desk = PhotoDesk(photo)
    desk.erase([(100, 120), (180, 120)], 40, 0)
    assert desk.state.pixels.getpixel((140, 120))[3] == 0 and desk.state.pixels.getpixel((140, 180))[3] == 255
    desk.restore([(140, 120)], 30, 0)
    assert desk.state.pixels.getpixel((140, 120)) == desk.state.base.getpixel((140, 120))
    assert desk.state.pixels.getpixel((100, 120))[3] == 0


def test_stamp_copies_from_the_chosen_point(photo) -> None:
    desk = PhotoDesk(photo)
    desk.stamp([(140, 190)], 30, 365 - 140, 85 - 190, 0)
    assert _near(desk.state.pixels.getpixel((140, 190)), (250, 220, 30))
    assert _near(desk.state.pixels.getpixel((110, 160)), (245, 240, 230))
    desk.stamp([(470, 350)], 30, 200, 200, 0)  # fora da foto não há o que copiar
    assert desk.state.pixels.getpixel((470, 350))[3] == 255


def test_crop_turn_and_flip_keep_the_restore_brush_in_place(photo) -> None:
    desk = PhotoDesk(photo)
    desk.erase([(140, 190)], 60, 0)
    desk.crop(40, 70, 240, 320)
    desk.turn(True)
    desk.flip()
    assert desk.size == (250, 200)
    hole = ImageChops.invert(desk.state.pixels.getchannel("A")).getbbox()
    spot = ((hole[0] + hole[2]) / 2, (hole[1] + hole[3]) / 2)
    desk.restore([spot], 80, 0)
    assert desk.state.pixels.getchannel("A").getextrema() == (255, 255)
    assert _near(desk.state.pixels.getpixel((round(spot[0]), round(spot[1]))), (245, 240, 230))
    with pytest.raises(ValueError, match="pequeno"):
        desk.crop(3, 3, 12, 12)
    desk.straighten(5)
    assert desk.size[0] > 250 and desk.state.pixels.getpixel((0, 0))[3] == 0


def test_tones_change_color_but_not_the_cutout(photo) -> None:
    image = Image.open(photo).convert("RGBA")
    image.putalpha(Image.linear_gradient("L").resize(image.size))
    assert toned(image, dict.fromkeys(TONES, 0)) is image
    for key in TONES:
        for value in (100, -100):
            made = toned(image, {key: value})
            assert ImageChops.difference(made.getchannel("A"), image.getchannel("A")).getbbox() is None
            changed = ImageChops.difference(made.convert("RGB"), image.convert("RGB")).getbbox() is not None
            assert changed == (key != "red" or value > 0), (key, value)
    lighter, darker = (toned(image, {"light": v}).convert("L").resize((1, 1)).getpixel((0, 0)) for v in (60, -60))
    assert lighter > darker + 40


def test_meat_preset_only_touches_the_reds(photo) -> None:
    image = Image.open(photo).convert("RGBA")
    made = toned(image, {"red": 100})
    assert made.getpixel((75, 200))[1] < image.getpixel((75, 200))[1] or made.getpixel((75, 200))[0] > image.getpixel((75, 200))[0]
    assert _near(made.getpixel((365, 85)), image.getpixel((365, 85))[:3], 3)
    assert _near(made.getpixel((140, 190)), image.getpixel((140, 190))[:3], 6)


def test_presets_start_from_zero_and_automatic_measures_the_photo(photo) -> None:
    desk = PhotoDesk(photo)
    desk.preset("carne")
    desk.preset("clarear")
    assert desk.state.tone == PRESETS["clarear"][1]
    dark = automatic(toned(Image.open(photo).convert("RGBA"), {"light": -70}))
    clear = automatic(toned(Image.open(photo).convert("RGBA"), {"light": 60}))
    assert dark["light"] > clear["light"]
    desk.select_lasso([(50, 80), (230, 80), (230, 310), (50, 310)])
    outside = desk.state.pixels.getpixel((365, 85))
    desk.tone_here()
    assert not desk.state.tone and desk.state.pixels.getpixel((365, 85)) == outside
    with pytest.raises(ValueError):
        desk.preset("inventado")


def test_saved_photo_is_new_stable_and_remembers_the_original(photo, tmp_path) -> None:
    desk = PhotoDesk(photo)
    desk.erase([(140, 190)], 60, 0)
    first, again = desk.save(tmp_path / "fotos"), desk.save(tmp_path / "fotos")
    assert first == again and first.name.startswith("pote-ed-") and len(list((tmp_path / "fotos").iterdir())) == 1
    later = PhotoDesk(first, original=photo)
    assert not later.changed
    later.restore([(140, 190)], 90, 0)  # o pincel devolve a foto de antes da primeira edição
    assert later.state.pixels.getpixel((140, 190))[3] == 255
    assert later.save(tmp_path / "fotos").name.count("-ed-") == 1
    later.undo()
    later.back_to_start()
    assert later.state.pixels.getpixel((140, 190))[3] == 255
    later.erase([(x, y) for x in range(0, 481, 60) for y in range(0, 361, 60)], 200, 0)
    with pytest.raises(ValueError, match="vazia"):
        later.save(tmp_path / "fotos")


# ---- Com o motor ---------------------------------------------------------------------
@engine
def test_smart_tools_find_the_object_and_fill_the_hole(photo) -> None:
    desk = PhotoDesk(photo)
    desk.select_box(40, 70, 245, 320)
    mask = desk.state.selection
    assert mask.getpixel((75, 200)) > 200 and mask.getpixel((365, 85)) < 40 and mask.getpixel((240, 80)) < 60
    desk.select_none()
    desk.heal([(335, 65), (395, 65), (395, 105), (335, 105), (365, 85)], 46)
    assert not _near(desk.state.pixels.getpixel((365, 85)), (250, 220, 30), 60)
    assert _near(desk.state.pixels.getpixel((140, 190)), (245, 240, 230))
    desk.select_lasso([(50, 80), (230, 80), (230, 310), (50, 310)])
    desk.fill()
    assert desk.state.selection is None and not _near(desk.state.pixels.getpixel((75, 200)), (196, 34, 30), 50)


@engine
def test_engine_can_be_stopped(photo) -> None:
    desk = PhotoDesk(photo, progress=lambda _share: False)
    desk.select_lasso([(50, 80), (230, 80), (230, 310), (50, 310)])
    with pytest.raises(photo_engine.Cancelled):
        desk.fill()
    assert desk.past[-1][0] == "Selecionar com o laço"


def test_without_the_engine_only_the_smart_tools_stop(photo, monkeypatch) -> None:
    monkeypatch.setattr(photo_engine, "_library", lambda: None)
    assert not photo_engine.available()
    desk = PhotoDesk(photo)
    with pytest.raises(photo_engine.EngineMissing, match="Atualize"):
        desk.heal([(140, 190)], 30)
    desk.erase([(140, 190)], 30)
    assert desk.changed


# ---- A fila ------------------------------------------------------------------------------
class _Watch:
    def __init__(self) -> None:
        self.states, self.saved, self.worker = [], [], None
        self.worker = PhotoWorker(self.states.append, lambda path, bank: self.saved.append((path, bank)))

    def until(self, what, seconds=10.0):
        limit = time.time() + seconds
        while time.time() < limit:
            found = what()
            if found:
                return found
            time.sleep(.01)
        raise AssertionError(self.states[-3:])

    def last(self, **wanted):
        return lambda: next((s for s in reversed(self.states) if all(s.get(k) == v for k, v in wanted.items())), None)


def test_worker_runs_in_order_and_reports(photo) -> None:
    watch = _Watch()
    watch.worker.ask("open", path=str(photo), original="")
    state = watch.until(watch.last(open=True))
    assert (state["width"], state["height"], state["changed"], state["can_undo"]) == (480, 360, False, False)
    watch.worker.ask("cut")  # sem seleção: explica e continua
    assert "Selecione" in watch.until(watch.last(serial=2))["message"]
    watch.worker.ask("select_lasso", points=[(50, 80), (230, 80), (230, 310)], mode="nova", veneno=1)
    watch.worker.ask("cut")
    state = watch.until(watch.last(serial=4))
    assert state["changed"] and state["undo"] == "Apagar a seleção" and not state["selected"]
    assert watch.worker.pictures["marks"] is None and watch.worker.pictures["view"].mode == "RGBA"
    watch.worker.ask("undo")
    assert watch.until(watch.last(serial=5))["selected"]
    watch.worker.ask("preset", name="carne")
    assert watch.until(watch.last(serial=6))["tone"]["red"] > 0
    watch.worker.ask("save", bank=True)
    path, bank = watch.until(lambda: watch.saved and watch.saved[0])
    assert Path(path).is_file() and bank
    watch.worker.ask("close")
    watch.until(lambda: watch.worker.desk is None)


def test_dragging_a_slider_is_one_undo_and_skips_old_values(photo) -> None:
    watch = _Watch()
    watch.worker.ask("open", path=str(photo), original="")
    watch.until(watch.last(open=True))
    gate, desk = threading.Event(), watch.worker.desk
    original = desk.picture
    calls = []

    def slow(largest=0):
        calls.append(largest)
        gate.wait(5)
        return original(largest)
    desk.picture = slow
    watch.worker.ask("tone_start")
    for value in range(1, 60):
        watch.worker.ask("tone_live", light=value)
    watch.worker.ask("tone_done", light=60)
    gate.set()
    watch.until(lambda: next((s for s in watch.states if s.get("tone", {}).get("light") == 60), None))
    assert len(calls) <= 5
    assert len(desk.past) == 1 and desk.undo() and not desk.state.tone


def test_worker_survives_a_photo_that_does_not_open(tmp_path) -> None:
    broken = tmp_path / "quebrada.png"
    broken.write_bytes(b"nada")
    watch = _Watch()
    watch.worker.ask("open", path=str(broken), original="")
    assert "Não deu certo" in watch.until(watch.last(open=False))["message"]


def test_every_action_the_window_asks_for_exists() -> None:
    source = (QML / "PhotoStudio.qml").read_text(encoding="utf-8")
    import inspect
    import re
    asked = set(re.findall(r'desk\.act\("(\w+)"', source))
    assert asked and asked <= {*ACTIONS, "tone"}
    for name, (accepted, _words) in ACTIONS.items():
        assert set(accepted) <= set(inspect.signature(getattr(PhotoDesk, name)).parameters), name


# ---- No encarte ------------------------------------------------------------------------------
def test_edited_photo_goes_to_the_flyer_with_one_undo(photo, tmp_path) -> None:
    session = _flyer(11)
    router = GraphicsCommandRouter(session)
    _page, _slot, image = next(iter(_photos(session)))
    before = str(image.metadata["bound_image_source"])
    desk = PhotoDesk(Path(before))
    desk.preset("nitidez")
    edited = desk.save(tmp_path)
    result = router.dispatch({"name": "apply_photo_edit", "node_id": image.id, "source": str(edited), "original": before})
    assert result.ok, result.message
    image = session.page.node(image.id)
    assert Path(image.metadata["bound_image_source"]) == edited and image.metadata["manual_image_override"]
    now = str(image.metadata["bound_image_source"])
    assert original_photo(image, now) == before and original_photo(image, "outra.png") == "outra.png"
    # Segunda edição: continua sabendo qual é a primeira de todas.
    desk = PhotoDesk(edited, original=before)
    desk.flip()
    second = desk.save(tmp_path)
    assert router.dispatch({"name": "apply_photo_edit", "node_id": image.id, "source": str(second), "original": original_photo(image, now)}).ok
    image = session.page.node(image.id)
    assert original_photo(image, str(image.metadata["bound_image_source"])) == before
    assert router.dispatch({"name": "undo"}).ok and router.dispatch({"name": "undo"}).ok
    image = session.page.node(image.id)
    assert str(image.metadata["bound_image_source"]) == before and "photo_original" not in image.metadata


def test_loose_image_is_not_stretched_after_a_crop(photo, tmp_path) -> None:
    session = _flyer(11)
    router = GraphicsCommandRouter(session)
    result = router.dispatch({"name": "add_image", "source": str(photo)})
    assert result.ok, result.message
    node = session.page.node(result.payload["node_id"])
    width, middle = node.transform.width, node.transform.y + node.transform.height / 2
    desk = PhotoDesk(photo)
    desk.crop(0, 0, 240, 360)
    assert router.dispatch({"name": "apply_photo_edit", "node_id": node.id, "source": str(desk.save(tmp_path))}).ok
    t = session.page.node(node.id).transform
    assert (t.width, t.height, t.y + t.height / 2) == pytest.approx((width, width * 1.5, middle))


def test_only_photos_can_be_edited() -> None:
    session = _flyer(11)
    router = GraphicsCommandRouter(session)
    _page, slot, _image = next(iter(_photos(session)))
    assert not router.dispatch({"name": "apply_photo_edit", "node_id": slot.node_by_role["name"], "source": "x.png"}).ok
    assert not router.dispatch({"name": "apply_photo_edit", "node_id": "nada", "source": "x.png"}).ok


# ---- Tela ---------------------------------------------------------------------------------------
def test_editor_keys_sleep_while_the_photo_window_is_open() -> None:
    source = (QML / "GraphicsEditor.qml").read_text(encoding="utf-8")
    lines = [line for line in source.splitlines() if line.lstrip().startswith("Shortcut {") and "onActivated" in line]
    for line in lines:
        assert "photoOpen" in line or "window.typing" in line or "window.canvasKeys" in line or "StandardKey.Save" in line, line
    assert "studioSection === 9 || photoOpen" in source and "window.openPhoto(modelData)" in source
    assert 'objectName: "editPhotoButton"' in source


def test_licence_notice_goes_with_the_engine() -> None:
    notice = Path(photo_engine.__file__).with_name("native") / "LICENCAS.txt"
    text = notice.read_text(encoding="utf-8")
    assert "PhotoCraft" in text and "Permission is hereby granted" in text
    assert "graphics2/native/*" in (Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8")
