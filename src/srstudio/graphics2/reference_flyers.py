from __future__ import annotations

"""Encartes fiéis aos originais SR (Terça Verde, Quarta Café, Quinta Filé e
Ofertas Especiais).

As medidas saíram dos PNG oficiais de 1080x1350, por ajuste da fonte Anton
contra cada original. Tudo continua editável: cada produto é um SmartSlot
comum, com nome, preço, unidade e foto em nós próprios.

A fonte de cada texto é calculada aqui, em pixels, e gravada no nó. Assim o
editor e a exportação desenham a mesma coisa, sem auto-ajuste divergente.
"""

import copy
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable

from .model import AssetRef, BindingRole, GraphicsNode, GraphicsPage, NodeKind, Rect, SmartSlot, Transform, _id
from .promo_plate import hide_second_price, show_second_price
from .short_names import fit_legible
from .unit_word import unit_code, unit_word

PAGE_W, PAGE_H = 1080.0, 1350.0
WHITE = "#FFFFFF"
GOLD = "#EAC14A"
FONT = "SR Anton"
DATE_FONT = "SR Data"
LETTER_SPACING = -0.03  # em, igual ao Canva dos originais
LINE_SPACING = 1.06  # em, entre linhas de base
ASCENT, DESCENT, UPM = 2409.0, 674.0, 2048.0
CAP = 0.86  # altura visual das maiúsculas/algarismos da Anton, em em
LINE_BOX = (ASCENT + DESCENT) / UPM
STYLE_KEY = "reference_style"
PHOTO_FIELDS = ("image_path", "image", "image_uri", "image_asset_id")
TYPED = "typed"  # na oferta: {"name": ..., "unit": ...} escritos na própria página
REVISION = 79

CITIES = {"nova-ponte": "NOVA PONTE", "santa-juliana": "SANTA JULIANA"}
CAMPAIGN_STYLE = {  # "strip_name" e "footer": escuros onde o branco ou a cor da campanha não dá para ler
    "terca-verde": {"label": "Terça Verde", "color": "#0A6004", "strip_name": "#0A6004"},
    "quarta-cafe": {"label": "Quarta Café com Pão", "color": "#714A33", "strip_name": "#714A33"},
    # Capa com Papai Noel. No PPTX os nomes da barra são marrons sobre o vermelho; em branco dá para ler.
    "quarta-cafe-natal": {"label": "Quarta Café com Pão · Natal", "color": "#790505", "strip_name": WHITE,
                          "tag_name": "#714A33"},
    "fim-de-semana-natal": {"label": "Fim de Semana · Natal de Ofertas", "color": "#A20011", "strip_name": WHITE,
                            "tag_name": "#105594"},
    # Na página de um produto, nome e preço ficam soltos em cima da arte, sem plaqueta.
    "ofertas-acougue-natal": {"label": "Ofertas do Açougue · Natal", "color": "#7B0807", "strip_name": WHITE,
                              "loose_name": "#FFF3B3"},
    "quinta-file": {"label": "Quinta Filé", "color": "#470000", "strip_name": WHITE},
    "quinta-file-natal": {"label": "Quinta Filé · Natal", "color": "#7B0807", "strip_name": WHITE, "tag_name": "#470000"},
    # Os nomes da barra são verdes no original e somem no fundo vermelho.
    "hortifruti-natal": {"label": "Ofertas do Hortifruti · Natal", "color": "#0A6004", "strip_name": WHITE},
    "ofertas-especiais": {"label": "Ofertas Especiais", "color": "#C57C49", "strip_name": "#C57C49"},
    # Linha nova dos PPTX originais: mesma estrutura de caixas, com fundo, selo e cor próprios.
    "ofertas-economia": {"label": "Ofertas da Economia", "color": "#105594", "strip_name": "#105594"},
    "ofertas-limpeza": {"label": "Ofertas da Limpeza", "color": "#105594", "strip_name": "#105594"},
    "ofertas-fim-de-semana": {"label": "Ofertas Fim de Semana", "color": "#105594", "strip_name": "#105594"},
    "ofertas-churrasco": {"label": "Ofertas de Churrasco", "color": "#470000", "strip_name": WHITE},
    "ofertas-acougue": {"label": "Ofertas do Açougue", "color": "#470000", "strip_name": WHITE},
    "ofertas-bebidas": {"label": "Oferta de Bebidas", "color": "#F6B106", "strip_name": "#946A04", "footer": "#4A3502"},
    "hora-gelada-nova": {"label": "Hora da Gelada · chope", "color": "#F6B106", "strip_name": "#946A04",
                         "footer": "#4A3502"},
    "ofertas-baby": {"label": "Ofertas Baby", "color": "#38B6FF", "strip_name": "#2476A6", "footer": "#0E2E40"},
    "aniversario": {"label": "Ofertas de Aniversário", "color": "#105594", "strip_name": "#105594"},
    "rodeio": {"label": "Rodeio de Ofertas", "color": "#703B14", "strip_name": "#703B14", "footer": "#F6B106"},
    "selecao-ofertas": {"label": "Seleção de Ofertas", "color": "#1B7D0D", "strip_name": "#082B47"},
    "relampago-nova": {"label": "Oferta Relâmpago · raio", "color": "#FF9D00", "strip_name": WHITE, "footer": "#402700"},
    # Dourado vivo: no PPTX os nomes da barra e o rodapé quase não se leem, então vão nos tons escuros da Oferta de Bebidas.
    "reveillon-ofertas-ano-novo": {"label": "Ano Novo de Ofertas · dourado", "color": "#FFBE00", "strip_name": "#946A04", "footer": "#4A3502"},
    "reveillon-ofertas": {"label": "Réveillon de Ofertas", "color": "#FFBE00", "strip_name": "#946A04", "footer": "#4A3502"},
    "ofertas-hortifruti": {"label": "Ofertas do Hortifruti", "color": "#0A6004", "strip_name": "#0A6004"},
    "dia-do-consumidor": {"label": "Dia do Consumidor", "color": "#105594", "strip_name": "#105594"},
    "natal-de-ofertas": {"label": "Natal de Ofertas · claro", "color": "#C57C49", "strip_name": "#C57C49"},
    "ofertas-especiais-natal": {"label": "Ofertas Especiais · Natal", "color": "#C57C49", "strip_name": "#C57C49"},
}
# O mesmo tema com o logo do SR dourado, para a semana do Ano Novo.
NEW_YEAR = ("ofertas-fim-de-semana", "ofertas-limpeza", "terca-verde", "quarta-cafe", "quinta-file", "ofertas-economia", "ofertas-churrasco", "ofertas-hortifruti")
CAMPAIGN_STYLE.update({f"{key}-ano-novo": {**CAMPAIGN_STYLE[key], "label": f"{CAMPAIGN_STYLE[key]['label']} · Ano Novo"} for key in NEW_YEAR})


# --------------------------------------------------------------------------
# Recursos empacotados
# --------------------------------------------------------------------------
def _assets_root() -> Path:
    return Path(__file__).resolve().parent.parent / "assets"


def bundled_font_paths() -> list[Path]:
    root = _assets_root() / "fonts"
    names = ("SRAnton-Regular.ttf", "SRData-Regular.ttf", "ArchivoBlack-Regular.ttf", "RobotoCondensed-Regular.ttf",
             "SRBarlow-Regular.ttf", "SRLousa-Regular.ttf", "SRBloco-Regular.ttf")
    return [root / name for name in names if (root / name).is_file()]


@lru_cache(maxsize=1)
def reference_campaign_assets() -> tuple[dict, ...]:
    """Somente artes íntegras (hash conferido) entram no catálogo."""
    root = (_assets_root() / "reference_campaigns").resolve()
    try:
        manifest = json.loads((root / "catalog.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ()
    rows = []
    for record in manifest.get("assets", []):
        image, thumb = root / str(record.get("path") or ""), root / str(record.get("thumbnail") or "")
        if not (image.is_file() and thumb.is_file()):
            continue
        if sha256(image.read_bytes()).hexdigest() != record.get("sha256"):
            continue
        rows.append({
            "id": record["id"], "campaign_id": record["campaign_id"], "kind": record["kind"],
            "name": record["name"], "path": str(image), "preview_url": thumb.as_uri(),
            "source": "reference", "rect": list(record["rect"]), "sha256": record["sha256"],
            **{key: record[key] for key in ("zones", "place", "date", "cover_rect") if key in record},
        })
    return tuple(rows)


def _campaign_asset(campaign_id: str, kind: str) -> dict | None:
    return next((a for a in reference_campaign_assets()
                 if a["campaign_id"] == campaign_id and a["kind"] == kind), None)


# --------------------------------------------------------------------------
# Tipografia
# --------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _measure_font():
    from PIL import ImageFont
    return ImageFont.truetype(str(_assets_root() / "fonts" / "SRAnton-Regular.ttf"), 1000)


@lru_cache(maxsize=1024)
def _char_width(char: str) -> float:
    return _measure_font().getlength(char)


@lru_cache(maxsize=4096)
def text_width_em(text: str) -> float:
    """Largura em em, incluindo o espaçamento entre letras dos originais."""
    if not text:
        return 0.0
    return sum(map(_char_width, text)) / 1000.0 + LETTER_SPACING * (len(text) - 1)


def balanced_lines(text: str, count: int) -> list[str]:
    """Divide em ``count`` linhas minimizando a linha mais larga."""
    words = text.split()
    count = min(count, len(words))
    if count <= 1:
        return [" ".join(words)]
    best: list[str] = []
    best_width = float("inf")

    def walk(start: int, left: int, acc: list[str]) -> None:
        nonlocal best, best_width
        if left == 1:
            lines = [*acc, " ".join(words[start:])]
            width = max(text_width_em(line) for line in lines)
            if width < best_width:
                best, best_width = lines, width
            return
        for end in range(start + 1, len(words) - left + 2):
            walk(end, left - 1, [*acc, " ".join(words[start:end])])

    walk(0, count, [])
    return best


def fit_name(text: str, max_width: float, sizes: tuple[float, ...], *, single_min: float = 0.0) -> tuple[list[str], float]:
    """Escolhe 1, 2 ou 3 linhas: sempre a opção com a maior letra.

    ``sizes`` traz o tamanho máximo para 1, 2 e 3 linhas. Empates ficam com
    menos linhas. ``single_min``: abaixo dessa letra, uma linha só vira duas.
    """
    clean = " ".join(str(text or "").upper().split())
    if not clean:
        return [""], sizes[0]
    best_lines, best_size = [clean], 0.0
    for index, limit in enumerate(sizes):
        lines = balanced_lines(clean, index + 1)
        if len(lines) != index + 1:
            break
        size = min(limit, max_width / max(max(text_width_em(line) for line in lines), 1e-6))
        if size > best_size * 1.04 or (index == 1 and best_size < single_min):
            best_lines, best_size = lines, size
    return best_lines, best_size


def _set_text(node: GraphicsNode | None, lines: list[str] | str, *, cx: float, cap_center: float, size: float,
              color: str | None = None) -> None:
    """Posiciona o texto pelo centro óptico e grava a fonte em pixels exatos."""
    if node is None:
        return
    rows = [lines] if isinstance(lines, str) else list(lines)
    size = max(4.0, float(size))
    advance = LINE_SPACING * size
    ink_height = CAP * size + advance * (len(rows) - 1)
    first_baseline = cap_center - ink_height / 2.0 + CAP * size
    block = LINE_BOX * size + advance * (len(rows) - 1)
    width = max(text_width_em(row) for row in rows) * size
    half = width / 2.0 + size * 0.2
    # O Qt soma o espaçamento também depois da última letra; compensa meio passo.
    shift = LETTER_SPACING * size / 2.0
    node.text = "\n".join(rows)
    node.transform.x = cx - half + shift
    node.transform.width = half * 2.0
    node.transform.y = first_baseline - ASCENT / UPM * size
    node.transform.height = block
    node.style.update({
        "font_family": FONT, "source_font_family": "Anton", "font_size": size, "font_size_unit": "px",
        "font_weight": 400, "letter_spacing": LETTER_SPACING * size, "align": "center", "v_align": "center",
        "nowrap": True, "fit_inside_box": False,
    })
    if len(rows) > 1:
        node.style["line_spacing_px"] = advance
    else:
        node.style.pop("line_spacing_px", None)
    if color is not None:
        node.style["color"] = color
    node.metadata["reference_font_ratio"] = size / max(block, 1e-6)


def slot_product(slot: SmartSlot) -> dict[str, Any]:
    """O produto como está hoje na oferta. ``original_product_snapshot`` ficava com o preço de antes de uma edição: a página que se
    rearrumava depois perdia o preço da promoção, o "no Clube", o limite e a unidade, e imprimia o preço do Clube para todo mundo."""
    now, first = slot.metadata.get("product_snapshot"), slot.metadata.get("original_product_snapshot")
    now, first = now if isinstance(now, dict) else {}, first if isinstance(first, dict) else {}
    if not now or (first and not slot.metadata.get(STYLE_KEY)):
        return copy.deepcopy(first or now)
    product = copy.deepcopy(now)
    if first and "image_asset_id" not in first:
        product.pop("image_asset_id", None)
    return product


def set_name_lines(node: GraphicsNode, text: str) -> None:
    """``node`` já está ajustado ao espaço. Aqui voltam as maiúsculas e as quebras de linha que a pessoa digitou."""
    typed, size = [" ".join(line.split()) for line in text.strip().split("\n") if line.strip()], float(node.style["font_size"])
    rows = str(node.text or "").split("\n")
    if len(typed) < 2:
        words, lines = typed[0].split(), []
        for row in rows:
            lines.append(" ".join(words[:len(row.split())]))
            words = words[len(row.split()):]
        node.text = "\n".join(lines) if not words else typed[0]
        return
    room = max(text_width_em(row) for row in rows) * size
    ink = CAP * size + LINE_SPACING * size * (len(rows) - 1)
    center = node.transform.y + ASCENT / UPM * size - CAP * size + ink / 2
    tall = size * 1.5 * len(rows) / len(typed)
    _set_text(node, typed, cx=node.transform.x + node.transform.width / 2 - LETTER_SPACING * size / 2, cap_center=center,
              size=min(size if len(typed) <= len(rows) else tall, room / max(text_width_em(row) for row in typed)))


def rescale_reference_text(node: GraphicsNode, factor: float) -> None:
    """Mantém letra e caixa proporcionais quando o slot é redimensionado."""
    if "reference_font_ratio" not in node.metadata or factor <= 0:
        return
    for key in ("font_size", "letter_spacing", "line_spacing_px"):
        if key in node.style:
            node.style[key] = float(node.style[key]) * factor


# --------------------------------------------------------------------------
# Componentes. Coordenadas relativas à largura da plaqueta de preço (321x194
# no encarte individual), ao lado do cartão e à célula da faixa.
# --------------------------------------------------------------------------
PLATE_W, PLATE_H = 321.0, 194.0
PLATE_TEXT = {  # centro x, linha de base, tamanho (px na plaqueta de 321)
    "currency": (45.5, 126.0, 63.7, 62.0),
    "integer": (151.6, 160.8, 151.0, 152.0),
    "decimal": (263.0, 82.5, 52.9, 78.0),
    "unit": (270.2, 159.7, 52.0, 86.0),
}
UNIT_RIGHT = 306.0  # margem de dentro da plaqueta


def _text_node(page: GraphicsPage, parent: str, name: str, text: str, role: BindingRole | None, z: int,
               color: str) -> GraphicsNode:
    node = GraphicsNode(kind=NodeKind.TEXT, name=name, text=text, z_index=z, binding_role=role,
                        transform=Transform(width=10, height=10), style={"color": color, "font_family": FONT},
                        metadata={"manual_item_slot_child": True, "reference_flyer": True})
    page.add_node(node, parent_id=parent)
    return node


def _rect_node(page: GraphicsPage, parent: str, name: str, rect: Rect, fill: str, radius: float, z: int,
               **metadata: Any) -> GraphicsNode:
    node = GraphicsNode(kind=NodeKind.RECT, name=name, z_index=z, locked=True,
                        transform=Transform(x=rect.x, y=rect.y, width=rect.width, height=rect.height),
                        style={"fill": fill, "stroke_width": 0,
                               "radius_ratio": radius / max(min(rect.width, rect.height), 1e-6)},
                        metadata={"manual_item_slot_child": True, "reference_flyer": True, **metadata})
    page.add_node(node, parent_id=parent)
    return node


def _create_slot(session, style: str, root_rect: Rect, image_rect: Rect, color: str, *, decorate, image_z: int,
                 name_color: str, geometry: dict[str, Any], parent_id: str | None = None) -> SmartSlot:
    page = session.page
    labels = {"card": "Cartão de oferta", "tag": "Oferta em destaque", "strip": "Item da faixa"}
    root = GraphicsNode(kind=NodeKind.GROUP, name=labels.get(style, "Oferta"),
                        transform=Transform(x=root_rect.x, y=root_rect.y, width=root_rect.width,
                                            height=root_rect.height),
                        metadata={"manual_item_slot_root": True, "preset_id": f"reference-{style}",
                                  "item_slot_version": 1, "reference_flyer": True})
    page.add_node(root, parent_id=parent_id)
    plates = decorate(root.id)
    image = GraphicsNode(kind=NodeKind.IMAGE, name="Foto do produto", z_index=image_z,
                         binding_role=BindingRole.IMAGE, visible=False, style={"fit": "contain"},
                         transform=Transform(x=image_rect.x, y=image_rect.y, width=image_rect.width,
                                             height=image_rect.height),
                         metadata={"manual_item_slot_child": True, "placeholder": True, "reference_flyer": True,
                                   "item_slot_role_area": "image"})
    page.add_node(image, parent_id=root.id)
    nodes = {
        "name": _text_node(page, root.id, "Nome", "NOME DO PRODUTO", BindingRole.NAME, 60, name_color),
        "currency": _text_node(page, root.id, "R$", "R$", BindingRole.CURRENCY, 61, WHITE),
        "integer": _text_node(page, root.id, "Preço · reais", "0", BindingRole.PRICE_REAIS, 62, WHITE),
        "decimal": _text_node(page, root.id, "Preço · centavos", ",00", BindingRole.PRICE_CENTS, 63, WHITE),
        "unit": _text_node(page, root.id, "Unidade", "CADA", BindingRole.UNIT, 64, WHITE),
    }
    info = _text_node(page, root.id, "Clube e limite", "", None, 72, WHITE)
    pill = _rect_node(page, root.id, "Selo de preço promocional", Rect(root_rect.x, root_rect.y, 10, 10), WHITE, 5, 70)
    pill_text = _text_node(page, root.id, "Preço promocional", "", None, 71, color)
    info.visible = pill.visible = pill_text.visible = False
    slot = SmartSlot(
        id=_id("slot"), name=root.name, page_id=page.id, confidence=1.0,
        node_by_role={
            BindingRole.IMAGE.value: image.id, BindingRole.NAME.value: nodes["name"].id,
            BindingRole.CURRENCY.value: nodes["currency"].id, BindingRole.PRICE_REAIS.value: nodes["integer"].id,
            BindingRole.PRICE_CENTS.value: nodes["decimal"].id, BindingRole.UNIT.value: nodes["unit"].id,
        },
        metadata={
            "source": "manual-item-slot", "manual_item_slot": True, "preset_id": f"reference-{style}",
            STYLE_KEY: style, "reference_revision": REVISION, "root_node_id": root.id,
            "role_area_nodes": {"image": image.id, "name": nodes["name"].id, "unit": nodes["unit"].id},
            "decorative_nodes": [*plates, pill.id],
            "price_block": {"currency_node": nodes["currency"].id, "integer_node": nodes["integer"].id,
                            "decimal_node": nodes["decimal"].id, "unit_node": nodes["unit"].id,
                            "combined_value": ""},
            "reference_extra": {"info": info.id, "pill": pill.id, "pill_text": pill_text.id},
            # Geometria relativa à raiz: sobrevive a mover, redimensionar e duplicar.
            "reference_geometry": geometry, "color_hex": color, "state": "empty", "product_snapshot": {},
            "price_mode": "auto", "price_variant": "one", "photo_clearance": 87,
        })
    root.metadata["item_slot_id"] = slot.id
    page.slots[slot.id] = slot
    layout_reference_slot(page, slot)
    return slot


def _rel(rect: Rect, root: Rect) -> list[float]:
    return [(rect.x - root.x) / root.width, (rect.y - root.y) / root.height,
            rect.width / root.width, rect.height / root.height]


def _abs(values: Iterable[float], root: Rect) -> Rect:
    x, y, w, h = values
    return Rect(root.x + x * root.width, root.y + y * root.height, w * root.width, h * root.height)


def create_card(session, x: float, y: float, side: float, color: str) -> SmartSlot:
    """Cartão com moldura, painel branco e plaqueta no canto."""
    k = side / 310.0
    root = Rect(x, y, 414.0 * k, 318.0 * k)
    frame = Rect(x, y, side, side)
    panel = Rect(x + 10.7 * k, y + 57.7 * k, 288.6 * k, 244.0 * k)
    plate = Rect(x + 191.0 * k, y + 183.0 * k, 223.0 * k, 135.0 * k)

    def decorate(root_id: str) -> list[str]:
        page = session.page
        return [
            _rect_node(page, root_id, "Moldura", frame, color, 50 * k, -60).id,
            _rect_node(page, root_id, "Painel branco", panel, WHITE, 51 * k, -50).id,
            _rect_node(page, root_id, "Plaqueta de preço", plate, color, 48 * k, 40).id,
        ]

    image = Rect(panel.x + 5 * k, panel.y + 8 * k, panel.width - 10 * k, panel.height - 16 * k)
    return _create_slot(session, "card", root, image, color, decorate=decorate, image_z=10, name_color=WHITE,
                        geometry={"plate": _rel(plate, root), "frame": _rel(frame, root)})


def tag_name_color(page: GraphicsPage, color: str) -> str:
    """Nome na etiqueta branca: a cor da plaqueta, a não ser que o original use outra."""
    style = CAMPAIGN_STYLE.get(str(page.metadata.get("campaign_id") or "")) or {}
    return str(style.get("tag_name") or color) if color == style.get("color") else color


def create_tag(session, x: float, y: float, width: float, color: str, image: Rect, *, image_z: int = 10) -> SmartSlot:
    """Foto livre com etiqueta branca e plaqueta: individual e destaque."""
    k = width / PLATE_W
    plate = Rect(x, y, width, PLATE_H * k)
    panel = Rect(x + 2 * k, y - 99 * k, width - 4 * k, 190 * k)
    left, top = min(image.x, plate.x), min(image.y, panel.y)
    right, bottom = max(image.right, plate.right), max(image.bottom, plate.bottom)
    root = Rect(left, top, right - left, bottom - top)

    def decorate(root_id: str) -> list[str]:
        page = session.page
        return [
            _rect_node(page, root_id, "Etiqueta branca", panel, WHITE, 45 * k, 30).id,
            _rect_node(page, root_id, "Plaqueta de preço", plate, color, 69 * k, 40).id,
        ]

    return _create_slot(session, "tag", root, image, color, decorate=decorate, image_z=image_z,
                        name_color=tag_name_color(session.page, color),
                        geometry={"plate": _rel(plate, root), "photo": _rel(image, root)})


STRIP_TOP, STRIP_BAND_Y, STRIP_BAND_H = 1010.0, 1219.0, 66.0
STRIP_PHOTO_Z = 30  # atrás da faixa de preços (35)


def strip_columns(count: int, dense: bool = False) -> tuple[list[float], list[float]]:
    """Centros das colunas e divisórias, medidos nas faixas de 4 e 5 itens."""
    if count == 5:
        return [108.0, 320.0, 532.0, 744.0, 970.0], [215.0, 427.0, 639.0, 851.0]
    if count == 4 and dense:
        return [221.0, 433.0, 645.0, 857.0], [115.0, 327.0, 539.0, 751.0, 963.0]
    if count == 4:
        return [120.0, 396.0, 682.0, 960.0], [251.0, 540.0, 829.0]
    pitch = PAGE_W / count
    return [pitch * (i + .5) for i in range(count)], [pitch * i for i in range(1, count)]


def create_strip(session, count: int, color: str, name_color: str, *, dense: bool | None = None) -> list[SmartSlot]:
    """Faixa inferior contínua: um grupo, com cada produto editável."""
    if not 2 <= count <= 6:
        raise ValueError("A faixa aceita de 2 a 6 produtos.")
    page = session.page
    dense = count >= 5 if dense is None else dense
    top = 1056.0 if dense else STRIP_TOP
    group = GraphicsNode(kind=NodeKind.GROUP, name=f"Faixa · {count} produtos",
                         transform=Transform(x=0, y=top, width=PAGE_W, height=STRIP_BAND_Y + STRIP_BAND_H - top),
                         metadata={"reference_flyer": True, "reference_strip": count})
    page.add_node(group)
    _rect_node(page, group.id, "Faixa de preços", Rect(0, STRIP_BAND_Y, PAGE_W, STRIP_BAND_H), color, 0, 35)
    centers, dividers = strip_columns(count, dense)
    for index, x in enumerate(dividers, 1):
        _rect_node(page, group.id, f"Divisória {index}",
                   Rect(x - 2, 1094 if dense else 1025, 4, 104 if dense else 172), color, 0, 8)
    edges = list(dividers) if len(dividers) > count else [0.0, *dividers, PAGE_W]
    slots = []
    for index, center in enumerate(centers):
        half = min(center - edges[index], edges[index + 1] - center) - 2
        root = Rect(center - half, top, half * 2, STRIP_BAND_Y + STRIP_BAND_H - top)
        image_top = 1088.0 if dense else 1042.0
        image = Rect(root.x + 6, image_top, root.width - 12, 1222.0 - image_top)
        slots.append(_create_slot(
            session, "strip", root, image, color, decorate=lambda _root: [], image_z=STRIP_PHOTO_Z, name_color=name_color,
            geometry={"dense": dense}, parent_id=group.id))
    return slots


# --------------------------------------------------------------------------
# Conteúdo
# --------------------------------------------------------------------------
def _is_price(value: object) -> bool:
    from .operations import _price_parts
    whole, cents = _price_parts(value)
    return bool(whole) and (whole.lstrip("-0") != "" or cents != ",00") and not whole.startswith("-")


def reference_prices(product: dict[str, Any], mode: str = "auto") -> tuple[Any, Any]:
    """(preço principal, preço promocional menor ou None).

    Havendo preço do clube diferente, ele é o principal, como nos originais.
    """
    from .operations import _price_parts
    club = next((product.get(k) for k in ("club_price", "app_price") if _is_price(product.get(k))), None)
    regular = next((product.get(k) for k in ("promotion_price", "price", "retail_price")
                    if _is_price(product.get(k))), None)
    if mode == "one":
        return (regular if regular is not None else club), None
    if club is None:
        return regular, None
    if regular is None or _price_parts(regular) == _price_parts(club):
        return club, None
    return club, regular


def layout_reference_slot(page: GraphicsPage, slot: SmartSlot) -> None:
    """Recalcula letra, posição e cor de todos os textos do slot."""
    from .slot_inks import fit, release
    release(page, slot)
    _layout_slot(page, slot)
    fit(page, slot)


def _layout_slot(page: GraphicsPage, slot: SmartSlot) -> None:
    style = str(slot.metadata.get(STYLE_KEY) or "")
    root_node = page.node(str(slot.metadata.get("root_node_id") or ""))
    if not style or root_node is None:
        return
    if style == "learned":
        from .layout_memory import layout_learned_slot
        layout_learned_slot(page, slot)
        return
    if style.startswith("grid"):
        from .grid_flyers import layout_grid_slot
        layout_grid_slot(page, slot)
        return
    root = root_node.rect.normalized()
    geometry = dict(slot.metadata.get("reference_geometry") or {})

    def role(binding: BindingRole) -> GraphicsNode | None:
        return page.node(str(slot.node_by_role.get(binding.value) or ""))

    name_node = role(BindingRole.NAME)
    values = {"currency": role(BindingRole.CURRENCY), "integer": role(BindingRole.PRICE_REAIS),
              "decimal": role(BindingRole.PRICE_CENTS), "unit": role(BindingRole.UNIT)}
    texts = {key: str(node.text or "").replace("\n", " ").strip().lstrip("/") if node else ""
             for key, node in values.items()}
    product = dict(slot.metadata.get("product_snapshot") or {})
    raw_name = str(product.get("display_name") or product.get("name") or product.get("original_name")
                   or (name_node.text if name_node else "") or "")
    extra = dict(slot.metadata.get("reference_extra") or {})
    info, pill, pill_text = (page.node(str(extra.get(key) or "")) for key in ("info", "pill", "pill_text"))
    info_value = str(slot.metadata.get("reference_info") or "")
    promo_value = str(slot.metadata.get("reference_promo") or "")

    if style == "strip":
        k = root.width and root.height / (STRIP_BAND_Y + STRIP_BAND_H - (1056.0 if geometry.get("dense") else STRIP_TOP))
        cx, dense = root.x + root.width / 2.0, bool(geometry.get("dense"))
        bottom = root.bottom
        size = 47.2 if dense else 60.0
        base = bottom - (15.1 if dense else 7.2) * k
        # Todos os elementos usam a proporção medida do preço.
        offsets = {"currency": (-.705 * size, -.238 * size if dense else -.222 * size, .417 * size),
                   "integer": (0.0, 0.0, size),
                   "decimal": (.785 * size if dense else .735 * size, -.510 * size if dense else -.518 * size, .360 * size),
                   "unit": (.755 * size, 0.0, .333 * size)}
        widths = {"integer": size * .93, "unit": size * .80, "decimal": size * .62, "currency": size * .46}
        for key, node in values.items():
            dx, dy, px = offsets[key]
            px = min(px, widths[key] / max(text_width_em(texts[key]), 1e-6)) if texts[key] else px
            if key == "unit" and texts[key]:
                # "CADA" é mais larga que "UN": começa depois do número (contado com dois algarismos, para não dançar quando o preço muda).
                em, whole = text_width_em(texts[key]), max(text_width_em(texts["integer"]), text_width_em("00"))
                start = min(size * whole, widths["integer"]) / 2 + .05 * size
                if dx - em * px / 2 < start:
                    px = min(px, max(root.width / (2 * k) - 3 - start, .2 * size) / max(em, 1e-6))
                    dx = start + em * px / 2
            _set_text(node, texts[key], cx=cx + dx * k, cap_center=base + (dy - CAP * px / 2) * k, size=px * k,
                      color=WHITE)
        lines, px = fit_legible(raw_name, lambda text: fit_name(
            text, root.width - 14 * k, (18.6, 14.5, 12.0) if dense else (23.2, 23.2, 16.0), single_min=14.6 if dense else 0.0))
        if not dense and len(lines) == 1 and text_width_em(lines[0]) * px > root.width * .62:
            lines, px = fit_name(raw_name, root.width * .62, (0.0, 23.2, 18.0), single_min=23.0)
        rows = len(lines)
        center = bottom - (1285.0 - 1071.0) * k if dense else (
            bottom - (1285.0 - 1034.0) * k - CAP * px / 2 + (LINE_SPACING * px) * (rows - 1) / 2)
        _set_text(name_node, lines, cx=cx, cap_center=center, size=px)
        plate = Rect(root.x, bottom - STRIP_BAND_H * k, root.width, STRIP_BAND_H * k)
        free = Rect(root.x, plate.y, root.width, 0)
        if promo_value:
            # Plaquinha à direita, em cima da barra, e "NO CLUBE SR" em pé ao lado do preço.
            width = 79.0 * size / 47.2 * k
            x = min(cx + 62.5 * size / 47.2 * k - width / 2, root.right - width - 2 * k)
            second = show_second_price(page, slot, promo_value, x=x, y=plate.y - .57 * width, width=width, z_index=34)
            free = Rect(root.x, plate.y, second.x - root.x, 0)
            if info is not None:
                info.visible = True
                _set_text(info, "NO CLUBE SR", cx=second.x + width / 2, cap_center=plate.y + 33 * k, size=11.5 * k,
                          color=WHITE)
                info.transform.rotation = 90.0
        else:
            hide_second_price(page, slot)
            if info is not None:
                info.visible = False
        _layout_pill(pill, pill_text, info_value, cx=free.x + free.width / 2, cy=plate.y - 6 * k,
                     max_width=free.width - 6 * k, size=12.5 * k, color=str(slot.metadata.get("color_hex") or "#000000"))
        return

    plate = _abs(geometry.get("plate") or (0, 0, 1, 1), root)
    k = plate.width / PLATE_W
    squeeze, lift = (.88, -10.0) if info_value else (1.0, 0.0)
    for key, node in values.items():
        cx, base, size, max_width = PLATE_TEXT[key]
        px = size * squeeze
        if texts[key]:
            em = max(text_width_em(texts[key]), 1e-6)
            px = min(px, max_width / em)
            if key == "unit" and cx + em * px / 2 > UNIT_RIGHT:
                # "À LATA", "CADA": encosta na margem de dentro, sem invadir o preço nem a borda.
                # O número conta como dois algarismos: a palavra sai igual em todas as plaquetas e não dança quando o preço muda.
                whole = values["integer"]
                size_int, limit_int = PLATE_TEXT["integer"][2:]
                width_int = min(size_int * squeeze * max(text_width_em(texts["integer"]), text_width_em("00")), limit_int) if whole else 0.0
                px = min(px, (UNIT_RIGHT - PLATE_TEXT["integer"][0] - width_int / 2 - 5.0) / em)
                cx = UNIT_RIGHT - em * px / 2
        anchor = base - CAP * size / 2
        cy = PLATE_H / 2 + (anchor - PLATE_H / 2) * squeeze + lift
        _set_text(node, texts[key], cx=plate.x + cx * k, cap_center=plate.y + cy * k, size=px * k, color=WHITE)
    if info is not None:
        label = " · ".join(part for part in ("NO CLUBE SR" if promo_value else "", info_value) if part)
        info.visible = bool(label)
        if label:
            px = min(24.0 if promo_value else 22.0, 252.0 / max(text_width_em(label), 1e-6))
            info.transform.rotation = 0.0
            _set_text(info, label, cx=plate.x + plate.width / 2, cap_center=plate.y + (174 if info_value else 177) * k,
                      size=px * k, color=WHITE)
    _layout_pill(pill, pill_text, "", cx=0, cy=0, max_width=1, size=1, color=WHITE)
    if not promo_value:
        hide_second_price(page, slot)
    elif style == "card":
        # Em cima da plaqueta, saindo pela lateral do cartão.
        show_second_price(page, slot, promo_value, x=plate.x + 130 * k, y=plate.y - 84.5 * k, width=143 * k, z_index=39)
    else:
        # No destaque, ao lado da plaqueta, alinhada embaixo: em cima fica o nome.
        x = plate.x - 137 * k
        if x < 6:
            x = plate.right - 14 * k
        show_second_price(page, slot, promo_value, x=x, y=plate.y + 98 * k, width=165 * k, z_index=39)

    if style == "card":
        frame = _abs(geometry.get("frame") or (0, 0, 1, 1), root)
        side = frame.width

        def header(text: str) -> tuple[list[str], float]:
            # O cabeçalho tem 57,7 de 310: o bloco do nome nunca encosta no painel branco.
            found, size = fit_name(text, side * .79, (side * .135, side * .083, side * .058), single_min=side * .095)
            return found, min(size, side * .150 / (CAP + LINE_SPACING * (len(found) - 1)))

        lines, px = fit_legible(raw_name, header)
        rows = len(lines)
        _set_text(name_node, lines, cx=frame.x + side * .5,
                  cap_center=frame.y + side * (.101 if rows == 1 else .098), size=px)
    else:
        lines, px = fit_name(raw_name, plate.width * .90, (plate.width * .184, plate.width * .127, plate.width * .085))
        _set_text(name_node, lines, cx=plate.x + plate.width * .5, cap_center=plate.y - 47 * k, size=px)


def _layout_pill(pill, pill_text, text: str, *, cx: float, cy: float, max_width: float, size: float, color: str) -> None:
    if pill is None or pill_text is None:
        return
    pill.visible = pill_text.visible = bool(text)
    if not text:
        pill_text.text = ""
        return
    px = min(size, (max_width - size) / max(text_width_em(text), 1e-6))
    width, height = text_width_em(text) * px + px, px * 1.45
    pill.transform.x, pill.transform.y = cx - width / 2, cy - height / 2
    pill.transform.width, pill.transform.height = width, height
    pill.style["radius_ratio"] = .42
    _set_text(pill_text, text, cx=cx, cap_center=cy, size=px, color=color)


def has_photo(node: GraphicsNode) -> bool:
    return bool(node.asset_id or node.metadata.get("bound_image_source"))


def is_reference_slot(slot: SmartSlot | None) -> bool:
    return bool(slot and slot.metadata.get(STYLE_KEY))


def bind_reference_product(session, slot_id: str, product: dict[str, Any], *, typed: dict[str, str] | None = None) -> bool:
    """Preenche o slot sem perder preço do clube, limite por CPF ou unidade. ``typed``: o nome e a unidade escritos na mão."""
    from .item_slots import _embed_local_product_image, refresh_item_slot_metadata
    from .legacy_image_bank_bridge import complete_product_image
    from .operations import _price_parts

    slot = session.page.slots.get(str(slot_id))
    if not is_reference_slot(slot) or slot.locked:
        return False
    page = session.page
    same_product = bool(slot.product_id) and slot.product_id == str(product.get("id") or product.get("product_id") or "")
    try:
        product = complete_product_image(product)
    except (OSError, ValueError):
        product = dict(product)
    payload = _embed_local_product_image(session.document, product)
    with session.transaction("Preencher produto"):
        slot.product_id = str(product.get("id") or product.get("product_id") or "")
        if typed is not None or not same_product:
            slot.metadata.pop(TYPED, None)
            if typed:
                slot.metadata[TYPED] = dict(typed)
        elif slot.metadata.get(TYPED):  # o preço que chega aqui vale mais do que o digitado antes em cima do cartão
            slot.metadata[TYPED] = {key: value for key, value in slot.metadata[TYPED].items() if key != "price"}
        slot.metadata["product_snapshot"] = copy.deepcopy(payload)
        slot.metadata["original_product_snapshot"] = copy.deepcopy(product)
        refresh_reference_content(page, slot)
        _put_photo(session, page, slot, payload, same_product)
        refresh_item_slot_metadata(page, slot)
        whole, _cents = _price_parts(reference_prices(product, str(slot.metadata.get("price_mode") or "auto"))[0])
        slot.metadata["price_missing"] = not whole
    return True


def _put_photo(session, page: GraphicsPage, slot: SmartSlot, payload: dict[str, Any], same_product: bool) -> None:
    image = page.node(str(slot.node_by_role.get(BindingRole.IMAGE.value) or ""))
    if image is not None:
        source = str(payload.get("image_path") or payload.get("image") or "")
        asset = str(payload.get("image_asset_id") or "")
        origin = f"{source}|{asset}"
        # Só mudou preço ou nome: a foto trocada, cortada ou sem fundo pelo usuário fica como está.
        kept = same_product and image.metadata.get("product_image_origin") == origin and has_photo(image)
        image.metadata["product_image_origin"] = origin
        if kept:
            from .photo_clearance import place_product_photo
            place_product_photo(session.document, page, slot, force=False)
        elif source or asset or not same_product:
            image.metadata.pop("manual_crop", None)
            image.asset_id = asset
            image.metadata.pop("bound_image_source", None)
            if source:
                image.metadata["bound_image_source"] = source
            image.style.update({"fit": "contain", "zoom": 1.0, "focus_x": .5, "focus_y": .5})
            from .image_autofit import fitted_product_source, product_content_crop
            crop = product_content_crop(fitted_product_source(session.document, image))
            if crop:
                image.style["crop"] = crop
            else:
                image.style.pop("crop", None)
            flexible = str(slot.metadata.get(STYLE_KEY) or "") not in {"card", "tag", "strip"}
            if flexible or has_photo(image):
                from .photo_clearance import place_product_photo
                place_product_photo(session.document, page, slot, force=not same_product)
        has_image = has_photo(image)
        image.visible = has_image
        image.metadata["placeholder"] = not has_image


def change_offer_photo(session, page: GraphicsPage, slot: SmartSlot, source: str) -> bool:
    """A foto do produto mudou depois de ele estar na página: só a foto troca. A que foi posta à mão na página continua."""
    from .item_slots import _embed_local_product_image, refresh_item_slot_metadata
    image = page.node(str(slot.node_by_role.get(BindingRole.IMAGE.value) or ""))
    if image is None or slot.locked or not is_reference_slot(slot) or (has_photo(image) and image.metadata.get("manual_image_override")):
        return False
    before = (image.asset_id, image.metadata.get("bound_image_source"))
    with session.transaction("Foto do produto"):
        for key in ("product_snapshot", "original_product_snapshot"):
            if isinstance(slot.metadata.get(key), dict):
                slot.metadata[key] = {**{name: value for name, value in slot.metadata[key].items() if name not in PHOTO_FIELDS}, "image_path": source, "image": source}
        payload = _embed_local_product_image(session.document, slot.metadata["product_snapshot"])
        slot.metadata["product_snapshot"] = payload
        _put_photo(session, page, slot, payload, True)
        refresh_item_slot_metadata(page, slot)
    return before != (image.asset_id, image.metadata.get("bound_image_source"))


def release_reference_slot(session, page: GraphicsPage, slot: SmartSlot) -> None:
    """Deixa o slot vazio, pronto para receber outro produto."""
    slot.product_id = ""
    for key in ("product_snapshot", "original_product_snapshot", TYPED):
        slot.metadata.pop(key, None)
    refresh_reference_content(page, slot)
    for role in (BindingRole.NAME, BindingRole.UNIT):
        node = page.node(str(slot.node_by_role.get(role.value) or ""))
        if node is not None:
            node.text = ""
    image = page.node(str(slot.node_by_role.get(BindingRole.IMAGE.value) or ""))
    if image is not None:
        image.asset_id = ""
        for key in ("bound_image_source", "product_image_origin", "manual_crop", "manual_image_override"):
            image.metadata.pop(key, None)
        image.style.pop("crop", None)
        image.visible = False
        image.metadata["placeholder"] = True
    slot.metadata["price_missing"] = False


def refresh_reference_content(page: GraphicsPage, slot: SmartSlot) -> None:
    """Reescreve textos a partir do produto vinculado e refaz o layout. O nome e a unidade escritos na própria página continuam."""
    from .operations import _price_parts

    typed = slot.metadata.get(TYPED) or {}
    kept = slot.metadata.get("product_snapshot")
    if typed and isinstance(kept, dict):
        words = " ".join(str(typed.get("name") or "").split())
        slot.metadata["product_snapshot"] = {**kept, **({"name": words, "display_name": words} if words else {}),
                                             **({"unit": typed["unit"]} if typed.get("unit") else {})}
    product = dict(slot.metadata.get("product_snapshot") or {})
    main, promo = reference_prices(product, str(slot.metadata.get("price_mode") or "auto"))
    whole, cents = _price_parts(main)
    unit = str(product.get("unit") or "UN").strip().upper().lstrip("/") or "UN"
    for binding, value in ((BindingRole.CURRENCY, "R$" if whole else ""), (BindingRole.PRICE_REAIS, whole),
                           (BindingRole.PRICE_CENTS, cents), (BindingRole.UNIT, unit_word(unit) if whole else "")):
        node = page.node(str(slot.node_by_role.get(binding.value) or ""))
        if node is not None:
            node.text = value
            node.visible = True
    limit = re.sub(r"\.0+$", "", str(product.get("cpf_limit") or product.get("limit") or "").strip())
    # "6CX" já traz a medida: não vira "6CX UN".
    boxed = re.fullmatch(r"(\d+)\s*([A-Za-z]{2,})\.?", limit)
    amount = f"{boxed[1]} {boxed[2].upper()}" if boxed else f"{limit} {unit_code(unit)}"
    slot.metadata["reference_info"] = f"LIMITE {amount} POR CPF" if limit and limit != "0" else ""
    slot.metadata["reference_promo"] = "".join(_price_parts(promo)) if promo is not None else ""
    slot.metadata["price_variant"] = "two" if promo is not None else "one"
    layout_reference_slot(page, slot)
    if typed and isinstance(kept, dict):
        slot.metadata["product_snapshot"] = kept
        name = page.node(str(slot.node_by_role.get(BindingRole.NAME.value) or ""))
        if typed.get("name") and name is not None:
            set_name_lines(name, str(typed["name"]))
    from .hand_changes import again
    again(page, slot)  # a cor escolhida na mão voltava à da campanha quando o preço mudava


# --------------------------------------------------------------------------
# Página: fundo, selo, data e cidade
# --------------------------------------------------------------------------
def city_key(value: object) -> str:
    text = str(value or "").strip().lower().replace(" ", "-").replace("_", "-")
    return text if text in CITIES else "nova-ponte"


def _page_text(page: GraphicsPage, key: str, name: str, z: int) -> GraphicsNode:
    node = page.node(str(page.metadata.get(key) or ""))
    if node is None:
        node = GraphicsNode(kind=NodeKind.TEXT, name=name, z_index=z, transform=Transform(width=10, height=10),
                            metadata={"reference_flyer": True})
        page.add_node(node)
        page.metadata[key] = node.id
    return node


def set_reference_city(page: GraphicsPage, city: str) -> None:
    if page.metadata.get("layout_memory"):
        from .layout_memory import set_learned_city
        set_learned_city(page, city)
        return
    key = city_key(city)
    node = _page_text(page, "campaign_city_node", "Cidade da oferta", 111)
    sx = page.width / PAGE_W
    text = f"( OFERTAS VÁLIDAS SOMENTE PARA {CITIES[key]} )"
    _set_text(node, text, cx=540 * sx, cap_center=1323.6 * sx, size=31.6 * sx,
              color=CAMPAIGN_STYLE.get(str(page.metadata.get("campaign_id") or ""), {}).get("footer", GOLD))
    from .flyer_colors import paint_city
    paint_city(page, node)
    page.metadata["campaign_city"] = key


def set_reference_date(page: GraphicsPage, text: str) -> None:
    if page.metadata.get("layout_memory"):
        from .layout_memory import set_learned_date
        set_learned_date(page, text)
        return
    node = _page_text(page, "campaign_date_node", "Data da promoção", 110)
    sx = page.width / PAGE_W
    own = next((asset["date"] for asset in reference_campaign_assets()
                if asset["id"] == page.metadata.get("campaign_background_asset") and "date" in asset), {})
    node.text = str(text or "")
    node.transform.x, node.transform.y = 106 * sx, 354.2 * sx
    node.transform.width, node.transform.height = 170 * sx, 18 * sx
    size = (13.0 if len(node.text) <= 10 else 10.6) * sx
    node.style.update({"font_family": DATE_FONT, "font_size": size, "font_size_unit": "px", "font_weight": 400,
                       "color": WHITE, "align": "center", "v_align": "center", "nowrap": True,
                       "single_line": True, "fit_inside_box": False})
    node.metadata["campaign_date"] = True
    from .date_plate import show_date
    if own:  # fundo com a validade em outro lugar
        show_date(page, node, node.text, key=f"{page.metadata['campaign_background_asset']}", cx=own["cx"], cy=own["cy"],
                  rotation=own["rot"], color=own["color"])
    else:
        show_date(page, node, node.text, key=str(page.metadata.get("campaign_id") or ""), cx=191.0, cy=363.2)
    page.metadata["campaign_date_display"] = node.text


def _asset(document, record: dict) -> str:
    for existing in document.assets.values():
        if existing.sha256 == record["sha256"] and existing.kind == "image":
            return existing.id
    asset = AssetRef(kind="image", source=record["path"], mime="image/webp", sha256=record["sha256"])
    document.add_asset(asset)
    return asset.id


def apply_reference_art(session, campaign_id: str, *, city: str, date: str = "", multi: bool = False,
                        figure: str = "") -> None:
    """``figure``: "cover" na capa, "single" na página de um produto; vazio não leva o personagem."""
    page = session.page
    style = CAMPAIGN_STYLE[campaign_id]
    scale = page.width / PAGE_W
    if figure and _campaign_asset(campaign_id, "figure") is None:
        figure = ""
    # Personagem de corpo inteiro: a página de um produto usa sempre o fundo feito para ele.
    front = figure == "single" and (_campaign_asset(campaign_id, "figure-single") or {}).get("place") == "front"
    # Com personagem, selo e personagem ficam atrás das ofertas, como no original.
    labels = {"background": "Fundo", "seal": "Selo", "figure": "Personagem"}
    for kind, z in (("background", -950), ("seal", -80 if figure else 20), *((("figure", -70),) if figure else ())):
        record = _campaign_asset(campaign_id, kind)
        if kind == "background" and (multi and not front or figure == "cover"):
            record = _campaign_asset(campaign_id, "background-figure" if figure == "cover" else "background-multi") or record
        if kind == "figure" and figure == "single":
            record = _campaign_asset(campaign_id, "figure-single") or record
        if record is None:
            if kind == "background":
                raise ValueError("Arte original da campanha não está disponível na instalação.")
            continue
        # Na capa, o selo pode ficar em outra altura.
        rect = record.get("cover_rect") if figure == "cover" else None
        x, y, w, h = (float(v) * scale for v in rect or record["rect"])
        node = GraphicsNode(kind=NodeKind.IMAGE, name=f"{style['label']} · {labels[kind]}",
                            z_index=z, locked=kind == "background", asset_id=_asset(session.document, record),
                            transform=Transform(x=x, y=y, width=w, height=h), style={"fit": "fill"},
                            metadata={"campaign_art": kind, "campaign_id": campaign_id, "reference_flyer": True})
        page.add_node(node)
        page.metadata[f"campaign_{kind}_node"] = node.id
        page.metadata[f"campaign_{kind}_asset"] = record["id"]
    page.metadata.update({"campaign_id": campaign_id, "reference_flyer": REVISION, "slot_theme": style["color"],
                          "slot_theme_color": style["color"]})
    set_reference_city(page, city)
    set_reference_date(page, date)
    from .date_label import show_label
    show_label(session.document, page)


# --------------------------------------------------------------------------
# Layouts por quantidade de produtos
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class ReferenceLayout:
    """``tags``: (x, y, largura, área da foto); ``cards``: (x, y, lado)."""

    tags: tuple = ()
    cards: tuple = ()
    strip: int = 0
    dense: bool | None = None
    source: str = ""
    figure_y: float | None = None  # altura do personagem nesta quantidade, quando ele muda de lugar

    @property
    def count(self) -> int:
        return len(self.tags) + len(self.cards) + self.strip


_ROW_A = ((30.0, 445.5, 310.0), (461.7, 544.0, 213.5), (764.7, 542.0, 213.5))
_ROW_B = ((30.0, 786.5, 247.8), (374.7, 786.5, 247.8), (719.0, 786.5, 247.8))
_HERO7 = (410.5, 826.0, 233.5, (40.0, 505.0, 560.0, 440.0))

LAYOUTS: dict[int, ReferenceLayout] = {
    1: ReferenceLayout(tags=((724.0, 1072.0, 321.0, (50.0, 560.0, 930.0, 700.0)),), source="original"),
    2: ReferenceLayout(tags=((38.0, 561.0, 246.5, (105.0, 690.0, 420.0, 400.0)),
                             (805.0, 703.0, 246.5, (440.0, 830.0, 630.0, 455.0))), source="original"),
    3: ReferenceLayout(tags=((330.5, 1087.0, 278.0, (28.0, 600.0, 590.0, 520.0)),),
                       cards=((635.0, 606.0, 312.0), (635.0, 941.0, 312.0)), source="original"),
    4: ReferenceLayout(tags=((394.0, 1096.0, 276.0, (40.0, 495.0, 560.0, 780.0)),),
                       cards=((722.0, 547.0, 229.0), (722.0, 794.0, 229.0), (722.0, 1043.0, 229.0)), source="original"),
    # Cinco ou seis cartões em duas fileiras deixavam a página vazia: usa destaque com faixa, como o original de 7.
    5: ReferenceLayout(tags=(_HERO7,), cards=((672.0, 610.0, 285.0),), strip=3, source="derivado"),
    6: ReferenceLayout(tags=(_HERO7,), cards=((693.0, 537.5, 217.8), (693.0, 772.0, 217.8)), strip=3, source="derivado"),
    7: ReferenceLayout(tags=(_HERO7,), cards=((693.0, 537.5, 217.8), (693.0, 772.0, 217.8)), strip=4, source="original"),
    8: ReferenceLayout(tags=(_HERO7,), cards=((693.0, 537.5, 217.8), (693.0, 772.0, 217.8)), strip=5, source="derivado"),
    9: ReferenceLayout(tags=((307.0, 824.0, 189.0, (36.0, 560.0, 440.0, 350.0)),),
                       cards=((518.0, 548.0, 197.7), (791.0, 548.0, 197.7), (518.0, 761.0, 197.7), (791.0, 761.0, 197.7)),
                       strip=4, source="original"),
    10: ReferenceLayout(cards=(*_ROW_A, *_ROW_B), strip=4, dense=True, source="original"),
    11: ReferenceLayout(cards=(*_ROW_A, *_ROW_B), strip=5, source="original"),
}


# Página com personagem à direita: as ofertas ficam na parte livre e só a barra ocupa a largura toda.
# A de 8 é a capa original da Quarta Café com Pão de Natal; as outras seguem a mesma composição.
_COVER_TAG = (293.0, 826.0, 224.0, (40.0, 495.0, 385.0, 450.0))
_COVER_CARDS = ((545.0, 537.5, 212.0), (545.0, 772.0, 212.0))
_COVER_ROWS = tuple((x, y, 192.0) for y in (580.0, 806.0) for x in (30.0, 306.0, 582.0))
FIGURE_LAYOUTS: dict[int, ReferenceLayout] = {
    1: LAYOUTS[1],
    2: ReferenceLayout(tags=((452.0, 650.0, 246.5, (50.0, 520.0, 430.0, 350.0)),
                             (672.0, 1112.0, 246.5, (230.0, 890.0, 520.0, 390.0))), source="derivado"),
    3: ReferenceLayout(tags=((250.0, 1087.0, 270.0, (28.0, 540.0, 480.0, 590.0)),),
                       cards=((545.0, 640.0, 222.0), (545.0, 940.0, 222.0)), source="derivado"),
    4: ReferenceLayout(tags=((250.0, 1096.0, 270.0, (28.0, 500.0, 480.0, 700.0)),),
                       cards=((545.0, 547.0, 222.0), (545.0, 796.0, 222.0), (545.0, 1045.0, 222.0)), source="derivado"),
    5: ReferenceLayout(tags=(_COVER_TAG,), cards=((545.0, 655.0, 222.0),), strip=3, source="derivado"),
    6: ReferenceLayout(tags=(_COVER_TAG,), cards=_COVER_CARDS, strip=3, source="derivado"),
    7: ReferenceLayout(tags=(_COVER_TAG,), cards=_COVER_CARDS, strip=4, source="derivado"),
    8: ReferenceLayout(tags=((293.0, 856.0, 224.0, (50.0, 510.0, 385.0, 490.0)),),
                       cards=((545.0, 545.0, 222.0), (548.0, 793.0, 222.0)), strip=5, source="original"),
    9: ReferenceLayout(tags=((180.0, 850.0, 170.0, (24.0, 540.0, 320.0, 390.0)),),
                       cards=tuple((x, y, 174.0) for y in (560.0, 772.0) for x in (366.0, 612.0)),
                       strip=4, source="derivado"),
    10: ReferenceLayout(cards=_COVER_ROWS, strip=4, dense=True, source="derivado"),
    11: ReferenceLayout(cards=_COVER_ROWS, strip=5, source="derivado"),
}


# Personagem no canto de baixo, à direita: cartões em cima, na largura toda, e o destaque ao lado dele.
# A de 3 é a capa original do Natal de Ofertas. Não há barra: ela passaria por cima do personagem.
_CORNER_THREE = tuple((x, 545.0, 200.0) for x in (30.0, 392.0, 754.0))
_CORNER_FOUR = tuple((x, 552.0, 176.0) for x in (24.0, 290.0, 556.0, 822.0))
_CORNER_GRID = tuple((x, y, 190.0) for y in (800.0, 1040.0) for x in (30.0, 303.0))
_CORNER_SMALL = tuple((x, y, 163.0) for y in (772.0, 945.0, 1118.0) for x in (45.0, 300.0))
_CORNER_TAG = (326.0, 1136.0, 193.0, (50.0, 800.0, 380.0, 490.0))
CORNER_LAYOUTS: dict[int, ReferenceLayout] = {
    1: LAYOUTS[1],
    2: ReferenceLayout(tags=((326.0, 1100.0, 230.0, (30.0, 560.0, 480.0, 700.0)),), cards=((640.0, 545.0, 200.0),),
                       source="derivado"),
    3: ReferenceLayout(tags=(_CORNER_TAG,), cards=((58.0, 542.0, 246.0), (400.0, 542.0, 246.0)), source="original"),
    4: ReferenceLayout(tags=(_CORNER_TAG,), cards=_CORNER_THREE, source="derivado"),
    5: ReferenceLayout(tags=((130.0, 1163.0, 165.0, (30.0, 800.0, 260.0, 350.0)),
                             (405.0, 1163.0, 165.0, (305.0, 800.0, 260.0, 350.0))), cards=_CORNER_THREE, source="derivado"),
    6: ReferenceLayout(cards=((58.0, 542.0, 230.0), (400.0, 542.0, 230.0), *_CORNER_GRID), source="derivado"),
    7: ReferenceLayout(cards=(*_CORNER_THREE, *_CORNER_GRID), source="derivado"),
    8: ReferenceLayout(cards=(*_CORNER_FOUR, *_CORNER_GRID), source="derivado"),
    9: ReferenceLayout(cards=(*_CORNER_THREE, *_CORNER_SMALL), source="derivado"),
    10: ReferenceLayout(cards=(*_CORNER_FOUR, *_CORNER_SMALL), source="derivado"),
}


# Personagem espiando na beirada direita (Açougue de Natal): os cartões vão até quase a borda.
EDGE_LAYOUTS: dict[int, ReferenceLayout] = {
    2: ReferenceLayout(cards=((40.0, 552.0, 345.0), (400.0, 920.0, 345.0)), source="derivado"),
    3: ReferenceLayout(cards=((150.0, 548.0, 400.0), (40.0, 982.0, 290.0), (478.0, 982.0, 290.0)), source="derivado"),
    4: ReferenceLayout(cards=tuple((x, y, 305.0) for y in (580.0, 935.0) for x in (40.0, 470.0)), source="derivado"),
    5: ReferenceLayout(cards=((40.0, 605.0, 305.0), (470.0, 605.0, 305.0)), strip=3, source="derivado"),
    6: ReferenceLayout(cards=((63.0, 556.0, 400.0), (609.0, 545.0, 210.0), (609.0, 768.0, 210.0)), strip=3, source="derivado"),
    7: ReferenceLayout(cards=((63.0, 556.0, 400.0), (609.0, 545.0, 210.0), (609.0, 768.0, 210.0)), strip=4, source="derivado"),
    8: ReferenceLayout(cards=((63.0, 572.0, 400.0), (610.0, 553.0, 214.0), (608.0, 781.0, 214.0)), strip=5, source="original"),
    9: ReferenceLayout(cards=tuple((x, y, 214.0) for y in (553.0, 781.0) for x in (110.0, 540.0)), strip=5, source="derivado"),
    10: FIGURE_LAYOUTS[10],
    11: FIGURE_LAYOUTS[11],
}
# O mesmo personagem na beirada, com a oferta principal solta sobre a arte (Quinta Filé de Natal). A de 8 é a capa original.
_PEEK_TAG = (341.0, 844.0, 246.0, (38.0, 540.0, 530.0, 400.0))
_PEEK_CARDS = ((610.0, 553.0, 214.0), (608.0, 781.0, 214.0))
PEEK_LAYOUTS: dict[int, ReferenceLayout] = {
    1: LAYOUTS[1],
    2: ReferenceLayout(tags=((520.0, 660.0, 265.0, (50.0, 535.0, 500.0, 370.0)),
                             (700.0, 1112.0, 265.0, (190.0, 930.0, 560.0, 355.0))), source="derivado"),
    3: ReferenceLayout(tags=((295.0, 1087.0, 280.0, (28.0, 550.0, 530.0, 580.0)),),
                       cards=((610.0, 610.0, 214.0), (610.0, 930.0, 214.0)), source="derivado"),
    4: ReferenceLayout(tags=((295.0, 1096.0, 280.0, (28.0, 530.0, 530.0, 680.0)),),
                       cards=((610.0, 553.0, 214.0), (610.0, 800.0, 214.0), (610.0, 1047.0, 214.0)), source="derivado"),
    5: ReferenceLayout(tags=(_PEEK_TAG,), cards=((610.0, 665.0, 214.0),), strip=3, source="derivado"),
    6: ReferenceLayout(tags=(_PEEK_TAG,), cards=_PEEK_CARDS, strip=3, source="derivado"),
    7: ReferenceLayout(tags=(_PEEK_TAG,), cards=_PEEK_CARDS, strip=4, source="derivado"),
    8: ReferenceLayout(tags=(_PEEK_TAG,), cards=_PEEK_CARDS, strip=5, source="original"),
    9: EDGE_LAYOUTS[9],
    10: FIGURE_LAYOUTS[10],
    11: FIGURE_LAYOUTS[11],
}
# Papai Noel grande no canto direito (Hortifruti de Natal): embaixo na capa de 3 e na de um produto; com a barra, ele sobe.
_LOW = 494.21
LOW_LAYOUTS: dict[int, ReferenceLayout] = {
    1: ReferenceLayout(tags=((724.0, 1072.0, 321.0, (40.0, 520.0, 785.0, 750.0)),), source="original"),  # a foto não chega ao rosto
    2: ReferenceLayout(tags=((488.0, 640.0, 280.0, (34.0, 470.0, 560.0, 400.0)),
                             (500.0, 1105.0, 280.0, (34.0, 900.0, 560.0, 385.0))), figure_y=_LOW, source="derivado"),
    3: ReferenceLayout(tags=((486.0, 691.8, 287.3, (34.0, 480.0, 600.0, 410.0)),),
                       cards=((121.1, 915.1, 285.9), (487.4, 915.1, 285.9)), figure_y=_LOW, source="original"),
    4: ReferenceLayout(tags=((486.0, 691.8, 287.3, (34.0, 480.0, 600.0, 430.0)),),
                       cards=((22.0, 965.0, 194.0), (284.0, 965.0, 194.0), (546.0, 965.0, 194.0)), figure_y=_LOW, source="derivado"),
    **{count: FIGURE_LAYOUTS[count] for count in range(5, 12)},
}
# Personagem de corpo inteiro atrás da oferta: só a página de um produto, com o preço embaixo dele.
FRONT_LAYOUTS: dict[int, ReferenceLayout] = {
    1: ReferenceLayout(tags=((62.0, 1019.0, 290.0, (408.0, 850.0, 610.0, 400.0)),), source="original"),
}


def page_layouts(page: GraphicsPage) -> dict[int, ReferenceLayout]:
    """Medidas do padrão SR que valem para a página: com personagem, as que deixam o lugar dele livre."""
    from .flyer_figures import figure_place
    return {"": LAYOUTS, "side": FIGURE_LAYOUTS, "corner": CORNER_LAYOUTS, "edge": EDGE_LAYOUTS,
            "peek": PEEK_LAYOUTS, "low": LOW_LAYOUTS, "front": FRONT_LAYOUTS}[figure_place(page)]


def _loosen(page: GraphicsPage, slot: SmartSlot, name_color: str) -> None:
    """Nome e preço direto sobre a arte: as plaquetas continuam no lugar, transparentes."""
    for node_id in slot.metadata["decorative_nodes"]:
        node = page.node(node_id)
        if node is not None and node.name in {"Etiqueta branca", "Plaqueta de preço"}:
            node.opacity = 0.0
    page.node(slot.node_by_role[BindingRole.NAME.value]).style["color"] = name_color


def _move_figure(page: GraphicsPage, y: float | None) -> None:
    """Altura do personagem para esta quantidade; sem altura própria, a da peça."""
    record = next((item for item in reference_campaign_assets() if item["id"] == page.metadata.get("campaign_figure_asset")), None)
    node = page.node(str(page.metadata.get("campaign_figure_node") or ""))
    if record is not None and node is not None:
        node.transform.y = (float(record["rect"][1]) if y is None else y) * page.width / PAGE_W


def build_reference_slots(session, count: int, campaign_id: str) -> list[SmartSlot]:
    layout = page_layouts(session.page)[count]
    style = CAMPAIGN_STYLE[campaign_id]
    color = style["color"]
    if layout.figure_y is not None or page_layouts(session.page) is LOW_LAYOUTS:
        _move_figure(session.page, layout.figure_y)
    slots: list[SmartSlot] = []
    for index, (x, y, width, image) in enumerate(layout.tags):
        slots.append(create_tag(session, x, y, width, color, Rect(*image), image_z=10 + index))
        if layout is FRONT_LAYOUTS.get(1):
            _loosen(session.page, slots[-1], str(style.get("loose_name") or WHITE))
    for x, y, side in layout.cards:
        slots.append(create_card(session, x, y, side, color))
    if layout.strip:
        slots.extend(create_strip(session, layout.strip, color, style["strip_name"], dense=layout.dense))
    return slots


def _tokens(value: object) -> list[str]:
    import unicodedata
    text = unicodedata.normalize("NFKD", str(value or "").casefold())
    return re.findall(r"[a-z]+", "".join(c for c in text if not unicodedata.combining(c)))


_FILE_HINTS = (
    # Campanhas da memória de layouts vêm antes: "semana da limpeza" não é fim de semana.
    ({"limpeza"}, "ofertas-limpeza"), ({"natal"}, "natal-economia"), ({"gelada"}, "hora-da-gelada"),
    ({"premiado"}, "acougue-premiado"), ({"relampago"}, "oferta-relampago"),
    ({"economia"}, "ofertas-economia"), ({"baby", "bebe"}, "ofertas-baby"), ({"aniversario"}, "aniversario"),
    ({"rodeio"}, "rodeio"), ({"copa", "selecao"}, "selecao-ofertas"), ({"bebidas", "cerveja", "cervejas"}, "ofertas-bebidas"),
    ({"consumidor"}, "dia-do-consumidor"), ({"black"}, "black-friday"), ({"pais"}, "dia-dos-pais"), ({"show"}, "show-de-ofertas"),
    ({"fome", "lanchonete", "lanche", "lanches"}, "bateu-a-fome-novo"), ({"tabua"}, "acougue-tabua"), ({"madeira"}, "oferta-especial"),
    ({"aulas", "escolar"}, "volta-as-aulas"), ({"pascoa"}, "pascoa"), ({"pescado", "pescados", "peixaria"}, "pescados"),
    ({"ano", "reveillon"}, "ano-novo"),
    ({"fds", "domingo", "sabado", "sextou"}, "ofertas-fim-de-semana"), ({"especial", "especiais", "semana"}, "ofertas-especiais"),
    ({"terca", "hortifruti", "verde"}, "terca-verde"), ({"quarta", "quartou", "cafe"}, "quarta-cafe"),
    ({"quinta", "quintou"}, "quinta-file"), ({"churrasco"}, "ofertas-churrasco"), ({"acougue", "carnes"}, "ofertas-acougue"),
    ({"file"}, "quinta-file"),
)
_NEW_YEAR_HINTS = (
    ({"gelada"}, "hora-da-gelada"),
    ({"limpeza"}, "ofertas-limpeza"), ({"terca", "hortifruti", "verde"}, "terca-verde"), ({"quarta", "cafe"}, "quarta-cafe"),
    ({"churrasco", "acougue", "carnes"}, "ofertas-churrasco"), ({"quinta", "file"}, "quinta-file"), ({"economia"}, "ofertas-economia"),
    ({"semana", "fds", "sabado", "domingo"}, "ofertas-fim-de-semana"),
)
_FIRST_WORDS = {
    "terca-verde": set("abacate abacaxi abobora abobrinha acelga alface alho ameixa banana batata berinjela beterraba "
                       "brocolis caqui cebola cenoura chuchu coco couve goiaba jilo kiwi laranja limao maca mamao "
                       "mandioca manga maracuja maxixe melancia melao mexerica milho morango pepino pera pessego "
                       "pimentao pinha quiabo repolho rucula tomate uva vagem".split()),
    "quinta-file": set("acem alcatra almondega asa bacon barriga bife bifao bisteca carne contrafile costela "
                       "costelinha coxa coxao coxinha cupim dobradinha figado file frango lagarto linguica lombo "
                       "maca maminha mocoto moela musculo paleta panceta patinho peito pernil picanha ponta rabada "
                       "salsicha suan".split()),
    "quarta-cafe": set("biscoito bolo broa cafe cappuccino croissant pao queijo rosca salgado sequilhos sonho "
                       "torrada torta".split()),
    "ofertas-bebidas": set("aguardente cachaca cerveja chopp energetico espumante gin licor refrigerante rum "
                           "vinho vodka whisky".split()),
}
_SECTIONS = {"terca-verde": {"hortifruti", "frutas", "verduras", "legumes", "flv"},
             "quinta-file": {"acougue", "carnes", "aves", "peixaria"},
             "quarta-cafe": {"padaria", "confeitaria"}, "ofertas-bebidas": {"bebidas", "cervejas"}}


def hinted_campaign(text: object) -> str:
    """Campanha escrita no texto (nome do arquivo ou enunciado); vazio quando não há pista."""
    from .layout_memory import is_learned_campaign
    words = set(_tokens(text))
    if "semana" in words and words & {"fim", "final"}:
        words.add("fds")
    if "natal" in words and "limpeza" in words:
        return "limpeza-natal"
    if "reveillon" in words or {"ano", "novo"} <= words:
        if {"ofertas", "hortifruti"} <= words and not words & {"terca", "verde"}:
            return "ofertas-hortifruti-ano-novo"
        for hints, campaign in _NEW_YEAR_HINTS:
            if words & hints:
                return f"{campaign}-ano-novo"
        if "reveillon" in words:
            return "reveillon-ofertas"
        if "ofertas" in words or "dourado" in words:
            return "reveillon-ofertas-ano-novo"
    if "gelada" in words and words & {"natal", "natalina"}:
        return "hora-da-gelada-natal"
    if "natal" in words and "hortifruti" in words:
        return "hortifruti-natal"
    if {"ofertas", "hortifruti"} <= words and not words & {"terca", "verde"}:
        return "ofertas-hortifruti"
    if "natal" in words and ("quinta" in words or "file" in words and not words & {"acougue", "churrasco", "carnes"}):
        return "quinta-file-natal"
    if "natal" in words and words & {"acougue", "churrasco", "carnes", "file"}:
        return "ofertas-acougue-natal"
    if "natal" in words and words & {"quarta", "cafe"}:
        return "quarta-cafe-natal"
    if "natal" in words and "claro" in words:
        return "natal-de-ofertas"
    if "natal" in words and words & {"especial", "especiais"}:
        return "ofertas-especiais-natal"
    if "natal" in words and (words & {"semana", "fds", "sabado", "domingo"} or "ofertas" in words and "economia" not in words):
        return "fim-de-semana-natal"
    for hints, campaign in _FILE_HINTS:
        if words & hints and (campaign in CAMPAIGN_STYLE or is_learned_campaign(campaign)):
            return campaign
    return ""


def suggest_campaign(products: list[dict], source: str = "", existing: str = "") -> str:
    """Arquivo > escolha atual > maioria dos produtos; sem maioria, Ofertas Especiais.

    Conta só a primeira palavra do nome ("DETERGENTE LIMÃO" não é hortifruti).
    """
    if hinted := hinted_campaign(Path(re.split(r"[/\\]", str(source or ""))[-1]).stem):
        return hinted
    if existing in CAMPAIGN_STYLE:
        return existing
    votes = dict.fromkeys(_SECTIONS, 0)
    for product in products:
        name = _tokens(product.get("display_name") or product.get("name") or product.get("original_name"))
        section = set(_tokens(" ".join(str(product.get(k) or "") for k in ("category", "department", "section"))))
        hits = [c for c in votes if section & _SECTIONS[c]]
        if not hits and name:
            hits = [c for c in votes if name[0] in _FIRST_WORDS[c]]
            if name[0] == "maca":  # maçã (fruta) e maçã do peito (carne)
                hits = ["quinta-file" if "peito" in name else "terca-verde"]
        if len(hits) == 1:
            votes[hits[0]] += 1
    winner = max(votes, key=votes.get)
    return winner if votes[winner] * 2 > len(products) else "ofertas-especiais"


def sheet_validity(document) -> str:
    """Data única da planilha; aceita também períodos ("16 A 18/12/2026")."""
    from .campaign_tools import detect_sheet_date
    single = detect_sheet_date(document)
    if single:
        return single
    values = {" ".join(str(p.get("validity") or "").upper().split())
              for p in document.metadata.get("products") or [] if isinstance(p, dict)}
    values.discard("")
    values = values or {" ".join(str(document.metadata.get("product_catalog_period") or "").upper().split())}
    if len(values) != 1:
        return ""
    text = values.pop()
    period = r"\d{1,2}(/\d{1,2}(/\d{2,4})?)?"
    if re.fullmatch(rf"({period} (A|E|ATÉ) )?\d{{1,2}}/\d{{1,2}}(/\d{{2,4}})?", text):
        return text
    from srstudio.core.promo_dates import read_period  # vários dias, mês por extenso, ponto no lugar da barra
    return read_period(text)


def apply_reference_promotion(session, proposal, products: list[dict], *, campaign_id: str = "", city: str = "",
                              date: str = "") -> list[str]:
    """Monta todas as páginas em uma única ação desfazível."""
    campaign = campaign_id if campaign_id in CAMPAIGN_STYLE else proposal.campaign_id
    if campaign not in CAMPAIGN_STYLE:
        campaign = "ofertas-especiais"
    from .flyer_figures import shows_figure
    from .product_categories import page_name
    by_id = {str(p.get("id") or p.get("product_id")): p for p in products}
    session_city = city or str(session.document.metadata.get("reference_city") or "")
    shown_date = str(date or "").strip() or sheet_validity(session.document)
    source_page = session.page
    created: list[str] = []
    with session.transaction("Montar encarte fiel ao original"):
        for index, planned in enumerate(proposal.pages, 1):
            page = GraphicsPage(width=PAGE_W, height=PAGE_H, name=page_name(index, {"label": planned.label}))
            session.document.add_page(page)
            apply_reference_art(session, campaign, city=session_city, date=shown_date, multi=planned.count > 2,
                                figure=shows_figure(index - 1, planned.count))
            slots = build_reference_slots(session, planned.count, campaign)
            for slot, product_id in zip(slots, planned.product_ids, strict=True):
                if not bind_reference_product(session, slot.id, by_id[product_id]):
                    raise ValueError(f"Não foi possível preencher o produto {product_id}.")
            page.metadata["auto_promotion"] = {"campaign_id": campaign, "product_ids": list(planned.product_ids),
                                               "featured": planned.featured}
            page.metadata["reference_layout"] = {"count": planned.count, "source": page_layouts(page)[planned.count].source}
            created.append(page.id)
        # A página inicial vazia sairia em branco no PDF.
        if not source_page.nodes and len(session.document.pages) > 1:
            session.document.pages.remove(source_page)
        session.document.active_page_id = created[0]
        session.document.metadata["reference_city"] = city_key(session_city)
        session.clear_selection()
    return created


def missing_price_products(document) -> list[str]:
    """Produtos de encartes fiéis que sairiam sem preço."""
    names = []
    for page in document.pages:
        for slot in page.slots.values():
            if is_reference_slot(slot) and slot.product_id and not _is_price(
                    reference_prices(dict(slot.metadata.get("product_snapshot") or {}),
                                     str(slot.metadata.get("price_mode") or "auto"))[0]):
                snapshot = slot.metadata.get("product_snapshot") or {}
                names.append(str(snapshot.get("display_name") or snapshot.get("name") or slot.product_id))
    return names
