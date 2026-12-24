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


def readable(document, page, node: GraphicsNode) -> None:
    """Texto novo em cima de arte escura nasce branco: preto no vinho ninguém enxerga."""
    x, y = node.transform.x + node.transform.width / 2, node.transform.y + node.transform.height / 2
    for under in sorted((item for item in page.nodes.values() if item.visible and item.id != node.id and item.z_index <= node.z_index), key=lambda item: -item.z_index):
        place = under.transform
        if not (place.x <= x <= place.x + place.width and place.y <= y <= place.y + place.height):
            continue
        shade = None
        if under.kind is NodeKind.RECT:
            shade = _shade_of_color(str(under.style.get("fill") or ""))
        elif under.kind in {NodeKind.IMAGE, NodeKind.BACKGROUND} and under.asset_id in document.assets:
            half_x, half_y = node.transform.width / 2, node.transform.height / 2
            shade = _shade_of_image(document.assets[under.asset_id].source, [(x - half_x - place.x) / place.width, (y - half_y - place.y) / place.height,
                                                                             (x + half_x - place.x) / place.width, (y + half_y - place.y) / place.height])
        if shade is not None:
            if shade < 118:
                node.style["color"] = "#FFFFFF"
            return


def _shade_of_color(color: str) -> float | None:
    digits = color.lstrip("#")
    if len(digits) == 8 and digits[:2].lower() == "ff":
        digits = digits[2:]
    try:
        red, green, blue = (int(digits[at:at + 2], 16) for at in (0, 2, 4)) if len(digits) == 6 else (None, None, None)
    except ValueError:
        return None
    return None if red is None else red * .299 + green * .587 + blue * .114


def _shade_of_image(source: str, part: list[float]) -> float | None:
    """Claridade média do pedaço; ``None`` quando ali a imagem é transparente ou não abre."""
    from PIL import Image, ImageStat
    try:
        with Image.open(source) as picture:
            picture.draft("RGB", (600, 600))
            wide, tall = picture.size
            box = [max(0, min(size - 1, int(share * size))) for share, size in zip(part, (wide, tall, wide, tall), strict=True)]
            piece = picture.convert("RGBA").crop((box[0], box[1], max(box[0] + 1, box[2]), max(box[1] + 1, box[3])))
    except (OSError, ValueError, SyntaxError):
        return None
    solid = piece.getchannel("A").point(lambda value: 255 if value > 128 else 0)
    if ImageStat.Stat(solid).mean[0] < 128:
        return None
    return ImageStat.Stat(piece.convert("L"), solid).mean[0]


__all__ = ["born", "grow", "readable", "scaled"]
