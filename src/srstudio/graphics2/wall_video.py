"""Painel animado: as três TVs trabalham juntas, como uma tela só de 5760 x 1080.

O arquivo sai em 3840 x 2160, "espremido" na largura, igual aos vídeos que já
passam no painel: o aparelho estica e tudo volta à proporção certa.

``Cast`` desenha e guarda as peças de cada tela (cartões, destaques, versos); a linha
do tempo está em ``tv_styles`` e os movimentos em ``tv_motion``.
"""
from __future__ import annotations

import json
import math
import tempfile
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, replace
from hashlib import sha256
from pathlib import Path
from typing import Any

from .export_center import clean_name, flyer_title
from .layout_swap import _colors, _restore
from .model import GraphicsDocument, GraphicsPage, Rect
from .operations import GraphicsSession
from .tv_layouts import LAYOUTS, Kit, Offer, Plan, draw_scene, plan_of, spot_piece
from .tv_motion import PLATE, Act, Card, Giant, Sprite, Stage, light_of, mix, turns_of
from .tv_plan import options as plan_options
from .tv_plan import plan_walls
from .tv_styles import FPS, STYLES, Program
from .tv_type import clear, line_of, price_block, slot_texts, text_block
from .video_export import Mp4Writer, Queued, _clamp, ease_out, spring
from .wall_export import (
    ART_W,
    GAP,
    HEIGHT,
    MARGIN,
    SCALE,
    TV,
    WIDTH,
    Scene,
    Wall,
    art_places,
    build_ground,
    build_scene,
    cells,
    compose,
    date_of,
    document_key,
    wall_document,
    wall_top,
)

SIZE = (3840, 2160)
OLD_STYLES = {"completa": "risco"}


class Bank:
    """Guarda o que já foi desenhado. Mudar de estilo na prévia não redesenha os cartões."""

    def __init__(self, limits: dict[str, int]) -> None:
        self.limits, self.kept = limits, {}

    def get(self, kind: str, key: Any, make: Callable[[], Any]) -> Any:
        shelf = self.kept.setdefault(kind, OrderedDict())
        if key not in shelf:
            shelf[key] = make()
            while len(shelf) > self.limits.get(kind, 4):
                shelf.popitem(last=False)
        shelf.move_to_end(key)
        return shelf[key]


def export_bank() -> Bank:
    return Bank({"made": 6, "scene": 1, "act": 2, "giant": 3, "back": 2, "solo": 12, "face": 12, "belt": 1, "opening": 1, "cut": 14})


def preview_bank() -> Bank:
    return Bank({"made": 24, "scene": 12, "act": 12, "giant": 90, "back": 12, "solo": 60, "face": 60, "belt": 1, "opening": 3, "cut": 120})


# --------------------------------------------------------------------------
# Elenco
# --------------------------------------------------------------------------
class Cast:
    """Entrega as peças desenhadas de cada tela, guardando o que já fez."""

    def __init__(self, document: GraphicsDocument, walls: list[Wall], stage: Stage, folder: Path, *, bank: Bank, sharp: float = 1.0,
                 say: Callable[[int], None] | None = None) -> None:
        """``sharp``: tamanho do desenho em relação ao painel; a prévia usa bem menos."""
        self.document, self.walls, self.stage, self.folder = document, walls, stage, folder
        self.bank, self.sharp, self.say = bank, sharp, say or (lambda _screen: None)
        self._sessions: dict[int, GraphicsSession] = {}
        self._keys: dict[int, str] = {}

    # ---- Dados -------------------------------------------------------------
    def color(self, screen: int) -> str:
        return _colors(self.walls[screen].page)[0]

    def name(self, screen: int, place: int) -> str:
        product = self.walls[screen].items[place]["product"]
        return str(product.get("display_name") or product.get("name") or product.get("original_name") or "Oferta")

    def rounds(self, screen: int, who: str) -> int:
        wall = self.walls[screen]
        if who == "nenhuma":
            return 0
        return len(wall.giants) if who == "destaques" else turn_count(len(wall.items), wall.layout)

    def plan(self, screen: int) -> Plan:
        return plan_of(self.walls[screen].layout, len(self.walls[screen].items))

    def _plain(self, screen: int) -> dict[str, Any]:
        """O documento só com a página que empresta a arte: base de todos os desenhos desta tela."""
        page = self.walls[screen].page
        raw = {**self.document.to_dict(), "active_page_id": page.id}
        raw["pages"] = [value for value in raw["pages"] if value["id"] == page.id]
        raw["metadata"] = {key: value for key, value in raw["metadata"].items() if key not in ("products", "pending_products", "tv")}
        return raw

    def key(self, screen: int) -> str:
        if screen not in self._keys:
            wall = self.walls[screen]
            raw = self._plain(screen)
            text = json.dumps([raw["pages"], wall.items, wall.layout, self.sharp, self.stage.size], sort_keys=True, default=str)
            self._keys[screen] = sha256(text.encode()).hexdigest()
        return self._keys[screen]

    def made(self, screen: int) -> GraphicsDocument:
        return self.bank.get("made", self.key(screen), lambda: wall_document(self.document, self.walls[screen]))

    def scene(self, screen: int) -> Scene:
        wall = self.walls[screen]

        def make() -> Scene:
            self.say(screen)
            if wall.layout == "cartoes":
                return build_scene(self.document, wall, self.folder, size=self.sharp, made=self.made(screen))
            made = self.made(screen)
            raw, art = build_ground(made, self.folder, size=self.sharp)
            return draw_scene(wall.layout, raw, art, [self.offer(screen, place) for place in range(len(wall.items))], top=wall_top(made))
        made = self.made(screen)
        return self.bank.get("scene", (document_key(made, self.sharp), wall.layout, self.stage.size), make)

    def offer(self, screen: int, place: int) -> Offer:
        return Offer(self.texts(screen, place), self.cutout(screen, place))

    def cutout(self, screen: int, place: int) -> Any:
        """A foto do produto, recortada e sem sobra em volta; ``None`` quando não há foto."""
        return self.bank.get("cut", self._item_key(screen, place), lambda: _cut(self._picture(screen, place)))

    def _item_of(self, screen: int, card: int) -> int:
        """O destaque, ou qualquer oferta quando são poucas, pode aparecer em mais de uma TV."""
        return self.plan(screen).spots[card].item

    def texts(self, screen: int, place: int) -> dict[str, str]:
        board = self.made(screen).pages[1]
        heroes = len(art_places(len(self.walls[screen].items) - 1))
        return slot_texts(board, list(board.slots.values())[0 if place == 0 else heroes + place - 1])

    # ---- Tela com os cartões -----------------------------------------------
    def act(self, screen: int, turns: str = "", who: str = "todas") -> Act:
        act = self.bank.get("act", self.key(screen), lambda: self._act(screen))
        wall = self.walls[screen]
        act.rounds = [] if who == "nenhuma" else turns_of(act.cards)
        if who == "destaques":
            spots = self.plan(screen).spots
            act.rounds = [[next(i for i, spot in enumerate(spots) if spot.item == place)] for place in wall.giants]
        if turns == "virar" and who != "nenhuma" and not act.backs:
            act.backs = [self._back(screen, index, card) for index, card in enumerate(act.cards)]
        if turns == "trio" and who != "nenhuma":
            act.solos = [self._solo(screen, place) for place in (wall.giants if who == "destaques" else range(len(wall.items)))]
        return act

    def _act(self, screen: int) -> Act:
        from PIL import ImageEnhance
        scene, stage = self.scene(screen), self.stage
        full, framed = stage.fit(compose(scene), scene.size), LAYOUTS[self.walls[screen].layout].framed
        cards = []
        for piece in scene.pieces:
            x, y = piece.box[0] / scene.size, piece.box[1] / scene.size
            layers = [stage.sprite(layer, x, y, source=scene.size) for layer in (piece.card, piece.photo, piece.price)]
            joined = piece.card.copy()
            for layer in (piece.photo, piece.price):
                joined.alpha_composite(layer)
            whole = stage.sprite(joined, x, y, source=scene.size)
            edge = 14  # o recorte passa esse tanto da moldura
            box = ((x + edge, y + edge, (piece.box[2] - piece.box[0]) / scene.size - 2 * edge, (piece.box[3] - piece.box[1]) / scene.size - 2 * edge)
                   if piece.rect is None else (piece.rect.x, piece.rect.y, piece.rect.width, piece.rect.height))
            cards.append(Card(layers[0] or whole, layers[1], layers[2], whole, box, framed))
        plan = self.plan(screen)
        bottom = min((card.box[1] for card, spot in zip(cards, plan.spots, strict=True) if spot.kind == "hero"), default=430)
        air = [(x, x + ART_W, bottom) for x in plan.arts] or [(0, TV, 150), (TV, 2 * TV, 150), (2 * TV, WIDTH, 150)]
        base = stage.fit(scene.base, scene.size)
        return Act(base, full, ImageEnhance.Brightness(full).enhance(.50), cards, ImageEnhance.Brightness(base).enhance(.50), air=air)

    def _back(self, screen: int, index: int, card: Card) -> Sprite:
        """Verso do cartão: nome pequeno em cima e o preço do tamanho que couber."""
        from PIL import Image, ImageDraw
        stage, texts = self.stage, self.texts(screen, self._item_of(screen, index))
        k = stage.ky  # desenha sem espremer e só depois encolhe a largura
        width, height = card.box[2] * k, card.box[3] * k
        image = Image.new("RGBA", (max(1, round(width)), max(1, round(height))), clear(self.color(screen)))
        if card.framed:  # oferta solta vira e mostra só as letras, sem cartão
            ImageDraw.Draw(image).rounded_rectangle((0, 0, image.width - 1, image.height - 1), 18 * k, fill=self.color(screen))
        head = height * .20
        name = text_block(texts["name"], width * .90, head * .72, "#FFFFFF", biggest=head * .80, lines=2)
        image.alpha_composite(name, (round((image.width - name.width) / 2), max(0, round(height * .05 + (head - name.height) / 2))))
        price = price_block(texts, width * .86, height * .56, "#FFFFFF" if card.framed else "#FFD23F")
        image.alpha_composite(price, (round((image.width - price.width) / 2), round(height * .26 + (height * .66 - price.height) / 2)))
        flat = image.resize((max(1, round(card.box[2] * stage.kx)), image.height), Image.Resampling.LANCZOS)
        return Sprite(flat, card.cx * stage.kx, card.cy * stage.ky)

    def _session(self, screen: int) -> GraphicsSession:
        if screen not in self._sessions:
            self._sessions[screen] = GraphicsSession(GraphicsDocument.from_dict(self._plain(screen)))
        return self._sessions[screen]

    def _board(self, screen: int, width: float, height: float) -> GraphicsSession:
        """Página em branco no lugar da anterior, para desenhar uma oferta sozinha."""
        session = self._session(screen)
        board = GraphicsPage(name="Oferta", width=width, height=height, background="#FFFFFF")
        session.document.pages[1:] = [board]
        session.document.active_page_id = board.id
        return session

    def _shot(self, session: GraphicsSession, width: int):
        from .export_output import draw_page
        return draw_page(session.document, 1, width, transparent=True)

    def _item_key(self, screen: int, place: int) -> tuple[Any, ...]:
        wall = self.walls[screen]
        return (json.dumps(wall.items[place], sort_keys=True, default=str), self.color(screen), self.stage.size, self.sharp)

    def _solo(self, screen: int, place: int) -> Sprite:
        """Uma oferta do tamanho de uma TV, sem quadro."""
        def make() -> Sprite:
            piece = spot_piece("solto", Kit(self.stage.ky, self.color(screen)), Rect(0, 0, TV, HEIGHT), self.offer(screen, place), place, kind="big")
            joined = piece.card
            for layer in (piece.photo, piece.price):
                joined.alpha_composite(layer)
            return self.stage.sprite(joined, piece.box[0] / self.stage.ky, piece.box[1] / self.stage.ky, source=self.stage.ky)
        return self.bank.get("solo", self._item_key(screen, place), make)

    # ---- Destaque nas três TVs ---------------------------------------------
    def _picture(self, screen: int, place: int) -> Any:
        """A foto desenhada pelo motor do encarte, com os ajustes que a pessoa fez nela."""
        from .layout_memory import create_learned_slot
        session = self._board(screen, TV / SCALE, HEIGHT / SCALE)
        slot = create_learned_slot(session, _photo_spec(), self.color(screen))
        _restore(session, slot, {**self.walls[screen].items[place], "locked": False})
        photo, board = str(slot.node_by_role["image"]), session.page
        for node_id in board.descendants(str(slot.metadata["root_node_id"])):
            if node_id != photo:
                board.node(node_id).visible = False
        return self._shot(session, min(3840, round(TV * self.stage.ky)))

    def _photo(self, screen: int, place: int, mode: str) -> Sprite | None:
        """Foto do destaque: solta no maior tamanho da TV, enchendo a TV ou no quadro branco."""
        def make() -> Sprite | None:
            cut, k = self.cutout(screen, place), self.stage.ky
            if cut is None:
                return None
            if mode == "tela":
                return _centered(self.stage, _full_tv(cut, round(TV * k), round(HEIGHT * k), self.color(screen)), k, 1.5 * TV, HEIGHT / 2)
            wide, tall = (TV - 240, HEIGHT - 240) if mode == "quadro" else (TV - 50, HEIGHT - 44)
            scale = min(wide * k / cut.width, tall * k / cut.height)
            image = cut.resize((max(1, round(cut.width * scale)), max(1, round(cut.height * scale))))
            if mode != "quadro":
                image = Kit(k, self.color(screen)).lift(image, 22, .6, down=.9)
            return _centered(self.stage, image, k, 1.5 * TV, HEIGHT / 2)
        return self.bank.get("face", (*self._item_key(screen, place), mode), make)

    def _back_of(self, screen: int, lit: bool):
        """Fundo sempre escuro, na cor da campanha: o nome em branco se lê de longe. ``lit``: luz atrás do produto."""
        def make():
            from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageStat
            backdrop = self.scene(screen).backdrop
            small = backdrop.resize((576, 108))
            back = Image.blend(small, Image.new("RGB", small.size, self.color(screen)), .72)
            light = sum(ImageStat.Stat(back).mean) / 3
            back = ImageEnhance.Brightness(back).enhance(min(1.0, 62 / max(light, 1.0)))
            if lit:
                glow = Image.new("L", back.size, 0)
                ImageDraw.Draw(glow).ellipse((206, 4, 370, 104), fill=190)
                back.paste(mix(self.color(screen), "#FFFFFF", .30 if light_of(self.color(screen)) < 60 else .22), (0, 0), glow.filter(ImageFilter.GaussianBlur(20)))
            return back.resize(self.stage.size, Image.Resampling.BICUBIC)
        return self.bank.get("back", (self.key(screen), lit), make)

    def giant(self, screen: int, place: int, note: str = "", mode: str = "solta") -> Giant:
        def make() -> Giant:
            stage, texts = self.stage, self.texts(screen, place)
            k = stage.ky
            middle = HEIGHT / 2
            name = _centered(stage, text_block(texts["name"], (TV - 240) * k, 760 * k, "#FFFFFF", biggest=330 * k), k, TV / 2, 490)
            digits = _centered(stage, price_block(texts, (PLATE[2] - 150) * k, 500 * k, "#FFFFFF"), k, PLATE[0] + PLATE[2] / 2, middle + 20)
            until = date_of(self.walls[screen].page)
            words = note or (f"OFERTA VÁLIDA {until}" if until else "")
            line = _centered(stage, line_of(words.upper(), 62 * k, "#FFD23F", "SRBarlow-Regular.ttf"), k, TV / 2, 990) if words else None
            return Giant(name, self._photo(screen, place, mode), digits, line, self._back_of(screen, mode == "solta"), texts["name"], mode)
        return self.bank.get("giant", (*self._item_key(screen, place), note, mode, self.key(screen)), make)

    # ---- Abertura ------------------------------------------------------------
    def opening(self, screen: int, chosen: dict[str, Any]) -> tuple[Sprite | None, tuple[Sprite, Sprite]]:
        """Selo e frases, desenhados uma vez só: valem para todos os quadros da abertura."""
        words = (chosen["open_left"], chosen["open_right"], chosen["accent"], chosen["style"], sum(len(wall.items) for wall in self.walls))
        return self.bank.get("opening", (self.key(screen), words), lambda: (self._header(screen), self._phrases(chosen)))

    def _header(self, screen: int) -> Sprite | None:
        """Topo da arte, com borda redonda, do maior tamanho que cabe na TV do meio."""
        from PIL import Image
        image = self.scene(screen).header
        scale = min((TV - 120) / image.width, (HEIGHT - 120) / image.height)
        k = self.stage.ky
        size = (max(1, round(image.width * scale * k)), max(1, round(image.height * scale * k)))
        from .tv_motion import _round_mask
        image = image.resize(size, Image.Resampling.LANCZOS).convert("RGBA")
        image.putalpha(_round_mask(*size, round(44 * k), round(44 * k)))
        return _centered(self.stage, image, k, WIDTH / 2, HEIGHT / 2)

    def _phrases(self, chosen: dict[str, Any]) -> tuple[Sprite, Sprite]:
        total = sum(len(wall.items) for wall in self.walls)
        words = (chosen["open_left"] or "VEM ECONOMIZAR!", chosen["open_right"] or (f"{total} OFERTAS" if total > 1 else "OFERTA DO DIA"))
        k = self.stage.ky
        return tuple(_centered(self.stage, text_block(text.upper(), (TV - 300) * k, 800 * k, color, biggest=460 * k), k, x, HEIGHT / 2)  # type: ignore[return-value]
                     for text, color, x in zip(words, (STYLES[chosen["style"]].accent if not chosen["accent"] else chosen["accent"], "#FFFFFF"),
                                               (TV / 2, 2.5 * TV), strict=True))

    def belt(self, pace: float) -> Belt:
        return self.bank.get("belt", (*(self.key(n) for n in range(len(self.walls))), pace), lambda: Belt(self, pace))


def _centered(stage: Stage, image, k: float, x: float, y: float) -> Sprite:
    return stage.sprite(image, x - image.width / k / 2, y - image.height / k / 2, source=k, trim=False)


def _photo_spec() -> dict[str, Any]:
    from .reference_flyers import FONT

    def text(value: str) -> dict[str, Any]:
        return {"cx": 60.0, "cy": 20.0, "px": 10.0, "w": 60.0, "lines": 1, "adv": 1.08, "ls": 0.0, "color": "#FFFFFF", "text": value, "font": FONT, "z": 5}
    area = [0.0, 0.0, TV / SCALE, HEIGHT / SCALE]
    return {"image": area, "image_z": 20, "plates": [], "name": text("NOME"), "currency": text("R$"), "integer": text("8"), "cents": text(",88"), "unit": text("KG")}


def _cut(image) -> Any:
    """Tira a sobra transparente e, em foto com fundo branco, o branco em volta do produto."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter
    box = image.getchannel("A").getbbox()
    if box is None:
        return None
    image = image.crop(box)
    small = image.resize((max(1, min(360, image.width)), max(1, round(image.height * min(360, image.width) / image.width))))
    if min(small.getchannel("A").getpixel(at) for at in ((0, 0), (small.width - 1, 0), (0, small.height - 1), (small.width - 1, small.height - 1))) < 250:
        return image
    board = small.convert("RGB")
    if min(min(board.getpixel(at)) for at in ((0, 0), (small.width - 1, 0), (0, small.height - 1), (small.width - 1, small.height - 1))) < 232:
        return image  # foto de ambiente: fica inteira
    key = (255, 0, 255)
    for x in range(0, small.width, 8):
        for at in ((x, 0), (x, small.height - 1)):
            if min(board.getpixel(at)) > 236 and board.getpixel(at) != key:
                ImageDraw.floodfill(board, at, key, thresh=26)
    gone = ImageChops.difference(board, Image.new("RGB", board.size, key)).convert("L").point(lambda v: 255 if v else 0)
    kept = gone.histogram()[255] / (gone.width * gone.height)
    if not .12 < kept < .97:
        return image
    mask = gone.filter(ImageFilter.MinFilter(3)).resize(image.size, Image.Resampling.BICUBIC)
    image.putalpha(ImageChops.multiply(image.getchannel("A"), mask))
    box = image.getchannel("A").getbbox()
    return image.crop(box) if box else None


def _full_tv(cut, width: int, height: int, color: str):
    """O produto chega tão perto que enche a TV de ponta a ponta."""
    from PIL import Image, ImageFilter
    scale = max(width / cut.width, height / cut.height) * 1.04
    near = cut.resize((round(cut.width * scale), round(cut.height * scale)), Image.Resampling.LANCZOS)
    # O que sobrar nos cantos recebe o próprio produto desfocado, e não um fundo liso.
    blur = cut.resize((192, 108)).filter(ImageFilter.GaussianBlur(14))
    board = Image.new("RGBA", (192, 108), mix(color, "#FFFFFF", .10))
    board.alpha_composite(blur)
    board = board.resize((width, height), Image.Resampling.BICUBIC)
    left, top = (near.width - width) // 2, (near.height - height) // 2
    board.alpha_composite(near.crop((left, top, left + width, top + height)))
    board.putalpha(255)
    return board


def turn_count(count: int, layout: str = "cartoes") -> int:
    """Vezes em que as ofertas se revezam: a TV mais cheia manda."""
    amounts = [0, 0, 0]
    for spot in plan_of(layout, count).spots:
        amounts[min(2, int((spot.rect.x + spot.rect.width / 2) // TV))] += 1
    return max(amounts)


# --------------------------------------------------------------------------
# Esteira
# --------------------------------------------------------------------------
@dataclass(slots=True)
class _Left:
    panel: Any
    layers: list[Sprite | None]


class Belt:
    """Duas fileiras andando para a esquerda, por trás da arte; o destaque da arte troca a cada volta."""

    def __init__(self, cast: Cast, pace: float) -> None:
        from PIL import Image
        stage = self.stage = cast.stage
        # Pontos do painel por quadro que dão um número inteiro de pontos no vídeo: anda liso.
        self.speed = 4.5 if pace > 1.1 else 9.0 if pace < .9 else 6.0
        # A esteira precisa da arte na primeira TV e de lugares iguais; layout que não tem isso usa o solto.
        layout = next((wall.layout for wall in cast.walls if LAYOUTS[wall.layout].belt), "solto")
        cast = Cast(cast.document, [replace(wall, layout=layout) for wall in cast.walls], stage, cast.folder, bank=cast.bank, sharp=cast.sharp, say=cast.say)
        scenes = [cast.scene(number) for number in range(len(cast.walls))]
        items = [(number, item) for number, wall in enumerate(cast.walls) for item in wall.items]
        items += items[: len(items) % 2]
        wide, tall = (TV - 2 * MARGIN - GAP) / 2, (HEIGHT - 2 * MARGIN - GAP) / 2
        step = round(wide + GAP)
        self.step = step - step % 18
        self.columns = len(items) // 2
        size = cast.sharp
        cards = self._cards(cast, items, wide, tall)
        self.tiles = []
        for column in range(self.columns):
            tile = Image.new("RGBA", (round(self.step * size), round(HEIGHT * size)), (0, 0, 0, 0))
            for row in range(2):
                card = cards[column * 2 + row]
                extra = max(0, card.width - tile.width) // 2
                if extra:  # a folga em volta da oferta pode passar da coluna
                    card = card.crop((extra, 0, extra + tile.width, card.height))
                tile.alpha_composite(card, (max(0, round((tile.width - card.width) / 2)), max(0, round((MARGIN + row * (tall + GAP)) * size - (card.height - tall * size) / 2))))
            self.tiles.append(stage.fit(tile, size))
        self.total = round(self.columns * self.step / self.speed)
        self.seconds = self.total / FPS
        self.backs = [stage.fit(scene.backdrop, scene.size) for scene in scenes]
        self.lefts = []
        for scene in scenes:
            hero, middle = scene.pieces[0], art_places(len(scene.pieces) - 1)[0] if len(scene.pieces) > 3 else (TV - ART_W) // 2
            art = scene.base.crop(tuple(round(v * size) for v in (middle, 0, middle + ART_W, HEIGHT)))
            layers = [stage.sprite(layer, hero.box[0] / size - middle, hero.box[1] / size, source=size) for layer in (hero.card, hero.photo, hero.price)]
            self.lefts.append(_Left(stage.fit(art, size), layers))
        # Sombra na beirada da arte: os cartões somem atrás dela.
        shade = Image.linear_gradient("L").rotate(-90).resize((120, HEIGHT)).point(lambda v: v * 150 // 255)
        dark = Image.new("RGBA", shade.size, (0, 0, 0, 255))
        dark.putalpha(shade)
        self.edge = stage.sprite(dark, ART_W, 0, trim=False)

    @staticmethod
    def _cards(cast: Cast, items, wide: float, tall: float) -> list[Any]:
        """Todos os cartões no mesmo tamanho, inclusive os destaques."""
        from PIL import Image
        made, size = [], cast.sharp
        layout = cast.walls[0].layout
        if layout != "cartoes":
            place = Rect(40, MARGIN, wide, tall)
            owners = [(number, at) for number, wall in enumerate(cast.walls) for at in range(len(wall.items))]
            owners += owners[: len(owners) % 2]
            for turn, (number, at) in enumerate(owners):
                piece = spot_piece(layout, Kit(size, cast.color(number)), place, cast.offer(number, at), turn + turn // 2)
                piece.card.alpha_composite(piece.photo)
                piece.card.alpha_composite(piece.price)
                made.append(piece.card)
            return made
        for start in range(0, len(items), 10):
            group = items[start:start + 10]
            page = cast.walls[group[0][0]].page
            # Repete o primeiro no lugar do destaque, que aqui não é usado, e completa a tela com cartões iguais.
            filled = [item for _wall, item in group] + [group[0][1]] * (10 - len(group))
            scene = build_scene(cast.document, Wall(page, [group[0][1], *filled]), cast.folder, size=size)
            width = round((wide + 28) * size)
            for piece in scene.pieces[1:len(group) + 1]:
                card = piece.card.copy()
                for layer in (piece.photo, piece.price):
                    card.alpha_composite(layer)
                if card.width > width + 40 * size:  # a coluna ao lado da arte é um pouco mais larga
                    card = card.resize((round(width + 14 * size), round(card.height * (width + 14 * size) / card.width)), Image.Resampling.LANCZOS)
                made.append(card)
        del tall
        return made

    def draw(self, look, t: float):
        stage = self.stage
        number = min(self.total, round(t * FPS))
        turn = self.total / len(self.lefts)
        which = min(len(self.lefts) - 1, int(number % self.total / turn))
        local = (number % self.total - which * turn) / FPS
        frame = self.backs[which].copy()
        effect = look(which).effect
        offset = number * self.speed
        first, inside = int(offset // self.step), offset % self.step
        for place in range(WIDTH // self.step + 2):
            x = ART_W + place * self.step - inside
            if x >= WIDTH:
                break
            tile = self.tiles[(first + place) % self.columns]
            frame.paste(tile, (round(x * stage.kx), 0), tile)
        stage.draw(frame, self.edge)
        left = self.lefts[which]
        frame.paste(left.panel, (0, 0))
        card, photo, price = left.layers
        if effect is not None:
            effect.draw(frame, t, right=ART_W, bottom=430)
        if local < .7:  # o destaque anterior fica até o novo cobrir: a emenda da volta não pisca
            for layer in self.lefts[which - 1].layers:
                stage.draw(frame, layer)
        stage.draw(frame, card, 1.0, ease_out(local / .3))
        stage.draw(frame, photo, (.75 + .25 * spring((local - .1) / .5)), ease_out((local - .1) / .3))
        hit = (local - .5) / .16
        beat = (local - 1) % 2.4
        if hit > 0:
            stage.draw(frame, price, 1.6 - .6 * hit * hit if hit < 1 else 1 + .07 * math.sin(_clamp((beat - 1.8) / .4) * math.pi), _clamp(hit * 2.4))
        return frame


# --------------------------------------------------------------------------
# Gravação
# --------------------------------------------------------------------------
def panel_options(document: GraphicsDocument, style: str | None = None) -> dict[str, Any]:
    """As escolhas do encarte; um estilo pedido na hora chega inteiro, sem as peças trocadas no outro."""
    chosen = plan_options(document)
    style = OLD_STYLES.get(style or "", style)
    if style in STYLES and style != chosen["style"]:
        chosen.update(style=style, **dict.fromkeys(("transition", "entrance", "turns", "giant", "effect", "accent"), ""))
    return chosen


def make_program(document: GraphicsDocument, stage: Stage, folder: Path, *, options: dict[str, Any] | None = None, bank: Bank | None = None,
                 sharp: float = 1.0, say: Callable[[int], None] | None = None, walls: list[Wall] | None = None) -> Program:
    walls = walls or plan_walls(document)
    if not walls:
        raise ValueError("Monte o encarte antes de gerar o painel.")
    cast = Cast(document, walls, stage, folder, bank=bank or export_bank(), sharp=sharp, say=say)
    return Program(cast, options or panel_options(document), stage)


def export_wall_video(document: GraphicsDocument, target: Path, *, style: str | None = None, progress: Callable[[int, str], None] | None = None,
                      writer=Mp4Writer, size: tuple[int, int] = SIZE) -> tuple[Path, float]:
    """Grava o vídeo do painel. Falhou no meio: não deixa arquivo pela metade."""
    report = progress or (lambda _percent, _text: None)
    target = Path(target)
    if target.suffix.lower() != ".mp4":
        target = target.with_name(target.name + ".mp4")
    done = 0
    with tempfile.TemporaryDirectory(prefix="sr-painel-") as temporary:
        walls = plan_walls(document)

        def percent() -> int:
            return min(99, 100 * done // program.total) if program is not None else 0
        program: Program | None = None
        program = make_program(document, Stage(size), Path(temporary), options=panel_options(document, style), walls=walls,
                               say=lambda screen: report(percent(), f"Preparando a tela {screen + 1} de {len(walls)}"))
        partial = target.with_name(f".{target.stem}.parte.mp4")
        output = Queued(writer(partial, size))
        try:
            for frame in program.frames():
                output.write(frame)
                done += 1
                if done % 15 == 0:
                    report(percent(), "Gravando o painel animado")
            output.close()
            partial.replace(target)
        except BaseException:
            output.abort()
            partial.unlink(missing_ok=True)
            raise
    return target, done / FPS


def wall_video_name(document: GraphicsDocument, style: str | None = None) -> str:
    chosen = STYLES[panel_options(document, style)["style"]]
    return clean_name(f"{flyer_title(document)} painel {chosen.label.lower()}") + ".mp4"


__all__ = ["SIZE", "STYLES", "Bank", "Cast", "cells", "export_bank", "export_wall_video", "make_program", "panel_options", "preview_bank", "wall_video_name"]
