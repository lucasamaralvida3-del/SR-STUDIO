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


def captions(texts: dict[str, str]) -> tuple[str, str]:
    """O que vai escrito pequeno dentro do preço: "NO CLUBE SR" em cima, o limite por CPF embaixo."""
    return ("NO CLUBE SR" if texts.get("promo") else "", str(texts.get("limit") or ""))


def caption_rows(texts: dict[str, str]) -> int:
    return sum(1 for line in captions(texts) if line)


def price_block(texts: dict[str, str], width: float, height: float, color: str, *, notes: bool = False):
    """Preço junto e do maior tamanho que cabe: R$ pequeno, reais enormes, centavos em cima da unidade.

    ``notes``: escreve "NO CLUBE SR" e o limite por CPF pequenos, em cima e embaixo do número.
    """
    from PIL import Image, ImageDraw

    from .layout_memory import _width
    from .reference_flyers import CAP, FONT
    top, bottom = captions(texts) if notes else ("", "")
    share = {"currency": .34, "integer": 1.0, "cents": .50, "unit": .32}
    wide = {key: _width(texts[key], FONT, 0.0) * part for key, part in share.items()}
    side = max(wide["cents"], wide["unit"])
    total = wide["currency"] + .06 + wide["integer"] + .04 + side
    line = .27  # altura de cada linha pequena, em relação à altura do número
    extra = sum(line + .10 for text in (top, bottom) if text)
    size = min(width / total, height / (CAP * (1 + extra / 1.30) * 1.0))
    cap = CAP * size
    above = cap * (line + .10) if top else 0.0
    below = cap * (line + .10) if bottom else 0.0
    image = Image.new("RGBA", (max(1, math.ceil(total * size + size * .06)), max(1, math.ceil(cap * 1.30 + above + below))), clear(color))
    pen, left, start = ImageDraw.Draw(image), size * .03, cap * .08 + above
    middle, base = start + cap / 2, start + cap
    side_x = left + (total - side / 2) * size
    places = {
        "currency": (left + wide["currency"] * size / 2, middle + cap * share["currency"] / 2),
        "integer": (left + (wide["currency"] + .06 + wide["integer"] / 2) * size, base),
        "cents": (side_x, start + cap * share["cents"]), "unit": (side_x, base),
    }
    for key, (x, y) in places.items():
        if texts[key]:
            pen.text((x, y), texts[key], font=font("SRAnton-Regular.ttf", round(size * share[key])), fill=color, anchor="ms")
    for text, y in ((top, cap * .08 + above - cap * .10), (bottom, base + cap * .14 + below - cap * .02)):
        if text:
            face = _fitted(text, cap * line / CAP, image.width * .96)
            pen.text((image.width / 2, y), text, font=face, fill=color, anchor="ms")
    return image


def _fitted(text: str, size: float, width: float):
    face = font("SRAnton-Regular.ttf", max(1, round(size)))
    room = face.getlength(text)
    return face if room <= width else font("SRAnton-Regular.ttf", max(1, round(size * width / room)))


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


def promo_plate(texts: dict[str, str], height: float, fill: str, ink: str, *, edge: str = "", radius: float = .22, label: str = ""):
    """A plaquinha "NA PROMOÇÃO" do encarte: um preço em miniatura com o rótulo em cima, na forma e nas cores de quem chama.

    Medidas do PPTX original (79 x 48): rótulo na faixa de cima, preço em baixo. ``None`` sem segundo preço.
    """
    from PIL import Image, ImageDraw
    if not texts.get("promo") or height < 6:
        return None
    whole, _comma, cents = texts["promo"].partition(",")
    mini = {"currency": "R$", "integer": whole, "cents": f",{cents}" if cents else "", "unit": texts.get("promo_unit") or "CADA"}
    digits = price_block(mini, height * 1.70, height * .50, ink)
    width = max(height * 79 / 48, digits.width + height * .34)
    image = Image.new("RGBA", (math.ceil(width), math.ceil(height)), clear(fill))
    pen = ImageDraw.Draw(image)
    line = max(1, round(height * .055)) if edge else 0
    pen.rounded_rectangle((0, 0, image.width - 1, image.height - 1), radius=height * radius, fill=edge or fill)
    if line:
        pen.rounded_rectangle((line, line, image.width - 1 - line, image.height - 1 - line), radius=max(1.0, height * radius - line), fill=fill)
    face = _fitted(label or "NA PROMOÇÃO", height * .25, image.width * .84)
    pen.text((image.width / 2, height * .31), label or "NA PROMOÇÃO", font=face, fill=ink, anchor="ms")
    image.alpha_composite(digits, (round((image.width - digits.width) / 2), round(height * .40)))
    return image


def info_pill(texts: dict[str, str], row: float, fill: str, ink: str, *, edge: str = "", width: float = 0.0, one_line: bool = False):
    """O selo do encarte com "NO CLUBE SR" e o limite por CPF, uma linha cada. ``None`` sem nenhum dos dois."""
    from PIL import Image, ImageDraw
    rows = [line for line in captions(texts) if line]
    if not rows or row < 4:
        return None
    if one_line:
        rows = [" · ".join(rows)]
    pad = row * .55
    size = row * .62
    if width:
        longest = max(font("SRAnton-Regular.ttf", max(1, round(size))).getlength(text) for text in rows)
        size = min(size, size * (width - 2 * pad) / max(1.0, longest))
    face = font("SRAnton-Regular.ttf", max(1, round(size)))
    wide = max(face.getlength(text) for text in rows) + 2 * pad
    step = size * 1.18
    image = Image.new("RGBA", (math.ceil(wide), math.ceil(step * len(rows) + size * .55)), clear(fill))
    pen = ImageDraw.Draw(image)
    line = max(1, round(size * .10)) if edge else 0
    pen.rounded_rectangle((0, 0, image.width - 1, image.height - 1), radius=min(image.height / 2, size * .55), fill=edge or fill)
    if line:
        pen.rounded_rectangle((line, line, image.width - 1 - line, image.height - 1 - line), radius=max(1.0, min(image.height / 2, size * .55) - line), fill=fill)
    for number, text in enumerate(rows):
        pen.text((image.width / 2, size * .28 + step * (number + .5) + size * .30), text, font=face, fill=ink, anchor="ms")
    return image
