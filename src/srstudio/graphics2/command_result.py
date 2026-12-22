from __future__ import annotations

"""Resposta dos comandos do Estúdio e a leitura dos valores opcionais."""

from dataclasses import dataclass
from typing import Any


@dataclass(slots=True)
class CommandResult:
    ok: bool
    changed: bool = False
    message: str = ""
    payload: dict[str, Any] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"ok": self.ok, "changed": self.changed, "message": self.message, "payload": self.payload or {}}


def _optional_float(data: dict[str, Any], key: str) -> float | None:
    if key not in data or data[key] is None or data[key] == "": return None
    return float(data[key])


def _optional_bool(data: dict[str, Any], key: str) -> bool | None:
    if key not in data or data[key] is None: return None
    return bool(data[key])
