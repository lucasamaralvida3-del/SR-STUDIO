"""Validade da oferta no painel da TV, sempre com a mesma força de leitura.

A data do encarte é pequena e usa a cor da arte; de longe ela some. Aqui ela vai numa placa de duas
cores, escura e amarela, com borda branca: o contraste está dentro da placa e não depende do fundo.
"""
from __future__ import annotations

import re
from datetime import date
from functools import lru_cache

from .tv_motion import _round_mask, font, mix, rgb

DARK, LIGHT, EDGE = "#15110D", "#FFD23F", "#FFFFFF"
LABEL = "OFERTA VÁLIDA"
DAYS = ("SEGUNDA", "TERÇA", "QUARTA", "QUINTA", "SEXTA", "SÁBADO", "DOMINGO")
READABLE = 4.5  # contraste mínimo da WCAG para texto


def _shine(color: str) -> float:
    parts = [value / 255 for value in rgb(color)]
    r, g, b = (value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4 for value in parts)
    return .2126 * r + .7152 * g + .0722 * b


def contrast(one: str, two: str) -> float:
    """De 1 (iguais) a 21 (preto no branco)."""
    a, b = sorted((_shine(one), _shine(two)), reverse=True)
    return (a + .05) / (b + .05)


@lru_cache(maxsize=256)
def readable(ink: str, ground: str, least: float = READABLE) -> str:
    """A mesma cor, escurecida ou clareada só até dar para ler em cima de ``ground``."""
    away = "#000000" if _shine(ground) > .18 else "#FFFFFF"
    for step in range(21):
        shade = mix(ink, away, step / 20)
        if contrast(shade, ground) >= least:
            return shade
    return away


def when(text: str) -> str:
    """"23/12/2026" vira "QUARTA, 23/12/2026"; período e texto livre ficam como a pessoa escreveu."""
    text = " ".join(str(text or "").upper().split())
    found = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", text)
    if found:
        try:
            day = date(int(found[3]), int(found[2]), int(found[1]))
        except ValueError:
            return text
        return f"{DAYS[day.weekday()]}, {day:%d/%m/%Y}"
    return f"DE {text}" if re.match(r"\d{1,2}(/\d{1,2})?(/\d{4})? (A|ATÉ) \d", text) else text


def seal(until: str, height: float, *, width: float = 0.0, widest: float = 0.0, label: str = LABEL):
    """A placa, em pixels. ``width`` estica até a medida; ``widest`` só limita. ``None`` sem data."""
    from PIL import Image, ImageDraw
    words = when(until)
    if not words or height < 8:
        return None
    limit = width or widest
    face, small = round(height * .62), round(height * .46)
    pad, line = height * .34, max(1.0, height * .055)

    def sizes() -> tuple[float, float]:
        return font("SRAnton-Regular.ttf", max(1, small)).getlength(label), font("SRAnton-Regular.ttf", max(1, face)).getlength(words)
    left, right = sizes()
    total = left + right + 4 * pad + 2 * line
    if limit and total > limit:
        shrink = (limit - 4 * pad - 2 * line) / (left + right)
        face, small = max(1, int(face * shrink)), max(1, int(small * shrink))
        left, right = sizes()
        total = left + right + 4 * pad + 2 * line
    wide = round(width or total)
    split = round(line + left + 2 * pad + (wide - total) * .32)
    tall, corner = round(height), round(height * .20)
    image = Image.new("RGBA", (wide, tall), EDGE)
    image.putalpha(_round_mask(wide, tall, corner, corner))
    inner = Image.new("RGBA", (max(1, wide - 2 * round(line)), max(1, tall - 2 * round(line))), LIGHT)
    ImageDraw.Draw(inner).rectangle((0, 0, split - round(line), inner.height), fill=DARK)
    curve = max(1, corner - round(line))
    inner.putalpha(_round_mask(inner.width, inner.height, curve, curve))
    image.alpha_composite(inner, (round(line), round(line)))
    pen = ImageDraw.Draw(image)
    # Pelo corpo das maiúsculas: Ç e Á não empurram a linha para fora do centro.
    for text, size, x, ink in ((label, small, (line + split) / 2, LIGHT), (words, face, (split + wide - line) / 2, DARK)):
        letters = font("SRAnton-Regular.ttf", size)
        cap = letters.getbbox("H", anchor="ls")
        pen.text((x, tall / 2 - (cap[1] + cap[3]) / 2), text, font=letters, fill=ink, anchor="ms")
    return image


__all__ = ["contrast", "readable", "seal", "when"]
