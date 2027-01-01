from __future__ import annotations

"""Memória de layouts: encartes aprendidos dos PPTX originais do SR.

Cada layout guarda o fundo, as peças da arte e a posição exata de foto, nome,
preço, unidade, clube, promoção, data e cidade. O gerador automático escolhe os
layouts pela quantidade de produtos e preenche SmartSlots comuns, editáveis.

Os slots usam o mesmo contrato dos encartes fiéis (``reference_style``), então
trocar produto, modo de preço, redimensionar e bloquear exportação sem preço
continuam passando pelos caminhos já existentes.
"""

import json
import math
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Iterable

from .date_plate import show_date
from .flavors import add_nodes, layout_flavors
from .model import AssetRef, BindingRole, GraphicsNode, GraphicsPage, NodeKind, Rect, SmartSlot, Transform, _id
from .photo_parts import follow_photo, marks
from .price_group import arrange
from .product_categories import page_name
from .short_names import LEGIBLE, fit_legible
from .reference_flyers import (
    ASCENT, CAP, CITIES, DATE_FONT, DESCENT, FONT, PAGE_H, PAGE_W, STYLE_KEY, UPM, _assets_root, bind_reference_product,
    city_key, sheet_validity,
)
from .unit_word import EACH, unit_word

STYLE = "learned"
REVISION = 80
READABLE = 15.0  # px na página de 1080: abaixo disso o nome procura mais espaço
EMPTY_BAND = .15  # altura da página que as vagas ocultas do fim podem deixar vazia
MAX_EMPTY = 3  # vagas que um layout pode deixar ocultas para fechar a conta
_FONT_FILES = {
    FONT: "SRAnton-Regular.ttf", DATE_FONT: "SRData-Regular.ttf",
    "Archivo Black": "ArchivoBlack-Regular.ttf", "Roboto Condensed": "RobotoCondensed-Regular.ttf",
    "SR Barlow": "SRBarlow-Regular.ttf", "SR Lousa": "SRLousa-Regular.ttf", "SR Bloco": "SRBloco-Regular.ttf",
}
_UNIT_WORDS = {"UN": "CADA", "UND": "CADA", "UNID": "CADA", "KG": "QUILO", "LT": "O LITRO", "PCT": "PACOTE"}


def memory_root() -> Path:
    return _assets_root() / "layout_memory"


@lru_cache(maxsize=1)
def _memory() -> dict[str, dict[str, Any]]:
    try:
        raw = json.loads((memory_root() / "memory.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    art = memory_root() / "art"
    available = {path.name for path in art.glob("*.webp")} if art.is_dir() else set()
    result: dict[str, dict[str, Any]] = {}
    for campaign in raw.get("campaigns", []):
        # Layout com arte faltando não entra: sairia incompleto no encarte.
        layouts = [layout for layout in campaign["layouts"] if _art_names(layout) <= available]
        if layouts:
            result[campaign["id"]] = {**campaign, "layouts": layouts}
    return {**_user_styles(), **result}


def user_styles_root() -> Path:
    """Estilos que a pessoa criou a partir da foto de um encarte."""
    from os import getenv
    return Path(getenv("APPDATA") or Path.home() / ".config") / "SRStudio" / "estilos"


def _user_styles() -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    root = user_styles_root()
    files = sorted(root.glob("*/style.json"), key=lambda path: path.stat().st_mtime, reverse=True) if root.is_dir() else []
    for path in files:
        try:
            campaign = json.loads(path.read_text(encoding="utf-8"))
            if campaign["id"] != path.parent.name or not campaign["layouts"] or not campaign["label"] or not campaign["color"]:
                continue
            if not all((path.parent / name).is_file() for layout in campaign["layouts"] for name in _art_names(layout)):
                continue
        except (OSError, ValueError, KeyError, TypeError):
            continue  # um estilo estragado não derruba as campanhas do programa
        result[campaign["id"]] = campaign
    return result


def refresh_memory() -> None:
    """Depois de criar ou apagar um estilo, todas as listas são lidas de novo."""
    from . import layout_library, layout_swap
    for cached in (_memory, learned_preview, layout_library.layout_catalog, layout_swap._learned_color):
        cached.cache_clear()


def _art_path(name: str) -> Path:
    path = memory_root() / "art" / name
    own = user_styles_root() / Path(name).stem / name
    return own if not path.is_file() and own.is_file() else path


def _art_names(layout: dict[str, Any]) -> set[str]:
    names = {layout["background"], *(item["art"] for item in layout["overlays"])}
    names.update(plate["art"] for slot in layout["slots"] for plate in slot["plates"] if "art" in plate)
    return names


def learned_campaigns() -> dict[str, dict[str, Any]]:
    return {key: {"label": value["label"], "color": value["color"]} for key, value in _memory().items()}


def own_style_ids() -> set[str]:
    return {key for key, value in _memory().items() if value.get("user_style")}


def is_learned_campaign(campaign_id: str) -> bool:
    return str(campaign_id or "") in _memory()


@lru_cache(maxsize=512)
def learned_preview(campaign_id: str, layout_id: str = "") -> str:
    layouts = _memory()[campaign_id]["layouts"]
    layout = next((item for item in layouts if item["id"] == layout_id), layouts[0])
    if _memory()[campaign_id].get("user_style"):
        path = user_styles_root() / campaign_id / "thumb.webp"
        return path.resolve().as_uri() if path.is_file() else ""
    path = memory_root() / "thumbs" / f"{layout['id']}.webp"
    return path.resolve().as_uri() if path.is_file() else ""


# --------------------------------------------------------------------------
# Escolha automática dos layouts
# --------------------------------------------------------------------------
def plan_learned_pages(campaign_id: str, ordinary: list[str], featured: list[str] = (), *,
                       turn: dict[int, int] | None = None, opening: bool = True) -> list[dict[str, Any]]:
    """Distribui os produtos nos layouts originais, sem sobrar nem repetir.

    Campanha com personagem abre sempre pela página dele (``opening``); página de
    um único produto não conta. As outras páginas vêm depois.

    Destaques ganham página exclusiva. Os demais usam o menor número de páginas,
    preferindo layouts completos; só fica vaga oculta quando não há encaixe.
    """
    layouts = _memory()[campaign_id]["layouts"]
    by_count: dict[int, list[dict[str, Any]]] = {}
    for layout in layouts:
        by_count.setdefault(int(layout["count"]), []).append(layout)
    smallest = min(by_count)
    weight = {count: min(float(item.get("weight") or 0) for item in rows) for count, rows in by_count.items()}
    if smallest > 1 and featured:  # campanha sem página individual: destaques abrem o encarte
        ordinary, featured = [*featured, *ordinary], []
    total = len(ordinary)

    def page_cost(capacity: int, used: int) -> float:
        base = 1.0 + weight[capacity] + (0.6 if capacity == 1 else 0.3 if capacity == 2 else 0.0)
        if total > 5:  # com produtos de sobra, nenhuma página sai com meia dúzia de espaços vazios
            base += 0.3 * max(0, 5 - used)
        return base + 0.4 * (capacity - used)

    best: list[tuple[float, list[tuple[int, int]]]] = [(0.0, [])]
    for amount in range(1, total + 1):
        options = []
        for capacity in by_count:
            for used in range(max(1, capacity - MAX_EMPTY), capacity + 1):
                if used <= amount and (used == capacity or used * 2 > capacity):
                    cost, pages = best[amount - used]
                    options.append((cost + page_cost(capacity, used), [*pages, (capacity, used)]))
        if not options:  # menos produtos do que o menor layout comporta
            options.append((best[0][0] + page_cost(smallest, amount) if amount <= smallest else math.inf,
                            [(smallest, min(amount, smallest))]))
        best.append(min(options, key=lambda item: item[0]))
    chosen = best[total][1] if total else []

    # ``turn`` compartilhado faz os grupos seguintes usarem os outros layouts; a posição 0 marca a capa já usada.
    turn = {} if turn is None else turn
    for capacity in (0, *by_count):
        turn.setdefault(capacity, 0)
    cover: tuple[dict[str, Any], int] | None = None
    if opening and not turn[0] and total > 1:
        from .flyer_figures import has_title, opens_flyer
        options = []
        for index, layout in enumerate(layout for layout in layouts if opens_flyer(layout)):
            capacity = int(layout["count"])
            for used in range(max(2, min(capacity, total) - MAX_EMPTY), min(capacity, total) + 1):
                # Capa sem o título da campanha só quando a outra custaria mais de uma página.
                extra = .1 * index + (0.0 if has_title(layout["id"]) else 1.5)
                options.append((page_cost(capacity, used) + best[total - used][0] + extra, -used, index, layout))
        if options:
            _cost, used, _index, layout = min(options, key=lambda item: item[:3])
            cover, chosen, turn[0] = (layout, -used), best[total + used][1], 1
            turn[cover[0]["count"]] = by_count[cover[0]["count"]].index(layout) + 1

    def take(capacity: int) -> dict[str, Any]:
        options = by_count[capacity]
        layout = options[turn[capacity] % len(options)]
        turn[capacity] += 1
        return layout

    order = {layout["id"]: index for index, layout in enumerate(layouts)}
    picked = sorted(((take(capacity), used) for capacity, used in chosen), key=lambda item: order[item[0]["id"]])
    pages: list[dict[str, Any]] = []
    offset = 0
    if cover:
        offset = cover[1]
        pages.append({"layout": cover[0]["id"], "count": offset, "product_ids": list(ordinary[:offset]), "featured": False})
    for code in featured:
        layout = take(smallest)
        pages.append({"layout": layout["id"], "count": 1, "product_ids": [code], "featured": True})
    for layout, used in picked:
        pages.append({"layout": layout["id"], "count": used, "product_ids": list(ordinary[offset:offset + used]),
                      "featured": False})
        offset += used
    for page in pages:
        page["preview"] = learned_preview(campaign_id, page["layout"])
    return pages


# --------------------------------------------------------------------------
# Texto
# --------------------------------------------------------------------------
@lru_cache(maxsize=8)
def _font(family: str):
    from PIL import ImageFont
    return ImageFont.truetype(str(_assets_root() / "fonts" / _FONT_FILES.get(family, _FONT_FILES[FONT])), 1000)


@lru_cache(maxsize=8)
def _metrics(family: str) -> tuple[float, float, float]:
    """(ascendente, descendente, altura das maiúsculas) em em."""
    if family == FONT:
        return ASCENT / UPM, DESCENT / UPM, CAP
    ascent, descent = _font(family).getmetrics()
    top = _font(family).getbbox("H", anchor="ls")[1]
    return ascent / 1000.0, descent / 1000.0, -top / 1000.0


@lru_cache(maxsize=8192)
def _width(text: str, family: str, spacing: float) -> float:
    if not text:
        return 0.0
    font = _font(family)
    return sum(font.getlength(char) for char in text) / 1000.0 + spacing * (len(text) - 1)


def _place(node: GraphicsNode | None, lines: list[str], spec: dict[str, Any], *, cx: float, cy: float, size: float,
           advance: float = 1.06) -> None:
    """Centraliza o bloco pelo contorno das letras, com a fonte exata em px."""
    if node is None:
        return
    family, spacing = str(spec.get("font") or FONT), float(spec.get("ls") or 0.0)
    ascent, descent, cap = _metrics(family)
    size = max(3.0, float(size))
    step = advance * size
    ink = cap * size + step * (len(lines) - 1)
    first = cy - ink / 2.0 + cap * size
    half = max(_width(line, family, spacing) for line in lines) * size / 2.0 + size * 0.25
    node.text = "\n".join(lines)
    box = node.transform
    box.x, box.width = cx - half + spacing * size / 2.0, half * 2.0
    box.y, box.height = first - ascent * size, (ascent + descent) * size + step * (len(lines) - 1)
    box.rotation = float(spec.get("rot") or 0.0)
    if box.rotation:
        # O nó gira pelo centro da caixa; recoloca o centro das letras no alvo.
        angle = math.radians(box.rotation)
        mx, my = box.x + box.width / 2.0, box.y + box.height / 2.0
        dx, dy = cx - mx, cy - my
        box.x += cx - (mx + dx * math.cos(angle) - dy * math.sin(angle))
        box.y += cy - (my + dx * math.sin(angle) + dy * math.cos(angle))
    node.style.update({
        "font_family": family, "font_size": size, "font_size_unit": "px",
        "font_weight": 400, "letter_spacing": spacing * size,
        "align": "center", "v_align": "center", "nowrap": True, "fit_inside_box": False,
        "italic": bool(spec.get("italic")), "color": str(spec.get("color") or "#000000"),
    })
    if len(lines) > 1:
        node.style["line_spacing_px"] = step
    else:
        node.style.pop("line_spacing_px", None)
    node.metadata["reference_font_ratio"] = size / max(box.height, 1e-6)


def _split(text: str, count: int, family: str, spacing: float) -> list[str]:
    words = text.split()
    if count <= 1 or len(words) <= 1:
        return [" ".join(words)]
    if count == 2:
        options = [[" ".join(words[:i]), " ".join(words[i:])] for i in range(1, len(words))]
    else:
        options = [[" ".join(words[:i]), " ".join(words[i:j]), " ".join(words[j:])]
                   for i in range(1, len(words) - 1) for j in range(i + 1, len(words))]
        if not options:
            return _split(text, 2, family, spacing)
    return min(options, key=lambda lines: max(_width(line, family, spacing) for line in lines))


def _fit(text: str, spec: dict[str, Any], width: float, height: float, *, growth: float = 1.0,
         max_lines: int = 3) -> tuple[list[str], float]:
    """Maior letra possível em 1 a 3 linhas dentro da área original."""
    family, spacing = str(spec.get("font") or FONT), float(spec.get("ls") or 0.0)
    cap = _metrics(family)[2]
    limit = float(spec["px"]) * growth
    clean = " ".join(str(text or "").split()) or " "
    best: tuple[list[str], float] = ([clean], 0.0)
    for count in range(1, max_lines + 1):
        lines = _split(clean, count, family, spacing)
        if len(lines) != count:
            break
        size = min(limit, width / max(max(_width(line, family, spacing) for line in lines), 1e-6),
                   height / (cap + 1.08 * (count - 1)))
        if size > best[1] * 1.05:
            best = (lines, size)
    return best


# --------------------------------------------------------------------------
# Construção da página
# --------------------------------------------------------------------------
def _asset(document, name: str) -> str:
    path = str(_art_path(name).resolve())
    for existing in document.assets.values():
        if existing.metadata.get("layout_memory_art") == name:
            return existing.id
    from hashlib import sha256
    asset = AssetRef(kind="image", source=path, mime="image/webp", sha256=sha256(Path(path).read_bytes()).hexdigest(),
                     metadata={"layout_memory_art": name})
    document.add_asset(asset)
    return asset.id


def _image_node(session, name: str, art: str, rect, z: int, parent: str | None = None, **metadata: Any) -> GraphicsNode:
    x, y, w, h = (float(v) for v in rect)
    node = GraphicsNode(kind=NodeKind.IMAGE, name=name, z_index=z, locked=True, asset_id=_asset(session.document, art),
                        transform=Transform(x=x, y=y, width=w, height=h), style={"fit": "fill"},
                        metadata={"reference_flyer": True, "layout_memory": True, "art": art, **metadata})
    session.page.add_node(node, parent_id=parent)
    return node


def _plate_node(session, spec: dict[str, Any], parent: str) -> GraphicsNode:
    if "art" in spec:
        node = _image_node(session, "Peça da oferta", spec["art"], spec["rect"], int(spec["z"]), parent,
                           manual_item_slot_child=True)
        return node
    x, y, w, h = (float(v) for v in spec["rect"])
    style: dict[str, Any] = {"fill": spec["fill"], "stroke_width": 0}
    for key in ("radius", "radius_ratio"):
        if key in spec:
            style[key] = spec[key]
    metadata: dict[str, Any] = {"manual_item_slot_child": True, "reference_flyer": True, "layout_memory": True}
    if "path" in spec:
        metadata["custom_path"] = json.loads(json.dumps(spec["path"]))
    node = GraphicsNode(kind=NodeKind.RECT, name="Plaqueta", z_index=int(spec["z"]), locked=True,
                        opacity=float(spec.get("opacity", 1.0)), style=style, metadata=metadata,
                        transform=Transform(x=x, y=y, width=w, height=h, rotation=float(spec.get("rot") or 0)))
    session.page.add_node(node, parent_id=parent)
    return node


_TEXT_Z = 1000  # textos sempre acima das fotos: nome e preço nunca somem


def _text(session, name: str, spec: dict[str, Any], z: int, parent: str | None = None,
          role: BindingRole | None = None) -> GraphicsNode:
    z += _TEXT_Z if z < _TEXT_Z else 0
    node = GraphicsNode(kind=NodeKind.TEXT, name=name, z_index=z, binding_role=role,
                        transform=Transform(width=10, height=10), style={"color": spec.get("color", "#000000")},
                        metadata={"reference_flyer": True, "layout_memory": True,
                                  **({"manual_item_slot_child": True} if parent else {})})
    session.page.add_node(node, parent_id=parent)
    return node


def _bounds(spec: dict[str, Any]) -> Rect:
    boxes = [tuple(spec["image"])] + [tuple(plate["rect"]) for plate in spec["plates"]]
    boxes += [(box.x, box.y, box.width, box.height) for key in _TEXT_KEYS if key in spec for box in (_spec_rect(spec[key]),)]
    left, top = min(b[0] for b in boxes), min(b[1] for b in boxes)
    right, bottom = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
    return Rect(left, top, right - left, bottom - top)


_EXTRA_Z = 2500


def _spec_rect(item: dict[str, Any]) -> Rect:
    width, height = item["w"], item["px"] * (0.9 + item["adv"] * (item["lines"] - 1))
    if abs(float(item.get("rot") or 0)) == 90:  # texto em pé ao lado da foto
        width, height = height, width
    return Rect(item["cx"] - width / 2, item["cy"] - height / 2, width, height)


_TEXT_KEYS = ("name", "integer", "cents", "currency", "unit", "club", "limit")


def spec_photo_area(spec: dict[str, Any], others: Iterable[dict[str, Any]] = (), texts: Iterable[dict[str, Any]] = (),
                    *, inside: Rect | None = None) -> Rect:
    """Área livre da foto, considerando os textos da oferta, as vizinhas e os textos da página."""
    from .photo_clearance import free_photo_area
    if "photo_area" in spec:  # medida na arte
        area, limit = Rect(*spec["photo_area"]), inside or Rect(0, 0, PAGE_W, PAGE_H)
        left, top = max(area.x, limit.x), max(area.y, limit.y)
        return Rect(left, top, min(area.right, limit.right) - left, min(area.bottom, limit.bottom) - top)
    plates = [Rect(*plate["rect"]) for plate in spec["plates"]]
    photo = Rect(*spec["image"])
    obstacles = [_spec_rect(spec[key]) for key in _TEXT_KEYS if key in spec]
    for other in others:
        obstacles.append(Rect(*other["image"]))
        obstacles += [Rect(*plate["rect"]) for plate in other["plates"]]
        obstacles += [_spec_rect(other[key]) for key in _TEXT_KEYS if key in other]
    obstacles += [_spec_rect(item) for item in texts]
    obstacles += [plate for plate in plates if any(
        plate.x <= item.x + item.width / 2 <= plate.right and plate.y <= item.y + item.height / 2 <= plate.bottom
        for item in (_spec_rect(spec[key]) for key in ("name", "integer") if key in spec))]
    return free_photo_area(photo, obstacles, plates, inside or Rect(8, 8, PAGE_W - 16, PAGE_H - 16))


def create_learned_slot(session, spec: dict[str, Any], color: str, *, photo_area: Rect | None = None) -> SmartSlot:
    page = session.page
    bounds = _bounds(spec)
    root = GraphicsNode(kind=NodeKind.GROUP, name="Oferta",
                        transform=Transform(x=bounds.x, y=bounds.y, width=bounds.width, height=bounds.height),
                        metadata={"manual_item_slot_root": True, "preset_id": "reference-learned",
                                  "item_slot_version": 1, "reference_flyer": True, "layout_memory": True})
    page.add_node(root)
    plates, promo_nodes = [], []
    for plate in spec["plates"]:
        node = _plate_node(session, plate, root.id)
        node.metadata.update(marks(plate, spec))
        plates.append(node.id)
        if plate.get("when") == "promo":
            promo_nodes.append(node.id)
    x, y, w, h = spec["image"]
    image = GraphicsNode(kind=NodeKind.IMAGE, name="Foto do produto", z_index=int(spec["image_z"]),
                         binding_role=BindingRole.IMAGE, visible=False, style={"fit": "contain"},
                         transform=Transform(x=x, y=y, width=w, height=h),
                         metadata={"manual_item_slot_child": True, "placeholder": True, "reference_flyer": True,
                                   "item_slot_role_area": "image"})
    page.add_node(image, parent_id=root.id)
    roles = {}
    for key, label, role in (("name", "Nome", BindingRole.NAME), ("currency", "R$", BindingRole.CURRENCY),
                             ("integer", "Preço · reais", BindingRole.PRICE_REAIS),
                             ("cents", "Preço · centavos", BindingRole.PRICE_CENTS),
                             ("unit", "Unidade", BindingRole.UNIT)):
        if key in spec:
            roles[key] = _text(session, label, spec[key], int(spec[key]["z"]), root.id, role).id
    extra = {}
    for key, value in (spec.get("promo") or {}).items():
        extra[f"promo_{key}"] = _text(session, "Promoção", value, int(value["z"]), root.id).id
    for key, label in (("club", "Selo do clube"), ("limit", "Limite")):
        if key in spec:
            extra[key] = _text(session, label, spec[key], int(spec[key]["z"]), root.id).id
    pill = GraphicsNode(kind=NodeKind.RECT, name="Selo de informação", z_index=_EXTRA_Z, visible=False,
                        transform=Transform(x=x, y=y, width=10, height=10),
                        style={"fill": "#FFFFFF", "stroke_width": 0, "radius_ratio": .42},
                        metadata={"manual_item_slot_child": True, "reference_flyer": True})
    page.add_node(pill, parent_id=root.id)
    pill_text = _text(session, "Informação", {"color": color}, _EXTRA_Z + 1, root.id)
    pill_text.visible = False
    bindings = {BindingRole.IMAGE.value: image.id, BindingRole.NAME.value: roles["name"],
                BindingRole.PRICE_REAIS.value: roles["integer"], BindingRole.PRICE_CENTS.value: roles["cents"]}
    for key, role in (("currency", BindingRole.CURRENCY), ("unit", BindingRole.UNIT)):
        if key in roles:
            bindings[role.value] = roles[key]
    slot = SmartSlot(
        id=_id("slot"), name="Oferta", page_id=page.id, confidence=1.0, node_by_role=bindings,
        metadata={
            "source": "manual-item-slot", "manual_item_slot": True, "preset_id": "reference-learned",
            STYLE_KEY: STYLE, "reference_revision": REVISION, "root_node_id": root.id,
            "role_area_nodes": {"image": image.id, "name": roles["name"], "unit": roles.get("unit", "")},
            "decorative_nodes": [*plates, pill.id],
            "price_block": {"currency_node": roles.get("currency", ""), "integer_node": roles["integer"],
                            "decimal_node": roles["cents"], "unit_node": roles.get("unit", ""), "combined_value": ""},
            "reference_extra": {"pill": pill.id, "pill_text": pill_text.id, **extra},
            "reference_geometry": {"root": [bounds.x, bounds.y, bounds.width, bounds.height], "spec": _geometry(spec),
                                   "promo_nodes": promo_nodes,
                                   **({"photo_area": [photo_area.x, photo_area.y, photo_area.width, photo_area.height]}
                                      if photo_area is not None else {})},
            "color_hex": color, "state": "empty", "product_snapshot": {}, "price_mode": "auto", "price_variant": "one",
        })
    root.metadata["item_slot_id"] = slot.id
    page.slots[slot.id] = slot
    if "flavors" in spec:
        add_nodes(page, slot, spec["flavors"], root.id)
    layout_learned_slot(page, slot)
    return slot


def _geometry(spec: dict[str, Any]) -> dict[str, Any]:
    """Só o que o relayout usa; o resto já está nos nós."""
    keep = {key: json.loads(json.dumps(value)) for key, value in spec.items()
            if key in {"name", "currency", "integer", "cents", "unit", "promo", "club", "limit", "lean", "behind", "flavors"}}
    keep["image"] = list(spec["image"])
    name = spec["name"]
    # Plaqueta que contém o nome e o preço: define a área útil do texto.
    def inside(item, plate):
        x, y, w, h = plate["rect"]
        return x <= item["cx"] <= x + w and y <= item["cy"] <= y + h
    solid = [p for p in spec["plates"] if not p.get("rot")]
    name_plates = [[*p["rect"], p["z"]] for p in solid if inside(name, p) and p["rect"][2] >= name["w"] * .85]
    price_plates = [[*p["rect"], p["z"]] for p in solid if inside(spec["integer"], p) and inside(spec["cents"], p)]
    # Círculo do "R$": os reais começam depois dele.
    own_left = spec["integer"]["cx"] - spec["integer"]["w"] / 2
    circles = [p["rect"][0] + p["rect"][2] for p in solid
               if "currency" in spec and inside(spec["currency"], p) and not inside(spec["integer"], p)
               and p["rect"][0] + p["rect"][2] < own_left + spec["integer"]["w"] * .35]
    if circles:
        keep["currency_right"] = min(max(circles), own_left)
    keep["name_plate"] = min(name_plates, key=lambda r: r[2] * r[3]) if name_plates else None
    keep["price_plate"] = min(price_plates, key=lambda r: r[2] * r[3]) if price_plates else None
    return keep


def _roomy_unit(item: dict[str, Any], width_em: float, number_right: float, integer: dict[str, Any], cents: dict[str, Any],
                plate: list[float] | None) -> dict[str, Any]:
    """A unidade com a largura e o centro que cabem entre o preço e a borda da plaqueta; nunca menos do que já tinha."""
    left, right = item["cx"] - item["w"] * .56, item["cx"] + item["w"] * .56
    top, bottom = item["cy"] - item["px"] * .45, item["cy"] + item["px"] * .45
    beside = item["cx"] > integer["cx"] and bottom > integer["cy"] - integer["px"] * .42 and top < integer["cy"] + integer["px"] * .42
    if not beside:
        spare = item["w"] * .5
        low, high = left - spare, right + spare
    else:
        low, high = min(left, max(number_right, left - item["w"])), max(right, cents["cx"] + cents["w"] / 2)
    if plate and plate[0] <= item["cx"] <= plate[0] + plate[2] and plate[1] <= item["cy"] <= plate[1] + plate[3]:
        # A borda pode ser redonda: conta como se fosse uma pílula, na altura da letra.
        radius, middle = min(plate[2], plate[3]) / 2, plate[1] + plate[3] / 2
        away = min(max(abs(top - middle), abs(bottom - middle)) - (plate[3] / 2 - radius), radius)
        inset = radius - max(radius ** 2 - max(away, 0.0) ** 2, 0.0) ** .5 + plate[2] * .025
        low, high = max(low, min(left, plate[0] + inset)), max(right, plate[0] + plate[2] - inset)
        high = min(high, plate[0] + plate[2] * .955)  # nunca encostado na borda
        low = min(low, max(number_right, high - width_em * item["px"])) if beside else low
    need = min(width_em * item["px"], high - low)
    return {**item, "w": need, "cx": min(max(item["cx"], low + need / 2), high - need / 2)}


def layout_learned_slot(page: GraphicsPage, slot: SmartSlot) -> None:
    root_node = page.node(str(slot.metadata.get("root_node_id") or ""))
    geometry = dict(slot.metadata.get("reference_geometry") or {})
    if root_node is None or not geometry:
        return
    spec, (ox, oy, ow, oh) = geometry["spec"], geometry["root"]
    root = root_node.rect.normalized()
    sx, sy = root.width / max(ow, 1e-6), root.height / max(oh, 1e-6)
    k = min(sx, sy)
    extra = dict(slot.metadata.get("reference_extra") or {})
    product = dict(slot.metadata.get("product_snapshot") or {})

    main_parts = {key: spec[key] for key in ("currency", "integer", "cents", "unit") if key in spec}

    def put(node_id: str, lines: list[str], item: dict[str, Any], cx: float, cy: float, size: float,
            advance: float = 1.06) -> None:
        _place(page.node(str(node_id or "")), lines, item, cx=root.x + (cx - ox) * sx, cy=root.y + (cy - oy) * sy,
               size=size * k, advance=advance)

    def role(binding: BindingRole) -> GraphicsNode | None:
        return page.node(str(slot.node_by_role.get(binding.value) or ""))

    def price(parts: dict[str, dict[str, Any]], nodes: dict[str, str], texts: dict[str, str]) -> None:
        """R$ e centavos ficam no lugar; os reais usam o vão entre eles."""
        integer, cents = parts["integer"], parts["cents"]
        main = parts is main_parts
        board = spec.get("price_plate") if main and "box" not in integer else None
        if board and cents["cx"] + cents["w"] / 2 > board[0] + board[2]:
            # Um original saiu com os centavos para fora da plaqueta: branco no branco, sumiam.
            cents = {**cents, "cx": board[0] + board[2] * .955 - cents["w"] / 2}
            parts = {**parts, "cents": cents}
        if "box" in integer:
            for key, (cx, cy, size) in arrange(parts, texts, lambda text, item: _width(
                    text, str(item.get("font") or FONT), float(item.get("ls") or 0))).items():
                put(nodes.get(key, ""), [texts[key]], parts[key], cx, cy, size)
            return
        family, spacing = str(integer.get("font") or FONT), float(integer.get("ls") or 0)
        right = cents["cx"] - cents["w"] / 2
        own_left, own_right = integer["cx"] - integer["w"] / 2, integer["cx"] + integer["w"] / 2
        gap = max(min(right - own_right, integer["px"] * .12), integer["px"] * .01)
        currency = parts.get("currency")
        near = currency is not None and currency["cx"] < integer["cx"] and abs(currency["cy"] - integer["cy"]) < integer["px"]
        left = currency["cx"] + currency["w"] / 2 if near else own_left - integer["px"] * .1
        if near and main:
            left = max(left, float(spec.get("currency_right") or left))
        space = max(right - left - gap * 1.6, integer["w"])
        need = _width(texts["integer"], family, spacing) * integer["px"]
        # Números mais largos que o original reduzem a letra, sem invadir o R$.
        size = integer["px"] * min(1.0, space / max(need, 1e-6))
        width = need * size / integer["px"]
        center = min(max(integer["cx"], left + gap * .6 + width / 2), right - gap - width / 2)
        put(nodes.get("integer", ""), [texts["integer"]], integer, center, integer["cy"], size)
        for key in ("currency", "cents", "unit"):
            if key not in parts:
                continue
            item = parts[key]
            limit = item["w"] * (1.12 if key == "unit" else 1.06)
            width_em = _width(texts[key], str(item.get("font") or FONT), float(item.get("ls") or 0))
            if key == "unit" and texts[key] == EACH and item["px"] < cents["px"] * .5:
                # Onde o original dizia "À GARRAFA" em letra miúda, "CADA" pode crescer até a mesma largura.
                item = {**item, "px": max(item["px"], min(item["w"] / width_em, cents["px"] * .5))}
            if key == "unit" and width_em * item["px"] > limit:
                # "CADA" no lugar de "UN": usa o vão que sobra na plaqueta em vez de virar letra miúda.
                item = _roomy_unit(item, width_em, center + width / 2 + gap, integer, cents,
                                   board)
                limit = item["w"]
            put(nodes.get(key, ""), [texts[key]], item, item["cx"], item["cy"],
                min(item["px"], limit / max(width_em, 1e-6)) if texts[key] else item["px"])

    def unit_text(value: str, item: dict[str, Any] | None) -> str:
        sample = str((item or {}).get("text") or "").upper()
        clean = value.strip().upper().lstrip("/")
        if sample and not re.fullmatch(r"(UN|KG|LT|PCT|CX)\.?", sample):
            return _UNIT_WORDS.get(clean, clean)
        return unit_word(clean) if clean else ""

    values = {"integer": role(BindingRole.PRICE_REAIS), "cents": role(BindingRole.PRICE_CENTS),
              "currency": role(BindingRole.CURRENCY), "unit": role(BindingRole.UNIT)}
    texts = {key: str(node.text or "").replace("\n", " ").strip() if node else "" for key, node in values.items()}
    if product:
        texts["unit"] = str(product.get("unit") or "UN") if texts["integer"] else ""
    texts["unit"] = unit_text(texts["unit"], spec.get("unit"))
    price(main_parts,
          {key: node.id for key, node in values.items() if node is not None}, texts)

    promo_value = str(slot.metadata.get("reference_promo") or "")
    club = slot.metadata.get("price_variant") == "two"
    promo = spec.get("promo") or {}
    show_promo = bool(promo_value) and "integer" in promo and "cents" in promo
    if show_promo:
        whole, _, cents_value = promo_value.partition(",")
        price({key: value for key, value in promo.items() if key != "label"},
              {key: str(extra.get(f"promo_{key}") or "") for key in promo},
              {"integer": whole, "cents": "," + cents_value, "currency": "R$",
               "unit": unit_text(str(product.get("unit") or "UN"), promo.get("unit"))})
        if "label" in promo:
            label = promo["label"]
            put(extra.get("promo_label", ""), [label["text"]], label, label["cx"], label["cy"], label["px"])
    for key in promo:
        if (node := page.node(str(extra.get(f"promo_{key}") or ""))) is not None:
            node.visible = show_promo
    for node_id in geometry.get("promo_nodes") or []:
        if (node := page.node(node_id)) is not None:
            node.visible = show_promo
    limit = str(slot.metadata.get("reference_info") or "")
    shown = {"club": club, "limit": bool(limit)}
    for key, value in (("club", str((spec.get("club") or {}).get("text") or "")), ("limit", limit)):
        node = page.node(str(extra.get(key) or ""))
        if node is None:
            continue
        node.visible = shown[key]
        item = spec[key]
        rows = max(int(item["lines"]), 1)
        lines, size = _fit(value or " ", item, item["w"] * 1.1, item["px"] * (.9 + item["adv"] * (rows - 1)) + 1,
                           max_lines=rows)
        put(node.id, lines, item, item["cx"], item["cy"], size, item["adv"] if len(lines) == rows else 1.06)
    follow_photo(page, slot)

    name = dict(spec["name"])
    raw = " ".join(str(product.get("display_name") or product.get("name") or product.get("original_name")
                       or (page.node(slot.node_by_role[BindingRole.NAME.value]).text if not product else "")
                       or "NOME DO PRODUTO").upper().split())
    block = name["px"] * (.9 + name["adv"] * (name["lines"] - 1))
    plate = spec.get("name_plate")
    width, height, center_x = name["w"] * 1.06, max(block * 1.08, name["px"] * 1.35), name["cx"]
    price_plate = spec.get("price_plate")
    integer = spec["integer"]
    if plate and price_plate != plate and plate[3] < max(name["px"] * 4.2, block * 2.2) and not (
            plate[0] <= integer["cx"] <= plate[0] + plate[2] and plate[1] <= integer["cy"] <= plate[1] + plate[3]):
        # Plaqueta só do nome: centraliza na parte que a do preço deixa à vista.
        bottom, side = plate[1] + plate[3], plate[0] + plate[2]
        below = integer["cy"] - integer["px"] * .5 > plate[1] + plate[3] * .5
        if below:
            if price_plate and price_plate[4] > plate[4] and plate[1] + plate[3] * .3 < price_plate[1] < bottom:
                bottom = price_plate[1]
            if abs(integer["cx"] - name["cx"]) < name["w"] * .7:
                bottom = min(bottom, integer["cy"] - integer["px"] * .46)
        elif integer["cx"] > name["cx"]:
            edges = [spec[key]["cx"] - spec[key]["w"] / 2 for key in ("currency", "integer") if key in spec]
            if price_plate and price_plate[4] > plate[4]:
                edges.append(price_plate[0] + 6)
            side = min([side, *edges])
        if bottom - plate[1] > name["px"] * .8 and side - plate[0] > name["px"] * 2:
            name["cy"] = (plate[1] + bottom) / 2
            if side < plate[0] + plate[2]:
                name["cx"] = (plate[0] + side) / 2
            plate = [plate[0], plate[1], side - plate[0], bottom - plate[1]]
            width = min(width, plate[2] * .94)
            name["w"] = min(name["w"], plate[2] * .94)
            height = min(height, plate[3] * .88)
            center_x = name["cx"]
    if plate:
        room = 2 * min(name["cx"] - plate[0], plate[0] + plate[2] - name["cx"])
        width = max(name["w"], min(room * .9, name["w"] * 1.9))
        price_box = spec["integer"]
        left, top, wide, tall = spec["image"]
        if top < name["cy"] < top + tall:  # foto ao lado: o nome não entra nela
            if left > name["cx"]:
                width = max(name["w"], min(width, 2 * (left - name["cx"]) + 12))
            elif left + wide < name["cx"]:
                width = max(name["w"], min(width, 2 * (name["cx"] - left - wide) + 12))
        shared = plate[1] + plate[3] > price_box["cy"]  # a mesma plaqueta leva nome e preço
        if not shared:
            height = min(max(height, min(plate[3] * .8, block * 1.6)), max(plate[3] * .9, name["px"] * .9))
    if name.get("safe_h"):  # faixa pintada no próprio fundo
        height = min(height, float(name["safe_h"]))
    if name.get("safe_w"):  # moldura desenhada na própria plaqueta
        width = min(width, float(name["safe_w"]))
    if plate:  # a última linha não escapa por baixo (nem por cima) da plaqueta
        inner = 2 * min(name["cy"] - plate[1], plate[1] + plate[3] - name["cy"]) - 4
        if inner >= block * .85:
            height = min(height, inner)
    over_price = spec["integer"]["cy"] - spec["integer"]["px"] * .45 - name["cy"]
    if over_price > 0:  # nome acima do preço: nunca desce até os números
        height = min(height, max(2 * over_price, name["px"] * .9))
    lines, size = _fit(raw, name, width, height)
    if size < LEGIBLE:
        lines, size = fit_legible(raw, lambda text: _fit(text, name, width, height))
    room = name.get("room")
    moved = room and name.get("room_color")  # nome espremido na faixa: sobe para cima da foto
    if room and (moved or size < READABLE):
        # Letra miúda no original: usa o espaço livre medido em volta do nome.
        wider, larger = fit_legible(raw, lambda text: _fit(text, {**name, "px": max(name["px"], READABLE)}, room[2], room[3]))
        if moved or larger > size * 1.08:
            lines, size = wider, larger
            center_x, name["cy"] = room[0] + room[2] / 2, room[1] + room[3] / 2
            name["color"] = moved or name["color"]
    put(slot.node_by_role[BindingRole.NAME.value], lines, name, center_x, name["cy"], size,
        min(max(name["adv"], 1.0), 1.12) if len(lines) > 1 else 1.06)

    # Informação sem lugar no layout original vira um selo discreto, nunca some.
    parts = []
    if club and "club" not in spec:
        parts.append("NO CLUBE SR")
    if limit and "limit" not in spec:
        parts.append(limit)
    pill, pill_text = page.node(str(extra.get("pill") or "")), page.node(str(extra.get("pill_text") or ""))
    if pill is not None and pill_text is not None:
        pill.visible = pill_text.visible = bool(parts)
        if parts:
            item = {"font": FONT, "ls": 0.01, "color": str(slot.metadata.get("color_hex") or "#000000")}
            area = price_plate or [spec["integer"]["cx"] - spec["integer"]["px"], 0, spec["integer"]["px"] * 2, 0]
            room = max(area[2] * .94, spec["integer"]["px"] * 1.9)
            top_size = max(11.0, min(20.0, spec["integer"]["px"] * .24))
            rows = [" · ".join(parts)]
            if len(parts) > 1 and room / (_width(rows[0], FONT, 0.01) + 1.0) < 12.0:
                rows = parts  # linha única ficaria ilegível
            em = max(_width(row, FONT, 0.01) for row in rows) + 1.0
            size = max(9.5, min(top_size, room / em))
            floor = max(spec["integer"]["cy"] + spec["integer"]["px"] * .43,
                        spec["unit"]["cy"] + spec["unit"]["px"] * .45 if "unit" in spec else 0)
            label_below = spec.get("club") if club else None
            if label_below and label_below["cy"] > spec["integer"]["cy"] + spec["integer"]["px"] * .4:
                floor = max(floor, label_below["cy"] + label_below["px"] * (.5 + .5 * label_below["adv"]
                                                                            * (label_below["lines"] - 1)))
            tall = size * (1.45 + 1.15 * (len(rows) - 1))
            # Monta na borda de baixo da plaqueta, sem cobrir centavos ou unidade.
            bottom = max(area[1] + area[3] if price_plate else 0, floor + tall * .55)
            under = spec["name"]
            if under["cy"] > spec["integer"]["cy"] + spec["integer"]["px"] * .4 and (
                    abs(under["cx"] - spec["integer"]["cx"]) < max(under["w"], under["px"] * 4)):
                # Nome embaixo do preço: o selo vai para cima, ou para depois do nome.
                if show_promo:
                    own_plate = spec.get("name_plate")
                    bottom = (own_plate[1] + own_plate[3] if own_plate else under["cy"] + block / 2) + tall * .4
                else:
                    ceiling = area[1] if price_plate else spec["integer"]["cy"] - spec["integer"]["px"] * .5
                    bottom = ceiling - tall * .35
            bottom = min(bottom, PAGE_H - tall / 2 - 2)
            wide = em * size
            cx = min(max(area[0] + area[2] / 2, wide / 2 + 4), PAGE_W - wide / 2 - 4)
            put(pill_text.id, rows, item, cx, bottom, size, 1.15)
            pill.style["radius_ratio"] = .42 if len(rows) == 1 else .25
            pill.transform.width, pill.transform.height = wide * k, tall * k
            pill.transform.x = root.x + (cx - ox) * sx - pill.transform.width / 2
            pill.transform.y = root.y + (bottom - oy) * sy - pill.transform.height / 2
    from .promo_plate import hide_second_price, place_second_price
    if club and promo_value and not show_promo:
        box = price_plate or [spec["integer"]["cx"] - spec["integer"]["px"], spec["integer"]["cy"] - spec["integer"]["px"] * .5,
                              spec["integer"]["px"] * 2, spec["integer"]["px"]]
        place_second_price(page, slot, promo_value, size=spec["integer"]["px"] * k, price=Rect(
            root.x + (box[0] - ox) * sx, root.y + (box[1] - oy) * sy, box[2] * sx, box[3] * sy))
    else:
        hide_second_price(page, slot)
    if "flavors" in spec:
        below = pill.transform.y + pill.transform.height if pill is not None and pill.visible else 0.0
        layout_flavors(page, slot, spec["flavors"], root, (ox, oy), (sx, sy), below=below)



def place_learned_image(document, page: GraphicsPage, slot: SmartSlot) -> None:
    """Encosta a foto na base da área, como nos pódios e bandejas originais."""
    node = page.node(str(slot.node_by_role.get(BindingRole.IMAGE.value) or ""))
    root_node = page.node(str(slot.metadata.get("root_node_id") or ""))
    geometry = dict(slot.metadata.get("reference_geometry") or {})
    area = (geometry.get("spec") or {}).get("image")
    if node is None or root_node is None or not area:
        return
    from PIL import Image

    from .image_autofit import fitted_product_source
    try:
        with Image.open(fitted_product_source(document, node)) as image:
            width, height = image.size
    except (OSError, ValueError, AttributeError, TypeError):
        return
    crop = node.style.get("crop") or {}
    if isinstance(crop, dict):
        width *= max(.05, 1 - float(crop.get("l", 0) or 0) - float(crop.get("r", 0) or 0))
        height *= max(.05, 1 - float(crop.get("t", 0) or 0) - float(crop.get("b", 0) or 0))
    root, (ox, oy, ow, oh) = root_node.rect.normalized(), geometry["root"]
    sx, sy = root.width / max(ow, 1e-6), root.height / max(oh, 1e-6)

    def scaled(box) -> Rect:
        return Rect(root.x + (box[0] - ox) * sx, root.y + (box[1] - oy) * sy, box[2] * sx, box[3] * sy)
    from .photo_clearance import balanced_size
    box = scaled(area)
    free = scaled(geometry.get("photo_area") or area)
    ratio = width / height
    w, h = balanced_size(ratio, box, free)
    base = box.bottom
    spec = geometry["spec"]
    integer = spec["integer"]
    if area[0] <= integer["cx"] <= area[0] + area[2] and integer["cy"] > area[1] + area[3] * .5:
        # O preço fica na frente da foto: produto baixo sobe para não sumir atrás dele.
        visible = root.y + (integer["cy"] - integer["px"] * .5 - oy) * sy - box.y
        if h < visible * 1.15:
            base = min(base, box.y + max(visible, h))
    node.transform.width, node.transform.height = w, h
    node.transform.x = min(max(box.x + (box.width - w) * float(geometry["spec"].get("lean", .5)), free.x), max(free.x, free.right - w))
    node.transform.y = max(min(base, free.bottom) - h, min(free.y, box.y))
    # Preço e nome são impressos por cima; se o produto sumir atrás deles, ele sobe ou diminui.
    from .photo_clearance import SOFT_LIMIT, clear_of_texts, photo_silhouette
    silhouette = photo_silhouette(document, node)
    if silhouette:
        photo = clear_of_texts(silhouette, page, slot, node.rect, free, limit=float(spec.get("behind", SOFT_LIMIT)))
        node.transform.x, node.transform.y = photo.x, photo.y
        node.transform.width, node.transform.height = photo.width, photo.height
    follow_photo(page, slot)


# --------------------------------------------------------------------------
# Data e cidade
# --------------------------------------------------------------------------
def _page_texts(page: GraphicsPage, role: str) -> list[GraphicsNode]:
    return [node for node in page.nodes.values() if node.metadata.get("layout_memory_text") == role]


def set_learned_date(page: GraphicsPage, text: str) -> None:
    shown = " ".join(str(text or "").upper().split())
    k = page.width / PAGE_W
    for role in ("date", "footer"):
        for index, node in enumerate(_page_texts(page, role)):
            spec = dict(node.metadata["layout_memory_spec"])
            if role == "date" and show_date(page, node, shown, key=str(page.metadata["layout_memory"]), cx=spec["cx"], cy=spec["cy"],
                                            rotation=float(spec.get("rot") or 0.0), color=str(spec.get("color") or "#FFFFFF"), index=index):
                continue
            from .date_label import wanted
            how = {"one": "somente dia ", "span": "de "}.get(wanted(shown), "") if role == "footer" else ""
            value = shown if role == "date" else (
                f"Ofertas válidas {how}{shown}, ou enquanto durarem os estoques." if shown else "")
            # A fonte da data só tem algarismos e maiúsculas do calendário.
            family, spacing = ("Roboto Condensed", 0.06) if role == "footer" else (DATE_FONT, 0.04)
            spec.update({"font": family, "ls": spacing})
            # A fonte da data é mais larga que a original: respeita a etiqueta.
            size = min(spec["px"] * .9, spec["w"] * (1.12 if len(value) < 12 else 1.2)
                       / max(_width(value, family, spacing), 1e-6)) if value else spec["px"]
            _place(node, [value], spec, cx=spec["cx"] * k, cy=spec["cy"] * k, size=size * k)
    page.metadata["campaign_date_display"] = shown


def set_learned_city(page: GraphicsPage, city: str) -> None:
    key = city_key(city)
    k = page.width / PAGE_W
    for node in _page_texts(page, "city"):
        spec = node.metadata["layout_memory_spec"]
        value = str(spec["pattern"]).replace("{city}", CITIES[key])
        family, spacing = str(spec.get("font") or FONT), float(spec.get("ls") or 0)
        size = min(spec["px"], spec["w"] * 1.12 / max(_width(value, family, spacing), 1e-6))
        _place(node, [value], spec, cx=spec["cx"] * k, cy=spec["cy"] * k, size=size * k)
        from .flyer_colors import paint_city
        paint_city(page, node)
    page.metadata["campaign_city"] = key


def build_learned_page(session, campaign_id: str, layout_id: str, *, city: str, date: str, used: int | None = None
                       ) -> list[SmartSlot]:
    campaign = _memory()[campaign_id]
    layout = next(item for item in campaign["layouts"] if item["id"] == layout_id)
    page = session.page
    background = _image_node(session, f"{campaign['label']} · Fundo", layout["background"], (0, 0, PAGE_W, PAGE_H), -950,
                             campaign_art="background", campaign_id=campaign_id)
    page.metadata.update({
        "campaign_id": campaign_id, "campaign_background_node": background.id, "reference_flyer": REVISION,
        "layout_memory": layout_id, "slot_theme": campaign["color"], "slot_theme_color": campaign["color"],
    })
    for item in layout["overlays"]:
        _image_node(session, "Arte da campanha", item["art"], item["rect"], int(item["z"]))
    specs = layout["slots"][:used]
    slots = [create_learned_slot(session, spec, campaign["color"], photo_area=spec_photo_area(
        spec, [other for other in layout["slots"] if other is not spec], layout["texts"])) for spec in specs]
    labels = {"date": "Data da promoção", "city": "Cidade da oferta", "footer": "Validade e estoque"}
    for spec in layout["texts"]:
        if spec["role"] not in labels:
            continue
        node = _text(session, labels[spec["role"]], spec, 1000)
        node.metadata["layout_memory_text"] = spec["role"]
        node.metadata["layout_memory_spec"] = json.loads(json.dumps(spec))
        if spec["role"] == "date":
            node.metadata["campaign_date"] = True
            page.metadata.setdefault("campaign_date_node", node.id)
    set_learned_city(page, city)
    set_learned_date(page, date)
    from .date_label import show_label
    show_label(session.document, page)
    return slots


def _missing_band(page: GraphicsPage, layout: dict[str, Any]) -> float:
    """Fração da página, no fim do layout, em que só havia vagas que ficaram sem produto."""
    k = page.width / PAGE_W
    shown = [root.rect.normalized().bottom / k for slot in page.slots.values()
             if slot.product_id and (root := page.node(str(slot.metadata.get("root_node_id") or ""))) is not None]
    if not shown:
        return 0.0
    top, bottom = max(shown), max(_bounds(spec).bottom for spec in layout["slots"])
    return (bottom - top) / PAGE_H if bottom > top and _plain_ground(layout, top, bottom) else 0.0


def _plain_ground(layout: dict[str, Any], top: float, bottom: float) -> bool:
    """Se o fundo entre ``top`` e ``bottom`` é liso: logo ou figura ali não pode ficar atrás das ofertas."""
    from .slot_inks import art_pixels
    if any(item["rect"][1] < bottom and item["rect"][1] + item["rect"][3] > top for item in layout["overlays"]):
        return False
    image = art_pixels(layout["background"])
    if image is None:
        return False
    k = image.height / PAGE_H
    part = image.convert("RGB").crop((int(image.width * .06), int(top * k), int(image.width * .94), max(int(bottom * k), int(top * k) + 1)))
    return all(high - low < 100 for low, high in part.resize((24, 10)).getextrema())


def settle_cover(session, page: GraphicsPage) -> None:
    """Página com menos produtos do que o original: em vez de vagas vazias, um layout do tamanho certo.

    Vale para a capa com muitas vagas sobrando e para qualquer página que ficaria com o fim inteiro vazio.
    """
    from .flyer_figures import layout_figure
    found = str(page.metadata.get("layout_memory") or "")
    layout = next((item for campaign in _memory().values() for item in campaign["layouts"] if item["id"] == found), None)
    if layout is None:
        return
    used = sum(1 for slot in page.slots.values() if slot.product_id)
    # Capa com figura já tem o desenho no espaço que sobra; ali só conta o número de vagas.
    sparse = len(layout["slots"]) - used > MAX_EMPTY if layout_figure(found) else _missing_band(page, layout) > EMPTY_BAND
    if used < 2 or not sparse or (used < 4 and not layout_figure(found)):
        return
    from .layout_swap import layout_options, swap_page_layout
    kits = [row["id"] for row in layout_options(page)["layouts"] if row["id"].startswith("kit:")]
    if kits:
        swap_page_layout(session, kits[0], page_id=page.id)


def apply_learned_promotion(session, products: list[dict], *, campaign_id: str, ordinary: list[str],
                            featured: list[str] = (), city: str = "", date: str = "",
                            plan: list[dict[str, Any]] | None = None) -> list[str]:
    """Monta todas as páginas em uma única ação desfazível."""
    plan = plan or plan_learned_pages(campaign_id, ordinary, featured)
    by_id = {str(p.get("id") or p.get("product_id")): p for p in products}
    chosen_city = city or str(session.document.metadata.get("reference_city") or "")
    shown_date = str(date or "").strip() or sheet_validity(session.document)
    source_page = session.page
    created: list[str] = []
    with session.transaction("Montar encarte com layout aprendido"):
        for index, planned in enumerate(plan, 1):
            page = GraphicsPage(width=PAGE_W, height=PAGE_H, name=page_name(index, planned))
            session.document.add_page(page)
            slots = build_learned_page(session, campaign_id, planned["layout"], city=chosen_city, date=shown_date,
                                       used=planned["count"])
            for slot, product_id in zip(slots, planned["product_ids"], strict=True):
                if not bind_reference_product(session, slot.id, by_id[product_id]):
                    raise ValueError(f"Não foi possível preencher o produto {product_id}.")
            page.metadata["auto_promotion"] = {"campaign_id": campaign_id, "product_ids": planned["product_ids"],
                                               "featured": planned["featured"]}
            page.metadata["reference_layout"] = {"count": planned["count"], "source": "original",
                                                 "layout": planned["layout"]}
            settle_cover(session, page)
            created.append(page.id)
        if not source_page.nodes and len(session.document.pages) > 1:
            session.document.pages.remove(source_page)
        session.document.active_page_id = created[0]
        session.document.metadata["reference_city"] = city_key(chosen_city)
        session.clear_selection()
    return created
