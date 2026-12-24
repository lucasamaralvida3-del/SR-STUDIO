"""O texto solto cresce com o que a pessoa escreve. A caixa tinha tamanho fixo, e a frase maior saía cortada na página e no papel."""
from __future__ import annotations

import math
from typing import Any

from .model import GraphicsNode, NodeKind

KEY = "free_text"  # {"least": [largura, altura] de quando nasceu, "own": largura que o programa deu por último}


def born(node: GraphicsNode) -> None:
    node.metadata[KEY] = {"least": [node.transform.width, node.transform.height], "own": node.transform.width}


def scaled(node: GraphicsNode, factor: float) -> None:
    kept = node.metadata.get(KEY)
    if isinstance(kept, dict):
        node.metadata[KEY] = {key: [part * factor for part in value] if isinstance(value, list) else value * factor for key, value in kept.items()}


def _letter(style: dict[str, Any]) -> float:
    size = max(1.0, float(style.get("font_size") or 20))
    return size * 96 / 72 if str(style.get("font_size_unit") or "pt").lower() in {"pt", "point", "points"} else size


def _widths(lines: list[str], style: dict[str, Any]) -> list[float]:
    """Largura de cada linha na letra do texto; sem o Qt aberto, uma conta com folga."""
    size, extra = _letter(style), float(style.get("letter_spacing") or 0)
    try:
        from PySide6.QtGui import QFont, QFontMetricsF, QGuiApplication
        if QGuiApplication.instance() is not None:
            font = QFont(str(style.get("font_family") or "Segoe UI"))
            font.setPixelSize(max(1, round(size)))
            font.setBold(int(float(style.get("font_weight") or 400)) >= 600)
            font.setItalic(bool(style.get("italic")))
            metrics = QFontMetricsF(font)
            return [metrics.horizontalAdvance(line) + extra * len(line) for line in lines]
    except (ImportError, TypeError, ValueError):
        pass
    return [len(line) * (size * .66 + extra) for line in lines]


def grow(page, node: GraphicsNode) -> None:
    """Chame dentro da ação que mudou a frase ou a letra. Caixa que a pessoa esticou mantém a largura e só ganha altura."""
    kept = node.metadata.get(KEY)
    if node.kind is not NodeKind.TEXT or not isinstance(kept, dict) or node.style.get("single_line") or node.style.get("fit_inside_box"):
        return
    place, size = node.transform, _letter(node.style)
    lines = str(node.text or "").split("\n")
    widths = _widths(lines, node.style)
    spare, least = size * .35, kept.get("least") or [place.width, place.height]
    if abs(place.width - float(kept.get("own") or 0)) < .5:
        width = min(max(float(least[0]), max(widths) + spare), max(float(least[0]), page.width * .94))
        align = str(node.style.get("align") or "left")
        place.x -= (width - place.width) * (.5 if align == "center" else 1.0 if align == "right" else 0.0)
        place.width = width
        place.x = max(0.0, min(place.x, page.width - width)) if width <= page.width else place.x
        kept = {**kept, "own": width}
    room = max(1.0, place.width - spare * .3)
    rows = sum(max(1, math.ceil(width / room * (1.08 if width > room else 1.0))) for width in widths)  # a quebra é por palavra: sobra um pouco em cada linha
    height = max(float(least[1]) if rows == 1 else 0.0, rows * size * 1.36 + size * .1)
    if height > place.height or abs(place.height - float(kept.get("tall") or least[1])) < .5:
        place.height = height
        kept = {**kept, "tall": height}
    node.metadata[KEY] = kept


__all__ = ["born", "grow", "scaled"]
