"""Lê a foto de um encarte e propõe um estilo: cores, lugar das ofertas e formato do preço.

Só mede; não copia desenho, logo nem foto. A proposta aparece por cima da foto e
a pessoa arruma o que o programa não acertou antes de salvar.
"""
from __future__ import annotations

from collections import Counter, deque
from collections.abc import Sequence
from pathlib import Path
from statistics import median
from typing import Any

WIDE = 240  # largura em que as cores são medidas
FINE = 620  # e os números dos preços
MAX_CELLS = 17
SHAPES = ("box", "round", "pill", "circle", "none")  # none: preço direto no fundo, sem etiqueta
SPOTS = ("left", "center", "right")


def _distance(a, b) -> float:
    # Pesos próximos do olho humano: verde conta mais.
    return (.30 * (a[0] - b[0]) ** 2 + .59 * (a[1] - b[1]) ** 2 + .11 * (a[2] - b[2]) ** 2) ** .5


def _light(color) -> float:
    return .30 * color[0] + .59 * color[1] + .11 * color[2]


def _vivid(color) -> int:
    return max(color) - min(color)


def to_hex(color) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(int(max(0, min(255, round(v)))) for v in color))


def from_hex(value: str) -> tuple[int, int, int]:
    digits = str(value or "").lstrip("#")
    if len(digits) != 6:
        raise ValueError("Cor inválida.")
    return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _open(path: str | Path):
    from PIL import Image, ImageOps
    with Image.open(path) as source:
        source.draft("RGB", (1000, 1000))
        image = ImageOps.exif_transpose(source)
        if image.mode in ("RGBA", "LA", "P"):
            image = image.convert("RGBA")
            white = Image.new("RGBA", image.size, "white")
            white.alpha_composite(image)
            image = white
        return image.convert("RGB")


# --------------------------------------------------------------------------
# Manchas de cor
# --------------------------------------------------------------------------
class _Blob:
    __slots__ = ("color", "x", "y", "w", "h", "area")

    def __init__(self, color: int, x: int, y: int, w: int, h: int, area: int) -> None:
        self.color, self.x, self.y, self.w, self.h, self.area = color, x, y, w, h, area

    @property
    def cx(self) -> float:
        return self.x + self.w / 2

    @property
    def cy(self) -> float:
        return self.y + self.h / 2

    @property
    def box(self) -> int:
        return self.w * self.h


def _labels(image) -> tuple[list[int], list[tuple[int, int, int]]]:
    """Poucas cores chapadas; tons quase iguais viram a mesma cor."""
    from PIL import Image
    reduced = image.quantize(28, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE)
    reduced = image.quantize(28, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE) if len(reduced.getcolors() or ()) < 8 else reduced
    raw = reduced.tobytes()
    table = reduced.getpalette() or []
    amount = Counter(raw)
    colors: list[tuple[int, int, int]] = []
    weights: list[int] = []
    join: dict[int, int] = {}
    for index, count in amount.most_common():
        color = tuple(table[index * 3:index * 3 + 3])
        near = next((i for i, known in enumerate(colors) if _distance(color, known) < 26), None)
        if near is None:
            join[index] = len(colors)
            colors.append(color)
            weights.append(count)
        else:
            join[index] = near
            total = weights[near] + count
            colors[near] = tuple((a * weights[near] + b * count) / total for a, b in zip(colors[near], color))
            weights[near] = total
    return [join[value] for value in raw], colors


def _blobs(labels: Sequence[int], width: int, height: int, least: int, *, only: int | None = None) -> list[_Blob]:
    seen = bytearray(len(labels))
    found = []
    for start in range(len(labels)):
        if seen[start]:
            continue
        color = labels[start]
        if only is not None and color != only:
            continue
        seen[start] = 1
        queue = deque((start,))
        area, left, right, top, bottom = 0, width, 0, height, 0
        while queue:
            at = queue.popleft()
            y, x = divmod(at, width)
            area += 1
            left, right, top, bottom = min(left, x), max(right, x), min(top, y), max(bottom, y)
            for near, inside in ((at - 1, x > 0), (at + 1, x + 1 < width), (at - width, y > 0), (at + width, y + 1 < height)):
                if inside and not seen[near] and labels[near] == color:
                    seen[near] = 1
                    queue.append(near)
        if area >= least:
            found.append(_Blob(color, left, top, right - left + 1, bottom - top + 1, area))
    return found


# --------------------------------------------------------------------------
# Preços: número grande com os centavos menores no alto, à direita
# --------------------------------------------------------------------------
class _Price:
    __slots__ = ("text", "plate", "fill", "ink", "score", "solid", "size")

    def __init__(self, text: _Blob, fill, ink, score: int, size: float) -> None:
        self.text, self.plate, self.fill, self.ink, self.score, self.solid, self.size = text, text, fill, ink, score, False, size


def _glyphs(image) -> tuple[list[_Blob], list[_Blob]]:
    """Letras e números claros e escuros, separados do que está em volta."""
    from PIL import ImageChops, ImageFilter
    gray = image.convert("L")
    width, height = gray.size
    around = gray.filter(ImageFilter.BoxBlur(width * .035))
    result = []
    for upper, lower in ((gray, around), (around, gray)):
        mask = ImageChops.subtract(upper, lower).point(lambda v: 1 if v > 26 else 0)
        found = _blobs(mask.tobytes(), width, height, 10, only=1)
        result.append([b for b in found if .008 * height <= b.h <= .13 * height and b.w <= 2.3 * b.h and b.area / b.box > .22])
    return result[0], result[1]


def _union(parts: list[_Blob]) -> _Blob:
    left, top = min(b.x for b in parts), min(b.y for b in parts)
    right, bottom = max(b.x + b.w for b in parts), max(b.y + b.h for b in parts)
    return _Blob(0, left, top, right - left, bottom - top, sum(b.area for b in parts))


def _near(value: float, low: float, high: float) -> bool:
    return low <= value <= high


def _prices(glyphs: list[_Blob], image) -> list[_Price]:
    pixels = image.load()
    width, height = image.size
    ordered = sorted(glyphs, key=lambda b: b.x)
    found: list[_Price] = []
    for main in ordered:
        tall = main.h
        if tall < .018 * height or not .12 <= main.w / tall <= 1.75:
            continue
        line = [b for b in ordered if abs(b.cy - main.cy) < 1.3 * tall and abs(b.cx - main.cx) < 3.6 * tall]
        right = main.x + main.w
        cents = [b for b in line if b is not main and _near(b.h / tall, .24, .68) and _near((b.x - right) / tall, -.08, .48)
                 and _near((b.y - main.y) / tall, -.16, .26) and b.y + b.h < main.y + tall * .80]
        if not cents:
            continue
        # O último algarismo dos reais é o que encosta nos centavos.
        whole = [main]
        for other in reversed([b for b in line if b.x < main.x]):
            if _near(other.h / tall, .86, 1.15) and abs(other.y - main.y) < .16 * tall and 0 <= main.x - other.x < 2.2 * tall \
                    and whole[-1].x - (other.x + other.w) < .22 * tall:
                whole.append(other)
        cents += [b for b in line if b.x >= cents[0].x and abs(b.y - cents[0].y) < .14 * tall and _near(b.h / cents[0].h, .7, 1.35)
                  and b.x - (cents[0].x + cents[0].w) < .35 * tall and b not in cents and b not in whole]
        decimal = _union(cents)
        if decimal.w > 1.25 * tall or decimal.w < .16 * tall:
            continue
        left = min(b.x for b in whole)
        unit = [b for b in line if b.x + b.w > decimal.x - .25 * tall and b.x < decimal.x + decimal.w + .2 * tall
                and b.y > decimal.y + decimal.h * .72 and b.y + b.h < main.y + 1.25 * tall and _near(b.h / tall, .07, .50)]
        money = [b for b in line if _near((left - (b.x + b.w)) / tall, -.06, .55) and _near(b.h / tall, .10, .70)
                 and main.y - .1 * tall < b.cy < main.y + 1.1 * tall and b not in whole]
        score = bool(unit) + bool(money)
        if not score:
            continue
        box = _union([*whole, decimal, *unit, *money])
        # Cor da letra: dentro dos reais. Cor da etiqueta: em volta do preço.
        inside, around = Counter(), Counter()
        step = max(1, tall // 24)
        for y in range(main.y, main.y + main.h, step):
            for x in range(main.x, main.x + main.w, step):
                inside[tuple(v >> 3 for v in pixels[x, y])] += 1
        pad = max(2, round(.10 * tall))
        for x in range(max(0, box.x - pad), min(width, box.x + box.w + pad), step):
            for y in (box.y - pad, box.y + box.h + pad):
                if 0 <= y < height:
                    around[tuple(v >> 3 for v in pixels[x, y])] += 1
        for y in range(box.y, box.y + box.h, step):
            for x in (box.x - pad, box.x + box.w + pad):
                if 0 <= x < width:
                    around[tuple(v >> 3 for v in pixels[x, y])] += 1
        fill = _typical(around)
        ink = _typical(Counter({c: n for c, n in inside.items() if _distance([v * 8 + 4 for v in c], fill) > 55}) or inside)
        total = sum(around.values())
        even = sum(n for c, n in around.items() if _distance([v * 8 + 4 for v in c], fill) < 40) / max(total, 1)
        if _distance(fill, ink) < 45 or even < .42:
            continue  # em volta de um preço a cor é lisa; num letreiro ou numa foto, não
        score += even > .75
        found.append(_Price(box, fill, ink, score, tall))
    kept: list[_Price] = []
    for price in sorted(found, key=lambda p: (-p.score, -p.size)):
        if all(not _overlap(price.text, other.text) for other in kept):
            kept.append(price)
    return kept


def _overlap(a: _Blob, b: _Blob) -> bool:
    wide = min(a.x + a.w, b.x + b.w) - max(a.x, b.x)
    tall = min(a.y + a.h, b.y + b.h) - max(a.y, b.y)
    return wide > 0 and tall > 0 and wide * tall > .12 * min(a.box, b.box)


def _typical(tally: Counter) -> tuple[float, float, float]:
    """Cor mais comum, juntando tons vizinhos."""
    if not tally:
        return (255.0, 255.0, 255.0)
    best, total = None, 0
    for color, _count in tally.most_common(8):
        near = sum(n for other, n in tally.items() if max(abs(a - b) for a, b in zip(color, other)) <= 3)
        if near > total:
            best, total = color, near
    group = [(c, n) for c, n in tally.items() if max(abs(a - b) for a, b in zip(best, c)) <= 3]
    return tuple(sum((c[i] * 8 + 4) * n for c, n in group) / sum(n for _c, n in group) for i in range(3))  # type: ignore[return-value]


def _find_plate(price: _Price, image) -> None:
    """Cresce a partir do preço enquanto a cor da etiqueta continua."""
    pixels = image.load()
    width, height = image.size
    text, tall = price.text, price.size
    bounds = (max(0, int(text.x - 1.5 * tall)), max(0, int(text.y - 1.2 * tall)),
              min(width, int(text.x + text.w + 1.5 * tall)), min(height, int(text.y + text.h + 1.2 * tall)))

    def same(x: int, y: int) -> bool:
        return _distance(pixels[x, y], price.fill) < 24

    start = [(x, y) for y in range(max(0, text.y - 2), min(height, text.y + text.h + 3))
             for x in range(max(0, text.x - 2), min(width, text.x + text.w + 3)) if same(x, y)]
    seen = set(start)
    queue = deque(start)
    while queue:
        x, y = queue.popleft()
        for at in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if at not in seen and bounds[0] <= at[0] < bounds[2] and bounds[1] <= at[1] < bounds[3] and same(*at):
                seen.add(at)
                queue.append(at)
    if len(seen) < .2 * text.box:
        return
    # Só conta coluna e linha com bastante cor: um fiapo do fundo não estica a etiqueta.
    columns, lines = Counter(x for x, _y in seen), Counter(y for _x, y in seen)
    xs = [x for x, n in columns.items() if n > .28 * text.h]
    ys = [y for y, n in lines.items() if n > .28 * text.w]
    if not xs or not ys:
        return
    left, right, top, bottom = min(xs), max(xs) + 1, min(ys), max(ys) + 1
    # Encostou no limite da busca dos dois lados: é o fundo da página, não uma etiqueta.
    touched = (left <= bounds[0] + 1) + (right >= bounds[2] - 1) + (top <= bounds[1] + 1) + (bottom >= bounds[3] - 1)
    if touched >= 2:
        return
    price.plate = _Blob(0, min(left, text.x), min(top, text.y), max(right, text.x + text.w) - min(left, text.x),
                        max(bottom, text.y + text.h) - min(top, text.y), len(seen))
    price.solid = True


def _rows(plates: list[_Blob]) -> list[list[_Blob]]:
    rows: list[list[_Blob]] = []
    for plate in sorted(plates, key=lambda p: p.cy):
        if rows and abs(plate.cy - median(p.cy for p in rows[-1])) < .75 * max(plate.h, rows[-1][-1].h):
            rows[-1].append(plate)
        else:
            rows.append([plate])
    return [sorted(row, key=lambda p: p.cx) for row in rows]


def _cards(blobs: list[_Blob], plates: list[_Blob], width: int, height: int) -> tuple[list[tuple[int, int, int, int]], int]:
    """Cartão chapado em volta de cada preço, quando o encarte usa cartões."""
    chosen: list[_Blob] = []
    for plate in plates:
        around = [b for b in blobs if b is not plate and b.box > 1.9 * plate.box and b.box < .34 * width * height
                  and b.x - 2 <= plate.cx <= b.x + b.w + 2 and b.y - 2 <= plate.cy <= b.y + b.h + plate.h * .7
                  and b.area / b.box > .22 and b.h > 1.5 * plate.h]
        chosen.append(min(around, key=lambda b: b.box) if around else None)
    tally = Counter(b.color for b in chosen if b is not None)
    if not tally:
        return [], -1
    color, count = tally.most_common(1)[0]
    if count < .6 * len(plates):
        return [], -1
    # O mesmo cartão para dois preços é uma faixa, não um cartão.
    if len({id(b) for b in chosen if b is not None and b.color == color}) < .8 * count:
        return [], -1
    sizes = [b for b in chosen if b is not None and b.color == color]
    wide, tall = median(b.w for b in sizes), median(b.h for b in sizes)
    boxes = []
    for plate, card in zip(plates, chosen):
        if card is None or card.color != color:
            card = _Blob(color, int(plate.cx - wide / 2), int(plate.y + plate.h - tall), int(wide), int(tall), 0)
        left, top = min(card.x, plate.x), min(card.y, plate.y)
        right, bottom = max(card.x + card.w, plate.x + plate.w), max(card.y + card.h, plate.y + plate.h)
        boxes.append((left, top, right - left, bottom - top))
    for at, (x, y, w, h) in enumerate(boxes):
        for ox, oy, ow, oh in boxes[at + 1:]:
            if min(x + w, ox + ow) - max(x, ox) > .06 * min(w, ow) and min(y + h, oy + oh) - max(y, oy) > .06 * min(h, oh):
                return [], -1  # manchas soltas da mesma cor, não cartões
    return boxes, color


def _side(row: list[_Blob], width: int) -> str:
    """De que lado da oferta o preço fica, pela folga nas beiradas da página."""
    if len(row) == 1:
        return "left" if row[0].cx < .42 * width else "right" if row[0].cx > .58 * width else "center"
    pitch = median(b.cx - a.cx for a, b in zip(row, row[1:]))
    before, after = row[0].x, width - row[-1].x - row[-1].w
    if pitch - median(p.w for p in row) < .16 * pitch:
        return "center"  # a etiqueta já ocupa a largura toda
    return "right" if before - after > .16 * pitch else "left" if after - before > .16 * pitch else "center"


def _open_cells(rows: list[list[_Blob]], width: int, height: int) -> tuple[list[tuple[float, float, float, float]], str]:
    """Sem cartão: cada oferta vai do preço vizinho até o seu, para cima até a fileira anterior."""
    floors = [max(p.y + p.h for p in row) for row in rows]
    pitch = median([b - a for a, b in zip(floors, floors[1:])]) if len(floors) > 1 else height * .42
    votes = Counter()
    for row in rows:
        if len(row) > 1:
            votes[_side(row, width)] += len(row)
    common = votes.most_common(1)[0][0] if votes else ""
    margin, gap = width * .022, width * .008
    cells: list[list[float]] = []
    owners: list[_Blob] = []
    for index, row in enumerate(rows):
        side = _side(row, width) if len(row) > 1 or not common else common
        steps = [b.cx - a.cx for a, b in zip(row, row[1:])]
        step = median(steps) if steps else 0.0
        for spot, plate in enumerate(row):
            before = row[spot - 1] if spot else None
            after = row[spot + 1] if spot + 1 < len(row) else None
            if side == "right":
                right = plate.x + plate.w + gap
                left = before.x + before.w + gap * 2 if before else margin if not step else right - step * 1.18
                left = max(left, right - step * 1.5) if step else left
            elif side == "left":
                left = plate.x - gap
                right = after.x - gap * 2 if after else width - margin if not step else left + step * 1.18
                right = min(right, left + step * 1.5) if step else right
            else:
                half = step / 2 or max(plate.w * .75, width * .30)
                left = max((before.cx + plate.cx) / 2 if before else 0, plate.cx - half * 1.2) + gap
                right = min((after.cx + plate.cx) / 2 if after else width, plate.cx + half * 1.2) - gap
            left, right = max(margin, min(left, plate.x - gap)), min(width - margin, max(right, plate.x + plate.w + gap))
            # Sobe até o preço que estiver acima dela, não até a fileira: destaque alto ocupa duas.
            above = [p for other in rows[:index] for p in other if min(right, p.x + p.w) - max(left, p.x) > .25 * min(p.w, right - left)]
            bottom = max(plate.y + plate.h, floors[index] if len(row) > 2 else 0) + height * .006
            first = max(height * .12, floors[0] - max(1.15 * pitch, plate.h * 2.2))
            top = max(p.y + p.h for p in above) + height * .012 if above else first
            cells.append([left, min(top, plate.y - plate.h * .8), right, bottom])
            owners.append(plate)
    # Quem invade a oferta do lado recua até ela.
    for one, cell in enumerate(cells):
        for two, other in enumerate(cells):
            if one == two or min(cell[3], other[3]) - max(cell[1], other[1]) <= height * .01:
                continue
            if cell[0] < other[2] and cell[2] > other[0]:
                if owners[one].cx > owners[two].cx and owners[one].x >= other[2] - width * .02:
                    cell[0] = max(cell[0], min(other[2] + gap, owners[one].x))
                elif owners[one].cx < owners[two].cx and owners[two].x >= cell[2] - width * .02:
                    other[0] = max(other[0], min(cell[2] + gap, owners[two].x))
    return [(a, max(0.0, b), c - a, d - max(0.0, b)) for a, b, c, d in cells], common


def _shape(price: _Price, image) -> str:
    """Canto reto, arredondado, pílula ou círculo, pelo tanto que falta nos cantos."""
    plate, pixels = price.plate, image.load()
    size = min(plate.w, plate.h)
    if not price.solid or size < 8:
        return "round"
    missing = []
    for fx, fy in ((0, 0), (1, 0), (0, 1), (1, 1)):
        steps = 0
        for step in range(size // 2):
            x = min(image.width - 1, plate.x + (step if not fx else plate.w - 1 - step))
            y = min(image.height - 1, plate.y + (step if not fy else plate.h - 1 - step))
            if _distance(pixels[x, y], price.fill) < 34:
                break
            steps += 1
        missing.append(steps)
    # Na diagonal, um canto de raio r começa a r·0,29 da quina.
    radius = sorted(missing)[1] / .29 / size
    if radius > .34:
        return "circle" if plate.w / plate.h < 1.3 else "pill"
    return "round" if radius > .08 else "box"


def _more_cards(blobs: list[_Blob], boxes, color: int) -> list[tuple[int, int, int, int]]:
    """Cartões iguais aos outros em que o número do preço não foi lido."""
    wide, tall = median(b[2] for b in boxes), median(b[3] for b in boxes)
    extra = []
    for blob in blobs:
        if blob.color != color or abs(blob.w - wide) > .18 * wide or abs(blob.h - tall) > .22 * tall:
            continue
        if all(min(blob.x + blob.w, x + w) - max(blob.x, x) < .1 * wide or min(blob.y + blob.h, y + h) - max(blob.y, y) < .1 * tall
               for x, y, w, h in [*boxes, *extra]):
            extra.append((blob.x, blob.y, blob.w, blob.h))
    return extra


def _backdrop(labels: list[int], colors, cells, width: int, height: int, *, cards: bool, plate) -> list[int]:
    """Cor do fundo e, depois, as outras cores de fora das ofertas."""
    covered = bytearray(width * height)
    top, bottom = min(c[1] for c in cells), max(c[1] + c[3] for c in cells)
    for x, y, w, h in cells:
        for row in range(max(0, int(y)), min(height, int(y + h))):
            a, b = row * width + max(0, int(x)), row * width + min(width, int(x + w))
            if b > a:
                covered[a:b] = b"\1" * (b - a)
    inner = range(int(top) * width, min(len(labels), int(bottom) * width))
    # Com cartões, o fundo é o que sobra entre eles; sem cartões, é o que está atrás dos produtos.
    behind = Counter(labels[at] for at in inner if not (cards and covered[at]) and _distance(colors[labels[at]], plate) > 30)
    if cards and sum(behind.values()) < .015 * len(labels):
        behind = Counter()
    outside = Counter(label for at, label in enumerate(labels) if not covered[at]) or Counter(labels)
    if not cards:  # moldura branca de foto também fica atrás do produto, mas não fora dele
        behind = Counter({label: min(count, 3 * outside[label]) for label, count in behind.most_common(4)})
    first = [label for label, count in behind.most_common(1) if count]
    return first + [label for label, _count in outside.most_common() if label not in first]


def _fallback_cells() -> list[list[float]]:
    return [[.04 + column * .31, .36 + row * .30, .30, .28] for row in range(2) for column in range(3)]


def read_style(path: str | Path) -> dict[str, Any]:
    """Proposta editável; medidas de 0 a 1 em relação à foto."""
    from PIL import ImageFilter
    try:
        picture = _open(path)
    except Exception as exc:
        raise ValueError("Não consegui abrir esta imagem. Use uma foto ou print em JPG ou PNG.") from exc
    if min(picture.size) < 200:
        raise ValueError("A imagem é pequena demais para medir. Use uma foto maior do encarte.")
    ratio = picture.height / picture.width
    if not .5 <= ratio <= 2.6:
        raise ValueError("Recorte a foto para aparecer só uma página do encarte.")
    fine = picture.resize((FINE, round(FINE * ratio)))
    light, dark = _glyphs(fine)
    prices = _prices(light, fine) + _prices(dark, fine)
    prices = _sensible(prices)
    for price in prices:
        _find_plate(price, fine)
    prices += _missing(prices, fine)

    width, height = WIDE, max(60, round(WIDE * ratio))
    small = picture.resize((width, height)).filter(ImageFilter.MedianFilter(3))
    labels, colors = _labels(small)
    found = bool(prices)
    k = width / FINE
    by_plate = {}
    for price in prices:
        p = price.plate
        blob = _Blob(0, round(p.x * k), round(p.y * k), max(1, round(p.w * k)), max(1, round(p.h * k)), 0)
        by_plate[id(blob)] = (blob, price)
    rows = _rows([blob for blob, _price in by_plate.values()]) if found else []
    plates = [plate for row in rows for plate in row][:MAX_CELLS]
    prices = [by_plate[id(plate)][1] for plate in plates]
    blobs = _blobs(labels, width, height, 24) if found else []
    boxes, card = _cards(blobs, plates, width, height) if found else ([], -1)
    side = ""
    if found and not boxes:
        boxes, side = _open_cells(rows, width, height)
        boxes = boxes[:MAX_CELLS]
    read = len(boxes)
    if card >= 0:
        boxes = [*boxes, *_more_cards(blobs, boxes, card)][:MAX_CELLS]
    cells = [[round(x / width, 4), round(y / height, 4), round(w / width, 4), round(h / height, 4)] for x, y, w, h in boxes]
    cells = cells if found else _fallback_cells()

    order = _backdrop(labels, colors, [(x * width, y * height, w * width, h * height) for x, y, w, h in cells], width, height,
                      cards=card >= 0, plate=prices[0].fill if found and prices[0].solid else (-999, -999, -999))
    base = colors[order[0]]
    other = next((colors[i] for i in order[1:6] if _distance(colors[i], base) > 30), None)
    shape, spot, wide, tall = "round", "right", .62, .30
    if found:
        # A cor que mais se repete entre as etiquetas.
        chief = max(prices, key=lambda p: (sum(_distance(p.fill, o.fill) < 36 for o in prices), p.solid, p.size))
        price, ink = chief.fill, chief.ink
        shape = Counter(_shape(item, fine) for item in prices if item.solid).most_common(1)
        shape = shape[0][0] if shape and 2 * sum(item.solid for item in prices) >= len(prices) else "none"
        places = []
        for plate, (x, _y, w, _h) in zip(plates, boxes):
            at = (plate.cx - x) / max(w, 1)
            places.append("left" if at < .40 else "right" if at > .60 else "center")
        spot = side or Counter(places).most_common(1)[0][0]
        wide = median(plate.w / max(box[2], 1) for plate, box in zip(plates, boxes))
        tall = median(plate.h / max(box[3], 1) for plate, box in zip(plates, boxes))
    else:
        vivid = [colors[i] for i, _n in Counter(labels).most_common(12) if _distance(colors[i], base) > 60]
        price = max(vivid, key=_vivid, default=(214, 25, 32))
        ink = (255, 255, 255) if _light(price) < 150 else (20, 20, 20)
    return {
        "found": found, "prices_read": read, "cells": _reading_order(tidy_cells(cells)), "ratio": round(ratio, 4),
        "colors": {
            "background": to_hex(base), "background2": to_hex(other or tuple(v * .72 for v in base)),
            "price": to_hex(price), "price_text": to_hex(ink), "card": to_hex(colors[card]) if card >= 0 else "",
        },
        "palette": [to_hex(colors[i]) for i, _n in Counter(labels).most_common(12)],
        "price": {"shape": shape, "spot": spot, "width": round(min(.96, max(.30, wide)), 3), "height": round(min(.46, max(.16, tall)), 3)},
    }


def tidy_cells(cells: list[list[float]]) -> list[list[float]]:
    """Beiradas quase alinhadas ficam alinhadas e ninguém invade o vizinho."""
    edges = [[x, y, x + w, y + h] for x, y, w, h in cells]
    for side, reach in ((0, .035), (2, .035), (1, .03), (3, .03)):
        order = sorted(range(len(edges)), key=lambda i: edges[i][side])
        group: list[int] = []
        for index in [*order, None]:
            if group and (index is None or edges[index][side] - edges[group[0]][side] > reach):
                middle = median(edges[i][side] for i in group)
                for i in group:
                    edges[i][side] = middle
                group = []
            if index is not None:
                group.append(index)
    _even_columns(edges)
    for one in range(len(edges)):
        for two in range(one + 1, len(edges)):
            a, b = edges[one], edges[two]
            across, down = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
            if across <= 0 or down <= 0:
                continue
            low, high = (0, 2) if across / min(a[2] - a[0], b[2] - b[0]) <= down / min(a[3] - a[1], b[3] - b[1]) else (1, 3)
            first, last = (a, b) if a[low] + a[high] <= b[low] + b[high] else (b, a)
            middle = (first[high] + last[low]) / 2
            if middle - first[low] > .04 and last[high] - middle > .04:
                first[high], last[low] = middle - .004, middle + .004
    return [[round(a, 4), round(b, 4), round(c - a, 4), round(d - b, 4)] for a, b, c, d in edges]


def _even_columns(edges: list[list[float]]) -> None:
    """Fileiras com a mesma quantidade formam colunas: uma beirada mal medida segue as outras."""
    rows: list[list[list[float]]] = []
    for cell in sorted(edges, key=lambda c: c[1] + c[3]):
        if rows and abs(cell[1] + cell[3] - rows[-1][0][1] - rows[-1][0][3]) < .06:
            rows[-1].append(cell)
        else:
            rows.append([cell])
    for amount in {len(row) for row in rows if len(row) > 1}:
        same = [sorted(row, key=lambda c: c[0]) for row in rows if len(row) == amount]
        for column in range(amount) if len(same) > 1 else ():
            cells = [row[column] for row in same]
            for side in (0, 2):
                middle = median(c[side] for c in cells)
                if all(abs(c[side] - middle) < .13 for c in cells):
                    for cell in cells:
                        cell[side] = middle
        if len(same) > 1:
            # Larguras quase iguais ficam iguais, com a mesma folga.
            left, right = same[0][0][0], same[0][-1][2]
            wide = [c[2] - c[0] for c in same[0]]
            if max(wide) - min(wide) < .09 and (right - left) > amount * .1:
                step = (right - left + .012) / amount
                for row in same:
                    for column, cell in enumerate(row):
                        cell[0], cell[2] = left + step * column, left + step * (column + 1) - .012


def _reading_order(cells: list[list[float]]) -> list[list[float]]:
    """De cima para baixo e da esquerda para a direita, como o encarte é lido."""
    rows: list[list[list[float]]] = []
    for cell in sorted(cells, key=lambda c: c[1]):
        if rows and cell[1] - rows[-1][0][1] < .35 * min(cell[3], rows[-1][0][3]):
            rows[-1].append(cell)
        else:
            rows.append([cell])
    return [cell for row in rows for cell in sorted(row, key=lambda c: c[0])]


def _sensible(prices: list[_Price]) -> list[_Price]:
    """Tira repetidos e letreiros: o preço riscado pequeno dentro de outro não é outra oferta."""
    kept: list[_Price] = []
    for price in sorted(prices, key=lambda p: (-p.score, -p.size)):
        if any(_overlap(price.text, other.text) for other in kept):
            continue
        kept.append(price)
    best = max((p.score for p in kept), default=0)
    sure = [p for p in kept if p.score == best and _contrast(p) > 90] if best >= 2 else []
    if not sure:
        return []
    chief = max(sum(_same_look(p, o) for o in sure) for p in sure)
    if chief >= 3 and chief >= .6 * len(sure):  # cinco etiquetas roxas e uma "etiqueta" branca: a branca é um rótulo
        sure = [p for p in sure if sum(_same_look(p, o) for o in sure) > 1]
    common = median(p.size for p in sure)
    return [p for p in kept if p in sure or (
        p.score >= 2 and .34 * common < p.size < 3.2 * common
        and any(_same_look(p, o) for o in sure))]


def _same_look(a: _Price, b: _Price) -> bool:
    return _distance(a.fill, b.fill) < 40 and _distance(a.ink, b.ink) < 60


def _missing(prices: list[_Price], image) -> list[_Price]:
    """Etiqueta no cruzamento de uma fileira com uma coluna, com a mesma cor, mas com o número ilegível."""
    solid = [p for p in prices if p.solid]
    if len(solid) < 3:
        return []
    chief = max(solid, key=lambda p: sum(_same_look(p, o) for o in solid))
    solid = [p for p in solid if _same_look(p, chief)]
    pixels, extra = image.load(), []
    for across, down, edge in ((a, d, e) for a in solid for d in solid for e in ("left", "right")):
        w = min(across.plate.w, down.plate.w)
        x, y, h = across.plate.x if edge == "left" else across.plate.x + across.plate.w - w, down.plate.y, down.plate.h
        known = [p.plate for p in [*prices, *extra]]
        if any(min(x + w * .9, k.x + k.w) > max(x + w * .1, k.x) and min(y + h, k.y + k.h) > max(y, k.y) for k in known):
            continue
        # Preço de um algarismo tem etiqueta mais curta: mede só o lado que está alinhado.
        start, part = (x if edge == "left" else x + round(w * .35)), round(w * .65)
        spots = [(start + part * i // 12, y + h * j // 8) for i in range(1, 12) for j in range(1, 8)]
        spots = [(a, b) for a, b in spots if a < image.width and b < image.height]
        share = sum(_distance(pixels[a, b], chief.fill) < 40 for a, b in spots) / max(len(spots), 1)
        letters = sum(_distance(pixels[a, b], chief.ink) < 70 for a, b in spots) / max(len(spots), 1)
        if share > .42 and letters > .08:
            price = _Price(_Blob(0, start, y, part, h, 0), chief.fill, chief.ink, 1, down.size)
            _find_plate(price, image)
            price.solid = True
            extra.append(price)
    return extra


def _contrast(price: _Price) -> float:
    return abs(_light(price.fill) - _light(price.ink))
