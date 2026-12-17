"""Efeitos de qualquer item da página: sombra, contorno, brilho, volume 3D e relevo.

Ficam em ``node.style["effects"]``, em medidas da página. A tela, o PNG, o PDF e o PSD usam o mesmo desenho:
o item vira uma silhueta, e daqui saem uma figura para pôr embaixo dele e outra para pôr em cima (o relevo).
Só Pillow; quem conhece o Qt é o ``qt_renderer``.
"""
from __future__ import annotations

import math
import re
from collections.abc import Iterable
from typing import Any

ORDER = ("glow", "shadow", "volume", "outline2", "outline", "relief")
# Cada medida: (menor, maior, valor quando se liga)
RANGES: dict[str, dict[str, tuple[float, float, float]]] = {
    "shadow": {"opacity": (0, 1, .45), "distance": (0, 80, 8), "angle": (-360, 360, 60), "blur": (0, 80, 10)},
    "outline": {"width": (0, 60, 4)},
    "outline2": {"width": (0, 60, 5)},
    "glow": {"opacity": (0, 1, .9), "size": (0, 80, 18)},
    "volume": {"depth": (0, 80, 10), "angle": (-360, 360, 60)},
    "relief": {"strength": (0, 1, .6), "size": (.5, 30, 4)},
}
COLORS = {"shadow": "#000000", "outline": "#FFFFFF", "outline2": "#0B4EA2", "glow": "#FFE45C", "volume": "#B00018"}
PRESETS: dict[str, tuple[str, dict[str, dict[str, Any]]]] = {
    "suave": ("Sombra suave", {"shadow": {"opacity": .38, "distance": 6, "blur": 14}}),
    "dura": ("Sombra dura", {"shadow": {"opacity": .85, "distance": 7, "blur": 0, "angle": 45}}),
    "adesivo": ("Adesivo", {"outline": {"width": 7, "color": "#FFFFFF"}, "shadow": {"opacity": .40, "distance": 5, "blur": 9}}),
    "varejo": ("Contorno duplo", {"outline": {"width": 4, "color": "#FFFFFF"}, "outline2": {"width": 5, "color": "#C8102E"}}),
    "volume": ("Volume 3D", {"outline": {"width": 2.5, "color": "#FFFFFF"}, "volume": {"depth": 13, "angle": 60, "color": "#B00018"}}),
    "neon": ("Neon", {"outline": {"width": 1.2, "color": "#FFFFFF"}, "glow": {"size": 22, "opacity": 1, "color": "#19E3FF"}}),
    "brilho": ("Brilho dourado", {"glow": {"size": 20, "opacity": .95, "color": "#FFD64A"}}),
    "relevo": ("Relevo", {"relief": {"strength": .65, "size": 4}, "shadow": {"opacity": .35, "distance": 4, "blur": 7}}),
}


def clean(raw: object) -> dict[str, dict[str, Any]]:
    """Só o que o desenho entende, dentro dos limites. Medida zerada é efeito desligado."""
    made: dict[str, dict[str, Any]] = {}
    for kind, ranges in RANGES.items():
        values = raw.get(kind) if isinstance(raw, dict) else None
        if not isinstance(values, dict):
            continue
        one: dict[str, Any] = {}
        for key, (least, most, usual) in ranges.items():
            try:
                value = float(values.get(key, usual))
            except (TypeError, ValueError):
                value = usual
            one[key] = round(min(most, max(least, value if math.isfinite(value) else usual)), 3)
        if kind in COLORS:
            color = str(values.get("color") or "")
            one["color"] = color.upper() if re.fullmatch(r"#[0-9a-fA-F]{6}", color) else COLORS[kind]
        main = {"shadow": "opacity", "outline": "width", "outline2": "width", "glow": "opacity", "volume": "depth", "relief": "strength"}[kind]
        if one[main] > 0 and one.get("size", 1) > 0:
            made[kind] = one
    return made


def merge(old: object, patch: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Junta o que a pessoa mudou. ``None`` ou ``False`` desliga o efeito; ``True`` liga com as medidas de sempre."""
    made: dict[str, Any] = {kind: dict(values) for kind, values in clean(old).items()}
    for kind, values in patch.items():
        if kind not in RANGES:
            raise ValueError("Efeito desconhecido.")
        if values is None or values is False:
            made.pop(kind, None)
        else:
            made[kind] = {**made.get(kind, {}), **(values if isinstance(values, dict) else {})}
    return clean(made)


LENGTHS = ("distance", "blur", "width", "size", "depth")


def resized(effects: dict[str, Any], ratio: float) -> dict[str, Any]:
    """O mesmo efeito para um item de outro tamanho: os centavos não podem ter o contorno dos reais."""
    return {kind: {key: round(value * ratio, 3) if key in LENGTHS else value for key, value in values.items()} if isinstance(values, dict) else values for kind, values in effects.items()}


def margins(effects: dict[str, dict[str, Any]]) -> tuple[float, float, float, float]:
    """Quanto o efeito passa da caixa do item: esquerda, cima, direita, baixo."""
    ring = sum(effects[key]["width"] for key in ("outline", "outline2") if key in effects)
    left = top = right = bottom = ring
    if "volume" in effects:
        dx, dy = _way(effects["volume"]["angle"], effects["volume"]["depth"])
        left, top, right, bottom = left + max(0, -dx), top + max(0, -dy), right + max(0, dx), bottom + max(0, dy)
    solid = (left, top, right, bottom)
    if "shadow" in effects:
        shadow = effects["shadow"]
        # A sombra pode girar com o item: conta a distância para todos os lados.
        reach = shadow["distance"] + shadow["blur"] * 1.6
        left, top, right, bottom = (max(side, base + reach) for side, base in zip((left, top, right, bottom), solid, strict=True))
    if "glow" in effects:
        reach = effects["glow"]["size"] * 1.7
        left, top, right, bottom = (max(side, base + reach) for side, base in zip((left, top, right, bottom), solid, strict=True))
    return tuple(math.ceil(side + 2) for side in (left, top, right, bottom))


def _way(angle: float, distance: float) -> tuple[float, float]:
    return math.cos(math.radians(angle)) * distance, math.sin(math.radians(angle)) * distance


# --------------------------------------------------------------------------
# Silhuetas
# --------------------------------------------------------------------------
def _moved(mask, dx: float, dy: float):
    from PIL import ImageChops
    x, y = round(dx), round(dy)
    if not x and not y:
        return mask
    made = ImageChops.offset(mask, x, y)
    w, h = mask.size  # o que deu a volta pela borda não existe
    if x:
        made.paste(0, (0, 0, x, h) if x > 0 else (w + x, 0, w, h))
    if y:
        made.paste(0, (0, 0, w, y) if y > 0 else (0, h + y, w, h))
    return made


def swollen(mask, radius: float):
    """A silhueta aumentada por igual, com os cantos redondos."""
    from PIL import ImageChops
    done = 0.0
    while done < radius - .25:
        step = min(max(1.0, done), radius - done)
        count = 8 if step < 3 else 16
        ring = mask
        for number in range(count):
            angle = math.tau * number / count
            ring = ImageChops.lighter(ring, _moved(mask, math.cos(angle) * step, math.sin(angle) * step))
        mask, done = ring, done + step
    return mask


def _dragged(mask, dx: float, dy: float):
    """O rastro da silhueta ao andar de um ponto a outro, sem buracos."""
    from PIL import ImageChops
    length, done = math.hypot(dx, dy), 0.0
    while done < length - .25:
        step = min(max(1.0, done), length - done)
        mask = ImageChops.lighter(mask, _moved(mask, dx * step / length, dy * step / length))
        done += step
    return mask


def soft(mask, radius: float):
    """Desfoque; os grandes são feitos em tamanho menor, que dá no mesmo e é muito mais rápido."""
    from PIL import Image, ImageFilter
    if radius < .3:
        return mask
    k = max(1, min(8, int(radius / 4)))
    if k == 1:
        return mask.filter(ImageFilter.GaussianBlur(radius))
    small = mask.resize((max(1, -(-mask.width // k)), max(1, -(-mask.height // k))), Image.Resampling.BOX, (0, 0, mask.width, mask.height))
    return small.filter(ImageFilter.GaussianBlur(radius / k)).resize(mask.size, Image.Resampling.BICUBIC)


def _rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))


def _paint(board, color: Iterable[int], mask):
    """Pinta por cima, com transparência de verdade (sem escurecer a borda)."""
    from PIL import Image
    layer = Image.new("RGBA", board.size, (*color, 0))
    layer.putalpha(mask)
    return Image.alpha_composite(board, layer)


def under_and_over(mask, effects: dict[str, dict[str, Any]], scale: float = 1.0, rotation: float = 0.0):
    """``mask`` é a silhueta do item já com as margens. Devolve a figura de baixo e a de cima (ou ``None``)."""
    from PIL import Image, ImageChops
    body = mask
    steps: list[tuple[Any, Any]] = []
    for key in ("outline", "outline2"):
        if key in effects:
            bigger = swollen(body, effects[key]["width"] * scale)
            steps.insert(0, (_rgb(effects[key]["color"]), bigger))
            body = bigger
    if "volume" in effects:
        volume, color = effects["volume"], _rgb(effects["volume"]["color"])
        dx, dy = _way(volume["angle"] - rotation, volume["depth"] * scale)
        slices = max(2, min(8, round(volume["depth"] * scale / 3)))
        sides = []
        for number in range(slices, 0, -1):  # do fundo, mais escuro, para a frente
            share = number / slices
            sides.append((tuple(round(c * (1 - .45 * share)) for c in color), _dragged(body, dx * share, dy * share)))
        steps = sides + steps
        body = sides[0][1]
    board = Image.new("RGBA", mask.size)
    if "glow" in effects:
        glow = effects["glow"]
        size = glow["size"] * scale
        halo = soft(swollen(body, size * .30), size * .55).point([min(255, round(v * 1.25 * glow["opacity"])) for v in range(256)])
        board = _paint(board, _rgb(glow["color"]), halo)
    if "shadow" in effects:
        shadow = effects["shadow"]
        dx, dy = _way(shadow["angle"] - rotation, shadow["distance"] * scale)
        board = _paint(board, _rgb(shadow["color"]), soft(_moved(body, dx, dy), shadow["blur"] * scale * .55).point([round(v * shadow["opacity"]) for v in range(256)]))
    for color, shape in steps:
        board = _paint(board, color, shape)
    if "relief" not in effects:
        return board, None
    relief = effects["relief"]
    size = max(.6, relief["size"] * scale)
    height = soft(mask, size * .6)
    dx, dy = _way(-120 - rotation, size * .5)  # a luz vem de cima, um pouco da esquerda
    lit, dark = _moved(height, dx, dy), _moved(height, -dx, -dy)
    gain = [min(255, round(v * 2.2 * relief["strength"])) for v in range(256)]
    over = Image.new("RGBA", mask.size)
    over = _paint(over, (0, 0, 0), ImageChops.multiply(ImageChops.subtract(dark, lit).point(gain), mask))
    return board, _paint(over, (255, 255, 255), ImageChops.multiply(ImageChops.subtract(lit, dark).point(gain), mask))


__all__ = ["COLORS", "ORDER", "PRESETS", "RANGES", "clean", "margins", "merge", "resized", "soft", "swollen", "under_and_over"]
