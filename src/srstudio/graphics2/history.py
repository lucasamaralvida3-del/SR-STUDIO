from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .model import GraphicsDocument, plain_copy


def _share(new: dict[str, Any], old: dict[str, Any], keys: tuple[str, ...] = ()) -> dict[str, Any]:
    """Reaproveita em ``new`` os trechos idênticos a ``old``.

    Mover um item muda um elemento; sem isso cada ação guardaria duas cópias do
    projeto inteiro. Os snapshots nunca são alterados: desfazer/refazer copia.
    """
    result = {}
    for key, value in new.items():
        other = old.get(key)
        if other is value:
            result[key] = value
        elif key in keys and isinstance(value, dict) and isinstance(other, dict):
            result[key] = _share(value, other)
        else:
            result[key] = other if type(other) is type(value) and other == value else value
    return result


def _share_document(new: dict[str, Any], old: dict[str, Any]) -> dict[str, Any]:
    result = _share(new, old, ("metadata", "assets"))
    previous = {page["id"]: page for page in old.get("pages") or []}
    result["pages"] = [_share(page, previous.get(page["id"], {}), ("nodes", "slots", "metadata"))
                       for page in new.get("pages") or []]
    return result


@dataclass(slots=True)
class HistoryEntry:
    label: str
    before: dict[str, Any]
    after: dict[str, Any]
    tag: str = ""


class TransactionHistory:
    """Undo/redo por snapshots completos: prioriza correção e reversibilidade."""

    def __init__(self, limit: int = 250) -> None:
        self.limit = max(10, int(limit))
        self._undo: list[HistoryEntry] = []
        self._redo: list[HistoryEntry] = []

    @property
    def can_undo(self) -> bool:
        return bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return bool(self._redo)

    @property
    def undo_label(self) -> str:
        return self._undo[-1].label if self._undo else ""

    @property
    def redo_label(self) -> str:
        return self._redo[-1].label if self._redo else ""

    def capture(self, document: GraphicsDocument) -> dict[str, Any]:
        return document.to_dict()  # já é uma cópia independente

    def push(self, label: str, before: dict[str, Any], after: dict[str, Any]) -> None:
        if before == after:
            return
        if self._undo:
            before = _share_document(before, self._undo[-1].after)
        self._undo.append(HistoryEntry(label=label, before=before, after=_share_document(after, before)))
        if len(self._undo) > self.limit:
            del self._undo[: len(self._undo) - self.limit]
        self._redo.clear()

    @property
    def last(self) -> HistoryEntry | None:
        return self._undo[-1] if self._undo else None

    def join(self, tag: str, *, since: HistoryEntry | None) -> None:
        """Um controle arrastado manda muitas mudanças: todas viram um passo só do Ctrl+Z. ``since``: o último passo de antes."""
        if not tag or not self._undo or self._undo[-1] is since:
            return
        if len(self._undo) > 1 and self._undo[-2].tag == tag and not self._undo[-1].tag:
            last = self._undo.pop()
            self._undo[-1].after = last.after
        self._undo[-1].tag = tag

    def absorb(self, step: HistoryEntry | None) -> None:
        """O que o programa fez sozinho logo depois de ``step`` entra nele: um Ctrl+Z desfaz os dois."""
        if step is not None and len(self._undo) > 1 and self._undo[-2] is step:
            step.after = self._undo.pop().after

    def undo(self, current: GraphicsDocument) -> GraphicsDocument:
        if not self._undo:
            return current
        entry = self._undo.pop()
        self._redo.append(entry)
        return GraphicsDocument.from_dict(plain_copy(entry.before))

    def redo(self, current: GraphicsDocument) -> GraphicsDocument:
        if not self._redo:
            return current
        entry = self._redo.pop()
        self._undo.append(entry)
        return GraphicsDocument.from_dict(plain_copy(entry.after))

    def clear(self) -> None:
        self._undo.clear()
        self._redo.clear()
