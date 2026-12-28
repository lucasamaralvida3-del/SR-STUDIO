"""O que a arte escreve no lugar da unidade: "CADA" em vez de "UN", que confundia o cliente. O dado do produto continua "UN"."""
from __future__ import annotations

import copy
from typing import Any

from .model import BindingRole, GraphicsPage, SmartSlot

EACH = "CADA"
_EACH_WORDS = {"", "UN", "UN.", "UND", "UND.", "UNID", "UNID.", "UNIDADE", "UNIDADES", EACH}


def _clean(value: Any) -> str:
    return " ".join(str(value or "").upper().split()).lstrip("/").strip()


def unit_word(value: Any) -> str:
    """``UN`` vira ``CADA``; KG, À LATA e as outras ficam como estão."""
    clean = _clean(value)
    return EACH if clean in _EACH_WORDS else clean


def unit_code(value: Any) -> str:
    """O caminho de volta, da arte para o produto."""
    clean = _clean(value)
    return "UN" if clean in _EACH_WORDS else clean


def with_bar(word: str, bar: str) -> str:
    """"/KG" leva a barra do modelo; "/CADA" não existe."""
    return word if word == EACH else f"{bar}{word}"


def upgrade_unit(page: GraphicsPage, slot: SmartSlot) -> None:
    """Encarte salvo com "UN" abre com "CADA", sem mexer no que foi arrumado à mão."""
    from .reference_flyers import STYLE_KEY, layout_reference_slot
    node = page.node(str(slot.node_by_role.get(BindingRole.UNIT.value) or ""))
    if node is None or slot.locked or not slot.metadata.get(STYLE_KEY) or not _clean(node.text) or unit_word(node.text) != EACH or _clean(node.text) == EACH:
        return
    before, about = copy.deepcopy(page.nodes), copy.deepcopy(slot.metadata)
    old = before[node.id]
    node.text = EACH
    layout_reference_slot(page, slot)
    fitted = page.nodes[node.id]
    size, height = float(old.style.get("font_size") or 1), old.rect.height
    moved = abs(fitted.rect.center_y - old.rect.center_y) > height * .5 or abs(fitted.rect.center_x - old.rect.center_x) > height
    slot.metadata = about
    page.nodes.clear()
    page.nodes.update(before)
    if not moved:
        page.nodes[node.id] = fitted
        return
    # Mudado de lugar na mão: fica onde está, com a letra no tamanho que cabia.
    old.text = EACH
    old.style["font_size"] = size * .72


__all__ = ["EACH", "unit_code", "unit_word", "upgrade_unit", "with_bar"]
