"""O produto em destaque de cada página: o programa sugere, a pessoa escolhe."""
from __future__ import annotations

from statistics import median
from typing import Any

from . import reference_flyers as ref
from .grid_flyers import discount
from .layout_swap import _filled, _is_automatic, _is_grid_page, _rebuild, _remembered, _restore, layout_options
from .model import GraphicsPage, SmartSlot

BIGGER = 1.22  # quanto o preço precisa ser maior que o comum da página para ser destaque


def _product(slot: SmartSlot) -> dict[str, Any]:
    return dict(slot.metadata.get("original_product_snapshot") or slot.metadata.get("product_snapshot") or {})


def _size(page: GraphicsPage, slot: SmartSlot) -> float:
    node = page.node(str(slot.node_by_role.get("price_reais") or ""))
    return float(node.style.get("font_size") or 0) if node is not None else 0.0


def lead_slots(page: GraphicsPage) -> list[SmartSlot]:
    """Ofertas impressas maiores que as outras; nenhuma, se são todas do mesmo tamanho."""
    filled = _filled(page)
    if len(filled) < 2:
        return list(filled)
    style = {slot.id: str(slot.metadata.get(ref.STYLE_KEY) or "") for slot in filled}
    tags = [slot for slot in filled if style[slot.id].startswith("tag")]
    if tags:
        return tags if len(tags) < len(filled) else []
    # A barra de itens é sempre pequena: não faz dos cartões um destaque.
    filled = [slot for slot in filled if "strip" not in style[slot.id]]
    if len(filled) < 2:
        return list(filled)
    sizes = {slot.id: _size(page, slot) for slot in filled}
    top, usual = max(sizes.values()), median(sorted(sizes.values())[: max(1, len(sizes) - 1)])
    if not usual or top < usual * BIGGER:
        return []
    return [slot for slot in filled if sizes[slot.id] >= top / 1.1]


def lead_options(page: GraphicsPage) -> dict[str, Any]:
    """Produtos da página, do maior para o menor desconto, e quem é o destaque agora."""
    leads = {slot.id for slot in lead_slots(page)} if len(_filled(page)) > 1 else set()
    rows = []
    for slot in _filled(page):
        product = _product(slot)
        rows.append({"slot_id": slot.id, "product_id": slot.product_id, "off": round(discount(product) * 100), "lead": slot.id in leads,
                     "name": str(product.get("display_name") or product.get("name") or product.get("original_name") or "Produto"),
                     "image_path": str(product.get("image_path") or product.get("image") or ""), "locked": slot.locked})
    rows.sort(key=lambda row: -row["off"])
    best = next((row for row in rows if row["off"] >= 10 and not row["locked"]), None)
    return {"products": rows if len(rows) > 1 else [], "leads": len(leads),
            "suggestion": best if best is not None and not best["lead"] and len(rows) > 1 else None}


def _with_lead(page: GraphicsPage) -> str:
    """Layout com destaque para a mesma quantidade, mudando o mínimo."""
    rows = [row for row in layout_options(page)["layouts"] if any(cell["k"] == "tag" for cell in row["cells"])]
    strip = any(str(slot.metadata.get(ref.STYLE_KEY) or "").startswith("strip") for slot in page.slots.values())
    rows.sort(key=lambda row: (sum(cell["k"] == "tag" for cell in row["cells"]) != 1,
                               any(cell["k"] == "strip" for cell in row["cells"]) != strip))
    return rows[0]["id"] if rows else ""


def make_lead(session, slot_id: str, *, instead_of: str = "") -> dict[str, Any]:
    """Põe a oferta no lugar grande; quem estava lá vai para o lugar dela. Desfazível."""
    document = session.document
    page = next((item for item in document.pages if slot_id in item.slots), None)
    slot = page.slots[slot_id] if page is not None else None
    if slot is None or not slot.product_id:
        raise ValueError("Escolha uma oferta com produto.")
    if not ref.is_reference_slot(slot):
        raise ValueError("Esta oferta não é de um layout do encarte.")
    if slot.locked:
        raise ValueError("Esta oferta está bloqueada.")
    product_id, name = slot.product_id, str(_product(slot).get("display_name") or _product(slot).get("name") or "O produto")
    leads = lead_slots(page)
    if len(_filled(page)) < 2 or slot in leads:
        return {"page_id": page.id, "name": name, "changed": False}
    free = [item for item in leads if not item.locked and ref.is_reference_slot(item)]
    target = next((item for item in free if item.id == instead_of), free[0] if free else None)
    if leads and target is None:
        raise ValueError("O destaque desta página está bloqueado.")
    with session.transaction("Escolher o destaque da página"):
        document.active_page_id = page.id
        if target is not None:
            mine, other = _remembered(page, slot), _remembered(page, target)
            modes = slot.metadata.get("price_mode"), target.metadata.get("price_mode")
            _restore(session, target, {**mine, "price_mode": mine["price_mode"] or modes[0]})
            _restore(session, slot, {**other, "price_mode": other["price_mode"] or modes[1]})
        else:
            layout = _with_lead(page) if _is_automatic(page) and not _is_grid_page(page) else ""
            if not layout:
                raise ValueError("Este layout não tem lugar de destaque. Escolha outro em Layouts.")
            kept = [_remembered(page, item) for item in _filled(page)]
            first = next(item for item in kept if str(item["product"].get("id") or item["product"].get("product_id") or "") == product_id)
            page = _rebuild(session, page.id, [first, *(item for item in kept if item is not first)], layout)
        session.clear_selection()
        page = session.document.page(page.id)
        page.metadata["lead_product"] = product_id  # junto da troca: assim o Refazer também se lembra de quem é o destaque
    found = next(item for item in page.slots.values() if item.product_id == product_id)
    return {"page_id": page.id, "name": name, "changed": True, "slot_id": found.id,
            "node_id": str(found.node_by_role.get("image") or "")}


def lead_every_page(session) -> dict[str, Any]:
    """Maior desconto no lugar grande, só nas páginas em que ninguém escolheu ainda."""
    changed = 0
    with session.transaction("Sugerir destaques"):
        active = session.document.active_page_id
        for page in list(session.document.pages):
            if page.metadata.get("lead_product") or not lead_slots(page):
                continue  # página sem lugar grande fica com o layout que tem
            best = lead_options(page)["suggestion"]
            if best is not None:
                changed += bool(make_lead(session, best["slot_id"])["changed"])
                session.document.page(page.id).metadata.pop("lead_product", None)
        session.document.active_page_id = active
    return {"pages": changed}


