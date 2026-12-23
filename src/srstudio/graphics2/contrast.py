"""Contas de cor que valem para o encarte, para a TV e para os testes."""
from __future__ import annotations

from functools import lru_cache

READABLE = 4.5  # contraste mínimo da WCAG para texto
LEAST = 3.0  # e para letra grande, como preço e data


def rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


def mix(a: str, b: str, share: float) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(round(x * (1 - share) + y * share) for x, y in zip(rgb(a), rgb(b), strict=True)))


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


@lru_cache(maxsize=512)
def ink_on(ground: str, wanted: str) -> str:
    """A cor da arte quando dá para ler (escurecida, se faltar pouco); em etiqueta clara, um tom escuro dela mesma."""
    if contrast("#FFFFFF", ground) >= LEAST:
        return wanted if contrast(wanted, ground) >= LEAST else "#FFFFFF"
    return readable(wanted, ground) if contrast(wanted, "#FFFFFF") > 1.3 else readable(ground, ground, 6.0)
