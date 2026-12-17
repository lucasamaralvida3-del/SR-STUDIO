"""Ler e gravar PSD (Photoshop) com camadas, só com Pillow.

Lê PSD e PSB em RGB, CMYK ou cinza, de 8 ou 16 bits: imagem, posição, transparência, máscara, grupo, corte pela
camada de baixo e o texto das camadas de texto. Efeitos e camadas de ajuste do Photoshop não são refeitos; quem chama
compara com a imagem pronta que vem no próprio arquivo e avisa.
"""
from __future__ import annotations

import re
import struct
import zlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import accumulate
from pathlib import Path
from typing import Any

MAX_SIDE = 12_000
MODES = {1: "L", 3: "RGB", 4: "CMYK"}


@dataclass(slots=True)
class Layer:
    name: str
    image: Any  # RGBA, só a parte com desenho
    x: int
    y: int
    opacity: float = 1.0
    visible: bool = True
    groups: tuple[str, ...] = ()
    text: dict[str, Any] | None = None


@dataclass(slots=True)
class Psd:
    width: int
    height: int
    layers: list[Layer] = field(default_factory=list)  # de baixo para cima
    merged: Any = None  # a imagem pronta, RGBA
    notes: list[str] = field(default_factory=list)
    dpi: float = 72.0


class PsdError(ValueError):
    """O arquivo não dá para abrir; a mensagem diz o que fazer."""


# --------------------------------------------------------------------------
# Leitura
# --------------------------------------------------------------------------
class _Reader:
    def __init__(self, data: bytes | memoryview, big: bool = False) -> None:
        self.data, self.at, self.big = memoryview(data), 0, big

    def take(self, count: int) -> memoryview:
        if count < 0 or self.at + count > len(self.data):
            raise PsdError("O arquivo PSD está incompleto ou com defeito.")
        self.at += count
        return self.data[self.at - count:self.at]

    def number(self, form: str) -> Any:
        found = struct.unpack(">" + form, self.take(struct.calcsize(">" + form)))
        return found[0] if len(found) == 1 else found

    def length(self) -> int:
        """Tamanhos que no PSB têm 8 bytes."""
        return self.number("Q" if self.big else "I")

    def part(self, count: int) -> _Reader:
        return _Reader(self.take(count), self.big)

    @property
    def left(self) -> int:
        return len(self.data) - self.at


def _plane(reader: _Reader, width: int, height: int, depth: int):
    """Um canal de cor."""
    from PIL import Image
    kind = reader.number("H")
    row = width * depth // 8
    if kind == 0:
        data = bytes(reader.take(row * height))
    elif kind == 1:
        reader.take(height * (4 if reader.big else 2))
        packed = bytes(reader.take(reader.left))
        data = Image.frombytes("L", (row, height), packed, "packbits", "L").tobytes()
    elif kind in (2, 3):
        data = zlib.decompress(bytes(reader.take(reader.left)))
        if kind == 3:
            if depth == 8:
                data = b"".join(bytes(value & 255 for value in accumulate(data[start:start + row])) for start in range(0, row * height, row))
            else:
                lines = []
                for start in range(0, row * height, row):
                    values = struct.unpack(f">{width}H", data[start:start + row])
                    lines.append(struct.pack(f">{width}H", *(value & 65535 for value in accumulate(values))))
                data = b"".join(lines)
    else:
        raise PsdError("Este PSD usa uma compactação que não conheço. Salve de novo no Photoshop.")
    if depth == 16:
        data = data[0::2]  # o byte de cima basta
    return Image.frombytes("L", (width, height), data)


def _color(planes: dict[int, Any], mode: int, size: tuple[int, int]):
    from PIL import Image, ImageChops
    blank = Image.new("L", size)
    if mode == 1:
        return Image.merge("RGB", [planes.get(0, blank)] * 3)
    if mode == 3:
        return Image.merge("RGB", [planes.get(n, blank) for n in range(3)])
    # CMYK vem invertido (255 = sem tinta).
    black = planes.get(3, Image.new("L", size, 255))
    return Image.merge("RGB", [ImageChops.multiply(planes.get(n, blank), black) for n in range(3)])


def _pascal(reader: _Reader, pad: int) -> str:
    size = reader.number("B")
    text = bytes(reader.take(size)).decode("cp1252", "replace")
    reader.take(-(size + 1) % pad)
    return text


_LONG_KEYS = {b"LMsk", b"Lr16", b"Lr32", b"Layr", b"Mt16", b"Mt32", b"Mtrn", b"Alph", b"FMsk", b"lnk2", b"FEid", b"FXid", b"PxSD"}
_ADJUST = {b"levl", b"curv", b"hue2", b"brit", b"blnc", b"expA", b"vibA", b"grdm", b"selc", b"mixr", b"phfl", b"thrs", b"post", b"nvrt", b"clrL", b"blwh"}


def _blocks(reader: _Reader) -> dict[bytes, bytes]:
    found: dict[bytes, bytes] = {}
    while reader.left >= 12:
        if bytes(reader.take(4)) not in (b"8BIM", b"8B64"):
            break
        key = bytes(reader.take(4))
        size = reader.number("Q") if reader.big and key in _LONG_KEYS else reader.number("I")
        found[key] = bytes(reader.take(min(size, reader.left)))
        reader.take(min(size % 2, reader.left))
    return found


def _text_of(block: bytes) -> dict[str, Any] | None:
    """Texto, letra, tamanho e cor de uma camada de texto."""
    start = block.find(b"Txt TEXT")
    if start < 0:
        return None
    count = struct.unpack(">I", block[start + 8:start + 12])[0]
    text = block[start + 12:start + 12 + count * 2].decode("utf-16-be", "replace").rstrip("\0").replace("\r", "\n").replace("\x03", "\n")
    if not text.strip():
        return None
    made: dict[str, Any] = {"text": text}
    size = re.search(rb"/FontSize\s+([\d.]+)", block)
    stretch = abs(struct.unpack(">d", block[26:34])[0]) or 1.0  # a transformação da camada também aumenta a letra
    if size:
        made["size"] = round(float(size[1]) * stretch, 2)
    color = re.search(rb"/FillColor\s*<<[^>]*?/Values\s*\[\s*([\d.\s]+)\]", block)
    if color:
        values = [float(v) for v in color[1].split()]
        if len(values) == 4:
            made["color"] = "#" + "".join(f"{round(255 * min(1.0, max(0.0, v))):02X}" for v in values[1:])
    fonts = re.search(rb"/FontSet\s*\[.*?/Name\s*\(\xfe\xff(.*?)(?<!\x00\\)\)", block, re.S)
    if fonts:
        made["font"] = fonts[1].decode("utf-16-be", "ignore")
    align = re.search(rb"/Justification\s+(\d)", block)
    made["align"] = {b"1": "right", b"2": "center"}.get(align[1] if align else b"0", "left")
    return made


def _records(reader: _Reader, mode: int, depth: int, notes: set[str]) -> list[Layer]:
    from PIL import Image, ImageChops
    count = abs(reader.number("h"))
    heads = []
    for _ in range(count):
        top, left, bottom, right = reader.number("4i")
        channels = [(reader.number("h"), reader.length()) for _ in range(reader.number("H"))]
        reader.take(4)
        blend = bytes(reader.take(4))
        opacity, clipping, flags, _filler = reader.number("4B")
        extra = reader.part(reader.number("I"))
        mask = None
        mask_part = extra.part(extra.number("I"))
        if mask_part.left >= 18:
            mask = (*mask_part.number("4i"), *mask_part.number("2B"))
        extra.take(extra.number("I"))
        name = _pascal(extra, 4)
        blocks = _blocks(extra)
        if b"luni" in blocks:
            size = struct.unpack(">I", blocks[b"luni"][:4])[0]
            name = blocks[b"luni"][4:4 + size * 2].decode("utf-16-be", "replace").rstrip("\0") or name
        heads.append((left, top, right - left, bottom - top, channels, blend, opacity, clipping, flags, mask, name, blocks))
    layers: list[Layer] = []
    groups: list[tuple[str, bool, float]] = []
    base = None  # silhueta da camada que corta as de cima dela
    pending: list[tuple[int, Any]] = []
    drawn = []
    for head in heads:
        left, top, width, height, channels, *_ = head
        mask = head[9]
        planes = {}
        for channel, size in channels:
            part = reader.part(size)
            w, h = (mask[3] - mask[1], mask[2] - mask[0]) if channel == -2 and mask else (width, height)
            if channel >= -2 and w > 0 and h > 0 and size > 2 and max(w, h) <= 30_000:
                planes[channel] = _plane(part, w, h, depth)
        drawn.append(planes)
    # A lista vem de baixo para cima; as pastas abrem e fecham ao contrário, por isso se anda de cima para baixo.
    for head, planes in reversed(list(zip(heads, drawn, strict=True))):
        left, top, width, height, _channels, blend, opacity, clipping, flags, mask, name, blocks = head
        section = struct.unpack(">I", (blocks.get(b"lsct") or blocks.get(b"lsdk") or b"\0\0\0\0")[:4])[0]
        shown = not flags & 2
        if section in (1, 2):
            groups.append((name, shown, opacity / 255))
            continue
        if section == 3:
            if groups:
                groups.pop()
            continue
        if _ADJUST & blocks.keys():
            notes.add("ajustes de cor do Photoshop")
            continue
        if width <= 0 or height <= 0 or not any(n >= 0 for n in planes):
            if b"SoCo" in blocks or b"GdFl" in blocks:
                notes.add("preenchimento do Photoshop")
            continue
        if blend not in (b"norm", b"pass"):
            notes.add("modos de mistura (multiplicar, tela…)")
        if b"lfx2" in blocks or b"lrFX" in blocks:
            notes.add("efeitos de camada (sombra, traço…)")
        image = _color(planes, mode, (width, height)).convert("RGBA")
        alpha = planes.get(-1) or Image.new("L", (width, height), 255)
        if mask and -2 in planes and not mask[5] & 2:
            cover = Image.new("L", (width, height), mask[4])
            cover.paste(planes[-2], (mask[1] - left, mask[0] - top))
            alpha = ImageChops.multiply(alpha, cover)
        image.putalpha(alpha)
        for _name, seen, strength in groups:
            shown, opacity = shown and seen, opacity * strength
        fill = blocks.get(b"iOpa")
        opacity = opacity / 255 * (fill[0] / 255 if fill else 1)
        layer = Layer(name or "Camada", image, left, top, round(min(1.0, opacity), 4), shown, tuple(group[0] for group in groups), _text_of(blocks[b"TySh"]) if b"TySh" in blocks else None)
        layers.append(layer)
        pending.append((clipping, layer))
    layers.reverse()
    pending.reverse()
    for clipping, layer in pending:
        if not clipping:
            base = layer
        elif base is not None:
            cover = Image.new("L", layer.image.size)
            cover.paste(base.image.getchannel("A"), (base.x - layer.x, base.y - layer.y))
            layer.image.putalpha(ImageChops.multiply(layer.image.getchannel("A"), cover))
            layer.visible = layer.visible and base.visible
    made = []
    for layer in layers:
        box = layer.image.getchannel("A").getbbox()
        if box is None:
            continue
        if box != (0, 0, *layer.image.size):
            layer.image, layer.x, layer.y = layer.image.crop(box), layer.x + box[0], layer.y + box[1]
        made.append(layer)
    return made


def read_psd(path: str | Path) -> Psd:
    from PIL import Image
    reader = _Reader(Path(path).read_bytes())
    if bytes(reader.take(4)) != b"8BPS":
        raise PsdError("Este arquivo não é um PSD.")
    version = reader.number("H")
    if version not in (1, 2):
        raise PsdError("Esta versão de PSD não é conhecida.")
    reader.big = version == 2
    reader.take(6)
    channels, height, width, depth, mode = reader.number("HIIHH")
    if not (0 < width <= MAX_SIDE and 0 < height <= MAX_SIDE):
        raise PsdError(f"O PSD é grande demais ({width} × {height}). O limite é {MAX_SIDE} pontos de lado.")
    if mode not in MODES or depth not in (8, 16):
        raise PsdError("Salve o arquivo no Photoshop em RGB, 8 bits (Imagem > Modo), e abra de novo.")
    reader.take(reader.number("I"))
    resources = reader.part(reader.number("I"))
    psd, notes = Psd(width, height), set()
    while resources.left >= 12 and bytes(resources.take(4)) in (b"8BIM", b"MeSa"):
        key = resources.number("H")
        _pascal(resources, 2)
        size = resources.number("I")
        body = bytes(resources.take(min(size, resources.left)))
        resources.take(min(size % 2, resources.left))
        if key == 1005 and len(body) >= 4:
            psd.dpi = struct.unpack(">I", body[:4])[0] / 65536
    section = reader.part(reader.length())
    if section.left:
        info = section.part(section.length())
        if info.left >= 2:
            psd.layers = _records(info, mode, depth, notes)
        elif section.left > 4:  # em 16 bits as camadas ficam num bloco à parte
            section.take(min(section.number("I"), section.left))
            blocks = _blocks(section)
            extra = blocks.get(b"Lr16") or blocks.get(b"Layr")
            if extra:
                psd.layers = _records(_Reader(extra, reader.big), mode, depth, notes)
    try:
        kind = reader.number("H")
        row = width * depth // 8
        if kind == 0:
            data = bytes(reader.take(row * height * channels))
        elif kind == 1:
            reader.take(height * channels * (4 if reader.big else 2))
            data = Image.frombytes("L", (row, height * channels), bytes(reader.take(reader.left)), "packbits", "L").tobytes()
        else:
            data = b""
        if data:
            data = data[0::2] if depth == 16 else data
            plane = width * height
            psd.merged = _color({n: Image.frombytes("L", (width, height), data[n * plane:(n + 1) * plane]) for n in range(min(channels, 4))}, mode, (width, height)).convert("RGBA")
    except (PsdError, ValueError):
        psd.merged = None
    if not psd.layers:
        if psd.merged is None:
            raise PsdError("Este PSD não tem camadas nem imagem pronta para mostrar.")
        psd.layers = [Layer("Imagem", psd.merged, 0, 0)]
    psd.notes = sorted(notes)
    return psd


# --------------------------------------------------------------------------
# Gravação
# --------------------------------------------------------------------------
_RUN = re.compile(rb"(.)\1{2,127}", re.S)


def pack_row(row: bytes) -> bytes:
    """PackBits de uma linha."""
    made, at = bytearray(), 0

    def literal(end: int) -> None:
        nonlocal at
        while at < end:
            piece = row[at:min(end, at + 128)]
            made.append(len(piece) - 1)
            made.extend(piece)
            at += len(piece)
    for run in _RUN.finditer(row):
        literal(run.start())
        size = run.end() - run.start()
        made.append(257 - size)
        made.append(run[1][0])
        at = run.end()
    literal(len(row))
    return bytes(made)


def _packed_plane(plane) -> tuple[bytes, bytes]:
    data, width = plane.tobytes(), plane.width
    rows = [pack_row(data[start:start + width]) for start in range(0, len(data), width)]
    return struct.pack(f">{len(rows)}H", *map(len, rows)), b"".join(rows)


def _block(key: bytes, body: bytes) -> bytes:
    body += b"\0" * (-len(body) % 4)
    return b"8BIM" + key + struct.pack(">I", len(body)) + body


def _record(name: str, rect: tuple[int, int, int, int], sizes: list[tuple[int, int]], opacity: float, visible: bool, extra: bytes = b"") -> bytes:
    left, top, width, height = rect
    plain = name.encode("cp1252", "replace")[:250]
    pascal = bytes([len(plain)]) + plain
    pascal += b"\0" * (-len(pascal) % 4)
    wide = name.encode("utf-16-be")
    body = struct.pack(">II", 0, 0) + pascal + _block(b"luni", struct.pack(">I", len(wide) // 2) + wide) + extra
    return (struct.pack(">4iH", top, left, top + height, left + width, len(sizes)) + b"".join(struct.pack(">hI", *size) for size in sizes)
            + b"8BIMnorm" + struct.pack(">4BI", round(255 * max(0.0, min(1.0, opacity))), 0, 0 if visible else 2, 0, len(body)) + body)


def write_psd(path: str | Path, size: tuple[int, int], layers: Iterable[Layer], merged, *, dpi: float = 300.0) -> Path:
    """``layers`` de baixo para cima; camadas seguidas com o mesmo ``groups`` ficam numa pasta. ``merged`` é a imagem pronta."""
    width, height = size
    if max(size) > MAX_SIDE:
        raise PsdError("A página é grande demais para PSD.")
    records, pixels = [], []

    def marker(name: str, kind: int) -> None:
        records.append(_record(name, (0, 0, 0, 0), [(n, 2) for n in (-1, 0, 1, 2)], 1, True, _block(b"lsct", struct.pack(">I", kind))))
        pixels.append(b"\0\0" * 4)
    open_group: tuple[str, ...] = ()
    for layer in layers:
        shared = 0
        while shared < min(len(open_group), len(layer.groups)) and open_group[shared] == layer.groups[shared]:
            shared += 1
        for name in reversed(open_group[shared:]):
            marker(name, 1)
        for _name in layer.groups[shared:]:
            marker("</Layer group>", 3)
        open_group = layer.groups
        image = layer.image.convert("RGBA")
        red, green, blue, alpha = image.split()
        sizes, parts = [], []
        for channel, plane in ((-1, alpha), (0, red), (1, green), (2, blue)):
            counts, body = _packed_plane(plane)
            parts.append(b"\0\1" + counts + body)
            sizes.append((channel, len(parts[-1])))
        records.append(_record(layer.name, (layer.x, layer.y, *image.size), sizes, layer.opacity, layer.visible))
        pixels.append(b"".join(parts))
    for name in reversed(open_group):
        marker(name, 1)
    info = struct.pack(">h", len(records)) + b"".join(records) + b"".join(pixels)
    info += b"\0" * (-len(info) % 4)
    resolution = struct.pack(">IHHIHH", round(dpi * 65536), 1, 1, round(dpi * 65536), 1, 1)
    resources = b"8BIM" + struct.pack(">H", 1005) + b"\0\0" + struct.pack(">I", len(resolution)) + resolution
    flat = [_packed_plane(plane) for plane in merged.convert("RGB").split()]
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".parte")
    with partial.open("wb") as out:
        out.write(b"8BPS" + struct.pack(">H6xHIIHH", 1, 3, height, width, 8, 3) + struct.pack(">I", 0))
        out.write(struct.pack(">I", len(resources)) + resources)
        out.write(struct.pack(">II", len(info) + 8, len(info)) + info + struct.pack(">I", 0))
        out.write(b"\0\1" + b"".join(counts for counts, _body in flat))
        for _counts, body in flat:
            out.write(body)
    partial.replace(target)
    return target


def flatten(psd: Psd, background: str = "#FFFFFF"):
    """As camadas lidas, juntas: serve para conferir com a imagem pronta do arquivo."""
    from PIL import Image
    board = Image.new("RGBA", (psd.width, psd.height), background)
    for layer in psd.layers:
        if not layer.visible:
            continue
        image = layer.image
        if layer.opacity < 1:
            image = image.copy()
            image.putalpha(image.getchannel("A").point([round(v * layer.opacity) for v in range(256)]))
        whole = Image.new("RGBA", board.size)
        whole.paste(image, (layer.x, layer.y))
        board = Image.alpha_composite(board, whole)
    return board


__all__ = ["Layer", "Psd", "PsdError", "flatten", "pack_row", "read_psd", "write_psd"]
