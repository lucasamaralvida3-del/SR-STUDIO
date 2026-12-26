"""Sabores do produto: título e lista embaixo do preço, só no banner individual que tem esse espaço (``flavors`` no layout)."""
from __future__ import annotations

import math
import re
from typing import Any

from .model import GraphicsNode, GraphicsPage, NodeKind, Rect, SmartSlot, Transform

MOST = 12  # mais do que isso não cabe em letra que dê para ler
SMALLEST = 15.0
BULLET = "•  "
_NODES = "flavor_nodes"


def flavor_list(value: Any) -> list[str]:
    """``Chocolate, Morango`` ou uma lista; sem repetir, em maiúsculas."""
    parts = value if isinstance(value, (list, tuple)) else re.split(r"[,;/\n|]+|\s+[eE]\s+(?=\S+\s*$)", str(value or ""))
    found: dict[str, None] = {}
    for part in parts:
        if name := " ".join(str(part).upper().split()).strip(" .•-"):
            found.setdefault(name[:40])
    return list(found)[:MOST]


def has_place(slot: SmartSlot) -> bool:
    return bool(slot.metadata.get(_NODES))


def add_nodes(page: GraphicsPage, slot: SmartSlot, spec: dict[str, Any], parent: str) -> None:
    """Cria as peças, escondidas até alguém escrever os sabores."""
    child = {"manual_item_slot_child": True, "reference_flyer": True, "layout_memory": True}
    made = {}
    for key, label, kind, z in (("title", "Sabores · título", NodeKind.TEXT, 0), ("line", "Sabores · linha", NodeKind.RECT, 0),
                                ("first", "Sabores", NodeKind.TEXT, 1), ("second", "Sabores · 2ª coluna", NodeKind.TEXT, 1)):
        node = GraphicsNode(kind=kind, name=label, z_index=1000 + int(spec["z"]) + z, visible=False, locked=True, metadata=dict(child),
                            transform=Transform(x=0, y=0, width=10, height=10),
                            style={"fill": spec["color"], "stroke_width": 0} if kind is NodeKind.RECT else {})
        page.add_node(node, parent_id=parent)
        made[key] = node.id
    slot.metadata[_NODES] = made


def _columns(names: list[str], spec: dict[str, Any], width_of) -> tuple[list[list[str]], float, float]:
    """(colunas, corpo da letra, passo entre as linhas): a divisão que deixa a letra maior."""
    _x, _y, wide, tall = spec["box"]
    best: tuple[float, list[list[str]]] = (0.0, [names])
    for count in (1, 2):
        if count > len(names):
            break
        rows = math.ceil(len(names) / count)
        groups = [names[at:at + rows] for at in range(0, len(names), rows)]
        room = wide / count - (10 if count > 1 else 0)
        size = min(float(spec["px"]), room / max(width_of(BULLET + name) for name in names), tall / (.9 + 1.18 * (rows - 1)))
        if size > best[0] * 1.02:
            best = (size, groups)
    return best[1], best[0], best[0] * 1.18


def layout_flavors(page: GraphicsPage, slot: SmartSlot, spec: dict[str, Any], root: Rect, origin: tuple[float, float], scale: tuple[float, float],
                   *, below: float = 0.0) -> None:
    """Escreve os sabores do produto; sem nenhum, o bloco inteiro some. ``below``: onde acaba o selo do clube, que empurra o bloco."""
    from .layout_memory import _metrics, _place, _width
    nodes = {key: page.node(node_id) for key, node_id in (slot.metadata.get(_NODES) or {}).items()}
    if any(nodes.get(key) is None for key in ("title", "line", "first", "second")):
        return
    names = flavor_list((slot.metadata.get("product_snapshot") or {}).get("flavors"))
    for node in nodes.values():
        node.visible = bool(names)
    if not names:
        return
    (ox, oy), (sx, sy) = origin, scale
    k, family = min(sx, sy), str(spec["font"])

    def at(x: float, y: float) -> tuple[float, float]:
        return root.x + (x - ox) * sx, root.y + (y - oy) * sy
    title = spec["title"]
    if below:
        top = at(0, title["cy"] - title["px"] * .5)[1]
        push = max(0.0, below + 8 * k - top) / sy
        oy -= push
        spec = {**spec, "box": [*spec["box"][:3], spec["box"][3] - push]}
    cx, cy = at(title["cx"], title["cy"])
    _place(nodes["title"], [title["text"]], title, cx=cx, cy=cy, size=title["px"] * k)
    x, y, wide, tall = spec["line"]
    left, top = at(x, y)
    nodes["line"].transform = Transform(x=left, y=top, width=wide * k, height=tall * k)
    groups, size, step = _columns(names, spec, lambda text: _width(text, family, 0.0))
    size, step = max(size, SMALLEST), max(step, SMALLEST * 1.12)
    ascent, descent, cap = _metrics(family)
    box = spec["box"]
    column = max(_width(BULLET + name, family, 0.0) for name in groups[0]) * size + 26
    for key, start, group in (("first", box[0], groups[0]), ("second", box[0] + max(column, box[2] / 2), groups[1] if len(groups) > 1 else [])):
        node = nodes[key]
        node.visible = bool(group)
        if not group:
            continue
        left, top = at(start, box[1])
        node.text = "\n".join(BULLET + name for name in group)
        width = max(_width(BULLET + name, family, 0.0) for name in group) * size
        node.transform = Transform(x=left, y=top + (cap - ascent) * size * k, width=(width + 8) * k, height=((ascent + descent) * size + step * (len(group) - 1)) * k)
        node.style.update({"font_family": family, "font_size": size * k, "font_size_unit": "px", "font_weight": 400, "letter_spacing": 0.0, "align": "left", "v_align": "center",
                           "nowrap": True, "fit_inside_box": False, "color": str(spec["color"])})
        if len(group) > 1:
            node.style["line_spacing_px"] = step * k
        else:
            node.style.pop("line_spacing_px", None)


__all__ = ["MOST", "add_nodes", "flavor_list", "has_place", "layout_flavors"]
