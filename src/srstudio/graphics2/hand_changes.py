"""O que a pessoa mudou no visual de uma oferta (cor, negrito, transparência, efeito) acompanha o produto.

A página que ganha ou perde uma oferta é refeita, e o que tinha sido escolhido à mão sumia de todas as outras.
"""
from __future__ import annotations

import copy
from typing import Any

from .effects_desk import _wear, look_of, size_of
from .model import GraphicsNode, GraphicsPage, NodeKind, SmartSlot

MARK = "by_hand"  # no elemento: {"now": o que a pessoa escolheu, "was": como era antes}
GONE = "taken_off"  # na oferta: as partes que a pessoa apagou
STYLE = ("color", "align", "font_weight", "italic", "font_family")
MAY_GO = {"name", "currency", "unit"}  # preço e foto voltam: oferta sem eles não serve


def mark(node: GraphicsNode, **chosen: Any) -> None:
    """Chame antes de mudar o elemento."""
    kept = node.metadata.get(MARK) or {"now": {}, "was": {}}
    was = {key: node.opacity if key == "opacity" else node.style.get(key) for key in chosen}
    node.metadata[MARK] = {"now": {**kept["now"], **chosen}, "was": {**was, **kept["was"]}}


def _nodes(page: GraphicsPage, slot: SmartSlot):
    for role, node_id in list(slot.node_by_role.items()):
        node = page.node(str(node_id or ""))
        if node is not None and node.kind is not NodeKind.GROUP:
            yield role, node


def changes(page: GraphicsPage, slot: SmartSlot, *, colors: bool = True) -> dict[str, Any]:
    """``colors=False``: a campanha mudou, e a cor escolhida para a arte antiga pode sumir na nova."""
    roles: dict[str, dict[str, Any]] = {}
    for role, node in _nodes(page, slot):
        now = dict((node.metadata.get(MARK) or {}).get("now") or {})
        if not colors:
            now.pop("color", None)
        found: dict[str, Any] = {"now": now} if now else {}
        if node.metadata.get("fx_own"):
            found["look"], found["size"] = look_of(node), size_of(node)
        if found:
            roles[role] = found
    return {"roles": roles, "gone": list(slot.metadata.get(GONE) or [])}


def _set(node: GraphicsNode, values: dict[str, Any]) -> None:
    for key, value in values.items():
        if key == "opacity":
            node.opacity = float(value)
        elif value is None:
            node.style.pop(key, None)
        else:
            node.style[key] = copy.deepcopy(value)


def wear(page: GraphicsPage, slot: SmartSlot, kept: dict[str, Any]) -> None:
    """Põe na oferta o que era do produto que chegou, e tira o que era do que saiu."""
    for role, node in _nodes(page, slot):
        left = node.metadata.pop(MARK, None)
        if left:
            _set(node, left["was"])
        if node.metadata.pop("fx_own", None):
            _wear(node, {}, 1.0)
            node.metadata.pop("fx_rule", None)  # a regra do encarte inteiro volta sozinha
        mine = (kept.get("roles") or {}).get(role) or {}
        if mine.get("now"):
            mark(node, **mine["now"])
            _set(node, mine["now"])
        if "look" in mine:
            _wear(node, mine["look"], float(mine["size"]))
            node.metadata["fx_own"] = True
    slot.metadata.pop(GONE, None)
    gone = [role for role in kept.get("gone") or [] if role in MAY_GO]
    for role in gone:
        if slot.node_by_role.get(role):
            page.remove_node(str(slot.node_by_role[role]))
    if gone:
        slot.metadata[GONE] = gone


def again(page: GraphicsPage, slot: SmartSlot) -> None:
    """A oferta foi desenhada de novo no mesmo lugar: volta o que a pessoa tinha escolhido."""
    for _role, node in _nodes(page, slot):
        if node.metadata.get(MARK):
            _set(node, node.metadata[MARK]["now"])


def note_taken_off(page: GraphicsPage, node_ids: set[str]) -> None:
    """Chame antes de apagar."""
    for slot in page.slots.values():
        if str(slot.metadata.get("root_node_id") or "") in node_ids:
            continue
        roles = [role for role, node_id in slot.node_by_role.items() if node_id in node_ids and role in MAY_GO]
        if roles:
            slot.metadata[GONE] = sorted({*(slot.metadata.get(GONE) or []), *roles})


__all__ = ["again", "changes", "mark", "note_taken_off", "wear"]
