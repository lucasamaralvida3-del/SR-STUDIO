#!/usr/bin/env python3
"""Desenha o ícone da aba Verduras (uma folha), no mesmo traço dos outros ícones do programa."""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

SIZE, ZOOM = 96, 8


def build() -> Image.Image:
    big = SIZE * ZOOM
    image = Image.new("L", (big, big), 0)
    draw = ImageDraw.Draw(image)
    tip, base = (82, 14), (26, 70)  # a folha vai do canto de cima à direita até o talo
    length = math.dist(tip, base)
    along = ((tip[0] - base[0]) / length, (tip[1] - base[1]) / length)
    side = (-along[1], along[0])

    def edge(sign: int) -> list[tuple[float, float]]:
        points = []
        for step in range(81):
            t = step / 80
            wide = 25 * math.sin(math.pi * t ** .8) ** .8 if 0 < t < 1 else 0
            points.append(((base[0] + along[0] * length * t + side[0] * wide * sign) * ZOOM, (base[1] + along[1] * length * t + side[1] * wide * sign) * ZOOM))
        return points

    outline = [*edge(1), *reversed(edge(-1))]
    draw.polygon(outline, fill=82)

    def stroke(points, width: float) -> None:
        points = [(x, y) for x, y in points]
        draw.line(points, fill=255, width=round(width * ZOOM), joint="curve")
        for x, y in points:
            draw.ellipse((x - width * ZOOM / 2, y - width * ZOOM / 2, x + width * ZOOM / 2, y + width * ZOOM / 2), fill=255)

    stroke([*outline, outline[0]], 6.5)
    stroke([(13 * ZOOM, 83 * ZOOM), (60 * ZOOM, 36 * ZOOM)], 6.5)
    stroke([(44 * ZOOM, 52 * ZOOM), (44 * ZOOM, 38 * ZOOM)], 5)
    stroke([(44 * ZOOM, 52 * ZOOM), (59 * ZOOM, 52 * ZOOM)], 5)
    return image.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    build().save(Path(__file__).resolve().parents[1] / "src/srstudio/assets/brand/icones/verduras.png")
