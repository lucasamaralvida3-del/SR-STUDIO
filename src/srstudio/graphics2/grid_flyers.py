from __future__ import annotations

"""Modelo Grade: cartões retos, um destaque grande e a faixa de três produtos.

Segue os encartes de referência enviados em 15/12/2026. As medidas abaixo estão
na escala deles (1280x1600) e são convertidas para a página de 1080x1350.

A plaqueta acompanha a largura do preço e a foto usa o maior espaço livre ao
lado ou acima dela, para o preço não cobrir o produto.
"""

from typing import Any

from .flyer_figures import shows_figure
from .layout_memory import _fit, _place, _width
from .model import BindingRole, GraphicsNode, GraphicsPage, NodeKind, Rect, SmartSlot, Transform
from .product_categories import page_name
from .promo_plate import hide_second_price, show_second_price
from .reference_flyers import (
    CAMPAIGN_STYLE, CAP, FONT, PAGE_H, PAGE_W, STYLE_KEY, _abs, _create_slot, _is_price, _rect_node, apply_reference_art,
    bind_reference_product, city_key, reference_prices, sheet_validity,
)
from .short_names import fit_legible

U = PAGE_W / 1280.0
SMALL_FONT = "SR Barlow"
WHITE = "#FFFFFF"
MODELS = {"grade": "Grade · cartões", "original": "Original do Canva"}
PAGE_LIMIT = 8
MAX_HIGHLIGHTS, MIN_PRODUCTS_FOR_HIGHLIGHT, MIN_DISCOUNT = 3, 12, .20

LEFT, RIGHT, TOP, BOTTOM = 33.0, 1247.0, 632.0, 1514.0
GAP_X, GAP_Y, BORDER = 19.0, 20.0, 6.0
STRIP_NAME, STRIP_TOP, STRIP_BAND, STRIP_BOTTOM = 1158.0, 1140.0, 1456.0, 1520.0
CARDS_BOTTOM = 1108.0  # fim dos cartões quando há faixa


def default_model(campaign_id: str, remembered: str = "") -> str:
    if remembered in MODELS:
        return remembered
    return "grade" if campaign_id in ("terca-verde", "terca-verde-ano-novo") else "original"


# --------------------------------------------------------------------------
# Distribuição
# --------------------------------------------------------------------------
def grid_page_sizes(total: int) -> list[int]:
    """Páginas de até 8; a última nunca fica com 1 a 3 produtos soltos."""
    if total <= PAGE_LIMIT:
        return [total] if total else []
    pages, rest = divmod(total, PAGE_LIMIT)
    if rest == 0:
        return [PAGE_LIMIT] * pages
    if rest >= 4:
        return [PAGE_LIMIT] * pages + [rest]
    joined = PAGE_LIMIT + rest
    return [PAGE_LIMIT] * (pages - 1) + [joined - joined // 2, joined // 2]


def _number(value: object) -> float:
    from .operations import _price_parts
    whole, cents = _price_parts(value)
    try:
        return float(f"{whole.replace('.', '')}{(cents or ',00').replace(',', '.')}")
    except ValueError:
        return 0.0


def discount(product: dict[str, Any]) -> float:
    if not _is_price(product.get("retail_price")):
        return 0.0
    now, before = _number(reference_prices(product)[0]), _number(product["retail_price"])
    return 1.0 - now / before if 0 < now < before else 0.0


def suggest_highlights(products: list[dict[str, Any]]) -> list[str]:
    """Maiores descontos e o preço abaixo de R$ 1; só com foto, que ocupa a página."""
    if len(products) < MIN_PRODUCTS_FOR_HIGHLIGHT:
        return []
    ready = [p for p in products if (p.get("image_path") or p.get("image")) and discount(p) >= MIN_DISCOUNT]
    ready.sort(key=lambda p: (not _number(reference_prices(p)[0]) < 1.0, -discount(p)))
    chosen = {str(p.get("id") or p.get("product_id")) for p in ready[:MAX_HIGHLIGHTS]}
    return [code for p in products if (code := str(p.get("id") or p.get("product_id"))) in chosen]


def plan_grid_pages(ordinary: list[str], featured: list[str] = (), *, cover: str = "", more: bool = False) -> list[dict[str, Any]]:
    """``cover`` e ``more`` existem para os planejadores terem a mesma chamada: até 8 cartões cabem em qualquer capa."""
    pages, offset = [], 0
    for size in grid_page_sizes(len(ordinary)):
        pages.append({"count": size, "product_ids": list(ordinary[offset:offset + size]), "featured": False})
        offset += size
    return pages + [{"count": 1, "product_ids": [code], "featured": True} for code in featured]


# --------------------------------------------------------------------------
# Geometria
# --------------------------------------------------------------------------
def free_right(page: GraphicsPage) -> float:
    """Até onde vão os cartões: antes do personagem que estiver à direita."""
    from .flyer_figures import page_figure
    zones = [zone for zone in page_figure(page) if zone.bottom > TOP * U + 80]
    return min([RIGHT, *(zone.x / U - 4 for zone in zones if zone.x > PAGE_W / 2)])


def _cells(count: int, right: float = RIGHT) -> tuple[list[tuple[Rect, str]], int]:
    """(cartões com seu tamanho, quantidade na faixa inferior)."""
    strip = 3 if count >= 7 else 0
    cards = count - strip
    bottom = CARDS_BOTTOM if strip else BOTTOM

    def columns(number: int) -> list[tuple[float, float]]:
        width = (right - LEFT - GAP_X * (number - 1)) / number
        return [(LEFT + i * (width + GAP_X), width) for i in range(number)]

    def rows(number: int) -> list[tuple[float, float]]:
        height = (bottom - TOP - GAP_Y * (number - 1)) / number
        return [(TOP + i * (height + GAP_Y), height) for i in range(number)]

    if cards == 5:
        (big_x, big_w), *others = columns(3)
        cells = [(Rect(big_x, TOP, big_w, bottom - TOP), "big")]
        cells += [(Rect(x, y, w, h), "small") for y, h in rows(2) for x, w in others]
    elif cards == 3:
        (big_x, big_w), (x, w) = columns(2)
        cells = [(Rect(big_x, TOP, big_w, bottom - TOP), "big")]
        cells += [(Rect(x, y, w, h), "small") for y, h in rows(2)]
    else:
        across, down = {2: (2, 1), 4: (2, 2), 6: (3, 2)}[cards]
        size = "big" if cards == 2 else "small"
        cells = [(Rect(x, y, w, h), size) for y, h in rows(down) for x, w in columns(across)]
    return cells, strip


def _corner_cells(count: int, zones: list[Rect]) -> list[tuple[Rect, str]]:
    """Personagem no canto de baixo: fileira de cima inteira e o resto na coluna livre ao lado dele."""
    right = min(zone.x for zone in zones) / U - 8
    top = min(zone.y for zone in zones) / U - 8
    above, across, down = {2: (1, 1, 1), 3: (2, 1, 1), 4: (3, 1, 1), 5: (3, 2, 1), 6: (2, 2, 2), 7: (3, 2, 2), 8: (4, 2, 2),
                           9: (3, 2, 3)}[count]
    size = "big" if down == 1 else "small"
    if count == 2:  # um cartão alto à esquerda e outro em cima do personagem
        return [(Rect(LEFT, TOP, right - LEFT, BOTTOM - TOP), "big"), (Rect(right + GAP_X, TOP, RIGHT - right - GAP_X, top - TOP), "small")]
    width = (RIGHT - LEFT - GAP_X * (above - 1)) / above
    upper = [(Rect(LEFT + i * (width + GAP_X), TOP, width, top - TOP), "small") for i in range(above)]
    start = top + GAP_Y
    wide = (right - LEFT - GAP_X * (across - 1)) / across
    tall = (BOTTOM - start - GAP_Y * (down - 1)) / down
    return upper + [(Rect(LEFT + x * (wide + GAP_X), start + y * (tall + GAP_Y), wide, tall), size) for y in range(down) for x in range(across)]


def page_cells(page: GraphicsPage, count: int) -> tuple[list[tuple[Rect, str]], int]:
    from .flyer_figures import figure_place, page_figure
    if figure_place(page) == "corner" and 2 <= count <= 9:
        return _corner_cells(count, page_figure(page)), 0
    return _cells(count, free_right(page))


def _px(rect: Rect) -> Rect:
    return Rect(rect.x * U, rect.y * U, rect.width * U, rect.height * U)


def create_grid_card(session, cell: Rect, size: str, color: str, *, plate_height: float = 0.0, header: float = 0.0) -> SmartSlot:
    plate_height = plate_height or (121.0 if size == "big" else 92.0)
    header = header or (84.0 if size == "big" else 50.0)
    root = _px(Rect(cell.x, cell.y, cell.width + 6, cell.height + 12))

    def decorate(root_id: str) -> list[str]:
        page, blank = session.page, Rect(root.x, root.y, 10, 10)
        return [
            _rect_node(page, root_id, "Moldura", _px(cell), color, 18 * U, -60, grid_part="frame").id,
            _rect_node(page, root_id, "Fundo branco", blank, WHITE, 0, -50, grid_part="body").id,
            _rect_node(page, root_id, "Sombra", blank, "#000000", 0, 39, grid_part="shadow").id,
            _rect_node(page, root_id, "Plaqueta de preço", blank, color, 0, 40, grid_part="plate").id,
        ]

    return _create_slot(session, "grid-card", root, root, color, decorate=decorate, image_z=10, name_color=WHITE,
                        geometry={"root": [root.x, root.y, root.width, root.height], "plate_height": plate_height,
                                  "header": header, "cell": [cell.width, cell.height]})


def single_area(page: GraphicsPage) -> Rect:
    right = free_right(page)
    return Rect(90, 660, 1150, 790) if right == RIGHT else Rect(LEFT, 660, right - LEFT, 790)


def create_grid_single(session, color: str) -> SmartSlot:
    root = _px(single_area(session.page))

    def decorate(root_id: str) -> list[str]:
        page, blank = session.page, Rect(root.x, root.y, 10, 10)
        return [
            _rect_node(page, root_id, "Etiqueta do nome", blank, WHITE, 0, 30, grid_part="label").id,
            _rect_node(page, root_id, "Sombra", blank, "#000000", 0, 39, grid_part="shadow").id,
            _rect_node(page, root_id, "Plaqueta de preço", blank, color, 0, 40, grid_part="plate").id,
        ]

    return _create_slot(session, "grid-single", root, root, color, decorate=decorate, image_z=10, name_color=color,
                        geometry={"root": [root.x, root.y, root.width, root.height], "plate_height": 190.0})


def create_grid_strip(session, count: int, color: str, name_color: str) -> list[SmartSlot]:
    page = session.page
    area = _px(Rect(LEFT, STRIP_TOP, RIGHT - LEFT, STRIP_BOTTOM - STRIP_TOP))
    group = GraphicsNode(kind=NodeKind.GROUP, name=f"Faixa · {count} produtos",
                         transform=Transform(x=area.x, y=area.y, width=area.width, height=area.height),
                         metadata={"reference_flyer": True, "reference_strip": count})
    page.add_node(group)
    band = _px(Rect(LEFT, STRIP_BAND, RIGHT - LEFT, STRIP_BOTTOM - STRIP_BAND))
    _rect_node(page, group.id, "Faixa de preços", band, color, 10 * U, 35)
    width = (RIGHT - LEFT) / count
    slots = []
    for index in range(count):
        if index:
            _rect_node(page, group.id, f"Divisória {index}",
                       _px(Rect(LEFT + index * width - .8, STRIP_TOP, 1.6, STRIP_BAND - STRIP_TOP)), color, 0, 8)
        root = _px(Rect(LEFT + index * width + 4, STRIP_TOP, width - 8, STRIP_BOTTOM - STRIP_TOP))
        slots.append(_create_slot(session, "grid-strip", root, root, color, decorate=lambda _root: [], image_z=20,
                                  name_color=name_color, parent_id=group.id,
                                  geometry={"root": [root.x, root.y, root.width, root.height], "plate_height": 64.0}))
    return slots


def _parts(page: GraphicsPage, slot: SmartSlot) -> dict[str, GraphicsNode]:
    nodes = (page.node(str(i)) for i in slot.metadata.get("decorative_nodes") or [])
    return {str(n.metadata["grid_part"]): n for n in nodes if n is not None and n.metadata.get("grid_part")}


def _box(node: GraphicsNode | None, rect: Rect, radius: float) -> None:
    if node is None:
        return
    node.transform.x, node.transform.y = rect.x, rect.y
    node.transform.width, node.transform.height = rect.width, rect.height
    node.style["radius_ratio"] = min(.5, radius / max(min(rect.width, rect.height), 1e-6))


def _scale(page: GraphicsPage, slot: SmartSlot) -> tuple[Rect, float, dict[str, Any]] | None:
    root = page.node(str(slot.metadata.get("root_node_id") or ""))
    geometry = dict(slot.metadata.get("reference_geometry") or {})
    if root is None or "root" not in geometry:
        return None
    rect = root.rect.normalized()
    return rect, min(rect.width / geometry["root"][2], rect.height / geometry["root"][3]) * U, geometry


def layout_grid_slot(page: GraphicsPage, slot: SmartSlot) -> None:
    found = _scale(page, slot)
    if found is None:
        return
    root, k, geometry = found
    style = str(slot.metadata[STYLE_KEY])
    color = str(slot.metadata.get("color_hex") or "#000000")
    parts = _parts(page, slot)
    height = geometry["plate_height"] * k

    def role(binding: BindingRole) -> GraphicsNode | None:
        return page.node(str(slot.node_by_role.get(binding.value) or ""))

    nodes = {"currency": role(BindingRole.CURRENCY), "integer": role(BindingRole.PRICE_REAIS),
             "cents": role(BindingRole.PRICE_CENTS), "unit": role(BindingRole.UNIT)}
    texts = {key: str(node.text or "").strip().lstrip("/") if node else "" for key, node in nodes.items()}
    if texts["unit"].upper() in {"UN", "UND", "UNID", "UNIDADE"}:
        texts["unit"] = "CADA"

    # Bloco do preço: R$, reais, e centavos sobre a unidade.
    sizes = {"currency": .33 * height, "integer": .655 * height / CAP, "cents": .345 * height / CAP,
             "unit": .29 * height}
    fonts = {"currency": SMALL_FONT, "integer": FONT, "cents": FONT, "unit": SMALL_FONT}
    widths = {key: _width(texts[key], fonts[key], 0.0) * sizes[key] for key in texts}
    gap = .035 * height
    side = max(widths["cents"], widths["unit"])
    content = widths["currency"] + gap + widths["integer"] + gap * .6 + side

    if style == "grid-strip":
        plate = Rect(root.x, root.bottom - height, root.width, height)
    else:
        wide = max(content + .42 * height, 1.5 * height)
        bottom = root.bottom - (1450 - 1363) * k if style == "grid-single" else root.bottom
        plate = Rect(root.right - wide, bottom - height, wide, height)
        _box(parts.get("plate"), plate, (28 if style == "grid-single" else 18) * k)
        shadow = parts.get("shadow")
        _box(shadow, Rect(plate.x + 1.5 * k, plate.y + 4 * k, plate.width, plate.height), 20 * k)
        if shadow is not None:
            shadow.opacity = .22
    middle = plate.y + plate.height / 2
    top, base = middle - .3275 * height, middle + .3275 * height
    cursor = plate.x + (plate.width - content) / 2
    places = {
        "currency": (cursor + widths["currency"] / 2, middle + .02 * height),
        "integer": (cursor + widths["currency"] + gap + widths["integer"] / 2, middle),
    }
    side_center = cursor + widths["currency"] + gap + widths["integer"] + gap * .6 + side / 2
    places["cents"] = (side_center, top + .345 * height / 2 - .03 * height)
    places["unit"] = (side_center, base - sizes["unit"] * .35)
    for key, node in nodes.items():
        _place(node, [texts[key]], {"font": fonts[key], "color": WHITE}, cx=places[key][0], cy=places[key][1],
               size=sizes[key])

    product = dict(slot.metadata.get("product_snapshot") or {})
    name_node = role(BindingRole.NAME)
    raw = " ".join(str(product.get("display_name") or product.get("name") or product.get("original_name")
                       or (name_node.text if name_node else "") or "NOME DO PRODUTO").upper().split())
    free = {}
    if style == "grid-card":
        cell_w, cell_h = (value * k for value in geometry["cell"])
        big = geometry["header"] > 60
        spec = {"font": FONT, "ls": 0.0, "px": (46 if big else 31) * k, "color": WHITE}
        header = geometry["header"] * k
        lines, size = _fit(raw, spec, cell_w * .90, header * .56, max_lines=1)
        if size < spec["px"] * .80:
            # Nome comprido: aumenta a tarja em vez de apertar a letra.
            header *= 1.6
            lines, size = _fit(raw, {**spec, "px": (40 if big else 28) * k}, cell_w * .90, header * .76, max_lines=2)
        _place(name_node, lines, spec, cx=root.x + cell_w / 2, cy=root.y + header / 2 + 1 * k, size=size, advance=1.12)
        body = Rect(root.x + BORDER * k, root.y + header, cell_w - 2 * BORDER * k, cell_h - header - BORDER * k)
        _box(parts.get("body"), body, 8 * k)
        info_area = (body.x + 8 * k, plate.x - 6 * k, body.bottom - 8 * k)
        free = {"body": [body.x, body.y, body.width, body.height]}
    elif style == "grid-single":
        spec = {"font": FONT, "ls": 0.0, "px": 62 * k, "color": color}
        lines, size = _fit(raw, spec, 360 * k, 190 * k, max_lines=3)
        label_w = max(max(_width(line, FONT, 0.0) for line in lines) * size + 56 * k, plate.width + 20 * k)
        label_h = size * (CAP + 1.16 * (len(lines) - 1)) + 44 * k
        center = min(plate.x + plate.width / 2, root.right + 24 * k - label_w / 2)
        label = Rect(center - label_w / 2, plate.y - label_h, label_w, label_h + 40 * k)
        _box(parts.get("label"), label, 36 * k)
        _place(name_node, lines, spec, cx=center, cy=plate.y - label_h / 2, size=size, advance=1.16)
        info_area = (plate.x, plate.right, plate.bottom + 74 * k)
    else:
        spec = {"font": FONT, "ls": 0.0, "px": 33 * k, "color": name_node.style.get("color") if name_node else color}
        lines, size = _fit(raw, spec, root.width * .94, 33 * k, max_lines=1)
        if size < spec["px"] * .75:
            lines, size = fit_legible(raw, lambda text: _fit(text, {**spec, "px": 28 * k}, root.width * .94, 58 * k, max_lines=2))
        _place(name_node, lines, spec, cx=root.x + root.width / 2,
               cy=root.y + 31 * k + (12 * k if len(lines) > 1 else 0), size=size, advance=1.12)
        info_area = (root.x + 8 * k, root.right - 8 * k, plate.y - 3 * k)
        free = {"name_bottom": root.y + (74 if len(lines) > 1 else 52) * k}
    slot.metadata["grid_layout"] = {"plate": [plate.x, plate.y, plate.width, plate.height], **free}
    promo = str(slot.metadata.get("reference_promo") or "")
    if not promo:
        hide_second_price(page, slot)
    elif style == "grid-single":
        wide = .50 * plate.width
        x = plate.x - wide * .86 if plate.x - wide * .86 > 6 else plate.right - wide * .1
        show_second_price(page, slot, promo, x=x, y=plate.bottom - .6 * wide, width=wide, z_index=39)
    else:
        wide = 79.0 / 47.2 * height * .72 if style == "grid-strip" else min(.52 * plate.width, 130 * k)
        second = show_second_price(page, slot, promo, x=plate.right - wide - (4 if style == "grid-strip" else 12) * k,
                                   y=plate.y - .57 * wide, width=wide, z_index=34 if style == "grid-strip" else 38)
        if style == "grid-strip":
            info_area = (info_area[0], second.x - 4 * k, info_area[2])
    info = _layout_info(page, slot, info_area, color, k, single_row=style == "grid-strip",
                        centered=style != "grid-card")
    if info is not None and style == "grid-single":
        # Encosta logo abaixo da plaqueta.
        for key in ("pill", "pill_text"):
            node = page.node(str(slot.metadata["reference_extra"][key]))
            node.transform.y -= info.y - (plate.bottom + 8 * k)
    if info is not None:
        slot.metadata["grid_layout"]["info"] = [info.x, info.y, info.width, info.height]


def _layout_info(page: GraphicsPage, slot: SmartSlot, area: tuple[float, float, float], color: str, k: float, *,
                 single_row: bool, centered: bool) -> Rect | None:
    """Clube, promoção e limite por CPF num selo fora do preço e do nome."""
    extra = dict(slot.metadata.get("reference_extra") or {})
    pill, text, unused = (page.node(str(extra.get(key) or "")) for key in ("pill", "pill_text", "info"))
    if unused is not None:
        unused.visible = False
    if pill is None or text is None:
        return None
    promo, limit = str(slot.metadata.get("reference_promo") or ""), str(slot.metadata.get("reference_info") or "")
    rows = [row for row in ("NO CLUBE SR" if promo else "", limit) if row]
    pill.visible = text.visible = bool(rows)
    if not rows:
        text.text = ""
        return None
    left, right, bottom = area
    if single_row:
        rows = [" · ".join(rows)]
    spec = {"font": SMALL_FONT, "ls": 0.0, "color": WHITE}
    em = max(_width(row, SMALL_FONT, 0.0) for row in rows)
    size = min(24 * k, (right - left) / (em + .9))
    width, height = (em + .9) * size, size * (1.35 + 1.05 * (len(rows) - 1))
    x = (left + right - width) / 2 if centered else left
    pill.style["fill"] = color
    pill.z_index, text.z_index = 70, 71
    box = Rect(x, bottom - height, width, height)
    _box(pill, box, 8 * k)
    _place(text, rows, spec, cx=x + width / 2, cy=bottom - height / 2, size=size, advance=1.05)
    return box


def place_grid_image(document, page: GraphicsPage, slot: SmartSlot) -> None:
    """Maior foto possível sem invadir a plaqueta nem o selo de informação."""
    from .photo_clearance import best_photo_rect, photo_silhouette
    found, node = _scale(page, slot), page.node(str(slot.node_by_role.get(BindingRole.IMAGE.value) or ""))
    if found is None or node is None:
        return
    root, k, _geometry = found
    style, state = str(slot.metadata[STYLE_KEY]), dict(slot.metadata.get("grid_layout") or {})
    plate = Rect(*state["plate"])
    second = [_abs(slot.metadata["second_price_rect"], root)] if slot.metadata.get("second_price_rect") else []
    plates = [plate, *second]
    if style == "grid-card":
        body, pad = Rect(*state["body"]), 8 * k
        area = Rect(body.x + pad, body.y + pad, body.width - 2 * pad, body.height - 2 * pad)
        if "info" in state:  # o selo de clube/limite também não cobre o produto
            plates.append(Rect(*state["info"]))
    elif style == "grid-single":
        area = Rect(root.x, root.y, root.width * .80, root.height)
        label = _parts(page, slot).get("label")
        if label is not None:
            plates = [Rect(min(label.rect.x, plate.x), label.rect.y, max(label.rect.width, plate.width),
                           plate.bottom - label.rect.y), *second]
    else:
        top = state["name_bottom"]
        area, plates = Rect(root.x + 6 * k, top, root.width - 12 * k, plate.y - 8 * k - top), []
    silhouette = photo_silhouette(document, node)
    photo = best_photo_rect(silhouette, area, plates) if silhouette else area
    node.transform.x, node.transform.y = photo.x, photo.y
    node.transform.width, node.transform.height = photo.width, photo.height


# --------------------------------------------------------------------------
# Montagem
# --------------------------------------------------------------------------
def build_grid_slots(session, count: int, campaign_id: str) -> list[SmartSlot]:
    style = CAMPAIGN_STYLE[campaign_id]
    if count == 1:
        from .flyer_figures import figure_place
        if figure_place(session.page) == "front":  # a arte já tem o lugar do preço
            from .reference_flyers import build_reference_slots
            return build_reference_slots(session, 1, campaign_id)
        return [create_grid_single(session, style["color"])]
    cells, strip = page_cells(session.page, count)
    slots = [create_grid_card(session, cell, size, style["color"]) for cell, size in cells]
    if strip:
        slots += create_grid_strip(session, strip, style["color"], style["strip_name"])
    return slots


def apply_grid_promotion(session, products: list[dict], *, campaign_id: str, ordinary: list[str],
                         featured: list[str] = (), city: str = "", date: str = "",
                         plan: list[dict[str, Any]] | None = None) -> list[str]:
    """Monta todas as páginas em uma única ação desfazível."""
    by_id = {str(p.get("id") or p.get("product_id")): p for p in products}
    chosen_city = city or str(session.document.metadata.get("reference_city") or "")
    shown_date = str(date or "").strip() or sheet_validity(session.document)
    source_page = session.page
    created: list[str] = []
    with session.transaction("Montar encarte em grade"):
        for index, planned in enumerate(plan or plan_grid_pages(ordinary, featured), 1):
            page = GraphicsPage(width=PAGE_W, height=PAGE_H, name=page_name(index, planned))
            session.document.add_page(page)
            apply_reference_art(session, campaign_id, city=chosen_city, date=shown_date, multi=True,
                                figure=shows_figure(index - 1, planned["count"]))
            for slot, code in zip(build_grid_slots(session, planned["count"], campaign_id), planned["product_ids"],
                                  strict=True):
                if not bind_reference_product(session, slot.id, by_id[code]):
                    raise ValueError(f"Não foi possível preencher o produto {code}.")
            page.metadata["auto_promotion"] = {"campaign_id": campaign_id, "product_ids": planned["product_ids"],
                                               "featured": planned["featured"]}
            page.metadata["reference_layout"] = {"count": planned["count"], "source": "grade"}
            created.append(page.id)
        if not source_page.nodes and len(session.document.pages) > 1:
            session.document.pages.remove(source_page)
        session.document.active_page_id = created[0]
        session.document.metadata["reference_city"] = city_key(chosen_city)
        session.clear_selection()
    return created
