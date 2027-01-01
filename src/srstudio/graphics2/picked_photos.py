"""Foto escolhida no computador (Downloads, pendrive, WhatsApp) some depois, e o encarte não exportava mais (Beta 2.22).

Ao entrar no encarte ela ganha uma cópia guardada; na exportação, a que sumiu volta dessa cópia.
"""
from __future__ import annotations

import os
import shutil
import time
from hashlib import sha256
from pathlib import Path

KEEP_DAYS = 180
LIMIT = 50 * 1024 * 1024


def _home() -> Path:
    return Path.home() / ".srstudio5"


def _kept(source: str) -> Path:
    path = Path(source)
    return _home() / "graphics2" / "fotos-usadas" / f"{sha256(os.path.normcase(str(path)).encode()).hexdigest()[:32]}{path.suffix.lower()}"


def keep(source: str | Path) -> None:
    """Guarda uma cópia do que está fora das pastas do programa. Sem espaço ou sem acesso, a foto entra do mesmo jeito."""
    path = Path(source)
    ours = (_home(), Path(__file__).resolve().parents[1], Path(os.environ.get("LOCALAPPDATA") or _home()) / "SRStudio")
    if any(folder in path.parents for folder in ours):
        return
    try:
        target = _kept(str(path))
        if path.stat().st_size > LIMIT:
            return
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_name(target.name + ".parte")
        shutil.copyfile(path, partial)
        os.replace(partial, target)
    except OSError:
        return


def bring_back(document) -> int:
    """Troca cada foto que sumiu pela cópia guardada. Devolve quantas voltaram."""
    asked: dict[str, str] = {}

    def found(source: str) -> str:
        if source not in asked:
            asked[source] = source
            try:
                if source and "://" not in source and not source.startswith("data:") and not Path(source).is_file() and (copy := _kept(source)).is_file():
                    os.utime(copy)
                    asked[source] = str(copy)
            except (OSError, ValueError):
                pass
        return asked[source]

    for asset in document.assets.values():
        asset.source = found(str(asset.source or ""))
    for page in document.pages:
        for node in page.nodes.values():
            if bound := str(node.metadata.get("bound_image_source") or ""):
                node.metadata["bound_image_source"] = found(bound)
    return sum(source != now for source, now in asked.items())


def prune(now: float | None = None) -> None:
    """Cópias sem uso há meio ano saem."""
    limit = (time.time() if now is None else now) - KEEP_DAYS * 86400
    folder = _home() / "graphics2" / "fotos-usadas"
    for path in folder.iterdir() if folder.is_dir() else ():
        try:
            if path.stat().st_mtime < limit:
                path.unlink()
        except OSError:
            continue


__all__ = ["bring_back", "keep", "prune"]
