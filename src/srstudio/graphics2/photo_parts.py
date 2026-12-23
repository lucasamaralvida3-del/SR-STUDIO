"""Peças da oferta que acompanham a foto do produto.

Nos encartes originais o designer ajusta à mão, em cada produto, a sombra, o limite escrito em pé e a etiqueta de
promoção. Aqui o produto muda de forma a cada planilha; estas peças se ajustam à foto que entrou.
"""
from __future__ import annotations

import math
from typing import Any

from .model import BindingRole, GraphicsNode, GraphicsPage, SmartSlot

TAG = "tag_layer"  # camada da etiqueta em relação à foto, na arte original
SHADOW = "photo_shadow"  # distância entre a base do produto e o topo da sombra


def marks(plate: dict[str, Any], spec: dict[str, Any]) -> dict[str, Any]:
    """O que o nó da peça guarda para poder seguir a foto depois."""
    if plate.get("when") == "promo" and int(plate["z"]) < int(spec["image_z"]):
        return {TAG: int(plate["z"]) - int(spec["image_z"])}
    return {SHADOW: float(plate["stands"])} if "stands" in plate else {}


def follow_photo(page: GraphicsPage, slot: SmartSlot) -> None:
    from .reference_flyers import has_photo
    photo = page.node(str(slot.node_by_role.get(BindingRole.IMAGE.value) or ""))
    root = page.node(str(slot.metadata.get("root_node_id") or ""))
    geometry = slot.metadata.get("reference_geometry") or {}
    if photo is None or root is None or not geometry or not has_photo(photo):
        return
    scale = min(root.transform.width / max(geometry["root"][2], 1e-6), root.transform.height / max(geometry["root"][3], 1e-6))
    extra = slot.metadata.get("reference_extra") or {}
    parts = [node for node_id in slot.metadata.get("decorative_nodes") or [] if (node := page.node(str(node_id))) is not None]
    for node in parts:
        if SHADOW in node.metadata:
            node.transform.y = photo.transform.y + photo.transform.height + node.metadata[SHADOW] * scale
    if tags := [node for node in parts if TAG in node.metadata]:
        words = [node for key, node_id in extra.items() if key.startswith("promo_") and (node := page.node(str(node_id)))]
        front = min((node.z_index for node in parts if TAG not in node.metadata and node.z_index > photo.z_index), default=10 ** 6)
        _show_tag(photo, tags, words, front)
    gap = ((geometry.get("spec") or {}).get("limit") or {}).get("beside")
    if gap is not None and (node := page.node(str(extra.get("limit") or ""))) is not None:
        _stand_beside(photo, node, float(gap) * scale)


def _show_tag(photo: GraphicsNode, tags: list[GraphicsNode], words: list[GraphicsNode], front: int) -> None:
    """A etiqueta sai de trás do produto; se ele chega às letras dela, ela passa para a frente (nunca do preço)."""
    from .photo_clearance import text_ink
    box = photo.rect
    hidden = any(min(box.right, ink.right) > max(box.x, ink.x) and min(box.bottom, ink.bottom) > max(box.y, ink.y)
                 for node in words if node.visible and node.text for ink in (text_ink(node),)) and photo.z_index + len(tags) < front
    for order, node in enumerate(sorted(tags, key=lambda item: item.metadata[TAG]), 1):
        node.z_index = photo.z_index + (order if hidden else node.metadata[TAG])


def _stand_beside(photo: GraphicsNode, node: GraphicsNode, gap: float) -> None:
    """Texto em pé: encostado na borda do produto e sem passar da altura dele."""
    from .layout_memory import FONT, _metrics, _width
    family, size = str(node.style.get("font_family") or FONT), float(node.style.get("font_size") or 0)
    ascent, descent, cap = _metrics(family)
    box = node.transform
    # As letras não ficam no meio da caixa: a sobra da linha vai para o lado quando o texto gira.
    letters = box.x + box.width / 2 + size * (cap - ascent + descent) / 2 * math.sin(math.radians(box.rotation))
    box.x += photo.transform.x - gap - letters
    half, middle = _width(str(node.text or ""), family, 0.0) * size / 2, box.y + box.height / 2
    top, bottom = photo.transform.y + half, photo.transform.y + photo.transform.height - half
    box.y += (min(max(middle, top), bottom) if top <= bottom else (top + bottom) / 2) - middle
