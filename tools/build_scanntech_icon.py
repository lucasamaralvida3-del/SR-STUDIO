#!/usr/bin/env python3
"""Desenha o ícone da aba Scanntech (um código de barras com o certo), no mesmo traço dos outros ícones do programa."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

SIZE, ZOOM = 96, 8


def build() -> Image.Image:
    image = Image.new("L", (SIZE * ZOOM, SIZE * ZOOM), 0)
    draw = ImageDraw.Draw(image)

    def stroke(points, width: float, fill: int = 255) -> None:
        points = [(x * ZOOM, y * ZOOM) for x, y in points]
        draw.line(points, fill=fill, width=round(width * ZOOM), joint="curve")
        for x, y in points:
            draw.ellipse((x - width * ZOOM / 2, y - width * ZOOM / 2, x + width * ZOOM / 2, y + width * ZOOM / 2), fill=fill)

    for x, width in ((16, 7), (29, 4), (40, 7), (53, 4), (64, 7), (78, 5)):
        stroke([(x, 18), (x, 72)], width)
    draw.ellipse((46 * ZOOM, 46 * ZOOM, 94 * ZOOM, 94 * ZOOM), fill=0)  # abre espaço para o certo
    draw.ellipse((51 * ZOOM, 51 * ZOOM, 89 * ZOOM, 89 * ZOOM), fill=255)
    stroke([(61, 71), (68, 78), (80, 63)], 6, fill=0)
    return image.resize((SIZE, SIZE), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    build().save(Path(__file__).resolve().parents[1] / "src/srstudio/assets/brand/icones/scanntech.png")
