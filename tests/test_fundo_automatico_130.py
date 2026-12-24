"""Beta 1.30: toda foto de produto que entra perde o fundo, venha de onde vier."""
from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest
from graphics_sources import host_source
from PIL import Image, ImageChops, ImageDraw, ImageFilter
from test_photo_clearance import _flyer
from test_sheet_sections_beta88 import isolated_home  # noqa: F401

from srstudio.app import photo_cutout
from srstudio.graphics2 import cutout_queue, mobile_job, product_cutout
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.cutout_queue import CutoutQueue, Task, photos_with_background
from srstudio.graphics2.model import GraphicsDocument, GraphicsPage
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.product_cutout import already_cut, cut_photo, is_product, keep_background, original_of
from srstudio.graphics2.product_image_library import read_product_links, store_product_image
from srstudio.settings.store import SettingsStore

QML = (Path(product_cutout.__file__).with_name("qml") / "GraphicsEditor.qml").read_text(encoding="utf-8")
real = pytest.mark.skipif(not product_cutout.available(), reason="modelos de recorte não baixados aqui")
BOX = (160, 80, 330, 400)


def draw(path: Path, ground=(150, 105, 60), size=(480, 480)) -> Path:
    """Um pote vermelho sobre uma mesa com textura."""
    image = Image.effect_noise(size, 40).convert("RGB").filter(ImageFilter.GaussianBlur(2))
    image = Image.blend(image, Image.new("RGB", size, ground), .75)
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle(BOX, 28, fill=(200, 28, 34))
    pen.rectangle((180, 180, 310, 280), fill=(250, 235, 200))
    image.save(path, quality=93)
    return path


def fake_mask(image):
    mask = Image.new("L", image.size)
    ImageDraw.Draw(mask).rounded_rectangle(BOX, 28, fill=255)
    return mask


@pytest.fixture
def photo(tmp_path) -> Path:
    return draw(tmp_path / "pote na mesa.jpg")


@pytest.fixture
def recognizer(monkeypatch):
    """O reconhecimento no lugar dos modelos: aqui se testa o que é feito com ele."""
    calls = []

    def locate(image):
        calls.append(image.size)
        return fake_mask(image)
    monkeypatch.setattr(product_cutout, "available", lambda: True)
    monkeypatch.setattr(product_cutout, "locate", locate)
    return calls


# ---- O recorte ----------------------------------------------------------------------------------------
def test_photo_loses_the_background_and_the_original_is_kept(photo, recognizer) -> None:
    before = photo.read_bytes()
    made = cut_photo(photo)
    assert made.done and made.path.suffix == ".png" and photo.read_bytes() == before
    with Image.open(made.path) as image:
        assert image.size == (480, 480) and image.getpixel((5, 5))[3] == 0 and image.getpixel((245, 230))[3] == 255
    photo.unlink()  # a foto colada fica só na pasta temporária
    assert original_of(made.path).read_bytes() == before


def test_same_photo_is_recognized_once_even_with_another_name(photo, tmp_path, recognizer) -> None:
    first = cut_photo(photo)
    copy = tmp_path / "outra pasta.jpg"
    copy.write_bytes(photo.read_bytes())
    trimmed = cut_photo(copy, trim=True)
    assert cut_photo(copy).path == first.path and len(recognizer) == 1
    with Image.open(trimmed.path) as image:
        assert image.width < 200 and image.height < 350  # sem a sobra em volta
    assert original_of(trimmed.path) == original_of(first.path)


def test_photo_already_cut_is_left_alone(tmp_path, recognizer) -> None:
    image = Image.new("RGBA", (300, 300))
    ImageDraw.Draw(image).ellipse((60, 60, 240, 240), fill=(20, 90, 200, 255))
    image.save(tmp_path / "pronta.png")
    made = cut_photo(tmp_path / "pronta.png")
    assert not made.done and made.path == (tmp_path / "pronta.png").resolve() and not recognizer
    opaque = Image.new("RGBA", (300, 300), (255, 255, 255, 255))  # PNG com canal de transparência, mas sem usar
    assert already_cut(image) and not already_cut(opaque)


def test_picture_without_a_product_enters_whole(photo, recognizer, monkeypatch) -> None:
    hazy = Image.linear_gradient("L").resize((480, 480))  # cenário: o modelo hesita na imagem inteira
    monkeypatch.setattr(product_cutout, "locate", lambda image: recognizer.append(image.size) or hazy)
    assert not is_product(hazy) and not is_product(Image.new("L", (90, 90))) and not is_product(Image.new("L", (90, 90), 255))
    made = cut_photo(photo)
    assert not made.done and made.path == photo.resolve() and "inteira" in made.note
    cut_photo(photo)
    assert len(recognizer) == 1  # não pergunta de novo a cada importação
    assert cut_photo(photo, force=True).done  # mas a pessoa pode mandar


def test_edge_does_not_keep_the_old_background_color(tmp_path, recognizer) -> None:
    image = Image.new("RGB", (480, 480), (255, 255, 255))
    ImageDraw.Draw(image).rounded_rectangle(BOX, 28, fill=(150, 20, 24))
    image = image.filter(ImageFilter.GaussianBlur(1.2))
    image.save(tmp_path / "branco.png")
    with Image.open(cut_photo(tmp_path / "branco.png").path) as made:
        dark = Image.new("RGB", made.size, (10, 40, 20))
        dark.paste(made, mask=made.getchannel("A"))
        light = dark.convert("RGB").split()[1]
    assert light.getextrema()[1] < 110  # nenhum contorno claro em cima do fundo escuro


def test_large_and_turned_photos(tmp_path, recognizer) -> None:
    image = Image.new("RGB", (3000, 1000), (240, 240, 240))
    exif = Image.Exif()
    exif[274] = 6  # celular deitado
    image.save(tmp_path / "grande.jpg", exif=exif)
    cut_photo(tmp_path / "grande.jpg", force=True)
    assert recognizer == [(667, 2000)] or recognizer == [(666, 2000)]


def test_import_never_stops_because_of_the_cut(photo, recognizer, monkeypatch) -> None:
    monkeypatch.setattr(product_cutout, "locate", lambda image: (_ for _ in ()).throw(MemoryError()))
    made = product_cutout.imported_photo(photo)
    assert not made.done and made.path == photo and "entrou inteira" in made.note
    SettingsStore().update(auto_cutout=False)
    assert product_cutout.imported_photo(photo).note == ""


# ---- Dentro do encarte ------------------------------------------------------------------------------------
def _loose():
    session = GraphicsSession(GraphicsDocument(pages=[GraphicsPage()]))
    return session, GraphicsCommandRouter(session)


def test_loose_image_hugs_the_product_without_moving_it(photo, recognizer) -> None:
    session, router = _loose()
    node_id = router.dispatch({"name": "add_image", "source": str(photo), "x": 500, "y": 500}).payload["node_id"]
    t = session.page.node(node_id).transform
    scale, left, top = t.width / 480, t.x, t.y
    made = cut_photo(photo)
    result = router.dispatch({"name": "apply_cutout", "source": str(photo), "cut": str(made.path), "node_id": node_id})
    node = session.page.node(node_id)
    assert result.changed and node.metadata["bound_image_source"] == str(made.path)
    t = node.transform
    assert t.x == pytest.approx(left + BOX[0] * scale, abs=6 * scale) and t.y == pytest.approx(top + BOX[1] * scale, abs=6 * scale)
    assert t.width == pytest.approx((BOX[2] - BOX[0]) * scale, abs=12 * scale)
    router.dispatch({"name": "undo"})
    assert session.page.node(node_id).metadata["bound_image_source"] == str(photo)
    router.dispatch({"name": "redo"})
    back = router.dispatch({"name": "restore_background", "node_id": node_id})
    t = session.page.node(node_id).transform
    assert back.changed and (t.x, t.y, t.width) == pytest.approx((left, top, 480 * scale), abs=.5)
    assert not cut_photo(photo).done and "como você pediu" in cut_photo(photo).note  # não recorta de novo sozinho


def test_answer_that_arrives_late_does_not_touch_another_photo(photo, tmp_path, recognizer) -> None:
    session, router = _loose()
    node_id = router.dispatch({"name": "add_image", "source": str(photo)}).payload["node_id"]
    other = draw(tmp_path / "outra.jpg", (40, 90, 160))
    router.dispatch({"name": "replace_image", "node_id": node_id, "source": str(other)})
    late = {"name": "apply_cutout", "source": str(photo), "cut": str(cut_photo(photo).path), "node_id": node_id}
    assert not router.dispatch(late).changed and session.page.node(node_id).metadata["bound_image_source"] == str(other)
    router.dispatch({"name": "delete", "node_id": node_id})
    assert not router.dispatch({**late, "source": str(other), "node_id": "sumiu"}).changed


def _product_flyer(photo):
    session = _flyer(3)
    page = session.page
    slot = next(item for item in page.slots.values() if item.node_by_role.get("image"))
    node = page.node(slot.node_by_role["image"])
    GraphicsCommandRouter(session).dispatch({"name": "replace_image", "node_id": node.id, "source": str(photo)})
    return session, node.id


def test_product_photo_is_cut_on_every_page_and_in_the_list(photo, recognizer) -> None:
    session, node_id = _product_flyer(photo)
    session.document.metadata["products"] = [{"id": "1", "name": "POTE", "image_path": str(photo), "image": str(photo)}]
    assert str(photo.resolve()) in photos_with_background(session.document)
    made = cut_photo(photo, trim=True)
    count = GraphicsCommandRouter(session).dispatch({"name": "apply_cutout", "source": str(photo), "cut": str(made.path)}).payload["count"]
    assert count == 2 and session.document.metadata["products"][0]["image_path"] == str(made.path)
    assert session.page.node(node_id).metadata["bound_image_source"] == str(made.path)
    assert str(photo.resolve()) not in photos_with_background(session.document)


def test_flyer_born_in_the_main_program_asks_for_the_cut_once(tmp_path) -> None:
    from srstudio.core.models import Product, StudioProject
    from srstudio.graphics2.package import load_package
    from srstudio.graphics2.studio_bridge import prepare_studio_project
    project = StudioProject(name="Quinta")
    project.products.append(Product(original_name="CAFÉ 500G", price=9.9))
    made = prepare_studio_project(project, tmp_path)
    assert load_package(made.package_path, extract_assets_to=tmp_path / "x").metadata[cutout_queue.NEW_PHOTOS_KEY] is True
    text = (Path(product_cutout.__file__).parent / "qt_host.py").read_text(encoding="utf-8")
    assert "metadata.pop(NEW_PHOTOS_KEY, False)" in text


def test_only_the_photos_that_arrived_are_checked(photo, tmp_path) -> None:
    other = draw(tmp_path / "antiga.jpg")
    document = GraphicsDocument(pages=[GraphicsPage()])
    document.metadata["products"] = [{"id": "1", "image_path": str(photo)}, {"id": "2", "image_path": str(other)}, {"id": "3"}]
    assert photos_with_background(document, {str(photo)}) == [str(photo)]
    assert photos_with_background(document) == [str(photo), str(other)]


# ---- A fila --------------------------------------------------------------------------------------------------
def test_queue_does_one_at_a_time_and_the_placed_photo_goes_first(tmp_path, recognizer, monkeypatch) -> None:
    gate, done, finished = threading.Event(), [], threading.Event()
    photos = [draw(tmp_path / f"{n}.jpg", (40 * n + 20, 100, 90)) for n in range(4)]
    original = product_cutout.locate
    monkeypatch.setattr(product_cutout, "locate", lambda image: gate.wait(10) and original(image))

    def answer(value):
        done.append(value)
        if len(done) == 4:
            finished.set()
    queue = CutoutQueue(answer, idle=.05)
    assert queue.add(Task(str(photos[0])))
    assert queue.add(Task(str(photos[1]))) and queue.add(Task(str(photos[2]))) and not queue.add(Task(str(photos[1])))
    assert queue.add(Task(str(photos[3]), "peca"))
    gate.set()
    assert finished.wait(20)
    names = [Path(item["source"]).stem for item in done]
    assert names.index("3") < names.index("2") and all(item["cut"] for item in done) and done[-1]["left"] == 0


def test_library_keeps_the_cut_photo_for_the_next_flyers(photo, recognizer) -> None:
    entry = store_product_image("10", "POTE 1KG", str(photo))
    stored = cutout_queue.stored_cut(entry["image_path"])
    link = read_product_links()["10"]
    assert link["image_path"] == stored and link["name"] == "POTE 1KG"
    with Image.open(stored) as image:
        assert already_cut(image)
    assert original_of(stored).read_bytes() == photo.read_bytes()


def test_broken_file_becomes_a_message(tmp_path, recognizer) -> None:
    (tmp_path / "ruim.png").write_bytes(b"nada")
    assert not CutoutQueue._cut(Task(str(tmp_path / "ruim.png"), "x", True))["cut"]
    assert CutoutQueue._cut(Task(str(tmp_path / "ruim.png"), "x", True))["note"]


# ---- Cada porta de entrada --------------------------------------------------------------------------------------
def test_every_door_of_the_studio_goes_through_the_cut() -> None:
    host = host_source()
    assert 'name in {"replace_image", "add_image"}' in host and "self._cut_imported(" in host
    assert "imported_photo(_local(" in host  # foto do produto, escolhida ou colada
    assert 'self._cut_catalog({entry["image_path"] for entry in entries})' in host  # lote do banco: entra na hora e o fundo sai depois
    assert host.count("self._cut_catalog()") == 2  # planilha ou PPTX aberto dentro do Estúdio, e planilha atualizada
    assert "self._cut_catalog({" in host  # foto que chega da biblioteca com o encarte aberto
    launcher = (Path(product_cutout.__file__).parent / "qt_host.py").read_text(encoding="utf-8")
    assert "bridge._cut_catalog()" in launcher
    for name in ("removeBackgroundButton", "restoreBackgroundButton"):
        assert name in QML
    for call in ('"name": "add_image"', '"name": "replace_image"'):
        assert f"run({{{call}" in QML  # soltar o arquivo em cima do encarte


def test_phone_photo_uses_the_same_recognition(photo, recognizer, tmp_path) -> None:
    made, said = mobile_job.cut_out(photo, tmp_path / "celular")
    with Image.open(made) as image:
        assert "sem o fundo" in said and image.width < 200 and image.getpixel((1, 1))[3] < 60


def test_main_program_asks_the_studio(photo, recognizer, monkeypatch) -> None:
    def host(request, folder, timeout):
        assert folder.is_dir() and timeout == photo_cutout.TIMEOUT
        return json.loads(json.dumps(mobile_job.run(request)))
    assert photo_cutout.wanted(photo)
    made = photo_cutout.cut(photo, host)
    assert made.cut and made.path != str(photo) and not photo_cutout.wanted(made.path)

    def closed(*_args, **_options):
        raise ValueError("não instalado")
    assert photo_cutout.cut(photo, closed) == photo_cutout.Made(str(photo), note="não consegui tirar o fundo; a foto entrou inteira.")
    SettingsStore().update(auto_cutout=False)
    assert not photo_cutout.wanted(photo)


def test_choice_is_in_the_settings() -> None:
    assert SettingsStore().load().auto_cutout is True
    text = (Path(photo_cutout.__file__).with_name("settings_view.py")).read_text(encoding="utf-8")
    assert "auto_cutout" in text and "Fundo das fotos" in text


def test_keep_background_is_by_photo_and_not_by_name(photo, tmp_path, recognizer) -> None:
    keep_background(photo)
    same_name = tmp_path / "x"
    same_name.mkdir()
    assert not cut_photo(photo).done and cut_photo(draw(same_name / photo.name, (30, 120, 60))).done


# ---- Os modelos de verdade ------------------------------------------------------------------------------------------
@real
def test_models_find_the_product_on_any_ground(tmp_path) -> None:
    assert product_cutout.probe()
    for ground in ((255, 255, 255), (30, 110, 200), (150, 105, 60)):
        made = cut_photo(draw(tmp_path / f"{ground[0]}.jpg", ground))
        assert made.done, ground
        with Image.open(made.path) as image:
            alpha = image.getchannel("A").point(lambda v: 255 if v > 127 else 0)
        wrong = ImageChops.difference(alpha, fake_mask(alpha)).histogram()[255]
        assert wrong < .04 * (BOX[2] - BOX[0]) * (BOX[3] - BOX[1]), ground


@real
def test_scenery_is_not_a_product(tmp_path) -> None:
    folder = Path(product_cutout.__file__).parents[1] / "assets" / "flyer_gallery"
    with Image.open(folder / "background-002.webp") as image:
        image.convert("RGB").save(tmp_path / "cenario.jpg")
    assert not cut_photo(tmp_path / "cenario.jpg").done


def test_models_are_only_downloaded_checked() -> None:
    text = (Path(__file__).parents[1] / "tools" / "fetch_cutout_model.py").read_text(encoding="utf-8")
    assert text.count("SHA-256") >= 2
    build = (Path(__file__).parents[1] / "build" / "build_graphics2_host.py").read_text(encoding="utf-8")
    assert '"*.onnx"' in build


def test_offer_dropped_on_the_page_leaves_with_one_undo(photo, recognizer) -> None:
    """O recorte vinha como outro passo: o Ctrl+Z parecia não fazer nada."""
    session, router = _loose()
    node_id = router.dispatch({"name": "add_image", "source": str(photo)}).payload["node_id"]
    session.history.clear()
    router.dispatch({"name": "move", "node_ids": [node_id], "dx": 5, "dy": 0})
    router.dispatch({"name": "duplicate"})
    before = len(session.page.nodes)
    copied = next(key for key in session.page.nodes if key != node_id)
    cut = {"name": "apply_cutout", "source": str(photo), "cut": str(cut_photo(photo).path), "node_id": copied, "joined": True}
    result = router.dispatch(cut)
    assert result.changed and "Ctrl+Z" not in result.message
    router.dispatch({"name": "undo"})
    assert len(session.page.nodes) == before - 1
    router.dispatch({"name": "redo"})
    assert session.page.nodes[copied].metadata["bound_image_source"] != str(photo)
