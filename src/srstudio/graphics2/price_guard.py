"""Mudança de preço feita à mão: só quem pode, e sempre com registro."""
from __future__ import annotations

import re
from decimal import Decimal
from typing import Any

from srstudio import access
from srstudio.core.money import reais, typed_price

PRICE_FIELDS = ("price", "app_price", "club_price", "promotion_price", "retail_price", "wholesale_price", "regular_price")
PRICE_ROLES = ("price_reais", "price_cents", "app_price", "wholesale_price", "retail_price")


def _money(value: object) -> str:
    text = re.sub(r"[^\d,.]", "", str(value if value is not None else ""))
    if not text:
        return ""
    if "," in text:
        text = text.replace(".", "").replace(",", ".")
    try:
        return reais(Decimal(text))
    except ArithmeticError:
        return text


def _products(session) -> list[dict[str, Any]]:
    return [item for item in session.document.metadata.get("products") or [] if isinstance(item, dict)]


def _label(product: dict[str, Any]) -> str:
    return " ".join(str(product.get("display_name") or product.get("name") or product.get("original_name") or "Produto").split())


def _snapshot(slot) -> dict[str, Any]:
    return dict((slot.metadata.get("product_snapshot") if slot is not None else None) or {})


def price_change(session, command: dict[str, Any]) -> str:
    """O que este comando faria com o preço, em uma frase; vazio se ele não mexe em preço."""
    name = str(command.get("name") or "")
    if name in ("update_product_data", "update_product_fields"):
        changes = command.get("changes")
        if not isinstance(changes, dict):
            return ""
        if name == "update_product_data":
            wanted = str(command.get("product_id") or "")
            product = next((item for item in _products(session) if str(item.get("id") or item.get("product_id") or "") == wanted), None)
            if product is None:
                product = next((_snapshot(slot) for page in session.document.pages for slot in page.slots.values() if str(slot.product_id or "") == wanted), {})
        else:
            product = _snapshot(session.page.slots.get(str(command.get("slot_id") or "")))
        before = {key: _money(product.get(key)) for key in PRICE_FIELDS}
        if not before["app_price"]:
            before["app_price"] = before["club_price"]
        after = {key: _money(typed_price(changes[key]) if isinstance(changes[key], str) else changes[key]) for key in PRICE_FIELDS if key in changes}
        moved = [(before[key], value) for key, value in after.items() if value != before[key]]
        return f"{_label(product)}: " + "; ".join(f"{old or 'sem preço'} para {new or 'sem preço'}" for old, new in moved) if moved else ""
    if name == "set_offer_price":
        page = next((item for item in session.document.pages if item.id == command.get("page_id")), session.page)
        product = _snapshot(page.slots.get(str(command.get("slot_id") or "")))
        old = _money(next((product[key] for key in ("price", "promotion_price", "app_price", "club_price") if product.get(key) not in (None, "")), ""))
        return f"{_label(product)}: {old or 'sem preço'} para {_money(command.get('price'))}"
    if name == "edit_text":
        node_id = str(command.get("node_id") or session.anchor_id or "")
        node = session.page.node(node_id)
        slot = next((item for item in session.page.slots.values() if any(item.node_by_role.get(role) == node_id for role in PRICE_ROLES)), None)
        new = str(command.get("text") or "").strip()
        if slot is not None and node is not None and new != str(node.text or "").strip():
            return f"{_label(_snapshot(slot))}: texto do preço, de “{node.text}” para “{new}”"
    return ""


def watch_prices(router) -> None:
    """Passa todo comando do editor por aqui: barra quem não pode e anota o que mudou."""
    from .command_router import CommandResult
    run = router.dispatch

    def dispatch(command: dict[str, Any]):
        change = price_change(router.session, command) if isinstance(command, dict) else ""
        if change and not access.can("prices"):
            return CommandResult(False, False, access.refusal("prices"))
        result = run(command)
        if change and result.ok and result.changed:
            access.note("price_changed", change)
        return result
    router.dispatch = dispatch


__all__ = ["price_change", "watch_prices"]
