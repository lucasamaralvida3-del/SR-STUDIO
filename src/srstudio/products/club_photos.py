"""A foto do produto no banco de imagens do SR Studio, para o Clube (Beta 2.13).

A mesma busca do Estúdio de Encartes: a escolhida pela pessoa, a aprovada no banco e a dos encartes. Só entra sozinha a do mesmo produto, da mesma marca e do mesmo
peso; as parecidas aparecem para a pessoa escolher.
"""
from __future__ import annotations

import re
import threading
from collections.abc import Iterable
from pathlib import Path

from srstudio.products.club_send import Photo, square
from srstudio.products.match import score, words

LIKE, MOST = .62, 4
GROUPS = {"chosen": "Escolhida por você", "bank": "Do banco de imagens", "studio": "Dos encartes"}


def _read(path: str | Path, origin: str, *, sure: bool = True) -> Photo | None:
    try:
        return Photo(square(Path(path).read_bytes()), origin, sure)
    except (OSError, ValueError):
        return None


class PhotoBank:
    """Lê o banco uma vez por conferência; ``refresh`` esquece o que leu."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.refresh()

    def refresh(self) -> None:
        with self._lock:
            self._links = None
            self._gallery = None
            self._starts: dict[str, list] = {}

    def items(self) -> list:
        """As fotos do banco que já podem ser usadas."""
        from srstudio.graphics2.studio_gallery import load_gallery

        with self._lock:
            if self._gallery is None:
                self._gallery = [item for item in load_gallery().items if item.group in GROUPS and item.path]
                for item in self._gallery:
                    for word in words(item.name):
                        self._starts.setdefault(word[:4], []).append(item)
            return self._gallery

    def exact(self, names: Iterable[str], codes: Iterable[str] = ()) -> Photo | None:
        from srstudio.graphics2.legacy_image_bank_bridge import complete_product_image
        from srstudio.graphics2.product_image_library import read_product_links

        codes = list(codes)
        with self._lock:
            if self._links is None:
                self._links = read_product_links()
            for number, name in enumerate(dict.fromkeys(filter(None, map(_clean, names)))):
                code = codes[number] if number < len(codes) else ""
                found = complete_product_image({"name": name, "code": code, "ean": code}, manual_links=self._links)
                path = str(found.get("image_path") or "")
                if path and not path.startswith(("http://", "https://")) and (photo := _read(path, "Do banco de imagens")):
                    return photo
        return None

    def ranked(self, text: str, most: int = 60, least: float = LIKE) -> list:
        """As fotos mais parecidas com este nome."""
        items = self.items()
        seen = {id(item): item for word in words(text) for item in self._starts.get(word[:4], ())} if items else {}
        rows = sorted((((score(text, item.name) + score(item.name, text)) / 2, item) for item in seen.values()), key=lambda row: (-row[0], row[1].name))
        return [item for points, item in rows if points >= least][:most]

    def like(self, name: str) -> list[Photo]:
        found, seen = [], set()
        for item in self.ranked(_clean(name), MOST * 2):
            if item.path not in seen and len(found) < MOST and (photo := _read(item.path, f"Parecida: {item.name}", sure=False)):
                seen.add(item.path)
                found.append(photo)
        return found


def _clean(name: str) -> str:
    return re.sub(r"^V\s+|\s+SABORES$", "", " ".join(str(name or "").upper().split()))


__all__ = ["GROUPS", "PhotoBank"]
