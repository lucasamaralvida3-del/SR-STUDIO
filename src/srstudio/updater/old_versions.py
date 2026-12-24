"""Apaga as cópias do programa inteiro que cada atualização deixava para trás.

Antes de trocar os arquivos, o Launcher guarda a versão instalada em ``SRStudio/Backups`` para voltar atrás se a
atualização falhar. Pelo pacote completo ele nunca apagava essas cópias: perto de 1 GB por versão. Se o SR Studio abriu, a
atualização deu certo. Fica só a cópia mais nova, por uma semana.

Só entram pastas com o nome que o Launcher dá. Produtos, encartes, fotos e a cópia de segurança moram em outros lugares.
"""
from __future__ import annotations

import os
import re
import shutil
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .beta_access import sr_home

KEEP_DAYS = 7
RESTING_HOURS = 6  # uma atualização pode estar usando a pasta agora
BACKUP = re.compile(r"(bundle_)?\d{8}_\d{6}")
STAGE = re.compile(r"(bundle_)?\d{8}_\d{6}|delta_[0-9a-f]{32}")  # sobra de atualização interrompida


@dataclass(frozen=True, slots=True)
class Copy:
    path: Path
    age: float  # segundos desde que foi feita


def _found(folder: Path, name: re.Pattern[str], now: float) -> list[Copy]:
    """Da mais nova para a mais antiga. Atalho para outra pasta não conta."""
    found = []
    try:
        entries = list(os.scandir(folder))
    except OSError:
        return []
    for entry in entries:
        try:
            if name.fullmatch(entry.name) and entry.is_dir(follow_symlinks=False) and not getattr(entry, "is_junction", bool)():
                found.append(Copy(Path(entry.path), max(0.0, now - entry.stat(follow_symlinks=False).st_mtime)))
        except OSError:
            continue
    return sorted(found, key=lambda item: item.age)


def leftovers(home: Path | None = None, *, everything: bool = False, now: float | None = None) -> list[Path]:
    """O que já pode ser apagado. ``everything``: a pessoa pediu, então nem a mais nova fica."""
    home, now = home or sr_home(), time.time() if now is None else now
    if (home / "Backups").is_symlink() or (home / "Staging").is_symlink():
        return []
    backups = _found(home / "Backups", BACKUP, now)
    old = backups if everything else [item for index, item in enumerate(backups) if index or item.age > KEEP_DAYS * 86400]
    return [item.path for item in [*old, *_found(home / "Staging", STAGE, now)] if item.age > RESTING_HOURS * 3600]


def _files(folder: Path) -> Iterator[int]:
    for root, _folders, names in os.walk(folder):
        for name in names:
            try:
                yield (Path(root) / name).lstat().st_size
            except OSError:
                continue


def copies_size(home: Path | None = None) -> int:
    """Quanto as cópias de versões antigas ocupam, em bytes."""
    home = home or sr_home()
    now = time.time()
    return sum(sum(_files(item.path)) for item in [*_found(home / "Backups", BACKUP, now), *_found(home / "Staging", STAGE, now)])


def _unlock(remove, path: str, _error) -> None:
    """Arquivo só de leitura: no Windows ele segura a pasta inteira. O que está em uso fica para a próxima vez."""
    try:
        os.chmod(path, 0o700)
        remove(path)
    except OSError:
        pass


def prune_versions(home: Path | None = None, *, everything: bool = False, now: float | None = None) -> tuple[int, int]:
    """Devolve (cópias apagadas, bytes liberados)."""
    count = size = 0
    for path in leftovers(home, everything=everything, now=now):
        before = sum(_files(path))
        shutil.rmtree(path, onerror=_unlock)
        left = sum(_files(path)) if path.exists() else 0
        size += before - left
        count += not path.exists()
    return count, size


__all__ = ["copies_size", "leftovers", "prune_versions"]
