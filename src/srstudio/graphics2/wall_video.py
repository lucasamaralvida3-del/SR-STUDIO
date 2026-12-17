"""Painel animado: as três TVs trabalham juntas, como uma tela só de 5760 x 1080.

O arquivo sai em 3840 x 2160, "espremido" na largura, igual aos vídeos que já
passam no painel: o aparelho estica e tudo volta à proporção certa.

Estilos:
* ``completa``: a tela é cortada por um risco de luz, os cartões entram, em cada TV uma
  oferta de cada vez cresce e, no fim, o destaque toma as três TVs.
* ``gigante``: um produto por vez nas três TVs: nome, foto e preço.
* ``esteira``: a arte fica parada e todas as ofertas passam sem emenda.
"""
from __future__ import annotations

import math
import tempfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from random import Random
from typing import Any

from .export_center import clean_name, flyer_title
from .layout_swap import _restore
from .model import GraphicsDocument, GraphicsPage
from .operations import GraphicsSession
from .video_export import FPS, Mp4Writer, _clamp, ease_out, spring
from .wall_export import ART_W, GAP, HEIGHT, MARGIN, SCALE, SHARE, TV, WIDTH, Wall, art_places, build_scene, compose, date_of, plan_walls

SIZE = (3840, 2160)
STYLES = {"completa": "Completo", "gigante": "Um por vez", "esteira": "Esteira"}
WIPE, STAGE, TURN, GIANT, READ = .95, 2.5, 1.6, 4.6, 1.6
SLANT = 420  # inclinação do corte, em pontos do painel
SPEED = 6  # pontos do painel por quadro: dá um número inteiro de pontos no vídeo


@dataclass(slots=True)
class Sprite:
    """Figura já no tamanho do vídeo, presa pelo centro."""

    image: Any
    x: float
    y: float


class Stage:
    """Converte do painel para o vídeo e desenha figuras com escala, opacidade e deslocamento."""

    def __init__(self, size: tuple[int, int] = SIZE) -> None:
        self.size = size
        self.kx, self.ky = size[0] / WIDTH, size[1] / HEIGHT

    def fit(self, image):
        from PIL import Image
        return image.resize((max(1, round(image.width * self.kx)), max(1, round(image.height * self.ky))), Image.Resampling.LANCZOS)

    def sprite(self, image, x: float, y: float, *, trim: bool = True) -> Sprite | None:
        """``x`` e ``y``: canto da figura no painel. Corta o que é transparente para desenhar menos."""
        box = image.getchannel("A").getbbox() if trim else (0, 0, image.width, image.height)
        if box is None:
            return None
        image = image.crop(box)
        return Sprite(self.fit(image), (x + box[0] + image.width / 2) * self.kx, (y + box[1] + image.height / 2) * self.ky)

    def draw(self, frame, sprite: Sprite | None, scale: float = 1.0, opacity: float = 1.0, dx: float = 0.0, dy: float = 0.0) -> None:
        from PIL import Image
        if sprite is None or opacity <= .01 or scale <= .01:
            return
        image = sprite.image
        if abs(scale - 1) > .0015:
            image = image.resize((max(1, round(image.width * scale)), max(1, round(image.height * scale))), Image.Resampling.BILINEAR)
        mask = image.getchannel("A")
        if opacity < .99:
            mask = mask.point(lambda value: round(value * opacity))
        frame.paste(image, (round(sprite.x + dx * self.kx - image.width / 2), round(sprite.y + dy * self.ky - image.height / 2)), mask)

    # ---- Passagem de uma tela para outra -----------------------------------
    def wipe(self, old, new, t: float, color: str):
        """Risco de luz inclinado que atravessa as três TVs e deixa a tela nova para trás."""
        from PIL import Image, ImageDraw
        if t >= 1:
            return new.copy()
        width, height = self.size
        slant = SLANT * self.kx
        front = -slant + (width + 2 * slant) * (t * t * (3 - 2 * t))
        mask = Image.new("L", self.size, 0)
        ImageDraw.Draw(mask).polygon([(0, 0), (front + slant / 2, 0), (front - slant / 2, height), (0, height)], fill=255)
        frame = Image.composite(new, old, mask)
        pen = ImageDraw.Draw(frame)
        for start, wide, fill in ((-190, 190, color), (-62, 62, "#FFD23F"), (-18, 18, "#FFFFFF")):
            left, right = front + start * self.kx, front + (start + wide) * self.kx
            pen.polygon([(left + slant / 2, 0), (right + slant / 2, 0), (right - slant / 2, height), (left - slant / 2, height)], fill=fill)
        return frame


# --------------------------------------------------------------------------
# Brasas
# --------------------------------------------------------------------------
class Embers:
    """Pontos de luz subindo devagar. Dão vida ao fundo sem passar na frente do preço."""

    def __init__(self, stage: Stage, left: int, right: int, amount: int, seed: int = 7) -> None:
        from PIL import Image, ImageDraw, ImageFilter
        chance = Random(seed)
        self.stage = stage
        self.dots = [(chance.uniform(left, right), chance.uniform(0, HEIGHT), chance.uniform(45, 150), chance.uniform(0, 6.28),
                      chance.randrange(3)) for _ in range(amount)]
        self.images = []
        for radius in (7, 11, 17):
            side = radius * 6
            dot = Image.new("L", (side, side), 0)
            ImageDraw.Draw(dot).ellipse((side / 2 - radius, side / 2 - radius, side / 2 + radius, side / 2 + radius), fill=235)
            glow = dot.filter(ImageFilter.GaussianBlur(radius * .55))
            image = Image.new("RGBA", (side, side), "#FFB347")
            image.putalpha(glow)
            self.images.append(stage.fit(image))

    def draw(self, frame, t: float, strength: float = 1.0) -> None:
        for x, y, speed, phase, kind in self.dots:
            height = (y - speed * t) % (HEIGHT + 80) - 40
            side = x + 26 * math.sin(phase + t * 1.3)
            shine = strength * (.45 + .4 * math.sin(phase * 3 + t * 2.1)) * _clamp(height / 260)
            self.stage.draw(frame, Sprite(self.images[kind], side * self.stage.kx, height * self.stage.ky), 1.0, shine)


# --------------------------------------------------------------------------
# Um produto nas três TVs
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Giant:
    back: Any
    panel: Sprite | None
    name: Sprite | None
    photo: Sprite | None
    price: Sprite | None
    note: Sprite | None


def giant_spec(color: str) -> dict[str, Any]:
    """Nome na primeira TV, foto na segunda, preço na terceira; nada cai na emenda."""
    from .reference_flyers import FONT

    def text(value: str, cx: float, cy: float, px: float, width: float, z: int, lines: int = 1) -> dict[str, Any]:
        return {"cx": cx / SCALE, "cy": cy / SCALE, "px": px / SCALE, "w": width / SCALE, "lines": lines, "adv": 1.08, "ls": 0.0,
                "color": "#FFFFFF", "text": value, "font": FONT, "z": z}
    plate = [v / SCALE for v in (2 * TV + 130, 190, TV - 260, 700)]
    middle, left = 540, 2 * TV + 130
    return {
        "image": [v / SCALE for v in (TV + 110, 110, TV - 220, HEIGHT - 220)], "image_z": 20,
        "plates": [{"z": 40, "rect": plate, "fill": color, "radius_ratio": .14}],
        "name": text("NOME DO PRODUTO", TV / 2, 490, 330, TV - 240, 60, 3),
        "currency": text("R$", left + 190, middle, 190, 220, 50),
        "integer": text("88", left + 740, middle, 560, 840, 51),
        "cents": text(",88", left + 1390, middle, 270, 420, 52),
        "unit": text("KG", left + 1390, middle, 170, 400, 53),
    }


def _giant_texts(page: GraphicsPage, slot) -> None:
    """Preço junto e do maior tamanho que cabe na plaqueta; nome sem passar da área dele."""
    from .layout_memory import _fit, _place, _width
    from .reference_flyers import CAP, FONT
    nodes = {key: page.node(str(slot.node_by_role.get(role) or "")) for key, role in (
        ("name", "name"), ("currency", "currency"), ("integer", "price_reais"), ("cents", "price_cents"), ("unit", "unit"))}
    texts = {key: " ".join(str(node.text or "").split()).lstrip("/") if node is not None else "" for key, node in nodes.items()}
    spec = {"font": FONT, "ls": 0.0, "px": 330 / SCALE, "color": "#FFFFFF"}
    lines, size = _fit(texts["name"].upper(), spec, (TV - 240) / SCALE, 760 / SCALE, max_lines=3)
    _place(nodes["name"], lines, spec, cx=TV / 2 / SCALE, cy=490 / SCALE, size=size, advance=1.12)
    share = {"currency": .34, "integer": 1.0, "cents": .50, "unit": .32}  # altura de cada parte em relação aos reais
    wide = {key: _width(texts[key], FONT, 0.0) * share[key] for key in share}
    side = max(wide["cents"], wide["unit"])
    total = wide["currency"] + .06 + wide["integer"] + .04 + side
    size = min((TV - 260 - 150) / total, 500 / CAP) / SCALE
    middle, left = 540 / SCALE, (2 * TV + TV / 2) / SCALE - total * size / 2
    top, base = middle - CAP * size / 2, middle + CAP * size / 2
    places = {
        "currency": (left + wide["currency"] * size / 2, middle),
        "integer": (left + (wide["currency"] + .06 + wide["integer"] / 2) * size, middle),
        "cents": (left + (total - side / 2) * size, top + CAP * share["cents"] * size / 2),
        "unit": (left + (total - side / 2) * size, base - CAP * share["unit"] * size / 2),
    }
    for key, (x, y) in places.items():
        _place(nodes[key], [texts[key]], spec, cx=x, cy=y, size=share[key] * size)


def _card_shape(size: tuple[int, int], radius: int, fill: str):
    from PIL import Image, ImageDraw
    mask = Image.new("L", (size[0] * 2, size[1] * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] * 2 - 1, size[1] * 2 - 1), radius * 2, fill=255)
    image = Image.new("RGBA", size, fill)
    image.putalpha(mask.resize(size, Image.Resampling.LANCZOS))
    return image


def build_giant(document: GraphicsDocument, wall: Wall, item: dict[str, Any], scene, stage: Stage, folder: Path) -> Giant:
    """Desenha nome, foto e preço grandes com o mesmo motor do encarte."""
    from PIL import Image, ImageEnhance, ImageStat

    from .export_output import export_png
    from .layout_memory import create_learned_slot
    raw = {**document.to_dict(), "pages": [], "metadata": {}}
    raw["pages"] = [page for page in document.to_dict()["pages"] if page["id"] == wall.page.id]
    raw["active_page_id"] = wall.page.id
    session = GraphicsSession(GraphicsDocument.from_dict(raw))
    board = GraphicsPage(name="Gigante", width=WIDTH / SCALE, height=HEIGHT / SCALE, background="#FFFFFF")
    session.document.pages.append(board)
    session.document.active_page_id = board.id
    slot = create_learned_slot(session, giant_spec(scene.color), scene.color)
    _restore(session, slot, {**item, "locked": False})
    _giant_texts(board, slot)
    path = folder / "gigante.png"
    export_png(session.document, path, page_index=1, target_width=WIDTH, transparent=True, overwrite=True)
    with Image.open(path) as opened:
        image = opened.convert("RGBA")
    parts = [image.crop((screen * TV, 0, (screen + 1) * TV, HEIGHT)) for screen in range(3)]
    # Fundo sempre escuro, na cor da campanha: o nome em branco se lê de longe.
    tint = Image.new("RGB", (WIDTH, HEIGHT), scene.color)
    back = Image.blend(scene.backdrop, tint, .72)
    light = sum(ImageStat.Stat(back.resize((96, 18))).mean) / 3
    back = ImageEnhance.Brightness(back).enhance(min(1.0, 62 / max(light, 1.0)))
    panel = stage.sprite(_card_shape((TV - 120, HEIGHT - 120), 70, "#FFFFFF"), TV + 60, 60)
    note = None
    until = date_of(wall.page)
    if until:
        note = stage.sprite(_note(f"OFERTA VÁLIDA {until}"), 0, 0)
        note.x, note.y = TV / 2 * stage.kx, 990 * stage.ky
    return Giant(stage.fit(back), panel, stage.sprite(parts[0], 0, 0), stage.sprite(parts[1], TV, 0),
                 stage.sprite(parts[2], 2 * TV, 0), note)


def _note(text: str):
    from PIL import Image, ImageDraw, ImageFont

    from .reference_flyers import _assets_root
    font = ImageFont.truetype(str(_assets_root() / "fonts" / "SRBarlow-Regular.ttf"), 62)
    width = round(font.getlength(text)) + 20
    image = Image.new("RGBA", (width, 90), (255, 255, 255, 0))
    ImageDraw.Draw(image).text((width / 2, 45), text, font=font, fill="#FFD23F", anchor="mm")
    return image


def giant_frame(stage: Stage, giant: Giant, embers: Embers | None, t: float):
    """Nome sobe, foto chega crescendo devagar, preço bate. ``t`` conta do começo da passagem."""
    frame = giant.back.copy()
    if embers is not None:
        embers.draw(frame, t)
    stage.draw(frame, giant.panel)
    enter = t - .30
    stage.draw(frame, giant.name, 1.0, ease_out(enter / .35), dy=110 * (1 - ease_out(enter / .45)))
    stage.draw(frame, giant.note, 1.0, ease_out((enter - .5) / .4))
    shot = enter - .18
    if shot > 0:
        # Chega com um pulo e depois continua crescendo bem devagar, como uma câmera se aproximando.
        stage.draw(frame, giant.photo, (.78 + .22 * spring(shot / .5)) * (1 + .010 * shot), ease_out(shot / .25))
    hit = enter - .62
    if hit > 0:
        if hit < .17:
            stage.draw(frame, giant.price, 1.5 - .5 * (hit / .17) ** 2, _clamp(hit / .08))
        else:
            beat = (hit - .17) % 1.5
            stage.draw(frame, giant.price, 1 - .05 * math.sin(_clamp((hit - .17) / .16) * math.pi)
                       + (.045 * math.sin(_clamp((beat - 1.0) / .32) * math.pi)))
    return frame


# --------------------------------------------------------------------------
# Tela com todos os cartões
# --------------------------------------------------------------------------
@dataclass(slots=True)
class Act:
    """Uma tela pronta para o vídeo."""

    scene: Any
    base: Any
    full: Any
    dark: Any
    cards: list[tuple[Sprite | None, Sprite | None, Sprite | None]]


def prepare(stage: Stage, scene) -> Act:
    from PIL import ImageEnhance
    full = stage.fit(compose(scene))
    cards = []
    for piece in scene.pieces:
        x, y = piece.box[:2]
        cards.append(tuple(stage.sprite(layer, x, y) for layer in (piece.card, piece.photo, piece.price)))
    return Act(scene, stage.fit(scene.base), full, ImageEnhance.Brightness(full).enhance(.50), cards)


def _starts(act: Act, stage: Stage) -> list[float]:
    """Cada cartão entra quando o risco de luz passa por ele."""
    return [.10 + .78 * WIPE * card[0].x / stage.size[0] + (.10 if card[0].y > stage.size[1] / 2 else 0) for card in act.cards]


def entrance(stage: Stage, act: Act, starts: list[float], t: float):
    frame = act.base.copy()
    for (card, photo, price), start in zip(act.cards, starts, strict=True):
        done = (t - start) / .42
        if done <= 0:
            continue
        stage.draw(frame, card, .80 + .20 * spring(done), ease_out(done * 1.8))
        stage.draw(frame, photo, .70 + .30 * spring(done - .22), ease_out((done - .22) * 2))
        hit = (t - start - .46) / .16
        if hit > 0:
            stage.draw(frame, price, 1.7 - .7 * _clamp(hit) ** 2 if hit < 1 else 1 - .06 * math.sin(_clamp((hit - 1) / .9) * math.pi), _clamp(hit * 2.4))
    return frame


def rounds(act: Act, stage: Stage) -> list[list[int]]:
    """Uma oferta por TV em cada vez; a TV com menos cartões repete os dela."""
    screens: list[list[int]] = [[], [], []]
    for index, (card, _photo, _price) in enumerate(act.cards):
        screens[min(2, int(card.x / (TV * stage.kx)))].append(index)
    screens = [sorted(items, key=lambda i: (i != 0, act.cards[i][0].x // 40, act.cards[i][0].y)) for items in screens]
    return [[items[turn % len(items)] for items in screens if items] for turn in range(max(len(items) for items in screens))]


def spotlight(stage: Stage, act: Act, lit: list[int], t: float, *, first: bool, last: bool):
    """Em cada TV, a oferta da vez cresce, o resto escurece e o preço pulsa."""
    from PIL import Image
    inside, outside = ease_out(t / .22), ease_out((TURN - t) / .22)
    strength = min(inside, outside)
    if first and t < .22:
        frame = Image.blend(act.full, act.dark, inside)
    elif last and t > TURN - .22:
        frame = Image.blend(act.full, act.dark, outside)
    else:
        frame = act.dark.copy()
    for index in lit:
        card, photo, price = act.cards[index]
        grow = 1 + .07 * strength
        # As camadas crescem a partir do centro do cartão, para continuarem encaixadas.
        for sprite, extra in ((card, 0.0), (photo, .05 * strength * (t / TURN)), (price, .13 * math.sin(_clamp((t - .35) / .42) * math.pi))):
            if sprite is not None:
                dx, dy = (sprite.x - card.x) * (grow - 1) / stage.kx, (sprite.y - card.y) * (grow - 1) / stage.ky
                stage.draw(frame, sprite, grow + extra, 1.0, dx, dy)
    return frame


# --------------------------------------------------------------------------
# Roteiros
# --------------------------------------------------------------------------
def _count(seconds: float) -> int:
    return round(seconds * FPS)


def _show_giant(stage: Stage, before, giant: Giant, color: str, seconds: float, embers: Embers) -> Iterator[Any]:
    for number in range(_count(seconds)):
        t = number / FPS
        frame = giant_frame(stage, giant, embers, t)
        yield stage.wipe(before, frame, t / WIPE, color) if t < WIPE else frame


def play_complete(document: GraphicsDocument, walls: list[Wall], stage: Stage, folder: Path, say) -> Iterator[Any]:
    """A última imagem é igual à primeira: o vídeo repete sem tranco."""
    embers = Embers(stage, 0, WIDTH, 70)
    heat = Embers(stage, 0, ART_W, 16, seed=3)
    previous = None
    opening = None
    for number, wall in enumerate(walls):
        say(number, "Preparando")
        scene = build_scene(document, wall, folder)
        act = prepare(stage, scene)
        giant = build_giant(document, wall, wall.items[0], scene, stage, folder)
        if previous is None:
            # Começa de onde o vídeo termina: o destaque gigante da última tela.
            last = walls[-1]
            end_scene = scene if last is wall else build_scene(document, last, folder)
            closing = giant if last is wall else build_giant(document, last, last.items[0], end_scene, stage, folder)
            opening = giant_frame(stage, closing, embers, GIANT)
            previous = opening
        starts = _starts(act, stage)
        for index in range(_count(STAGE)):
            t = index / FPS
            frame = entrance(stage, act, starts, t)
            heat.draw(frame, t, .8)
            yield stage.wipe(previous, frame, t / WIPE, scene.color) if t < WIPE else frame
        for index in range(_count(READ)):
            yield act.full
        turns = rounds(act, stage)
        for place, lit in enumerate(turns):
            for index in range(_count(TURN)):
                yield spotlight(stage, act, lit, index / FPS, first=place == 0, last=place == len(turns) - 1)
        for index in range(_count(READ / 2)):
            yield act.full
        for previous in _show_giant(stage, act.full, giant, scene.color, GIANT, embers):
            yield previous


def play_giant(document: GraphicsDocument, walls: list[Wall], stage: Stage, folder: Path, say) -> Iterator[Any]:
    embers = Embers(stage, 0, WIDTH, 70)
    previous = None
    seconds = 3.4
    for number, wall in enumerate(walls):
        say(number, "Preparando")
        scene = build_scene(document, wall, folder)
        if previous is None:
            last = walls[-1]
            end = scene if last is wall else build_scene(document, last, folder)
            previous = giant_frame(stage, build_giant(document, last, last.items[-1], end, stage, folder), embers, seconds)
        for item in wall.items:
            giant = build_giant(document, wall, item, scene, stage, folder)
            for previous in _show_giant(stage, previous, giant, scene.color, seconds, embers):
                yield previous


def play_belt(document: GraphicsDocument, walls: list[Wall], stage: Stage, folder: Path, say) -> Iterator[Any]:
    """Duas fileiras andando para a esquerda, por trás da arte; o destaque da arte troca a cada volta."""
    from PIL import Image
    scenes = []
    for number, wall in enumerate(walls):
        say(number, "Preparando")
        scenes.append(build_scene(document, wall, folder))
    items = [(wall, item) for wall in walls for item in wall.items]
    items += items[: len(items) % 2]
    wide, tall = (TV - 2 * MARGIN - GAP) / 2, (HEIGHT - 2 * MARGIN - GAP) / 2
    step = round(wide + GAP)
    step -= step % SPEED
    columns = len(items) // 2
    cards = _belt_cards(document, walls, items, wide, tall, folder)
    tiles = []
    for column in range(columns):
        tile = Image.new("RGBA", (step, HEIGHT), (0, 0, 0, 0))
        for row in range(2):
            card = cards[column * 2 + row]
            tile.alpha_composite(card, (round((step - card.width) / 2), round(MARGIN + row * (tall + GAP)) - 14))
        tiles.append(stage.fit(tile))
    strip = columns * step
    total = strip // SPEED
    backs = [stage.fit(scene.backdrop) for scene in scenes]
    lefts = []
    for scene in scenes:
        hero = scene.pieces[0]
        art = scene.base.crop((0, 0, ART_W, HEIGHT)) if len(scene.pieces) > 3 else None
        art = art or scene.base.crop(((TV - ART_W) // 2, 0, (TV + ART_W) // 2, HEIGHT))
        calm = Image.new("RGBA", (ART_W + 60, HEIGHT), (0, 0, 0, 0))
        calm.paste(art, (0, 0))
        shift = 0 if len(scene.pieces) > 3 else (TV - ART_W) // 2
        layers = [stage.sprite(layer, hero.box[0] - shift, hero.box[1]) for layer in (hero.card, hero.photo, hero.price)]
        lefts.append((stage.fit(calm), layers))
    # Sombra na beirada da arte: os cartões somem atrás dela.
    shade = Image.linear_gradient("L").rotate(-90).resize((120, HEIGHT)).point(lambda v: v * 150 // 255)
    dark = Image.new("RGBA", shade.size, (0, 0, 0, 255))
    dark.putalpha(shade)
    edge = stage.sprite(dark, ART_W, 0, trim=False)
    turn = total / len(scenes)
    seen = WIDTH + step
    for number in range(total):
        which = min(len(scenes) - 1, int(number / turn))
        local = (number - which * turn) / FPS
        frame = backs[which].copy()
        offset = number * SPEED
        first = offset // step
        for place in range(seen // step + 2):
            x = ART_W + place * step - offset % step
            if x >= WIDTH:
                break
            tile = tiles[(first + place) % columns]
            frame.paste(tile, (round(x * stage.kx), 0), tile)
        stage.draw(frame, edge)
        panel, (card, photo, price) = lefts[which]
        frame.paste(panel, (0, 0), panel)
        if local < .7:  # o destaque anterior fica até o novo cobrir: a emenda da volta não pisca
            for layer in lefts[which - 1][1]:
                stage.draw(frame, layer)
        stage.draw(frame, card, 1.0, ease_out(local / .3))
        stage.draw(frame, photo, (.75 + .25 * spring((local - .1) / .5)), ease_out((local - .1) / .3))
        hit = (local - .5) / .16
        beat = (local - 1) % 2.4
        if hit > 0:
            stage.draw(frame, price, 1.6 - .6 * hit * hit if hit < 1 else 1 + .07 * math.sin(_clamp((beat - 1.8) / .4) * math.pi), _clamp(hit * 2.4))
        yield frame


def _belt_cards(document, walls: list[Wall], items, wide: float, tall: float, folder: Path) -> list[Any]:
    """Todos os cartões no mesmo tamanho, inclusive os destaques."""
    from PIL import Image
    made = []
    for start in range(0, len(items), 10):
        group = items[start:start + 10]
        wall = group[0][0]
        # Repete o primeiro no lugar do destaque, que aqui não é usado, e completa a tela com cartões iguais.
        filled = [item for _wall, item in group] + [group[0][1]] * (10 - len(group))
        scene = build_scene(document, Wall(wall.page, [group[0][1], *filled]), folder)
        size = (round(wide) + 28, round(tall) + 28 + 4)
        for piece in scene.pieces[1:len(group) + 1]:
            card = piece.card.copy()
            for layer in (piece.photo, piece.price):
                card.alpha_composite(layer)
            if card.width > size[0] + 40:  # a coluna ao lado da arte é um pouco mais larga
                card = card.resize((size[0] + 14, round(card.height * (size[0] + 14) / card.width)), Image.Resampling.LANCZOS)
            made.append(card)
    return made


PLAYS = {"completa": play_complete, "gigante": play_giant, "esteira": play_belt}


def seconds_of(style: str, walls: list[Wall]) -> float:
    """Duração prevista, para a barra de progresso."""
    if style == "gigante":
        return sum(len(wall.items) for wall in walls) * _count(3.4) / FPS
    if style == "esteira":
        count = sum(len(wall.items) for wall in walls)
        step = round((TV - 2 * MARGIN - GAP) / 2 + GAP)
        return (count + count % 2) // 2 * (step - step % SPEED) // SPEED / FPS
    return sum(_count(STAGE) + _count(READ) + _count(READ / 2) + _count(GIANT) + _count(TURN) * _turns(len(wall.items)) for wall in walls) / FPS


def _turns(count: int) -> int:
    """Vezes em que os cartões se revezam: a TV mais cheia manda."""
    first, second, third = SHARE[count - 1]
    heroes = len(art_places(count - 1))
    return max(first + 1, second + (heroes == 3), third + (heroes >= 2))


def export_wall_video(document: GraphicsDocument, target: Path, *, style: str = "completa",
                      progress: Callable[[int, str], None] | None = None, writer=Mp4Writer, size: tuple[int, int] = SIZE) -> tuple[Path, float]:
    """Grava o vídeo do painel. Falhou no meio: não deixa arquivo pela metade."""
    walls = plan_walls(document)
    if not walls:
        raise ValueError("Monte o encarte antes de gerar o painel.")
    play = PLAYS.get(style, play_complete)
    expected = max(1, _count(seconds_of(style, walls)))
    report = progress or (lambda _percent, _text: None)
    target = Path(target)
    if target.suffix.lower() != ".mp4":
        target = target.with_name(target.name + ".mp4")
    partial = target.with_name(f".{target.stem}.parte.mp4")
    output = writer(partial, size)
    written = 0
    try:
        with tempfile.TemporaryDirectory(prefix="sr-painel-") as temporary:
            for frame in play(document, walls, Stage(size), Path(temporary),
                              lambda number, text: report(min(99, 100 * written // expected), f"{text} a tela {number + 1} de {len(walls)}")):
                output.write(frame)
                written += 1
                if written % 15 == 0:
                    report(min(99, 100 * written // expected), "Gravando o painel animado")
        output.close()
        partial.replace(target)
    except BaseException:
        output.abort()
        partial.unlink(missing_ok=True)
        raise
    return target, written / FPS


def wall_video_name(document: GraphicsDocument, style: str) -> str:
    return clean_name(f"{flyer_title(document)} painel {STYLES.get(style, STYLES['completa']).lower()}") + ".mp4"

