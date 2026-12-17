"""Números especiais do painel: produto que sai da tela, duelo, carrinho e assinatura da loja.

Cada um é ligado ou desligado na aba TV. Como no resto do painel, um quadro depende só do instante ``t``.
"""
from __future__ import annotations

import colorsys
import math
from dataclasses import dataclass
from functools import lru_cache
from random import Random
from typing import Any

from .tv_motion import Giant, Look, Sprite, Stage, _dark, _name, _price, _rays, _rounded, _splash, ease_in, light_of, mix, rgb, smooth, wave
from .tv_scenery import enliven, sway
from .tv_type import clear, line_of, text_block
from .video_export import _clamp, ease_out, spring
from .wall_export import HEIGHT, TV, WIDTH

DUEL, CART, BRAND = 7.0, 9.0, 3.4
MIDDLE = WIDTH / 2
WINDOW = (TV + 210, 118, 2 * TV - 210, HEIGHT - 118)  # a caixa no meio de onde o produto sai


# --------------------------------------------------------------------------
# Produto que sai da tela
# --------------------------------------------------------------------------
@lru_cache(maxsize=6)
def _box(size: tuple[int, int], color: str, accent: str):
    """Uma caixa funda vista de frente: paredes em perspectiva, fundo iluminado e moldura na cor de destaque."""
    from PIL import Image, ImageDraw, ImageFilter
    stage = Stage(size)
    k = stage.ky
    a, b, c, d = WINDOW
    wide, tall = c - a, d - b
    image = Image.new("RGB", (round(wide * k), round(tall * k)))
    w, h = image.size
    inner = (w * .20, h * .20, w * .80, h * .80)
    pen = ImageDraw.Draw(image)
    tone = color if light_of(color) < 150 else mix(color, "#000000", .4)
    for shape, light in (([(0, 0), (w, 0), (inner[2], inner[1]), (inner[0], inner[1])], -.62), ([(0, h), (w, h), (inner[2], inner[3]), (inner[0], inner[3])], .20),
                         ([(0, 0), (inner[0], inner[1]), (inner[0], inner[3]), (0, h)], -.38), ([(w, 0), (inner[2], inner[1]), (inner[2], inner[3]), (w, h)], -.22),
                         ([inner[:2], (inner[2], inner[1]), inner[2:], (inner[0], inner[3])], .10)):
        pen.polygon(shape, fill=mix(tone, "#FFFFFF" if light > 0 else "#000000", abs(light)))
    line = mix(tone, "#FFFFFF", .34)
    for step in range(1, 6):  # linhas que fogem para o fundo dão a profundidade
        share = step / 6
        for edge, deep in (((w * share, 0), (inner[0] + (inner[2] - inner[0]) * share, inner[1])), ((w * share, h), (inner[0] + (inner[2] - inner[0]) * share, inner[3])),
                           ((0, h * share), (inner[0], inner[1] + (inner[3] - inner[1]) * share)), ((w, h * share), (inner[2], inner[1] + (inner[3] - inner[1]) * share))):
            pen.line([edge, deep], fill=mix(tone, line, .45), width=max(1, round(3 * k)))
    for share in (.36, .70):
        box = [p * share for p in inner[:2]] + [w - (w - inner[2]) * share, h - (h - inner[3]) * share]
        pen.rectangle(box, outline=mix(tone, line, .45), width=max(1, round(3 * k)))
    glow = Image.new("L", image.size)
    ImageDraw.Draw(glow).ellipse((w * .22, h * .16, w * .78, h * .84), fill=150)
    image.paste(mix(tone, "#FFFFFF", .55), (0, 0), glow.filter(ImageFilter.GaussianBlur(h * .12)))
    rim = round(26 * k)
    framed = Image.new("RGB", (w + 2 * rim, h + 2 * rim), accent)
    ImageDraw.Draw(framed).rectangle((0, 0, framed.width - 1, framed.height - 1), outline=mix(accent, "#FFFFFF", .5), width=max(1, round(7 * k)))
    framed.paste(image, (rim, rim))
    flat = framed.resize((round(framed.width / k * stage.kx), framed.height), Image.Resampling.LANCZOS)
    return flat, (round((a - 26) * stage.kx), round((b - 26) * stage.ky))


def _shadow(sprite: Sprite, stage: Stage):
    from PIL import Image, ImageFilter
    small = sprite.image.getchannel("A").resize((max(4, sprite.image.width // 8), max(4, sprite.image.height // 8)))
    pad = 8
    mask = Image.new("L", (small.width + 2 * pad, small.height + 2 * pad))
    mask.paste(small, (pad, pad))
    return mask.filter(ImageFilter.GaussianBlur(3)), pad * 8


def g_leap(look: Look, giant: Giant, t: float):
    """O produto vem do fundo da caixa, passa por cima da moldura e fica na frente da tela."""
    from PIL import Image, ImageDraw
    stage = look.stage
    frame = _dark(look, giant, t)
    box, corner = _box(stage.size, look.color, look.accent)
    frame.paste(box, corner)
    _name(look, frame, giant, t - .30)
    _price(look, frame, giant, t - 1.45, plate=look.color)  # antes da foto: o produto passa na frente de tudo
    if giant.photo is not None and t > .25:
        go = _clamp((t - .25) / 1.25)
        near = .26 + .74 * smooth(go) ** 1.35 if go < 1 else 1 + .035 * wave((t - 1.5) / .45) + .022 * math.sin((t - 1.5) * 1.25)
        out = _clamp((near - .72) / .28)  # quanto já passou da moldura
        dx = 70 * math.sin((t - 1.5) * .8) * _clamp((t - 1.5) / .8)
        dy = 46 * (1 - near)
        photo = sway(giant.photo, t, .014) if go >= 1 else giant.photo
        if out > 0:  # sombra caindo na moldura: é ela que descola o produto da tela
            mask, pad = _shadow(giant.photo, stage)
            size = (round((giant.photo.image.width + 2 * pad) * near), round((giant.photo.image.height + 2 * pad) * near))
            mask = mask.point([round(v * .62 * out) for v in range(256)]).resize(size, Image.Resampling.BILINEAR)
            frame.paste((0, 0, 0), (round(photo.x + (dx + 58 * out) * stage.kx - size[0] / 2), round(photo.y + (dy + 66 * out) * stage.ky - size[1] / 2)), mask)
        stage.draw(frame, photo, near, ease_out((t - .25) / .3), dx, dy, clip=WINDOW if out <= 0 else None)
        enliven(look, frame, photo, giant.living, t - 1.6, scale=near, dx=dx, dy=dy)
        burst = (t - 1.16) / .75
        if 0 < burst < 1:  # lascas voando no instante em que ele atravessa
            pen, chance = ImageDraw.Draw(frame), Random(len(giant.label) + 3)
            for _ in range(34):
                angle, far, size, spin = chance.uniform(0, 6.283), chance.uniform(500, 1500), chance.uniform(12, 34), chance.uniform(0, 6.283)
                reach = 420 + far * (1 - (1 - burst) ** 2)
                x, y = MIDDLE + reach * math.cos(angle), HEIGHT / 2 + reach * .62 * math.sin(angle) + 260 * burst ** 2
                side = size * (1 - burst)
                pen.polygon([((x + side * math.cos(spin + burst * 5 + turn)) * stage.kx, (y + side * math.sin(spin + burst * 5 + turn)) * stage.ky) for turn in (0, 2.2, 3.9)],
                            fill=look.accent if size > 22 else "#FFFFFF")
    return frame


# --------------------------------------------------------------------------
# Duelo
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Duel:
    left: Sprite
    right: Sprite
    versus: Sprite
    title: Sprite
    ask: Sprite


def make_duel(stage: Stage, left: Sprite, right: Sprite, accent: str) -> Duel:
    k = stage.ky

    def put(image, y: float) -> Sprite:
        return stage.sprite(image, MIDDLE - image.width / k / 2, y - image.height / k / 2, source=k, trim=False)
    return Duel(left, Sprite(right.image, right.x + 2 * TV * stage.kx, right.y), put(_outlined("VS", 470 * k, "#FFFFFF", "#111111", 20 * k), HEIGHT / 2),
                put(line_of("DUELO DE OFERTAS", 120 * k, accent), 96), put(line_of("QUAL VOCÊ LEVA?", 112 * k, "#FFFFFF"), HEIGHT - 92))


def _outlined(text: str, size: float, color: str, edge: str, width: float):
    from PIL import Image, ImageDraw

    from .tv_motion import font
    face = font("SRAnton-Regular.ttf", round(size))
    box = face.getbbox(text, stroke_width=round(width))
    image = Image.new("RGBA", (box[2] - box[0] + 4, box[3] - box[1] + 4), clear(edge))
    ImageDraw.Draw(image).text((2 - box[0], 2 - box[1]), text, font=face, fill=color, stroke_width=round(width), stroke_fill=edge)
    return image


def duel(look: Look, show: Duel, other: str, t: float):
    """Uma oferta de cada lado: elas se chocam, o VS bate no meio e as duas se revezam."""
    from PIL import Image, ImageDraw
    stage = look.stage
    hit = (t - .62)
    # Cada lado com uma cor: a da outra campanha ou, se for a mesma, azul contra cor quente e vinho contra cor fria.
    red, _green, blue = rgb(look.color)
    cold = other if sum(abs(x - y) for x, y in zip(rgb(other), rgb(look.color), strict=True)) > 90 else "#0D2F6B" if red >= blue else "#6B0D18"
    one, two = look.deep, mix(cold, "#000000", .35 if light_of(cold) > 60 else 0)
    frame = Image.new("RGB", stage.size, one)
    pen = ImageDraw.Draw(frame)
    lean, jolt = 330, 46 * math.sin(hit * 34) * math.exp(-hit * 5) if hit > 0 else 0.0
    ragged = [(MIDDLE + lean - 2 * lean * y / 12 + (54 if y % 2 else -54) + 10 * math.sin(t * 2 + y), HEIGHT * y / 12) for y in range(13)]
    pen.polygon([(x * stage.kx, y * stage.ky) for x, y in [*ragged, (WIDTH, HEIGHT), (WIDTH, 0)]], fill=two)
    for side, color in ((0, one), (1, two)):  # raios que saem do encontro, cada lado na sua cor
        for ray in range(6):
            angle = (math.pi if side == 0 else 0.0) - .98 + 1.96 * (ray + .2) / 6 + .04 * math.sin(t * .7)
            far = [(MIDDLE + 3600 * math.cos(angle + part), HEIGHT / 2 + 3600 * math.sin(angle + part)) for part in (0, .16)]
            pen.polygon([(x * stage.kx, y * stage.ky) for x, y in [(MIDDLE, HEIGHT / 2), *far]], fill=mix(color, "#FFFFFF", .07))
    pen.line([(x * stage.kx, y * stage.ky) for x, y in ragged], fill=look.accent, width=max(2, round(20 * stage.kx)), joint="curve")
    if look.effect is not None:
        look.effect.draw(frame, t)
    ring = hit / .55
    if 0 < ring < 1:  # onda do choque, por trás das ofertas
        reach = 300 + 1500 * ease_out(ring)
        pen.ellipse(((MIDDLE - reach) * stage.kx, (HEIGHT / 2 - reach) * stage.ky, (MIDDLE + reach) * stage.kx, (HEIGHT / 2 + reach) * stage.ky),
                    outline=mix(look.accent, one, ring), width=max(1, round(46 * (1 - ring) * stage.ky)))
    turn = (t - 2.2) / 1.35  # depois do choque, cada uma tem a sua vez
    for side, sprite in ((0, show.left), (1, show.right)):
        come = _clamp(t / .62)
        away = (1 - ease_in(come)) * (-2300 if side == 0 else 2300)
        back = (-64 if side == 0 else 64) * wave(hit / .5) if hit > 0 else 0.0
        mine = 0 <= turn < 3 and int(turn) % 2 == side
        grow = 1 + (.045 * wave(turn % 1) if mine else 0.0) + (.03 * wave((t - 6.1) / .4))
        stage.draw(frame, sprite, grow, 1.0, away + back + jolt)
    if hit > 0:
        pop = spring(hit / .45)
        _splash(look, frame, (MIDDLE, HEIGHT / 2), 400 * pop, look.accent, points=18, depth=.20, turn=t * .16)
        _splash(look, frame, (MIDDLE, HEIGHT / 2), 342 * pop, look.deep if light_of(look.deep) < 90 else "#111111", points=18, depth=.20, turn=t * .16)
        stage.draw(frame, show.versus, 1.9 - .9 * ease_out(hit / .2) + .05 * wave((hit % 1.35) / .3), _clamp(hit / .08), jolt)
        for words, late, away, beat in ((show.title, .25, -170, 0.0), (show.ask, .6, 170, .04 * wave(((hit - .6) % 1.35) / .4))):
            if hit > late:  # chega de fora já com a plaqueta: nada cruza as letras
                dy = away * (1 - ease_out((hit - late) / .4))
                wide, tall = words.image.width / stage.kx + 90, words.image.height / stage.ky + 34
                _rounded(look, frame, (MIDDLE - wide / 2, words.y / stage.ky - tall / 2, wide, tall), 34, "#111111", dy=dy)
                stage.draw(frame, words, 1 + beat, 1.0, dy=dy)
        chance = Random(5)
        sparks = hit / .9
        if sparks < 1:
            pen = ImageDraw.Draw(frame)
            for _ in range(40):
                angle, far, size = chance.uniform(0, 6.283), chance.uniform(400, 1500), chance.uniform(8, 20)
                x, y = MIDDLE + far * ease_out(sparks) * math.cos(angle), HEIGHT / 2 + far * .6 * ease_out(sparks) * math.sin(angle) + 300 * sparks ** 2
                r = size * (1 - sparks)
                pen.ellipse(((x - r) * stage.kx, (y - r) * stage.ky, (x + r) * stage.kx, (y + r) * stage.ky), fill=look.accent if size > 13 else "#FFFFFF")
    return frame


# --------------------------------------------------------------------------
# Carrinho
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Pick:
    """Uma oferta na fila do carrinho: a foto, o nome com preço e onde ela está."""

    photo: Sprite
    words: Sprite
    x: float
    y: float


@dataclass(slots=True)
class Cart:
    behind: Sprite
    front: Sprite
    wheels: list[Any]
    picks: list[Pick]
    back: Any


BASKET = (640, 330)  # largura e altura do cesto no painel
FLOOR = HEIGHT - 70


def cart_places(count: int) -> list[float]:
    """Lugares das ofertas, sempre dentro de uma TV."""
    each = [count // 3 + (n < count % 3) for n in range(3)]
    return [TV * n + TV * (i + .5) / amount for n, amount in enumerate(each) for i in range(amount)]


def make_pick(stage: Stage, cut, name: str, price, x: float, wide: float, accent: str) -> Pick | None:
    from PIL import Image
    if cut is None:
        return None
    k = stage.ky
    scale = min(wide * .80 * k / cut.width, 390 * k / cut.height)
    image = cut.resize((max(1, round(cut.width * scale)), max(1, round(cut.height * scale))), Image.Resampling.LANCZOS)
    photo = stage.sprite(image, x - image.width / k / 2, 226 - image.height / k / 2, source=k, trim=False)
    label = text_block(name, wide * .92 * k, 92 * k, "#FFFFFF", biggest=62 * k, lines=2)
    board = Image.new("RGBA", (round(wide * .94 * k), round(250 * k)))
    board.alpha_composite(label.crop((0, 0, min(label.width, board.width), min(label.height, board.height))), (max(0, (board.width - label.width) // 2), 0))
    tag = price.resize((round(price.width * min(1, wide * .84 * k / price.width)), round(price.height * min(1, wide * .84 * k / price.width))))
    board.alpha_composite(tag.crop((0, 0, min(tag.width, board.width), min(tag.height, board.height - round(100 * k)))), (max(0, (board.width - tag.width) // 2), round(100 * k)))
    words = stage.sprite(board, x - board.width / k / 2, 432, source=k)
    return None if photo is None or words is None else Pick(photo, words, x, 226)


def make_cart(stage: Stage, picks: list[Pick], back: Any, accent: str) -> Cart:
    from PIL import Image, ImageDraw
    k, (w, h) = 2, BASKET
    size = ((w + 420) * k, (h + 330) * k)
    behind, front = Image.new("RGBA", size), Image.new("RGBA", size)
    steel, dark = "#F2F5F8", "#8B97A5"
    left, top = 260, 70  # o cesto dentro da figura

    def spot(x: float, y: float) -> tuple[float, float]:
        """x e y de 0 a 1 no cesto, mais estreito embaixo."""
        pinch = y * .12
        return ((left + w * (pinch * .9 + x * (1 - pinch * 1.9))) * k, (top + h * y) * k)
    pen = ImageDraw.Draw(behind)
    pen.polygon([spot(0, 0), spot(1, 0), spot(1, 1), spot(0, 1)], fill=(20, 24, 30, 150))
    for step in range(13):
        pen.line([spot(step / 12, 0), spot(step / 12, 1)], fill=dark, width=3 * k)
    # Cabo e estrutura: o carrinho anda para a direita, o cabo fica atrás, à esquerda.
    for sheet, tone, wide in ((behind, dark, 16), (front, steel, 14)):
        line = ImageDraw.Draw(sheet)
        line.line([((left - 150) * k, (top - 46) * k), ((left - 96) * k, (top - 46) * k), spot(0, .06)], fill=tone, width=wide * k, joint="curve")
    pen = ImageDraw.Draw(front)
    pen.rounded_rectangle(((left - 206) * k, (top - 62) * k, (left - 96) * k, (top - 30) * k), 16 * k, fill=accent)
    for step in range(13):
        pen.line([spot(step / 12, 0), spot(step / 12, 1)], fill=steel, width=5 * k)
    for step in range(1, 5):
        pen.line([spot(0, step / 5), spot(1, step / 5)], fill=steel, width=5 * k)
    pen.line([spot(0, 0), spot(1, 0), spot(1, 1), spot(0, 1), spot(0, 0)], fill=accent, width=17 * k, joint="curve")
    low = (top + h + 92) * k
    pen.line([spot(.08, 1), ((left + 60) * k, low), ((left + w - 60) * k, low)], fill=steel, width=14 * k, joint="curve")
    pen.line([spot(.90, 1), ((left + w - 90) * k, low)], fill=steel, width=14 * k)
    wheel = Image.new("RGBA", (132 * 3, 132 * 3))
    pen = ImageDraw.Draw(wheel)
    pen.ellipse((0, 0, 395, 395), fill="#22272E")
    pen.ellipse((54, 54, 341, 341), fill="#C9D2DB")
    for spoke in range(5):
        angle = 2 * math.pi * spoke / 5
        pen.line([(198, 198), (198 + 140 * math.cos(angle), 198 + 140 * math.sin(angle))], fill="#22272E", width=26)
    pen.ellipse((160, 160, 236, 236), fill=accent)
    wheels = [stage.fit(wheel.rotate(-72 * step / 8, Image.Resampling.BICUBIC), 3) for step in range(8)]

    def put(image) -> Sprite:
        return stage.sprite(image, -left - w / 2, 0, source=k, trim=False)
    return Cart(put(behind), put(front), wheels, picks, back)


def cart(look: Look, show: Cart, t: float):
    """O carrinho atravessa as três TVs e cada produto pula para dentro quando ele passa."""
    stage, span = look.stage, CART - 1.0
    frame = show.back.copy()
    if look.effect is not None:
        look.effect.draw(frame, t)
    share = _clamp((t - .7) / (span - .7))
    speed = (WIDTH + 1900) / (span - .7)
    x = -950 + (WIDTH + 1900) * share
    top = FLOOR - 92 - 66 - BASKET[1]  # borda de cima do cesto
    bump = 5 * math.sin(t * 17) * (0 < share < 1)
    for number, pick in enumerate(show.picks):
        come = ease_out((t - .10 - number * .06) / .4)
        stage.draw(frame, pick.photo, .8 + .2 * spring((t - .10 - number * .06) / .5), come)
        stage.draw(frame, pick.words, 1.0, come, dy=40 * (1 - come))
    inside, flying = [], []
    for number, pick in enumerate(show.picks):
        leave = .7 + (pick.x + 950) / speed - .52  # sai um pouco antes de o carrinho chegar embaixo
        (inside if t >= leave + .52 else flying if t > leave else []).append((number, pick, leave))

    def seat(number: int) -> tuple[float, float]:
        column, row = number % 4, number // 4
        return -BASKET[0] * .27 + BASKET[0] * .18 * column + (30 if row % 2 else 0), 150 - 70 * row

    stage.draw(frame, show.behind, dx=x, dy=top - 70 + bump)
    for number, pick, leave in inside:
        sx, sy = seat(number)
        small = .48 - .08 * wave((t - leave - .52) / .25)
        _at(stage, frame, pick.photo, x + sx, top + sy + bump, small)
    stage.draw(frame, show.front, dx=x, dy=top - 70 + bump)
    turn = int((x / 66) / (2 * math.pi / 5) * 8) % 8
    for wheel in (-BASKET[0] / 2 + 100, BASKET[0] / 2 - 100):
        stage.draw(frame, Sprite(show.wheels[turn], (x + wheel) * stage.kx, (FLOOR - 66) * stage.ky))
    for number, pick, leave in flying:
        go = (t - leave) / .52
        sx, sy = seat(number)
        px = pick.x + (x + sx - pick.x) * go
        py = pick.y + (top + sy - pick.y) * go ** 2 - 90 * wave(go)
        _at(stage, frame, pick.photo, px, py, 1 - .52 * go)
    return frame


def _at(stage: Stage, frame, sprite: Sprite, x: float, y: float, scale: float) -> None:
    stage.draw(frame, Sprite(sprite.image, x * stage.kx, y * stage.ky), scale)


# --------------------------------------------------------------------------
# Assinatura da loja
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Brand:
    logo: Sprite
    words: Sprite | None
    colors: tuple[str, str]


def make_brand(stage: Stage, logo, words: str) -> Brand:
    """``logo``: figura com fundo transparente. As faixas usam as cores dela."""
    from PIL import Image
    k = stage.ky
    scale = min(1180 * k / logo.width, (640 if words else 820) * k / logo.height)
    image = logo.resize((round(logo.width * scale), round(logo.height * scale)), Image.Resampling.LANCZOS)
    middle = 440 if words else HEIGHT / 2
    sprite = stage.sprite(image, MIDDLE - image.width / k / 2, middle - image.height / k / 2, source=k, trim=False)
    colors = _logo_colors(logo)
    line = None
    if words:
        text = text_block(words.upper(), 1500 * k, 130 * k, colors[0], biggest=120 * k, lines=1)
        line = stage.sprite(text, MIDDLE - text.width / k / 2, 905 - text.height / k / 2, source=k, trim=False)
    assert sprite is not None
    return Brand(sprite, line, colors)


def _logo_colors(logo) -> tuple[str, str]:
    """As duas cores fortes do logo, para as faixas dos lados."""
    small = logo.convert("RGBA").resize((240, 172))
    groups: dict[int, list[tuple[int, int, int]]] = {}
    pixels = small.tobytes()
    for at in range(0, len(pixels), 4):
        r, g, b, a = pixels[at:at + 4]
        if a > 200 and max(r, g, b) - min(r, g, b) > 110:
            groups.setdefault(round(colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)[0] * 12) % 12, []).append((r, g, b))
    ranked = sorted(groups.values(), key=len, reverse=True)
    if not ranked:
        return "#0B3BD6", "#E3262E"

    def code(found: list[tuple[int, int, int]]) -> str:
        # As bordas do desenho misturam com o branco: vale a parte mais viva.
        strong = sorted(found, key=lambda p: min(p) - max(p))[:max(1, len(found) // 3)]
        return "#{:02X}{:02X}{:02X}".format(*(round(sum(p[i] for p in strong) / len(strong)) for i in range(3)))
    return code(ranked[0]), code(ranked[1]) if len(ranked) > 1 else mix(code(ranked[0]), "#FFFFFF", .35)


def brand(look: Look, show: Brand, t: float, closing: bool = False):
    """Faixas nas cores da loja varrem as três TVs, o fundo abre em branco e o logo pousa no meio."""
    from PIL import Image, ImageDraw
    stage = look.stage
    frame = Image.new("RGB", stage.size, "#FFFFFF")
    _rays(look, frame, t * (-1 if closing else 1), (MIDDLE, HEIGHT / 2), "#F1F4F8", turn=.10)
    pen = ImageDraw.Draw(frame)
    first, second = show.colors
    for number, (color, width, late) in enumerate(((first, 420, 0.0), (second, 190, .10), (mix(first, "#FFFFFF", .72), 90, .18))):
        go = ease_out((t - .10 - late) / .75)
        calm = 16 * math.sin(t * 1.3 + number)
        for side in (-1, 1):  # entram dos dois lados e param emoldurando o logo
            edge = MIDDLE + side * (WIDTH * .75 - (WIDTH * .75 - 1450 - 330 * number - (0 if number == 0 else 130)) * go + calm)
            points = [(edge, -10), (edge + side * width, -10), (edge + side * width - side * 420, HEIGHT + 10), (edge - side * 420, HEIGHT + 10)]
            if number == 0:
                points[1], points[2] = (MIDDLE + side * WIDTH, -10), (MIDDLE + side * WIDTH, HEIGHT + 10)
            pen.polygon([(x * stage.kx, y * stage.ky) for x, y in points], fill=color)
    done = (t - .45) / .6
    if done > 0:
        scale = (.55 + .45 * spring(done)) * (1 + .012 * max(0.0, t - 1.1))
        stage.draw(frame, show.logo, scale, ease_out(done * 2.4))
        enliven(look, frame, show.logo, "brilho", t - 1.15, scale=scale, every=2.6)
    stage.draw(frame, show.words, 1.0, ease_out((t - 1.0) / .35), dy=60 * (1 - ease_out((t - 1.0) / .5)))
    return frame


__all__ = ["BRAND", "CART", "DUEL", "Brand", "Cart", "Duel", "Pick", "brand", "cart", "cart_places", "duel", "g_leap", "make_brand", "make_cart", "make_duel", "make_pick"]
