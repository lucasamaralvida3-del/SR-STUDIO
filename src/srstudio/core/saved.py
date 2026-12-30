"""Lê o que foi guardado em arquivo sem confiar nele: um campo do tipo errado volta ao valor de costume."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import MISSING, fields
from typing import Any

_KINDS = {"str": str, "bool": bool, "int": int}


def _fits(kind: str, value: Any) -> bool:
    if kind == "list[str]":
        return isinstance(value, list) and all(isinstance(item, str) for item in value)
    return kind in _KINDS and type(value) is _KINDS[kind]


def fields_of(kind: type, data: Mapping[str, Any]) -> dict[str, Any]:
    """Só os campos que a classe tem, cada um no seu tipo. Falta de um obrigatório é ``ValueError``: aquele item não serve."""
    if not isinstance(data, Mapping):
        raise ValueError("Item guardado sem campos.")
    kept = {}
    for item in fields(kind):
        value = data.get(item.name)
        if _fits(str(item.type), value):
            kept[item.name] = value
        elif item.type == "str" and type(value) in (int, float):
            kept[item.name] = str(value)
        elif item.default is MISSING and item.default_factory is MISSING:
            raise ValueError(f"Item guardado sem {item.name}.")
    return kept


__all__ = ["fields_of"]
