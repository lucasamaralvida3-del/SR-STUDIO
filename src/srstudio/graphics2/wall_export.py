"""Painel da loja: três TVs lado a lado mostrando uma imagem só, de 5760 x 1080.

Medidas tiradas das artes que já passam no painel: na primeira TV, a página do
encarte com o destaque e uma coluna de cartões; nas outras duas, quatro cartões em
cada. Nenhum cartão cai na emenda entre as TVs.
"""
from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .export_center import clean_name, flyer_title, new_folder
from .grid_flyers import U, create_grid_card
from .layout_swap import _colors, _is_learned_page, _rebuild, _restore
from .model import GraphicsDocument, GraphicsPage, NodeKind, Rect
from .operations import GraphicsSession
from .tv_export import _render
from .tv_plan import PER_WALL, Wall, plan_walls, split_walls

WIDTH, HEIGHT, TV = 5760, 1080, 1920
ART_W = 864  # a página 4:5 na altura da TV
MARGIN, GAP = 40.0, 28.0
SCALE = 1.8  # a página é montada menor, na escala de letra dos cartões em grade
HERO = Rect(22, 432, 820, 578)
SEAL = 86.0  # faixa da validade em cima do destaque, com a folga até ele
# Cartões em cada TV, conforme a quantidade além do destaque.
SHARE = {0: (0, 0, 0), 1: (0, 1, 0), 2: (0, 1, 1), 3: (1, 1, 1), 4: (2, 1, 1), 5: (1, 2, 2), 6: (2, 2, 2), 7: (1, 3, 3),
         8: (2, 3, 3), 9: (1, 4, 4), 10: (2, 4, 4)}


@dataclass(slots=True)
class Piece:
    """Uma oferta separada em camadas, com a posição no painel."""

    box: tuple[int, int, int, int]  # recorte comum às três camadas
    card: Any
    photo: Any
    price: Any
    rect: Rect | None = None  # o lugar da oferta, sem a folga do recorte


@dataclass(slots=True)
class Scene:
    base: Any  # fundo e arte, sem ofertas
    backdrop: Any  # só o fundo, sem a arte da esquerda
    pieces: list[Piece] = field(default_factory=list)
    color: str = "#000000"
    size: float = 1.0  # tamanho do desenho em relação ao painel; a prévia usa menos
    header: Any = None  # topo da arte, na largura de uma TV, para a abertura
    until: str = ""


def cells(count: int) -> list[Rect]:
    """Lugar de cada cartão além do destaque, da esquerda para a direita, de cima para baixo."""
    found = []
    for screen, amount in enumerate(SHARE[count]):
        left = ART_W + MARGIN if screen == 0 else screen * TV + MARGIN
        width, height = (screen + 1) * TV - MARGIN - left, HEIGHT - 2 * MARGIN
        half_w, half_h = (width - GAP) / 2, (height - GAP) / 2
        down, right = MARGIN + half_h + GAP, left + half_w + GAP
        if amount == 1:
            found.append(Rect(left, MARGIN, width, height))
        elif amount == 2 and screen == 0:
            found += [Rect(left, MARGIN, width, half_h), Rect(left, down, width, half_h)]
        elif amount == 2:
            found += [Rect(left, MARGIN, half_w, height), Rect(right, MARGIN, half_w, height)]
        elif amount == 3:
            found += [Rect(left, MARGIN, half_w, height), Rect(right, MARGIN, half_w, half_h), Rect(right, down, half_w, half_h)]
        elif amount == 4:
            found += [Rect(x, y, half_w, half_h) for y in (MARGIN, down) for x in (left, right)]
    return found


def art_places(count: int) -> list[int]:
    """Onde a arte aparece: encostada à esquerda, ou no meio das TVs que ficariam vazias."""
    middle = (TV - ART_W) // 2
    if count >= 3:
        return [0]
    return [middle] if count == 2 else [middle, 2 * TV + middle] if count == 1 else [screen * TV + middle for screen in range(3)]


def date_of(page: GraphicsPage) -> str:
    node = page.node(str(page.metadata.get("campaign_date_node") or ""))
    return " ".join(str(node.text or "").split()) if node is not None and node.visible else ""


def until_of(page: GraphicsPage) -> str:
    """A validade que vai para a TV: a escrita na arte ou, se a arte não tem data, a do encarte."""
    if page.node(str(page.metadata.get("campaign_date_node") or "")) is not None:
        return date_of(page)
    return " ".join(str(page.metadata.get("campaign_date_display") or "").split())


def _learned_art(session, page: GraphicsPage) -> Rect:
    """Campanha vinda dos PPTX: usa o fundo feito para poucos produtos, que deixa o título livre em cima."""
    from . import layout_memory as memory
    from .campaign_change import _clear
    campaign = str(page.metadata.get("campaign_id") or "")
    city = str(page.metadata.get("campaign_city") or session.document.metadata.get("reference_city") or "")
    date = str(page.metadata.get("campaign_date_display") or date_of(page))

    def top(layout: dict[str, Any]) -> float:
        return min(memory._bounds(spec).y for spec in layout["slots"])
    layouts = memory._memory()[campaign]["layouts"]
    chosen = min(layouts, key=lambda layout: (top(layout) < 450, layout["count"], -top(layout)))
    _clear(page)
    memory.build_learned_page(session, campaign, chosen["id"], city=city, date=date, used=0)
    start = min(620.0, max(345.0, top(chosen) * ART_W / page.width)) if top(chosen) >= 450 else HERO.y
    return Rect(HERO.x, start, HERO.width, HERO.bottom - start)


def _lighter(color: str) -> str:
    """Tarja do nome um tom acima da plaqueta, para o preço não se misturar com a moldura."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return "#{:02X}{:02X}{:02X}".format(*(round(v + (255 - v) * .075) for v in (r, g, b)))


def _card(session, cell: Rect, color: str, *, hero: bool = False):
    """Cartão nas medidas do painel, com plaqueta maior quando sobra altura."""
    unit = SCALE * U
    design = Rect(cell.x / unit, cell.y / unit, cell.width / unit, cell.height / unit)
    big = hero or cell.height > 700
    slot = create_grid_card(session, design, "big" if big else "small", color, plate_height=98.0 if hero else 118.0 if big else 88.0,
                            header=73.0 if hero else 84.0 if big else 50.0)
    frame = next((session.page.node(i) for i in slot.metadata["decorative_nodes"]
                  if session.page.node(i).metadata.get("grid_part") == "frame"), None)
    if frame is not None:
        frame.style["fill"] = _lighter(color)
    return slot


def wall_document(document: GraphicsDocument, wall: Wall) -> GraphicsDocument:
    """Página 0: a arte sem ofertas. Página 1: só as ofertas, na posição do painel."""
    raw = {**document.to_dict(), "active_page_id": wall.page.id}
    raw["pages"] = [page for page in raw["pages"] if page["id"] == wall.page.id]
    raw["metadata"] = {key: value for key, value in raw["metadata"].items() if key not in ("products", "pending_products")}
    session = GraphicsSession(GraphicsDocument.from_dict(raw))
    page = session.page
    color = _colors(page)[0]
    _rebuild(session, page.id, [], "")
    hero = _learned_art(session, page) if _is_learned_page(page) else HERO
    if until_of(page):  # abre lugar para a validade, que na TV vai numa placa própria
        hero = Rect(hero.x, hero.y + SEAL, hero.width, hero.height - SEAL)
    board = GraphicsPage(name="Painel", width=WIDTH / SCALE, height=HEIGHT / SCALE, background="#FFFFFF")
    session.document.pages.append(board)
    session.document.active_page_id = board.id
    others = len(wall.items) - 1
    places = [(Rect(x + hero.x, hero.y, hero.width, hero.height), wall.items[0], True) for x in art_places(others)]
    places += [(cell, item, False) for cell, item in zip(cells(others), wall.items[1:], strict=True)]
    for cell, item, is_hero in places:
        _restore(session, _card(session, cell, color, hero=is_hero), {**item, "locked": False})
    return session.document


def _backdrop(art, size: tuple[int, int]):
    """O meio da página, bem desfocado; arte escura fica quase preta, como no painel de hoje."""
    from PIL import Image, ImageEnhance, ImageFilter, ImageStat
    middle = art.crop((0, round(art.height * .45), art.width, round(art.height * .80)))
    small = middle.resize((720, 135), Image.Resampling.BILINEAR).filter(ImageFilter.GaussianBlur(22))
    light = sum(ImageStat.Stat(small).mean) / 3
    board = ImageEnhance.Brightness(small).enhance(.45 if light < 110 else .92)
    return board.resize(size, Image.Resampling.BICUBIC)


def _layer(board: GraphicsPage, shown: dict[str, bool], keep: set[str]) -> None:
    for node_id, node in board.nodes.items():
        node.visible = shown[node_id] and (node.kind is NodeKind.GROUP or node_id in keep)


def layers_of(page: GraphicsPage) -> tuple[set[str], set[str], set[str]]:
    """Nós de cartão, foto e preço de todas as ofertas da página."""
    card, photo, price = set(), set(), set()
    for slot in page.slots.values():
        image, name = (str(slot.node_by_role.get(role) or "") for role in ("image", "name"))
        for node_id in page.descendants(str(slot.metadata["root_node_id"])):
            node = page.node(node_id)
            (photo if node_id == image else price if node.z_index >= 30 and node_id != name else card).add(node_id)
    return card, photo, price


def wall_top(made: GraphicsDocument) -> float:
    """Altura em que começa o destaque: acima dela fica o título da campanha."""
    board = made.pages[1]
    first = next(iter(board.slots.values()), None)
    return board.node(str(first.metadata["root_node_id"])).rect.y * SCALE if first is not None else HERO.y


def build_ground(made: GraphicsDocument, folder: Path, *, size: float = 1.0) -> tuple[Scene, Any]:
    """Fundo da tela, sem oferta nenhuma, e a página da campanha na altura da TV."""
    from PIL import Image
    from .tv_seal import seal
    large = _render(made, 0, round(TV * min(1.0, size * 1.2)), folder)
    k = large.width / ART_W
    plate = seal(until_of(made.pages[0]), (SEAL - 12) * k, width=HERO.width * k)
    if plate is not None:
        large.paste(plate, (round((large.width - plate.width) / 2), round((wall_top(made) - SEAL) * k)), plate)
    art = large.resize((round(ART_W * size), round(HEIGHT * size)), Image.Resampling.LANCZOS)
    scene = Scene(_backdrop(art, (round(WIDTH * size), round(HEIGHT * size))), None, color=_colors(made.pages[0])[0], size=size)
    scene.backdrop, scene.until = scene.base.copy(), until_of(made.pages[0])
    scene.header = large.crop((0, 0, large.width, round(large.width * wall_top(made) / ART_W)))
    return scene, art


def build_scene(document: GraphicsDocument, wall: Wall, folder: Path, *, size: float = 1.0, made: GraphicsDocument | None = None) -> Scene:
    """Desenha a tela em camadas. Juntas, dão a imagem parada; separadas, servem para animar."""
    from .export_output import draw_page
    made = made or wall_document(document, wall)
    scene, art = build_ground(made, folder, size=size)
    width, height, board = scene.base.width, scene.base.height, made.pages[1]
    for x in art_places(len(wall.items) - 1):
        scene.base.paste(art, (round(x * size), 0))
    shown = {node_id: node.visible for node_id, node in board.nodes.items()}
    layers = []
    for keep in layers_of(board):
        _layer(board, shown, keep)
        layers.append(draw_page(made, 1, width, transparent=True))
    _layer(board, shown, set(shown))
    for slot in board.slots.values():
        rect = board.node(str(slot.metadata["root_node_id"])).rect
        edge, k = 14 * size, SCALE * size  # a plaqueta e o brilho passam um pouco da moldura
        box = (max(0, round(rect.x * k - edge)), max(0, round(rect.y * k - edge)),
               min(width, round(rect.right * k + edge)), min(height, round(rect.bottom * k + edge)))
        scene.pieces.append(Piece(box, *(layer.crop(box) for layer in layers)))
    return scene


def compose(scene: Scene):
    """A tela pronta, parada."""
    image = scene.base.copy()
    for piece in scene.pieces:
        for layer in (piece.card, piece.photo, piece.price):
            image.paste(layer, piece.box[:2], layer)
    return image


def wall_scene(document: GraphicsDocument, wall: Wall, folder: Path) -> Scene:
    """A tela no tamanho do painel, no layout dela."""
    from .tv_motion import Stage
    from .wall_video import Cast, export_bank
    return Cast(document, [wall], Stage((WIDTH, HEIGHT)), folder, bank=export_bank()).scene(0)


def export_wall(document: GraphicsDocument, parent: Path, *, progress: Callable[[int, int], None] | None = None) -> tuple[Path, int]:
    """Uma imagem PNG de 5760 x 1080 por tela. Falhou no meio: não deixa pasta pela metade."""
    walls = plan_walls(document)
    if not walls:
        raise ValueError("Monte o encarte antes de gerar o painel.")
    folder = new_folder(Path(parent), clean_name(f"{flyer_title(document)} painel"))
    try:
        with tempfile.TemporaryDirectory(prefix="sr-painel-") as temporary:
            for number, wall in enumerate(walls, 1):
                if progress is not None:
                    progress(number, len(walls))
                compose(wall_scene(document, wall, Path(temporary))).save(folder / f"painel {number:02d}.png", compress_level=3)
    except BaseException:
        for path in folder.iterdir():
            path.unlink(missing_ok=True)
        folder.rmdir()
        raise
    return folder, len(walls)


__all__ = ["PER_WALL", "Piece", "Scene", "Wall", "build_scene", "cells", "compose", "export_wall", "plan_walls", "split_walls", "wall_document"]
