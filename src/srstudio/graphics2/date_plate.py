"""Data da promoção grande o bastante para ler no celular.

A arte original traz a etiqueta da validade desenhada, com letra de 6 a 15 px em uma página de 1080. Aqui a mesma
etiqueta cresce para o lado livre (nunca para cima da palavra "Validade", das ofertas ou da borda) e a data entra na
fonte dos preços. As medidas de cada arte vêm de ``date_plates.json``, gerado por ``tools/build_date_plates.py``.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from typing import Any

from .model import GraphicsNode, GraphicsPage, NodeKind, Transform
from .contrast import ink_on

TALL = 40.0  # altura da etiqueta, em px na página de 1080
LETTER = .60  # quanto da etiqueta a letra ocupa
LOOSE = 24.0  # altura da letra quando a data fica solta, sem etiqueta atrás
SPACING = .035
PLATE = "campaign_date_plate_node"


@lru_cache(maxsize=1)
def _measures() -> dict[str, list[dict[str, Any]]]:
    from .layout_memory import memory_root
    try:
        return json.loads((memory_root() / "date_plates.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def measure_for(key: str, index: int = 0) -> dict[str, Any] | None:
    rows = _measures().get(key) or []
    return rows[index] if index < len(rows) else None


def _plate(page: GraphicsPage, index: int) -> GraphicsNode:
    key = PLATE if index == 0 else f"{PLATE}_{index}"
    node = page.node(str(page.metadata.get(key) or ""))
    if node is None:
        node = GraphicsNode(kind=NodeKind.RECT, name="Etiqueta da validade", locked=True, transform=Transform(width=10, height=10),
                            style={"stroke_width": 0}, metadata={"reference_flyer": True, "campaign_date_plate": True})
        page.add_node(node)
        page.metadata[key] = node.id
    return node


def show_date(page: GraphicsPage, node: GraphicsNode, value: str, *, key: str, cx: float, cy: float, rotation: float = 0.0,
              color: str = "#FFFFFF", index: int = 0) -> bool:
    """Põe a data (e a etiqueta crescida) na página. ``False``: arte sem medida, quem chamou usa o jeito antigo."""
    from .layout_memory import FONT, _place, _width
    found = measure_for(key, index)
    if found is None:
        return False
    from .flyer_colors import chosen, date_ring
    painted = chosen(page, "date")
    if painted:
        found = {**found, "color": painted, **({"ring": date_ring(painted)} if found.get("ring") else {})}
    scale = page.width / 1080.0
    box = found.get("box")
    unit = max(_width(value, FONT, SPACING), 1e-6)
    cap = .86
    if box:
        left, top, wide, tall = box
        height = max(tall, min(TALL, found["room"]))
        size = height * LETTER / cap
        most = max(wide, min(wide * 1.45, _along(cx, cy, rotation, page)))
        size = min(size, (most - 24.0) / unit)
        width = max(wide + 2.0, unit * size + 28.0) if value else wide
        middle, across = left + wide / 2.0, top + height / 2.0
        ink = ink_on(found["color"], color)
    else:  # letra solta: a base fica onde estava e a data cresce para o lado livre
        size = min(max(LOOSE, 1.0), max(found["room"] + 2 * found["foot"], 2 * found["foot"])) / cap
        size = min(size, max(found["width"] * 1.25, 190.0) / unit)
        middle, across = 0.0, found["foot"] - size * cap / 2.0
        ink = ink_on(found["color"], color) if "color" in found else color
        width, height = unit * size + 24.0, size * cap + 14.0
    angle = math.radians(rotation)
    x = cx + middle * math.cos(angle) - across * math.sin(angle)
    y = cy + middle * math.sin(angle) + across * math.cos(angle)
    _place(node, [value], {"font": FONT, "ls": SPACING, "color": ink, "rot": rotation}, cx=x * scale, cy=y * scale, size=size * scale)
    if not box and not painted:
        if (loose := page.node(str(page.metadata.get(PLATE if index == 0 else f"{PLATE}_{index}") or ""))) is not None:
            loose.visible = False
        return True
    plate = _plate(page, index)
    plate.visible, plate.z_index = bool(value or painted and box), node.z_index - 1
    plate.transform.x, plate.transform.y = (x - width / 2.0) * scale, (y - height / 2.0) * scale
    plate.transform.width, plate.transform.height, plate.transform.rotation = width * scale, height * scale, rotation
    plate.style.update({"fill": found["color"], "radius_ratio": .28, "stroke": found.get("ring") or found["color"],
                        "stroke_width": 2.0 * scale if found.get("ring") else 0})
    return True


def _along(cx: float, cy: float, rotation: float, page: GraphicsPage) -> float:
    """Largura que cabe em volta do centro da data sem sair da página."""
    tall = 1080.0 * page.height / page.width
    near = min(cy, tall - cy) if abs(round(rotation / 90.0)) % 2 else min(cx, 1080.0 - cx)
    return 2.0 * (near - 8.0)
