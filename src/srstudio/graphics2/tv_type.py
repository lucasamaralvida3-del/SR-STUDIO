"""Letras do painel da TV: nome, preço e frases desenhados direto, no tamanho do vídeo."""
from __future__ import annotations

import math

from .model import GraphicsPage
from .tv_motion import font


def line_of(text: str, size: float, color: str, family: str = "SRAnton-Regular.ttf"):
    """Uma linha de texto, recortada na tinta."""
    from PIL import Image, ImageDraw
    face = font(family, round(size))
    box = face.getbbox(text)
    image = Image.new("RGBA", (max(1, box[2] - box[0] + 4), max(1, box[3] - box[1] + 4)), clear(color))
    ImageDraw.Draw(image).text((2 - box[0], 2 - box[1]), text, font=face, fill=color)
    return image


def clear(color: str) -> tuple[int, int, int, int]:
    return (*(int(color[i:i + 2], 16) for i in (1, 3, 5)), 0)


def text_block(text: str, width: float, height: float, color: str, *, biggest: float = 330, lines: int = 3, align: str = "center"):
    """Texto na maior letra que couber. Medidas e resultado na mesma unidade."""
    from PIL import Image, ImageDraw

    from .layout_memory import _fit, _metrics, _width
    from .reference_flyers import FONT
    rows, size = _fit(text, {"font": FONT, "ls": 0.0, "px": biggest}, width, height, max_lines=lines)
    step, cap = size * 1.12, _metrics(FONT)[2] * size
    wide = width if align == "center" else max(_width(row, FONT, 0.0) for row in rows) * size + 4
    image = Image.new("RGBA", (max(1, math.ceil(wide * 1.02)), max(1, math.ceil(cap * 1.5 + step * (len(rows) - 1)))), clear(color))
    face = font("SRAnton-Regular.ttf", round(size))
    pen = ImageDraw.Draw(image)
    for number, row in enumerate(rows):
        pen.text((image.width / 2 if align == "center" else 2, cap * 1.22 + step * number), row, font=face, fill=color, anchor="ms" if align == "center" else "ls")
    return image


def price_block(texts: dict[str, str], width: float, height: float, color: str):
    """Preço junto e do maior tamanho que cabe: R$ pequeno, reais enormes, centavos em cima da unidade."""
    from PIL import Image, ImageDraw

    from .layout_memory import _width
    from .reference_flyers import CAP, FONT
    share = {"currency": .34, "integer": 1.0, "cents": .50, "unit": .32}
    wide = {key: _width(texts[key], FONT, 0.0) * part for key, part in share.items()}
    side = max(wide["cents"], wide["unit"])
    total = wide["currency"] + .06 + wide["integer"] + .04 + side
    size = min(width / total, height / CAP)
    cap = CAP * size
    image = Image.new("RGBA", (max(1, math.ceil(total * size + size * .06)), max(1, math.ceil(cap * 1.30))), clear(color))
    pen, left, top = ImageDraw.Draw(image), size * .03, cap * .08
    middle, base = top + cap / 2, top + cap
    side_x = left + (total - side / 2) * size
    places = {
        "currency": (left + wide["currency"] * size / 2, middle + cap * share["currency"] / 2),
        "integer": (left + (wide["currency"] + .06 + wide["integer"] / 2) * size, base),
        "cents": (side_x, top + cap * share["cents"]), "unit": (side_x, base),
    }
    for key, (x, y) in places.items():
        if texts[key]:
            pen.text((x, y), texts[key], font=font("SRAnton-Regular.ttf", round(size * share[key])), fill=color, anchor="ms")
    return image


def slot_texts(page: GraphicsPage, slot) -> dict[str, str]:
    """Nome e preço como o motor do encarte escreveu, com o preço da promoção e o limite por CPF quando houver."""
    found = {}
    for key, role in (("name", "name"), ("currency", "currency"), ("integer", "price_reais"), ("cents", "price_cents"), ("unit", "unit")):
        node = page.node(str(slot.node_by_role.get(role) or ""))
        found[key] = " ".join(str(node.text or "").split()).lstrip("/") if node is not None else ""
    found["name"] = found["name"].upper()
    # Com dois preços, o grande é o do Clube e o outro vai numa etiqueta, como no encarte.
    found["promo"] = str(slot.metadata.get("reference_promo") or "")
    found["limit"] = " ".join(str(slot.metadata.get("reference_info") or "").split()).upper()
    unit = str((slot.metadata.get("product_snapshot") or {}).get("unit") or "UN").strip().upper().lstrip("/")
    found["promo_unit"] = "CADA" if unit in {"", "UN", "UND", "UNID", "UNIDADE"} else unit
    return found


def stacked(top, bottom, gap: float):
    """Duas figuras, uma embaixo da outra e centradas; ``bottom`` pode faltar."""
    from PIL import Image
    if bottom is None:
        return top
    image = Image.new("RGBA", (max(top.width, bottom.width), top.height + round(gap) + bottom.height), (0, 0, 0, 0))
    image.alpha_composite(top, ((image.width - top.width) // 2, 0))
    image.alpha_composite(bottom, ((image.width - bottom.width) // 2, top.height + round(gap)))
    return image


def deal_lines(texts: dict[str, str], *, below: bool = False) -> list[tuple[str, bool]]:
    """As linhas da etiqueta (texto, destaque). Em cima do preço, "NO CLUBE SR" fica por último, encostado nele."""
    lines: list[tuple[str, bool]] = []
    if texts.get("promo"):
        lines.append((f"NA PROMOÇÃO R$ {texts['promo']} {texts.get('promo_unit') or 'CADA'}", False))
    if texts.get("limit"):
        lines.append((texts["limit"], False))
    if texts.get("promo"):
        lines.append(("NO CLUBE SR", True))
    return lines[::-1] if below else lines


def deal_block(texts: dict[str, str], width: float, row: float, fill: str, ink: str, accent: str, *, below: bool = False):
    """Etiqueta com o preço da promoção, o limite por CPF e "NO CLUBE SR". ``None`` quando não há nada disso."""
    from PIL import Image, ImageDraw
    lines = deal_lines(texts, below=below)
    if not lines or width < 8 or row < 4:
        return None
    pad = row * .45
    sizes = []
    for text, strong in lines:
        size = row * (.78 if strong else .70)
        size = min(size, size * (width - 2 * pad) / max(1.0, font("SRAnton-Regular.ttf", max(1, round(size))).getlength(text)))
        sizes.append(max(1, round(size)))
    wide = max(font("SRAnton-Regular.ttf", size).getlength(text) for (text, _), size in zip(lines, sizes, strict=True)) + 2 * pad
    image = Image.new("RGBA", (max(1, math.ceil(wide)), max(1, math.ceil(row * len(lines) + pad))), clear(fill))
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((0, 0, image.width - 1, image.height - 1), radius=row * .38, fill=fill)
    for number, ((text, strong), size) in enumerate(zip(lines, sizes, strict=True)):
        pen.text((image.width / 2, pad / 2 + row * (number + .5)), text, font=font("SRAnton-Regular.ttf", size), fill=accent if strong else ink, anchor="mm")
    return image
