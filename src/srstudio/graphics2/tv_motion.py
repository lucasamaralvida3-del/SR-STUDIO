"""Peças de movimento do painel animado.

Tudo aqui é desenhado a partir do instante ``t``: o mesmo pedaço serve para a prévia,
que pula quadros, e para a gravação, que desenha todos. Medidas em pontos do painel
(5760 x 1080); o palco converte para o tamanho do vídeo.

Cada estilo junta cinco peças: a passagem entre telas, a entrada dos cartões, a vez
das ofertas, o destaque que toma as três TVs e o efeito do fundo.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from functools import lru_cache
from random import Random
from threading import local
from typing import Any

from .reference_flyers import _assets_root
from .video_export import _clamp, ease_out, spring
from .wall_export import ART_W, GAP, HEIGHT, MARGIN, TV, WIDTH

SLANT = 420


def wave(value: float) -> float:
    return math.sin(_clamp(value) * math.pi)


def smooth(t: float) -> float:
    t = _clamp(t)
    return t * t * (3 - 2 * t)


def ease_in(t: float) -> float:
    return _clamp(t) ** 3


def bounce(t: float) -> float:
    """Cai, quica duas vezes e para."""
    t = _clamp(t)
    for edge, span, base in ((1 / 2.75, 0.0, 0.0), (2 / 2.75, 1.5 / 2.75, .75), (2.5 / 2.75, 2.25 / 2.75, .9375), (1.01, 2.625 / 2.75, .984375)):
        if t < edge:
            return 7.5625 * (t - span) ** 2 + base
    return 1.0


def rgb(color: str) -> tuple[int, int, int]:
    return tuple(int(color[i:i + 2], 16) for i in (1, 3, 5))  # type: ignore[return-value]


def mix(a: str, b: str, share: float) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(round(x * (1 - share) + y * share) for x, y in zip(rgb(a), rgb(b), strict=True)))


def light_of(color: str) -> float:
    r, g, b = rgb(color)
    return .30 * r + .59 * g + .11 * b


@lru_cache(maxsize=64)
def font(name: str, size: int):
    from PIL import ImageFont
    return ImageFont.truetype(str(_assets_root() / "fonts" / name), max(6, size))


# --------------------------------------------------------------------------
# Palco
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Sprite:
    """Figura já no tamanho do vídeo, presa pelo centro (em pontos do vídeo)."""

    image: Any
    x: float
    y: float


class Stage:
    def __init__(self, size: tuple[int, int]) -> None:
        self.size = size
        self.kx, self.ky = size[0] / WIDTH, size[1] / HEIGHT

    def fit(self, image, source: float = 1.0):
        """``source``: quantos pontos da figura valem um ponto do painel."""
        from PIL import Image
        size = (max(1, round(image.width / source * self.kx)), max(1, round(image.height / source * self.ky)))
        return image if image.size == size else image.resize(size, Image.Resampling.LANCZOS)

    def sprite(self, image, x: float, y: float, *, source: float = 1.0, trim: bool = True) -> Sprite | None:
        """``x`` e ``y``: canto da figura no painel. Corta o que é transparente para desenhar menos."""
        box = image.getchannel("A").getbbox() if trim else (0, 0, image.width, image.height)
        if box is None:
            return None
        part = image.crop(box)
        return Sprite(self.fit(part, source), (x + (box[0] + box[2]) / 2 / source) * self.kx, (y + (box[1] + box[3]) / 2 / source) * self.ky)

    def draw(self, frame, sprite: Sprite | None, scale: float = 1.0, opacity: float = 1.0, dx: float = 0.0, dy: float = 0.0, *,
             sx: float = 1.0, clip: tuple[float, float, float, float] | None = None) -> None:
        """``sx`` achata só a largura (cartão virando). ``clip``: recorte em pontos do painel."""
        from PIL import Image
        if sprite is None or opacity <= .01 or scale <= .01 or sx <= .01:
            return
        image = sprite.image
        if abs(scale - 1) > .0015 or sx < .999:
            image = image.resize((max(1, round(image.width * scale * sx)), max(1, round(image.height * scale))), Image.Resampling.BILINEAR)
        left, top = round(sprite.x + dx * self.kx - image.width / 2), round(sprite.y + dy * self.ky - image.height / 2)
        if clip is not None:
            a, b, c, d = round(clip[0] * self.kx), round(clip[1] * self.ky), round(clip[2] * self.kx), round(clip[3] * self.ky)
            box = (max(0, a - left), max(0, b - top), min(image.width, c - left), min(image.height, d - top))
            if box[2] <= box[0] or box[3] <= box[1]:
                return
            image, left, top = image.crop(box), left + box[0], top + box[1]
        if left >= self.size[0] or top >= self.size[1] or left + image.width <= 0 or top + image.height <= 0:
            return
        mask = image.getchannel("A")
        if opacity < .99:
            mask = mask.point(lambda value: round(value * opacity))
        frame.paste(image, (left, top), mask)

    def box(self, x: float, y: float, w: float, h: float) -> tuple[float, float, float, float]:
        return (x * self.kx, y * self.ky, (x + w) * self.kx, (y + h) * self.ky)

    def glow(self, frame, mask, color: str, strength: float = 1.0) -> None:
        """Pinta uma cor pela máscara, que pode vir pequena."""
        from PIL import Image
        if mask.size != self.size:
            mask = mask.resize(self.size, Image.Resampling.BILINEAR)
        if strength < .99:
            mask = mask.point(lambda value: round(value * strength))
        frame.paste(rgb(color), (0, 0), mask)


@dataclass(slots=True)
class Look:
    """Cores e escolhas que valem para o vídeo inteiro."""

    stage: Stage
    color: str = "#470000"
    accent: str = "#FFD23F"
    effect: Effect | None = None

    @property
    def deep(self) -> str:
        """Fundo escuro na cor da campanha, para letra branca."""
        return mix(self.color, "#000000", .55 if light_of(self.color) > 60 else .30)

    @property
    def bright(self) -> str:
        light = light_of(self.color)
        return mix(self.color, "#FFFFFF", .16 if light < 70 else .10)


# --------------------------------------------------------------------------
# Efeitos do fundo
# --------------------------------------------------------------------------
class Effect:
    """Partículas. Passam pelo fundo e pela arte, nunca na frente do preço de um cartão."""

    KINDS = ("brasas", "neve", "confete", "bolhas", "estrelas")

    def __init__(self, stage: Stage, kind: str, accent: str, *, amount: int = 80, seed: int = 7) -> None:
        self.stage, self.kind, self._hour = stage, kind, local()
        chance = Random(seed)
        self.dots = [(chance.uniform(0, WIDTH), chance.uniform(0, HEIGHT), chance.uniform(.6, 1.5), chance.uniform(0, 6.28), chance.randrange(6))
                     for _ in range(amount if kind != "confete" else round(amount * 1.6))]
        self.images = [stage.fit(image) for image in self._shapes(accent)]

    @property
    def clock(self) -> float:
        """Hora do vídeo em que o trecho começa. Cada linha tem a sua: a gravação desenha vários quadros ao mesmo tempo."""
        return getattr(self._hour, "at", 0.0)

    @clock.setter
    def clock(self, value: float) -> None:
        self._hour.at = value

    def _shapes(self, accent: str) -> list[Any]:
        from PIL import Image, ImageDraw, ImageFilter
        made = []
        if self.kind == "confete":
            for color in (accent, "#FF5A5F", "#4CC9F0", "#FFFFFF", "#80ED99", "#F72585"):
                image = Image.new("RGBA", (34, 34), (0, 0, 0, 0))
                ImageDraw.Draw(image).rounded_rectangle((4, 9, 30, 24), 3, fill=color)
                made.append(image)
            return made
        for index in range(6):
            radius = (6, 8, 10, 12, 15, 19)[index]
            side = radius * 6
            mask = Image.new("L", (side, side), 0)
            pen, middle = ImageDraw.Draw(mask), side / 2
            if self.kind == "estrelas":
                long, thin = radius * 2.3, radius * .34
                pen.polygon([(middle, middle - long), (middle + thin, middle - thin), (middle + long, middle), (middle + thin, middle + thin),
                             (middle, middle + long), (middle - thin, middle + thin), (middle - long, middle), (middle - thin, middle - thin)], fill=255)
                mask = mask.filter(ImageFilter.GaussianBlur(radius * .10))
            elif self.kind == "bolhas":
                big = radius * 1.9
                pen.ellipse((middle - big, middle - big, middle + big, middle + big), fill=46, outline=210, width=max(2, radius // 4))
                pen.ellipse((middle - big * .55, middle - big * .6, middle - big * .15, middle - big * .2), fill=235)
            else:
                pen.ellipse((middle - radius, middle - radius, middle + radius, middle + radius), fill=240)
                mask = mask.filter(ImageFilter.GaussianBlur(radius * (.55 if self.kind == "brasas" else .28)))
            image = Image.new("RGBA", (side, side), {"brasas": "#FFB347", "neve": "#FFFFFF", "bolhas": "#E8F8FF"}.get(self.kind, accent))
            image.putalpha(mask)
            made.append(image)
        return made

    def draw(self, frame, t: float, *, left: float = 0.0, right: float = WIDTH, bottom: float = HEIGHT + 80, strength: float = 1.0) -> None:
        """``clock`` é a hora do vídeo em que o trecho começa: as partículas não pulam entre um trecho e outro."""
        t += self.clock
        for x, y, speed, phase, shape in self.dots:
            if not left + 40 < x < right - 40 and right - left < WIDTH:
                continue
            shine, sx = 1.0, 1.0
            if self.kind in ("brasas", "bolhas"):
                height = (y - (95 if self.kind == "brasas" else 150) * speed * t) % (HEIGHT + 120) - 60
                side = x + 28 * math.sin(phase + t * 1.4)
                shine = .5 + .45 * math.sin(phase * 3 + t * 2.1) if self.kind == "brasas" else .85
            elif self.kind == "estrelas":
                side, height = x, y
                shine = max(0.0, math.sin(phase + t * 1.7 * speed)) ** 3
            else:
                height = (y + (110 if self.kind == "neve" else 260) * speed * t) % (HEIGHT + 120) - 60
                side = x + (46 if self.kind == "neve" else 70) * math.sin(phase + t * (1.1 if self.kind == "neve" else 2.2))
                sx = abs(math.cos(phase + t * 5 * speed)) * .85 + .15 if self.kind == "confete" else 1.0
                shine = .9
            if height > bottom:
                continue
            self.stage.draw(frame, Sprite(self.images[shape], side * self.stage.kx, height * self.stage.ky), 1.0, shine * strength, sx=sx)


# --------------------------------------------------------------------------
# Passagem de uma tela para outra: (tela que sai, tela que entra, 0 a 1)
# --------------------------------------------------------------------------
@lru_cache(maxsize=6)
def _noise(size: tuple[int, int], rise: bool) -> Any:
    """Manchas de 0 a 255, distribuídas por igual: cortar em ``v`` mostra ``v``/255 da tela."""
    from PIL import Image, ImageChops, ImageFilter
    chance = Random(11)
    base = Image.new("L", (160, 60))
    for octave, weight in ((10, .5), (24, .3), (60, .2)):
        grid = Image.frombytes("L", (octave * 3, octave), bytes(chance.randrange(256) for _ in range(octave * octave * 3)))
        layer = grid.resize(base.size, Image.Resampling.BICUBIC).point(lambda v, w=weight: round(v * w))
        base = ImageChops.add(base, layer)
    if rise:  # começa embaixo, como fogo, ou em cima, como gelo
        base = ImageChops.add(base.point(lambda v: round(v * .45)), Image.linear_gradient("L").rotate(180).resize(base.size).point(lambda v: round(v * .55)))
    ranks = [0] * 256
    total = seen = 0
    histogram = base.histogram()
    total = sum(histogram)
    for value, amount in enumerate(histogram):
        seen += amount
        ranks[value] = round(254 * seen / total) + 1
    return base.point(ranks).resize(size, Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(max(1, size[1] / 500)))


def t_slash(look: Look, old, new, t: float):
    """Risco de luz inclinado que atravessa as três TVs."""
    from PIL import Image, ImageDraw
    stage = look.stage
    width, height = stage.size
    slant = SLANT * stage.kx
    front = -slant + (width + 2 * slant) * smooth(t)
    mask = Image.new("L", stage.size, 0)
    ImageDraw.Draw(mask).polygon([(0, 0), (front + slant / 2, 0), (front - slant / 2, height), (0, height)], fill=255)
    frame = Image.composite(new, old, mask)
    pen = ImageDraw.Draw(frame)
    for start, wide, fill in ((-190, 190, look.color), (-62, 62, look.accent), (-18, 18, "#FFFFFF")):
        left, right = front + start * stage.kx, front + (start + wide) * stage.kx
        pen.polygon([(left + slant / 2, 0), (right + slant / 2, 0), (right - slant / 2, height), (left - slant / 2, height)], fill=fill)
    return frame


def t_cut(look: Look, old, new, t: float):
    """Golpe de faca: um traço corta a tela de ponta a ponta e as duas metades se separam."""
    from PIL import Image, ImageDraw
    stage = look.stage
    width, height = stage.size
    y0, y1 = height * .74, height * .26
    if t < .30:
        frame = old.copy()
        reach = smooth(t / .22) * width * 1.02
        pen = ImageDraw.Draw(frame)
        for thick, fill in ((26, look.accent), (11, "#FFFFFF")):
            half = thick * stage.ky / 2 * (1 if t < .22 else 1.6)
            y = y0 + (y1 - y0) * reach / width
            pen.polygon([(0, y0 - half * .2), (reach, y - half), (reach + 160 * stage.kx, y), (reach, y + half), (0, y0 + half * .2)], fill=fill)
        return frame
    gone = ease_in((t - .30) / .70)
    frame = new.copy()
    for upper in (True, False):
        mask = Image.new("L", stage.size, 0)
        ImageDraw.Draw(mask).polygon([(0, 0), (width, 0), (width, y1), (0, y0)] if upper else [(0, y0), (width, y1), (width, height), (0, height)], fill=255)
        shift = round(height * 1.05 * gone) * (-1 if upper else 1)
        slide = round(width * .05 * gone) * (-1 if upper else 1)
        frame.paste(old, (slide, shift), mask)
    return frame


def _burn(look: Look, old, new, t: float, hot: str, warm: str, *, rise: bool):
    from PIL import Image
    noise = _noise(look.stage.size, rise)
    line = round(-30 + 300 * t)
    frame = Image.composite(new, old, noise.point(lambda v: 255 if v < line else 0))
    for reach, color in ((26, warm), (11, hot)):
        edge = noise.point(lambda v, reach=reach: 255 if line <= v < line + reach else 0)
        frame.paste(rgb(color), (0, 0), edge)
    return frame


def t_burn(look: Look, old, new, t: float):
    return _burn(look, old, new, t, "#FFF1B0", "#FF6A00", rise=True)


def t_frost(look: Look, old, new, t: float):
    return _burn(look, old, new, t, "#FFFFFF", "#BFE9FF", rise=False)


def t_push(look: Look, old, new, t: float):
    """As três TVs giram como bobinas, uma depois da outra."""
    stage = look.stage
    width, height = stage.size
    frame = old.copy()
    for screen in range(3):
        done = spring((t - screen * .14) / .70)
        left, right = round(width * screen / 3), round(width * (screen + 1) / 3)
        shift = round(height * done) * (1 if screen % 2 == 0 else -1)
        part_old, part_new = old.crop((left, 0, right, height)), new.crop((left, 0, right, height))
        frame.paste(part_new, (left, shift - (height if shift >= 0 and screen % 2 == 0 else -height)))
        frame.paste(part_old, (left, shift))
        if done >= 1 and t - screen * .14 >= .70:
            frame.paste(part_new, (left, 0))
    return frame


def t_rush(look: Look, old, new, t: float):
    """Empurrão de lado, rápido, com rastro."""
    from PIL import Image
    width, height = look.stage.size
    done = smooth(t)
    shift = round(width * done)
    frame = Image.new("RGB", look.stage.size)
    frame.paste(old, (-shift, 0))
    frame.paste(new, (width - shift, 0))
    speed = wave(t)
    if speed > .25:
        small = frame.resize((max(2, round(width / (1 + 22 * speed))), height), Image.Resampling.BOX)
        frame = small.resize(look.stage.size, Image.Resampling.BILINEAR)
    return frame


def t_curtain(look: Look, old, new, t: float):
    """Cortina da campanha fecha sobre a tela antiga e abre na nova."""
    from PIL import Image
    width, height = look.stage.size
    closed = smooth(t / .42) if t < .42 else 1.0 if t < .54 else 1 - smooth((t - .54) / .46)
    frame = (old if t < .48 else new).copy()
    half = round(width / 2 * closed)
    if half > 2:
        folds = _curtain(half, height, look.color)
        frame.paste(folds, (0, 0))
        frame.paste(folds.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (width - half, 0))
    return frame


def _curtain(width: int, height: int, color: str):
    from PIL import Image
    line = Image.new("RGB", (512, 1))
    base = rgb(mix(color, "#B3131B", .35) if light_of(color) < 40 else color)
    line.putdata([tuple(min(255, round(c * (.62 + .50 * (.5 + .5 * math.sin(x / 512 * math.pi * 26)) ** 1.4))) for c in base) for x in range(512)])
    return line.resize((width, height), Image.Resampling.BICUBIC)


def t_sign(look: Look, old, new, t: float):
    """Letreiro: apaga devagar e cada TV acende na sua hora, sem piscar a tela inteira."""
    from PIL import Image
    width, height = look.stage.size
    dark = Image.new("RGB", look.stage.size, "#000000")
    if t < .34:
        return Image.blend(old, dark, smooth(t / .34))
    frame = dark
    for screen, late in ((1, 0.0), (0, .15), (2, .30)):
        lit = (t - .36 - late) / .34
        if lit <= 0:
            continue
        box = (round(width * screen / 3), 0, round(width * (screen + 1) / 3), height)
        part = new.crop(box)
        strength = .55 if lit < .22 else .22 if lit < .42 else .55 + .45 * smooth((lit - .42) / .58)
        frame.paste(Image.blend(Image.new("RGB", part.size, "#000000"), part, strength), box[:2])
    return frame


def t_iris(look: Look, old, new, t: float):
    """Um disco explode do meio de cada TV, com anel de luz."""
    from PIL import Image, ImageDraw
    stage = look.stage
    mask, ring = Image.new("L", stage.size, 0), Image.new("L", stage.size, 0)
    pen, edge = ImageDraw.Draw(mask), ImageDraw.Draw(ring)
    for screen, late in ((1, 0), (0, .10), (2, .10)):
        radius = 1160 * ease_in(.35 + .75 * (t - late)) if t > late else 0
        if radius > 4:
            x, y = screen * TV + TV / 2, HEIGHT / 2
            edge.ellipse(stage.box(x - radius - 46, y - radius - 46, 2 * radius + 92, 2 * radius + 92), fill=255)
            pen.ellipse(stage.box(x - radius, y - radius, 2 * radius, 2 * radius), fill=255)
    frame = old.copy()
    frame.paste(rgb(look.accent), (0, 0), ring)
    frame.paste(new, (0, 0), mask)
    return frame


def t_blinds(look: Look, old, new, t: float):
    """Persiana: faixas da cor da campanha fecham e abrem na tela nova."""
    from PIL import ImageDraw
    stage = look.stage
    count = 24
    frame = old.copy()
    pen = ImageDraw.Draw(frame)
    wide = WIDTH / count
    for index in range(count):
        late = index / count * .38
        closing, opening = smooth((t - late) / .26), smooth((t - late - .34) / .26)
        left = index * wide
        if opening > 0:
            box = tuple(round(v) for v in stage.box(left, 0, wide * opening, HEIGHT))
            if box[2] > box[0]:
                frame.paste(new.crop(box), box[:2])
        if closing > opening:
            pen.rectangle(stage.box(left + wide * opening, 0, wide * (closing - opening), HEIGHT), fill=look.accent if index % 6 == 0 else look.bright if index % 2 else look.color)
    return frame


@lru_cache(maxsize=4)
def _tiles(across: int, down: int) -> tuple[tuple[int, int, float], ...]:
    chance = Random(5)
    return tuple((x, y, .55 * (.55 * x / across + .45 * chance.random())) for y in range(down) for x in range(across))


def t_mosaic(look: Look, old, new, t: float):
    """Azulejos viram um a um, da esquerda para a direita."""
    from PIL import ImageDraw
    stage = look.stage
    across, down = 24, 5
    wide, tall = WIDTH / across, HEIGHT / down
    frame = old.copy()
    pen = ImageDraw.Draw(frame)
    for x, y, late in _tiles(across, down):
        done = (t - late) / .40
        if done <= 0:
            continue
        box = tuple(round(v) for v in stage.box(x * wide, y * tall, wide, tall))
        if done >= 1:
            frame.paste(new.crop(box), box[:2])
            continue
        open_ = abs(math.cos(done * math.pi))
        middle, half = (box[0] + box[2]) / 2, max(1, (box[2] - box[0]) / 2 * open_)
        pen.rectangle(box, fill=look.deep)
        tile = (old if done < .5 else new).crop(box).resize((max(1, round(2 * half)), box[3] - box[1]))
        frame.paste(tile, (round(middle - half), box[1]))
    return frame


def t_wave(look: Look, old, new, t: float):
    """Onda que sobe com espuma."""
    from PIL import Image, ImageDraw
    stage = look.stage
    width, height = stage.size
    level = height * (1.22 - 1.45 * smooth(t))
    frame = old
    for lift, fill in ((-92, look.bright), (-58, look.accent), (-24, "#FFFFFF"), (0, None)):
        points = [(x, level + lift * stage.ky + 46 * stage.ky * math.sin(x / width * 15 + t * 9) + 22 * stage.ky * math.sin(x / width * 37 - t * 13))
                  for x in range(0, width + 16, max(4, width // 240))]
        mask = Image.new("L", stage.size, 0)
        ImageDraw.Draw(mask).polygon([*points, (width + 16, height), (0, height)], fill=255)
        frame = Image.composite(new if fill is None else Image.new("RGB", stage.size, fill), frame, mask)
    return frame


def t_doors(look: Look, old, new, t: float):
    """Cada TV abre como porta de elevador."""
    width, height = look.stage.size
    frame = new.copy()
    for screen in range(3):
        away = ease_in((t - abs(screen - 1) * .16) / .84)
        left, middle, right = (round(width * (screen + part) / 3) for part in (0, .5, 1))
        shift = round((right - left) / 2 * away)
        if left + shift < middle:
            frame.paste(old.crop((left + shift, 0, middle, height)), (left, 0))
            frame.paste(old.crop((middle, 0, right - shift, height)), (middle + shift, 0))
    return frame


def t_zoom(look: Look, old, new, t: float):
    """Mergulha no meio da tela antiga e sai na nova."""
    from PIL import Image
    width, height = look.stage.size

    def zoomed(image, k: float):
        w, h = width / k, height / k
        box = ((width - w) / 2, (height - h) / 2, (width + w) / 2, (height + h) / 2)
        return image.resize((width, height), Image.Resampling.BILINEAR, box=box)
    mid = .45
    before = zoomed(old, 1 + 1.5 * ease_in(t / .62))
    after = zoomed(new, 1 + .45 * (1 - ease_out((t - .3) / .7)))
    return Image.blend(before, after, smooth((t - mid + .17) / .34))


def t_fade(look: Look, old, new, t: float):
    from PIL import Image
    return Image.blend(old, new, smooth(t))


def _film(name: str) -> Any:
    """Peça de ``tv_film``, que usa as ferramentas daqui: só é buscada quando toca."""
    def draw(*values: Any) -> Any:
        from . import tv_film
        return getattr(tv_film, name)(*values)
    return draw


# nome, desenho, duração e quando a tela nova começa a se mexer
TRANSITIONS = {
    "risco": ("Risco de luz", t_slash, .95, 0.0), "corte": ("Golpe de faca", t_cut, 1.15, .42), "fogo": ("Fogo", t_burn, 1.25, .45),
    "gelo": ("Gelo", t_frost, 1.25, .45), "bobina": ("Bobinas", t_push, 1.2, .35), "empurrao": ("Empurrão", t_rush, .65, .28),
    "cortina": ("Cortina", t_curtain, 1.7, .92), "letreiro": ("Letreiro ligando", t_sign, 1.15, .42), "disco": ("Explosão de luz", t_iris, .95, .12),
    "persiana": ("Persiana", t_blinds, 1.15, .40), "mosaico": ("Mosaico", t_mosaic, 1.3, .40), "onda": ("Onda", t_wave, 1.3, .35),
    "portas": ("Portas", t_doors, .9, .18), "mergulho": ("Mergulho", t_zoom, 1.0, .40), "suave": ("Suave", t_fade, .9, .35),
    "filme": ("Luz de filme", _film("t_leak"), 1.2, .35), "cubo": ("Cubo", _film("t_cube"), 1.15, .30), "rastro": ("Zoom com rastro", _film("t_dash"), .8, .30),
}


# --------------------------------------------------------------------------
# Tela com os cartões
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Card:
    card: Sprite
    photo: Sprite | None
    price: Sprite | None
    whole: Sprite  # tudo junto
    box: tuple[float, float, float, float]  # moldura no painel: x, y, largura, altura
    framed: bool = True  # bloco cheio; produto solto não tem verso nem reflexo retangular

    @property
    def cx(self) -> float:
        return self.box[0] + self.box[2] / 2

    @property
    def cy(self) -> float:
        return self.box[1] + self.box[3] / 2

    @property
    def screen(self) -> int:
        return min(2, int(self.cx // TV))


@dataclass(slots=True)
class Act:
    base: Any
    full: Any
    dark: Any
    cards: list[Card]
    shade: Any = None  # fundo sem ofertas, escurecido como ``dark``
    solos: list[Sprite] = field(default_factory=list)  # cartões do tamanho de uma TV
    backs: list[Sprite] = field(default_factory=list)  # verso: só o preço, enorme
    rounds: list[list[int]] = field(default_factory=list)
    air: list[tuple[float, float, float]] = field(default_factory=list)  # arte livre para o efeito: esquerda, direita, até onde desce


def turns_of(cards: list[Card]) -> list[list[int]]:
    """Uma oferta por TV em cada vez; a TV com menos cartões repete os dela."""
    screens: list[list[int]] = [[], [], []]
    for index, card in enumerate(cards):
        screens[card.screen].append(index)
    screens = [sorted(items, key=lambda i: (i != 0, cards[i].cx // 40, cards[i].cy)) for items in screens]
    longest = max((len(items) for items in screens), default=0)
    return [[items[turn % len(items)] for items in screens if items] for turn in range(longest)]


def draw_card(look: Look, frame, card: Card, grow: float = 1.0, *, photo: float = 0.0, price: float = 0.0, dy: float = 0.0, opacity: float = 1.0) -> None:
    """Camadas crescem a partir do centro do cartão, para continuarem encaixadas."""
    stage = look.stage
    if card.box[2] > 1000:  # oferta do tamanho da TV: cresce pouco, para não passar para a TV do lado
        grow, photo, price = 1 + (grow - 1) * .35, photo * .5, price * .45
    for sprite, extra in ((card.card, 0.0), (card.photo, photo), (card.price, price)):
        if sprite is not None:
            dx, lift = (sprite.x - card.card.x) * (grow - 1) / stage.kx, (sprite.y - card.card.y) * (grow - 1) / stage.ky
            stage.draw(frame, sprite, grow + extra, opacity, dx, dy + lift)


def clean(look: Look, frame, ground, card: Card) -> None:
    """Apaga a oferta parada antes de desenhá-la maior; cartão cheio cobre a si mesmo e não precisa."""
    if card.framed:
        return
    whole = card.whole.image
    left, top = round(card.whole.x - whole.width / 2), round(card.whole.y - whole.height / 2)
    a, b = max(0, left), max(0, top)
    c, d = min(look.stage.size[0], left + whole.width), min(look.stage.size[1], top + whole.height)
    mask = whole.getchannel("A").point(lambda v: 255 if v else 0).crop((a - left, b - top, c - left, d - top))
    frame.paste(ground.crop((a, b, c, d)), (a, b), mask)


def _hit(look: Look, frame, card: Card, t: float, strong: float = .7) -> None:
    """Preço batendo no lugar."""
    hit = t / .16
    if hit > 0:
        look.stage.draw(frame, card.price, 1 + strong * (1 - _clamp(hit) ** 2) if hit < 1 else 1 - .06 * wave((hit - 1) / .9), _clamp(hit * 2.4))


# ---- Entradas: (look, ato, instante) -> quadro; terminam em até 2,5 s --------
def e_pop(look: Look, act: Act, t: float):
    frame = act.base.copy()
    for card in act.cards:
        start = .10 + .74 * card.cx / WIDTH + (.10 if card.cy > HEIGHT / 2 else 0)
        done = (t - start) / .42
        if done > 0:
            look.stage.draw(frame, card.card, .80 + .20 * spring(done), ease_out(done * 1.8))
            look.stage.draw(frame, card.photo, .70 + .30 * spring(done - .22), ease_out((done - .22) * 2))
            _hit(look, frame, card, t - start - .46)
    return frame


def e_stamp(look: Look, act: Act, t: float):
    """Carimbo: cada cartão bate na tela e o painel treme."""
    frame = act.base.copy()
    shake = 0.0
    for place, card in enumerate(sorted(act.cards, key=lambda c: (c.cx // 400, c.cy))):
        start = .25 + place * .14
        done = (t - start) / .17
        if done <= 0:
            continue
        if done < 1:
            look.stage.draw(frame, card.whole, 2.3 - 1.3 * ease_in(done), _clamp(done * 1.6))
        else:
            look.stage.draw(frame, card.whole, 1 - .045 * wave((done - 1) / .9))
            since = t - start - .17
            if since < .16:
                shake = max(shake, 13 * (1 - since / .16))
    if shake > .5:
        from PIL import ImageChops
        frame = ImageChops.offset(frame, 0, round(shake * look.stage.ky * (1 if int(t * 60) % 2 else -1)))
    return frame


def e_rise(look: Look, act: Act, t: float):
    """Sobem de baixo, em onda."""
    frame = act.base.copy()
    for card in act.cards:
        start = .12 + .95 * card.cx / WIDTH + (0 if card.cy > HEIGHT / 2 else .14)
        done = (t - start) / .62
        if done > 0:
            look.stage.draw(frame, card.card, 1.0, _clamp(done * 3), dy=720 * (1 - spring(done)))
            look.stage.draw(frame, card.photo, .86 + .14 * spring(done - .1), _clamp(done * 3), dy=960 * (1 - spring(done)))
            _hit(look, frame, card, t - start - .60, .45)
    return frame


def e_deal(look: Look, act: Act, t: float):
    """Baralho: as cartas saem de trás da arte e voam para o lugar."""
    frame = act.base.copy()
    order = sorted(range(len(act.cards)), key=lambda i: (i == 0, -act.cards[i].cx, act.cards[i].cy))
    flying = []
    for place, index in enumerate(order):
        card = act.cards[index]
        done = (t - .18 - place * .12) / .50
        if done >= 1:
            look.stage.draw(frame, card.whole)
        elif done > 0:
            flying.append((card, done))
    for card, done in flying:
        far = 1 - ease_out(done)
        look.stage.draw(frame, card.whole, 1 - .35 * far, 1.0, (ART_W / 2 - card.cx) * far, (700 - card.cy) * far - 210 * wave(done), sx=max(.2, abs(math.cos(far * 3.1))))
    return frame


def e_roll(look: Look, act: Act, t: float):
    """Caça-níquel: cada TV rola e para, da esquerda para a direita."""
    frame = act.base.copy()
    for card in act.cards:
        stop = .75 + .42 * card.screen
        done = t / stop
        if done < 1:
            lane = (card.cy - 2350 * stop * (1 - done) ** 1.5 * 1.4) % (HEIGHT * 1.25) - HEIGHT * .125
            look.stage.draw(frame, card.whole, 1.0, .92, dy=lane - card.cy)
        else:
            look.stage.draw(frame, card.whole, dy=34 * wave((t - stop) / .20) if t - stop < .20 else 0)
    return frame


def e_slide(look: Look, act: Act, t: float):
    """Fileira de cima vem da direita; a de baixo, da esquerda."""
    frame = act.base.copy()
    for index, card in enumerate(act.cards):
        low = card.cy > HEIGHT / 2 + 60 and index
        late = .10 + .055 * (card.cx if not low else WIDTH - card.cx) / 500
        done = ease_out((t - late) / .70)
        if t > late:
            look.stage.draw(frame, card.whole, dx=(-1 if low else 1) * 4200 * (1 - done), opacity=1.0)
    return frame


def e_flip(look: Look, act: Act, t: float):
    """Dominó: os cartões viram um atrás do outro."""
    frame = act.base.copy()
    for card in act.cards:
        done = (t - .16 - .98 * card.cx / WIDTH - (.08 if card.cy > HEIGHT / 2 else 0)) / .46
        if done <= 0:
            if card.framed:
                _plain(look, frame, card, 1.0)
        elif done < .5:
            if card.framed:
                _plain(look, frame, card, math.cos(done * math.pi))
        else:
            look.stage.draw(frame, card.whole, sx=min(1.0, -math.cos(min(1.0, done) * math.pi)))
    return frame


def _plain(look: Look, frame, card: Card, sx: float) -> None:
    """Verso liso do cartão."""
    from PIL import ImageDraw
    x, y, w, h = card.box
    half = w / 2 * max(.02, sx)
    stage, pen = look.stage, ImageDraw.Draw(frame)
    radius = 18 * stage.ky
    pen.rounded_rectangle(stage.box(card.cx - half, y, 2 * half, h), radius, fill=look.bright)
    inner = max(1.0, half - 22)
    pen.rounded_rectangle(stage.box(card.cx - inner, y + 22, 2 * inner, h - 44), radius * .7, outline=look.accent, width=max(1, round(5 * stage.ky)))


def e_soft(look: Look, act: Act, t: float):
    frame = act.base.copy()
    for card in act.cards:
        done = (t - .10 - .75 * abs(card.cx - WIDTH / 2) / (WIDTH / 2)) / .75
        if done > 0:
            look.stage.draw(frame, card.whole, .95 + .05 * ease_out(done), smooth(done), dy=26 * (1 - ease_out(done)))
    return frame


def e_neon(look: Look, act: Act, t: float):
    """A moldura é desenhada por um tubo de luz e o cartão acende dentro dela."""
    frame = act.base.copy()
    for card in act.cards:
        start = .10 + .70 * card.cx / WIDTH
        done = (t - start) / .60
        if done <= 0:
            continue
        lit = t - start - .62
        if lit > 0:
            flick = 1.0 if lit > .22 else (.25, 1.0, .4)[min(2, int(lit / .074))]
            look.stage.draw(frame, card.whole, opacity=flick)
        tube(look, frame, card.box, 0.0, _clamp(done), strength=1 - _clamp((lit - .5) / .5))
    return frame


def e_wave(look: Look, act: Act, t: float):
    """Os cartões já estão lá, mas chegam num lençol de ondas que se acalma."""
    frame = act.base.copy()
    for card in act.cards:
        calm = _clamp((t - .1) / 1.7)
        dy = 420 * (1 - calm) ** 2 * math.sin(card.cx / 620 - t * 6.5)
        look.stage.draw(frame, card.whole, .84 + .16 * ease_out(t / 1.1), _clamp((t - .08) / .35), dy=dy)
    return frame


def tube(look: Look, frame, box: tuple[float, float, float, float], start: float, length: float, *, strength: float = 1.0, grow: float = 12) -> None:
    """Tubo de neon pelo contorno: ``start`` e ``length`` em voltas (0 a 1)."""
    from PIL import ImageDraw
    if strength <= .03 or length <= 0:
        return
    stage = look.stage
    screen = min(2, int((box[0] + box[2] / 2) // TV))
    x, y = max(screen * TV + 16, box[0] - grow), max(16, box[1] - grow)  # o tubo nunca cai na emenda nem fora da TV
    w, h = min((screen + 1) * TV - 16, box[0] + box[2] + grow) - x, min(HEIGHT - 16, box[1] + box[3] + grow) - y
    around = 2 * (w + h)
    corners = [0, w, w + h, 2 * w + h, around]

    def point(at: float) -> tuple[float, float]:
        at %= around
        if at < w:
            return x + at, y
        if at < w + h:
            return x + w, y + at - w
        if at < 2 * w + h:
            return x + w - (at - w - h), y + h
        return x, y + h - (at - 2 * w - h)
    a, b = start * around, (start + min(1.0, length)) * around
    stops = [a, *(c + turn * around for turn in range(0, 3) for c in corners[:-1] if a < c + turn * around < b), b]
    line = [(px * stage.kx, py * stage.ky) for px, py in (point(min(at, b - .01)) for at in stops)]
    pen = ImageDraw.Draw(frame)
    for thick, color in ((30, mix(look.deep, look.accent, .35 * strength)), (17, mix(look.deep, look.accent, strength)), (6, mix(look.deep, "#FFFFFF", strength))):
        # Na largura o vídeo é espremido: a linha em pé sai mais fina para parecer igual no painel.
        for (x0, y0), (x1, y1) in zip(line, line[1:]):
            flat = abs(y1 - y0) < abs(x1 - x0)
            pen.line((x0, y0, x1, y1), fill=color, width=max(1, round(thick * (stage.ky if flat else stage.kx))))


ENTRANCES = {
    "pulo": ("Pulo", e_pop), "carimbo": ("Carimbo", e_stamp), "subida": ("Sobem em onda", e_rise), "baralho": ("Baralho", e_deal),
    "cacaniquel": ("Caça-níquel", e_roll), "cruzada": ("Cruzada", e_slide), "domino": ("Dominó", e_flip), "suave": ("Suave", e_soft),
    "neon": ("Moldura de luz", e_neon), "lencol": ("Ondulando", e_wave),
    "montagem": ("Montagem", _film("e_build")), "foco": ("Entrando em foco", _film("e_focus")),
}


# ---- Vez das ofertas: (look, ato, instante, segundos de cada vez) ------------
def _round(act: Act, t: float, each: float) -> tuple[list[int], float, bool, bool]:
    place = min(len(act.rounds) - 1, int(t / each))
    return act.rounds[place], t - place * each, place == 0, place == len(act.rounds) - 1


def v_grow(look: Look, act: Act, t: float, each: float):
    """Em cada TV, a oferta da vez cresce e o resto escurece."""
    from PIL import Image
    lit, at, first, last = _round(act, t, each)
    inside, outside = ease_out(at / .22), ease_out((each - at) / .22)
    strength = min(inside, outside)
    if first and at < .22:
        frame = Image.blend(act.full, act.dark, inside)
    elif last and at > each - .22:
        frame = Image.blend(act.full, act.dark, outside)
    else:
        frame = act.dark.copy()
    for index in lit:
        clean(look, frame, act.shade, act.cards[index])
        draw_card(look, frame, act.cards[index], 1 + .07 * strength, photo=.05 * strength * (at / each), price=.13 * wave((at - .35) / .42))
    return frame


def v_shine(look: Look, act: Act, t: float, each: float):
    """Nada escurece: um brilho passa pela oferta da vez e o preço pulsa."""
    from PIL import Image, ImageChops, ImageDraw
    frame = act.full.copy()
    lit, at, _first, _last = _round(act, t, each)
    stage = look.stage
    for index in lit:
        card = act.cards[index]
        clean(look, frame, act.base, card)
        draw_card(look, frame, card, 1 + .022 * wave(at / each), price=.17 * wave((at - .55) / .45))
        x, y, w, h = card.box
        box = tuple(round(v) for v in stage.box(x, y, w, h))
        size = (max(1, box[2] - box[0]), max(1, box[3] - box[1]))
        go = (at - .08) / .70
        if 0 < go < 1:
            band = Image.new("L", size, 0)
            front, lean, wide = -size[0] * .4 + size[0] * 1.8 * smooth(go), 120 * stage.kx, size[0] * .20
            ImageDraw.Draw(band).polygon([(front + lean, 0), (front + lean + wide, 0), (front + wide - lean, size[1]), (front - lean, size[1])], fill=120)
            if not card.framed:  # o brilho passa só por cima do produto e das letras
                band = ImageChops.multiply(band, _silhouette(card, box, size))
            frame.paste((255, 255, 255), box[:2], band)
    return frame


def _silhouette(card: Card, box: tuple[int, ...], size: tuple[int, int]):
    from PIL import Image
    mask = Image.new("L", size, 0)
    whole = card.whole.image
    mask.paste(whole.getchannel("A").point(lambda v: 255 if v > 200 else 0), (round(card.whole.x - whole.width / 2) - box[0], round(card.whole.y - whole.height / 2) - box[1]))
    return mask


def v_neon(look: Look, act: Act, t: float, each: float):
    """Um tubo de luz corre em volta da oferta da vez."""
    from PIL import Image
    lit, at, _first, _last = _round(act, t, each)
    total = each * len(act.rounds)
    soft = min(_clamp(t / .3), _clamp((total - t) / .3))
    frame = Image.blend(act.full, act.dark, .55 * soft)
    ground = Image.blend(act.base, act.shade, .55 * soft)
    for index in lit:
        card = act.cards[index]
        strength = min(ease_out(at / .15), ease_out((each - at) / .15))
        clean(look, frame, ground, card)
        draw_card(look, frame, card, 1 + .04 * strength, price=.12 * wave((at - .35) / .4))
        tube(look, frame, card.box, at * .62, .46, strength=strength, grow=12 + w_extra(card) * strength)
        tube(look, frame, card.box, at * .62 + .5, .46, strength=strength, grow=12 + w_extra(card) * strength)
    return frame


def w_extra(card: Card) -> float:
    return .02 * min(card.box[2], card.box[3])


def v_flip(look: Look, act: Act, t: float, each: float):
    """A oferta da vez vira e mostra o preço do tamanho do cartão."""
    frame = act.full.copy()
    lit, at, _first, _last = _round(act, t, each)
    turn = .34
    for index in lit:
        card, back = act.cards[index], act.backs[index]
        go = at / turn if at < each / 2 else (each - at) / turn
        room = 13 if card.framed else 26
        # Apaga o cartão parado enquanto o que vira passa por cima.
        box = tuple(round(v) for v in look.stage.box(card.box[0] - room, card.box[1] - room, card.box[2] + 2 * room, card.box[3] + 2 * room))
        frame.paste(act.base.crop(box), box[:2])
        if go < .5:
            look.stage.draw(frame, card.whole, 1 + .10 * wave(_clamp(go)), sx=max(.02, math.cos(_clamp(go) * math.pi)))
        else:
            beat = .05 * wave((at - turn - .30) / .40)
            look.stage.draw(frame, back, 1 + .10 * wave(_clamp(go)) + beat, sx=max(.02, -math.cos(_clamp(go) * math.pi)))
    return frame


def v_beat(look: Look, act: Act, t: float, each: float):
    """Batida: os preços pulsam no compasso e os cartões dão um pulinho em onda."""
    frame = act.base.copy()
    total = each * max(1, len(act.rounds))
    soft = min(_clamp(t / .4), _clamp((total - t) / .4))
    for card in act.cards:
        phase = t * 1.75 - card.cx / WIDTH * 1.6 - (.25 if card.cy > HEIGHT / 2 else 0)
        hop = max(0.0, math.sin(phase * math.pi * 2)) ** 6 * soft
        draw_card(look, frame, card, 1 + .020 * hop, photo=.035 * hop, price=.15 * hop, dy=-17 * hop)
    return frame


def v_trio(look: Look, act: Act, t: float, each: float):
    """Cada TV mostra uma oferta inteira; as três trocam juntas."""
    from PIL import ImageDraw
    stage = look.stage
    order = list(range(len(act.solos)))
    groups = [order[i:i + 3] for i in range(0, len(order), 3)]
    while len(groups[-1]) < 3:
        groups[-1].append(order[(groups[-1][-1] + 1) % len(order)] if len(order) > 1 else order[0])
    total = each * len(act.rounds)
    span = total / len(groups)
    place = min(len(groups) - 1, int(t / span))
    at = t - place * span
    frame = act.base.copy()
    ImageDraw.Draw(frame).rectangle((0, 0, *stage.size), fill=look.deep)
    if look.effect is not None:
        look.effect.draw(frame, t)
    for screen, index in enumerate(groups[place]):
        solo = act.solos[index]
        come = spring((at - screen * .10) / .50)
        leave = ease_in((at - span + .34 - screen * .05) / .30) if place + 1 < len(groups) else 0.0
        dy = (1 - come) * (HEIGHT if screen % 2 else -HEIGHT) + leave * (HEIGHT if screen % 2 else -HEIGHT) * 1.05
        stage.draw(frame, solo, 1 + .012 * wave(at / span), dx=screen * TV, dy=dy)
    return frame


def v_spot(look: Look, act: Act, t: float, each: float):
    """Holofotes passeiam pelas ofertas, um em cada TV."""
    from PIL import Image, ImageDraw, ImageFilter
    total = each * len(act.rounds)
    soft = min(_clamp(t / .35), _clamp((total - t) / .35))
    lit, at, first, _last = _round(act, t, each)
    place = min(len(act.rounds) - 1, int(t / each))
    before = act.rounds[place - 1] if not first else lit
    small = (max(96, look.stage.size[0] // 8), max(30, look.stage.size[1] // 8))
    kx, ky = small[0] / WIDTH, small[1] / HEIGHT
    mask = Image.new("L", small, 0)
    pen = ImageDraw.Draw(mask)
    go = smooth(at / .42)
    for old, new in zip(before, lit, strict=False):
        a, b = act.cards[old], act.cards[new]
        x, y = a.cx + (b.cx - a.cx) * go, a.cy + (b.cy - a.cy) * go
        rx, ry = b.box[2] * .60, b.box[3] * .74
        pen.ellipse(((x - rx) * kx, (y - ry) * ky, (x + rx) * kx, (y + ry) * ky), fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(small[1] / 26)).resize(look.stage.size, Image.Resampling.BILINEAR)
    lighted = act.full.copy()
    for index in lit:
        clean(look, lighted, act.base, act.cards[index])
        draw_card(look, lighted, act.cards[index], 1.0, price=.16 * wave((at - .55) / .42))
    frame = Image.composite(lighted, act.dark, mask)
    return Image.blend(act.full, frame, soft) if soft < 1 else frame


def v_lift(look: Look, act: Act, t: float, each: float):
    """Uma onda passa por baixo dos cartões; quem está na crista cresce."""
    frame = act.base.copy()
    total = each * len(act.rounds)
    soft = min(_clamp(t / .5), _clamp((total - t) / .5))
    crest = (t / 2.6 % 1) * (WIDTH + 2400) - 1200
    for card in sorted(act.cards, key=lambda c: -abs(c.cx - crest)):
        near = max(0.0, 1 - abs(card.cx - crest) / 950) ** 2 * soft
        draw_card(look, frame, card, 1 + .065 * near, photo=.05 * near, price=.10 * near, dy=-14 * near)
    return frame


TURNS = {
    "crescer": ("Cresce uma por TV", v_grow), "brilho": ("Brilho passando", v_shine), "luz": ("Luz correndo em volta", v_neon),
    "virar": ("Vira e mostra o preço", v_flip), "batida": ("Preços no compasso", v_beat), "trio": ("Uma oferta inteira por TV", v_trio),
    "holofote": ("Holofotes", v_spot), "crista": ("Onda nos cartões", v_lift),
    "foco": ("Foco de cinema", _film("v_focus")),
}


# --------------------------------------------------------------------------
# Destaque nas três TVs
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Giant:
    name: Sprite | None
    photo: Sprite | None
    digits: Sprite | None  # só o preço, sem plaqueta
    note: Sprite | None
    back: Any  # fundo escuro da campanha
    label: str = ""
    mode: str = "quadro"  # solta, tela ou quadro: como a foto aparece
    living: str = ""  # foto viva: brilho, gotas ou vapor


PLATE = (2 * TV + 130, 190, TV - 260, 700)
PANEL = (TV + 60, 60, TV - 120, HEIGHT - 120)


def _rounded(look: Look, frame, box: tuple[float, float, float, float], radius: float, fill: str, *, scale: float = 1.0, dy: float = 0.0, dx: float = 0.0) -> None:
    """Retângulo arredondado com canto redondo no painel, apesar do vídeo espremido."""
    stage = look.stage
    x, y, w, h = box
    cx, cy = x + w / 2 + dx, y + h / 2 + dy
    w, h = w * scale, h * scale
    shape = _round_mask(max(1, round(w * stage.kx)), max(1, round(h * stage.ky)), max(1, round(radius * scale * stage.kx)), max(1, round(radius * scale * stage.ky)))
    frame.paste(rgb(fill), (round((cx - w / 2) * stage.kx), round((cy - h / 2) * stage.ky)), shape)


@lru_cache(maxsize=48)
def _round_mask(w: int, h: int, rx: int, ry: int):
    from PIL import Image, ImageDraw
    rx, ry = min(rx, w // 2), min(ry, h // 2)
    mask = Image.new("L", (w, h), 255)
    if rx < 1 or ry < 1:
        return mask
    corner = Image.new("L", (rx * 8, ry * 8), 0)
    ImageDraw.Draw(corner).ellipse((0, 0, rx * 8 - 1, ry * 8 - 1), fill=255)
    corner = corner.resize((rx * 2, ry * 2), Image.Resampling.LANCZOS)
    for ox, oy, part in ((0, 0, (0, 0, rx, ry)), (w - rx, 0, (rx, 0, 2 * rx, ry)), (0, h - ry, (0, ry, rx, 2 * ry)), (w - rx, h - ry, (rx, ry, 2 * rx, 2 * ry))):
        mask.paste(corner.crop(part), (ox, oy))
    return mask


def _slam(t: float, beat: float = 1.5) -> tuple[float, float] | None:
    """(escala, opacidade) de um preço que bate e depois pulsa."""
    if t <= 0:
        return None
    if t < .17:
        return 1.5 - .5 * (t / .17) ** 2, _clamp(t / .08)
    again = (t - .17) % beat
    return 1 - .05 * wave((t - .17) / .16) + .045 * wave((again - beat + .5) / .32), 1.0


def _price(look: Look, frame, giant: Giant, t: float, *, plate: str | None = None, radius: float = 98, box=PLATE, dx: float = 0.0, dy: float = 0.0) -> None:
    found = _slam(t)
    if found is None:
        return
    scale, opacity = found
    if plate and opacity > .3:
        _rounded(look, frame, box, radius, plate, scale=scale, dx=dx, dy=dy)
    look.stage.draw(frame, giant.digits, scale, opacity, dx, dy)


def _name(look: Look, frame, giant: Giant, t: float, *, dx: float = 0.0, side: bool = False) -> None:
    come = ease_out(t / .45)
    look.stage.draw(frame, giant.name, 1.0, ease_out(t / .35), dx=dx - (260 * (1 - come) if side else 0), dy=0 if side else 110 * (1 - come))
    look.stage.draw(frame, giant.note, 1.0, ease_out((t - .5) / .4), dx=dx)


def _panel(look: Look, frame, giant: Giant, *, scale: float = 1.0, dy: float = 0.0, fill: str = "#FFFFFF") -> None:
    """Quadro branco atrás da foto, só para quem escolheu."""
    if giant.mode == "quadro":
        _rounded(look, frame, PANEL, 70, fill, scale=scale, dy=dy)


def _photo(look: Look, frame, giant: Giant, t: float, *, base: float = 1.0, dx: float = 0.0, dy: float = 0.0) -> None:
    if giant.mode == "tela":
        if t > 0:  # enche a TV do meio e vai se aproximando; nada passa para as outras TVs
            _alive(look, frame, giant, 1.14 - .13 * ease_out(t / .5) + .008 * t, ease_out(t / .22), t, clip=(TV, 0, 2 * TV, HEIGHT))
        return
    if t > 0:
        _alive(look, frame, giant, base * (.78 + .22 * spring(t / .5)) * (1 + .010 * t), ease_out(t / .25), t, dx=dx, dy=dy)


def _alive(look: Look, frame, giant: Giant, scale: float, opacity: float, t: float, *, dx: float = 0.0, dy: float = 0.0,
           clip: tuple[float, float, float, float] | None = None) -> None:
    """A foto do destaque; viva, balança de leve e ganha brilho, gotas ou vapor."""
    photo = giant.photo
    if photo is None or not giant.living:
        look.stage.draw(frame, photo, scale, opacity, dx, dy, clip=clip)
        return
    from .tv_scenery import enliven, sway
    if giant.mode == "solta":
        photo = sway(photo, t)
    look.stage.draw(frame, photo, scale, opacity, dx, dy, clip=clip)
    enliven(look, frame, photo, giant.living, t - .7, scale=scale, dx=dx, dy=dy, opacity=opacity, clip=clip)


def _dark(look: Look, giant: Giant, t: float):
    frame = giant.back.copy()
    if look.effect is not None:
        look.effect.draw(frame, t)
    return frame


def g_classic(look: Look, giant: Giant, t: float):
    """Nome, foto e preço, um em cada TV."""
    frame = _dark(look, giant, t)
    _panel(look, frame, giant)
    _name(look, frame, giant, t - .30)
    _photo(look, frame, giant, t - .48)
    _price(look, frame, giant, t - .92, plate=look.color)
    return frame


def _rays(look: Look, frame, t: float, center: tuple[float, float], color: str, count: int = 18, turn: float = .16) -> None:
    from PIL import ImageDraw
    stage, pen = look.stage, ImageDraw.Draw(frame)
    cx, cy = center
    for index in range(count):
        a, b = (2 * math.pi * (index + part) / count + t * turn for part in (0, .5))
        pen.polygon([(cx * stage.kx, cy * stage.ky), ((cx + 6200 * math.cos(a)) * stage.kx, (cy + 6200 * math.sin(a)) * stage.ky),
                     ((cx + 6200 * math.cos(b)) * stage.kx, (cy + 6200 * math.sin(b)) * stage.ky)], fill=color)


def _splash(look: Look, frame, center: tuple[float, float], radius: float, fill: str, points: int = 22, depth: float = .13, turn: float = 0.0) -> None:
    """Estouro de ofertas: estrela de muitas pontas."""
    from PIL import ImageDraw
    stage = look.stage
    ring = []
    for index in range(points * 2):
        reach = radius * (1 if index % 2 == 0 else 1 - depth)
        angle = math.pi * index / points + turn
        ring.append(((center[0] + reach * math.cos(angle)) * stage.kx, (center[1] + reach * math.sin(angle)) * stage.ky))
    ImageDraw.Draw(frame).polygon(ring, fill=fill)


def g_burst(look: Look, giant: Giant, t: float):
    """Raios girando atrás de tudo e a foto num estouro branco."""
    from PIL import Image
    stage = look.stage
    frame = Image.new("RGB", stage.size, look.color if light_of(look.color) < 150 else mix(look.color, "#000000", .35))
    _rays(look, frame, t, (WIDTH / 2, HEIGHT / 2), mix(look.color, "#FFFFFF", .13) if light_of(look.color) < 150 else mix(look.color, "#000000", .22))
    if look.effect is not None:
        look.effect.draw(frame, t)
    come = spring((t - .18) / .5)
    middle = (WIDTH / 2, HEIGHT / 2)
    if come > 0 and giant.mode != "tela":
        white = giant.mode == "quadro"
        _splash(look, frame, middle, (590 if white else 640) * come, look.accent, turn=t * .10)
        _splash(look, frame, middle, (548 if white else 586) * come, "#FFFFFF" if white else look.bright, turn=t * .10)
    _photo(look, frame, giant, t - .42, base=.80 if giant.mode == "quadro" else .96)
    _name(look, frame, giant, t - .30)
    found = _slam(t - .90)
    if found is not None:
        scale, opacity = found
        _rounded(look, frame, PLATE, 120, look.accent, scale=scale * 1.02)
        _rounded(look, frame, (PLATE[0] + 22, PLATE[1] + 22, PLATE[2] - 44, PLATE[3] - 44), 100, look.deep, scale=scale)
        stage.draw(frame, giant.digits, scale * .97, opacity)
    return frame


def g_stage(look: Look, giant: Giant, t: float):
    """Palco: fachos de luz varrem o painel e param em cima do produto."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    stage = look.stage
    frame = Image.blend(giant.back, Image.new("RGB", stage.size, "#000000"), .45)
    small = (max(96, stage.size[0] // 6), max(40, stage.size[1] // 6))
    kx, ky = small[0] / WIDTH, small[1] / HEIGHT
    lights = Image.new("L", small, 0)
    pen = ImageDraw.Draw(lights)
    calm = smooth((t - .1) / .9)
    for index, (top, aim) in enumerate(((900, 960), (2300, 2700), (3460, 3060), (4860, 4800))):
        reach = aim + (1 - calm) * 1300 * math.sin(index * 1.9 + t * 4.2) + 60 * math.sin(t * .9 + index)
        pen.polygon([((top - 34) * kx, -10), ((top + 34) * kx, -10), ((reach + 420) * kx, (HEIGHT + 40) * ky), ((reach - 420) * kx, (HEIGHT + 40) * ky)], fill=255)
    fading = Image.linear_gradient("L").resize(small).point(lambda v: round(96 - 78 * v / 255))
    lights = ImageChops.multiply(lights.filter(ImageFilter.GaussianBlur(small[1] / 34)), fading)
    stage.glow(frame, lights, mix(look.accent, "#FFFFFF", .70))
    if look.effect is not None:
        look.effect.draw(frame, t)
    ImageDraw.Draw(frame).ellipse(stage.box(WIDTH / 2 - 900, 905, 1800, 250), fill=mix(look.bright, "#FFFFFF", .12))
    rise = spring((t - .18) / .6)
    if rise > 0:
        _panel(look, frame, giant, scale=.94, dy=(1 - rise) * 900)
        _photo(look, frame, giant, t - .40, base=.92 if giant.mode == "quadro" else .97)
    _name(look, frame, giant, t - .55)
    _price(look, frame, giant, t - 1.0, plate=look.color)
    return frame


def _line(text: str, size: int, color: str):
    from PIL import Image, ImageDraw
    face = font("SRAnton-Regular.ttf", size)
    box = face.getbbox(text)
    image = Image.new("RGBA", (max(1, box[2] + 8), max(1, box[3] + 8)), (*rgb(color), 0))
    ImageDraw.Draw(image).text((0, 0), text, font=face, fill=color)
    return image.crop((0, box[1], image.width, box[3] + 4))


@lru_cache(maxsize=12)
def _ticker(text: str, color: str, kx: float, ky: float):
    """Faixa com o nome repetido, já no tamanho do vídeo."""
    stage = Stage((max(1, round(WIDTH * kx)), max(1, round(HEIGHT * ky))))
    return stage.fit(_line(f"{text}   •   ", 420, color))


def g_ticker(look: Look, giant: Giant, t: float):
    """Manchete: o nome corre gigante nas três TVs, atrás do produto."""
    stage = look.stage
    frame = giant.back.copy()
    band = _ticker(giant.label or "OFERTA", mix(look.deep, look.accent, .22), stage.kx, stage.ky)
    wide = band.width
    for row, (top, speed) in enumerate(((70, 330), (640, -270))):
        shift = (speed * stage.kx * t) % wide
        x = -shift if speed > 0 else shift - wide
        x -= wide if x > 0 else 0
        while x < stage.size[0]:
            frame.paste(band, (round(x), round(top * stage.ky)), band)
            x += wide
        del row
    if look.effect is not None:
        look.effect.draw(frame, t)
    _panel(look, frame, giant, scale=.90 + .10 * spring((t - .1) / .45))
    _photo(look, frame, giant, t - .35)
    if t > .40 and giant.name is not None:
        come = ease_out((t - .40) / .4)
        _rounded(look, frame, (90, 130, TV - 200, 800), 60, look.color, dx=-1900 * (1 - come))
        stage.draw(frame, giant.name, .90, dx=-1900 * (1 - come) + 25, dy=15)
        stage.draw(frame, giant.note, .9, ease_out((t - 1.0) / .4), dy=-105)
    _price(look, frame, giant, t - .92, plate=look.color)
    return frame


def g_close(look: Look, giant: Giant, t: float):
    """De pertinho: a primeira TV mostra o produto tão perto que não cabe."""
    from PIL import ImageDraw
    stage = look.stage
    frame = _dark(look, giant, t)
    pen = ImageDraw.Draw(frame)
    pen.rectangle(stage.box(0, 0, TV, HEIGHT), fill="#FFFFFF" if giant.mode == "quadro" else look.bright)
    if giant.photo is not None and giant.mode == "tela":
        _alive(look, frame, giant, 1.04 + .012 * t, ease_out(t / .3), t, dx=-TV, clip=(0, 0, TV, HEIGHT))
    elif giant.photo is not None:
        tall = giant.photo.image.height / stage.ky
        close = 1480 / max(tall, 1) * (1.06 + .035 * t)
        _alive(look, frame, giant, close, ease_out(t / .3), t, dx=-TV + 110 * math.sin(t * .22), dy=-70 * math.sin(t * .3 + .5), clip=(0, 0, TV, HEIGHT))
    come = spring((t - .30) / .5)
    if come > 0:
        _rounded(look, frame, (TV + 90, 90, TV - 180, HEIGHT - 180), 80, look.color, scale=come)
    stage.draw(frame, giant.name, 1.0, ease_out((t - .5) / .35), dx=TV, dy=30 + 110 * (1 - ease_out((t - .5) / .45)))
    stage.draw(frame, giant.note, 1.0, ease_out((t - 1.0) / .4), dx=TV, dy=-95)
    _price(look, frame, giant, t - .95, plate=look.color)
    return frame


@lru_cache(maxsize=6)
def _reel(color: str, kx: float, ky: float):
    """Algarismos borrados de uma roleta girando: ninguém lê um preço errado."""
    from PIL import Image
    stage = Stage((max(1, round(WIDTH * kx)), max(1, round(HEIGHT * ky))))
    strip = Image.new("RGBA", (1300, 2600), (*rgb(color), 0))
    chance = Random(3)
    for column in range(4):
        for row in range(8):
            digit = _line(str(chance.randrange(10)), 300, color)
            strip.alpha_composite(digit, (60 + column * 310, row * 325))
    strip = strip.resize((1300, 15), Image.Resampling.BOX).resize((1300, 2600), Image.Resampling.BICUBIC)
    return stage.fit(strip)


def g_spin(look: Look, giant: Giant, t: float):
    """Roleta: o preço gira, freia e para no valor certo com um clarão."""
    from PIL import Image
    stage = look.stage
    frame = _dark(look, giant, t)
    _panel(look, frame, giant)
    _name(look, frame, giant, t - .25)
    _photo(look, frame, giant, t - .40)
    x, y, w, h = PLATE
    come = spring((t - .30) / .4)
    if come <= 0:
        return frame
    stop = 1.75
    _rounded(look, frame, (x - 26, y - 26, w + 52, h + 52), 118, look.accent if int(t * 6) % 2 or t > stop else mix(look.accent, "#FFFFFF", .6), scale=come)
    _rounded(look, frame, PLATE, 98, look.color if light_of(look.color) < 150 else look.deep, scale=come)
    if t < stop:
        if come > .9:
            reel = _reel("#FFFFFF", stage.kx, stage.ky)
            tall = reel.height
            offset = round(tall * (2.4 * t % 1))
            box = (round((x + 60) * stage.kx), round((y + 40) * stage.ky), round((x + w - 60) * stage.kx), round((y + h - 40) * stage.ky))
            window = Image.new("RGBA", (box[2] - box[0], box[3] - box[1]), (255, 255, 255, 0))
            left = (window.width - reel.width) // 2
            for at in (offset - tall, offset):
                window.paste(reel, (left, at))
            frame.paste(window, box[:2], window)
    else:
        since = t - stop
        stage.draw(frame, giant.digits, 1 + .22 * (1 - ease_out(since / .22)) + .045 * wave((since % 1.4 - .9) / .32))
        if since < .30:
            _rounded(look, frame, PLATE, 98, "#FFFFFF") if since < .05 else None
    return frame


def g_neon(look: Look, giant: Giant, t: float):
    """Letreiro de neon: tudo apagado, os tubos acendem um a um."""
    from PIL import Image
    stage = look.stage
    frame = Image.blend(giant.back, Image.new("RGB", stage.size, "#000000"), .62)

    def flicker(at: float) -> float:
        return 0.0 if at < 0 else (1.0, .2, .9, .3, 1.0)[min(4, int(at / .07))]
    tube(look, frame, (70, 120, TV - 140, 820), t * .22, 1.0 if t > 1 else _clamp((t - .1) / .7), strength=flicker(t - .1))
    stage.draw(frame, giant.name, .92, flicker(t - .55), dy=20)
    stage.draw(frame, giant.note, .9, flicker(t - 1.1), dy=-95)
    if t > .7:
        _panel(look, frame, giant, scale=.93, fill="#FFFFFF" if flicker(t - .7) > .5 else "#777777")
        _photo(look, frame, giant, t - .78, base=.92)
    tube(look, frame, (PANEL[0] + 24, PANEL[1] + 6, PANEL[2] - 48, PANEL[3] - 12), t * .35, .42, strength=flicker(t - .7))
    tube(look, frame, (PANEL[0] + 24, PANEL[1] + 6, PANEL[2] - 48, PANEL[3] - 12), t * .35 + .5, .42, strength=flicker(t - .7))
    if t > 1.05:
        stage.draw(frame, giant.digits, 1 + .04 * wave((t % 1.4 - .9) / .32), flicker(t - 1.05))
    tube(look, frame, PLATE, -t * .30 % 1, 1.0, strength=flicker(t - .95))
    return frame


def g_blocks(look: Look, giant: Giant, t: float):
    """Blocos de cor: cada TV recebe um painel inteiro, um de cima e outro de baixo."""
    from PIL import ImageDraw
    stage = look.stage
    frame = _dark(look, giant, t)
    pen = ImageDraw.Draw(frame)
    strong = look.color if light_of(look.color) < 150 else look.deep
    for screen, fill in enumerate((strong, "#FFFFFF" if giant.mode == "quadro" else look.bright, look.accent)):
        come = ease_out((t - .08 - screen * .10) / .42)
        dy = (1 - come) * HEIGHT * (1 if screen % 2 else -1)
        pen.rectangle(stage.box(screen * TV, dy, TV + 2, HEIGHT), fill=fill)
    _name(look, frame, giant, t - .50, side=True)
    _photo(look, frame, giant, t - .42, base=1.08 if giant.mode == "quadro" else 1.0)
    box = (PLATE[0] + 10, PLATE[1] - 30, PLATE[2] - 20, PLATE[3] + 60)
    _price(look, frame, giant, t - .80, plate=strong, radius=60, box=box)
    return frame


GIANTS = {
    "classico": ("Nome, foto e preço", g_classic), "estouro": ("Estouro de ofertas", g_burst), "palco": ("Palco com holofotes", g_stage),
    "manchete": ("Nome correndo", g_ticker), "pertinho": ("Bem de perto", g_close), "roleta": ("Preço na roleta", g_spin),
    "neon": ("Letreiro de neon", g_neon), "blocos": ("Blocos de cor", g_blocks),
    "mercado": ("No balcão do mercado", _film("g_market")), "cinema": ("Cinema", _film("g_cinema")),
}

__all__ = ["GAP", "MARGIN", "Act", "Card", "Effect", "Giant", "Look", "Sprite", "Stage", "ENTRANCES", "GIANTS", "TRANSITIONS", "TURNS"]
