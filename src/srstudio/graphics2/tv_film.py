"""Peças do painel com linguagem de filme: luz de filme, cubo, zoom com rastro, foco de cinema e a cena no mercado.

As ideias de passagem (vazamento de luz, cubo, zoom cruzado) e de desfoque de movimento por amostras vieram do
estudo do OpenReel Video (licença MIT, © 2024-2026 Augustus Otu e colaboradores); o desenho aqui é próprio.
Como no resto do painel, um quadro depende só do instante ``t``.
"""
from __future__ import annotations

import math
from collections import OrderedDict
from functools import lru_cache
from threading import Lock
from typing import Any

from .tv_motion import (
    PLATE,
    Act,
    Card,
    Giant,
    Look,
    Stage,
    _dark,
    _panel,
    _photo,
    _price,
    _round,
    _rounded,
    clean,
    draw_card,
    ease_in,
    smooth,
    wave,
)
from .video_export import _clamp, ease_out, spring
from .wall_export import HEIGHT, TV, WIDTH


# --------------------------------------------------------------------------
# Passagens
# --------------------------------------------------------------------------
@lru_cache(maxsize=2)
def _leak(size: tuple[int, int]) -> tuple[Any, Any]:
    """Luz que vaza na película: uma mancha larga e quente, e um miolo quase branco."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    made = []
    # As pontas somem de vez: a luz não pode ter borda reta.
    ends = Image.new("L", (240, 1))
    ends.putdata([round(255 * smooth(min(x, 239 - x) / 62)) for x in range(240)])
    ends = ends.resize((240, 90))
    for blobs, blur in ((((-.05, .30, .50, .95), (.30, -.25, .75, .60), (.55, .45, 1.05, 1.3)), 15), (((.16, .10, .46, .90), (.50, .05, .78, .75)), 11)):
        mask = Image.new("L", (240, 90))
        pen = ImageDraw.Draw(mask)
        for a, b, c, d in blobs:
            pen.ellipse((a * 240, b * 90, c * 240, d * 90), fill=255)
        made.append(ImageChops.multiply(mask.filter(ImageFilter.GaussianBlur(blur)), ends).resize((round(size[0] * 1.1), size[1]), Image.Resampling.BICUBIC))
    return made[0], made[1]


def t_leak(look: Look, old, new, t: float):
    """Uma luz quente atravessa a tela, como em filme de verdade, e a nova já está do outro lado."""
    from PIL import Image
    frame = Image.blend(old, new, smooth((t - .30) / .36))
    warm, core = _leak(look.stage.size)
    width = look.stage.size[0]
    strong = wave(t)
    left = round(-warm.width + (width + warm.width) * (.08 + .84 * t))
    for mask, color, power in ((warm, (255, 122, 34), .92), (core, (255, 236, 196), strong)):
        light = mask.point([round(v * strong * power) for v in range(256)])
        frame.paste(color, (left, 0), light)
    return frame


def t_cube(look: Look, old, new, t: float):
    """Cada TV gira como a face de um cubo, uma depois da outra."""
    from PIL import Image, ImageEnhance
    width, height = look.stage.size
    frame = Image.new("RGB", (width, height), (6, 7, 10))
    for screen in range(3):
        part = _clamp((t - screen * .12) / .74)
        turn = smooth(part)
        left, right = round(width * screen / 3), round(width * (screen + 1) / 3)
        wide = right - left
        if turn <= 0 or turn >= 1:
            frame.paste((old if turn <= 0 else new).crop((left, 0, right, height)), (left, 0))
            continue
        edge = round(wide * (1 - turn))  # a quina entre as duas faces anda para a esquerda
        for image, start, end, near_left in ((old, 0, edge, False), (new, edge, wide, True)):
            face = end - start
            if face < 2:
                continue
            tilt = turn if not near_left else 1 - turn
            deep = height * .16 * math.sin(tilt * math.pi / 2)  # o lado que foge fica mais baixo
            source = image.crop((left, 0, right, height)).resize((face, height), Image.Resampling.BILINEAR)
            # Trapézio: a borda da quina em pé inteira, a outra encolhida.
            a, b = (deep, 0.0) if not near_left else (0.0, deep)
            source = source.transform((face, height), Image.Transform.PERSPECTIVE, _solve(face, height, a, b), Image.Resampling.BILINEAR, fillcolor=(6, 7, 10))
            frame.paste(ImageEnhance.Brightness(source).enhance(1 - .55 * tilt), (left + start, 0))
    return frame


def _solve(w: float, h: float, left: float, right: float) -> tuple[float, ...]:
    """Os oito coeficientes da perspectiva, pelos quatro cantos (destino para origem)."""
    pairs = [((0, left), (0, 0)), ((w, right), (w, 0)), ((w, h - right), (w, h)), ((0, h - left), (0, h))]
    rows = []
    for (x, y), (u, v) in pairs:
        rows.append([x, y, 1, 0, 0, 0, -u * x, -u * y, u])
        rows.append([0, 0, 0, x, y, 1, -v * x, -v * y, v])
    size = 8
    for col in range(size):
        best = max(range(col, size), key=lambda r: abs(rows[r][col]))
        rows[col], rows[best] = rows[best], rows[col]
        head = rows[col][col]
        rows[col] = [value / head for value in rows[col]]
        for r in range(size):
            if r != col and rows[r][col]:
                factor = rows[r][col]
                rows[r] = [x - factor * y for x, y in zip(rows[r], rows[col], strict=True)]
    return tuple(row[-1] for row in rows)


def t_dash(look: Look, old, new, t: float):
    """Zoom com rastro: a câmera avança para dentro da tela e para na próxima."""
    from PIL import Image
    width, height = look.stage.size
    speed = wave(t)
    first = t < .5
    image = old if first else new
    zoom = 1 + 1.1 * ease_in(t / .5) if first else 1 + .55 * (1 - ease_out((t - .5) / .5))
    small = image if speed < .12 else image.resize((max(2, round(width / (1 + 3 * speed))), max(2, round(height / (1 + 3 * speed)))), Image.Resampling.BILINEAR)
    count = 1 if speed < .12 else 5

    def seen(k: float):
        w, h = small.width / k, small.height / k
        return small.resize((width, height) if count == 1 else small.size, Image.Resampling.BILINEAR,
                            box=((small.width - w) / 2, (small.height - h) / 2, (small.width + w) / 2, (small.height + h) / 2))
    frame = seen(zoom)
    for step in range(1, count):  # as amostras somadas são o obturador aberto enquanto a câmera anda
        frame = Image.blend(frame, seen(zoom * (1 + .055 * speed * step)), 1 / (step + 1))
    if frame.size != (width, height):
        frame = frame.resize((width, height), Image.Resampling.BILINEAR)
    flash = _clamp(1 - abs(t - .5) / .10)
    return Image.blend(frame, Image.new("RGB", frame.size, "#FFFFFF"), .30 * flash) if flash > 0 else frame


# --------------------------------------------------------------------------
# Entradas e vez das ofertas
# --------------------------------------------------------------------------
def _soft(image, amount: float):
    """Fora de foco: encolhe e estica. Barato o bastante para cada quadro."""
    from PIL import Image
    if amount <= 1.05:
        return image
    small = image.convert("RGBa").resize((max(2, round(image.width / amount)), max(2, round(image.height / amount))), Image.Resampling.BOX)
    return small.resize(image.size, Image.Resampling.BICUBIC).convert("RGBA")


def e_focus(look: Look, act: Act, t: float):
    """As ofertas saem do desfoque uma a uma, como a lente procurando o foco."""
    from .tv_motion import Sprite
    frame = act.base.copy()
    for card in act.cards:
        done = (t - .10 - .80 * card.cx / WIDTH) / .80
        if done <= 0:
            continue
        near = ease_out(done)
        whole = card.whole if done >= 1 else Sprite(_soft(card.whole.image, 1 + 22 * (1 - near) ** 1.5), card.whole.x, card.whole.y)
        look.stage.draw(frame, whole, 1.10 - .10 * near, _clamp(done * 2.6))
    return frame


def e_build(look: Look, act: Act, t: float):
    """Montagem: o nome corre para o lugar, o produto sobe e o preço carimba por último."""
    stage = look.stage
    frame = act.base.copy()
    for number, card in enumerate(act.cards):
        at = t - .05 - .75 * card.cx / WIDTH - .10 * (number % 2)
        x, y, w, h = card.box
        wipe = ease_out(at / .42)
        if wipe > 0:
            stage.draw(frame, card.card, clip=None if wipe >= .999 else (x - 30, y - 30, x - 30 + (w + 60) * wipe, y + h + 30))
        rise = (at - .22) / .50
        if rise > 0:
            stage.draw(frame, card.photo, .90 + .10 * ease_out(rise), _clamp(rise * 3), dy=150 * (1 - ease_out(rise)))
        hit = (at - .66) / .34
        if hit > 0:
            stage.draw(frame, card.price, .55 + .45 * spring(hit), _clamp(hit * 4))
    return frame


_BLURRED: OrderedDict[int, tuple[Any, Any]] = OrderedDict()
_GUARD = Lock()


def _out_of_focus(image):
    """A tela escura desfocada; guarda as últimas, porque ela não muda durante o trecho."""
    from PIL import Image, ImageFilter
    with _GUARD:
        kept = _BLURRED.get(id(image))
        if kept is None or kept[0] is not image:
            small = image.resize((max(2, image.width // 8), max(2, image.height // 8)), Image.Resampling.BOX).filter(ImageFilter.GaussianBlur(2.4))
            kept = _BLURRED[id(image)] = (image, small.resize(image.size, Image.Resampling.BICUBIC))
            while len(_BLURRED) > 3:
                _BLURRED.popitem(last=False)
        return kept[1]


def v_focus(look: Look, act: Act, t: float, each: float):
    """Foco de cinema: a oferta da vez fica nítida e chega perto; o resto sai de foco."""
    from PIL import Image
    lit, at, first, last = _round(act, t, each)
    inside, outside = ease_out(at / .30), ease_out((each - at) / .30)
    strength = min(inside, outside)
    blurred = _out_of_focus(act.dark)
    if (first and at < .30) or (last and at > each - .30):
        frame = Image.blend(act.full, blurred, inside if first and at < .30 else outside)
    else:
        frame = blurred.copy()
    for index in lit:
        card: Card = act.cards[index]
        if card.framed:
            clean(look, frame, act.shade, card)
        draw_card(look, frame, card, 1 + .05 * strength + .018 * at, photo=.035 * at / each, price=.10 * wave((at - .45) / .5))
    return frame


# --------------------------------------------------------------------------
# Destaque nas três TVs
# --------------------------------------------------------------------------
def _pool(stage: Stage, wide: float):
    from PIL import Image, ImageDraw, ImageFilter
    k = stage.ky / 4
    mask = Image.new("L", (max(4, round((wide + 240) * k)), max(4, round(170 * k))))
    ImageDraw.Draw(mask).ellipse((90 * k, 58 * k, mask.width - 90 * k, 116 * k), fill=225)
    return mask.filter(ImageFilter.GaussianBlur(20 * k)).resize((max(1, round((wide + 240) * stage.kx)), max(1, round(170 * stage.ky))))


def g_market(look: Look, giant: Giant, t: float):
    """Comercial de mercado: o produto gigante em cima do balcão, com o corredor desfocado atrás."""
    from .tv_commercial import COUNTER, DRIFT, STAND, front_color, scenery
    stage = look.stage
    hall, counter = scenery(stage.size, front_color(look.color))
    frame = giant.back.copy()
    frame.paste(hall, (-round(2 * DRIFT * _clamp(t / 6) * stage.kx), 0))
    down = 210  # a câmera mais baixa: sobra altura para o produto
    frame.paste(counter, (0, round((COUNTER + down) * stage.ky)), counter)
    _panel(look, frame, giant, dy=-40)
    if giant.photo is not None and giant.mode == "solta":
        come = _clamp((t - .15) / .70)
        tall, wide = giant.photo.image.height / stage.ky, giant.photo.image.width / stage.kx
        air = 66  # a folga da sombra em volta da foto
        size = min(1.0, (STAND + down - 40) / (tall - 2 * air)) * (1 + .008 * t)
        land = (t - .15 - .42) / .30  # cai, toca o balcão e assenta
        dy = STAND + down + air * size - tall * size / 2 - giant.photo.y / stage.ky - 900 * (1 - min(1.0, (come / .60) ** 2)) - 26 * wave(land)
        if come > 0:
            pool = _pool(stage, (wide - 2 * air) * size)
            strong = _clamp(come / .60) ** 2
            frame.paste((0, 0, 0), (round(1.5 * TV * stage.kx - pool.width / 2), round((STAND + down) * stage.ky - pool.height / 2)),
                        pool.point([round(v * .85 * strong) for v in range(256)]))
            stage.draw(frame, giant.photo, size, 1.0, dy=dy)
    else:
        _photo(look, frame, giant, t - .30, dy=0 if giant.mode == "tela" else -40)
    for index, (left, wide) in enumerate(((90, TV - 180), (PLATE[0], PLATE[2]))):
        slide = ease_out((t - .55 - .25 * index) / .45)
        if slide > 0:  # placa escura: a letra nunca depende do que passa atrás
            _rounded(look, frame, (left, 90, wide, 900) if index == 0 else (left, 190, wide, 700), 60, look.deep, dx=(-1 if index == 0 else 1) * 2300 * (1 - slide))
    stage.draw(frame, giant.name, .82, ease_out((t - .85) / .30), dy=6)
    stage.draw(frame, giant.note, 1.0, ease_out((t - 1.10) / .30), dy=-72)
    _price(look, frame, giant, t - 1.15)
    return frame


@lru_cache(maxsize=2)
def _lens(size: tuple[int, int]):
    """Escurece as beiradas do painel, como uma lente de cinema."""
    from PIL import Image, ImageDraw, ImageFilter
    mask = Image.new("L", (288, 54), 235)
    ImageDraw.Draw(mask).ellipse((14, -16, 274, 70), fill=0)
    return mask.filter(ImageFilter.GaussianBlur(13)).resize(size, Image.Resampling.BICUBIC)


def g_cinema(look: Look, giant: Giant, t: float):
    """Cinema: tarjas em cima e embaixo, luz de recorte e a câmera chegando devagar no produto."""
    from PIL import ImageDraw
    stage = look.stage
    frame = _dark(look, giant, t)
    _panel(look, frame, giant)
    beam = _beam(stage.size)
    reach = round((1.5 * TV - 700 + 500 * math.sin(t * .55 - .9)) * stage.kx)
    frame.paste((255, 244, 220), (reach, 0), beam)
    if giant.photo is not None:
        come = ease_out((t - .20) / 1.0)
        photo = giant.photo if come >= 1 or giant.mode == "tela" else type(giant.photo)(_soft(giant.photo.image, 1 + 18 * (1 - come) ** 1.4), giant.photo.x, giant.photo.y)
        clip = (TV, 0, 2 * TV, HEIGHT) if giant.mode == "tela" else None
        stage.draw(frame, photo, .84 + .10 * come + .014 * t, _clamp((t - .20) / .35), clip=clip)
    frame.paste((0, 0, 0), (0, 0), _lens(stage.size))
    stage.draw(frame, giant.name, .94 + .012 * t, smooth((t - .55) / .6), dx=26 * (1 - ease_out((t - .55) / 1.0)))
    stage.draw(frame, giant.note, 1.0, smooth((t - 1.0) / .5), dy=-26)
    _price(look, frame, giant, t - 1.05, plate=look.color)
    bar = 74 * ease_out(t / .5)
    pen = ImageDraw.Draw(frame)
    pen.rectangle(stage.box(0, 0, WIDTH, bar), fill="#000000")
    pen.rectangle(stage.box(0, HEIGHT - bar * .35, WIDTH, bar * .35 + 2), fill="#000000")
    return frame


@lru_cache(maxsize=2)
def _beam(size: tuple[int, int]):
    from PIL import Image, ImageDraw, ImageFilter
    stage = Stage(size)
    mask = Image.new("L", (140, 108))
    ImageDraw.Draw(mask).polygon([(60, -10), (80, -10), (132, 118), (8, 118)], fill=74)
    return mask.filter(ImageFilter.GaussianBlur(9)).resize((round(1400 * stage.kx), size[1]), Image.Resampling.BICUBIC)


__all__ = ["e_build", "e_focus", "g_cinema", "g_market", "t_cube", "t_dash", "t_leak", "v_focus"]
