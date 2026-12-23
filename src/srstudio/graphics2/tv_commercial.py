"""O carrinho do painel, com cara de comercial gravado.

O supermercado, o balcão e o carrinho são imagens calculadas por traçado de luz (metal cromado, sombra e
reflexo no piso) e guardadas em ``assets/tv_commercial``. Aqui elas são montadas em camadas: corredor
desfocado, balcão na cor da campanha com as ofertas em cima, carrinho passando na frente. As ofertas do
encarte entram de verdade na cena: ficam entre a grade de trás e a grade da frente do cesto.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from random import Random
from typing import Any

from .tv_motion import Look, Sprite, Stage, mix, rgb, smooth, wave
from .tv_seal import readable, seal
from .tv_type import text_block
from .video_export import _clamp, ease_out, spring
from .wall_export import HEIGHT, TV, WIDTH

CART = 10.0
FOLDER = Path(__file__).resolve().parents[1] / "assets" / "tv_commercial"
COUNTER = 656.0  # altura em que começa o tampo do balcão, nas imagens
STAND = 684.0  # onde os produtos pisam
PLATE = (708.0, 950.0)  # frente do balcão: nome e preço
DRIFT = 110.0  # quanto o corredor anda atrás do balcão, como em uma câmera que acompanha
SHEET = (1700, 1300)  # tamanho das imagens do carrinho
TALL = 868.0  # altura da imagem do carrinho no painel
UNIT = TALL / SHEET[1]
WIDE = SHEET[0] * UNIT
BASE = 1052.0  # borda de baixo da imagem do carrinho no painel
START, STOP = .55, 9.55  # segundos em que o carrinho entra e sai
HOP = .78  # quanto dura o pulo do produto
# Assentos no cesto, medidos na imagem do carrinho: (x, base, fileira). Fileira 0 fica no fundo e 2, na frente.
SEATS = ((700, 585, 0), (930, 590, 0), (1155, 598, 0), (610, 652, 2), (850, 656, 2), (1090, 660, 2), (760, 470, 1), (985, 478, 1), (1180, 492, 1))
SEAT = (285.0, 330.0)  # maior largura e altura de um produto no cesto, na mesma medida


@dataclass(slots=True)
class Pick:
    """Uma oferta da cena: a foto no balcão, a mesma foto no cesto e o nome com o preço."""

    photo: Sprite
    small: Sprite
    shade: Sprite
    words: Sprite
    x: float
    y: float
    tags: Sprite | None = None  # preço da promoção, Clube SR e limite, em pé no balcão


@dataclass(slots=True)
class Cart:
    hall: Any
    counter: Any
    ground: Sprite
    behind: Sprite
    front: Sprite
    signs: list[Sprite]
    picks: list[Pick]


def cart_places(count: int) -> list[float]:
    """Lugares das ofertas, sempre dentro de uma TV."""
    each = [count // 3 + (n < count % 3) for n in range(3)]
    return [TV * n + TV * (i + .5) / amount for n, amount in enumerate(each) for i in range(amount)]


# --------------------------------------------------------------------------
# Cenário
# --------------------------------------------------------------------------
def _open(name: str, mode: str):
    from PIL import Image
    with Image.open(FOLDER / f"{name}.webp") as image:
        return image.convert(mode)


@lru_cache(maxsize=4)
def _hall(size: tuple[int, int]):
    """O corredor, mais largo que o painel: sobra para ele andar atrás do balcão."""
    from PIL import Image, ImageEnhance
    stage = Stage(size)
    image = _open("corredor", "RGB").resize((round((WIDTH + 2 * DRIFT) * stage.kx), size[1]), Image.Resampling.BICUBIC)
    # As pontas escurecem como em uma lente, e o alto também: o olho vai para os produtos.
    fall = Image.linear_gradient("L").resize((image.width, image.height)).point(lambda v: 185 + v * 70 // 255)
    return ImageEnhance.Color(Image.composite(image, ImageEnhance.Brightness(image).enhance(.62), fall)).enhance(.98)


@lru_cache(maxsize=6)
def _counter(size: tuple[int, int], color: str):
    """Balcão e piso, com a frente na cor da campanha; o piso reflete a mesma cor."""
    from PIL import Image
    stage = Stage(size)
    image, paint = _open("balcao", "RGBA"), _open("balcao-cor", "L")
    flat, tone = image.convert("RGB"), rgb(color)
    tinted = Image.merge("RGB", [band.point([min(255, round(v * share / 196)) for v in range(256)]) for band, share in zip(flat.split(), tone, strict=True)])
    whole = Image.composite(tinted, flat, paint)
    # A luz do tampo cai na frente do balcão e vai sumindo para baixo.
    top, front = round((PLATE[0] - 8 - COUNTER) * image.width / 1920), round((958 - COUNTER) * image.width / 1920)
    light = Image.linear_gradient("L").rotate(180).resize((image.width, front - top)).point(lambda v: max(0, v - 90) * 70 // 165)
    whole.paste((255, 250, 238), (0, top), light)
    shade = Image.linear_gradient("L").resize((image.width, front - top)).point(lambda v: v * 95 // 255)
    whole.paste((0, 0, 0), (0, top), shade)
    whole.putalpha(image.getchannel("A"))
    return whole.resize((size[0], round(image.height * size[1] / HEIGHT)), Image.Resampling.LANCZOS)


def scenery(size: tuple[int, int], color: str) -> tuple[Any, Any]:
    """O corredor e o balcão, para as outras cenas que se passam no mercado."""
    return _hall(size), _counter(size, color)


@lru_cache(maxsize=2)
def _cart_sheets(size: tuple[int, int]) -> tuple[Sprite, Sprite, Sprite]:
    """Chão, parte de trás e parte da frente do carrinho, já no tamanho do vídeo."""
    from PIL import Image, ImageChops
    stage = Stage(size)

    def ready(name: str, blur: float) -> Sprite:
        image = _open(name, "RGBA")
        scale = image.width / SHEET[0]
        if blur:  # o rastro de um quadro filmado, na direção em que o carrinho anda
            step = round(blur / UNIT * scale)
            soft = image.convert("RGBa")
            soft = Image.blend(soft, ImageChops.offset(soft, step, 0), .5)
            image = soft.convert("RGBA")
        sprite = stage.sprite(image, -WIDE / 2, BASE - TALL, source=scale / UNIT, trim=True)
        assert sprite is not None
        return sprite
    return ready("carrinho-chao", 0), ready("carrinho-fundo", 1.6), ready("carrinho-frente", 1.6)


def _sign(stage: Stage, until: str) -> list[Sprite]:
    """Placa pendurada no teto, uma em cada TV, com a validade."""
    from PIL import Image, ImageDraw
    k = stage.ky
    plate = seal(until, 92 * k, widest=1180 * k)
    if plate is None:
        return []
    drop, pad = round(34 * k), round(24 * k)
    board = Image.new("RGBA", (plate.width + 2 * pad, plate.height + drop + 2 * pad))
    pen = ImageDraw.Draw(board)
    for x in (.12, .88):
        left = pad + round(plate.width * x)
        pen.line([(left, 0), (left, drop + round(8 * k))], fill=(214, 218, 224, 255), width=max(1, round(5 * k)))
    board.alpha_composite(_cast(plate, 9 * k, .5), (round(pad - 27 * k), round(drop - 27 * k)))
    board.alpha_composite(plate, (pad, drop))
    return [found for screen in range(3)
            if (found := stage.sprite(board, TV * (screen + .5) - board.width / k / 2, 0, source=k, trim=False)) is not None]


def _cast(image, reach: float, strength: float):
    """Só a sombra da figura, com folga de três alcances em volta."""
    from PIL import Image, ImageFilter
    margin = round(3 * reach)
    mask = Image.new("L", (image.width + 2 * margin, image.height + 2 * margin))
    mask.paste(image.getchannel("A"), (margin, margin + round(reach * .7)))
    shadow = Image.new("RGBA", mask.size, (0, 0, 0, 0))
    shadow.putalpha(mask.filter(ImageFilter.GaussianBlur(max(.6, reach))).point(lambda v: round(v * strength)))
    return shadow


# --------------------------------------------------------------------------
# Ofertas
# --------------------------------------------------------------------------
def make_pick(stage: Stage, cut, name: str, price, x: float, wide: float, accent: str, turn: int = 0, tags: list | None = None) -> Pick | None:
    from PIL import Image, ImageDraw, ImageFilter
    if cut is None:
        return None
    k = stage.ky
    scale = min(wide * .78 * k / cut.width, 470 * k / cut.height)
    image = cut.resize((max(1, round(cut.width * scale)), max(1, round(cut.height * scale))), Image.Resampling.LANCZOS)
    photo = stage.sprite(_lit(image, .16), x - image.width / k / 2, STAND - image.height / k, source=k, trim=False)
    # Sombra de contato: é ela que faz o produto pisar no balcão.
    spread = image.width / k
    pool = Image.new("L", (round((spread + 160) * k), round(120 * k)))
    ImageDraw.Draw(pool).ellipse((60 * k, 44 * k, pool.width - 60 * k, 78 * k), fill=210)
    pool = pool.filter(ImageFilter.GaussianBlur(13 * k))
    dark = Image.new("RGBA", pool.size, (0, 0, 0, 0))
    dark.putalpha(pool)
    shade = stage.sprite(dark, x - pool.width / k / 2, STAND - 66, source=k, trim=False)
    # No cesto: menor, um pouco torto e mais escuro embaixo, onde a luz do teto não chega.
    fit = min(SEAT[0] * UNIT * k / cut.width, SEAT[1] * UNIT * k / cut.height)
    small = _lit(cut.resize((max(1, round(cut.width * fit)), max(1, round(cut.height * fit))), Image.Resampling.LANCZOS), .46)
    small = small.rotate(Random(turn * 7 + 3).uniform(-7, 7), Image.Resampling.BICUBIC, expand=True)
    seated = stage.sprite(small, 0, 0, source=k, trim=False)
    words = _label(stage, name, price, x, wide)
    return None if photo is None or shade is None or seated is None or words is None else Pick(
        photo, seated, shade, words, x, STAND - image.height / k / 2,
        _tags(stage, [tag for tag in tags or [] if tag is not None], min(x + wide / 2 - 12, x + image.width / k / 2 + 60)))


def _tags(stage: Stage, tags: list, right: float) -> Sprite | None:
    """A plaquinha da promoção em pé no balcão e, em cima dela, o selo do Clube e do limite, como no layout Balcão."""
    from PIL import Image
    if not tags:
        return None
    k, gap = stage.ky, 6
    board = Image.new("RGBA", (max(tag.width for tag in tags), sum(tag.height for tag in tags) + round(gap * k) * (len(tags) - 1)))
    bottom = board.height
    for tag in tags:
        board.alpha_composite(tag, (board.width - tag.width, bottom - tag.height))
        bottom -= tag.height + round(gap * k)
    return stage.sprite(board, right - board.width / k, STAND - board.height / k, source=k, trim=False)


def _lit(image, dark: float):
    """Escurece a figura de cima para baixo, sem mexer no recorte."""
    from PIL import Image
    fall = Image.linear_gradient("L").resize(image.size).point(lambda v: round(max(0, v - 70) * 255 / 185 * dark))
    flat = image.convert("RGB")
    flat.paste((0, 0, 0), (0, 0), fall)
    flat.putalpha(image.getchannel("A"))
    return flat


def _label(stage: Stage, name: str, price, x: float, wide: float) -> Sprite | None:
    """Nome e preço na frente do balcão, do maior tamanho que cabe no espaço da oferta."""
    from PIL import Image
    k, tall = stage.ky, PLATE[1] - PLATE[0]
    board = Image.new("RGBA", (round(wide * .94 * k), round(tall * k)))
    label = text_block(name, board.width * .97, 78 * k, "#FFFFFF", biggest=58 * k, lines=2)
    share = min(1.0, board.width * .92 / price.width, (tall - 92) * k / price.height)
    tag = price.resize((max(1, round(price.width * share)), max(1, round(price.height * share))), Image.Resampling.LANCZOS)
    for image, y in ((label, 46 * k - label.height / 2), (tag, (92 + (tall - 92) / 2) * k - tag.height / 2)):
        shadow, left = _cast(image, 5 * k, .55), (board.width - image.width) // 2
        margin = (shadow.width - image.width) // 2
        _over(board, shadow, left - margin, round(y) - margin)
        _over(board, image, left, round(y))
    return stage.sprite(board, x - board.width / k / 2, PLATE[0], source=k, trim=False)


def _over(board, image, left: int, top: int) -> None:
    """Cola uma figura que pode passar da borda."""
    part = image.crop((max(0, -left), max(0, -top), min(image.width, board.width - left), min(image.height, board.height - top)))
    if part.width > 0 and part.height > 0:
        board.alpha_composite(part, (max(0, left), max(0, top)))


def front_color(color: str) -> str:
    """A frente do balcão: a cor da campanha, escura o bastante para letra branca e amarela."""
    return readable(readable(color, "#FFFFFF", 5.2), "#FFD23F", 3.4)


def make_cart(stage: Stage, picks: list[Pick], color: str, until: str = "") -> Cart:
    ground, behind, front = _cart_sheets(stage.size)
    return Cart(_hall(stage.size), _counter(stage.size, front_color(color)), ground, behind, front, _sign(stage, until), picks)


# --------------------------------------------------------------------------
# A cena
# --------------------------------------------------------------------------
def _place(t: float) -> float:
    """O meio do carrinho no painel. Entra e sai fora da tela, em velocidade de quem empurra."""
    return -WIDE / 2 - 60 + (WIDTH + WIDE + 120) * _clamp((t - START) / (STOP - START))


def _pass(x: float) -> float:
    """O instante em que o meio do carrinho passa por ``x``."""
    return START + (STOP - START) * (x + WIDE / 2 + 60) / (WIDTH + WIDE + 120)


def _seat(number: int) -> tuple[float, float, int]:
    """Assento em relação ao meio do carrinho: (x, base no painel, fileira)."""
    x, base, row = SEATS[number % len(SEATS)]
    return (x - SHEET[0] / 2) * UNIT, BASE - TALL + base * UNIT, row


def cart(look: Look, show: Cart, t: float):
    """O carrinho atravessa as três TVs e leva um produto de cada oferta quando passa por ela."""
    from PIL import Image
    stage = look.stage
    frame = Image.new("RGB", stage.size)
    go = _clamp(t / CART)
    frame.paste(show.hall, (-round(2 * DRIFT * go * stage.kx), 0))
    frame.paste(show.counter, (0, stage.size[1] - show.counter.height), show.counter)
    for sprite in show.signs:
        stage.draw(frame, sprite)
    lands = [_pass(pick.x - _seat(number)[0]) for number, pick in enumerate(show.picks)]
    for number, pick in enumerate(show.picks):
        come = (t - .12 - number * .07) / .42
        took = (t - lands[number] + HOP) / .5  # na saída do carrinho, a etiqueta da oferta responde
        stage.draw(frame, pick.shade)
        stage.draw(frame, pick.photo, 1 + .035 * wave(took))
        if pick.tags is not None:
            stage.draw(frame, pick.tags, (.90 + .10 * spring(come)) * (1 + .04 * wave(took)), ease_out(come))
        stage.draw(frame, pick.words, (.90 + .10 * spring(come)) * (1 + .07 * wave(took)), ease_out(come), dy=34 * (1 - ease_out(come)))
    x = _place(t)
    rolling = START < t < STOP
    bump = (1.6 * math.sin(t * 53) + 1.1 * math.sin(t * 31 + 1)) * rolling
    dip = sum(9 * wave((t - land) / .24) for land in lands)  # o cesto cede com o peso de cada produto
    stage.draw(frame, show.ground, dx=x)
    stage.draw(frame, show.behind, dx=x, dy=bump + dip)
    flying = []
    seated = sorted(((_seat(number)[2], number) for number in range(len(show.picks))), key=lambda item: item)
    for _row, number in seated:
        pick, land = show.picks[number], lands[number]
        if t < land - HOP:
            continue
        if t < land:
            flying.append(number)
            continue
        sx, base, _ = _seat(number)
        settle = 26 * wave((t - land) / .2) * math.exp(-(t - land) * 3)
        shake = 1.3 * math.sin(t * 47 + number * 2.1) * rolling
        _put(stage, frame, pick.small, x + sx + shake, base - pick.small.image.height / stage.ky / 2 + dip + bump - settle)
    stage.draw(frame, show.front, dx=x, dy=bump + dip)
    for number in flying:
        pick, land = show.picks[number], lands[number]
        part = _clamp((t - land + HOP) / HOP)
        sx, base, _ = _seat(number)
        end_x, end_y = _place(land) + sx, base - pick.small.image.height / stage.ky / 2
        size = pick.small.image.height / pick.photo.image.height
        px = pick.x + (end_x - pick.x) * part
        py = pick.y + (end_y - pick.y) * part ** 2 - 210 * wave(part)
        if part < .82:
            _put(stage, frame, pick.photo, px, py, 1 + (size - 1) * smooth(part))
        else:  # os últimos instantes já atrás da grade da frente: ele entra no cesto, não passa na frente
            _put(stage, frame, pick.small, px, py)
            stage.draw(frame, show.front, dx=x, dy=bump + dip)
    return frame


def _put(stage: Stage, frame, sprite: Sprite, x: float, y: float, scale: float = 1.0) -> None:
    stage.draw(frame, Sprite(sprite.image, x * stage.kx, y * stage.ky), scale)


def price_ink(color: str, accent: str) -> str:
    """O preço usa a cor de destaque do estilo, se ela se lê em cima do balcão."""
    return readable(accent, mix(front_color(color), "#000000", .10), 4.5)


__all__ = ["CART", "Cart", "Pick", "cart", "cart_places", "front_color", "make_cart", "make_pick", "price_ink", "scenery"]
