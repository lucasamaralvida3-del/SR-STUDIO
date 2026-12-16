"""Edição direta: corte, letra, imagem solta, fundo branco e proporção da foto."""
from __future__ import annotations

import pytest

pytest.importorskip("PIL")
from PIL import Image, ImageDraw  # noqa: E402
from test_photo_clearance import _flyer, _photos  # noqa: E402

from srstudio.graphics2 import reference_flyers as ref  # noqa: E402
from srstudio.graphics2.command_router import GraphicsCommandRouter  # noqa: E402
from srstudio.graphics2.photo_clearance import photo_silhouette  # noqa: E402


@pytest.fixture
def bottle(tmp_path):
    """Garrafa fina no meio de uma foto branca larga, como as do banco da loja."""
    path = tmp_path / "garrafa.jpg"
    image = Image.new("RGB", (900, 600), "white")
    ImageDraw.Draw(image).rectangle((400, 60, 499, 539), fill="#5B2A86")
    ImageDraw.Draw(image).rectangle((430, 250, 469, 349), fill="white")  # rótulo branco
    image.save(path, quality=96)
    return path


def _card(session):
    return next((s, i) for _p, s, i in _photos(session) if s.metadata["reference_style"] == "card")


def _bind(session, slot, path, **extra):
    assert ref.bind_reference_product(session, slot.id, {"id": "g", "name": "SUCO", "price": 4.5, "unit": "UN",
                                                         "image_path": str(path), **extra})


def test_box_has_the_shape_of_the_product_and_not_of_the_file(bottle) -> None:
    session = _flyer(11)
    slot, image = _card(session)
    _bind(session, slot, bottle)
    image = session.page.node(image.id)
    assert image.transform.width / image.transform.height == pytest.approx(100 / 480, rel=.12)


def test_screen_receives_the_photo_already_cropped(bottle) -> None:
    """Regressão da Beta 86: a foto inteira era espremida na caixa recortada."""
    pytest.importorskip("PySide6")
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2.qt_image_provider import create_live_scene_image_provider
    _app = QGuiApplication.instance() or QGuiApplication([])
    session = _flyer(11)
    slot, image = _card(session)
    _bind(session, slot, bottle)
    image = session.page.node(image.id)
    provider = create_live_scene_image_provider()
    provider.sync_document(session.document)
    shown = provider.requestImage(f"{image.id}/x", QSize(), QSize())
    assert shown.width() / shown.height() == pytest.approx(image.transform.width / image.transform.height, rel=.02)


def test_crop_by_the_side_keeps_scale_and_can_be_restored(bottle) -> None:
    session = _flyer(11)
    router = GraphicsCommandRouter(session)
    slot, image = _card(session)
    _bind(session, slot, bottle)
    image = session.page.node(image.id)
    t, shape = image.rect, photo_silhouette(session.document, image)[0]
    assert router.dispatch({"name": "crop_photo", "node_id": image.id, "x": t.x, "y": t.y + t.height * .3,
                            "width": t.width, "height": t.height * .7}).ok
    image = session.page.node(image.id)
    assert photo_silhouette(session.document, image)[0] == pytest.approx(shape / .7, rel=.03)
    assert router.dispatch({"name": "crop_photo", "node_id": image.id, "x": t.x, "y": t.y, "width": t.width, "height": t.height}).ok
    image = session.page.node(image.id)
    assert photo_silhouette(session.document, image)[0] == pytest.approx(shape, rel=.03)
    assert not router.dispatch({"name": "crop_photo", "node_id": image.id, "x": t.x, "y": t.y, "width": .1, "height": .1}).ok


def test_price_change_keeps_crop_and_replaced_photo(bottle, tmp_path) -> None:
    other = tmp_path / "outra.png"
    Image.new("RGB", (300, 200), "#118844").save(other)
    session = _flyer(11)
    router = GraphicsCommandRouter(session)
    slot, image = _card(session)
    _bind(session, slot, bottle)
    assert router.dispatch({"name": "replace_image", "node_id": image.id, "source": str(other)}).ok
    _bind(session, slot, bottle, price=9.9)
    assert session.page.node(image.id).metadata["bound_image_source"] == str(other)
    _bind(session, slot, other, price=9.9)  # foto nova vinda do cadastro continua valendo
    _bind(session, slot, bottle, price=9.9)
    assert session.page.node(image.id).metadata["bound_image_source"] != str(other)


def test_white_background_is_removed_but_the_label_stays(bottle) -> None:
    session = _flyer(11)
    router = GraphicsCommandRouter(session)
    slot, image = _card(session)
    _bind(session, slot, bottle)
    result = router.dispatch({"name": "remove_white_background", "node_id": image.id})
    assert result.ok, result.message
    cut = Image.open(session.page.node(image.id).metadata["bound_image_source"])
    assert cut.getpixel((10, 10))[3] == 0 and cut.getpixel((450, 150))[3] == 255
    assert cut.getpixel((450, 300))[3] == 255
    assert router.dispatch({"name": "undo"}).ok
    assert str(bottle) in str(session.page.node(image.id).metadata.get("bound_image_source")) \
        or session.page.node(image.id).asset_id


def test_free_image_text_style_and_layer_steps(bottle) -> None:
    session = _flyer(11)
    router = GraphicsCommandRouter(session)
    before = session.document.to_dict()
    result = router.dispatch({"name": "add_image", "source": str(bottle), "x": 500, "y": 700})
    assert result.ok, result.message
    node = session.page.node(result.payload["node_id"])
    assert node.transform.width / node.transform.height == pytest.approx(1.5, rel=.01)
    assert router.dispatch({"name": "undo"}).ok
    assert session.document.to_dict() == before
    text = session.add_text("OI", x=100, y=100, width=200, height=50)
    assert router.dispatch({"name": "text_style", "font_factor": 2, "color": "#D71920", "align": "left"}).ok
    text = session.page.node(text.id)
    assert text.style["font_size"] == 56 and text.transform.width == 400 and text.transform.x == 0
    assert text.style["color"] == "#D71920" and text.style["align"] == "left"
    assert not router.dispatch({"name": "text_style", "font_factor": "nan"}).ok
    assert not router.dispatch({"name": "text_style", "align": "torto"}).ok


def test_layer_step_passes_the_next_touching_element() -> None:
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    session = GraphicsSession(GraphicsDocument())
    a, b, c = (session.add_text(name, x=x, y=0, width=100, height=50) for name, x in (("a", 0), ("b", 50), ("c", 600)))
    for node, level in ((a, 1), (b, 40), (c, 20)):
        session.page.node(node.id).z_index = level
    session.select(a.id)
    session.layer_selected("above")
    assert session.page.node(a.id).z_index == 41
    session.layer_selected("below")
    assert session.page.node(a.id).z_index == 39


def test_group_corner_scales_free_letters() -> None:
    from srstudio.graphics2.model import GraphicsDocument
    from srstudio.graphics2.operations import GraphicsSession
    session = GraphicsSession(GraphicsDocument())
    router = GraphicsCommandRouter(session)
    texts = [session.add_text(name, x=x, y=0, width=100, height=50) for name, x in (("a", 0), ("b", 100))]
    assert router.dispatch({"name": "select_many", "node_ids": [item.id for item in texts]}).ok
    group = session.group_selected()
    assert router.dispatch({"name": "scale_element", "node_id": group, "x": 0, "y": 0, "width": 400, "height": 100}).ok
    assert session.page.node(texts[1].id).transform.x == pytest.approx(200)
    assert session.page.node(texts[1].id).style["font_size"] == pytest.approx(56)
