"""A foto do produto nunca cobre o preço nem o nome.

Beta 87: medido nos encartes originais da Quinta Filé, a foto enche o cartão e
passa por trás da plaqueta. Até a Beta 86 ela parava antes da plaqueta e ficava
pequena. O que não muda: preço e nome sempre por cima e o produto reconhecível.
"""
from __future__ import annotations

import copy

import pytest

pytest.importorskip("PIL")
from srstudio.graphics2 import product_bank  # noqa: E402
from srstudio.graphics2 import reference_flyers as ref  # noqa: E402
from srstudio.graphics2.command_router import GraphicsCommandRouter  # noqa: E402
from srstudio.graphics2.item_slots import refresh_all_item_slots  # noqa: E402
from srstudio.graphics2.model import BindingRole, GraphicsDocument, Rect  # noqa: E402
from srstudio.graphics2.operations import GraphicsSession  # noqa: E402
from srstudio.graphics2.photo_clearance import _covered, photo_silhouette  # noqa: E402

NAMES = ("BEBIDA LÁCTEA PULSI 480G", "REQUEIJÃO CREMOSO RÁDIO TRADICIONAL 200G", "BOLACHA DANIX 130G",
         "CAFÉ 3 CORAÇÕES 500G", "ARROZ SMART 5KG", "BANANA PRATA", "ACÉM", "LEITE TRIANGULO 1L INTEGRAL",
         "ROSQUINHA FLAMBOYANT COCO 600G", "LEITE CAMPONESA 1L INTEGRAL", "TOMATE PERA")
TEXTS = (BindingRole.NAME, BindingRole.CURRENCY, BindingRole.PRICE_REAIS, BindingRole.PRICE_CENTS, BindingRole.UNIT)


def _flyer(count: int, model: str = "original") -> GraphicsSession:
    session = GraphicsSession(GraphicsDocument())
    session.document.metadata["products"] = [
        {"id": str(i), "code": f"P{i}", "name": name, "price": 25.83 if i % 2 else 3.99, "unit": "UN",
         "image_path": str((product_bank.find_bank_photo(name) or {}).get("path", ""))}
        for i, name in enumerate(NAMES[:count])]
    result = GraphicsCommandRouter(session).dispatch(
        {"name": "apply_reference_promotion", "campaign_id": "quarta-cafe", "model": model})
    assert result.ok, result.message
    return session


def _ink(node) -> Rect:
    """Caixa das letras, sem a folga da linha da fonte."""
    size, rows = float(node.style["font_size"]), str(node.text).count("\n")
    height = ref.CAP * size + ref.LINE_SPACING * size * rows
    return Rect(node.transform.x + size * .2, node.transform.y + (node.transform.height - height) / 2,
                node.transform.width - size * .4, height)


def _photos(session):
    for page in session.document.pages:
        for slot in page.slots.values():
            image = page.node(slot.node_by_role["image"])
            if image.visible:
                yield page, slot, image


@pytest.mark.parametrize("model", ("original", "grade"))
@pytest.mark.parametrize("count", range(1, 12))
def test_photo_never_reaches_price_or_name(count: int, model: str) -> None:
    session = _flyer(count, model)
    seen = 0
    for page, slot, image in _photos(session):
        shape = photo_silhouette(session.document, image)
        assert shape is not None
        seen += 1
        for role in TEXTS:
            node = page.node(slot.node_by_role[role.value])
            if node is not None and node.text:
                assert node.z_index > image.z_index
                if role is BindingRole.NAME and slot.metadata["reference_style"] in {"card", "strip"}:
                    assert _covered(shape[1], image.rect, _ink(node)) <= .004, (slot.metadata["reference_style"], node.text)
        for node_id in slot.metadata["decorative_nodes"]:
            node = page.node(node_id)
            if node is not None and node.name.startswith("Plaqueta"):
                assert node.z_index > image.z_index
                assert _covered(shape[1], image.rect, node.rect) <= ref_limit(slot)
    assert seen


def ref_limit(slot) -> float:
    return .25 if slot.metadata["reference_style"] == "card" else .10


def test_photo_fills_the_card_like_the_original_flyers() -> None:
    session = _flyer(11)
    fills = []
    for page, slot, image in _photos(session):
        if slot.metadata["reference_style"] == "card":
            panel = next(page.node(i) for i in slot.metadata["decorative_nodes"] if page.node(i).name == "Painel branco").rect
            fills.append(max(image.rect.width / panel.width, image.rect.height / panel.height))
    assert min(fills) > .80 and sum(fills) / len(fills) > .9, fills


def test_strip_photo_stays_between_name_and_price_band() -> None:
    session = _flyer(11)
    strips = [item for item in _photos(session) if item[1].metadata["reference_style"] == "strip"]
    assert strips
    for page, slot, image in strips:
        assert image.rect.bottom < ref.STRIP_BAND_Y
        assert image.z_index < 35
        assert image.rect.y >= _ink(page.node(slot.node_by_role["name"])).bottom


def test_card_name_stays_inside_the_header() -> None:
    session = _flyer(11)
    for page, slot, _image in _photos(session):
        if slot.metadata["reference_style"] == "card":
            panel = next(page.node(i) for i in slot.metadata["decorative_nodes"] if page.node(i).name == "Painel branco")
            assert _ink(page.node(slot.node_by_role["name"])).bottom < panel.transform.y


def _as_beta84(session) -> None:
    """Devolve o encarte ao desenho que a Beta 84 gravava."""
    for page, slot, image in _photos(session):
        slot.metadata.pop("photo_clearance")
        image.metadata.pop("auto_photo_rect")
        root = page.node(slot.metadata["root_node_id"]).rect
        style, geometry = slot.metadata["reference_style"], slot.metadata["reference_geometry"]
        if style == "card":
            frame = ref._abs(geometry["frame"], root)
            k = frame.width / 310
            box = Rect(frame.x + 15.7 * k, frame.y + 65.7 * k, 278.6 * k, 228 * k)
        elif style == "strip":
            image.z_index = 45
            top = 1088 if geometry["dense"] else 1042
            box = Rect(root.x + 6, top, root.width - 12, 1222 - top)
        else:
            box = ref._abs(geometry.pop("photo"), root)
        image.transform.x, image.transform.y = box.x, box.y
        image.transform.width, image.transform.height = box.width, box.height


def test_old_flyer_is_fixed_when_opened_and_manual_photo_is_kept() -> None:
    session = _flyer(11)
    good = {image.id: copy.copy(image.transform) for _p, _s, image in _photos(session)}
    _as_beta84(session)
    _page, _slot, moved = next(iter(_photos(session)))
    moved.transform.x += 40
    manual = copy.copy(moved.transform)
    refresh_all_item_slots(session.document)
    for _page, _slot, image in _photos(session):
        expected = manual if image.id == moved.id else good[image.id]
        for key in ("x", "y", "width", "height"):
            assert getattr(image.transform, key) == pytest.approx(getattr(expected, key), abs=.6), (image.id, key)
        assert image.z_index < 35


def test_price_update_keeps_manual_photo_and_autofit_restores_it() -> None:
    session = _flyer(11)
    _page, slot, image = next(iter(_photos(session)))
    automatic = copy.copy(image.transform)
    image.transform.x += 33
    moved = image.transform.x
    product = {**slot.metadata["original_product_snapshot"], "price": 7.77}
    assert ref.bind_reference_product(session, slot.id, product)
    image = session.page.node(image.id)
    assert image.transform.x == pytest.approx(moved)
    assert GraphicsCommandRouter(session).dispatch({"name": "auto_fit_product_image", "node_id": image.id}).ok
    image = session.page.node(image.id)
    assert image.transform.width == pytest.approx(automatic.width, rel=.12)
    assert image.transform.x < moved


def test_opaque_photo_also_respects_the_plate(tmp_path) -> None:
    from PIL import Image
    path = tmp_path / "quadrada.jpg"
    Image.new("RGB", (300, 300), "#AA3322").save(path)
    session = _flyer(11)
    slot = next(s for _p, s, _i in _photos(session) if s.metadata["reference_style"] == "card")
    assert ref.bind_reference_product(session, slot.id, {"id": "novo", "name": "CAIXA", "price": 9.99,
                                                        "image_path": str(path)})
    image = session.page.node(slot.node_by_role["image"])
    plate = ref._abs(slot.metadata["reference_geometry"]["plate"], session.page.node(slot.metadata["root_node_id"]).rect)
    assert _covered(photo_silhouette(session.document, image)[1], image.rect, plate) <= .25
    assert image.transform.width > 120 * session.page.node(slot.metadata["root_node_id"]).rect.width / 414


@pytest.mark.parametrize("campaign", ("pescados", "fim-de-ano", "muito-economia", "fds-santa-juliana", "quinta-do-file"))
def test_learned_layouts_do_not_hide_the_product_behind_texts(campaign: str) -> None:
    from srstudio.graphics2 import layout_memory as memory
    for layout in memory._memory()[campaign]["layouts"]:
        session = GraphicsSession(GraphicsDocument())
        slots = memory.build_learned_page(session, campaign, layout["id"], city="nova-ponte", date="16/12")
        for index, slot in enumerate(slots):
            name = NAMES[index % len(NAMES)]
            assert ref.bind_reference_product(session, slot.id, {
                "id": str(index), "name": name, "price": 12.89, "unit": "UN",
                "image_path": str(product_bank.find_bank_photo(name)["path"])})
        for page, slot, image in _photos(session):
            shape = photo_silhouette(session.document, image)[1]
            for role in TEXTS:
                node = page.node(str(slot.node_by_role.get(role.value) or ""))
                if node is not None and node.text:
                    assert _covered(shape, image.rect, _ink(node)) < .12, (layout["id"], role, slot.product_id)
