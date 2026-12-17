"""Cenário vivo e foto viva do painel animado.

O cenário fica entre o fundo e as ofertas: brasa no churrasco, gelo na cerveja, neve e luzes no Natal.
Nunca passa na frente de nome, foto ou preço. Tudo é calculado a partir do instante ``t``, então a prévia
e a gravação mostram a mesma coisa, mesmo com vários quadros sendo desenhados ao mesmo tempo.
"""
from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Iterable
from functools import lru_cache
from random import Random
from threading import local
from typing import Any

from .tv_motion import Act, Card, Effect, Look, Sprite, Stage, mix, rgb
from .video_export import _clamp
from .wall_export import ART_W, HEIGHT, TV, WIDTH

SOFT = (960, 360)  # fumaça, névoa e brilho são desenhados pequenos e esticados

SCENES: dict[str, tuple[str, str]] = {
    "auto": ("Combina com a campanha", "Escolhe pela campanha de cada tela"),
    "brasa": ("Brasa e fumaça", "Fogo baixo, fumaça subindo e faíscas"),
    "gelo": ("Gelo", "Névoa fria, geada nos cantos e gotas escorrendo"),
    "natal": ("Natal", "Pisca-pisca, neve caindo e neve no chão"),
    "folhas": ("Folhas e sol", "Raios de sol e folhas caindo"),
    "cafe": ("Café quente", "Vapor subindo e grãos de café"),
    "mar": ("Fundo do mar", "Luz na água e bolhas"),
    "espuma": ("Espuma", "Espuma embaixo e bolhas de sabão"),
    "fogos": ("Fogos", "Fogos de artifício e pó dourado"),
    "festa": ("Festa", "Balões subindo e confete"),
    "luzes": ("Luzes", "Pontos de luz passeando devagar"),
}
_WORDS = (
    ("natal", r"natal|hohoho|papai noel"), ("fogos", r"ano.?novo|fim.?de.?ano|reveillon|virada"), ("festa", r"anivers|folia|carnaval|junin|festa|baby|crianc"),
    ("mar", r"pescad|peixe|semana santa"), ("gelo", r"gelad|bebida|cervej|sorvet"), ("cafe", r"cafe|pao|padaria|bateu a fome|bateu.?a.?fome"),
    ("folhas", r"verde|hortifr|feira|pascoa"), ("espuma", r"limpeza|higiene"), ("brasa", r"file|acougue|churras|carne|rodeio|quente|relampago"),
)
_BY_CATEGORY = {"acougue": "brasa", "bebidas": "gelo", "hortifruti": "folhas", "limpeza": "espuma", "higiene": "espuma", "padaria": "cafe"}


def _plain(text: object) -> str:
    return unicodedata.normalize("NFKD", str(text or "")).encode("ascii", "ignore").decode().lower().replace("-", " ").replace("_", " ")


def scene_for(page, items: Iterable[dict[str, Any]]) -> str:
    """O cenário que combina: pela campanha e, na falta dela, pelo que mais tem na tela."""
    from .product_categories import category_of
    said = _plain(" ".join(str(page.metadata.get(key) or "") for key in ("campaign_id", "campaign_label", "campaign_name")))
    for kind, words in _WORDS:
        if re.search(words, said):
            return kind
    found = [category_of(item["product"]) for item in items]
    top = max(set(found), key=found.count, default="")
    return _BY_CATEGORY.get(top, "luzes") if found.count(top) * 2 > len(found) else "luzes"


# --------------------------------------------------------------------------
# Texturas
# --------------------------------------------------------------------------
@lru_cache(maxsize=8)
def _cloud(size: tuple[int, int], seed: int, octaves: tuple[int, ...] = (4, 9, 20)):
    """Manchas macias que se repetem sem emenda, de 0 a 255."""
    from PIL import Image, ImageChops, ImageOps
    chance = Random(seed)
    total = Image.new("L", size)
    for place, cells in enumerate(octaves):
        across, down = cells * max(1, round(size[0] / size[1])), cells
        grid = Image.frombytes("L", (across, down), bytes(chance.randrange(256) for _ in range(across * down)))
        wide = Image.new("L", (across * 3, down * 3))
        for x in range(3):
            for y in range(3):
                wide.paste(grid, (x * across, y * down))
        layer = wide.resize((size[0] * 3, size[1] * 3), Image.Resampling.BICUBIC).crop((size[0], size[1], size[0] * 2, size[1] * 2))
        total = ImageChops.add(total, layer.point(lambda v, w=(.55, .30, .15)[place % 3]: round(v * w)))
    return ImageOps.equalize(total)


@lru_cache(maxsize=16)
def _rise(height: int, start: float, power: float):
    """Degradê vertical: 0 até ``start`` e 255 embaixo (``start`` > 1: 255 em cima)."""
    from PIL import Image
    column = []
    for y in range(height):
        share = (y / max(1, height - 1) - start) / (1 - start) if start <= 1 else 1 - y / max(1, height - 1) / (start - 1)
        column.append(round(255 * _clamp(share) ** power))
    return Image.frombytes("L", (1, height), bytes(column)).resize((SOFT[0], height))


def _levels(image, low: int, high: int):
    return image.point([round(255 * _clamp((v - low) / (high - low))) for v in range(256)])


def _dot(radius: float, color: str, *, soft: float = .5, fill: int = 255):
    from PIL import Image, ImageDraw, ImageFilter
    side = round(radius * 6)
    mask = Image.new("L", (side, side))
    ImageDraw.Draw(mask).ellipse((side / 2 - radius, side / 2 - radius, side / 2 + radius, side / 2 + radius), fill=fill)
    image = Image.new("RGBA", (side, side), color)
    image.putalpha(mask.filter(ImageFilter.GaussianBlur(radius * soft)))
    return image


def _drop(radius: float):
    """Gota de água: borda clara, miolo quase transparente e um ponto de luz."""
    from PIL import Image, ImageDraw, ImageFilter
    k = 4
    side, tall = round(radius * 2.6 * k), round(radius * 3.4 * k)
    mask = Image.new("L", (side, tall))
    pen = ImageDraw.Draw(mask)
    pen.ellipse((side * .12, tall * .22, side * .88, tall * .94), fill=255)
    pen.polygon([(side * .5, tall * .02), (side * .18, tall * .50), (side * .82, tall * .50)], fill=255)
    mask = mask.filter(ImageFilter.GaussianBlur(k * 1.2)).point(lambda v: 255 if v > 120 else 0)
    inner = mask.filter(ImageFilter.GaussianBlur(radius * k * .28))
    image = Image.new("RGBA", mask.size, "#EAF8FF")
    from PIL import ImageChops
    rim = ImageChops.multiply(mask, inner.point(lambda v: 235 - round(v * .72)))
    image.putalpha(rim)
    pen = ImageDraw.Draw(image)
    pen.ellipse((side * .28, tall * .42, side * .44, tall * .56), fill=(255, 255, 255, 250))
    pen.arc((side * .2, tall * .32, side * .8, tall * .88), 30, 110, fill=(255, 255, 255, 190), width=round(k * 1.4))
    return image.resize((round(side / k), round(tall / k)), Image.Resampling.LANCZOS)


def _leaf(color: str, vein: str, long: int = 92):
    from PIL import Image, ImageDraw
    k = 3
    image = Image.new("RGBA", (long * k, long * k))
    pen = ImageDraw.Draw(image)
    top, bottom = [], []
    for step in range(25):
        x = step / 24
        half = math.sin(x * math.pi) ** .8 * .24 * (1.15 - .3 * x)
        top.append(((.06 + .84 * x) * long * k, (.5 - half) * long * k))
        bottom.append(((.06 + .84 * x) * long * k, (.5 + half) * long * k))
    pen.polygon([*top, *reversed(bottom)], fill=color)
    pen.line([(.02 * long * k, .5 * long * k), (.90 * long * k, .5 * long * k)], fill=vein, width=round(2.2 * k))
    for step in range(2, 8):
        x = .06 + .84 * step / 10
        for side in (-1, 1):
            pen.line([(x * long * k, .5 * long * k), ((x + .10) * long * k, (.5 + side * .13) * long * k)], fill=vein, width=k)
    return image.resize((long, long), Image.Resampling.LANCZOS)


def _bean(long: int = 62):
    from PIL import Image, ImageDraw
    k = 4
    image = Image.new("RGBA", (long * k, long * k))
    pen = ImageDraw.Draw(image)
    pen.ellipse((.06 * long * k, .20 * long * k, .94 * long * k, .80 * long * k), fill="#4A2A16")
    pen.ellipse((.12 * long * k, .24 * long * k, .80 * long * k, .58 * long * k), fill="#6B4024")
    pen.line([((.12 + .76 * s / 20) * long * k, (.5 + .05 * math.sin(s / 20 * 6.28)) * long * k) for s in range(21)], fill="#2A150A", width=round(3.2 * k))
    return image.resize((long, long), Image.Resampling.LANCZOS)


def _balloon(color: str, wide: int = 150):
    from PIL import Image, ImageDraw, ImageFilter
    k, tall = 3, round(wide * 2.3)
    image = Image.new("RGBA", (wide * k, tall * k))
    pen = ImageDraw.Draw(image)
    w = wide * k
    pen.line([(w * (.5 + .05 * math.sin(s / 24 * 9)), w * (1.22 + s / 24 * 1.0)) for s in range(25)], fill=(255, 255, 255, 150), width=2 * k)
    pen.polygon([(w * .5, w * 1.14), (w * .43, w * 1.26), (w * .57, w * 1.26)], fill=mix(color, "#000000", .2))
    pen.ellipse((w * .04, w * .02, w * .96, w * 1.18), fill=color)
    shine = Image.new("L", image.size)
    ImageDraw.Draw(shine).ellipse((w * .20, w * .14, w * .44, w * .50), fill=170)
    image.paste("#FFFFFF", (0, 0), shine.filter(ImageFilter.GaussianBlur(w * .05)))
    return image.resize((wide, tall), Image.Resampling.LANCZOS)


def _bulb(color: str):
    """Lampadinha do pisca-pisca com a luz em volta."""
    from PIL import Image, ImageDraw, ImageFilter
    k = 3
    image = Image.new("RGBA", (130 * k, 130 * k), color)
    halo = Image.new("L", image.size)
    ImageDraw.Draw(halo).ellipse((34 * k, 34 * k, 96 * k, 96 * k), fill=150)
    image.putalpha(halo.filter(ImageFilter.GaussianBlur(13 * k)))
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((57 * k, 36 * k, 73 * k, 52 * k), 3 * k, fill="#2F3B35")
    pen.ellipse((50 * k, 48 * k, 80 * k, 92 * k), fill=mix(color, "#FFFFFF", .25))
    pen.ellipse((57 * k, 56 * k, 67 * k, 74 * k), fill=mix(color, "#FFFFFF", .85))
    return image.resize((130, 130), Image.Resampling.LANCZOS)


def _turned(stage: Stage, image, steps: int = 16) -> list[Any]:
    """A figura em várias posições do giro, já no tamanho do vídeo."""
    from PIL import Image
    return [stage.fit(image.rotate(-360 * step / steps, Image.Resampling.BICUBIC)) for step in range(steps)]


# --------------------------------------------------------------------------
# Cenário
# --------------------------------------------------------------------------
class Scenery:
    def __init__(self, stage: Stage, kind: str, accent: str = "#FFD23F", *, seed: int = 5) -> None:
        self.stage, self.kind, self.accent = stage, kind, accent
        chance = self.chance = Random(seed)
        self.dots: list[tuple[float, float, float, float, int]] = [
            (chance.uniform(0, WIDTH), chance.uniform(0, HEIGHT), chance.uniform(.6, 1.4), chance.uniform(0, 6.28), chance.randrange(60)) for _ in range(60)]
        self.air: Effect | None = None
        self._hour = local()
        extra = {"brasa": ("brasas", 70), "natal": ("neve", 110), "mar": ("bolhas", 34), "espuma": ("bolhas", 46), "fogos": ("estrelas", 70), "festa": ("confete", 46)}
        if kind in extra:
            self.air = Effect(stage, extra[kind][0], accent, amount=extra[kind][1], seed=seed + 8)
        getattr(self, f"_make_{kind}", lambda: None)()

    @property
    def clock(self) -> float:
        return getattr(self._hour, "at", 0.0)

    @clock.setter
    def clock(self, value: float) -> None:
        self._hour.at = value

    # ---- Desenho -----------------------------------------------------------
    def draw(self, frame, t: float, *, arts: tuple[float, ...] = (), strength: float = 1.0) -> None:
        """``arts``: onde está a página da arte, que fica quase limpa."""
        t += self.clock
        getattr(self, f"_draw_{self.kind}")(frame, t, arts, strength)
        if self.air is not None:
            for left, right in _rooms(arts):
                self.air.draw(frame, t, left=left, right=right, strength=.9 * strength)

    def _veil(self, frame, mask, color: str, strength: float, arts: tuple[float, ...], top: float = 0.0) -> None:
        """Pinta uma mancha pequena esticada; ``top``: de onde ela começa, de 0 a 1 da altura."""
        from PIL import Image, ImageChops
        if strength <= .01:
            return
        if arts:
            mask = ImageChops.multiply(mask, _room(arts, mask.size))
        width, height = self.stage.size
        start = round(height * top)
        mask = mask.point([round(v * _clamp(strength)) for v in range(256)]).resize((width, height - start), Image.Resampling.BICUBIC)
        frame.paste(rgb(color), (0, start), mask)

    def _put(self, frame, image, x: float, y: float, arts: tuple[float, ...], opacity: float = 1.0, scale: float = 1.0) -> None:
        if not any(art - 40 < x < art + ART_W + 40 for art in arts):
            self.stage.draw(frame, Sprite(image, x * self.stage.kx, y * self.stage.ky), scale, opacity)

    def _smoke(self, frame, t: float, color: str, strength: float, arts, *, up: float, side: float, top: float, low: int = 110, high: int = 235, fade: float = 1.6) -> None:
        from PIL import ImageChops
        height = round(SOFT[1] * (1 - top))
        size = (SOFT[0], height)
        one = ImageChops.offset(_cloud(size, 3), round(side * t) % size[0], round(-up * t) % height)
        two = ImageChops.offset(_cloud(size, 9, (6, 13)), round(-side * .6 * t) % size[0], round(-up * 1.7 * t) % height)
        mask = ImageChops.multiply(_levels(ImageChops.blend(one, two, .45), low, high), _rise(height, 0.0, fade))
        self._veil(frame, mask, color, strength, arts, top)

    # ---- Brasa ---------------------------------------------------------------
    def _draw_brasa(self, frame, t, arts, strength) -> None:
        from PIL import ImageChops
        height = round(SOFT[1] * .42)
        heat = ImageChops.offset(_cloud((SOFT[0], height), 21), round(34 * t) % SOFT[0], round(-46 * t) % height)
        glow = ImageChops.multiply(_rise(height, 0.0, 2.1), heat.point(lambda v: 130 + v * 125 // 255))
        beat = .88 + .12 * math.sin(t * 2.3) * math.sin(t * 1.1 + 1)
        self._veil(frame, glow, "#FF4A00", .78 * beat * strength, arts, .58)
        self._veil(frame, ImageChops.multiply(_rise(height, .55, 1.7), heat.point(lambda v: 70 + v * 185 // 255)), "#FFC247", .62 * beat * strength, arts, .58)
        self._smoke(frame, t, "#E4D3C2", .34 * strength, arts, up=26, side=9, top=.12, fade=.8)

    # ---- Gelo ----------------------------------------------------------------
    def _make_gelo(self) -> None:
        from PIL import Image, ImageChops
        self.drops = [self.stage.fit(_drop(radius)) for radius in (10, 13, 17, 22)]
        # Geada: mais fechada perto das bordas, com recorte de cristal.
        edge = Image.new("L", SOFT)
        pixels = edge.load()
        for y in range(SOFT[1]):
            for x in range(SOFT[0]):
                inside = (x % (SOFT[0] / 3)) / (SOFT[0] / 3)
                near = min(inside * 2.6, (1 - inside) * 2.6, (1 - y / SOFT[1]) * 1.25, y / SOFT[1] * 1.6)
                pixels[x, y] = round(255 * _clamp(1 - near * 2.3))
        crystal = ImageChops.difference(_cloud(SOFT, 31, (24, 52, 90)), _cloud(SOFT, 37, (30, 60, 100))).point(lambda v: 255 - v * 3 // 4)
        self.frost = _levels(ImageChops.multiply(edge, crystal), 25, 255)

    def _draw_gelo(self, frame, t, arts, strength) -> None:
        self._veil(frame, self.frost, "#EAF8FF", (.62 + .05 * math.sin(t * .8)) * strength, arts)
        self._smoke(frame, t, "#DDF4FF", .50 * strength, arts, up=3, side=30, top=.55, low=80, high=225, fade=1.2)
        for x, y, speed, phase, shape in self.dots[:44]:
            # Escorre, para um pouco e escorre de novo.
            run = t * .16 * speed + phase
            down = math.floor(run) + _clamp((run % 1 - .55) / .45) ** 2
            height = (y + 230 * down) % (HEIGHT + 120) - 60
            self._put(frame, self.drops[shape % 4], x, height, arts, .92 * strength)

    # ---- Natal ----------------------------------------------------------------
    def _make_natal(self) -> None:
        from PIL import Image, ImageDraw, ImageFilter
        self.bulbs = [self.stage.fit(_bulb(color)) for color in ("#FF2D2D", "#FFC928", "#2ECC5B", "#3D8BFF")]
        self.places: list[tuple[float, float]] = []
        span, sag, wire = TV / 3, 46, Image.new("RGBA", (WIDTH, 130))
        pen = ImageDraw.Draw(wire)
        curve = [(x, 14 + sag * (1 - (2 * (x % span) / span - 1) ** 2)) for x in range(0, WIDTH + 1, 12)]
        pen.line(curve, fill="#173B26", width=7, joint="curve")
        pen.line([(x, y - 2) for x, y in curve], fill="#3C7A52", width=2)
        self.wire = self.stage.sprite(wire, 0, 0)
        step = span / 5
        for number in range(round(WIDTH / step)):
            x = (number + .5) * step
            self.places.append((x, 14 + sag * (1 - (2 * (x % span) / span - 1) ** 2) + 30))
        snow = Image.new("L", (WIDTH // 2, 80))
        ImageDraw.Draw(snow).polygon([(0, 80), *[(x, 40 - 17 * math.sin(x / 210) - 9 * math.sin(x / 83 + 2) - 4 * math.sin(x / 31)) for x in range(0, WIDTH // 2 + 1, 4)],
                                      (WIDTH // 2, 80)], fill=255)
        bank = Image.new("RGBA", snow.size, "#F4FAFF")
        bank.putalpha(snow.filter(ImageFilter.GaussianBlur(1.6)))
        self.bank = self.stage.sprite(bank, 0, (HEIGHT - 150 + 8) / 1, source=.5)

    def _draw_natal(self, frame, t, arts, strength) -> None:
        stage = self.stage
        for left, right in _rooms(arts):
            stage.draw(frame, self.bank, 1.0, strength, clip=(left, 0, right, HEIGHT))
            stage.draw(frame, self.wire, 1.0, strength, clip=(left, 0, right, HEIGHT))
        for number, (x, y) in enumerate(self.places):
            # Dois grupos se revezam devagar: acende um, apaga o outro.
            lit = .62 + .38 * math.sin(t * 2.4 + (number % 2) * math.pi + number * .05)
            self._put(frame, self.bulbs[number % 4], x, y, arts, _clamp(.28 + .72 * lit) * strength)

    # ---- Folhas ---------------------------------------------------------------
    def _make_folhas(self) -> None:
        self.leaves = [_turned(self.stage, _leaf(*colors, long)) for colors, long in
                       ((("#58B947", "#2E7D2B"), 96), (("#8FD14F", "#4F9A2A"), 78), (("#2F8F3A", "#1C5E26"), 110), (("#C5E36A", "#7FA92F"), 70))]

    def _draw_folhas(self, frame, t, arts, strength) -> None:
        from PIL import Image, ImageDraw, ImageFilter
        small = Image.new("L", (240, 90))
        pen = ImageDraw.Draw(small)
        for number in range(9):
            start = (number * 31 - 10 + 5 * math.sin(t * .35 + number)) % 260 - 10
            wide = 5 + 3 * math.sin(t * .5 + number * 2)
            light = round(120 + 70 * math.sin(t * .6 + number * 1.7))
            pen.polygon([(start, -2), (start + wide, -2), (start + wide + 46, 92), (start + 34, 92)], fill=max(30, light))
        beams = small.filter(ImageFilter.GaussianBlur(2.2)).resize(SOFT, Image.Resampling.BICUBIC)
        from PIL import ImageChops
        self._veil(frame, ImageChops.multiply(beams, _rise(SOFT[1], 1.95, .8)), "#FFF6BE", .55 * strength, arts)
        for x, y, speed, phase, shape in self.dots[:34]:
            height = (y + 74 * speed * t) % (HEIGHT + 200) - 100
            side = x + 95 * math.sin(phase + t * .8 * speed)
            turn = self.leaves[shape % 4]
            self._put(frame, turn[int((phase + t * .9 * speed + .6 * math.sin(t * .8 * speed)) / 6.283 * len(turn)) % len(turn)], side, height, arts, strength)

    # ---- Café -----------------------------------------------------------------
    def _make_cafe(self) -> None:
        self.beans = _turned(self.stage, _bean())

    def _draw_cafe(self, frame, t, arts, strength) -> None:
        self._veil(frame, _rise(round(SOFT[1] * .45), 0.0, 1.8), "#FFB25B", (.36 + .04 * math.sin(t * .9)) * strength, arts, .55)
        for x, y, speed, phase, _shape in self.dots[:22]:
            height = (y + 58 * speed * t) % (HEIGHT + 160) - 80
            self._put(frame, self.beans[int((phase + t * .8 * speed) / 6.283 * 16) % 16], x + 30 * math.sin(phase + t * .6), height, arts, strength)
        self._smoke(frame, t, "#FFF6EA", .60 * strength, arts, up=44, side=5, top=.10, low=125, high=235, fade=1.0)

    # ---- Mar ------------------------------------------------------------------
    def _draw_mar(self, frame, t, arts, strength) -> None:
        from PIL import ImageChops
        one = ImageChops.offset(_cloud(SOFT, 41, (7, 15)), round(17 * t) % SOFT[0], round(7 * t) % SOFT[1])
        two = ImageChops.offset(_cloud(SOFT, 43, (7, 16)), round(-13 * t) % SOFT[0], round(-5 * t) % SOFT[1])
        web = ImageChops.difference(one, two).point([round(255 * _clamp(1 - v / 46) ** 2) for v in range(256)])
        self._veil(frame, ImageChops.multiply(web, _rise(SOFT[1], 2.15, .7)), "#C9F8FF", .50 * strength, arts)
        self._veil(frame, _rise(round(SOFT[1] * .5), 0.0, 1.5), "#00365E", .45 * strength, arts, .5)

    # ---- Espuma -----------------------------------------------------------------
    def _make_espuma(self) -> None:
        from PIL import Image, ImageDraw
        self.rows = []
        for row, (tone, tall) in enumerate((("#D6EEFF", 190), ("#FFFFFF", 130))):
            image = Image.new("RGBA", (WIDTH // 2 + 200, tall))
            pen = ImageDraw.Draw(image)
            for _ in range(460):
                radius = self.chance.uniform(14, 46)
                x, y = self.chance.uniform(0, image.width), tall - self.chance.uniform(0, 1) ** 1.8 * (tall - radius) * .95 + radius * .4
                pen.ellipse((x - radius, y - radius, x + radius, y + radius), fill=tone, outline=mix(tone, "#7FB6D9", .35), width=2)
                pen.arc((x - radius * .7, y - radius * .7, x + radius * .7, y + radius * .7), 190, 260, fill="#FFFFFF", width=4)
            self.rows.append(self.stage.sprite(image, -100, HEIGHT - 30 - tall * 2 + (64 if row else 40), source=.5))

    def _draw_espuma(self, frame, t, arts, strength) -> None:
        for number, row in enumerate(self.rows):
            for left, right in _rooms(arts):
                self.stage.draw(frame, row, 1.0, strength, 70 * math.sin(t * .5 + number * 2), 14 * math.sin(t * .9 + number * 1.4) + 40, clip=(left, 0, right, HEIGHT))

    # ---- Fogos --------------------------------------------------------------------
    def _make_fogos(self) -> None:
        self.sparks = [self.stage.fit(_dot(12, color, soft=.40)) for color in ("#FFD75E", "#FF5A6E", "#63D9FF", "#B68CFF", "#7CF29A", "#FFFFFF")]

    def _draw_fogos(self, frame, t, arts, strength) -> None:
        each, last = .62, 2.0
        for number in range(int((t - last) / each) - 1, int(t / each) + 1):
            age = (t - number * each) / last
            if not 0 < age < 1:
                continue
            chance = Random(number * 7919 + 13)
            x, y, reach, color = chance.uniform(200, WIDTH - 200), chance.uniform(120, 560), chance.uniform(210, 380), chance.randrange(6)
            if age < .22:  # sobe
                rise = age / .22
                self._put(frame, self.sparks[5], x, HEIGHT - (HEIGHT - y) * (1 - (1 - rise) ** 2), arts, .9 * strength)
                continue
            burst = (age - .22) / .78
            spread, shine = 1 - (1 - burst) ** 3, _clamp((1 - burst) * 1.7)
            for ray in range(30):
                angle, far = 2 * math.pi * ray / 30, reach * (1 if ray % 2 else .62)
                for trail, weak in ((0, 1.0), (.07, .55), (.14, .28)):
                    near = max(0.0, spread - trail)
                    self._put(frame, self.sparks[color if ray % 2 else 5], x + far * near * math.cos(angle), y + far * near * math.sin(angle) + 130 * burst ** 2, arts,
                              shine * weak * strength, 1.1 - .5 * burst)

    # ---- Festa ----------------------------------------------------------------------
    def _make_festa(self) -> None:
        self.balloons = [self.stage.fit(_balloon(color)) for color in ("#FF3B5C", "#FFC928", "#2EC4B6", "#4D7CFE", "#B24DFF")]

    def _draw_festa(self, frame, t, arts, strength) -> None:
        for x, y, speed, phase, shape in self.dots[:22]:
            height = (y - 86 * speed * t) % (HEIGHT + 460) - 230
            self._put(frame, self.balloons[shape % 5], x + 42 * math.sin(phase + t * .9), height, arts, .72 * strength)

    # ---- Luzes ------------------------------------------------------------------------
    def _make_luzes(self) -> None:
        self.circles = [self.stage.fit(_dot(radius, color, soft=.14, fill=200)) for radius, color in
                        ((60, "#FFFFFF"), (95, self.accent), (130, "#FFFFFF"), (44, self.accent))]

    def _draw_luzes(self, frame, t, arts, strength) -> None:
        for x, y, speed, phase, shape in self.dots[:40]:
            side = (x + 46 * speed * t) % (WIDTH + 400) - 200
            self._put(frame, self.circles[shape % 4], side, y + 60 * math.sin(phase + t * .5), arts, (.17 + .13 * math.sin(phase + t * 1.1 * speed)) * strength)


def _rooms(arts: tuple[float, ...]) -> list[tuple[float, float]]:
    """Trechos do painel fora da página da arte."""
    rooms, at = [], 0.0
    for art in sorted(arts):
        if art - at > 80:
            rooms.append((at, art))
        at = art + ART_W
    if WIDTH - at > 80:
        rooms.append((at, float(WIDTH)))
    return rooms


@lru_cache(maxsize=24)
def _room(arts: tuple[float, ...], size: tuple[int, int]):
    """A fumaça passa bem fraca por cima da arte: o título da campanha continua limpo."""
    from PIL import Image, ImageDraw, ImageFilter
    mask = Image.new("L", size, 255)
    for art in arts:
        ImageDraw.Draw(mask).rectangle((art / WIDTH * size[0], 0, (art + ART_W) / WIDTH * size[0], size[1]), fill=44)
    return mask.filter(ImageFilter.GaussianBlur(7))


class Air:
    """Cenário e partículas do estilo juntos, para as telas que pintam o próprio fundo."""

    def __init__(self, scenery: Scenery, effect: Effect | None) -> None:
        self.scenery, self.effect = scenery, effect

    def draw(self, frame, t: float, **places: Any) -> None:
        self.scenery.draw(frame, t)
        if self.effect is not None:
            self.effect.draw(frame, t, **places)


class LiveAct:
    """A tela com o fundo se mexendo atrás das ofertas. Cada versão dela só é montada se a animação pedir."""

    def __init__(self, act: Act, cover: Sprite | None, scenery: Scenery, t: float, arts: tuple[float, ...]) -> None:
        self._act, self._cover, self._scenery, self._t, self._arts = act, cover, scenery, t, arts
        self._made: dict[str, Any] = {}

    def __getattr__(self, name: str) -> Any:
        return getattr(self._act, name)

    def _get(self, name: str) -> Any:
        if name not in self._made:
            if name == "base":
                made = self._act.base.copy()
                self._scenery.draw(made, self._t, arts=self._arts)
            elif name == "full":
                made = self.base.copy()
                self._scenery.stage.draw(made, self._cover)
            else:
                made = (self.full if name == "dark" else self.base).point([v // 2 for v in range(256)] * 3)
            self._made[name] = made
        return self._made[name]

    @property
    def base(self) -> Any:
        return self._get("base")

    @property
    def full(self) -> Any:
        return self._get("full")

    @property
    def dark(self) -> Any:
        return self._get("dark")

    @property
    def shade(self) -> Any:
        return self._get("shade")


# --------------------------------------------------------------------------
# Foto viva
# --------------------------------------------------------------------------
_HOT = re.compile(r"\b(cafe|cha|pao|paes|bolo|pizza|sopa|lasanha|salgado|esfiha|pastel|capuccino|cappuccino|achocolatado quente|assad[oa]|feijao|arroz|macarrao|panettone|torta)\b")
_COLD = re.compile(r"\b(cerveja|cerv|refrigerante|refri|suco|agua|guarana|coca|pepsi|fanta|sprite|energetico|vinho|vodka|gin|whisky|ice|sorvete|picole|acai|iogurte|leite|chopp?|"
                   r"skol|brahma|antarctica|heineken|itaipava|spaten|amstel|corona|budweiser|isotonico|nectar|espumante|sidra)\b")


def living(name: object) -> str:
    """O que a foto deste produto faz: solta vapor, fica com gotas geladas ou só brilha."""
    said = _plain(name)
    return "gotas" if _COLD.search(said) else "vapor" if _HOT.search(said) else "brilho"


@lru_cache(maxsize=1)
def _drops_art():
    return tuple(_drop(radius) for radius in (11, 15, 20))


def sway(sprite: Sprite, t: float, amount: float = .012):
    """Balança de leve, com o pé parado no lugar."""
    from PIL import Image
    lean = amount * math.sin(t * 1.5)
    image = sprite.image
    if abs(lean) < .0008:
        return sprite
    pad = math.ceil(abs(amount) * image.height) + 1
    wide = image.width + 2 * pad
    moved = image.transform((wide, image.height), Image.Transform.AFFINE, (1, -lean, -pad + lean * image.height, 0, 1, 0), Image.Resampling.BILINEAR)
    return Sprite(moved, sprite.x, sprite.y)


def enliven(look: Look, frame, sprite: Sprite | None, kind: str, t: float, *, scale: float = 1.0, dx: float = 0.0, dy: float = 0.0, opacity: float = 1.0, every: float = 2.8,
            clip: tuple[float, float, float, float] | None = None) -> None:
    """Brilho passando, gotas ou vapor por cima de uma foto já desenhada nesse lugar."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    if sprite is None or not kind or t <= 0 or opacity < .5:
        return
    stage = look.stage
    width, height = sprite.image.width * scale, sprite.image.height * scale
    left, top = sprite.x + dx * stage.kx - width / 2, sprite.y + dy * stage.ky - height / 2
    if width < 24 or height < 24:
        return
    at = (t % every) / .95
    if at < 1:  # faixa de luz cruzando a foto
        shrink = max(1, round(min(width, height) / 130))
        size = (max(8, round(width / shrink)), max(8, round(height / shrink)))
        shape = sprite.image.getchannel("A").resize(size, Image.Resampling.BILINEAR)
        band = Image.new("L", size)
        middle, thick, lean = -.35 * size[0] + at * 1.7 * size[0], size[0] * .085, size[0] * .28
        pen = ImageDraw.Draw(band)
        pen.polygon([(middle - thick + lean, 0), (middle + thick + lean, 0), (middle + thick - lean, size[1]), (middle - thick - lean, size[1])], fill=255)
        mask = ImageChops.multiply(band.filter(ImageFilter.GaussianBlur(max(1.0, size[0] * .03))), shape)
        mask = mask.point([round(v * (.62 if kind == "brilho" else .42)) for v in range(256)]).resize((max(1, round(width)), max(1, round(height))), Image.Resampling.BILINEAR)
        _paste(frame, "#FFFFFF", (round(left), round(top)), mask, clip, stage)
    if kind == "gotas":
        alpha = sprite.image.getchannel("A")
        chance = Random(round(sprite.image.width * 7 + sprite.image.height))
        for number in range(16):
            x, y, speed, phase = chance.uniform(.14, .86), chance.uniform(.10, .80), chance.uniform(.5, 1.2), chance.uniform(0, 1)
            run = t * .22 * speed + phase
            down = y + .10 * (math.floor(run) % 3 + _clamp((run % 1 - .5) / .5) ** 2)
            if down > .94 or alpha.getpixel((min(alpha.width - 1, round(x * alpha.width)), min(alpha.height - 1, round(down * alpha.height)))) < 250:
                continue
            art = _drops_art()[number % 3]
            size = (max(2, round(art.width * stage.kx)), max(2, round(art.height * stage.ky)))
            drop = art.resize(size, Image.Resampling.BILINEAR)
            place = (round(left + x * width - size[0] / 2), round(top + down * height - size[1] / 2))
            frame.paste(drop, place, drop)
    elif kind == "vapor":
        wide, tall = width * .62, min(height * .75, top + height * .30)
        if tall > 30:
            small = (120, 160)
            one = ImageChops.offset(_cloud(small, 51, (3, 7)), round(5 * math.sin(t * .7)), round(-34 * t) % small[1])
            puff = ImageChops.multiply(_levels(one, 120, 240), _puff(small))
            mask = puff.point([round(v * .62 * _clamp(t / .8)) for v in range(256)]).resize((round(wide), round(tall)), Image.Resampling.BICUBIC)
            _paste(frame, "#FFFFFF", (round(left + width / 2 - wide / 2), round(top + height * .30 - tall)), mask, clip, stage)


@lru_cache(maxsize=2)
def _puff(size: tuple[int, int]):
    """Forma do vapor: nasce estreito, abre e some."""
    from PIL import Image
    made = Image.new("L", size)
    pixels = made.load()
    for y in range(size[1]):
        up = 1 - y / size[1]
        for x in range(size[0]):
            off = abs(x / size[0] - .5) * 2 / (.42 + .55 * up)
            pixels[x, y] = round(255 * _clamp(1 - off ** 2) * _clamp(up / .16) * _clamp((1 - up) / .55) ** .8)
    return made


def _paste(frame, color: str, at: tuple[int, int], mask, clip, stage: Stage) -> None:
    x, y = at
    if clip is not None:
        a, b, c, d = round(clip[0] * stage.kx), round(clip[1] * stage.ky), round(clip[2] * stage.kx), round(clip[3] * stage.ky)
        box = (max(0, a - x), max(0, b - y), min(mask.width, c - x), min(mask.height, d - y))
        if box[2] <= box[0] or box[3] <= box[1]:
            return
        mask, x, y = mask.crop(box), x + box[0], y + box[1]
    frame.paste(rgb(color), (x, y), mask)


def enliven_cards(look: Look, frame, cards: list[Card], kinds: list[str], t: float) -> None:
    """Na tela com todas as ofertas, o brilho passa de uma foto para a outra."""
    for number, (card, kind) in enumerate(zip(cards, kinds, strict=True)):
        enliven(look, frame, card.photo, kind, t + .15 + (len(cards) - number) * .31, every=max(3.0, len(cards) * .31 + .8))
        look.stage.draw(frame, card.price)  # o preço continua na frente da foto


__all__ = ["SCENES", "Air", "LiveAct", "Scenery", "enliven", "enliven_cards", "living", "scene_for", "sway"]
