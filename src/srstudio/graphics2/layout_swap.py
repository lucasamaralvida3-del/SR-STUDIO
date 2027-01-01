"""Troca só a posição das ofertas de uma página já montada.

Fundo, logo, data, cidade, produtos e fotos ficam como estão. O layout escolhido
na biblioteca diz onde fica cada oferta; o desenho do cartão continua sendo o da
página, para o encarte não misturar estilos.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from . import hand_changes
from . import layout_memory as memory
from . import reference_flyers as ref
from .flyer_figures import COVER_LIMIT, STRIP_LIMIT, covered, free_areas, page_figure
from .model import GraphicsPage, Rect, SmartSlot

GAP = 16.0
CARD_W, CARD_H = 414.0, 318.0  # cartão SR com a plaqueta, para lado 310
MIN_SIDE = 140.0  # cartão menor que isso fica ilegível
CORNER_TOP, CORNER_RIGHT = 470.0, 560.0  # embaixo do logo SR a página começa mais alto
_IMAGE_KEYS = ("bound_image_source", "manual_image_override", "manual_crop", "graphics2_preview_original_source")


# --------------------------------------------------------------------------
# Composições: destaques, cartões e barra de itens
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Composition:
    """``place``: lado dos destaques (L, R ou T, em cima); ``rows``: cartões por fileira."""

    heroes: int = 0
    place: str = "L"
    rows: tuple[int, ...] = ()
    strip: int = 0

    @property
    def id(self) -> str:
        return f"kit:{self.heroes}{self.place}:{'-'.join(map(str, self.rows))}:{self.strip}"

    @property
    def count(self) -> int:
        return self.heroes + sum(self.rows) + self.strip

    @property
    def label(self) -> str:
        cards = sum(self.rows)
        parts = [f"{self.heroes} destaque{'s' if self.heroes > 1 else ''}"] if self.heroes else []
        parts += [f"{cards} cart{'ões' if cards > 1 else 'ão'}"] if cards else []
        parts += [f"barra de {self.strip}"] if self.strip else []
        return " + ".join(parts)


_BESIDE = {1: (1,), 2: (1, 1), 3: (1, 1, 1), 4: (2, 2), 6: (2, 2, 2)}  # cartões ao lado do destaque
_BELOW = {2: (2,), 3: (3,), 4: (4,), 5: (5,), 6: (3, 3), 8: (4, 4)}  # cartões embaixo dos destaques
_ROWS = {2: ((2,),), 3: ((3,),), 4: ((2, 2),), 5: ((3, 2), (2, 3)), 6: ((3, 3),), 7: ((4, 3), (3, 4)), 8: ((4, 4), (3, 3, 2)),
         9: ((3, 3, 3), (5, 4)), 10: ((4, 3, 3), (5, 5)), 11: ((4, 4, 3),), 12: ((4, 4, 4),), 13: ((5, 4, 4),), 14: ((5, 5, 4),),
         15: ((5, 5, 5),), 16: ((4, 4, 4, 4),)}


def _parse(layout_id: str) -> Composition:
    try:
        _kit, hero, rows, strip = layout_id.split(":")
        found = Composition(int(hero[0]), hero[1], tuple(int(v) for v in rows.split("-") if v), int(strip))
    except (ValueError, IndexError) as exc:
        raise ValueError("Layout não encontrado.") from exc
    if _kit != "kit" or found.place not in "LRT" or found not in _compositions(found.count):
        raise ValueError("Layout não encontrado.")
    return found


@lru_cache(maxsize=64)
def _compositions(count: int) -> tuple[Composition, ...]:
    """Composições possíveis para a quantidade exata de produtos."""
    found: list[Composition] = []
    for strip in (5, 4, 3, 0):
        free = count - strip
        if free < 1:
            continue
        for heroes in (1, 2, 3):
            cards = free - heroes
            if cards < 0:
                continue
            if heroes == 1 and cards in _BESIDE:
                found += [Composition(1, side, _BESIDE[cards], strip) for side in "LR"]
            if cards == 0 or cards in _BELOW and (heroes > 1 or cards in (3, 4)):
                found.append(Composition(heroes, "T", _BELOW.get(cards, ()), strip))
        # Só cartões soltos, sem destaque nem barra, deixa a página vaga: apenas com muitos itens.
        if strip and free >= 4 or free == 4 or free >= 7:
            found += [Composition(0, "T", rows, strip) for rows in _ROWS.get(free, ())]
    return tuple(dict.fromkeys(found))


def _is_learned_page(page: GraphicsPage) -> bool:
    return memory.is_learned_campaign(str(page.metadata.get("campaign_id") or ""))


def _learned(layout_id: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    wanted = layout_id.removeprefix("pptx:")
    for campaign in memory._memory().values():
        for layout in campaign["layouts"]:
            if layout["id"] == wanted:
                return campaign, layout
    return None


def _ground(layout: dict[str, Any]) -> str:
    """O que há atrás das ofertas. ``ground`` marca fundos iguais nessa parte: a posição de um serve no outro."""
    return str(layout.get("ground") or layout["background"])


def _offer_bounds(spec: dict[str, Any]) -> Rect:
    """Espaço da oferta sem os enfeites do fundo (respingos, chamas) guardados junto com ela."""
    texts = [(spec[key]["cx"], spec[key]["cy"]) for key in ("name", "integer") if key in spec]
    photo = Rect(*spec["image"])
    texts.append((photo.x + photo.width / 2, photo.y + photo.height / 2))
    own = [plate for plate in spec["plates"] if (box := Rect(*plate["rect"])) and any(
        box.x <= x <= box.right and box.y <= y <= box.bottom for x, y in texts)]
    return memory._bounds({**spec, "plates": own})


def _page_area(page: GraphicsPage) -> Rect:
    """Parte da página reservada às ofertas, na escala de 1080."""
    if _is_learned_page(page):
        own = _learned(str(page.metadata.get("layout_memory") or ""))
        if own is not None and own[1]["slots"]:
            boxes = [_offer_bounds(spec) for spec in own[1]["slots"]]
            left, top = max(24.0, min(b.x for b in boxes)), max(24.0, min(b.y for b in boxes))
            right, bottom = min(1056.0, max(b.right for b in boxes)), min(1326.0, max(b.bottom for b in boxes))
            return Rect(left, top, right - left, bottom - top)
    return Rect(30.0, 540.0, 1020.0, 742.0)


def _card_rows(rows: tuple[int, ...], area: Rect) -> list[dict[str, Any]]:
    """Cartões do mesmo tamanho, o maior possível, espalhados por igual na área."""
    if not rows:
        return []
    widest, count = max(rows), len(rows)
    k = min((area.width - GAP * (widest - 1)) / widest / CARD_W, (area.height - GAP * (count - 1)) / count / CARD_H, 1.15)
    width, height = CARD_W * k, CARD_H * k
    down = min((area.height - height * count) / max(1, count - 1), 46.0) if count > 1 else 0.0
    top = area.y + (area.height - height * count - down * (count - 1)) / 2
    cells = []
    for line, amount in enumerate(rows):
        step = width + min(70.0, (area.width - width * amount) / max(1, amount - 1))
        edge = (area.width - width - step * (amount - 1)) / 2
        cells += [{"kind": "card", "side": 310.0 * k,
                   "rect": Rect(area.x + edge + i * step, top + line * (height + down), width, height)} for i in range(amount)]
    return cells


def plan_cells(page: GraphicsPage, layout_id: str) -> list[dict[str, Any]]:
    """Posição de cada oferta nesta página: ``kind`` é tag, card ou strip.

    Página com personagem: a composição usa a parte livre onde as ofertas ficam maiores.
    """
    kit = _parse(layout_id)
    area, figure = _page_area(page), page_figure(page)
    if not figure:
        return _cells_in(page, kit, area)
    if kit.strip:  # a barra do rodapé é a mesma; o resto precisa caber acima dela
        area = Rect(area.x, area.y, area.width, _strip_top(kit) - GAP - area.y)
    options = [_cells_in(page, kit, free) for free in free_areas(area, figure)[:6] if free.width > 200 and free.height > 200]
    options = [cells for cells in options if _legible(cells) and not _hides(figure, cells)]
    if not options:
        return _cells_in(page, kit, area)
    return max(options, key=lambda cells: (min(_weight(c) for c in cells if c["kind"] != "strip")
                                           if any(c["kind"] != "strip" for c in cells) else 0.0))


def _strip_top(kit: Composition) -> float:
    return 1056.0 if kit.strip == 5 else ref.STRIP_TOP


def _weight(cell: dict[str, Any]) -> float:
    """Tamanho com que a oferta aparece; o destaque precisa do dobro do cartão para parecer destaque."""
    if cell["kind"] == "card":
        return cell["side"]
    return min(cell["rect"].width / 1.5, cell["rect"].height / 1.3)


def _hides(figure: list[Rect], cells: list[dict[str, Any]]) -> bool:
    """Cartões quase não encostam no personagem; a barra pode passar na frente só da ponta de baixo dele."""
    return covered(figure, [cell["rect"] for cell in cells if cell["kind"] != "strip"]) > COVER_LIMIT \
        or covered(figure, [cell["rect"] for cell in cells]) > STRIP_LIMIT


def _cells_in(page: GraphicsPage, kit: Composition, area: Rect) -> list[dict[str, Any]]:
    learned = _is_learned_page(page)
    strip: list[dict[str, Any]] = []
    if kit.strip:
        top = _strip_top(kit)
        width = ref.PAGE_W / kit.strip
        strip = [{"kind": "strip", "rect": Rect(i * width, top, width, 1285.0 - top)} for i in range(kit.strip)]
        area = Rect(area.x, area.y, area.width, min(area.bottom, top - GAP) - area.y)
    if not kit.heroes:
        return _card_rows(kit.rows, area) + strip

    def lifted(rect: Rect) -> Rect:
        """Aproveita o canto livre embaixo do logo SR."""
        if learned or rect.x > 60 or rect.right > CORNER_RIGHT + 60 or rect.y > 560:
            return rect
        return Rect(rect.x, CORNER_TOP, rect.width, rect.bottom - CORNER_TOP)

    if kit.place == "T":
        share = 1.0 if not kit.rows else .60 if len(kit.rows) == 1 else .44
        height = area.height * share - (GAP if kit.rows else 0)
        width = min((area.width - GAP * 2 * (kit.heroes - 1)) / kit.heroes, 700.0)
        start = area.x + (area.width - width * kit.heroes - GAP * 2 * (kit.heroes - 1)) / 2
        heroes = [lifted(Rect(start + i * (width + GAP * 2), area.y, width, height)) for i in range(kit.heroes)]
        rest = Rect(area.x, area.y + area.height * share, area.width, area.height * (1 - share))
    else:
        columns = max(kit.rows)
        wide = area.width * (.60 if columns == 1 else .46)
        left = kit.place == "L"
        heroes = [lifted(Rect(area.x if left else area.right - wide, area.y, wide, area.height))]
        rest = Rect(area.x + wide + GAP if left else area.x, area.y, area.width - wide - GAP, area.height)
    return [{"kind": "tag", "rect": rect} for rect in heroes] + _card_rows(kit.rows, rest) + strip


def _legible(cells: list[dict[str, Any]]) -> bool:
    least = MIN_SIDE if len(cells) > 12 else 160.0
    return all(c["side"] >= least if c["kind"] == "card" else min(c["rect"].width, c["rect"].height) >= 200 for c in cells)


def layout_options(page: GraphicsPage, count: int | None = None) -> dict[str, Any]:
    """Layouts para a quantidade de produtos (a da página, por padrão), com o desenho de onde fica cada um."""
    count = len(_filled(page)) if count is None else count
    rows: list[dict[str, Any]] = []
    if _is_learned_page(page):
        # Outras páginas da mesma campanha entram com o desenho original.
        own = _learned(str(page.metadata.get("layout_memory") or ""))
        family = [layout for layout in own[0]["layouts"] if _ground(layout) == _ground(own[1])] if own else []
        # Família completa (uma página para cada quantidade): não precisa oferecer as que deixariam vaga vazia.
        complete = bool(own and own[1].get("ground")) and any(len(layout["slots"]) == count for layout in family)
        for layout in family:
            spare = len(layout["slots"]) - count
            if 0 <= spare <= (0 if complete else memory.MAX_EMPTY) and count > spare:
                rows.append({"id": f"pptx:{layout['id']}", "label": "Original da campanha", "count": count, "spare": spare,
                             "cells": [{"k": "card", **_numbers(memory._bounds(spec))} for spec in layout["slots"][:count]]})
    elif count in ref.page_layouts(page) and str(page.metadata.get("campaign_id") or "") in ref.CAMPAIGN_STYLE:
        rows.append({"id": f"sr:{count}", "label": "Padrão SR", "count": count,
                     "cells": [{"k": kind, **_numbers(rect)} for kind, rect in _native(count, page)]})
    if _is_grid_page(page) and 1 <= count <= GRID_MAX:
        rows.insert(0, {"id": f"grid:{count}", "label": "Grade", "count": count, "cells": _grid_cells(count, page)})
    figure, over = page_figure(page), []
    for kit in _compositions(count):
        if kit.strip and _is_learned_page(page):
            continue  # a barra encosta no rodapé, que só existe nos fundos do padrão SR
        cells = plan_cells(page, kit.id)
        if _legible(cells):
            row = {"id": kit.id, "label": kit.label, "count": count,
                   "cells": [{"k": c["kind"], **_numbers(c["rect"])} for c in cells]}
            if figure and _hides(figure, cells):
                over.append((covered(figure, [c["rect"] for c in cells]), len(over), row))
            else:
                rows.append(row)
    if not rows:  # não cabe na parte livre: oferece só os que menos encostam no personagem
        rows += [row for _hidden, _order, row in sorted(over)[:3]]
    return {"count": count, "layouts": rows, "color": _colors(page)[0], "art": _art_ids(page), "page_id": page.id,
            "current": str((page.metadata.get("reference_layout") or {}).get("layout") or "")}


GRID_MAX = 9
MAX_PRODUCTS = 17  # o maior dos encartes originais


def _is_grid_page(page: GraphicsPage) -> bool:
    layout = page.metadata.get("reference_layout") or {}
    return str(layout.get("layout") or "").startswith("grid:") or any(
        str(slot.metadata.get(ref.STYLE_KEY) or "").startswith("grid") for slot in page.slots.values())


def _grid_cells(count: int, page: GraphicsPage) -> list[dict[str, Any]]:
    from . import grid_flyers as grid
    if count == 1:
        return [{"k": "tag", **_numbers(grid._px(grid.single_area(page)))}]
    cells, strip = grid.page_cells(page, count)
    rows = [{"k": "card", **_numbers(grid._px(cell))} for cell, _size in cells]
    width = (grid.RIGHT - grid.LEFT) / max(1, strip)
    return rows + [{"k": "strip", **_numbers(grid._px(Rect(grid.LEFT + i * width, grid.STRIP_TOP, width,
                                                           grid.STRIP_BOTTOM - grid.STRIP_TOP)))} for i in range(strip)]


def _native(count: int, page: GraphicsPage) -> list[tuple[str, Rect]]:
    layout = ref.page_layouts(page)[count]
    rows = []
    for x, y, width, photo in layout.tags:
        area, k = Rect(*photo), width / ref.PLATE_W
        left, top = min(area.x, x), min(area.y, y - 99 * k)
        rows.append(("tag", Rect(left, top, max(area.right, x + width) - left, max(area.bottom, y + ref.PLATE_H * k) - top)))
    rows += [("card", Rect(x, y, side * CARD_W / 310, side * CARD_H / 310)) for x, y, side in layout.cards]
    if layout.strip:
        width = ref.PAGE_W / layout.strip
        rows += [("strip", Rect(i * width, 1040.0, width, 245.0)) for i in range(layout.strip)]
    return rows


def _numbers(rect: Rect) -> dict[str, float]:
    return {"x": round(rect.x, 1), "y": round(rect.y, 1), "w": round(rect.width, 1), "h": round(rect.height, 1)}


# --------------------------------------------------------------------------
# O que está na página hoje
# --------------------------------------------------------------------------
def _slot_tree(page: GraphicsPage, slot: SmartSlot) -> str:
    """Nó que guarda a oferta inteira; itens da barra dividem o mesmo grupo."""
    root = page.node(str(slot.metadata.get("root_node_id") or "")) or next(
        (node for key in slot.node_by_role.values() if (node := page.node(str(key)))), None)
    if root is None:
        return ""
    parent = page.node(str(root.parent_id or ""))
    if parent is not None and (parent.metadata.get("reference_strip") or parent.id == slot.metadata.get("multi_parent_id")):
        return parent.id
    return root.id


def _filled(page: GraphicsPage) -> list[SmartSlot]:
    """Ofertas preenchidas na ordem em que o layout as criou: destaque, cartões, barra.

    Essa ordem não muda de um layout para outro; assim o destaque continua sendo o mesmo produto.
    """
    return [slot for slot in page.slots.values() if slot.product_id and (
        slot.metadata.get("original_product_snapshot") or slot.metadata.get("product_snapshot"))]


def _art_ids(page: GraphicsPage) -> list[str]:
    taken: set[str] = set()
    for slot in page.slots.values():
        root = _slot_tree(page, slot)
        if root:
            taken |= {root, *page.descendants(root)}
        taken |= {str(value) for value in slot.node_by_role.values()}
    return [node_id for node_id in page.nodes if node_id not in taken]


def _colors(page: GraphicsPage) -> tuple[str, str]:
    style = ref.CAMPAIGN_STYLE.get(str(page.metadata.get("campaign_id") or "")) or {}
    color = str(page.metadata.get("slot_theme_color") or style.get("color") or "#0B4EA2")
    if _is_learned_page(page) and not page.metadata.get("slot_theme_changed"):
        color = _learned_color(str(page.metadata.get("layout_memory") or "")) or color
    return color, str(style.get("strip_name") or color)


@lru_cache(maxsize=256)
def _learned_color(layout_id: str) -> str:
    """Cor das plaquetas de preço do original: a cor da campanha costuma ser a mesma do fundo."""
    from collections import Counter
    found = _learned(layout_id)
    tally: Counter[str] = Counter()
    for spec in found[1]["slots"] if found else ():
        price = spec["integer"]
        for plate in spec["plates"]:
            fill = str(plate.get("fill") or "")
            x, y, w, h = plate["rect"]
            if len(fill) == 7 and x <= price["cx"] <= x + w and y <= price["cy"] <= y + h:
                red, green, blue = (int(fill[i:i + 2], 16) for i in (1, 3, 5))
                if max(red, green, blue) - min(red, green, blue) > 30 and .30 * red + .59 * green + .11 * blue < 150:
                    tally[fill] += 1
    return tally.most_common(1)[0][0] if tally else ""


def _toggle_item_bars(page: GraphicsPage, *, visible: bool) -> None:
    """Faixa do original feita para um grupo de ofertas: sem elas no lugar, ficaria solta na página."""
    own = _learned(str(page.metadata.get("layout_memory") or ""))
    if own is None:
        return
    names = [(spec["name"]["cx"], spec["name"]["cy"]) for spec in own[1]["slots"]]
    for node in page.nodes.values():
        if node.name != "Arte da campanha" or node.parent_id:
            continue
        rect = node.rect
        held = sum(rect.x <= x <= rect.right and rect.y <= y <= rect.bottom for x, y in names)
        bar = held >= 2 and rect.width * rect.height < .4 * page.width * page.height
        if bar or node.metadata.get("hidden_by_layout"):
            node.visible = visible
            node.metadata["hidden_by_layout"] = not visible


def written_price(page: GraphicsPage, slot: SmartSlot, product: dict[str, Any]) -> tuple[str, str] | None:
    """(campo, valor) do preço digitado em cima do cartão, quando ele não é o do produto."""
    from .operations import _price_parts
    nodes = [page.node(str(slot.node_by_role.get(role) or "")) for role in ("price_reais", "price_cents")]
    digits = tuple(" ".join(str(node.text or "").split()) if node is not None else "" for node in nodes)
    main, _promo = ref.reference_prices(product, str(slot.metadata.get("price_mode") or "auto"))
    if not all(value.strip(",. ").isdigit() for value in digits) or digits == tuple(_price_parts(main)):
        return None
    key = next((k for k in ("app_price", "price") if product.get(k) not in (None, "") and product[k] == main), "price")
    return key, f"{digits[0]}.{digits[1].strip(',. ')}"


def _remembered(page: GraphicsPage, slot: SmartSlot) -> dict[str, Any]:
    """Produto com o que o usuário mudou na página: nome, preço e foto."""
    product = ref.slot_product(slot)

    def text(role: str) -> str:
        node = page.node(str(slot.node_by_role.get(role) or ""))
        return " ".join(str(node.text or "").split()) if node is not None else ""

    shown = str(product.get("display_name") or product.get("name") or product.get("original_name") or "")
    if text("name") and text("name").casefold() != " ".join(shown.split()).casefold():
        product["display_name"] = text("name")
    price = written_price(page, slot, product)
    if price is not None:
        product[price[0]] = price[1]
    typed = {key: value for key, value in (slot.metadata.get(ref.TYPED) or {}).items() if value and text(key) == " ".join(str(value).split())}
    if typed.get("unit"):
        product["unit"] = typed["unit"]
    if (slot.metadata.get(ref.TYPED) or {}).get("price"):
        typed["price"] = list(slot.metadata[ref.TYPED]["price"])
    image = page.node(str(slot.node_by_role.get("image") or ""))
    photo = None
    if image is not None and ref.has_photo(image):
        expected = str(image.metadata.get("product_image_origin") or "")
        current = str(image.metadata.get("bound_image_source") or "")
        edited = bool(image.metadata.get("manual_image_override") or image.metadata.get("manual_crop")
                      or image.style.get("flip_x") or image.style.get("flip_y"))
        if edited or (expected and expected != f"{current}|{image.asset_id}"):
            photo = {"asset_id": image.asset_id, "style": copy.deepcopy(image.style), "opacity": image.opacity,
                     "metadata": {key: copy.deepcopy(image.metadata[key]) for key in _IMAGE_KEYS if key in image.metadata}}
    return {"product": product, "photo": photo, "price_mode": slot.metadata.get("price_mode"), "locked": slot.locked, "typed": typed}


def _with_hand(page: GraphicsPage, slot: SmartSlot, *, colors: bool = True) -> dict[str, Any]:
    """Para a oferta que continua no encarte: leva também a cor, o efeito e o que mais foi escolhido na mão. (Na TV, não.)"""
    return {**_remembered(page, slot), "hand": hand_changes.changes(page, slot, colors=colors)}


def _restore(session, slot: SmartSlot, kept: dict[str, Any]) -> None:
    from .photo_clearance import place_product_photo
    page = session.page
    if kept["price_mode"]:
        slot.metadata["price_mode"] = kept["price_mode"]
    ref.bind_reference_product(session, slot.id, kept["product"], typed=kept.get("typed") if "hand" in kept else None)
    photo = kept["photo"]
    image = page.node(str(slot.node_by_role.get("image") or ""))
    if photo and image is not None:
        image.asset_id = photo["asset_id"]
        image.opacity = photo["opacity"]
        for key in _IMAGE_KEYS:
            image.metadata.pop(key, None)
        image.metadata.update(photo["metadata"])
        image.style = {**photo["style"], "fit": "contain", "zoom": 1.0, "focus_x": .5, "focus_y": .5}
        image.visible, image.metadata["placeholder"] = True, False
        place_product_photo(session.document, page, slot, force=True)
    if "hand" in kept:
        hand_changes.wear(page, slot, kept["hand"])
    slot.locked = kept["locked"]


# --------------------------------------------------------------------------
# Troca
# --------------------------------------------------------------------------
def _build(session, layout_id: str, count: int) -> list[SmartSlot]:
    page = session.page
    color, strip_name = _colors(page)
    campaign = str(page.metadata.get("campaign_id") or "")
    if layout_id.startswith("sr:"):
        return ref.build_reference_slots(session, int(layout_id.removeprefix("sr:")), campaign)
    if layout_id.startswith("grid:"):
        from .grid_flyers import build_grid_slots
        return build_grid_slots(session, count, campaign)
    if layout_id.startswith("pptx:"):
        layout = _learned(layout_id)[1]
        return [memory.create_learned_slot(session, spec, color, photo_area=memory.spec_photo_area(
            spec, [other for other in layout["slots"] if other is not spec], layout["texts"])) for spec in layout["slots"][:count]]
    slots, strip = [], 0
    cells = plan_cells(page, layout_id)
    # Destaques lado a lado usam plaquetas do mesmo tamanho.
    plate = min((min(ref.PLATE_W, c["rect"].width * .58, c["rect"].height * .62) for c in cells if c["kind"] == "tag"), default=0.0)
    for index, item in enumerate(cells):
        rect = item["rect"]
        if item["kind"] == "tag":
            width, height = plate, ref.PLATE_H * plate / ref.PLATE_W
            photo = Rect(rect.x, rect.y, rect.width, rect.height - height * .25)
            slots.append(ref.create_tag(session, rect.right - width, rect.bottom - height, width, color, photo,
                                        image_z=10 + index))
        elif item["kind"] == "card":
            slots.append(ref.create_card(session, rect.x, rect.y, item["side"], color))
        else:
            strip += 1
    if strip:
        slots += ref.create_strip(session, strip, color, strip_name)
    if _is_learned_page(page):
        # Alguns fundos têm texturas por cima; os cartões ficam acima delas.
        from .layout_library import _top_layer
        trees = {_slot_tree(page, slot) for slot in slots}
        mine = {node_id for tree in trees for node_id in (tree, *page.descendants(tree))}
        levels = [page.nodes[node_id].z_index for node_id in mine]
        lift = max(0, _top_layer(page) + 1 - min(levels, default=0))
        for node_id in mine:
            page.nodes[node_id].z_index += lift
    return slots


def _rebuild(session, page_id: str, kept: list[dict[str, Any]], layout_id: str) -> GraphicsPage:
    """Refaz só as ofertas da página, na ordem recebida; a arte não é tocada."""
    document = session.document
    active, document.active_page_id = document.active_page_id, page_id
    page = session.page
    for tree in {_slot_tree(page, slot) for slot in page.slots.values()} - {""}:
        page.remove_node(tree, recursive=True)
    page.slots.clear()
    if kept:
        _toggle_item_bars(page, visible=layout_id.startswith("pptx:"))
        slots = _build(session, layout_id, len(kept))
        for slot, item in zip(slots, kept, strict=True):
            _restore(session, slot, item)
        page.metadata["reference_layout"] = {"count": len(slots), "source": "troca", "layout": layout_id}
    else:
        page.metadata.pop("reference_layout", None)
    from .flyer_colors import chosen, paint_slots
    if chosen(page, "slots"):
        paint_slots(page)
    document.active_page_id = active
    return page


def swap_page_layout(session, layout_id: str, *, page_id: str = "") -> dict[str, Any]:
    """Uma única ação desfazível; nenhum produto entra nem sai da página."""
    document = session.document
    target = next((item for item in document.pages if item.id == page_id), session.page)
    filled = _filled(target)
    if not filled:
        raise ValueError("Coloque produtos na página antes de trocar o layout.")
    if not any(row["id"] == layout_id for row in layout_options(target)["layouts"]):
        raise ValueError("Este layout não serve para a quantidade de produtos da página.")
    with session.transaction("Trocar layout da página"):
        document.active_page_id = target.id
        page = _rebuild(session, target.id, [_with_hand(target, slot) for slot in filled], layout_id)
        session.clear_selection()
    return {"kept": len(filled), "page_id": page.id}


# --------------------------------------------------------------------------
# Produto de uma página para outra: as duas se ajustam
# --------------------------------------------------------------------------
def adapted_layout(page: GraphicsPage, count: int) -> str:
    """Layout para a nova quantidade, o mais parecido possível com o que a página já usa."""
    rows = layout_options(page, count)["layouts"] if count <= MAX_PRODUCTS else []
    if not rows:
        return ""
    current = str((page.metadata.get("reference_layout") or {}).get("layout") or "")
    if not current.startswith("kit:"):
        # Padrão SR, Grade e originais da campanha continuam na própria família.
        own = [row for row in rows if not row["id"].startswith("kit:")]
        return min(own, key=lambda row: row.get("spare", 0))["id"] if own else rows[0]["id"]
    try:
        old = _parse(current)
    except ValueError:
        return rows[0]["id"]

    def likeness(row: dict[str, Any]) -> float:
        if not row["id"].startswith("kit:"):
            return .5
        new = _parse(row["id"])
        return (3 * (new.heroes == old.heroes) + 1.5 * (new.place == old.place) + 2 * (bool(new.strip) == bool(old.strip))
                - .4 * abs(new.strip - old.strip) - .2 * abs(sum(new.rows) - sum(old.rows))
                - .3 * abs(len(new.rows) - len(old.rows)))

    return max(rows, key=likeness)["id"]


def _is_automatic(page: GraphicsPage) -> bool:
    """Página montada por layout; a feita slot a slot pelo usuário não é rearrumada."""
    return bool(page.metadata.get("reference_layout") or page.metadata.get("auto_promotion"))


def _where(document, product_id: str, near: GraphicsPage) -> tuple[GraphicsPage, SmartSlot] | None:
    """Em que página do mesmo encarte o produto está."""
    group = str(near.metadata.get("assembly_id") or "")
    for page in document.pages:
        if page is near or group and str(page.metadata.get("assembly_id") or "") != group:
            continue
        for slot in _filled(page):
            if slot.product_id == product_id:
                return page, slot
    return None


def _take_out(session, page: GraphicsPage, slot: SmartSlot) -> bool:
    """Tira a oferta e fecha o espaço dela. Devolve True se a página ficou vazia e saiu do encarte."""
    document = session.document
    if not _is_automatic(page) or not ref.is_reference_slot(slot):
        if ref.is_reference_slot(slot):
            ref.release_reference_slot(session, page, slot)
        else:
            tree = _slot_tree(page, slot)
            if tree:
                page.remove_node(tree, recursive=True)
            page.slots.pop(slot.id, None)
        return False
    rest = [_with_hand(page, item) for item in _filled(page) if item.id != slot.id]
    if not rest and len(document.pages) > 1:
        document.pages.remove(page)
        if document.active_page_id == page.id:
            document.active_page_id = document.pages[0].id
        return True
    _rebuild(session, page.id, rest, adapted_layout(page, len(rest)) if rest else "")
    return False


def send_to_page(session, *, page_id: str, product_id: str = "", slot_id: str = "") -> dict[str, Any]:
    """Leva o produto para a página e ajusta o layout dela; a página de onde ele saiu também se ajusta."""
    document = session.document
    target = document.page(page_id) or session.page
    origin = None
    if slot_id:
        origin = next(((page, page.slots[slot_id]) for page in document.pages if slot_id in page.slots), None)
        if origin is None or not origin[1].product_id:
            raise ValueError("Escolha uma oferta com produto.")
        product_id = origin[1].product_id
    if origin is not None and origin[0] is target or any(s.product_id == product_id for s in target.slots.values()):
        raise ValueError("Este produto já está nesta página.")
    origin = origin or _where(document, product_id, target)
    if origin is not None and origin[1].locked:
        raise ValueError("A oferta está bloqueada na outra página.")
    if origin is not None:
        item = _with_hand(*origin)
    else:
        product = next((p for p in document.metadata.get("products") or [] if isinstance(p, dict)
                        and str(p.get("id") or p.get("product_id") or "") == product_id), None)
        if product is None:
            raise ValueError("Produto não encontrado.")
        item = {"product": copy.deepcopy(product), "photo": None, "price_mode": None, "locked": False}
    empty = next((slot for slot in target.slots.values() if not slot.product_id and ref.is_reference_slot(slot)
                  and not slot.locked), None)
    filled = _filled(target)
    automatic = _is_automatic(target) or not target.slots
    layout = "" if empty is not None or not automatic else adapted_layout(target, len(filled) + 1)
    if empty is None and automatic and not layout:
        raise ValueError(f"Esta página já tem {len(filled)} produtos, o máximo que cabe com leitura boa. Use outra página.")
    name = str(item["product"].get("display_name") or item["product"].get("name") or item["product"].get("original_name") or "Produto")
    with session.transaction("Levar produto para a página"):
        removed = ""
        source_name = origin[0].name if origin else ""
        if origin is not None and _take_out(session, *origin):
            removed = source_name
        document.active_page_id = target.id
        if empty is not None:
            _restore(session, empty, item)
        elif automatic:
            _rebuild(session, target.id, [*(_with_hand(target, slot) for slot in filled), item], layout)
        else:
            from .layout_library import add_library_slot
            _restore(session, add_library_slot(session, "sr:card")[0], item)
        session.clear_selection()
        slot = next(s for s in session.page.slots.values() if s.product_id == product_id)
    return {"page_id": target.id, "slot_id": slot.id, "name": name, "count": len(_filled(session.page)),
            "from": source_name, "removed_page": removed, "node_id": str(slot.node_by_role.get("image") or "")}


def remove_from_page(session, slot_id: str) -> dict[str, Any]:
    """Tira a oferta da página e ajusta o layout; o produto volta para "Fora do encarte"."""
    document = session.document
    found = next(((page, page.slots[slot_id]) for page in document.pages if slot_id in page.slots), None)
    if found is None:
        raise ValueError("Oferta não encontrada.")
    page, slot = found
    if slot.locked:
        raise ValueError("Esta oferta está bloqueada.")
    product = slot.metadata.get("product_snapshot") or {}
    name = str(product.get("display_name") or product.get("name") or "O produto")
    with session.transaction("Tirar produto da página"):
        gone = _take_out(session, page, slot)
        session.clear_selection()
    return {"name": name, "removed_page": page.name if gone else "", "count": 0 if gone else len(_filled(page))}
