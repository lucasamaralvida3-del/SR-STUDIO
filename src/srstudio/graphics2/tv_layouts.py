"""Layouts do painel: onde fica cada oferta e como ela é desenhada.

O vídeo só precisa de uma ``Scene``: fundo, e para cada oferta três camadas (cartão, foto e
preço). Por isso qualquer layout daqui funciona com qualquer estilo de animação, e a imagem
parada sai do mesmo desenho. Medidas em pontos do painel (5760 x 1080); ``k`` converte para
o tamanho em que se está desenhando.

``cartoes`` é a grade original, montada pelo motor do encarte; as outras são desenhadas aqui,
com o produto recortado, sem quadro branco em volta.
"""
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .model import Rect
from .tv_motion import _round_mask, light_of, mix, rgb
from .tv_seal import readable, seal
from .tv_type import info_pill, price_block, promo_plate, text_block
from .wall_export import ART_W, HEIGHT, HERO, SEAL, SHARE, TV, Piece, Scene, art_places, cells

BADGE = 430.0  # largura do selo quando a página da arte não aparece
PAD = 26  # o desenho pode passar esse tanto do lugar da oferta
YELLOW = "#FFD23F"
FEW = 2  # até aqui a tela não usa a grade do layout


@dataclass(frozen=True, slots=True)
class Spot:
    """Lugar de uma oferta. ``item`` é o número dela na tela; ``turn`` conta os lugares, para alternar o desenho."""

    item: int
    rect: Rect
    kind: str = "cell"  # cell, hero, big ou price
    turn: int = 0


@dataclass(slots=True)
class Plan:
    spots: list[Spot]
    arts: list[int] = field(default_factory=lambda: [0])  # onde a página da campanha aparece


@dataclass(frozen=True, slots=True)
class Layout:
    label: str
    detail: str
    most: int
    plan: Callable[[int], Plan]
    draw: Callable[[Sheet, Spot, Offer], None] | None = None
    back: Callable[[Kit, Any, Plan], None] | None = None
    framed: bool = False  # a oferta é um bloco cheio: pode virar como carta
    belt: bool = False  # o lugar comum serve para a esteira


@dataclass(slots=True)
class Offer:
    texts: dict[str, str]
    photo: Any  # recorte do produto, sem sobra em volta, ou None


# --------------------------------------------------------------------------
# Ferramentas de desenho
# --------------------------------------------------------------------------
class Kit:
    """Cores da campanha e formas, na escala do desenho."""

    def __init__(self, k: float, color: str) -> None:
        color = readable(color, "#FFFFFF", 4.2)  # dourado, amarelo e bege claros descem até o nome branco e o preço amarelo aparecerem
        self.k, self.color, self.ink = k, color, "#FFFFFF"
        self.deep, self.bright = mix(color, "#000000", .45), readable(mix(color, "#FFFFFF", .13), "#FFFFFF", 3.7)
        self.accent = YELLOW
        self.digits = readable(color, YELLOW, 6.0) if light_of(color) < 100 else "#1A1208"

    def px(self, value: float) -> int:
        return max(1, round(value * self.k))

    def paint(self, mask, fill: str):
        from PIL import Image
        image = Image.new("RGBA", mask.size, fill)
        image.putalpha(mask)
        return image

    def round(self, w: float, h: float, radius: float, fill: str, *, edge: str = "", line: float = 8):
        image = self.paint(_round_mask(self.px(w), self.px(h), self.px(radius), self.px(radius)), edge or fill)
        if edge:
            inner = self.paint(_round_mask(self.px(w - 2 * line), self.px(h - 2 * line), self.px(radius - line), self.px(radius - line)), fill)
            image.alpha_composite(inner, (self.px(line), self.px(line)))
        return image

    def shape(self, w: float, h: float, points: list[tuple[float, float]], fill: str):
        """Polígono de borda lisa."""
        from PIL import Image, ImageDraw
        mask = Image.new("L", (self.px(w) * 3, self.px(h) * 3), 0)
        ImageDraw.Draw(mask).polygon([(x * self.k * 3, y * self.k * 3) for x, y in points], fill=255)
        return self.paint(mask.resize((self.px(w), self.px(h)), Image.Resampling.LANCZOS), fill)

    def disc(self, d: float, fill: str):
        from PIL import Image, ImageDraw
        side = self.px(d)
        mask = Image.new("L", (side * 3, side * 3), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, side * 3 - 1, side * 3 - 1), fill=255)
        return self.paint(mask.resize((side, side), Image.Resampling.LANCZOS), fill)

    def star(self, d: float, fill: str, *, points: int = 18, depth: float = .13, turn: float = 0.0):
        ring = []
        for index in range(points * 2):
            reach, angle = d / 2 * (1 if index % 2 == 0 else 1 - depth), math.pi * index / points + turn
            ring.append((d / 2 + reach * math.cos(angle), d / 2 + reach * math.sin(angle)))
        return self.shape(d, d, ring, fill)

    def name(self, text: str, w: float, h: float, color: str = "", *, lines: int = 2, align: str = "center", biggest: float = 0, shadow: bool = True):
        image = text_block(text, w * self.k, h * self.k, color or self.ink, biggest=(biggest or h) * self.k, lines=lines, align=align)
        return self.lift(image, 5, .55) if shadow else image

    def price(self, texts: dict[str, str], w: float, h: float, color: str, *, shadow: bool = False):
        image = price_block(texts, w * self.k, h * self.k, color)
        return self.lift(image, 6, .6) if shadow else image

    def plate(self, texts: dict[str, str], h: float, fill: str, ink: str, *, edge: str = "", radius: float = .30):
        """Plaquinha "NA PROMOÇÃO" do encarte, na forma e nas cores do preço do layout. ``None`` sem segundo preço."""
        image = promo_plate(texts, h * self.k, fill, ink, edge=edge, radius=radius)
        return None if image is None else self.lift(image, 7, .5)

    def info(self, texts: dict[str, str], row: float, fill: str, ink: str, *, edge: str = "", w: float = 0.0, one_line: bool = False):
        """Selo "NO CLUBE SR" e limite por CPF do encarte. ``None`` sem nenhum dos dois."""
        image = info_pill(texts, row * self.k, fill, ink, edge=edge, width=w * self.k, one_line=one_line)
        return None if image is None else self.lift(image, 5, .45)

    def mini_star(self, texts: dict[str, str], d: float, fill: str, ink: str):
        """O segundo preço numa estrela menor, como a do layout."""
        from PIL import Image
        if not texts.get("promo"):
            return None
        whole, _comma, cents = texts["promo"].partition(",")
        mini = {"currency": "R$", "integer": whole, "cents": f",{cents}" if cents else "", "unit": texts.get("promo_unit") or "CADA"}
        star = self.star(d, fill, points=14, depth=.15)
        label = text_block("NA PROMOÇÃO", d * .52 * self.k, d * .11 * self.k, ink, biggest=d * .12 * self.k, lines=1)
        digits = price_block(mini, d * .60 * self.k, d * .26 * self.k, ink)
        star.alpha_composite(label, ((star.width - label.width) // 2, round(star.height * .25)))
        star.alpha_composite(digits, ((star.width - digits.width) // 2, round(star.height * .41)))
        return self.lift(star, 8, .5) if isinstance(star, Image.Image) else None

    def lift(self, image, reach: float, strength: float, *, down: float = .6):
        """A figura com a sombra embaixo. A folga em volta é igual dos dois lados: o centro não muda."""
        from PIL import Image, ImageFilter
        margin = self.px(reach * 3)
        size = (image.width + 2 * margin, image.height + 2 * margin)
        alpha = Image.new("L", size, 0)
        alpha.paste(image.getchannel("A"), (margin, margin + self.px(reach * down)))
        alpha = alpha.filter(ImageFilter.GaussianBlur(max(.6, reach * self.k))).point(lambda v: round(v * strength))
        whole = Image.new("RGBA", size, (0, 0, 0, 0))
        whole.putalpha(alpha)
        whole.alpha_composite(image, (margin, margin))
        return whole


class Sheet:
    """As três camadas de uma oferta. As posições são do painel; o que passar da TV é cortado."""

    def __init__(self, kit: Kit, rect: Rect) -> None:
        from PIL import Image
        self.kit, self.rect = kit, rect
        screen = min(2, int((rect.x + rect.width / 2) // TV))
        self.left, self.top = max(screen * TV, rect.x - PAD), max(0.0, rect.y - PAD)
        right, bottom = min((screen + 1) * TV, rect.right + PAD), min(HEIGHT, rect.bottom + PAD)
        k = kit.k
        self.box = (round(self.left * k), round(self.top * k), round(right * k), round(bottom * k))
        size = (max(1, self.box[2] - self.box[0]), max(1, self.box[3] - self.box[1]))
        self.card, self.photo, self.price = (Image.new("RGBA", size, (0, 0, 0, 0)) for _ in range(3))

    def put(self, layer, image, x: float, y: float, *, ax: float = .5, ay: float = .5, angle: float = 0.0) -> None:
        """``ax`` e ``ay``: que ponto da figura fica em (x, y): 0 começo, .5 meio, 1 fim."""
        from PIL import Image
        if image is None:
            return
        if angle:
            image = image.rotate(angle, Image.Resampling.BICUBIC, expand=True)
        left = round(x * self.kit.k - image.width * ax) - self.box[0]
        top = round(y * self.kit.k - image.height * ay) - self.box[1]
        crop = (max(0, -left), max(0, -top), min(image.width, layer.width - left), min(image.height, layer.height - top))
        if crop[2] > crop[0] and crop[3] > crop[1]:
            layer.alpha_composite(image.crop(crop), (left + crop[0], top + crop[1]))

    def add(self, image, x: float, y: float, *, ax: float = .5, ay: float = .5) -> Rect | None:
        """Põe na camada do preço e devolve o espaço ocupado (em pontos do painel)."""
        if image is None:
            return None
        self.put(self.price, image, x, y, ax=ax, ay=ay)
        w, h = image.width / self.kit.k, image.height / self.kit.k
        return Rect(x - w * ax, y - h * ay, w, h)

    def product(self, offer: Offer, area: Rect, *, ay: float = .5, angle: float = 0.0, shadow: float = .5) -> Rect | None:
        """Produto do maior tamanho que couber na área, com sombra. Devolve o espaço que ele ocupou."""
        from PIL import Image
        photo = offer.photo
        if photo is None:
            return None
        scale = min(area.width * self.kit.k / photo.width, area.height * self.kit.k / photo.height)
        image = photo.resize((max(1, round(photo.width * scale)), max(1, round(photo.height * scale))), Image.Resampling.LANCZOS)
        wide, tall = image.width / self.kit.k, image.height / self.kit.k
        image = self.kit.lift(image, 11, shadow, down=1.1)
        x, y = area.x + area.width / 2, area.y + (area.height - tall) * ay + tall / 2
        self.put(self.photo, image, x, y, angle=angle)
        return Rect(x - wide / 2, y - tall / 2, wide, tall)


# --------------------------------------------------------------------------
# Distribuição
# --------------------------------------------------------------------------
def _spread(others: int, caps: tuple[int, int, int]) -> tuple[int, int, int]:
    """Quantas ofertas em cada TV além do destaque: enche por igual, e nenhuma TV fica vazia."""
    if others <= 2:
        return SHARE[others]
    amounts = [1, 1, 1]
    for _ in range(others - 3):
        free = [i for i in range(3) if amounts[i] < caps[i]]
        place = min(free, key=lambda i: (amounts[i] / caps[i], i == 0))
        amounts[place] += 1
    return tuple(amounts)  # type: ignore[return-value]


def _heroes(others: int) -> list[Spot]:
    return [Spot(0, Rect(x + HERO.x, HERO.y, HERO.width, HERO.height), "hero", 0) for x in art_places(others)]


def plan_cells(count: int) -> Plan:
    """Os lugares da grade original: até quatro ofertas por TV."""
    others = count - 1
    return Plan([*_heroes(others), *(Spot(i + 1, cell, "cell", i) for i, cell in enumerate(cells(others)))], art_places(others))


def _region(screen: int) -> tuple[float, float]:
    """Espaço livre de uma TV: a primeira divide com a arte."""
    return (ART_W, TV - ART_W) if screen == 0 else (screen * TV, TV)


def _split(caps: tuple[int, int, int], place: Callable[[int, float, float, int], list[Rect]]) -> Callable[[int], Plan]:
    """Plano em que cada TV é dividida por ``place(tv, esquerda, largura, quantidade)``."""
    def plan(count: int) -> Plan:
        others = count - 1
        spots, item = _heroes(others), 1
        for screen, amount in enumerate(_spread(others, caps)):
            if not amount:
                continue
            for rect in place(screen, *_region(screen), amount):
                spots.append(Spot(item, rect, "cell", item - 1))
                item += 1
        return Plan(spots, art_places(others))
    return plan


def _columns(_screen: int, left: float, width: float, amount: int) -> list[Rect]:
    return [Rect(left + width * i / amount, 0, width / amount, HEIGHT) for i in range(amount)]


def _rows(_screen: int, left: float, width: float, amount: int) -> list[Rect]:
    height = min(340.0, (HEIGHT - 40) / amount)
    top = (HEIGHT - height * amount) / 2
    return [Rect(left + 36, top + height * i, width - 72, height) for i in range(amount)]


def _blocks(screen: int, left: float, width: float, amount: int) -> list[Rect]:
    """Blocos encostados: um grande e os outros empilhados, trocando de lado na última TV."""
    if amount == 1:
        return [Rect(left, 0, width, HEIGHT)]
    if amount == 2:
        return [Rect(left, HEIGHT / 2 * i, width, HEIGHT / 2) for i in range(2)] if screen == 0 else _columns(screen, left, width, 2)
    big, stack = 1060.0, width - 1060.0
    side = [Rect(0, HEIGHT * i / (amount - 1), stack, HEIGHT / (amount - 1)) for i in range(amount - 1)]
    if screen == 2:
        return [Rect(left + stack, 0, big, HEIGHT), *(Rect(left, r.y, r.width, r.height) for r in side)]
    return [Rect(left, 0, big, HEIGHT), *(Rect(left + big, r.y, r.width, r.height) for r in side)]


def _plan_full(count: int) -> Plan:
    """Uma oferta por TV. Com menos de três, elas se repetem."""
    return Plan([Spot(i % count, Rect(i * TV, 0, TV, HEIGHT), "big", i) for i in range(3)], [])


def _plan_few(count: int) -> Plan:
    """Uma ou duas ofertas, em qualquer layout: a arte em uma TV só e cada oferta com uma TV inteira.

    Sozinha, a oferta ganha a TV do produto e a TV do preço, em vez de a mesma arte três vezes.
    """
    left = (TV - ART_W) // 2
    second = Spot(1, Rect(2 * TV, 0, TV, HEIGHT), "big", 2) if count == 2 else Spot(0, Rect(2 * TV, 0, TV, HEIGHT), "price", 2)
    return Plan([Spot(0, Rect(left + HERO.x, HERO.y, HERO.width, HERO.height), "hero", 0), Spot(0, Rect(TV, 0, TV, HEIGHT), "big", 1), second], [left])


def _plan_center(count: int) -> Plan:
    """O destaque toma a TV do meio; a arte fica na primeira, com outra oferta no lugar dele."""
    others = count - 1
    spots = [Spot(0, Rect(TV, 0, TV, HEIGHT), "big", 0)]
    if others == 0:
        return Plan(spots, [(TV - ART_W) // 2, 2 * TV + (TV - ART_W) // 2])
    if others == 1:
        return Plan([*spots, Spot(1, Rect(2 * TV, 0, TV, HEIGHT), "big", 1)], [(TV - ART_W) // 2])
    first = 3 if others >= 6 else 2 if others >= 4 else 1
    spots.append(Spot(1, Rect(HERO.x, HERO.y, HERO.width, HERO.height), "hero", 0))
    grid = {1: [cells(3)[0]], 2: cells(4)[:2]}.get(first - 1, [])
    rest = others - first
    arts = [0] if grid else [(TV - ART_W) // 2]
    if not grid:
        spots[1] = Spot(1, Rect(arts[0] + HERO.x, HERO.y, HERO.width, HERO.height), "hero", 0)
    last = [c for c in cells({1: 1, 2: 4, 3: 7, 4: 9}[rest]) if c.x >= 2 * TV] if rest != 1 else [Rect(2 * TV, 0, TV, HEIGHT)]
    if rest == 2:
        last = [c for c in cells(5) if c.x >= 2 * TV]
    for rect in (*grid, *last):
        spots.append(Spot(len(spots), rect, "big" if rect.width == TV else "cell", len(spots) - 2))
    return Plan(spots, arts)


# --------------------------------------------------------------------------
# Desenho de cada layout
# --------------------------------------------------------------------------
def _hero(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Destaque em cima da arte: nome em uma faixa da campanha, produto solto e preço amarelo."""
    kit, r = sheet.kit, spot.rect
    tape = kit.round(r.width, 92, 16, kit.color, edge=kit.accent, line=4)
    sheet.put(sheet.card, kit.lift(tape, 8, .5), r.x + r.width / 2, r.y + 46)
    sheet.put(sheet.card, kit.name(offer.texts["name"], r.width - 60, 64, "#FFFFFF", lines=1, biggest=76, shadow=False), r.x + r.width / 2, r.y + 46)
    sheet.product(offer, Rect(r.x + 6, r.y + 104, r.width - 12, r.height - 112))
    _pill(sheet, offer, r.right + 4, r.bottom + 4, 400, 186, limit=r.x - 6)


def _pill(sheet: Sheet, offer: Offer, right: float, bottom: float, w: float, h: float, *, fill: str = "", ink: str = "", limit: float | None = None) -> float:
    """Etiqueta de preço cheia, presa pelo canto de baixo à direita. Devolve onde ela começa, em cima.

    ``limit``: onde a plaquinha da promoção pode chegar à esquerda; sem lugar, o conjunto encolhe por igual.
    """
    kit = sheet.kit
    if limit is not None:
        room = max(1.0, right - limit)
        for _ in range(3):  # a letra anda de ponto em ponto: a segunda medida acerta a sobra
            need = _group_width(kit, offer, w, h)
            if need <= room:
                break
            w, h = w * room / need * .995, h * room / need * .995
    digits = kit.price(offer.texts, w - h * .30, h * .70, ink or kit.digits)
    wide = digits.width / kit.k + h * .30
    sheet.put(sheet.price, kit.lift(kit.round(wide, h, h * .20, fill or kit.accent), 9, .55), right - wide / 2, bottom - h / 2)
    sheet.put(sheet.price, digits, right - wide / 2, bottom - h / 2 + h * .02)
    # Como no encarte: a plaquinha da promoção colada ao lado e o selo do Clube e do limite logo acima.
    paint, text = fill or kit.accent, ink or kit.digits
    sheet.add(kit.plate(offer.texts, h * .74, paint, text), right - wide + 6, bottom, ax=1.0, ay=1.0)
    info = sheet.add(kit.info(offer.texts, h * .27, paint, text, w=wide * 1.35), right, bottom - h - 6, ax=1.0, ay=1.0)
    return info.y if info is not None else bottom - h


def _group_width(kit: Kit, offer: Offer, w: float, h: float) -> float:
    """Largura do preço com a plaquinha da promoção ao lado."""
    plate = kit.plate(offer.texts, h * .74, kit.accent, kit.digits)
    return _pill_width(kit, offer, w, h) + (plate.width / kit.k - 6 if plate is not None else 0)


def _big(sheet: Sheet, spot: Spot, offer: Offer, *, start: float = 24) -> None:
    """Uma oferta na TV inteira: o produto enche a tela, com nome e preço na base."""
    kit, r = sheet.kit, spot.rect
    sheet.product(offer, Rect(r.x + start, 18, r.width - start - 24, 816), ay=.45, shadow=.6)
    # O nome não passa por baixo do preço nem da plaquinha da promoção.
    wide = kit.price(offer.texts, 760 - 292 * .30, 292 * .70, kit.digits).width / kit.k + 292 * .30
    plate = kit.plate(offer.texts, 292 * .74, kit.accent, kit.digits)
    room = r.right - 44 - wide - (plate.width / kit.k - 6 if plate is not None else 0) - (r.x + 56) - 30
    sheet.put(sheet.card, kit.name(offer.texts["name"], min(r.width * .56, room), 190, lines=2, align="left", biggest=170), r.x + 56, 952, ax=0)
    _pill(sheet, offer, r.right - 44, HEIGHT - 36, 760, 292)


def _shout(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """O preço na TV inteira, para ler do outro lado da loja: nome em cima, preço no meio, Clube e limite embaixo."""
    kit, r = sheet.kit, spot.rect
    middle = r.x + r.width / 2
    name = kit.name(offer.texts["name"], r.width - 240, 232, "#FFFFFF", lines=2, biggest=170, shadow=False)
    tape = kit.round(name.width / kit.k + 110, name.height / kit.k + 56, 26, kit.color, edge=kit.accent, line=5)
    sheet.put(sheet.card, kit.lift(tape, 9, .5), middle, 176)
    sheet.put(sheet.card, name, middle, 176)
    plate = kit.plate(offer.texts, 250, kit.color, "#FFFFFF", edge=kit.accent)
    info = kit.info(offer.texts, 74, kit.accent, kit.digits, w=r.width - 700 if plate is not None else r.width - 200)
    under = plate is not None or info is not None
    tall = 440.0 if under else 560.0
    digits = kit.price(offer.texts, r.width - 300, tall * .74, kit.digits)
    wide, y = digits.width / kit.k + tall * .34, 340 + tall / 2 + (0 if under else 30)
    sheet.put(sheet.price, kit.lift(kit.round(wide, tall, tall * .16, kit.accent), 14, .55), middle, y)
    sheet.put(sheet.price, digits, middle, y + tall * .02)
    below, gap = [image for image in (plate, info) if image is not None], 40.0
    x = middle - (sum(image.width / kit.k for image in below) + gap * (len(below) - 1)) / 2
    for image in below:
        sheet.put(sheet.price, image, x, 928, ax=0)
        x += image.width / kit.k + gap


def draw_free(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Produto solto no fundo, um mais alto e outro mais baixo, com o nome em cima."""
    if spot.kind != "cell":
        return (_hero if spot.kind == "hero" else _big)(sheet, spot, offer)
    kit, r = sheet.kit, spot.rect
    tall = r.height > 700
    head = 150 if tall else 80
    sway = 0 if tall else (-9 if spot.turn % 2 else 9)
    sheet.put(sheet.card, kit.name(offer.texts["name"], r.width - 30, head * .86, lines=2 if tall else 1, biggest=96 if tall else 72), r.x + r.width / 2, r.y + head / 2 + sway)
    sheet.product(offer, Rect(r.x + 4, r.y + head + sway, r.width - (8 if tall else 120), r.height - head - (150 if tall else 0) - sway))
    _pill(sheet, offer, r.right - 4, r.bottom + 4, 620 if tall else 430, 250 if tall else 176, limit=r.x + 4)
    return None


SHELF = 128


def draw_shelf(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Produto em pé na prateleira, com a etiqueta na frente dela."""
    if spot.kind != "cell":
        return (_hero if spot.kind == "hero" else _big)(sheet, spot, offer)
    kit, r = sheet.kit, spot.rect
    floor = _floor(r)
    sheet.product(offer, Rect(r.x + 16, r.y - 12, r.width - 32, floor - r.y + 14), ay=1.0, shadow=.65)
    wide = min(400.0, r.width * .44)
    sheet.put(sheet.card, kit.name(offer.texts["name"], r.width - wide - 56, SHELF * .72, "#FFFFFF", lines=2, align="left", biggest=78), r.x + 18, floor + SHELF / 2 + 3, ax=0)
    # A plaquinha da promoção fica em pé na prateleira, no canto, e o selo em cima da etiqueta de preço.
    info = sheet.add(kit.info(offer.texts, SHELF * .34, "#FFFFFF", kit.digits, edge=kit.accent, w=wide + 60, one_line=True), r.right - 8, floor - 14, ax=1.0, ay=1.0)
    sheet.add(kit.plate(offer.texts, SHELF * 1.05, "#FFFFFF", kit.digits, edge=kit.accent, radius=.10), r.right - 8, (info.y if info else floor - 14) - 6, ax=1.0, ay=1.0)
    tag = kit.round(wide, SHELF + 24, 12, "#FFFFFF", edge=kit.accent, line=7)
    sheet.put(sheet.price, kit.lift(tag, 8, .55), r.right - wide / 2 - 8, floor + SHELF / 2 + 4)
    sheet.put(sheet.price, kit.price(offer.texts, wide - 40, SHELF * .86, kit.digits), r.right - wide / 2 - 8, floor + SHELF / 2 + 5)
    return None


def _floor(r: Rect) -> float:
    return min(r.bottom - SHELF + 8, HEIGHT - SHELF - 30)


def back_shelf(kit: Kit, base, plan: Plan) -> None:
    """As prateleiras atravessam a TV; cada fileira de ofertas tem a sua."""
    seen = set()
    for spot in plan.spots:
        if spot.kind != "cell":
            continue
        screen, floor = int(spot.rect.x // TV), _floor(spot.rect)
        if (screen, round(floor)) in seen:
            continue
        seen.add((screen, round(floor)))
        left, width = _region(screen) if 0 in plan.arts else (screen * TV, TV)
        top = kit.round(width, 16, 1, mix(kit.bright, "#FFFFFF", .35))
        front = _fade(kit, width, SHELF, mix(kit.color, "#FFFFFF", .10), mix(kit.color, "#000000", .38))
        dark = _fade(kit, width, 60, "#000000", "#000000", 120, 0)
        for image, y in ((top, floor - 14), (front, floor), (dark, floor + SHELF)):
            base.paste(image, (round(left * kit.k), round(y * kit.k)), image)


def _fade(kit: Kit, w: float, h: float, start: str, end: str, a: int = 255, b: int = 255):
    """Degradê de cima para baixo, de cor e de transparência."""
    from PIL import Image
    ramp = Image.linear_gradient("L").resize((kit.px(w), kit.px(h)))
    image = Image.composite(Image.new("RGB", ramp.size, end), Image.new("RGB", ramp.size, start), ramp).convert("RGBA")
    image.putalpha(ramp.point(lambda v: round(a + (b - a) * v / 255)))
    return image


def draw_stripe(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Coluna da altura da TV: nome, produto e preço, um embaixo do outro."""
    if spot.kind != "cell":
        return (_hero if spot.kind == "hero" else _big)(sheet, spot, offer)
    kit, r = sheet.kit, spot.rect
    middle = r.x + r.width / 2
    sheet.put(sheet.card, kit.name(offer.texts["name"], r.width - 150, 190, "#FFFFFF", lines=3, biggest=112), middle, 138)
    digits = kit.price(offer.texts, min(r.width - 110, 760), 190, kit.accent, shadow=True)
    top = 916 - digits.height / kit.k / 2
    info = kit.info(offer.texts, 46, kit.accent, kit.color, w=r.width - 60, one_line=True)
    lift = info.height / kit.k + 6 if info is not None else 0.0
    # A foto continua grande: o selo fica logo acima do preço e a plaquinha da promoção no canto de baixo da foto.
    place = sheet.product(offer, Rect(r.x + 14, 246, r.width - 28, 540 - lift))
    sheet.put(sheet.price, digits, middle, 916)
    sheet.add(info, middle, top + 10, ay=1.0)
    bottom = top + 10 - lift - 4
    right = min(r.right - 18, (place.right + 70) if place else r.right - 18)
    sheet.add(kit.plate(offer.texts, 140, kit.accent, kit.color), right, bottom, ax=1.0, ay=1.0)
    return None


def back_stripe(kit: Kit, base, plan: Plan) -> None:
    """Faixas inclinadas: só as divisões de dentro da TV são tortas, as das pontas são retas."""
    columns = [spot.rect for spot in plan.spots if spot.kind == "cell"]
    lean = 54.0
    for place, r in enumerate(columns):
        screen = int(r.x // TV)
        start, end = _region(screen) if 0 in plan.arts else (screen * TV, TV)
        a = 0.0 if r.x <= start + 1 else lean
        b = 0.0 if r.right >= start + end - 1 else lean
        tone = (kit.color, kit.bright, kit.deep)[place % 3]
        image = kit.shape(r.width + 2 * lean, HEIGHT, [(lean + a, 0), (lean + r.width + b, 0), (lean + r.width - b, HEIGHT), (lean - a, HEIGHT)], tone)
        base.paste(image, (round((r.x - lean) * kit.k), 0), image)
        if b:
            line = kit.shape(2 * lean + 10, HEIGHT, [(2 * lean, 0), (2 * lean + 7, 0), (7, HEIGHT), (0, HEIGHT)], kit.accent)
            base.paste(line, (round((r.right - lean) * kit.k), 0), line)


def draw_disc(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Produto saindo de um disco colorido, com nome e preço ao lado."""
    if spot.kind != "cell":
        return (_hero if spot.kind == "hero" else _big)(sheet, spot, offer)
    kit, r = sheet.kit, spot.rect
    tall = r.height > 700
    d = min(r.width * .86, 640) if tall else min(r.height * .90, r.width * .50)
    cx, cy = (r.x + r.width / 2, r.y + 340) if tall else (r.x + d / 2 + 18, r.y + r.height / 2)
    for size, tone in ((d, kit.accent), (d - 18, kit.bright if spot.turn % 2 else mix(kit.color, kit.accent, .18))):
        sheet.put(sheet.card, kit.disc(size, tone), cx, cy)
    sheet.product(offer, Rect(cx - d * .56, cy - d * .46, d * 1.12, d * .92))
    if offer.texts.get("promo"):  # o segundo preço num disco menor, encostado no grande
        small = d * .40
        whole, _comma, cents = offer.texts["promo"].partition(",")
        mini = {"currency": "R$", "integer": whole, "cents": f",{cents}" if cents else "", "unit": offer.texts.get("promo_unit") or "CADA"}
        disc = kit.disc(small, kit.accent)
        disc.alpha_composite(kit.disc(small - 10, kit.deep), (kit.px(5), kit.px(5)))
        label = text_block("NA PROMOÇÃO", small * .66 * kit.k, small * .13 * kit.k, "#FFFFFF", biggest=small * .14 * kit.k, lines=1)
        digits = price_block(mini, small * .74 * kit.k, small * .30 * kit.k, kit.accent)
        disc.alpha_composite(label, ((disc.width - label.width) // 2, round(disc.height * .24)))
        disc.alpha_composite(digits, ((disc.width - digits.width) // 2, round(disc.height * .40)))
        sheet.add(kit.lift(disc, 7, .5), cx + d * .36, cy + d * .30)
    info = kit.info(offer.texts, 46, kit.deep, kit.accent, edge=kit.accent, w=d * 1.1, one_line=not tall)
    if tall:
        sheet.put(sheet.card, kit.name(offer.texts["name"], r.width - 40, 112, lines=2, biggest=98), cx, r.y + 736)
        sheet.put(sheet.price, kit.price(offer.texts, r.width - 120, 160, kit.accent, shadow=True), cx, r.y + 920)
        sheet.add(info, cx, cy - d / 2 + 6, ay=0.0)
    else:
        left = cx + d * .60
        width = r.right - left
        sheet.put(sheet.card, kit.name(offer.texts["name"], width - 34, 190, lines=3, align="left", biggest=84), left, r.y + 132, ax=0)
        sheet.put(sheet.price, kit.price(offer.texts, width - 6, 158, kit.accent, shadow=True), left - 4, r.y + 340, ax=0)
        sheet.add(info, cx, cy - d / 2 + 4, ay=0.0)
    return None


def draw_table(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Linha da tabela: produto pequeno, nome e preço bem grande, tudo na mesma altura."""
    if spot.kind != "cell":
        return (_hero if spot.kind == "hero" else _big)(sheet, spot, offer)
    kit, r = sheet.kit, spot.rect
    middle, narrow = r.y + r.height / 2, r.width < 1200
    strip = kit.round(r.width, r.height - 14, 22, kit.color if spot.turn % 2 else kit.bright)
    sheet.put(sheet.card, strip, r.x + r.width / 2, middle)
    crowded = bool(offer.texts.get("promo")) and not narrow  # dois preços na linha: a foto cede lugar para o nome
    photo = min(r.height * (1.2 if crowded else 1.5), r.width * (.46 if narrow else .30))
    sheet.product(offer, Rect(r.x + 14, r.y - 2, photo, r.height + 4), shadow=.45)
    if narrow:  # ao lado da arte falta largura: o nome fica em cima do preço
        left = r.x + photo + 36
        space = r.right - 26 - left
        sheet.put(sheet.card, kit.name(offer.texts["name"], space, r.height * .34, "#FFFFFF", lines=2, align="left", biggest=88, shadow=False), left, r.y + r.height * .28, ax=0)
        digits = kit.price(offer.texts, space, r.height * .36, kit.accent)
        sheet.put(sheet.price, digits, left, r.y + r.height * .68, ax=0)
        # Sem largura sobrando: a plaquinha e o selo ficam na base da foto.
        at = sheet.add(kit.plate(offer.texts, r.height * .40, kit.accent, kit.color), r.x + 14 + photo, r.bottom - 6, ax=1.0, ay=1.0)
        sheet.add(kit.info(offer.texts, r.height * .17, kit.accent, kit.color, w=photo), r.x + 14 + photo / 2, (at.y - 4) if at else r.bottom - 6, ay=1.0)
        return None
    digits = kit.price(offer.texts, r.width * (.28 if crowded else .31), r.height * .56, kit.accent)
    plate = sheet.add(kit.plate(offer.texts, r.height * (.54 if crowded else .62), kit.accent, kit.color), r.right - 30 - digits.width / kit.k - 18, middle, ax=1.0)
    space = r.width - photo - (r.right - plate.x if plate else digits.width / kit.k + 30) - 70
    left = r.x + photo + 34
    # O selo do Clube e do limite fica embaixo do nome: ao lado dele, com dois preços, o nome sumia.
    info = kit.info(offer.texts, r.height * .19, kit.accent, kit.color, w=space, one_line=True)
    tall = info.height / kit.k if info is not None else 0.0
    name = kit.name(offer.texts["name"], space, r.height * (.44 if info is not None else .58), "#FFFFFF", lines=3 if crowded else 2, align="left", biggest=104, shadow=False)
    sheet.put(sheet.card, name, left, middle - (tall / 2 + 4 if info is not None else 0), ax=0)
    sheet.add(info, left - 6, middle + name.height / kit.k / 2 + 4, ax=0)
    sheet.put(sheet.price, digits, r.right - 30, middle, ax=1)
    return None


def draw_block(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Bloco de cor encostado nos outros, sem moldura: o produto ocupa o bloco."""
    if spot.kind != "cell":
        return (_hero if spot.kind == "hero" else _big)(sheet, spot, offer)
    kit, r = sheet.kit, spot.rect
    big = r.width > 1000 and r.height > 700
    tone = (kit.bright, kit.color, kit.accent, kit.deep)[spot.turn % 4]
    light = light_of(tone) > 150
    ink = kit.digits if light else "#FFFFFF"
    sheet.put(sheet.card, kit.round(r.width, r.height, 1, tone), r.x + r.width / 2, r.y + r.height / 2)
    head = 150 if big else 84
    sheet.product(offer, Rect(r.x + 18, r.y + head + 6, r.width - 36, r.height - head - (150 if big else 26)))
    sheet.put(sheet.card, kit.name(offer.texts["name"], r.width - 60, head * .80, ink, lines=2 if big else 1, align="left", biggest=110 if big else 72, shadow=False), r.x + 30, r.y + head / 2 + 8, ax=0)
    fill, text = (kit.color, "#FFFFFF") if light else (kit.accent, kit.digits)
    _pill(sheet, offer, r.right - 22, r.bottom - 20, 620 if big else 400, 236 if big else 160, fill=fill, ink=text, limit=r.x + 14)
    return None


def draw_pair(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Meia TV para cada oferta: produto grande, preço em um estouro e o nome na base."""
    if spot.kind != "cell":
        return (_hero if spot.kind == "hero" else _big)(sheet, spot, offer)
    kit, r = sheet.kit, spot.rect
    middle = r.x + r.width / 2
    place = sheet.product(offer, Rect(r.x + 14, 250, r.width - 28, 600), shadow=.6)
    band = kit.round(r.width - 36, 158, 26, kit.color, edge=kit.accent, line=5)
    sheet.put(sheet.card, kit.lift(band, 9, .5), middle, 960)
    sheet.put(sheet.card, kit.name(offer.texts["name"], r.width - 100, 118, "#FFFFFF", lines=2, biggest=100, shadow=False), middle, 960)
    d = 380.0
    x = r.right - d / 2 - 14
    y = max(d / 2 + 12, min(260.0, (place.y if place else 300) + 10))
    _star(sheet, offer, x, y, d)
    sheet.add(kit.mini_star(offer.texts, d * .50, kit.accent, kit.digits), x - d * .62, y + d * .34)
    sheet.add(kit.info(offer.texts, 50, kit.accent, kit.digits, w=d * 1.3), x, y + d / 2 + 4, ay=0.0)
    return None


def _star(sheet: Sheet, offer: Offer, x: float, y: float, d: float, *, angle: float = 0.0, fill: str = "", ink: str = "") -> None:
    kit = sheet.kit
    star = kit.star(d, fill or kit.accent)
    sheet.put(sheet.price, kit.lift(star, 10, .5), x, y)
    sheet.put(sheet.price, kit.price(offer.texts, d * .80, d * .40, ink or kit.digits), x, y + 2, angle=angle)


def draw_full(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Na primeira TV sobra um canto para o selo da campanha."""
    if spot.kind == "hero":
        return _hero(sheet, spot, offer)
    return _big(sheet, spot, offer, start=BADGE + 10 if spot.turn == 0 else 24)


def draw_burst(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Feirão: raios no fundo, nome em faixa torta e preço no estouro."""
    if spot.kind != "cell":
        return (_hero if spot.kind == "hero" else _big)(sheet, spot, offer)
    kit, r = sheet.kit, spot.rect
    tall = r.height > 700
    tilt = 2.2 if spot.turn % 2 else -2.2
    head = 124 if tall else 92
    sheet.product(offer, Rect(r.x + 4, r.y + head - 6, r.width - 8 - (0 if tall else 150), r.height - head - (190 if tall else 0)), angle=-tilt)
    name = kit.name(offer.texts["name"], r.width - 120, head * .68, kit.digits, lines=1, align="left", shadow=False)
    wide = name.width / kit.k + 56
    sheet.put(sheet.card, kit.lift(kit.round(wide, head, 8, kit.accent), 7, .5), r.x + wide / 2 + 10, r.y + head / 2 + 10, angle=tilt)
    sheet.put(sheet.card, name, r.x + wide / 2 + 10, r.y + head / 2 + 10, angle=tilt)
    d = 460.0 if tall else 336.0
    paint, text = ("#FFFFFF", kit.digits) if light_of(kit.color) < 110 else (kit.color, "#FFFFFF")
    _star(sheet, offer, r.right - d / 2 + 6, r.bottom - d / 2 + 10, d, angle=-tilt * 2, fill=paint, ink=text)
    sheet.add(kit.mini_star(offer.texts, d * .52, paint, text), r.right - d * 1.12, r.bottom - d * .22)
    sheet.add(kit.info(offer.texts, d * .13, paint, text, w=d * 1.3), r.right - d / 2 + 6, r.bottom - d + 22, ay=1.0)
    return None


def back_burst(kit: Kit, base, plan: Plan) -> None:
    """Raios saindo do meio de cada TV."""
    from PIL import Image, ImageDraw
    del plan
    size = (base.width, base.height)
    mask = Image.new("L", size, 0)
    for screen in range(3):
        part = Image.new("L", (kit.px(TV), size[1]), 0)
        pen = ImageDraw.Draw(part)
        cx, cy = TV / 2, HEIGHT * .52
        for ray in range(16):
            a, b = (2 * math.pi * (ray + share) / 16 for share in (0, .5))
            pen.polygon([(cx * kit.k, cy * kit.k), ((cx + 2400 * math.cos(a)) * kit.k, (cy + 2400 * math.sin(a)) * kit.k),
                         ((cx + 2400 * math.cos(b)) * kit.k, (cy + 2400 * math.sin(b)) * kit.k)], fill=255)
        mask.paste(part, (round(screen * TV * kit.k), 0))
    base.paste(rgb(mix(kit.color, "#FFFFFF", .10)), (0, 0), mask)


def draw_zigzag(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Xadrez: metade foto, metade cor com nome e preço, invertendo a cada coluna."""
    if spot.kind != "cell":
        return (_hero if spot.kind == "hero" else _big)(sheet, spot, offer)
    kit, r = sheet.kit, spot.rect
    up = spot.turn % 2 == 0
    half = HEIGHT / 2
    text_y, photo_y = (half, 0.0) if up else (0.0, half)
    middle = r.x + r.width / 2
    sheet.put(sheet.card, kit.round(r.width, half, 1, kit.color if up else kit.bright), middle, text_y + half / 2)
    sheet.put(sheet.card, kit.round(r.width, half, 1, kit.accent if up else mix(kit.accent, kit.color, .14)), middle, photo_y + half / 2)
    sheet.product(offer, Rect(r.x + 16, photo_y + 14, r.width - 32, half - 28))
    sheet.put(sheet.card, kit.name(offer.texts["name"], r.width - 60, 170, "#FFFFFF", lines=2, biggest=104, shadow=False), middle, text_y + 140)
    info = kit.info(offer.texts, 46, kit.accent, kit.color, w=r.width - 50, one_line=True)
    digits = kit.price(offer.texts, r.width - 90, 210 - (40 if info else 0), kit.accent)
    sheet.put(sheet.price, digits, middle, text_y + 370 - (16 if info else 0))
    sheet.add(info, middle, text_y + half - 14, ay=1.0)
    # A plaquinha da promoção fica na metade da foto, embaixo, na cor do preço.
    sheet.add(kit.plate(offer.texts, 150, kit.color if up else kit.deep, kit.accent), r.right - 14, photo_y + half - 12, ax=1.0, ay=1.0)
    return None


def back_market(kit: Kit, base, plan: Plan) -> None:
    """O corredor do mercado desfocado e o balcão na cor da campanha, atravessando as TVs."""
    from .tv_commercial import DRIFT, front_color, scenery
    del plan
    hall, counter = scenery(base.size, front_color(kit.color))
    base.paste(hall, (-round(DRIFT * kit.k), 0))
    base.paste(counter, (0, base.height - counter.height), counter)


def draw_market(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Produto em pé no balcão, com sombra de contato; nome e preço na frente dele."""
    from .tv_commercial import PLATE, STAND, price_ink
    if spot.kind != "cell":
        return (_hero if spot.kind == "hero" else _big)(sheet, spot, offer)
    kit, r = sheet.kit, spot.rect
    middle = r.x + r.width / 2
    ink = price_ink(kit.color, kit.accent)
    place = _standing(sheet, offer, Rect(r.x + r.width * .07, 74, r.width * .86, STAND - 74), .35)
    sheet.put(sheet.card, kit.name(offer.texts["name"], r.width - 36, 70, "#FFFFFF", lines=2, biggest=66), middle, PLATE[0] + 42)
    digits = kit.price(offer.texts, r.width - 60, 142, ink, shadow=True)
    sheet.put(sheet.price, digits, middle, PLATE[0] + 170)
    # O segundo preço fica em pé no balcão, encostado no produto; o selo do Clube, logo acima da frente.
    right = min(r.right - 12, (place.right + 60) if place else r.right - 12)
    plate = sheet.add(kit.plate(offer.texts, 132, kit.accent, kit.digits), right, STAND, ax=1.0, ay=1.0)
    sheet.add(kit.info(offer.texts, 44, kit.accent, kit.digits, w=r.width * .8, one_line=True), right, (plate.y - 6) if plate else STAND, ax=1.0, ay=1.0)
    return None


def _standing(sheet: Sheet, offer: Offer, area: Rect, shadow: float) -> Rect | None:
    """Produto em pé na base da área. A sombra de contato vai com a foto: os dois chegam juntos."""
    photo = offer.photo
    if photo is None:
        return None
    wide = photo.width * min(area.width / photo.width, area.height / photo.height)
    sheet.put(sheet.photo, _pool(sheet.kit, wide), area.x + area.width / 2, area.y + area.height - 5)
    return sheet.product(offer, area, ay=1.0, shadow=shadow)


def _pool(kit: Kit, wide: float):
    """Sombra de contato, larga como o produto."""
    from PIL import Image, ImageDraw, ImageFilter
    mask = Image.new("L", (kit.px(wide + 130), kit.px(96)))
    ImageDraw.Draw(mask).ellipse((50 * kit.k, 32 * kit.k, mask.width - 50 * kit.k, 64 * kit.k), fill=215)
    shadow = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    shadow.putalpha(mask.filter(ImageFilter.GaussianBlur(max(.6, 11 * kit.k))))
    return shadow


PODIUM = 716.0  # onde o produto pisa


def back_podium(kit: Kit, base, plan: Plan) -> None:
    """Palco escuro com um facho de luz e um pódio aceso para cada oferta."""
    from PIL import Image, ImageDraw, ImageFilter
    small = (max(1, base.width // 4), max(1, base.height // 4))
    beams, k = Image.new("L", small), kit.k / 4
    base.paste(rgb(mix(kit.color, "#000000", .72)), (0, 0), Image.linear_gradient("L").rotate(180).resize(base.size).point(lambda v: v * 170 // 255))
    pen = ImageDraw.Draw(beams)
    for spot in plan.spots:
        if spot.kind == "cell":
            x, reach = spot.rect.x + spot.rect.width / 2, min(300.0, spot.rect.width * .42)
            pen.polygon([((x - 60) * k, -20 * k), ((x + 60) * k, -20 * k), ((x + reach) * k, PODIUM * k), ((x - reach) * k, PODIUM * k)], fill=96)
    base.paste((255, 246, 226), (0, 0), beams.filter(ImageFilter.GaussianBlur(26 * k)).resize(base.size, Image.Resampling.BICUBIC))
    for spot in plan.spots:
        if spot.kind != "cell":
            continue
        x, wide = spot.rect.x + spot.rect.width / 2, min(660.0, spot.rect.width * .92)
        for step, (share, tone) in enumerate(((1.0, mix(kit.color, "#000000", .35)), (.985, kit.bright))):
            tier = kit.shape(wide, 150, _drum(wide * share, wide, 104, 46), tone)
            top = PODIUM - 52 + (0 if step == 0 else -3)
            base.paste(tier, (round((x - wide / 2) * kit.k), round(top * kit.k)), tier)
        rim = Image.new("L", (kit.px(wide) * 2, kit.px(108) * 2))
        ImageDraw.Draw(rim).ellipse((2, 2, rim.width - 3, rim.height - 3), fill=255)
        rim = rim.resize((kit.px(wide), kit.px(108)), Image.Resampling.LANCZOS)
        for shrink, tone in ((1.0, kit.accent), (.975, mix(kit.color, "#FFFFFF", .80))):
            disc = kit.paint(rim, tone).resize((max(1, round(rim.width * shrink)), max(1, round(rim.height * (shrink - (.05 if shrink < 1 else 0))))), Image.Resampling.LANCZOS)
            base.paste(disc, (round(x * kit.k - disc.width / 2), round((PODIUM - 2) * kit.k - disc.height / 2)), disc)


def _drum(w: float, box: float, squash: float, tall: float) -> list[tuple[float, float]]:
    """Lateral do pódio: meia elipse em cima, reta dos lados e meia elipse embaixo."""
    left, right, middle = (box - w) / 2, (box + w) / 2, box / 2
    curve = [(middle + w / 2 * math.cos(math.pi * i / 40), squash / 2 + tall + squash / 2 * math.sin(math.pi * i / 40)) for i in range(41)]
    return [(left, squash / 2), (right, squash / 2), *curve]


def draw_podium(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Produto no pódio, com nome e preço embaixo dele."""
    if spot.kind != "cell":
        return (_hero if spot.kind == "hero" else _big)(sheet, spot, offer)
    kit, r = sheet.kit, spot.rect
    middle, wide = r.x + r.width / 2, min(660.0, r.width * .92)
    place = _standing(sheet, offer, Rect(middle - wide * .44, 40, wide * .88, PODIUM - 34), .4)
    sheet.put(sheet.card, kit.name(offer.texts["name"], r.width - 40, 90, "#FFFFFF", lines=2, biggest=74), middle, 862)
    sheet.put(sheet.price, kit.price(offer.texts, r.width - 70, 150, kit.accent, shadow=True), middle, 986)
    right = min(r.right - 12, (place.right + 60) if place else r.right - 12)
    plate = sheet.add(kit.plate(offer.texts, 132, kit.accent, kit.digits), right, PODIUM, ax=1.0, ay=1.0)
    sheet.add(kit.info(offer.texts, 44, kit.accent, kit.digits, w=r.width * .8, one_line=True), right, (plate.y - 6) if plate else PODIUM, ax=1.0, ay=1.0)
    return None


def back_glass(kit: Kit, base, plan: Plan) -> None:
    """Manchas grandes de cor, bem desfocadas: é o que se vê através do vidro."""
    from PIL import Image, ImageDraw, ImageFilter
    small = base.resize((720, 135))
    colors = Image.new("RGB", small.size, rgb(mix(kit.color, "#000000", .30)))
    pen, k = ImageDraw.Draw(colors), 720 / (3 * TV)
    for x, y, size, tone in ((1250, 120, 620, mix(kit.color, "#FFFFFF", .34)), (2350, 980, 760, mix(kit.color, kit.accent, .42)), (3100, 60, 560, mix(kit.color, "#FFFFFF", .22)),
                             (3900, 900, 700, mix(kit.color, "#FFFFFF", .30)), (4700, 120, 640, mix(kit.color, kit.accent, .36)), (5600, 940, 620, mix(kit.color, "#FFFFFF", .26))):
        pen.ellipse(((x - size) * k, (y - size * .8) * k, (x + size) * k, (y + size * .8) * k), fill=tone)
    base.paste(Image.blend(small, colors.filter(ImageFilter.GaussianBlur(26)), .86).resize(base.size, Image.Resampling.BICUBIC), (0, 0))
    del plan


def draw_glass(sheet: Sheet, spot: Spot, offer: Offer) -> None:
    """Cartão de vidro: transparente, com a borda acesa e o preço em destaque."""
    from PIL import Image
    if spot.kind != "cell":
        return (_hero if spot.kind == "hero" else _big)(sheet, spot, offer)
    kit, r = sheet.kit, spot.rect
    middle, tall = r.x + r.width / 2, r.height > 700
    edge = kit.round(r.width, r.height, 44, "#FFFFFF")
    inner = _round_mask(kit.px(r.width - 7), kit.px(r.height - 7), kit.px(41), kit.px(41))
    alpha = edge.getchannel("A").point(lambda v: v * 150 // 255)
    body = Image.linear_gradient("L").rotate(180).resize(inner.size).point(lambda v: 26 + v * 34 // 255)  # mais claro em cima, onde bate a luz
    alpha.paste(body, (kit.px(3.5), kit.px(3.5)), inner)
    edge.putalpha(alpha)
    dark = kit.round(r.width, r.height, 44, "#000000")
    dark.putalpha(dark.getchannel("A").point(lambda v: v * 78 // 255))
    dark.alpha_composite(edge)
    sheet.put(sheet.card, dark, middle, r.y + r.height / 2)
    if tall:
        w = r.width - 90
        fit = min(1.0, w / _group_width(kit, offer, w, 200))
        top = _pill(sheet, offer, middle + _group_width(kit, offer, w * fit, 200 * fit) / 2, r.bottom - 34, w * fit, 200 * fit, limit=r.x + 45)
        below = max(318.0, r.bottom - top + 74)  # o nome fica acima do selo do Clube e do limite
        sheet.product(offer, Rect(r.x + 34, r.y + 34, r.width - 68, r.height - below - 122), shadow=.6)
        sheet.put(sheet.card, kit.name(offer.texts["name"], w, 118, "#FFFFFF", lines=2, biggest=92), middle, r.bottom - below)
        return None
    photo = r.width * .46
    sheet.product(offer, Rect(r.x + 26, r.y + 26, photo - 20, r.height - 52), shadow=.6)
    left, room = r.x + photo + 26, r.width - photo - 56
    top = _pill(sheet, offer, left + _pill_width(kit, offer, room, 168), r.bottom - 40, room, 168, limit=r.x + 20)
    head = min(190.0, top - r.y - 44)
    sheet.put(sheet.card, kit.name(offer.texts["name"], room, head, "#FFFFFF", lines=3, align="left", biggest=78), left,
              min(r.y + r.height * .30, top - 18 - head / 2), ax=0)
    return None


def _pill_width(kit: Kit, offer: Offer, w: float, h: float) -> float:
    return kit.price(offer.texts, w - h * .30, h * .70, kit.digits).width / kit.k + h * .30


LAYOUTS: dict[str, Layout] = {
    "solto": Layout("Solto", "Produtos soltos no fundo da campanha, sem quadro em volta", 11, plan_cells, draw_free, belt=True),
    "mercado": Layout("Balcão do mercado", "Produtos em pé no balcão, com o corredor do mercado desfocado atrás", 9, _split((2, 3, 3), _columns), draw_market, back_market),
    "podio": Layout("Pódio", "Cada produto em um pódio aceso, com um facho de luz em cima", 8, _split((1, 3, 3), _columns), draw_podium, back_podium),
    "vidro": Layout("Vidro", "Cartões transparentes sobre luzes coloridas, com o preço em destaque", 11, plan_cells, draw_glass, back_glass),
    "cheia": Layout("TV cheia", "Uma oferta por TV, com o produto do tamanho da tela", 3, _plan_full, draw_full),
    "duplas": Layout("Duplas", "Duas ofertas grandes por TV, com o preço em um estouro", 6, _split((1, 2, 2), _columns), draw_pair),
    "centro": Layout("Destaque no meio", "O destaque toma a TV do meio e as outras ofertas ficam dos lados", 8, _plan_center, draw_free),
    "faixas": Layout("Faixas", "Colunas coloridas e inclinadas, da altura da TV", 8, _split((1, 3, 3), _columns), draw_stripe, back_stripe),
    "prateleira": Layout("Prateleira", "Produtos em pé na prateleira, com etiqueta de preço", 11, plan_cells, draw_shelf, back_shelf),
    "discos": Layout("Discos", "Cada produto sai de um disco, com nome e preço ao lado", 11, plan_cells, draw_disc, belt=True),
    "blocos": Layout("Blocos de cor", "Blocos de tamanhos diferentes, encostados, sem branco", 9, _split((2, 3, 3), _blocks), draw_block, framed=True),
    "xadrez": Layout("Xadrez", "Foto e preço trocam de lugar a cada coluna", 9, _split((2, 3, 3), _columns), draw_zigzag, framed=True),
    "tabela": Layout("Tabela de preços", "Lista com o preço bem grande, para ler de longe", 11, _split((2, 4, 4), _rows), draw_table, framed=True),
    "feirao": Layout("Feirão", "Raios no fundo, nomes em faixas tortas e preço no estouro", 11, plan_cells, draw_burst, back_burst, belt=True),
    "cartoes": Layout("Cartões", "A grade original, com cada oferta em um cartão branco", 11, plan_cells, framed=True, belt=True),
}


def plan_of(layout: str, count: int) -> Plan:
    return LAYOUTS[layout].plan(count) if count > FEW else _plan_few(count)


# --------------------------------------------------------------------------
# Cena
# --------------------------------------------------------------------------
def ground(backdrop, color: str):
    """Fundo das ofertas soltas: a textura da campanha tingida, com uma luz no meio de cada TV."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageStat
    small = backdrop.resize((1152, 216), Image.Resampling.BILINEAR)
    small = ImageEnhance.Brightness(small).enhance(min(1.0, 60 / max(1.0, sum(ImageStat.Stat(small).mean) / 3)))
    board = Image.blend(small, Image.new("RGB", small.size, mix(color, "#000000", .40)), .72)
    lights = Image.new("L", small.size, 0)
    pen = ImageDraw.Draw(lights)
    for screen in range(3):
        x = 384 * screen + 192
        pen.ellipse((x - 150, 22, x + 150, 194), fill=165)
    board.paste(rgb(mix(color, "#FFFFFF", .12)), (0, 0), lights.filter(ImageFilter.GaussianBlur(44)))
    return board.resize(backdrop.size, Image.Resampling.BICUBIC)


def layout_base(layout: str, raw: Scene, art, count: int):
    """Fundo de um layout, sem nenhuma oferta. Não depende dos produtos: trocar uma oferta não o redesenha."""
    chosen, plan, k = LAYOUTS[layout], plan_of(layout, count), raw.size
    base, kit = ground(raw.backdrop, raw.color), Kit(k, raw.color)
    if chosen.back is not None:
        chosen.back(kit, base, plan)
    for x in plan.arts:
        base.paste(art, (round(x * k), 0), _soft_edges(art, left=x % TV > 0, right=True, reach=kit.px(34)))
    if not plan.arts and raw.header is not None:
        header = raw.header.crop((0, 0, raw.header.width, raw.header.height - (round(raw.header.width * SEAL / ART_W) if raw.until else 0)))
        tall = BADGE * header.height / header.width
        badge = header.resize((kit.px(BADGE), kit.px(tall)))
        base.paste(badge, (kit.px(30), kit.px(30)), _round_mask(*badge.size, kit.px(26), kit.px(26)))
        plate = seal(raw.until, 66 * k, width=BADGE * k)  # a do selo encolheu junto com ele
        if plate is not None:
            base.paste(plate, (kit.px(30), kit.px(30 + tall + 14)), plate)
    return base


def lowered(spot: Spot, top: float) -> Spot:
    """Campanha com título mais alto empurra o destaque da arte para baixo."""
    shift = max(0.0, top - HERO.y)
    if spot.kind != "hero" or not shift:
        return spot
    r = spot.rect
    return Spot(spot.item, Rect(r.x, r.y + shift, r.width, r.height - shift), spot.kind, spot.turn)


def _soft_edges(art, *, left: bool, right: bool, reach: int):
    """A arte se dissolve no fundo, em vez de terminar em uma linha reta."""
    from PIL import Image
    mask = Image.new("L", art.size, 255)
    ramp = Image.linear_gradient("L").rotate(90).resize((reach, art.height))  # 0 à esquerda, 255 à direita
    if left:
        mask.paste(ramp, (0, 0))
    if right:
        mask.paste(ramp.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (art.width - reach, 0))
    return mask


def spot_piece(layout: str, kit: Kit, spot: Spot, offer: Offer) -> Piece:
    """Uma oferta no lugar dela, em camadas."""
    sheet = Sheet(kit, spot.rect)
    draw = _shout if spot.kind == "price" else LAYOUTS[layout].draw
    assert draw is not None
    draw(sheet, spot, offer)
    return Piece(sheet.box, sheet.card, sheet.photo, sheet.price, spot.rect)


__all__ = ["LAYOUTS", "Kit", "Layout", "Offer", "Plan", "Spot", "ground", "layout_base", "lowered", "plan_of", "spot_piece"]
