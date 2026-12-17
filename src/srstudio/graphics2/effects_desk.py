"""O que o painel "Efeitos" faz: liga, muda e copia efeitos, texto em curva e degradê.

O alcance é da pessoa: só o item escolhido, os iguais da página (todos os preços, todas as fotos) ou o encarte inteiro.
O que vale para o encarte inteiro fica guardado e volta sozinho quando uma página é refeita.
"""
from __future__ import annotations

import copy
import re
from collections.abc import Iterable
from typing import Any

from . import node_effects
from .model import GraphicsDocument, GraphicsNode, GraphicsPage, NodeKind

PRICE = ("currency", "price_reais", "price_cents", "unit")
RULES = "effects_by_role"
LOOK = ("effects", "curve", "gradient")
SCOPES = ("item", "page", "all")
SHAPES = (NodeKind.RECT, NodeKind.ELLIPSE, NodeKind.PATH)


def _role_of(page: GraphicsPage, node_id: str):
    for slot in page.slots.values():
        for role, member in slot.node_by_role.items():
            if member == node_id:
                return slot, str(role)
    return None, ""


def _family(role: str) -> tuple[str, ...]:
    """O preço é desenhado em pedaços (R$, reais, centavos, unidade): o efeito vale para todos."""
    return PRICE if role in PRICE else (role,)


def targets(session) -> list[GraphicsNode]:
    """Itens escolhidos, com os pedaços do mesmo preço e o que está dentro dos grupos."""
    page, found = session.page, {}
    for node in session._editable_selection():
        inside = [page.node(key) for key in session._tree_ids(node.id)] if node.kind is NodeKind.GROUP else [node]
        for item in inside:
            if item is None or item.kind is NodeKind.GROUP or session.effective_locked(item.id):
                continue
            slot, role = _role_of(page, item.id)
            members = [page.node(str(slot.node_by_role.get(key) or "")) for key in _family(role)] if slot is not None else [item]
            found.update({member.id: member for member in members if member is not None})
    return list(found.values())


def _roles(page: GraphicsPage, nodes: Iterable[GraphicsNode]) -> set[str]:
    return {role for node in nodes for role in [_role_of(page, node.id)[1]] if role}


def _members(page: GraphicsPage, role: str) -> Iterable[GraphicsNode]:
    for slot in page.slots.values():
        node = page.node(str(slot.node_by_role.get(role) or ""))
        if node is not None:
            yield node


def clean_gradient(raw: object) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    colors = [str(color).upper() for color in raw.get("colors") or [] if re.fullmatch(r"#[0-9a-fA-F]{6}", str(color))]
    if len(colors) < 2:
        raise ValueError("Escolha duas cores para o degradê.")
    return {"type": "linear", "angle": float(raw.get("angle") or 0) % 360,
            "stops": [{"position": round(number / (len(colors) - 1), 3), "color": color, "alpha": 1.0} for number, color in enumerate(colors)]}


def _change(node: GraphicsNode, command: dict[str, Any]) -> None:
    style = node.style
    if command.get("clear"):
        for key in LOOK:
            style.pop(key, None)
        return
    if command.get("look") is not None:  # colar o que foi copiado de outro item
        for key in LOOK:
            style.pop(key, None)
            if command["look"].get(key) and not (key == "curve" and node.kind is not NodeKind.TEXT) and not (key == "gradient" and node.kind is NodeKind.IMAGE):
                style[key] = copy.deepcopy(command["look"][key])
        return
    if command.get("preset"):
        style["effects"] = node_effects.clean(node_effects.PRESETS[command["preset"]][1])
    if command.get("effects"):
        style["effects"] = node_effects.merge(style.get("effects"), command["effects"])
    if not style.get("effects"):
        style.pop("effects", None)
    if "curve" in command and node.kind is NodeKind.TEXT:
        curve = max(-100, min(100, round(float(command["curve"] or 0))))
        style["curve"] = curve
        if abs(curve) < 2:
            style.pop("curve")
    if "gradient" in command and node.kind is not NodeKind.IMAGE:
        gradient = clean_gradient(command["gradient"])
        style["gradient"] = gradient
        if gradient is None:
            style.pop("gradient")


def look_of(node: GraphicsNode) -> dict[str, Any]:
    return {key: copy.deepcopy(node.style[key]) for key in LOOK if node.style.get(key)}


def apply(session, command: dict[str, Any]) -> int:
    nodes = targets(session)
    if not nodes:
        raise ValueError("Selecione um item para pôr o efeito.")
    scope = str(command.get("scope") or "item")
    if scope not in SCOPES:
        raise ValueError("Alcance desconhecido.")
    if command.get("preset") and command["preset"] not in node_effects.PRESETS:
        raise ValueError("Efeito desconhecido.")
    if "gradient" in command:
        clean_gradient(command["gradient"])
    if command.get("effects"):
        node_effects.merge(None, command["effects"])
    roles = _roles(session.page, nodes)
    if scope != "item" and not roles:
        raise ValueError("Este item não se repete no encarte. Use “só este item”.")
    document = session.document
    with session.transaction("Efeito"):
        if scope == "item":
            for node in nodes:
                _change(node, command)
                node.metadata["fx_own"] = True  # escolha só deste: a regra do encarte não passa por cima
                node.metadata.pop("fx_rule", None)
            return len(nodes)
        rules = {key: dict(value) for key, value in (document.metadata.get(RULES) or {}).items()}
        count, pages = 0, document.pages if scope == "all" else [session.page]
        for role in sorted(roles):
            first = next(node for node in nodes if _role_of(session.page, node.id)[1] == role)
            _change(first, command)  # os outros ficam iguais a este
            look = look_of(first)
            for page in pages:
                for node in _members(page, role):
                    for key in LOOK:
                        node.style.pop(key, None)
                    node.style.update(copy.deepcopy(look))
                    node.metadata.pop("fx_own", None)
                    node.metadata.pop("fx_rule", None)
                    if scope == "page":
                        node.metadata["fx_own"] = True
                    count += 1
            if scope == "all":
                rules.pop(role, None)
                if look:
                    rules[role] = look
        document.metadata.pop(RULES, None)
        if rules:
            document.metadata[RULES] = rules
        dress(document)
    return count


def dress(document: GraphicsDocument) -> None:
    """Páginas refeitas nascem sem efeito: põe de volta o que foi escolhido para o encarte inteiro."""
    rules = document.metadata.get(RULES)
    if not isinstance(rules, dict):
        return
    for role, look in rules.items():
        for page in document.pages:
            for node in _members(page, role):
                if node.metadata.get("fx_own") or node.metadata.get("fx_rule"):
                    continue
                for key in LOOK:
                    node.style.pop(key, None)
                node.style.update(copy.deepcopy(look))
                node.metadata["fx_rule"] = True


__all__ = ["LOOK", "PRICE", "RULES", "SCOPES", "apply", "clean_gradient", "dress", "look_of", "targets"]
