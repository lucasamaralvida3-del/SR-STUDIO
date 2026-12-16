"""Plaquinha "NA PROMOÇÃO" dos encartes com dois preços.

O preço grande é o do Clube SR; o da promoção vem numa plaqueta menor, da mesma
cor, colada na principal. Medidas tiradas dos PPTX originais (plaqueta de 79x48).
"""
from __future__ import annotations

from .model import GraphicsPage, Rect, SmartSlot

WIDTH, HEIGHT = 79.0, 48.0
_TEXTS = {  # centro x, centro óptico y, tamanho, largura máxima
    "label": (38.5, 11.6, 9.8, 66.0),
    "currency": (14.6, 33.4, 12.3, 13.5),
    "integer": (35.0, 33.0, 29.3, 28.0),
    "cents": (57.4, 26.2, 12.9, 17.0),
    "unit": (57.4, 38.8, 7.4, 17.0),
}
_NAMES = {"label": "Na promoção", "currency": "Promoção · R$", "integer": "Promoção · reais",
          "cents": "Promoção · centavos", "unit": "Promoção · unidade"}


def _nodes(page: GraphicsPage, slot: SmartSlot, *, create: bool) -> dict:
    """Nós da plaquinha; encartes antigos ganham os seus quando precisam."""
    from . import reference_flyers as ref
    extra = dict(slot.metadata.get("reference_extra") or {})
    keys = ("plate", *_TEXTS)
    found = {key: page.node(str(extra.get(f"second_{key}") or "")) for key in keys}
    root = str(slot.metadata.get("root_node_id") or "")
    if create and page.node(root) is not None:
        for key in keys:
            if found[key] is not None:
                continue
            if key == "plate":
                node = ref._rect_node(page, root, "Plaqueta da promoção", Rect(0, 0, 10, 10), "#000000", 4, 39)
            else:
                node = ref._text_node(page, root, _NAMES[key], "", None, 73, ref.WHITE)
            found[key] = node
            extra[f"second_{key}"] = node.id
        slot.metadata["reference_extra"] = extra
        slot.metadata["decorative_nodes"] = list(dict.fromkeys(
            [*(slot.metadata.get("decorative_nodes") or []), found["plate"].id]))
    return {key: node for key, node in found.items() if node is not None}


def hide_second_price(page: GraphicsPage, slot: SmartSlot) -> None:
    for node in _nodes(page, slot, create=False).values():
        node.visible = False
    slot.metadata.pop("second_price_rect", None)


def show_second_price(page: GraphicsPage, slot: SmartSlot, value: str, *, x: float, y: float, width: float,
                      z_index: int) -> Rect:
    """Desenha "NA PROMOÇÃO R$ 8,87 CADA" com o canto superior esquerdo em (x, y)."""
    from . import reference_flyers as ref
    nodes = _nodes(page, slot, create=True)
    k = width / WIDTH
    rect = Rect(x, y, width, HEIGHT * k)
    plate = nodes["plate"]
    plate.visible, plate.z_index = True, z_index
    plate.transform.x, plate.transform.y = rect.x, rect.y
    plate.transform.width, plate.transform.height = rect.width, rect.height
    plate.style.update({"fill": str(slot.metadata.get("color_hex") or "#000000"), "radius_ratio": .46})
    whole, _comma, cents = value.partition(",")
    unit = str((slot.metadata.get("product_snapshot") or {}).get("unit") or "UN").strip().upper().lstrip("/")
    texts = {"label": "NA PROMOÇÃO", "currency": "R$", "integer": whole, "cents": f",{cents}" if cents else "",
             "unit": "CADA" if unit in {"", "UN", "UND", "UNID", "UNIDADE"} else unit}
    for key, (cx, cy, size, room) in _TEXTS.items():
        px = min(size, room / max(ref.text_width_em(texts[key]), 1e-6)) if texts[key] else size
        ref._set_text(nodes[key], texts[key], cx=x + cx * k, cap_center=y + cy * k, size=px * k, color=ref.WHITE)
        nodes[key].visible = bool(texts[key])
        nodes[key].z_index = max(73, z_index + 1)
    root = page.node(str(slot.metadata["root_node_id"])).rect.normalized()
    slot.metadata["second_price_rect"] = ref._rel(rect, root)
    return rect


def place_second_price(page: GraphicsPage, slot: SmartSlot, value: str, *, size: float, price: Rect) -> Rect:
    """Modelos antigos sem lugar para o segundo preço: usa o lado livre mais próximo do principal."""
    from .layout_memory import _spec_rect
    from .photo_clearance import text_ink
    from .reference_flyers import _abs
    width = max(.95 * size, min(1.67 * size, 84.0))
    height = width * HEIGHT / WIDTH
    texts, photos = [], []
    for other in page.slots.values():
        root = page.node(str(other.metadata.get("root_node_id") or ""))
        geometry = dict(other.metadata.get("reference_geometry") or {})
        if root is None or not geometry.get("spec"):
            continue
        # Medidas do modelo: valem também para a vizinha que ainda não recebeu o produto.
        area, (ox, oy, ow, oh) = root.rect.normalized(), geometry["root"]
        sx, sy = area.width / max(ow, 1e-6), area.height / max(oh, 1e-6)
        for key in ("name", "integer", "cents", "currency", "unit", "club"):
            if key in geometry["spec"]:
                box = _spec_rect(geometry["spec"][key])
                texts.append(Rect(area.x + (box.x - ox) * sx, area.y + (box.y - oy) * sy, box.width * sx, box.height * sy))
        pill = page.node(str((other.metadata.get("reference_extra") or {}).get("pill") or ""))
        if pill is not None and pill.visible:
            texts.append(pill.rect)
        image = page.node(str(other.node_by_role.get("image") or ""))
        if other.id != slot.id:
            if image is not None and image.visible:
                photos.append(image.rect)
            if other.metadata.get("second_price_rect"):
                texts.append(_abs(other.metadata["second_price_rect"], area))
    texts += [text_ink(node) for node in page.nodes.values()
              if node.metadata.get("layout_memory_text") and str(node.text or "").strip()]
    right, low = price.right - width * .95, price.y - height * .9
    spots = [(right, low), (price.right - width * .12, low + height * .4), (price.x - width * .86, price.bottom - height),
             (price.right - width * .12, price.bottom - height), (price.x - width * .05, low),
             (right, price.bottom - height * .12), (price.x, price.bottom - height * .12),
             (price.x + price.width / 2 - width / 2, price.y - height * 1.02),
             (price.x + price.width / 2 - width / 2, price.bottom + height * .4)]

    def shared(a: Rect, b: Rect) -> float:
        return max(0.0, min(a.right, b.right) - max(a.x, b.x)) * max(0.0, min(a.bottom, b.bottom) - max(a.y, b.y))

    def cost(spot: tuple[float, float]) -> float:
        box = Rect(spot[0], spot[1], width, height)
        outside = width * height - shared(box, Rect(4, 4, page.width - 8, page.height - 8))
        return sum(shared(box, text) for text in texts) * 4 + sum(shared(box, photo) for photo in photos) + outside * 10

    x, y = min(spots, key=lambda spot: round(cost(spot) / (width * height), 2))
    return show_second_price(page, slot, value, x=x, y=y, width=width, z_index=2490)
