"""A fila do recorte automático: uma foto por vez, fora da linha da tela."""
from __future__ import annotations

import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import product_cutout


NEW_PHOTOS_KEY = "photos_just_arrived"  # o encarte acabou de nascer de uma planilha


@dataclass(frozen=True, slots=True)
class Task:
    source: str
    node_id: str = ""  # vazio: todos os produtos do encarte que usam a foto
    force: bool = False


def stored_cut(source: str) -> str:
    """A foto da biblioteca que ainda tinha fundo passa a ser a recortada, para os próximos encartes. Devolve o caminho dela."""
    from .image_replace import _same_local_source
    from .product_image_library import read_product_links, store_product_image
    made = product_cutout.imported_photo(source)
    if not made.done:
        return ""
    path = str(made.path)
    for key, link in read_product_links().items():
        if _same_local_source(link["image_path"], source):
            path = store_product_image(key, str(link.get("name") or ""), str(made.path))["image_path"]
    return path


class CutoutQueue:
    def __init__(self, done: Callable[[dict[str, Any]], None], *, idle: float = 20.0) -> None:
        self._done, self._idle = done, idle
        self._tasks: deque[Task] = deque()
        self._now: Task | None = None
        self._bell = threading.Condition()
        self._thread: threading.Thread | None = None

    @property
    def waiting(self) -> int:
        with self._bell:
            return len(self._tasks) + (self._now is not None)

    def add(self, task: Task) -> bool:
        with self._bell:
            if task == self._now or task in self._tasks:
                return False
            # A foto que a pessoa acabou de pôr no encarte passa na frente das da lista de produtos.
            position = next((index for index, item in enumerate(self._tasks) if not item.node_id), len(self._tasks)) if task.node_id else len(self._tasks)
            self._tasks.insert(position, task)
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, name="sr-recorte", daemon=True)
                self._thread.start()
            self._bell.notify()
        return True

    def _work(self) -> None:
        while True:
            with self._bell:
                if not self._tasks:
                    self._bell.wait(self._idle)
                if not self._tasks:
                    self._thread = None
                    break
                self._now = task = self._tasks.popleft()
            answer = self._cut(task)
            with self._bell:
                self._now = None
                answer["left"] = sum(not item.node_id for item in self._tasks)  # só as da lista de produtos
            self._done(answer)
        product_cutout.release()

    @staticmethod
    def _cut(task: Task) -> dict[str, Any]:
        answer: dict[str, Any] = {"source": task.source, "node_id": task.node_id, "force": task.force, "cut": "", "note": ""}
        try:
            if not task.node_id:
                answer["cut"] = stored_cut(task.source)
            else:
                made = product_cutout.cut_photo(task.source, force=True) if task.force else product_cutout.imported_photo(task.source, trim=False)
                answer.update(cut=str(made.path) if made.done else "", note=made.note)
        except Exception as exc:  # noqa: BLE001 - a foto original continua no encarte
            answer["note"] = str(exc) if isinstance(exc, ValueError) else f"Não consegui tirar o fundo ({type(exc).__name__}); a foto ficou como estava."
        return answer


def photos_with_background(document, only: set[str] | None = None) -> list[str]:
    """As fotos dos produtos do encarte que ainda têm fundo (``only``: só entre estas). Lê cada arquivo: chame fora da tela."""
    from PIL import Image

    from .image_autofit import fitted_product_source, source_path
    found = [str(item.get("image_path") or item.get("image") or "") for item in document.metadata.get("products") or [] if isinstance(item, dict)]
    for page in document.pages:
        for slot in page.slots.values():
            node = page.nodes.get(str(slot.node_by_role.get("image") or ""))
            if node is not None:
                found.append(fitted_product_source(document, node))
    result = []
    for source in dict.fromkeys(found):
        if not source or source.startswith(("http://", "https://")) or (only is not None and source not in only):
            continue
        path: Path = source_path(source)
        try:
            with Image.open(path) as image:
                if not product_cutout.already_cut(image):
                    result.append(str(path))
        except (OSError, ValueError):
            continue
    return result


__all__ = ["NEW_PHOTOS_KEY", "CutoutQueue", "Task", "photos_with_background", "stored_cut"]
