"""O trabalho de ontem que ninguém salvou. O programa sempre guardou uma cópia ao fechar, mas ela só aparecia depois de uma queda."""
from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

LOOK = 12  # quantas cópias olhar: quem abre e fecha sem usar deixa cópias vazias na frente
DAYS = 30


@dataclass(slots=True)
class Unsaved:
    path: Path
    project_id: str
    when: datetime
    products: int
    saved_as: str = ""  # o arquivo do projeto, quando ele já foi salvo e mudou depois


def _read(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}
    return payload if isinstance(payload, dict) else {}


def _has_flyer(package: Path) -> bool:
    try:
        with zipfile.ZipFile(package) as archive:
            scene = json.loads(archive.read("scene.json"))
        return any(page.get("nodes") for page in scene.get("pages") or [])
    except (OSError, ValueError, KeyError, AttributeError, zipfile.BadZipFile):
        return False


def last_unsaved(copies: Iterable[Path], saved: Iterable[str], packages: Path, *, current: str = "", now: datetime | None = None) -> Unsaved | None:
    """A cópia mais nova que tem alguma coisa dentro e que não está em nenhum projeto salvo."""
    now = now or datetime.now()
    files: dict[str, tuple[str, dict[str, Any]]] | None = None
    for copy in list(copies)[:LOOK]:
        try:
            when = datetime.fromtimestamp(copy.stat().st_mtime)
        except OSError:
            continue
        if (now - when).days > DAYS:
            return None
        payload = _read(copy)
        identity = str(payload.get("id") or "")
        products = payload.get("products") or []
        if not identity or identity == current or not (products or _has_flyer(packages / f"{identity}.srscene")):
            continue
        if files is None:
            files = {str(found.get("id") or ""): (path, found) for path in saved if (found := _read(Path(path)))}
        path, kept = files.get(identity, ("", {}))
        if kept and all(kept.get(key) == payload.get(key) for key in ("products", "pages", "settings", "name", "campaign")):
            continue  # está igual ao arquivo salvo
        return Unsaved(copy, identity, when, len(products), path)
    return None


__all__ = ["Unsaved", "last_unsaved"]
