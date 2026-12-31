"""Prévia do cartaz enquanto a pessoa digita (Beta 1.20).

Desenha o próprio modelo do PowerPoint (fotos, faixas e textos, cada um no seu lugar) sem abrir o PowerPoint,
então acompanha cada letra. Os textos dos modelos são WordArt: a letra estica até encher a caixa, e aqui também.
O cartaz impresso continua saindo pelo PowerPoint; este desenho só vira o PDF em um PC sem PowerPoint.
"""
from __future__ import annotations

import io
import os
import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from lxml import etree
from PIL import Image, ImageDraw, ImageFont

from srstudio.core import safe_xml

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
EMU_PT = 12700
_SMALL = {"KG", "G", "GR", "L", "ML", "UN", "UND", "CX", "FD", "PCT"}
_LINKS = {"DE", "DA", "DO", "DAS", "DOS", "COM", "E"}
# O tamanho em que o PowerPoint começa a testar se o nome cabe em uma linha (o mesmo dos motores .ps1).
NAME_START = {"SR_PRODUTO": 54.0, "SR_CLUBE_PRODUTO": 40.0, "SR_ATACADO_NOME": 43.0, "SR_VENDA_PRODUTO": 72.0}


@dataclass(slots=True)
class Piece:
    kind: str  # "text", "picture", "line"
    name: str
    shape_id: int
    box: tuple[float, float, float, float]  # em EMU
    lines: tuple[str, ...] = ()
    size: float = 18.0
    color: str = "#000000"
    fill: str = ""
    stretch: bool = False
    bold: bool = False
    decorative: bool = False  # letra do modelo (Algerian)
    align: str = "l"
    anchor: str = "t"
    wrap: bool = True
    image: bytes = field(default=b"", repr=False)


@dataclass(slots=True)
class Slide:
    width: int
    height: int
    pieces: list[Piece]


def _theme(archive: zipfile.ZipFile) -> dict[str, str]:
    colors = {"dk1": "#000000", "lt1": "#FFFFFF"}
    name = next((item for item in archive.namelist() if re.fullmatch(r"ppt/theme/theme1\.xml", item)), "")
    if name:
        scheme = safe_xml.lxml_fromstring(archive.read(name)).find(f".//{A}clrScheme")
        for entry in (scheme if scheme is not None else ()):
            if len(entry):
                value = entry[0].get("val") if entry[0].tag == f"{A}srgbClr" else entry[0].get("lastClr")
                if value:
                    colors[etree.QName(entry).localname] = f"#{value}"
    colors["tx1"], colors["bg1"] = colors["dk1"], colors["lt1"]
    colors["tx2"], colors["bg2"] = colors.get("dk2", "#000000"), colors.get("lt2", "#FFFFFF")
    return colors


def _color(node, theme: dict[str, str]) -> str:
    if node is None:
        return ""
    direct = node.find(f"{A}srgbClr")
    if direct is not None:
        return f"#{direct.get('val')}"
    scheme = node.find(f"{A}schemeClr")
    return theme.get(scheme.get("val"), "#000000") if scheme is not None else ""


def _relations(archive: zipfile.ZipFile) -> dict[str, str]:
    path = "ppt/slides/_rels/slide1.xml.rels"
    if path not in archive.namelist():
        return {}
    root = safe_xml.lxml_fromstring(archive.read(path))
    return {item.get("Id"): posixpath.normpath(posixpath.join("ppt/slides", item.get("Target", "")))
            for item in root if item.get("TargetMode") != "External"}


def _frame(node, outer) -> tuple[float, float, float, float] | None:
    if node is None:
        return None
    off, ext = node.find(f"{A}off"), node.find(f"{A}ext")
    if off is None or ext is None:
        return None
    sx, sy, dx, dy = outer
    return (int(off.get("x")) * sx + dx, int(off.get("y")) * sy + dy, int(ext.get("cx")) * sx, int(ext.get("cy")) * sy)


def _crop(data: bytes, blip_fill) -> bytes:
    rect = blip_fill.find(f"{A}srcRect")
    cut = [int(rect.get(side, "0")) / 100000 for side in "ltrb"] if rect is not None else [0, 0, 0, 0]
    if not any(value > 0 for value in cut):
        return data
    with Image.open(io.BytesIO(data)) as source:
        w, h = source.size
        part = source.convert("RGBA").crop((round(w * max(0, cut[0])), round(h * max(0, cut[1])),
                                            round(w * (1 - max(0, cut[2]))), round(h * (1 - max(0, cut[3])))))
    output = io.BytesIO()
    part.save(output, "PNG")
    return output.getvalue()


def _shape(node, theme, outer) -> Piece | None:
    props = node.find(f"{P}nvSpPr/{P}cNvPr")
    spec = node.find(f"{P}spPr")
    box = _frame(spec.find(f"{A}xfrm") if spec is not None else None, outer)
    if props is None or box is None:
        return None
    style = node.find(f"{P}style")
    fill = _color(spec.find(f"{A}solidFill"), theme)
    if not fill and spec.find(f"{A}noFill") is None and style is not None:
        reference = style.find(f"{A}fillRef")
        if reference is not None and reference.get("idx") != "0":
            fill = _color(reference, theme)
    color = _color(style.find(f"{A}fontRef"), theme) if style is not None else ""
    piece = Piece("text", props.get("name", ""), int(props.get("id", "0")), box, fill=fill, color=color or theme["tx1"])
    body = node.find(f"{P}txBody")
    if body is None:
        return piece
    setup = body.find(f"{A}bodyPr")
    piece.stretch = setup is not None and setup.find(f"{A}prstTxWarp") is not None
    piece.anchor = (setup.get("anchor") if setup is not None else "") or "t"
    piece.wrap = setup is None or setup.get("wrap") != "none"
    piece.lines = tuple("".join(text.text or "" for text in line.iter(f"{A}t")) for line in body.findall(f"{A}p"))
    first = next(iter(body.iter(f"{A}pPr")), None)
    piece.align = (first.get("algn") if first is not None else "") or "l"
    run = next(iter(body.iter(f"{A}rPr")), None)
    if run is not None:
        piece.size = int(run.get("sz", "1800")) / 100
        piece.bold = run.get("b") == "1"
        piece.color = _color(run.find(f"{A}solidFill"), theme) or piece.color
        latin = run.find(f"{A}latin")
        piece.decorative = latin is not None and latin.get("typeface") == "Algerian"
    return piece


def _walk(parent, archive, theme, relations, outer, found: list[Piece]) -> None:
    for node in parent:
        tag = etree.QName(node).localname if isinstance(node.tag, str) else ""
        if tag == "sp":
            piece = _shape(node, theme, outer)
            if piece is not None and (piece.fill or any(piece.lines) or piece.name.startswith("SR_")):
                found.append(piece)
        elif tag == "pic":
            box = _frame(node.find(f"{P}spPr/{A}xfrm"), outer)
            fill = node.find(f"{P}blipFill")
            blip = fill.find(f"{A}blip") if fill is not None else None
            path = relations.get(blip.get(f"{R}embed")) if blip is not None else None
            if box and path in archive.namelist():
                props = node.find(f"{P}nvPicPr/{P}cNvPr")
                try:
                    found.append(Piece("picture", props.get("name", ""), int(props.get("id", "0")), box, image=_crop(archive.read(path), fill)))
                except OSError:
                    continue
        elif tag == "cxnSp":
            box = _frame(node.find(f"{P}spPr/{A}xfrm"), outer)
            if box:
                found.append(Piece("line", "", 0, box))
        elif tag == "grpSp":
            place = node.find(f"{P}grpSpPr/{A}xfrm")
            inner = outer
            if place is not None and place.find(f"{A}chExt") is not None:
                x, y, w, h = _frame(place, outer)
                start, extent = place.find(f"{A}chOff"), place.find(f"{A}chExt")
                sx, sy = w / max(1, int(extent.get("cx"))), h / max(1, int(extent.get("cy")))
                inner = (sx, sy, x - int(start.get("x")) * sx, y - int(start.get("y")) * sy)
            _walk(node, archive, theme, relations, inner, found)


@lru_cache(maxsize=24)
def _read(path: str, _stamp: int, _size: int) -> Slide:
    with zipfile.ZipFile(path) as archive:
        size = safe_xml.lxml_fromstring(archive.read("ppt/presentation.xml")).find(f"{P}sldSz")
        theme, relations = _theme(archive), _relations(archive)
        tree = safe_xml.lxml_fromstring(archive.read("ppt/slides/slide1.xml")).find(f".//{P}spTree")
        pieces: list[Piece] = []
        _walk(tree, archive, theme, relations, (1.0, 1.0, 0.0, 0.0), pieces)
    width, height = int(size.get("cx")), int(size.get("cy"))
    # As anotações que ficam fora da folha ("ESPAÇO LOGO SR CARTAZ") não são impressas.
    inside = [p for p in pieces if p.box[0] < width and p.box[1] < height and p.box[0] + p.box[2] > 0 and p.box[1] + p.box[3] > 0]
    return Slide(width, height, inside)


def read_slide(model: str | Path) -> Slide:
    stat = Path(model).stat()
    return _read(str(model), stat.st_mtime_ns, stat.st_size)


# --------------------------------------------------------------------------
# Letras
# --------------------------------------------------------------------------
def _font_folders() -> tuple[Path, ...]:
    folders = [Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        folders.append(Path(local) / "Microsoft" / "Windows" / "Fonts")
    return tuple(folders)


def _office_font_folders() -> tuple[Path, ...]:
    """Onde o Office guarda as fontes dele sem instalar no Windows: a pasta privada do programa e as baixadas da nuvem."""
    folders = [Path(root) / "Microsoft Office" / "root" / "VFS" / "Fonts" / "private"
               for name in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)") if (root := os.environ.get(name))]
    if local := os.environ.get("LOCALAPPDATA"):
        folders += sorted((Path(local) / "Microsoft" / "FontCache").glob("*/CloudFonts/Algerian"))
    return tuple(dict.fromkeys(folders))


_found_font: list[Path] = []


def poster_font() -> Path | None:
    """A Algerian vem com o Office; não vai junto com o SR Studio. Só o que foi achado fica guardado: o Office pode baixar a fonte depois."""
    if _found_font and _found_font[0].is_file():
        return _found_font[0]
    _found_font.clear()
    names = {"alger.ttf", "algerian.ttf"}
    for folder in (*_font_folders(), *_office_font_folders()):
        for file in (folder / "ALGER.TTF", folder / "alger.ttf", folder / "Algerian.ttf"):
            if file.is_file():
                _found_font.append(file)
                return file
        if folder.name == "Algerian" and folder.is_dir():  # na nuvem o arquivo tem um número no lugar do nome
            for file in sorted(folder.iterdir()):
                if file.suffix.lower() == ".ttf" and (file.stem.isdigit() or file.name.lower() in names):
                    _found_font.append(file)
                    return file
    return None


def _face(decorative: bool, bold: bool, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    return _loaded(poster_font() if decorative else None, decorative, bold, size)


@lru_cache(maxsize=256)
def _loaded(official: Path | None, decorative: bool, bold: bool, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    own = Path(__file__).resolve().parents[1] / "assets" / "fonts"
    if decorative:
        choices = [official, own / "SRAnton-Regular.ttf"]
    else:
        choices = [*(folder / ("calibrib.ttf" if bold else "calibri.ttf") for folder in _font_folders()),
                   "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", own / "SRBarlow-Regular.ttf"]
    for choice in choices:
        if choice is None:
            continue
        try:
            return ImageFont.truetype(str(choice), max(6, size))
        except OSError:
            continue
    return ImageFont.load_default()


def balanced(text: str) -> tuple[str, ...]:
    """Divide o nome em duas linhas parecidas, com as regras do motor do PowerPoint."""
    words = " ".join(str(text or "").split()).upper().split(" ")
    best, score = (" ".join(words),), float("inf")
    for index in range(1, len(words)):
        left, right = " ".join(words[:index]), " ".join(words[index:])
        points = abs(len(left) - len(right)) + 2.0 * max(0, len(left) - 26) + 2.0 * max(0, len(right) - 26)
        points += 8.0 if len(left) < 7 or len(right) < 7 else 0
        points += 4.0 if words[index] in _SMALL else 2.0 if words[index] in _LINKS else 0
        if points < score:
            best, score = (left, right), points
    return best


def name_lines(name: str, piece: Piece) -> tuple[str, ...]:
    """Uma linha se couber no tamanho do modelo; senão, duas."""
    single = " ".join(str(name or "").split()).upper()
    start = NAME_START.get(piece.name, piece.size)
    if _face(True, False, round(start * 2)).getlength(single) / 2 <= piece.box[2] / EMU_PT * .96:
        return (single,)
    return balanced(single)


# --------------------------------------------------------------------------
# Desenho
# --------------------------------------------------------------------------
def _stretched(canvas: Image.Image, piece: Piece, lines: tuple[str, ...], box: tuple[int, int, int, int]) -> None:
    x, y, w, h = box
    lines = tuple(line for line in lines if line.strip())
    if not lines or w < 2 or h < 2:
        return
    face = _face(piece.decorative, piece.bold, max(24, min(220, round(h / len(lines) * 1.6))))
    boxes = [face.getbbox(line) for line in lines]
    top, bottom = min(b[1] for b in boxes), max(b[3] for b in boxes)
    row = bottom - top + max(2, round((bottom - top) * .08))
    wide = max(b[2] - b[0] for b in boxes)
    mask = Image.new("L", (max(1, wide), row * len(lines) - (row - (bottom - top))), 0)
    draw = ImageDraw.Draw(mask)
    for index, (line, bounds) in enumerate(zip(lines, boxes, strict=True)):
        draw.text(((wide - (bounds[2] - bounds[0])) / 2 - bounds[0], index * row - top), line, font=face, fill=255)
    canvas.paste(piece.color, (x, y), mask.resize((w, h), Image.Resampling.LANCZOS))


def _wrapped(text: str, face, width: float) -> list[str]:
    rows, current = [], ""
    for word in text.split():
        candidate = f"{current} {word}".strip()
        if current and face.getlength(candidate) > width:
            rows.append(current)
            current = word
        else:
            current = candidate
    return [*rows, current]


def _written(canvas: Image.Image, piece: Piece, lines: tuple[str, ...], box: tuple[int, int, int, int], scale: float) -> None:
    x, y, w, h = box
    margin = 0 if piece.stretch or not piece.wrap else round(7.2 * EMU_PT * scale)
    size = piece.size * EMU_PT * scale
    while True:
        face = _face(piece.decorative, piece.bold, round(size))
        rows = [row for line in lines for row in (_wrapped(line, face, w - 2 * margin) if piece.wrap else [line])]
        ascent, descent = face.getmetrics() if hasattr(face, "getmetrics") else (round(size), 0)
        height = (ascent + descent) * len(rows)
        if size <= 6 or (height <= h * 1.12 and max(face.getlength(row) for row in rows) <= w):
            break
        size *= .94
    top = y + (h - height) / 2 if piece.anchor == "ctr" else y + h - height if piece.anchor == "b" else y
    draw = ImageDraw.Draw(canvas)
    for index, row in enumerate(rows):
        room = w - 2 * margin - face.getlength(row)
        left = x + margin + (room / 2 if piece.align == "ctr" else room if piece.align == "r" else 0)
        draw.text((left, top + index * (ascent + descent)), row, font=face, fill=piece.color)


_BREAKS = re.compile(r"[\x00-\x1f\x7f]+")  # uma quebra de linha no meio do texto derrubava o desenho


def _draw(canvas: Image.Image, piece: Piece, lines: tuple[str, ...], scale: float) -> None:
    x, y, w, h = (round(value * scale) for value in piece.box)
    if piece.kind == "picture":
        with Image.open(io.BytesIO(piece.image)) as source:
            photo = source.convert("RGBA").resize((max(1, w), max(1, h)), Image.Resampling.LANCZOS)
        canvas.paste(photo, (x, y), photo)
        return
    draw = ImageDraw.Draw(canvas)
    if piece.kind == "line":
        draw.line((x, y, x + w, y + h), fill="#000000", width=max(1, round(9525 * scale)))
        return
    if piece.fill:
        draw.rectangle((x, y, x + w, y + h), fill=piece.fill)
    lines = tuple(_BREAKS.sub(" ", line) for line in lines)
    if any(line.strip() for line in lines):
        if piece.stretch:
            _stretched(canvas, piece, lines, (x, y, w, h))
        else:
            _written(canvas, piece, lines, (x, y, w, h), scale)


@lru_cache(maxsize=12)
def _still(path: str, stamp: int, size: int, width: int, changing: frozenset) -> Image.Image:
    """A parte do cartaz que não muda enquanto a pessoa digita."""
    slide = _read(path, stamp, size)
    scale = width / slide.width
    canvas = Image.new("RGB", (width, round(slide.height * scale)), "#FFFFFF")
    for piece in slide.pieces:
        if piece.name not in changing and piece.shape_id not in changing:
            _draw(canvas, piece, piece.lines, scale)
    return canvas


def render(model: str | Path, texts: dict[str | int, tuple[str, ...]], width: int) -> Image.Image:
    """Desenha o modelo com ``texts`` (nome ou número da caixa → linhas) na largura pedida, em pixels."""
    slide = read_slide(model)
    stat = Path(model).stat()
    canvas = _still(str(model), stat.st_mtime_ns, stat.st_size, int(width), frozenset(texts)).copy()
    scale = width / slide.width
    for piece in slide.pieces:
        key = piece.name if piece.name in texts else piece.shape_id if piece.shape_id in texts else None
        if key is not None:
            _draw(canvas, piece, tuple(texts[key]), scale)
    return canvas


__all__ = ["Piece", "Slide", "balanced", "name_lines", "poster_font", "read_slide", "render"]
