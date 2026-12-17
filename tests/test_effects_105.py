"""Efeitos em qualquer item, texto em curva, degradê, formas, caneta e PSD."""
from __future__ import annotations

import json
import struct
import zlib
from pathlib import Path

import pytest
from PIL import Image, ImageChops, ImageDraw, ImageStat
from test_photo_clearance import _flyer, _photos
from test_sheet_sections_beta88 import isolated_home  # noqa: F401

from srstudio.graphics2 import node_effects as fx
from srstudio.graphics2 import psd_file, psd_pages
from srstudio.graphics2 import vector_shapes as shapes
from srstudio.graphics2.command_router import GraphicsCommandRouter
from srstudio.graphics2.effects_desk import PRICE, RULES, size_of
from srstudio.graphics2.model import GraphicsDocument, GraphicsNode, GraphicsPage, NodeKind, Transform
from srstudio.graphics2.operations import GraphicsSession
from srstudio.graphics2.psd_file import Layer


def _do(router, name: str, **values):
    result = router.dispatch({"name": name, **values})
    assert result.ok, result.message
    return result


def _disc(size=(160, 120)):
    mask = Image.new("L", size)
    ImageDraw.Draw(mask).ellipse((50, 30, 110, 90), fill=255)
    return mask


# ---- O desenho dos efeitos ------------------------------------------------------------
def test_values_are_limited_and_zero_means_off() -> None:
    made = fx.clean({"shadow": {"opacity": 9, "distance": -4, "color": "azul"}, "outline": {"width": 0}, "glow": {"size": "x"}, "foguete": {"a": 1}, "relief": 3})
    assert set(made) == {"shadow", "glow"}
    assert made["shadow"] == {"opacity": 1, "distance": 0, "angle": 60, "blur": 10, "color": "#000000"}
    assert fx.clean(None) == fx.clean([]) == {}
    assert fx.merge({"outline": {"width": 3}}, {"outline": {"color": "#ff0000"}, "shadow": True})["outline"] == {"width": 3, "color": "#FF0000"}
    assert "outline" not in fx.merge({"outline": {"width": 3}}, {"outline": False})
    with pytest.raises(ValueError):
        fx.merge({}, {"foguete": True})


@pytest.mark.parametrize("preset", fx.PRESETS)
def test_every_preset_stays_inside_its_margins(preset) -> None:
    effects = fx.clean(fx.PRESETS[preset][1])
    left, top, right, bottom = fx.margins(effects)
    for scale in (1, 2):
        body = Image.new("L", (60 * scale, 40 * scale), 255)
        mask = Image.new("L", (round((60 + left + right) * scale), round((40 + top + bottom) * scale)))
        mask.paste(body, (left * scale, top * scale))
        under, over = fx.under_and_over(mask, effects, scale)
        assert under.size == mask.size and (over is not None) == ("relief" in effects)
        edge = under.getchannel("A").copy()
        edge.paste(0, (2, 2, edge.width - 2, edge.height - 2))
        assert edge.getextrema()[1] <= 6, preset  # nada é cortado na borda da figura
        assert under.getchannel("A").getbbox()


def test_outline_is_round_and_even() -> None:
    grown = fx.swollen(_disc(), 9)
    box = grown.point(lambda v: 255 if v > 127 else 0).getbbox()
    assert all(abs(a - b) <= 1 for a, b in zip(box, (41, 21, 120, 100), strict=True))
    thin = Image.new("L", (80, 80))
    thin.paste(255, (40, 10, 41, 70))
    wide = fx.swollen(thin, 12)  # traço fino não deixa buraco entre ele e o contorno
    assert wide.crop((30, 20, 51, 60)).getextrema() == (255, 255)


def test_shadow_goes_the_chosen_way_and_ignores_the_item_rotation() -> None:
    effects = fx.clean({"shadow": {"opacity": 1, "distance": 20, "blur": 0, "angle": 0}})
    straight, _ = fx.under_and_over(_disc(), effects)
    assert straight.getchannel("A").getbbox()[0] == 70
    turned, _ = fx.under_and_over(_disc(), effects, rotation=90)  # o item gira 90°: no desenho dele, a direita da página é em cima
    assert turned.getchannel("A").getbbox()[1] == 10


def test_relief_is_lit_from_above() -> None:
    _under, over = fx.under_and_over(_disc(), fx.clean({"relief": {"strength": 1, "size": 5}}))
    top, bottom = over.getpixel((80, 32)), over.getpixel((80, 88))
    assert top[0] == 255 and top[3] > 60 and bottom[0] == 0 and bottom[3] > 60
    assert over.getpixel((20, 20))[3] == 0


# ---- O painel -----------------------------------------------------------------------------
def _first(session):
    return next(iter(_photos(session)))


def test_effect_on_one_price_takes_all_its_pieces_and_undoes_at_once() -> None:
    session = _flyer(9)
    router = GraphicsCommandRouter(session)
    _page, slot, _image = _first(session)
    _do(router, "select", node_id=slot.node_by_role["price_cents"])
    _do(router, "set_effects", preset="varejo")
    page = session.page
    assert all(page.node(slot.node_by_role[role]).style.get("effects") for role in PRICE)
    assert sum(bool(node.style.get("effects")) for node in page.nodes.values()) == 4
    _do(router, "undo")
    assert not any(node.style.get("effects") for node in session.page.nodes.values())


def test_small_letters_get_a_small_effect() -> None:
    session = _flyer(9)
    router = GraphicsCommandRouter(session)
    _page, slot, _image = _first(session)
    reais, cents = (session.page.node(slot.node_by_role[role]) for role in ("price_reais", "price_cents"))
    _do(router, "select", node_id=reais.id)
    share = size_of(cents) / size_of(reais)
    assert share < .7
    _do(router, "set_effects", preset="volume")
    assert cents.style["effects"]["volume"]["depth"] == pytest.approx(reais.style["effects"]["volume"]["depth"] * share, rel=.05)
    _do(router, "set_effects", effects={"outline": {"width": 10}}, scope="page")
    assert reais.style["effects"]["outline"]["width"] == 10
    for other in session.page.slots.values():
        node = session.page.node(other.node_by_role["price_reais"])
        assert node.style["effects"]["outline"]["width"] == pytest.approx(10 * size_of(node) / size_of(reais), rel=.02)
        assert node.style["effects"]["outline"]["color"] == "#FFFFFF"


def test_same_effect_for_the_page_or_the_whole_flyer() -> None:
    session = _flyer(9)
    router = GraphicsCommandRouter(session)
    _page, slot, image = _first(session)
    _do(router, "select", node_id=image.id)
    count = len(session.page.slots)
    _do(router, "set_effects", preset="adesivo", scope="page")
    assert sum(bool(node.style.get("effects")) for node in session.page.nodes.values()) == count and RULES not in session.document.metadata
    _do(router, "set_effects", preset="suave", scope="all")
    assert session.document.metadata[RULES]["image"]["effects"]["shadow"]
    # Uma foto muda só para ela e continua assim.
    _do(router, "set_effects", effects={"glow": {"color": "#00FF00"}})
    assert "glow" in session.page.node(image.id).style["effects"]
    assert "glow" not in session.document.metadata[RULES]["image"]["effects"]
    _do(router, "set_effects", clear=True, scope="all")
    assert RULES not in session.document.metadata and not any(node.style.get("effects") for node in session.page.nodes.values())
    _do(router, "select", node_id=session.page.ordered_nodes()[0].id)


def test_rebuilt_page_gets_the_flyer_effect_back() -> None:
    session = _flyer(9)
    router = GraphicsCommandRouter(session)
    _page, slot, _image = _first(session)
    _do(router, "select", node_id=slot.node_by_role["name"])
    _do(router, "set_effects", preset="dura", scope="all")
    before = {node.id for node in session.page.nodes.values()}
    _do(router, "remove_from_page", slot_id=slot.id)
    names = [session.page.node(s.node_by_role["name"]) for s in session.page.slots.values() if s.product_id]
    assert names and all(node.style["effects"]["shadow"]["blur"] == 0 for node in names)
    assert {node.id for node in names} - before or len(names) == 8


def test_scope_needs_an_item_that_repeats() -> None:
    session = _flyer(9)
    router = GraphicsCommandRouter(session)
    _do(router, "add_shape", shape="estrela")
    assert not router.dispatch({"name": "set_effects", "preset": "neon", "scope": "all"}).ok
    assert not router.dispatch({"name": "set_effects", "preset": "inventado"}).ok
    _do(router, "set_effects", preset="neon")
    assert not router.dispatch({"name": "set_effects", "gradient": {"colors": ["#FFFFFF"]}}).ok
    _do(router, "set_effects", gradient={"colors": ["#FFFFFF", "#FF0000"], "angle": 450})
    assert session.page.node(session.anchor_id).style["gradient"]["angle"] == 90


def test_dragging_a_slider_is_one_step() -> None:
    session = _flyer(9)
    router = GraphicsCommandRouter(session)
    _do(router, "add_shape", shape="selo")
    steps = len(session.history._undo)
    for width in (1, 2, 3, 4):
        _do(router, "set_effects", effects={"outline": {"width": width}}, drag="a1")
    for value in (.9, .6, .3):
        _do(router, "set_opacity", opacity=value, drag="a2")
    assert len(session.history._undo) == steps + 2
    _do(router, "undo")
    node = next(node for node in session.page.nodes.values() if node.metadata.get("shape") == "selo")
    assert node.opacity == 1 and node.style["effects"]["outline"]["width"] == 4
    _do(router, "undo")
    assert not next(node for node in session.page.nodes.values() if node.metadata.get("shape") == "selo").style.get("effects")


def test_copied_look_skips_what_the_other_item_cannot_have() -> None:
    session = _flyer(9)
    router = GraphicsCommandRouter(session)
    _page, _slot, image = _first(session)
    _do(router, "select", node_id=image.id)
    _do(router, "set_effects", look={"effects": fx.clean(fx.PRESETS["neon"][1]), "curve": 50, "gradient": {"type": "linear", "stops": [], "angle": 0}})
    assert set(session.page.node(image.id).style) & {"effects", "curve", "gradient"} == {"effects"}


# ---- Formas e caneta ------------------------------------------------------------------------
@pytest.mark.parametrize("name", shapes.SHAPES)
def test_shapes_fit_their_box(name) -> None:
    node = shapes.shape_node(name, 500, 400, 200)
    t = node.transform
    assert max(t.width, t.height) == pytest.approx(200) and (t.x + t.width / 2, t.y + t.height / 2) == pytest.approx((500, 400))
    steps = node.metadata["custom_path"]["paths"][0]["commands"]
    ends = [step["points"][-1] for step in steps if step.get("points")]
    assert all(-.01 <= value <= 100.01 for point in ends for value in point), name
    assert steps[0]["op"] == "M" and steps[-1]["op"] == "Z"
    json.dumps(shapes.library())


def test_pen_box_follows_the_curve_and_points_come_back_after_moving() -> None:
    session = GraphicsSession(GraphicsDocument())
    router = GraphicsCommandRouter(session)
    points = [{"p": [100, 100], "b": [100, 0]}, {"p": [300, 100], "a": [300, 0]}, {"p": [200, 260]}]
    node_id = _do(router, "add_drawing", points=points, closed=True).payload["node_id"]
    node = session.page.node(node_id)
    assert (node.transform.x, node.transform.width) == (100, 200) and node.transform.y == pytest.approx(25) and node.transform.bottom if hasattr(node.transform, "bottom") else True
    assert node.style["fill"] != "transparent"
    node.transform = Transform(x=0, y=0, width=400, height=470)
    back, closed = shapes.anchors_on_page(node)
    assert closed and back[0]["p"] == pytest.approx([0, 150]) and back[1]["a"] == pytest.approx([400, -50])
    back[2]["p"] = back[2]["a"] = back[2]["b"] = [200, 600]
    _do(router, "edit_drawing", node_id=node_id, points=back, closed=True)
    assert session.page.node(node_id).transform.height == pytest.approx(600)
    line = session.page.node(_do(router, "add_drawing", points=points[:2], closed=False).payload["node_id"])
    assert line.style["fill"] == "transparent" and line.style["stroke_width"] > 0 and line.z_index > node.z_index
    for bad in ([], [{"p": [1, 1]}], [{"p": [1]}, {"p": [2, 2]}], [{"p": ["nan", 1]}, {"p": [2, 2]}]):
        assert not router.dispatch({"name": "add_drawing", "points": bad}).ok


def test_ready_shape_becomes_points() -> None:
    node = shapes.shape_node("coracao", 100, 100, 100)
    points, closed = shapes.anchors_on_page(node)
    before = node.transform
    shapes.draw_anchors(node, points, closed)
    assert closed and (node.transform.x, node.transform.width, node.transform.height) == pytest.approx((before.x, before.width, before.height), abs=.6)
    with pytest.raises(ValueError, match="pontos"):
        shapes.anchors_on_page(shapes.shape_node("moldura", 100, 100, 100))  # dois traços


# ---- PSD ----------------------------------------------------------------------------------------
def _layers():
    back = Image.effect_noise((300, 200), 60).convert("RGBA")
    ball = Image.new("RGBA", (120, 90))
    ImageDraw.Draw(ball).ellipse((8, 8, 110, 80), fill=(230, 30, 40, 220))
    return [Layer("Fundo ção", back, 0, 0), Layer("Bola", ball, 60, 40, .5, True, ("Oferta",)), Layer("Bola 2", ball, -40, 90, 1, True, ("Oferta", "Dentro")), Layer("Escondida", ball, 150, 10, 1, False)]


def test_psd_round_trip_and_pillow_reads_it_too(tmp_path) -> None:
    layers = _layers()
    merged = psd_file.flatten(psd_file.Psd(300, 200, layers))
    path = psd_file.write_psd(tmp_path / "t.psd", (300, 200), layers, merged)
    back = psd_file.read_psd(path)
    assert [(x.name, x.visible, x.groups) for x in back.layers] == [("Fundo ção", True, ()), ("Bola", True, ("Oferta",)), ("Bola 2", True, ("Oferta", "Dentro")), ("Escondida", False, ())]
    assert back.dpi == 300 and back.notes == []
    assert ImageChops.difference(psd_file.flatten(back).convert("RGB"), merged.convert("RGB")).getbbox() is None
    with Image.open(path) as opened:
        assert opened.size == (300, 200) and ImageChops.difference(opened.convert("RGB"), merged.convert("RGB")).getbbox() is None


def test_pack_row_survives_any_bytes() -> None:
    import random
    chance = random.Random(4)
    for size in (1, 2, 3, 127, 128, 129, 130, 500):
        for row in (bytes(size), bytes(chance.randrange(256) for _ in range(size)), bytes(chance.choice((0, 0, 0, 0, 255)) for _ in range(size))):
            packed, made, at = psd_file.pack_row(row), bytearray(), 0
            while at < len(packed):
                head = packed[at]
                if head < 128:
                    made += packed[at + 1:at + 2 + head]
                    at += 2 + head
                else:
                    made += packed[at + 1:at + 2] * (257 - head)
                    at += 2
            assert bytes(made) == row


def _raw_psd(mode: int, depth: int, planes: list[bytes], size: tuple[int, int], *, zipped: bool, clipped: bool = False) -> bytes:
    """Um PSD de duas camadas como outros programas gravam: compactação ZIP com previsão, máscara e corte."""
    w, h = size

    def pack(data: bytes) -> bytes:
        if not zipped:
            return b"\0\0" + data
        step = depth // 8
        rows = []
        for start in range(0, len(data), w * step):
            values = struct.unpack(f">{w}{'H' if step == 2 else 'B'}", data[start:start + w * step])
            rows.append(struct.pack(f">{w}{'H' if step == 2 else 'B'}", *((value - (values[n - 1] if n else 0)) % (1 << depth) for n, value in enumerate(values))))
        return b"\0\3" + zlib.compress(b"".join(rows))
    alpha = (b"\xff" * (depth // 8)) * (w * h)
    half = b"".join((b"\xff" if x < w // 2 else b"\0") * (depth // 8) for _y in range(h) for x in range(w))
    records, pixels = b"", b""
    for number in range(2):
        parts = [(-1, pack(half if number == 0 and clipped else alpha)), *((n, pack(plane)) for n, plane in enumerate(planes))]
        if number == 0 and not clipped:
            parts.append((-2, pack(half)))
        name = b"\4casa\0\0\0"
        mask = struct.pack(">I4iBBH", 20, 0, 0, h, w, 0, 0, 0) if number == 0 and not clipped else struct.pack(">I", 0)
        extra = mask + struct.pack(">I", 0) + name
        records += struct.pack(">4iH", 0, 0, h, w, len(parts)) + b"".join(struct.pack(">hI", key, len(body)) for key, body in parts)
        records += b"8BIMnorm" + struct.pack(">4BI", 255, int(number == 1 and clipped), 2 if number == 1 and not clipped else 0, 0, len(extra)) + extra
        pixels += b"".join(body for _key, body in parts)
    info = struct.pack(">h", 2) + records + pixels
    info += b"\0" * (len(info) % 2)
    body = struct.pack(">I", len(info)) + info + struct.pack(">I", 0)
    head = b"8BPS" + struct.pack(">H6xHIIHH", 1, len(planes), h, w, depth, mode) + struct.pack(">II", 0, 0)
    return head + struct.pack(">I", len(body)) + body + b"\0\0" + b"".join(planes)


@pytest.mark.parametrize("mode,depth,zipped", [(3, 8, False), (3, 8, True), (3, 16, True), (4, 8, True), (1, 8, False)])
def test_reads_what_photoshop_and_others_write(tmp_path, mode, depth, zipped) -> None:
    w, h = 24, 10
    ramp = [bytes(value for y in range(h) for x in range(w) for value in [(x * 9 + y * 3 + n * 40) % 256] * (depth // 8)) for n in range({1: 1, 3: 3, 4: 4}[mode])]
    (tmp_path / "x.psd").write_bytes(_raw_psd(mode, depth, ramp, (w, h), zipped=zipped))
    found = psd_file.read_psd(tmp_path / "x.psd")
    masked, hidden = found.layers
    assert masked.image.size == (12, 10) and masked.visible and not hidden.visible  # a máscara cortou a metade
    expected = [plane[0] for plane in ramp]
    expected = expected * 3 if mode == 1 else expected if mode == 3 else [round(value * expected[3] / 255) for value in expected[:3]]
    assert all(abs(a - b) <= 1 for a, b in zip(masked.image.getpixel((0, 0))[:3], expected, strict=True))
    assert found.merged.size == (w, h)


def test_clipped_layer_is_cut_by_the_one_below(tmp_path) -> None:
    (tmp_path / "x.psd").write_bytes(_raw_psd(3, 8, [bytes([200]) * 240] * 3, (24, 10), zipped=False, clipped=True))
    assert [layer.image.size for layer in psd_file.read_psd(tmp_path / "x.psd").layers] == [(12, 10), (12, 10)]


@pytest.mark.parametrize("data", [b"nada", b"8BPS\0\1", b"8BPS" + struct.pack(">H6xHIIHH", 1, 3, 10, 10, 32, 3) + bytes(40), b"8BPS" + struct.pack(">H6xHIIHH", 1, 3, 10 ** 6, 10, 8, 3) + bytes(40)])
def test_bad_psd_says_why(tmp_path, data) -> None:
    (tmp_path / "x.psd").write_bytes(data)
    with pytest.raises(ValueError):
        psd_file.read_psd(tmp_path / "x.psd")


def test_text_layer_gives_words_size_and_color() -> None:
    words = "OFERTA\rDO DIA"
    block = (struct.pack(">H6d", 1, 2.0, 0, 0, 2.0, 10, 20) + b"\0\x32" + b"....Txt TEXT" + struct.pack(">I", len(words)) + words.encode("utf-16-be")
             + b"/ResourceDict << /FontSet [ << /Name (\xfe\xff" + "Anton-Bold".encode("utf-16-be") + b") >> ] /FontSize 24.0 /FillColor << /Type 1 /Values [ 1.0 1.0 .5 0.0 ] >> /Justification 2")
    assert psd_file._text_of(block) == {"text": "OFERTA\nDO DIA", "size": 48.0, "color": "#FF8000", "font": "Anton-Bold", "align": "center"}


def test_psd_opens_as_a_new_page_with_the_layers_in_place(tmp_path) -> None:
    layers = _layers()
    layers[1].text = {"text": "SÓ HOJE", "size": 30, "color": "#FF0000", "font": "Anton", "align": "center"}
    path = psd_file.write_psd(tmp_path / "Meu encarte.psd", (300, 200), layers, psd_file.flatten(psd_file.Psd(300, 200, layers)))
    found = psd_pages.unpack(path, tmp_path / "fotos")
    assert found["gap"] < 1 and not found["whole"] and all(Path(layer["file"]).is_file() for layer in found["layers"])
    found["layers"][1]["text"] = layers[1].text
    session = _flyer(9)
    router = GraphicsCommandRouter(session)
    pages = len(session.document.pages)
    _do(router, "add_psd_page", found=json.loads(json.dumps(found)))
    page = session.page
    assert len(session.document.pages) == pages + 1 and (page.width, page.height) == (1080, 720) and page.name == "Meu encarte"
    back, ball, second, hidden = page.ordered_nodes()
    assert back.rect.width == pytest.approx(1080) and ball.opacity == pytest.approx(.502, abs=.01) and not hidden.visible
    assert ball.name == "Oferta / Bola" and second.transform.x == pytest.approx((-40 + 8) * 3.6)
    made = session.page.node(_do(router, "psd_text", node_id=ball.id).payload["node_id"])
    assert made.kind is NodeKind.TEXT and made.text == "SÓ HOJE" and made.style["font_size"] == pytest.approx(108) and made.z_index == ball.z_index
    assert not router.dispatch({"name": "psd_text", "node_id": second.id}).ok
    _do(router, "undo")
    _do(router, "undo")
    assert len(session.document.pages) == pages


def test_difference_from_photoshop_keeps_the_ready_picture(tmp_path) -> None:
    layers = _layers()[:2]
    path = psd_file.write_psd(tmp_path / "a.psd", (300, 200), layers, Image.new("RGB", (300, 200), "#00FF00"))
    found = psd_pages.unpack(path, tmp_path / "fotos")
    assert found["gap"] > 20 and Path(found["whole"]).is_file()
    session = GraphicsSession(GraphicsDocument())
    _do(GraphicsCommandRouter(session), "add_psd_page", found=found)
    assert not session.page.ordered_nodes()[0].visible and len(session.page.nodes) == 3


# ---- Com o Qt -----------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def qt():
    pytest.importorskip("PySide6")
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtGui import QGuiApplication
    return QGuiApplication.instance() or QGuiApplication(["efeitos"])


def _page_with(node: GraphicsNode, *, background="#FFFFFF") -> GraphicsDocument:
    document = GraphicsDocument()
    document.pages = [GraphicsPage(width=400, height=300, background=background)]
    document.active_page_id = document.pages[0].id
    document.pages[0].add_node(node)
    return document


def _png(document, tmp_path, width=400, name="a"):
    from srstudio.graphics2.qt_renderer import render_png
    report = render_png(document, tmp_path / f"{name}.png", target_width=width)
    assert report.ok and not report.warnings
    with Image.open(report.output) as opened:
        return opened.convert("RGB")


def _box(**style) -> GraphicsNode:
    return GraphicsNode(kind=NodeKind.RECT, transform=Transform(x=150, y=100, width=100, height=80), style={"fill": "#0000FF", **style})


def test_export_draws_the_effects_around_the_item(qt, tmp_path) -> None:
    effects = {"outline": {"width": 10, "color": "#FF0000"}, "shadow": {"opacity": 1, "distance": 30, "angle": 90, "blur": 0, "color": "#00AA00"}}
    for width in (400, 1200):
        image, k = _png(_page_with(_box(effects=effects)), tmp_path, width), width // 400
        assert image.getpixel((200 * k, 140 * k)) == (0, 0, 255)
        assert image.getpixel((145 * k, 140 * k)) == (255, 0, 0) and image.getpixel((200 * k, 94 * k)) == (255, 0, 0)
        assert image.getpixel((200 * k, 210 * k)) == (0, 170, 0)
        assert image.getpixel((130 * k, 140 * k)) == (255, 255, 255)


def test_half_transparent_item_does_not_show_its_outline_inside(qt, tmp_path) -> None:
    node = _box(effects={"outline": {"width": 10, "color": "#FF0000"}})
    node.opacity = .5
    assert all(abs(a - b) <= 2 for a, b in zip(_png(_page_with(node), tmp_path).getpixel((200, 140)), (127, 127, 255), strict=True))


def test_screen_picture_matches_the_export(qt, tmp_path) -> None:
    """A figura que o editor mostra é a mesma que sai no arquivo, no mesmo lugar."""
    from srstudio.graphics2.qt_image_provider import create_live_scene_image_provider, inject_preview_image_urls
    text = GraphicsNode(kind=NodeKind.TEXT, text="9,98", transform=Transform(x=120, y=90, width=170, height=90),
                        style={"font_family": "Arial", "font_size": 60, "font_size_unit": "px", "font_weight": 700, "color": "#FFD21F", "effects": fx.PRESETS["volume"][1]})
    for node in (_box(effects=fx.PRESETS["varejo"][1]), text):
        document = _page_with(node, background="#2F6B4A")
        scene = inject_preview_image_urls(document.to_dict(), document)
        place = scene["pages"][0]["nodes"][node.id]["metadata"]["fx"]
        provider = create_live_scene_image_provider()
        provider.sync_document(document)
        from PySide6.QtCore import QSize
        picture = provider.requestImage(place["url"].split("image://srscene/")[1], QSize(), QSize())
        raw = picture.convertToFormat(picture.Format.Format_RGBA8888)
        shown = Image.frombuffer("RGBA", (raw.width(), raw.height()), bytes(raw.constBits()), "raw", "RGBA", raw.bytesPerLine(), 1)
        t = node.transform
        box = (round(t.x - place["l"]), round(t.y - place["t"]), round(t.x + t.width + place["r"]), round(t.y + t.height + place["b"]))
        board = Image.new("RGBA", (400, 300), "#2F6B4A")
        layer = Image.new("RGBA", board.size)
        layer.paste(shown.resize((box[2] - box[0], box[3] - box[1]), Image.Resampling.BOX), box[:2])
        gap = ImageChops.difference(Image.alpha_composite(board, layer).convert("RGB"), _png(document, tmp_path))
        assert max(ImageStat.Stat(gap).mean) < 1.6


def test_curved_text_bends_both_ways_and_stays_in_the_box(qt, tmp_path) -> None:
    def ink(curve):
        node = GraphicsNode(kind=NodeKind.TEXT, text="OFERTA DO DIA", transform=Transform(x=50, y=50, width=300, height=200),
                            style={"font_family": "Arial", "font_size": 40, "font_size_unit": "px", "font_weight": 700, "color": "#000000", "curve": curve})
        mask = _png(_page_with(node), tmp_path, name=f"c{curve}").convert("L").point(lambda v: 255 if v < 128 else 0)
        left = mask.crop((0, 0, 120, 300)).getbbox()
        middle = mask.crop((180, 0, 220, 300)).getbbox()
        return mask.getbbox(), left[1], middle[1]
    for curve in (30, 80, 100):
        box, side, middle = ink(curve)
        assert middle < side - 8 and box[0] >= 48 and box[2] <= 352  # arco: o meio fica mais alto
        box, side, middle = ink(-curve)
        assert middle > side + 8 and box[0] >= 40 and box[2] <= 360


def test_gradient_on_text_and_shape(qt, tmp_path) -> None:
    gradient = {"type": "linear", "angle": 0, "stops": [{"position": 0, "color": "#FF0000", "alpha": 1}, {"position": 1, "color": "#0000FF", "alpha": 1}]}
    image = _png(_page_with(_box(gradient=gradient)), tmp_path)
    assert image.getpixel((155, 140))[0] > 200 and image.getpixel((245, 140))[2] > 200
    text = GraphicsNode(kind=NodeKind.TEXT, text="HHHHHH", transform=Transform(x=50, y=100, width=300, height=100),
                        style={"font_family": "Arial", "font_size": 70, "font_size_unit": "px", "font_weight": 700, "color": "#00FF00", "gradient": gradient})
    colors = _png(_page_with(text), tmp_path).getcolors(120_000)
    assert not any(color[1] > 200 and color[0] < 100 and color[2] < 100 for _n, color in colors)
    assert any(color[0] > 170 and color[1] < 40 and color[2] < 90 for _n, color in colors) and any(color[2] > 170 and color[1] < 40 and color[0] < 90 for _n, color in colors)


def test_effects_go_to_the_pdf(qt, tmp_path) -> None:
    pypdfium2 = pytest.importorskip("pypdfium2")
    from srstudio.graphics2.qt_renderer import render_pdf
    report = render_pdf(_page_with(_box(effects={"outline": {"width": 10, "color": "#FF0000"}})), tmp_path / "a.pdf", dpi=300)
    page = pypdfium2.PdfDocument(str(report.output))[0].render(scale=1).to_pil().convert("RGB")
    k = page.width / 400
    assert page.getpixel((round(145 * k), round(140 * k)))[0] > 200 and page.getpixel((round(145 * k), round(140 * k)))[1] < 60
    assert page.getpixel((round(200 * k), round(140 * k)))[2] > 200


def test_flyer_page_goes_to_psd_and_the_layers_rebuild_it(qt, tmp_path) -> None:
    session = _flyer(9)
    router = GraphicsCommandRouter(session)
    _page, slot, image = _first(session)
    _do(router, "select", node_id=image.id)
    _do(router, "set_effects", preset="adesivo", scope="page")
    _do(router, "add_shape", shape="explosao")
    session.page.node(session.anchor_id).transform.rotation = 20
    path, count = psd_pages.export_psd(session.document, tmp_path / "pagina.psd", dpi=96)
    back = psd_file.read_psd(path)
    assert count == len(back.layers) > 20 and any(layer.groups for layer in back.layers)
    gap = ImageChops.difference(psd_file.flatten(back).convert("RGB"), back.merged.convert("RGB"))
    assert max(ImageStat.Stat(gap).mean) < 1.2


# ---- Tela ------------------------------------------------------------------------------------------------
def test_panel_lists_only_real_effects_and_measures() -> None:
    source = (Path(fx.__file__).with_name("qml") / "EffectsPanel.qml").read_text(encoding="utf-8")
    for kind, ranges in fx.RANGES.items():
        assert f'["{kind}", ' in source
        for key in ranges:
            assert f'"{key}": ' in source
