"""Limpa os cartazes prontos que ninguém usa há semanas.

Cada preço ou validade nova gera um PDF e uma imagem em 300 dpi na pasta de cache, e nada saía de
lá. São só cópias: se a oferta antiga voltar, o SR Studio monta o cartaz de novo.
"""
from __future__ import annotations

import os
import time
from pathlib import Path

KEEP_DAYS = 45
FOLDERS = ("poster-staging", "poster-previews")
KINDS = {".png", ".pdf"}


def mark_used(path: Path, *, now: float | None = None) -> None:
    """Um cartaz reaproveitado conta como novo (anota no máximo uma vez por semana)."""
    now = time.time() if now is None else now
    try:
        if now - path.stat().st_mtime > 7 * 86400:
            os.utime(path, (now, now))
    except OSError:
        pass


def prune_posters(cache: Path | None = None, *, days: int = KEEP_DAYS, now: float | None = None) -> tuple[int, int]:
    """Apaga só PNG e PDF parados há mais de ``days`` dias. Devolve (arquivos, bytes)."""
    cache = Path(cache) if cache is not None else Path.home() / ".srstudio5" / "cache"
    limit = (time.time() if now is None else now) - days * 86400
    files = size = 0
    for name in FOLDERS:
        folder = cache / name
        if not folder.is_dir() or folder.is_symlink():
            continue
        for root, _folders, names in os.walk(folder):  # não segue atalhos para fora da pasta
            for item in names:
                path = Path(root) / item
                if path.suffix.lower() not in KINDS:
                    continue
                try:
                    stat = path.lstat()
                    if stat.st_mtime >= limit:
                        continue
                    path.unlink()
                except OSError:
                    continue  # aberto em outro programa: fica para a próxima vez
                files += 1
                size += stat.st_size
    return files, size


def prune_reports(folder: Path, *, days: int = 180, now: float | None = None) -> int:
    """As conferências de cada PDF de cartazes servem para tirar dúvidas dos últimos meses, não para sempre."""
    limit, removed = (time.time() if now is None else now) - days * 86400, 0
    for path in folder.glob("*.json") if folder.is_dir() else ():
        try:
            if path.stat().st_mtime < limit:
                path.unlink()
                removed += 1
        except OSError:
            continue
    return removed


def poster_cache_size(cache: Path) -> int:
    """Quanto os cartazes prontos ocupam, em bytes."""
    total = 0
    for name in FOLDERS:
        for root, _folders, names in os.walk(Path(cache) / name):
            for item in names:
                try:
                    total += (Path(root) / item).lstat().st_size
                except OSError:
                    continue
    return total
