"""Letra da oferta com cor que dá para ler em cima da plaqueta.

Branco em etiqueta amarela, bege ou azul-clara some no celular. A cor da arte fica quando o contraste basta; quando
não basta, a letra ganha um tom escuro da própria plaqueta. A cor original fica anotada para a troca de tema valer.
"""
from __future__ import annotations

import re
from functools import lru_cache

from PIL import Image

from .contrast import LEAST, contrast, ink_on
from .model import GraphicsNode, GraphicsPage, NodeKind, Rect, SmartSlot

_SOLID = re.compile(r"#[0-9A-Fa-f]{6}")
_PLATES = {NodeKind.RECT, NodeKind.PATH, NodeKind.ELLIPSE}
_SMALL = 540  # largura da arte na memória: basta para saber a cor
BUSY = "foto"  # foto ou desenho atrás da letra: a cor da arte fica como está


@lru_cache(maxsize=96)
def art_pixels(name: str) -> Image.Image | None:
    from .layout_memory import memory_root
    try:
        with Image.open(memory_root() / "art" / name) as image:
            image.thumbnail((_SMALL, _SMALL * 2))
            return image.convert("RGBA")
    except OSError:
        return None


def _painted(node: GraphicsNode, box: Rect) -> str:
    """Cor da peça da arte atrás de ``box``: vazio se ali ela é transparente."""
    image = art_pixels(str(node.metadata.get("art") or "")) if node.metadata.get("art") else None
    if image is None:
        return BUSY
    whole = node.rect.normalized()
    wide, tall = image.width / max(whole.width, 1e-6), image.height / max(whole.height, 1e-6)
    left, top = max(0, int((box.x - whole.x) * wide)), max(0, int((box.y - whole.y) * tall))
    right, bottom = min(image.width, int((box.right - whole.x) * wide) + 1), min(image.height, int((box.bottom - whole.y) * tall) + 1)
    if right <= left or bottom <= top:
        return ""
    part = image.crop((left, top, right, bottom)).resize((12, 6), Image.Resampling.BOX)
    pixels = [part.getpixel((x, y)) for x in range(12) for y in range(6)]
    solid = [pixel[:3] for pixel in pixels if pixel[3] > 200]
    if len(solid) < len(pixels) * .6:
        return "" if len(solid) < len(pixels) * .3 else BUSY
    middle = tuple(sorted(channel)[len(channel) // 2] for channel in zip(*solid, strict=True))
    near = sum(max(abs(a - b) for a, b in zip(pixel, middle, strict=True)) < 26 for pixel in solid)
    return "#{:02X}{:02X}{:02X}".format(*middle) if near >= len(solid) * .8 else BUSY


def _nodes(page: GraphicsPage, slot: SmartSlot) -> tuple[list[GraphicsNode], list[GraphicsNode]]:
    """(textos da oferta, formas que podem estar atrás deles)."""
    root = page.node(str(slot.metadata.get("root_node_id") or ""))
    if root is None:
        return [], []
    own = [node for node_id in page.descendants(root.id) if (node := page.node(node_id)) is not None]
    around = [node for node in page.nodes.values() if node.parent_id is None and node.kind is NodeKind.IMAGE and node.metadata.get("art")]
    if root.parent_id and (parent := page.node(root.parent_id)) is not None:  # a barra da faixa é do grupo, não da oferta
        around += [node for child in parent.children if (node := page.node(child)) is not None]
    return [node for node in own if node.kind is NodeKind.TEXT], [
        node for node in (*own, *around) if node.visible and (node.kind is NodeKind.IMAGE or (
            node.kind in _PLATES and node.opacity > .6 and _SOLID.fullmatch(str(node.style.get("fill") or ""))))]


def ground_of(node: GraphicsNode, below: list[GraphicsNode]) -> str:
    """Cor lisa logo atrás da letra, ou vazio quando não dá para saber."""
    box = node.rect.normalized()
    x, y = box.x + box.width / 2.0, box.y + box.height / 2.0
    for plate in sorted(below, key=lambda item: item.z_index, reverse=True):
        around = plate.rect.normalized()
        if plate.z_index >= node.z_index or not (around.x <= x <= around.right and around.y <= y <= around.bottom):
            continue
        color = _painted(plate, box) if plate.kind is NodeKind.IMAGE else str(plate.style["fill"])
        if color:
            return "" if color == BUSY else color
    return ""


def release(page: GraphicsPage, slot: SmartSlot) -> None:
    """Volta às cores da arte, para a troca de tema reconhecer cada uma."""
    for node in _nodes(page, slot)[0]:
        kept = node.metadata.pop("ink", None)
        if kept and node.style.get("color") == kept["set"]:
            node.style["color"] = kept["art"]


def fit(page: GraphicsPage, slot: SmartSlot) -> None:
    release(page, slot)
    texts, plates = _nodes(page, slot)
    for node in texts:
        art = str(node.style.get("color") or "")
        if not node.visible or not str(node.text or "").strip() or not _SOLID.fullmatch(art):
            continue
        ground = ground_of(node, plates)
        if ground and contrast(art, ground) < LEAST and (ink := ink_on(ground, art)) != art:
            node.style["color"] = ink
            node.metadata["ink"] = {"art": art, "set": ink}
