"""Biblioteca das abas Layouts e Slots, toda tirada dos encartes originais (PPTX).

* Layout: página pronta. Os produtos que já estão na página vão para o novo layout.
* Slot: uma oferta solta (foto, nome e preço) para montar a página à mão.
"""
from __future__ import annotations

import copy
import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from . import layout_memory as memory
from . import reference_flyers as ref
from .flyer_colors import chosen, inherit, paint_slots
from .model import GraphicsPage, NodeKind, Rect, SmartSlot

SR_STRIPS = (3, 4, 5)


def library_root() -> Path:
    return Path(__file__).resolve().parent.parent / "assets" / "slot_library"


def _thumb(name: str) -> str:
    path = library_root() / "thumbs" / f"{name}.webp"
    return path.resolve().as_uri() if path.is_file() else ""


# --------------------------------------------------------------------------
# Catálogos
# --------------------------------------------------------------------------
@lru_cache(maxsize=1)
def layout_catalog() -> tuple[dict[str, Any], ...]:
    rows = [{"id": f"sr:{count}", "label": f"Padrão SR · {count} produto{'s' if count > 1 else ''}", "group": "Padrão SR",
             "count": count, "preview_url": _thumb(f"sr-layout-{count}")} for count in sorted(ref.LAYOUTS)]
    for campaign in memory._memory().values():
        for layout in campaign["layouts"]:
            rows.append({"id": f"pptx:{layout['id']}", "label": campaign["label"], "group": campaign["label"],
                         "count": len(layout["slots"]), "preview_url": memory.learned_preview(campaign["id"], layout["id"])})
    return tuple(rows)


@lru_cache(maxsize=1)
def slot_catalog() -> tuple[dict[str, Any], ...]:
    rows = [{"id": "sr:card", "label": "Cartão SR", "group": "Padrão SR", "items": 1},
            {"id": "sr:tag", "label": "Destaque SR", "group": "Padrão SR", "items": 1}]
    rows += [{"id": f"sr:strip-{count}", "label": f"Barra SR · {count} produtos", "group": "Padrão SR", "items": count}
             for count in SR_STRIPS]
    try:
        items = json.loads((library_root() / "index.json").read_text(encoding="utf-8"))["slots"]
    except (OSError, ValueError, KeyError):
        items = []
    rows += [{**item, "items": 1} for item in items if _learned_spec(item["id"]) is not None]
    for row in rows:
        row["preview_url"] = _thumb(row["id"].replace(":", "-").replace("#", "-"))
    return tuple(rows)


def _learned_spec(slot_id: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """``pptx:<layout>#<posição>`` → (campanha, medidas originais)."""
    layout_id, _, index = slot_id.removeprefix("pptx:").partition("#")
    for campaign in memory._memory().values():
        for layout in campaign["layouts"]:
            if layout["id"] == layout_id and index.isdigit() and int(index) < len(layout["slots"]):
                return campaign, layout["slots"][int(index)]
    return None


# --------------------------------------------------------------------------
# Slots soltos
# --------------------------------------------------------------------------
def _top_layer(page: GraphicsPage) -> int:
    """Camada mais alta das artes da página: o slot novo entra acima delas."""
    levels = [node.z_index for node in page.nodes.values()
              if node.z_index < 900 and not node.metadata.get("manual_item_slot_child") and node.kind is not NodeKind.GROUP]
    return max([0, *levels])


def _raised(spec: dict[str, Any], lift: int) -> dict[str, Any]:
    spec = copy.deepcopy(spec)
    spec["image_z"] = int(spec["image_z"]) + lift
    parts = [*spec["plates"], *(spec[key] for key in memory._TEXT_KEYS if key in spec), *(spec.get("promo") or {}).values()]
    for part in parts:
        part["z"] = int(part["z"]) + lift
    return spec


def _readable_name(spec: dict[str, Any], background: str) -> None:
    """Nome branco solto some numa página ainda sem fundo: escurece a letra."""
    def light(value: str) -> bool:
        digits = str(value or "").lstrip("#")[:6]
        return len(digits) == 6 and sum(int(digits[i:i + 2], 16) for i in (0, 2, 4)) > 3 * 185
    name = spec["name"]
    box = memory._spec_rect(name)
    x, y = box.x + box.width / 2, box.y + box.height / 2
    backed = any(Rect(*plate["rect"]).x <= x <= Rect(*plate["rect"]).right
                 and Rect(*plate["rect"]).y <= y <= Rect(*plate["rect"]).bottom for plate in spec["plates"])
    if light(name.get("color")) and light(background) and not backed:
        name["color"] = "#1F2937"


def slot_size(slot_id: str) -> tuple[float, float]:
    """Tamanho com que o slot entra numa página de 1080 de largura."""
    if slot_id == "sr:card":
        return 414.0, 318.0
    if slot_id == "sr:tag":
        return 620.0, 520.0
    if slot_id.startswith("sr:strip-"):
        return ref.PAGE_W, ref.STRIP_BAND_Y + ref.STRIP_BAND_H - ref.STRIP_TOP
    found = _learned_spec(slot_id)
    if found is None:
        raise ValueError("Modelo de espaço não encontrado.")
    bounds = memory._bounds(found[1])
    # Ofertas de página cheia entram menores; as pequenas, num tamanho legível.
    scale = min(1.0, 560.0 / bounds.width, 560.0 / bounds.height)
    scale = max(scale, min(1.6, 240.0 / max(bounds.width, bounds.height)))
    return bounds.width * scale, bounds.height * scale


def add_library_slot(session, slot_id: str, *, x: float | None = None, y: float | None = None) -> list[SmartSlot]:
    """Insere o slot; ``x`` e ``y`` são o centro desejado (padrão: meio da página)."""
    width, height = slot_size(slot_id)
    page = session.page
    sx = page.width / ref.PAGE_W
    width, height = width * sx, height * sx
    left = (x if x is not None else page.width / 2) - width / 2
    top = (y if y is not None else page.height * .58) - height / 2
    left = min(max(0.0, left), max(0.0, page.width - width))
    top = min(max(0.0, top), max(0.0, page.height - height))
    style = ref.CAMPAIGN_STYLE.get(str(page.metadata.get("campaign_id") or "")) or {}
    color = str(page.metadata.get("slot_theme_color") or style.get("color") or "#0B4EA2")
    with session.transaction("Adicionar slot"):
        if slot_id == "sr:card":
            slots = [ref.create_card(session, left, top, 310.0 * sx, color)]
        elif slot_id == "sr:tag":
            k = sx
            photo = Rect(left, top, 430.0 * k, height)
            slots = [ref.create_tag(session, left + width - 300.0 * k, top + height - 182.0 * k, 300.0 * k, color, photo)]
        elif slot_id.startswith("sr:strip-"):
            count = int(slot_id.rpartition("-")[2])
            slots = ref.create_strip(session, count, color, str(style.get("strip_name") or color))
            group = page.node(page.node(slots[0].metadata["root_node_id"]).parent_id)
            if y is not None and group is not None:
                session._translate_tree(group.id, 0.0, top - group.transform.y)
        else:
            campaign, spec = _learned_spec(slot_id)
            bounds = memory._bounds(spec)
            area = memory.spec_photo_area(spec, inside=bounds)
            spec = _raised(spec, _top_layer(page) + 1 - min([int(spec["image_z"]), *(int(p["z"]) for p in spec["plates"])]))
            if not page.metadata.get("campaign_background_node"):
                _readable_name(spec, page.background)
            slot = memory.create_learned_slot(session, spec, campaign["color"], photo_area=area)
            root = page.node(slot.metadata["root_node_id"])
            session._scale_tree(root.id, root.rect, Rect(left, top, width, height))
            ref.layout_reference_slot(page, slot)
            slots = [slot]
        for slot in slots:
            slot.metadata["library_slot"] = slot_id
        if chosen(page, "slots"):
            paint_slots(page)
        session.clear_selection()
    return slots


# --------------------------------------------------------------------------
# Layouts prontos
# --------------------------------------------------------------------------
def _page_products(page: GraphicsPage) -> list[dict[str, Any]]:
    """Produtos da página na ordem de leitura."""
    rows = []
    for slot in page.slots.values():
        product = ref.slot_product(slot)
        root = page.node(str(slot.metadata.get("root_node_id") or slot.node_by_role.get("image") or ""))
        if slot.product_id and isinstance(product, dict) and product:
            rows.append((round((root.transform.y if root else 0) / 120), root.transform.x if root else 0, dict(product)))
    return [row[2] for row in sorted(rows, key=lambda item: item[:2])]


def _waiting_products(session, taken: set[str]) -> list[dict[str, Any]]:
    """Produtos ativos da planilha que ainda não entraram em nenhuma página."""
    from .auto_promotion import product_code
    document = session.document
    inactive = set(document.metadata.get("inactive_product_codes") or [])
    used = taken | {str(slot.product_id) for page in document.pages for slot in page.slots.values() if slot.product_id}
    return [product for product in document.metadata.get("products") or []
            if isinstance(product, dict) and str(product.get("id") or product.get("product_id") or "") not in used
            and product_code(product) not in inactive]


def _build(session, layout_id: str, campaign_id: str, *, city: str, date: str, figure: str = "") -> list[SmartSlot]:
    if layout_id.startswith("sr:"):
        count = int(layout_id.removeprefix("sr:"))
        ref.apply_reference_art(session, campaign_id, city=city, date=date, multi=count > 2, figure="single" if count == 1 else figure)
        if count not in ref.page_layouts(session.page):  # não cabe ao lado do personagem: página comum
            session.page.remove_node(session.page.metadata.pop("campaign_figure_node"))
        slots = ref.build_reference_slots(session, count, campaign_id)
        session.page.metadata["reference_layout"] = {"count": count, "source": ref.page_layouts(session.page)[count].source}
        return slots
    wanted = layout_id.removeprefix("pptx:")
    for campaign in memory._memory().values():
        if any(layout["id"] == wanted for layout in campaign["layouts"]):
            slots = memory.build_learned_page(session, campaign["id"], wanted, city=city, date=date)
            session.page.metadata["reference_layout"] = {"count": len(slots), "source": "original", "layout": wanted}
            return slots
    raise ValueError("Layout não encontrado.")


def apply_library_layout(session, layout_id: str, *, fill: bool = True) -> dict[str, Any]:
    """Troca a página atual pelo layout, numa única ação desfazível.

    Nenhum produto se perde: o que não couber continua em novas páginas com o
    mesmo layout. Com ``fill``, as vagas recebem os próximos produtos da planilha.
    """
    if not any(row["id"] == layout_id for row in layout_catalog()):
        raise ValueError("Layout não encontrado.")
    document, page = session.document, session.page
    products = _page_products(page)
    moved = len(products)
    campaign = str(page.metadata.get("campaign_id") or document.metadata.get("library_campaign") or "")
    if campaign not in ref.CAMPAIGN_STYLE:
        campaign = "ofertas-especiais"
    city = str(page.metadata.get("campaign_city") or document.metadata.get("reference_city") or "")
    date = ref.sheet_validity(document)
    shown = str(page.metadata.get("campaign_date_display") or "")
    before = copy.deepcopy(page)
    with session.transaction("Aplicar layout"):
        first, capacity, pages = page, 0, 0
        while pages == 0 or products:
            if pages:
                page = GraphicsPage(width=first.width, height=first.height, name=f"{first.name} · continuação")
                document.pages.insert(document.pages.index(first) + pages, page)
                document.active_page_id = page.id
            else:
                first.nodes.clear()
                first.slots.clear()
                first.roots.clear()
                first.metadata = {}
                first.background = "#FFFFFF"
            slots = _build(session, layout_id, campaign, city=city, date=shown or date,
                           figure="cover" if page is first and document.pages[0] is first else "")
            capacity = len(slots)
            if pages == 0 and fill and len(products) < capacity:
                taken = {str(p.get("id") or p.get("product_id") or "") for p in products}
                products += _waiting_products(session, taken)[:capacity - len(products)]
            for slot, product in zip(slots, products):
                ref.bind_reference_product(session, slot.id, product)
            inherit(session, before, page)
            products = products[capacity:]
            pages += 1
        document.active_page_id = first.id
        session.clear_selection()
    return {"capacity": capacity, "pages": pages, "kept": moved}
