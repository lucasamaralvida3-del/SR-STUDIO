"""Estilo criado a partir da foto de um encarte: vira uma campanha igual às outras.

Entram as cores, o lugar das ofertas e o formato do preço. O fundo é desenhado
aqui, nas cores da foto, com o logo e os selos que já são do SR: o desenho, os
personagens e as marcas da foto não são copiados.
"""
from __future__ import annotations

import json
import re
import shutil
from hashlib import sha256
from pathlib import Path
from typing import Any
from unicodedata import normalize
from uuid import uuid4

from . import layout_memory as memory
from .model import Rect
from .reference_flyers import CAMPAIGN_STYLE, FONT, PAGE_H, PAGE_W, _assets_root
from .style_reader import MAX_CELLS, SHAPES, SPOTS, _distance, _light, from_hex, to_hex

PREFIX = "estilo-"
TOP, BOTTOM, SIDE = 470.0, 1268.0, 30.0  # espaço das ofertas; em cima, logo e selo; embaixo, validade
LARGEST = 12  # maior página completada além das medidas da foto
NAMES = ("top", "bottom")


# --------------------------------------------------------------------------
# Proposta conferida
# --------------------------------------------------------------------------
def _clean(style: dict[str, Any]) -> dict[str, Any]:
    """Só passa adiante o que o desenho entende; medida impossível vira erro claro."""
    colors = dict(style.get("colors") or {})
    price = dict(style.get("price") or {})
    cells = []
    for cell in style.get("cells") or []:
        x, y, w, h = (min(1.0, max(0.0, float(v))) for v in cell)
        w, h = min(w, 1 - x), min(h, 1 - y)
        if w >= .04 and h >= .03:
            cells.append([x, y, w, h])
    if not cells:
        raise ValueError("Marque pelo menos uma oferta na foto.")
    if len(cells) > MAX_CELLS:
        raise ValueError(f"Marque no máximo {MAX_CELLS} ofertas.")
    name = " ".join(str(style.get("name") or "").split())[:40]
    return {
        "name": name, "title": " ".join(str(style.get("title") or "").split())[:40], "seal": str(style.get("seal") or ""),
        "cells": cells, "ratio": min(2.6, max(.5, float(style.get("ratio") or 1.25))),
        "colors": {
            "background": to_hex(from_hex(colors.get("background") or "#B00010")),
            "background2": to_hex(from_hex(colors.get("background2") or "#5A0008")),
            "price": to_hex(from_hex(colors.get("price") or "#FFE100")),
            "price_text": to_hex(from_hex(colors.get("price_text") or "#B00010")),
            "card": to_hex(from_hex(colors["card"])) if colors.get("card") else "",
        },
        "price": {"shape": price.get("shape") if price.get("shape") in SHAPES else "round",
                  "spot": price.get("spot") if price.get("spot") in SPOTS else "right",
                  "width": min(.96, max(.30, float(price.get("width") or .6))), "height": min(.46, max(.16, float(price.get("height") or .3)))},
        "name_place": style.get("name_place") if style.get("name_place") in NAMES else "top",
    }


def _readable(color: str, over: str, *, least: float = 85) -> str:
    """Mantém a cor da foto se der para ler; senão, branco ou quase preto."""
    if abs(_light(from_hex(color)) - _light(from_hex(over))) >= least:
        return color
    return "#FFFFFF" if _light(from_hex(over)) < 140 else "#1A1A1A"


def _mix(a: str, b: str, share: float) -> str:
    return to_hex([x * (1 - share) + y * share for x, y in zip(from_hex(a), from_hex(b))])


# --------------------------------------------------------------------------
# Uma oferta
# --------------------------------------------------------------------------
def _text(text: str, cx: float, cy: float, px: float, width: float, color: str, z: int, lines: int = 1) -> dict[str, Any]:
    return {"cx": round(cx, 2), "cy": round(cy, 2), "px": round(px, 2), "w": round(width, 2), "lines": lines, "adv": 1.1, "ls": 0.0,
            "color": color, "text": text, "font": FONT, "z": z}


def offer_spec(cell: Rect, style: dict[str, Any]) -> dict[str, Any]:
    """Medidas de foto, nome e preço dentro do espaço de uma oferta."""
    colors, price = style["colors"], style["price"]
    behind = colors["card"] or colors["background"]
    pad = max(6.0, min(cell.width, cell.height) * .035)
    wide = cell.width > 1.55 * cell.height  # oferta deitada: foto de um lado, nome e preço do outro
    side = Rect(cell.x + cell.width * .46, cell.y, cell.width * .54, cell.height) if wide else cell
    shape, spot = price["shape"], "center" if wide else price["spot"]
    height = min(max(price["height"], .20) * cell.height, side.width * .46, 190.0)
    if wide:
        height = min(max(height, cell.height * .40), side.width * .42)
    width = min(max(price["width"] * side.width, height * 1.72), side.width - 2 * pad, height * 2.7)
    if shape == "circle":
        height = width = min(side.width * .60, cell.height * .42, 250.0)
    height = min(height, width / 1.55) if shape != "circle" else height
    outer = pad if colors["card"] or shape == "none" else pad * .4
    left = {"left": side.x + outer, "right": side.right - outer - width, "center": side.x + (side.width - width) / 2}[spot]
    plate = Rect(left, cell.bottom - outer - height, width, height)

    name_h = min(max(34.0, cell.height * (.30 if wide else .185)), 96.0)
    below = style["name_place"] == "bottom" and not wide
    if below:
        plate = Rect(plate.x, plate.y - name_h - pad * .3, plate.width, plate.height)
        name_top = cell.bottom - pad * .6 - name_h
    else:
        name_top = cell.y + pad * .7 + (max(0.0, (cell.height - name_h - height - 2 * pad) / 2.6) if wide else 0.0)
    if wide:
        photo = Rect(cell.x + pad, cell.y + pad, cell.width * .46 - pad, cell.height - 2 * pad)
    elif below:
        photo = Rect(cell.x + pad, cell.y + pad, cell.width - 2 * pad, plate.y + height * .28 - cell.y - pad)
    else:
        top = name_top + name_h + pad * .3
        photo = Rect(cell.x + pad, top, cell.width - 2 * pad, plate.y + height * (.06 if shape == "none" else .30) - top)

    plates: list[dict[str, Any]] = []
    if colors["card"]:
        plates.append({"z": 10, "rect": _box(cell), "fill": colors["card"], "radius_ratio": min(.5, 20.0 / min(cell.width, cell.height))})
    ink = colors["price_text"]
    if shape == "none":
        ink = _readable(ink, behind)
    else:
        ink = _readable(ink, colors["price"], least=70)
        ratio = {"box": .04, "round": .18, "pill": .5, "circle": .5}[shape]
        plates.append({"z": 39, "rect": _box(Rect(plate.x + 2, plate.y + 6, plate.width, plate.height)), "fill": "#000000", "opacity": .20,
                       "radius_ratio": ratio})
        plates.append({"z": 40, "rect": _box(plate), "fill": colors["price"], "radius_ratio": ratio})

    # Reais grandes, centavos no alto e unidade embaixo deles, como nos encartes do SR.
    unit = min(plate.height * (.80 if shape == "pill" else .94), plate.width * (.40 if shape == "circle" else .56))
    middle = plate.y + plate.height / 2
    integer, small, money = unit * .98, unit * .46, unit * .32
    number_w, side_w, money_w = unit * .84, unit * .56, unit * .30
    start = plate.x + (plate.width - number_w - side_w - money_w) / 2
    right = start + money_w + number_w
    name_color = _readable(colors["price"] if shape != "none" else ink, behind, least=95)
    return {
        "image": _box(photo), "image_z": 20, "plates": plates,
        "name": _text("NOME DO PRODUTO", side.x + side.width / 2, name_top + name_h / 2, name_h * .40, side.width - 2.4 * pad, name_color, 60, 2),
        "currency": _text("R$", start + money_w / 2, middle + unit * .02, money, money_w, ink, 50),
        "integer": _text("88", start + money_w + number_w / 2, middle, integer, number_w, ink, 51),
        "cents": _text(",88", right + side_w / 2, middle - unit * .22, small, side_w, ink, 52),
        "unit": _text("UN", right + side_w / 2, middle + unit * .27, unit * .29, side_w * .9, ink, 53),
    }


def _box(rect: Rect) -> list[float]:
    return [round(rect.x, 2), round(rect.y, 2), round(rect.width, 2), round(rect.height, 2)]


# --------------------------------------------------------------------------
# Lugar das ofertas
# --------------------------------------------------------------------------
def photo_cells(style: dict[str, Any]) -> list[Rect]:
    """As ofertas da foto, esticadas para ocupar o espaço da página do SR."""
    cells = style["cells"]
    left, top = min(c[0] for c in cells), min(c[1] for c in cells)
    right, bottom = max(c[0] + c[2] for c in cells), max(c[1] + c[3] for c in cells)
    # Coluna estreita ou oferta única não é esticada além do que estava na foto.
    width, height = right - left, (bottom - top) * style["ratio"]
    room_w, room_h = PAGE_W - 2 * SIDE, BOTTOM - TOP
    kx = room_w / width
    ky = min(room_h / height, kx * 1.75)
    kx = min(kx, ky * 1.75)
    x0 = SIDE + (room_w - width * kx) / 2
    y0 = TOP + (room_h - height * ky) / 2
    return [Rect(x0 + (c[0] - left) * kx, y0 + (c[1] - top) * style["ratio"] * ky, c[2] * kx, c[3] * style["ratio"] * ky) for c in cells]


def even_cells(count: int, ratio: float) -> list[Rect]:
    """Fileiras iguais para as outras quantidades, no formato mais parecido com o da foto."""
    gap, width, height = 16.0, PAGE_W - 2 * SIDE, BOTTOM - TOP
    best: tuple[float, list[int]] = (1e9, [count])
    for rows in range(1, min(4, count) + 1):
        base, rest = divmod(count, rows)
        amounts = [base + (1 if row < rest else 0) for row in range(rows)][::-1]
        if max(amounts) > 4:
            continue
        shape = ((width - gap * (max(amounts) - 1)) / max(amounts)) / ((height - gap * (rows - 1)) / rows)
        score = max(shape / ratio, ratio / shape) + .35 * (max(amounts) - min(amounts))
        if score < best[0]:
            best = (score, amounts)
    amounts = best[1]
    tall = (height - gap * (len(amounts) - 1)) / len(amounts)
    cells = []
    for row, amount in enumerate(amounts):
        wide = (width - gap * (amount - 1)) / amount
        cells += [Rect(SIDE + i * (wide + gap), TOP + row * (tall + gap), wide, tall) for i in range(amount)]
    if count == 1:
        cells = [Rect(150.0, TOP + 10, PAGE_W - 300.0, height - 10)]
    return cells


def _layouts(style_id: str, style: dict[str, Any], background: str) -> list[dict[str, Any]]:
    own = photo_cells(style)
    shapes = sorted(cell.width / cell.height for cell in own)
    ratio = min(1.5, max(.6, shapes[len(shapes) // 2]))
    plans = [(len(own), own, 0.0)]
    for count in range(1, LARGEST + 1):
        if count != len(own):
            # A página com a quantidade da foto é a preferida; as outras fecham a conta.
            plans.append((count, even_cells(count, ratio), .5 + .25 * max(0, count - len(own))))
    texts = _page_texts(style)
    return [{"id": f"{style_id}-{count}", "campaign": style_id, "count": count, "page": number + 1, "background": background,
             "overlays": [], "texts": texts, "weight": weight, "slots": [offer_spec(cell, style) for cell in cells]}
            for number, (count, cells, weight) in enumerate(plans)]


def _page_texts(style: dict[str, Any]) -> list[dict[str, Any]]:
    """Cidade na tira de cima, data na etiqueta embaixo do logo e validade no rodapé."""
    strip = _strip_color(style)
    over = _readable("#FFFFFF", strip)
    rows = [(540.0, 15.0, 19.0, 700.0, over, "city"), (212.0, 408.0, 25.0, 236.0, over, "date"), (540.0, 1317.0, 22.0, 900.0, over, "footer")]
    texts = []
    for cx, cy, px, width, color, role in rows:
        item = _text("", cx, cy, px, width, color, 90)
        item["role"] = role
        if role == "city":
            item.update(text="OFERTA VÁLIDA SOMENTE PARA SANTA JULIANA", pattern="OFERTA VÁLIDA SOMENTE PARA {city}")
        texts.append(item)
    return texts


def _strip_color(style: dict[str, Any]) -> str:
    """Tira de cima, etiqueta da data e rodapé: a cor do preço, se não sumir no fundo."""
    colors = style["colors"]
    for name in ("price", "background2", "price_text"):
        if _distance(from_hex(colors[name]), from_hex(colors["background"])) > 45:
            return colors[name]
    return _mix(colors["background"], "#000000", .45)


# --------------------------------------------------------------------------
# Fundo
# --------------------------------------------------------------------------
def _font(size: float):
    from PIL import ImageFont
    return ImageFont.truetype(str(_assets_root() / "fonts" / "SRAnton-Regular.ttf"), max(8, round(size)))


def seals() -> list[dict[str, str]]:
    """Selos e títulos que o SR já usa, para o topo do encarte."""
    from .flyer_gallery import gallery_items
    return [{"id": row["id"], "name": row["name"], "preview_url": row["preview_url"]} for row in gallery_items()
            if row["kind"] == "logo" and row["id"] not in _STORE_LOGOS]


_STORE_LOGO = "sr:logo:36"
_STORE_LOGOS = {_STORE_LOGO, "sr:logo:9"}
_EMPTY_SEALS = {"sr:logo:103": (.58, .50, .56), "sr:logo:123": (.50, .60, .62)}  # placas sem texto: (x, y, largura) do título


def _art(art_id: str):
    from PIL import Image

    from .flyer_gallery import gallery_items
    row = next((item for item in gallery_items() if item["id"] == art_id), None)
    if row is None:
        return None
    with Image.open(row["path"]) as image:
        return image.convert("RGBA")


def draw_background(style: dict[str, Any]):
    """Degradê nas cores da foto, raios discretos atrás do título, logo SR, etiqueta da data e rodapé."""
    import math

    from PIL import Image, ImageDraw, ImageFilter
    width, height = int(PAGE_W), int(PAGE_H)
    colors = style["colors"]
    base, strip = colors["background"], _strip_color(style)
    dark = _light(from_hex(base)) < 150
    edge = _mix(base, colors["background2"], .55) if _distance(from_hex(base), from_hex(colors["background2"])) < 130 else _mix(
        base, "#000000", .42 if dark else .13)
    glow = Image.radial_gradient("L").resize((int(width * 2.1), int(height * 1.7)))
    glow = glow.crop((int(width * .40), int(height * .55), int(width * .40) + width, int(height * .55) + height))
    page = Image.composite(Image.new("RGB", (width, height), from_hex(edge)),
                           Image.new("RGB", (width, height), from_hex(_mix(base, "#FFFFFF", .10 if dark else .25))), glow)
    # Raios saindo de trás do título: só um tom acima do fundo.
    center, rays = (690, 250), Image.new("L", (width, height), 0)
    pen = ImageDraw.Draw(rays)
    for index in range(0, 36, 2):
        a, b = (math.radians(index * 10 + shift) for shift in (0, 8))
        pen.polygon([center, (center[0] + 1700 * math.cos(a), center[1] + 1700 * math.sin(a)),
                     (center[0] + 1700 * math.cos(b), center[1] + 1700 * math.sin(b))], fill=34 if dark else 46)
    fade = Image.linear_gradient("L").resize((width, height)).point(lambda v: max(0, 255 - int(v * 1.5)))
    from PIL import ImageChops
    rays = ImageChops.multiply(rays.filter(ImageFilter.GaussianBlur(2)), fade)
    page.paste(Image.new("RGB", (width, height), "#FFFFFF"), (0, 0), rays)
    pen = ImageDraw.Draw(page)
    pen.rectangle((0, 0, width, 30), fill=strip)
    pen.rectangle((0, 1286, width, height), fill=strip)
    page = page.convert("RGBA")

    def shadowed(layer, x: int, y: int, blur: int = 12, drop: int = 10, strength: float = .45) -> None:
        under = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        under.paste(Image.new("RGBA", layer.size, (0, 0, 0, int(255 * strength))), (x, y + drop), layer.getchannel("A"))
        page.alpha_composite(under.filter(ImageFilter.GaussianBlur(blur)))
        page.alpha_composite(layer, (max(0, x), max(0, y)))

    # Aba branca com o logo do SR, como nos outros encartes.
    tab = Image.new("RGBA", (364, 350), (0, 0, 0, 0))
    ImageDraw.Draw(tab).rounded_rectangle((0, -60, 363, 349), 150, fill="white")
    shadowed(tab, 30, 30, strength=.30)
    logo = _art(_STORE_LOGO)
    if logo is not None:
        logo.thumbnail((300, 225), Image.Resampling.LANCZOS)
        page.alpha_composite(logo, (212 - logo.width // 2, 74 + (225 - logo.height) // 2))
    pen = ImageDraw.Draw(page)
    pen.rounded_rectangle((84, 386, 340, 430), 22, fill=strip)

    seal = _art(style["seal"]) if style["seal"] else None
    if seal is not None:
        seal.thumbnail((590, 400), Image.Resampling.LANCZOS)
        left, top = 715 - seal.width // 2, 46 + (400 - seal.height) // 2
        shadowed(seal, left, top)
        if style["seal"] in _EMPTY_SEALS:
            x, y, share = _EMPTY_SEALS[style["seal"]]
            title = _title(style, strip)
            title.thumbnail((int(seal.width * share), int(seal.height * share)), Image.Resampling.LANCZOS)
            shadowed(title, int(left + seal.width * x - title.width / 2), int(top + seal.height * y - title.height / 2), blur=6, drop=5)
    else:
        title = _title(style, strip)
        shadowed(title, 715 - title.width // 2, 246 - title.height // 2, blur=14, drop=12)
    return page.convert("RGB")


def _title(style: dict[str, Any], strip: str):
    """Título em até três linhas, com relevo e leve inclinação."""
    from PIL import Image, ImageChops, ImageDraw
    words = (style["title"] or style["name"] or "OFERTAS").upper().split()
    best: tuple[float, list[str]] = (0.0, [" ".join(words)])
    probe = _font(200)

    def split(count: int) -> list[list[str]]:
        if count == 1:
            return [[" ".join(words)]]
        if count == 2:
            return [[" ".join(words[:i]), " ".join(words[i:])] for i in range(1, len(words))]
        return [[" ".join(words[:i]), " ".join(words[i:j]), " ".join(words[j:])]
                for i in range(1, len(words) - 1) for j in range(i + 1, len(words))]
    for count in (1, 2, 3):
        for lines in split(count):
            size = min(200.0, 350 / (1.02 * count), *(540 / max(probe.getlength(line), 1) * 200 for line in lines))
            if size > best[0] * 1.06:
                best = (size, lines)
    size, lines = best
    font, advance = _font(size), size * 1.02
    face = Image.new("RGBA", (660, int(advance * len(lines) + size * .5)), (0, 0, 0, 0))
    colors = style["colors"]
    # Em fundo claro, o título usa a cor mais forte da foto.
    strongest = max((colors[key] for key in ("price", "price_text", "background2")), key=lambda c: _distance(from_hex(c), from_hex(colors["background"])))
    second = strip if _distance(from_hex(strip), from_hex(style["colors"]["background"])) > 70 and _light(from_hex(strip)) > 90 else "#FFD23F"
    main = "#FFFFFF" if _light(from_hex(style["colors"]["background"])) < 185 else _mix(strongest, "#000000", .10)
    if main != "#FFFFFF":
        second = next((colors[key] for key in ("background2", "price") if colors[key] != strongest and _light(from_hex(colors[key])) < 170),
                      _mix(strongest, "#000000", .55))
    edge = _mix(style["colors"]["background"], "#000000", .62) if main == "#FFFFFF" else "#FFFFFF"
    pen = ImageDraw.Draw(face)
    width = max(3, round(size * .045))
    for layer in (True, False):
        for index, line in enumerate(lines):
            color = second if index == len(lines) - 1 and len(lines) > 1 else main
            at = (330, size * .25 + advance * index + size * .5)
            if layer:
                for step in range(round(size * .07), -1, -1):
                    pen.text((at[0], at[1] + step), line, font=font, fill=edge, anchor="mm", stroke_width=width, stroke_fill=edge)
            else:
                pen.text(at, line, font=font, fill=color, anchor="mm")
    turned = face.rotate(3.2, resample=Image.Resampling.BICUBIC, expand=True)
    return turned.crop(ImageChops.lighter(turned.getchannel("A"), Image.new("L", turned.size, 0)).getbbox())


def read_photo(path: str | Path) -> dict[str, Any]:
    """Proposta da foto e uma cópia leve dela para a tela, já na posição certa."""
    from .style_reader import _open, read_style
    found = read_style(path)
    picture = _open(path)
    picture.thumbnail((1100, 2000))
    folder = memory.user_styles_root() / "previa"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("foto-*.jpg"):
        old.unlink(missing_ok=True)
    target = folder / f"foto-{uuid4().hex[:8]}.jpg"
    picture.save(target, quality=86)
    return {**found, "photo": target.resolve().as_uri()}


def sample_photos(document) -> list[str]:
    """Fotos dos produtos deste encarte na prévia; sem elas, algumas do banco."""
    found = []
    for product in document.metadata.get("products") or []:
        path = str(product.get("image_path") or "") if isinstance(product, dict) else ""
        if path and Path(path).is_file():
            found.append(Path(path).resolve().as_uri())
        if len(found) == 12:
            break
    if len(found) < 4:
        from .product_bank import bank_root
        found += [path.resolve().as_uri() for path in sorted((bank_root() / "images").glob("*.webp"))[4:100:12]]
    return found


# --------------------------------------------------------------------------
# Prévia, gravação e lista
# --------------------------------------------------------------------------
def preview(style: dict[str, Any], *, count: int = 0, folder: Path | None = None) -> dict[str, Any]:
    """Fundo pronto e medidas de cada oferta, para a tela mostrar antes de salvar."""
    clean = _clean({"name": "Prévia", **style})
    key = sha256(json.dumps([clean["colors"], clean["title"] or clean["name"], clean["seal"]], sort_keys=True).encode()).hexdigest()[:20]
    folder = folder or memory.user_styles_root() / "previa"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"fundo-{key}.jpg"
    if not target.is_file():
        for old in sorted(folder.glob("fundo-*.jpg"), key=lambda p: p.stat().st_mtime)[:-12]:
            old.unlink(missing_ok=True)
        draw_background(clean).resize((540, 675)).save(target, quality=88)
    own = photo_cells(clean)
    cells = own if count in (0, len(own)) else even_cells(count, own[0].width / own[0].height)
    return {"background": target.resolve().as_uri(), "count": len(cells), "offers": [offer_spec(cell, clean) for cell in cells]}


def _slug(name: str) -> str:
    plain = normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:30] or "novo"


def save_style(style: dict[str, Any]) -> str:
    """Grava o estilo no computador; a partir daí ele aparece em todas as listas de campanha."""
    clean = _clean(style)
    if not clean["name"]:
        raise ValueError("Dê um nome para o estilo.")
    if clean["name"].casefold() in {str(row["label"]).casefold() for row in [*CAMPAIGN_STYLE.values(), *memory.learned_campaigns().values()]}:
        raise ValueError("Já existe uma campanha com este nome. Escolha outro.")
    style_id = f"{PREFIX}{_slug(clean['name'])}-{uuid4().hex[:6]}"
    folder = memory.user_styles_root() / style_id
    folder.mkdir(parents=True)
    try:
        page = draw_background(clean)
        background = f"{style_id}.webp"
        page.save(folder / background, quality=92, method=4)
        layouts = _layouts(style_id, clean, background)
        _thumb(page, layouts[0]).save(folder / "thumb.webp", quality=84)
        text = json.dumps({"id": style_id, "label": clean["name"], "color": _theme_color(clean), "user_style": True,
                           "style": clean, "layouts": layouts}, ensure_ascii=False)
        (folder / "style.tmp").write_text(text, encoding="utf-8")
        (folder / "style.tmp").replace(folder / "style.json")  # só vale depois de gravado por inteiro
    except Exception:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    memory.refresh_memory()
    return style_id


def _theme_color(style: dict[str, Any]) -> str:
    """Cor dos selos de aviso e dos cartões padrão: escura o bastante para letra branca."""
    for value in (style["colors"]["price"], style["colors"]["background"], style["colors"]["background2"]):
        if _light(from_hex(value)) < 150:
            return value
    return _mix(style["colors"]["price"], "#000000", .55)


def _thumb(page, layout: dict[str, Any]):
    from PIL import ImageDraw
    small = page.copy()
    pen = ImageDraw.Draw(small)
    for slot in layout["slots"]:
        x, y, w, h = slot["image"]
        if not any(plate["z"] == 10 for plate in slot["plates"]):
            pen.rounded_rectangle((x, y, x + w, y + h), 18, outline="#FFFFFF", width=5)
        for plate in slot["plates"]:
            x, y, w, h = plate["rect"]
            if plate["z"] != 39:
                pen.rounded_rectangle((x, y, x + w, y + h), plate["radius_ratio"] * min(w, h), fill=plate["fill"])
        number = slot["integer"]
        pen.text((number["cx"], number["cy"]), "9,99", font=_font(number["px"] * .62), fill=number["color"], anchor="mm")
    return small.resize((160, 200))


def user_styles() -> list[dict[str, Any]]:
    return [{"id": key, "label": value["label"], "preview_url": memory.learned_preview(key),
             "count": int(value["layouts"][0]["count"])} for key, value in memory._memory().items() if value.get("user_style")]


def delete_style(style_id: str) -> None:
    """Sai das listas. A arte fica guardada: encartes salvos com ela continuam abrindo."""
    if not memory._memory().get(style_id, {}).get("user_style"):
        raise ValueError("Estilo não encontrado.")
    (memory.user_styles_root() / style_id / "style.json").replace(memory.user_styles_root() / style_id / "apagado.json")
    memory.refresh_memory()
