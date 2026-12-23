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
from threading import RLock
from typing import Any

from .export_center import clean_name, flyer_title
from .layout_swap import _colors, _restore
from .model import GraphicsDocument, GraphicsPage, Rect
from .operations import GraphicsSession
from .tv_layouts import FEW, LAYOUTS, Kit, Offer, Plan, Spot, ground, layout_base, lowered, plan_of, spot_piece
from .tv_commercial import price_ink
from .tv_motion import PLATE, Act, Card, Giant, Sprite, Stage, light_of, mix, turns_of
from .tv_plan import options as plan_options
from .tv_plan import plan_walls
from .tv_scenery import living
from .tv_seal import readable, seal
from .tv_shows import Brand, Cart, Duel, cart_places, make_brand, make_cart, make_duel, make_pick
from .tv_styles import FPS, STYLES, Program
from .tv_type import clear, info_pill, line_of, price_block, promo_plate, slot_texts, stacked, text_block
from .video_export import Mp4Writer, Queued, _clamp, drawn_together, ease_out, spring
from .wall_export import (
    ART_W,
    GAP,
    HEIGHT,
    MARGIN,
    SCALE,
    SEAL,
    TV,
    WIDTH,
    Piece,
    Scene,
    Wall,
    _card,
    art_places,
    build_ground,
    build_scene,
    cells,
    compose,
    until_of,
    wall_document,
    wall_top,
)

SIZE = (3840, 2160)
OLD_STYLES = {"completa": "risco"}


class Bank:
    """Guarda o que já foi desenhado. Mudar de estilo na prévia não redesenha os cartões.

    Duas linhas podem usar a mesma: a que toca a prévia e a que adianta as próximas telas. Só uma
    desenha por vez, e em pedaços pequenos, para uma não segurar a outra.
    """

    def __init__(self, limits: dict[str, int]) -> None:
        self.limits, self.kept = limits, {}
        self._shelves, self._work = RLock(), RLock()

    def _find(self, kind: str, key: Any) -> tuple[bool, Any]:
        with self._shelves:
            shelf = self.kept.setdefault(kind, OrderedDict())
            if key not in shelf:
                return False, None
            shelf.move_to_end(key)
            return True, shelf[key]

    def has(self, kind: str, key: Any) -> bool:
        return self._find(kind, key)[0]

    def get(self, kind: str, key: Any, make: Callable[[], Any]) -> Any:
        found, value = self._find(kind, key)
        if found:
            return value
        with self._work:
            found, value = self._find(kind, key)  # a outra linha pode ter acabado de fazer
            if found:
                return value
            value = make()
            with self._shelves:
                shelf = self.kept[kind]
                shelf[key] = value
                while len(shelf) > self.limits.get(kind, 4):
                    shelf.popitem(last=False)
        return value


def export_bank() -> Bank:
    """Em 4K cada peça pesa dezenas de MB: guarda só o que o trecho de agora e o seguinte usam."""
    return Bank({"made": 2, "ground": 1, "base": 1, "texts": 200, "piece": 1, "card": 12, "scene": 1, "act": 2, "view": 2, "backs": 12,
                 "giant": 2, "back": 2, "solo": 12, "face": 2, "belt": 1, "opening": 1, "cut": 12, "cover": 2, "duel": 1, "cart": 1, "brand": 1})


def preview_bank() -> Bank:
    return Bank({"made": 12, "ground": 12, "base": 12, "texts": 400, "piece": 4, "card": 90, "scene": 2, "act": 6, "view": 8, "backs": 36,
                 "giant": 24, "back": 8, "solo": 36, "face": 24, "belt": 1, "opening": 2, "cut": 70, "cover": 4, "duel": 1, "cart": 1, "brand": 1})


# --------------------------------------------------------------------------
# Elenco
# --------------------------------------------------------------------------
class Cast:
    """Entrega as peças desenhadas de cada tela, guardando o que já fez."""

    def __init__(self, document: GraphicsDocument, walls: list[Wall], stage: Stage, folder: Path, *, bank: Bank, sharp: float = 1.0,
                 say: Callable[[int], None] | None = None) -> None:
        """``sharp``: tamanho do desenho em relação ao painel; a prévia usa bem menos."""
        # A grade de cartões é montada pelo motor do encarte, que não tem a tela de poucas ofertas.
        walls = [replace(wall, layout="solto") if wall.layout == "cartoes" and len(wall.items) <= FEW else wall for wall in walls]
        self.document, self.walls, self.stage, self.folder = document, walls, stage, folder
        self.bank, self.sharp, self.say = bank, sharp, say or (lambda _screen: None)
        self._sessions: dict[int, GraphicsSession] = {}
        self._keys: dict[int, str] = {}
        self._items: dict[tuple[int, int], tuple[Any, ...]] = {}
        self._pages: dict[str, tuple[dict[str, Any], str]] = {}
        self._raw: dict[str, Any] | None = None
        self.missing: Callable[[str], None] | None = None  # na prévia, foto que não abre só avisa; na gravação, é erro

    # ---- Dados -------------------------------------------------------------
    def color(self, screen: int) -> str:
        return readable(_colors(self.walls[screen].page)[0], "#FFFFFF", 4.2)  # nome branco sempre se lê em cima dela

    def until(self, screen: int) -> str:
        """A validade escrita no encarte desta tela."""
        return until_of(self.walls[screen].page)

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

    def _page(self, screen: int) -> tuple[dict[str, Any], str]:
        """A página que empresta a arte e a impressão digital dela."""
        page = self.walls[screen].page
        if page.id not in self._pages:
            raw = next(value for value in self._source()["pages"] if value["id"] == page.id)
            pictures = [self._asset(node.get("asset_id")) for node in raw["nodes"].values()]
            self._pages[page.id] = raw, sha256(json.dumps([raw, pictures], sort_keys=True, default=str).encode()).hexdigest()
        return self._pages[page.id]

    def _source(self) -> dict[str, Any]:
        if self._raw is None:
            self._raw = self.document.to_dict()
        return self._raw

    def _asset(self, asset_id: Any) -> Any:
        """A foto entra na chave: trocar o arquivo dela redesenha a oferta."""
        asset = self._source()["assets"].get(asset_id) if asset_id else None
        return asset and (asset, Path(str(asset.get("source") or "")).is_file())

    def _plain(self, screen: int) -> dict[str, Any]:
        """O documento só com a página que empresta a arte: base de todos os desenhos desta tela."""
        page, _key = self._page(screen)
        return {**self._source(), "active_page_id": page["id"], "pages": [page],
                "metadata": {key: value for key, value in self._source()["metadata"].items() if key not in ("products", "pending_products", "tv")}}

    def key(self, screen: int) -> str:
        """Muda quando qualquer coisa desta tela muda."""
        if screen not in self._keys:
            wall = self.walls[screen]
            text = repr((self._page(screen)[1], [self._item_key(screen, place) for place in range(len(wall.items))], wall.layout))
            self._keys[screen] = sha256(text.encode()).hexdigest()
        return self._keys[screen]

    def made(self, screen: int) -> GraphicsDocument:
        """A grade original montada pelo motor do encarte."""
        return self.bank.get("made", self.key(screen), lambda: wall_document(self.document, self.walls[screen]))

    def ground(self, screen: int) -> tuple[Scene, Any, float]:
        """Fundo, página da arte e onde começa o destaque. Só depende da página, não das ofertas."""
        def make() -> tuple[Scene, Any, float]:
            wall = self.walls[screen]
            made = wall_document(self.document, Wall(wall.page, wall.items[:1]))
            raw, art = build_ground(made, self.folder, size=self.sharp)
            return raw, art, wall_top(made)
        return self.bank.get("ground", (self._page(screen)[1], self.sharp, self.stage.size), make)

    def scene(self, screen: int) -> Scene:
        """A tela inteira em camadas: para a imagem parada, a grade original e a esteira."""
        wall = self.walls[screen]

        def make() -> Scene:
            if wall.layout == "cartoes":
                return build_scene(self.document, wall, self.folder, size=self.sharp, made=self.made(screen))
            raw, _art, _top = self.ground(screen)
            scene = Scene(self._ground_of(screen).copy(), raw.backdrop, color=raw.color, size=raw.size, header=raw.header)
            scene.pieces = [self._piece(screen, index) for index in range(len(self.plan(screen).spots))]
            return scene
        return self.bank.get("scene", self.key(screen), make)

    def _ground_of(self, screen: int) -> Any:
        wall = self.walls[screen]
        key = (self._page(screen)[1], wall.layout, len(wall.items), self.sharp, self.stage.size)
        return self.bank.get("base", key, lambda: layout_base(wall.layout, *self.ground(screen)[:2], len(wall.items)))

    def _spot(self, screen: int, index: int) -> tuple[Spot, tuple[Any, ...]]:
        """O lugar e a chave do desenho: a mesma oferta no mesmo lugar não é desenhada de novo."""
        spot = lowered(self.plan(screen).spots[index], self.ground(screen)[2])
        r = spot.rect
        return spot, (self._item_key(screen, spot.item), self.walls[screen].layout, spot.kind, spot.turn, r.x, r.y, r.width, r.height)

    def _piece(self, screen: int, index: int) -> Piece:
        spot, key = self._spot(screen, index)
        return self.bank.get("piece", key, lambda: spot_piece(self.walls[screen].layout, Kit(self.sharp, self.color(screen)), spot, self.offer(screen, spot.item)))

    def card(self, screen: int, index: int) -> Card:
        key = self._spot(screen, index)[1]
        return self.bank.get("card", key, lambda: self._card_of(self._piece(screen, index), LAYOUTS[self.walls[screen].layout].framed))

    def offer(self, screen: int, place: int) -> Offer:
        return Offer(self.texts(screen, place), self.cutout(screen, place))

    def cutout(self, screen: int, place: int) -> Any:
        """A foto do produto, recortada e sem sobra em volta; ``None`` quando não há foto."""
        def make() -> Any:
            try:
                return _cut(self._picture(screen, place))
            except Exception:
                if self.missing is None:
                    raise
                self.missing(self.name(screen, place))
                return None
        return self.bank.get("cut", self._item_key(screen, place), make)

    def _item_of(self, screen: int, card: int) -> int:
        """O destaque, ou qualquer oferta quando são poucas, pode aparecer em mais de uma TV."""
        return self.plan(screen).spots[card].item

    def texts(self, screen: int, place: int) -> dict[str, str]:
        """Nome e preço escritos pelo motor do encarte, com as regras de unidade e de promoção dele."""
        def make() -> dict[str, str]:
            session = self._board(screen, WIDTH / SCALE, HEIGHT / SCALE)
            slot = _card(session, Rect(TV + 40, 40, 906, 486), self.color(screen))
            _restore(session, slot, {**self.walls[screen].items[place], "locked": False})
            return slot_texts(session.page, slot)
        return self.bank.get("texts", self._item_key(screen, place), make)

    # ---- Tela com os cartões -----------------------------------------------
    def act(self, screen: int, turns: str = "", who: str = "todas") -> Act:
        """A tela pronta para tocar, com o que a vez das ofertas pede. Ninguém altera o que está guardado."""
        wall = self.walls[screen]

        def make() -> Act:
            act = self.bank.get("act", self.key(screen), lambda: self._act(screen))
            spots, on = self.plan(screen).spots, who != "nenhuma"
            rounds = turns_of(act.cards) if on else []
            if who == "destaques":
                rounds = [[next(i for i, spot in enumerate(spots) if spot.item == place)] for place in wall.giants]
            return replace(act, rounds=rounds,
                           backs=[self._back(screen, index, card) for index, card in enumerate(act.cards)] if on and turns == "virar" else [],
                           solos=[self.solo(screen, place) for place in (wall.giants if who == "destaques" else range(len(wall.items)))] if on and turns == "trio" else [])
        extra = turns if turns in ("virar", "trio") else ""
        return self.bank.get("view", (self.key(screen), extra, who, tuple(wall.giants) if who == "destaques" else ()), make)

    def _card_of(self, piece: Piece, framed: bool) -> Card:
        stage, size = self.stage, self.sharp
        x, y = piece.box[0] / size, piece.box[1] / size
        layers = [stage.sprite(layer, x, y, source=size) for layer in (piece.card, piece.photo, piece.price)]
        joined = piece.card.copy()
        for layer in (piece.photo, piece.price):
            joined.alpha_composite(layer)
        whole = stage.sprite(joined, x, y, source=size)
        assert whole is not None
        edge = 14  # o recorte passa esse tanto da moldura
        box = ((x + edge, y + edge, (piece.box[2] - piece.box[0]) / size - 2 * edge, (piece.box[3] - piece.box[1]) / size - 2 * edge)
               if piece.rect is None else (piece.rect.x, piece.rect.y, piece.rect.width, piece.rect.height))
        return Card(layers[0] or whole, layers[1], layers[2], whole, box, framed)

    def _act(self, screen: int) -> Act:
        from PIL import ImageEnhance
        self.say(screen)
        stage, plan = self.stage, self.plan(screen)
        if self.walls[screen].layout == "cartoes":
            scene = self.scene(screen)
            base, full = stage.fit(scene.base, scene.size), stage.fit(compose(scene), scene.size)
            cards = [self._card_of(piece, True) for piece in scene.pieces]
        else:
            base = stage.fit(self._ground_of(screen), self.sharp)
            cards = [self.card(screen, index) for index in range(len(plan.spots))]
            full = base.copy()
            for card in cards:
                stage.draw(full, card.whole)
        bottom = min((card.box[1] for card, spot in zip(cards, plan.spots, strict=True) if spot.kind == "hero"), default=430 + SEAL) - (SEAL if self.until(screen) else 0)
        air = [(x, x + ART_W, bottom) for x in plan.arts] or [(0, TV, 150), (TV, 2 * TV, 150), (2 * TV, WIDTH, 150)]
        return Act(base, full, ImageEnhance.Brightness(full).enhance(.50), cards, ImageEnhance.Brightness(base).enhance(.50), air=air)

    def _back(self, screen: int, index: int, card: Card) -> Sprite:
        """Verso do cartão: nome pequeno em cima e o preço do tamanho que couber."""
        place = self._item_of(screen, index)
        return self.bank.get("backs", (*self._item_key(screen, place), card.box, card.framed), lambda: self._draw_back(screen, place, card))

    def _draw_back(self, screen: int, place: int, card: Card) -> Sprite:
        from PIL import Image, ImageDraw
        stage, texts = self.stage, self.texts(screen, place)
        k = stage.ky  # desenha sem espremer e só depois encolhe a largura
        width, height = card.box[2] * k, card.box[3] * k
        image = Image.new("RGBA", (max(1, round(width)), max(1, round(height))), clear(self.color(screen)))
        if card.framed:  # oferta solta vira e mostra só as letras, sem cartão
            ImageDraw.Draw(image).rounded_rectangle((0, 0, image.width - 1, image.height - 1), 18 * k, fill=self.color(screen))
        head = height * .20
        name = text_block(texts["name"], width * .90, head * .72, "#FFFFFF", biggest=head * .80, lines=2)
        image.alpha_composite(name, (round((image.width - name.width) / 2), max(0, round(height * .05 + (head - name.height) / 2))))
        ink = "#FFFFFF" if card.framed else "#FFD23F"
        plate = promo_plate(texts, height * .20, self.color(screen), ink, edge=ink, radius=.25)
        info = info_pill(texts, height * .065, self.color(screen), ink, edge=ink, width=width * .86, one_line=True)
        price = price_block(texts, width * .86, height * (.56 if plate is None and info is None else .40), ink)
        image.alpha_composite(price, (round((image.width - price.width) / 2), round(height * .26 + (height * .48 - price.height) / 2)))
        below = height * .26 + height * .48
        for extra in (plate, info):
            if extra is not None and below + extra.height <= image.height:
                image.alpha_composite(extra, (round((image.width - extra.width) / 2), round(below)))
                below += extra.height + height * .02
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
        if (screen, place) not in self._items:
            item = self.walls[screen].items[place]
            text = json.dumps([item, self._asset((item.get("photo") or {}).get("asset_id")), self.color(screen)], sort_keys=True, default=str)
            self._items[screen, place] = (sha256(text.encode()).hexdigest(), self.stage.size, self.sharp)
        return self._items[screen, place]

    def solo(self, screen: int, place: int) -> Sprite:
        """Uma oferta do tamanho de uma TV, sem quadro."""
        def make() -> Sprite:
            piece = spot_piece("solto", Kit(self.stage.ky, self.color(screen)), Spot(0, Rect(0, 0, TV, HEIGHT), "big", place), self.offer(screen, place))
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
            backdrop = self.ground(screen)[0].backdrop
            small = backdrop.resize((576, 108))
            back = Image.blend(small, Image.new("RGB", small.size, self.color(screen)), .72)
            light = sum(ImageStat.Stat(back).mean) / 3
            back = ImageEnhance.Brightness(back).enhance(min(1.0, 62 / max(light, 1.0)))
            if lit:
                glow = Image.new("L", back.size, 0)
                ImageDraw.Draw(glow).ellipse((206, 4, 370, 104), fill=190)
                back.paste(mix(self.color(screen), "#FFFFFF", .30 if light_of(self.color(screen)) < 60 else .22), (0, 0), glow.filter(ImageFilter.GaussianBlur(20)))
            return back.resize(self.stage.size, Image.Resampling.BICUBIC)
        return self.bank.get("back", (self._page(screen)[1], self.stage.size, lit), make)

    def giant(self, screen: int, place: int, note: str = "", mode: str = "solta") -> Giant:
        def make() -> Giant:
            from PIL import Image
            stage, texts = self.stage, self.texts(screen, place)
            k = stage.ky
            middle = HEIGHT / 2
            name = _centered(stage, text_block(texts["name"], (TV - 240) * k, (760 if not note else 700) * k, "#FFFFFF", biggest=330 * k), k, TV / 2, 470 if not note else 440)
            # Como no encarte: plaquinha "NA PROMOÇÃO" e o selo do Clube e do limite embaixo do preço, nas cores do destaque.
            plate = promo_plate(texts, 170 * k, mix(self.color(screen), "#FFFFFF", .12), "#FFFFFF", edge="#FFFFFF", radius=.22)
            info = info_pill(texts, 58 * k, mix(self.color(screen), "#FFFFFF", .12), "#FFFFFF", edge="#FFFFFF", width=(PLATE[2] - 160) * k, one_line=True)
            price = price_block(texts, (PLATE[2] - 150) * k, (360 if plate or info else 500) * k, "#FFFFFF")
            whole = _beside(price, plate, info, 22 * k)
            room = min(1.0, (PLATE[3] - 110) * k / whole.height, (PLATE[2] - 110) * k / whole.width) if plate or info else 1.0
            if room < 1.0:  # a plaquinha da promoção não encosta na borda do painel
                whole = whole.resize((max(1, round(whole.width * room)), max(1, round(whole.height * room))), Image.Resampling.LANCZOS)
            digits = _centered(stage, whole, k, PLATE[0] + PLATE[2] / 2, middle + (0 if plate or info else 20))
            # A validade vai sempre em uma placa própria; a frase da pessoa fica logo acima dela.
            plate_line = seal(self.until(screen), 88 * k, widest=(TV - 300) * k)
            said = line_of(note.upper(), 62 * k, "#FFD23F", "SRBarlow-Regular.ttf") if note else None
            words = stacked(said, plate_line, 18 * k) if said is not None else plate_line
            line = _centered(stage, words, k, TV / 2, 1006 - words.height / k / 2 + 30) if words is not None else None
            return Giant(name, self._photo(screen, place, mode), digits, line, self._back_of(screen, mode == "solta"), texts["name"], mode)
        return self.bank.get("giant", (*self._item_key(screen, place), note, mode, self._page(screen)[1]), make)

    # ---- Efeitos especiais -----------------------------------------------------
    def cover(self, screen: int) -> Sprite:
        """Todas as ofertas da tela numa figura só, sem o fundo: o cenário se mexe atrás dela."""
        def make() -> Sprite:
            from PIL import Image
            image = Image.new("RGBA", self.stage.size)
            for card in self.bank.get("act", self.key(screen), lambda: self._act(screen)).cards:
                whole = card.whole.image
                left, top = round(card.whole.x - whole.width / 2), round(card.whole.y - whole.height / 2)
                image.alpha_composite(whole, (max(0, left), max(0, top)), (max(0, -left), max(0, -top)))
            return Sprite(image, image.width / 2, image.height / 2)
        return self.bank.get("cover", self.key(screen), make)

    def living(self, screen: int) -> list[str]:
        """O que a foto de cada lugar da tela faz quando a foto viva está ligada."""
        return [living(self.name(screen, spot.item)) for spot in self.plan(screen).spots]

    def duel(self, pair: list[tuple[int, int]], accent: str) -> Duel:
        key = (*(self._item_key(*at) for at in pair), accent, self.until(pair[0][0]))
        return self.bank.get("duel", key, lambda: make_duel(self.stage, self.solo(*pair[0]), self.solo(*pair[1]), accent, self.until(pair[0][0])))

    def cart(self, picks: list[tuple[int, int]], accent: str) -> Cart:
        def make() -> Cart:
            k, rows = self.stage.ky, [at for at in picks if self.cutout(*at) is not None]
            places = cart_places(len(rows))
            ink = price_ink(self.color(picks[0][0]), accent)
            wide = [TV / max(1, sum(int(x // TV) == int(place // TV) for x in places)) for place in places]
            tone = Kit(k, self.color(picks[0][0]))
            ready = [make_pick(self.stage, self.cutout(*at), self.texts(*at)["name"], price_block(self.texts(*at), 620 * k, 176 * k, ink), place, width, accent, turn,
                               tags=[tone.plate(self.texts(*at), 132, tone.accent, tone.digits),
                                     tone.info(self.texts(*at), 44, tone.accent, tone.digits, w=width * .8, one_line=True)])
                     for turn, (at, place, width) in enumerate(zip(rows, places, wide, strict=True))]
            return make_cart(self.stage, [pick for pick in ready if pick is not None], self.color(picks[0][0]), self.until(picks[0][0]))
        return self.bank.get("cart", (*(self._item_key(*at) for at in picks), self._page(picks[0][0])[1], accent), make)

    def brand(self, words: str) -> Brand:
        return self.bank.get("brand", (self.stage.size, words), lambda: make_brand(self.stage, store_logo(), words))

    # ---- Abertura ------------------------------------------------------------
    def opening(self, screen: int, chosen: dict[str, Any]) -> tuple[Sprite | None, tuple[Sprite, Sprite]]:
        """Selo e frases, desenhados uma vez só: valem para todos os quadros da abertura."""
        words = (chosen["open_left"], chosen["open_right"], chosen["accent"], chosen["style"], sum(len(wall.items) for wall in self.walls))
        return self.bank.get("opening", (self.key(screen), words), lambda: (self._header(screen), self._phrases(chosen)))

    def _header(self, screen: int) -> Sprite | None:
        """Topo da arte, com borda redonda, do maior tamanho que cabe na TV do meio."""
        from PIL import Image
        image = self.ground(screen)[0].header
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

    def belt_seconds(self, pace: float) -> float:
        return belt_frames(sum(len(wall.items) for wall in self.walls), pace) / FPS

    def belt(self, pace: float) -> Belt:
        return self.bank.get("belt", (*(self.key(n) for n in range(len(self.walls))), pace), lambda: Belt(self, pace))


def store_logo():
    """O logo do supermercado que já está nos encartes; sem ele, o do SR Studio."""
    from PIL import Image

    from .style_copy import _STORE_LOGO, _art
    found = _art(_STORE_LOGO)
    if found is None:
        with Image.open(Path(__file__).resolve().parents[1] / "assets" / "brand" / "SR_logo.png") as image:
            found = image.convert("RGBA")
    box = found.getchannel("A").getbbox()
    return found.crop(box) if box else found


def _centered(stage: Stage, image, k: float, x: float, y: float) -> Sprite:
    return stage.sprite(image, x - image.width / k / 2, y - image.height / k / 2, source=k, trim=False)


def _photo_spec() -> dict[str, Any]:
    from .reference_flyers import FONT

    def text(value: str) -> dict[str, Any]:
        return {"cx": 60.0, "cy": 20.0, "px": 10.0, "w": 60.0, "lines": 1, "adv": 1.08, "ls": 0.0, "color": "#FFFFFF", "text": value, "font": FONT, "z": 5}
    area = [0.0, 0.0, TV / SCALE, HEIGHT / SCALE]
    return {"image": area, "image_z": 20, "plates": [], "name": text("NOME"), "currency": text("R$"), "integer": text("8"), "cents": text(",88"), "unit": text("KG")}


def _beside(price, plate, info, gap: float):
    """O preço com a plaquinha da promoção e o selo embaixo, lado a lado, tudo centrado."""
    from PIL import Image
    under = [image for image in (plate, info) if image is not None]
    if not under:
        return price
    row_w = sum(image.width for image in under) + gap * (len(under) - 1)
    row_h = max(image.height for image in under)
    board = Image.new("RGBA", (max(price.width, round(row_w)), price.height + round(gap) + row_h), (0, 0, 0, 0))
    board.alpha_composite(price, ((board.width - price.width) // 2, 0))
    x = (board.width - row_w) / 2
    for image in under:
        board.alpha_composite(image, (round(x), price.height + round(gap) + (row_h - image.height) // 2))
        x += image.width + gap
    return board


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


def belt_speed(pace: float) -> float:
    """Pontos do painel por quadro que dão um número inteiro de pontos no vídeo: anda liso."""
    return 4.5 if pace > 1.1 else 9.0 if pace < .9 else 6.0


def belt_step() -> int:
    step = round((TV - 2 * MARGIN - GAP) / 2 + GAP)
    return step - step % 18


def belt_frames(offers: int, pace: float) -> int:
    return round((offers + offers % 2) // 2 * belt_step() / belt_speed(pace))


class Belt:
    """Duas fileiras andando para a esquerda, por trás da arte; o destaque da arte troca a cada volta."""

    def __init__(self, cast: Cast, pace: float) -> None:
        from PIL import Image
        stage = self.stage = cast.stage
        self.speed, self.step = belt_speed(pace), belt_step()
        # A esteira precisa da arte na primeira TV e de lugares iguais; layout que não tem isso usa o solto.
        layout = next((wall.layout for wall in cast.walls if LAYOUTS[wall.layout].belt), "solto")
        cast = Cast(cast.document, [replace(wall, layout=layout) for wall in cast.walls], stage, cast.folder, bank=cast.bank, sharp=cast.sharp, say=cast.say)
        scenes = [cast.scene(number) for number in range(len(cast.walls))]
        items = [(number, item) for number, wall in enumerate(cast.walls) for item in wall.items]
        items += items[: len(items) % 2]
        wide, tall = (TV - 2 * MARGIN - GAP) / 2, (HEIGHT - 2 * MARGIN - GAP) / 2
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
        self.total = belt_frames(len(items), pace)
        self.seconds = self.total / FPS
        # Nome branco solto pede fundo escuro; a grade de cartões tem o seu próprio quadro.
        self.backs = [stage.fit(scene.backdrop if layout == "cartoes" else ground(scene.backdrop, cast.color(number)), scene.size) for number, scene in enumerate(scenes)]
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
                piece = spot_piece(layout, Kit(size, cast.color(number)), Spot(0, place, "cell", turn + turn // 2), cast.offer(number, at))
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
                      writer=Mp4Writer, size: tuple[int, int] = SIZE, codec: str = "", detail: bool = False, _rows: bool | None = None) -> tuple[Path, float]:
    """Grava o vídeo do painel. Falhou no meio: não deixa arquivo pela metade.

    ``codec``: gravador da placa de vídeo. Se ele falhar no meio, o vídeo recomeça pelo processador.
    ``detail``: desenha as 2160 linhas. As TVs do painel têm 1080; por isso o normal é desenhar 1080 e repetir cada
    uma, que na tela dá na mesma e leva metade do tempo.
    """
    if codec:
        try:
            return export_wall_video(document, target, style=style, progress=progress, size=size, detail=detail,
                                     writer=lambda path, at: writer(path, at, codec), _rows=getattr(writer, "doubles_rows", False))
        except Exception as exc:
            if not type(exc).__module__.startswith("av"):
                raise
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
        half = not detail and (getattr(writer, "doubles_rows", False) if _rows is None else _rows)
        program = make_program(document, Stage((size[0], size[1] // 2) if half else size), Path(temporary), options=panel_options(document, style), walls=walls,
                               say=lambda screen: report(percent(), f"Preparando a tela {screen + 1} de {len(walls)}"))
        partial = target.with_name(f".{target.stem}.parte.mp4")
        disk = writer(partial, size)
        output, prepare = Queued(disk), getattr(disk, "prepare", None)
        film = program

        def draw(number: int) -> Any:
            image = film.frame(number)
            return prepare(image) if prepare is not None else image
        try:
            for frame in drawn_together(program.total, draw, program.still):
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
