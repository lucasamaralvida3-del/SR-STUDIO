"""Um banco de dados estragado (queda de luz, disco com defeito) não pode impedir o SR Studio de abrir.

Na abertura, o banco que não dá para ler é guardado ao lado, sem apagar, e volta a cópia boa mais nova deste PC.
A cópia é feita uma vez por dia, depois de o banco passar na conferência inteira do próprio SQLite.
"""
from __future__ import annotations

import os
import sqlite3
import time
from contextlib import closing
from datetime import datetime
from pathlib import Path

NAMES = {"products.sqlite3": "produtos e custos", "atacado-history.sqlite3": "histórico do Atacado", "android-requests/requests.sqlite3": "pedidos do celular"}
TAILS = ("-wal", "-shm", "-journal")
COPY = ".copia"
EVERY = 20 * 3600
KEEP_BROKEN = 3


def _readable(path: Path, *, whole: bool = False) -> bool:
    """``False`` só quando o arquivo está mesmo estragado; preso por outro programa não é estragado."""
    if path.is_dir():
        return False
    try:
        with closing(sqlite3.connect(path, timeout=5)) as con:
            for (table,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                con.execute(f'SELECT 1 FROM "{table}" LIMIT 1').fetchone()
            return not whole or con.execute("PRAGMA quick_check(1)").fetchone()[0] == "ok"
    except sqlite3.OperationalError:
        return True
    except (sqlite3.DatabaseError, UnicodeDecodeError):
        return False


def _aside(path: Path) -> Path:
    kept = path.with_name(f"{path.name}.estragado-{datetime.now():%Y%m%d-%H%M%S-%f}")
    os.replace(path, kept)
    for tail in TAILS:  # o diário do banco velho não pode ser aplicado no novo
        extra = path.with_name(path.name + tail)
        if extra.exists():
            os.replace(extra, kept.with_name(kept.name + tail))
    old = sorted(item for item in path.parent.glob(f"{path.name}.estragado-*") if not item.name.endswith(TAILS) and item.is_file())
    for item in old[:-KEEP_BROKEN]:
        for tail in ("", *TAILS):
            item.with_name(item.name + tail).unlink(missing_ok=True)
    return kept


def heal(home: Path | None = None) -> str:
    """Antes de abrir qualquer banco. Devolve o recado para a pessoa, ou vazio."""
    root, told = home or Path.home() / ".srstudio5", []
    for name, what in NAMES.items():
        path = root / name
        copy = path.with_name(path.name + COPY)
        empty = path.is_file() and path.stat().st_size == 0  # sem cópia, um banco vazio é só um banco novo
        if not path.exists() or (not copy.is_file() if empty else _readable(path)):
            continue
        try:
            _aside(path)
            if copy.is_file() and _readable(copy, whole=True):
                made = datetime.fromtimestamp(copy.stat().st_mtime)
                with closing(sqlite3.connect(copy)) as source, closing(sqlite3.connect(path)) as target:
                    source.backup(target)
                told.append(f"O arquivo de {what} estava estragado. Voltei a cópia de {made:%d/%m às %H:%M}.")
            else:
                told.append(f"O arquivo de {what} estava estragado e começou vazio. O antigo ficou guardado. Em Configurações dá para voltar uma cópia de segurança.")
        except (OSError, sqlite3.Error):
            continue  # quem abre o banco mostra o motivo
    return " ".join(told)


def keep_copies(home: Path | None = None, *, now: float | None = None) -> int:
    """Uma cópia por dia de cada banco, só do que está inteiro. Roda em segundo plano."""
    root, made = home or Path.home() / ".srstudio5", 0
    for name in NAMES:
        path = root / name
        copy = path.with_name(path.name + COPY)
        working = copy.with_name(copy.name + ".tmp")
        try:
            if not path.is_file() or copy.is_file() and (now or time.time()) - copy.stat().st_mtime < EVERY or not _readable(path, whole=True):
                continue
            working.unlink(missing_ok=True)
            with closing(sqlite3.connect(path, timeout=10)) as source, closing(sqlite3.connect(working)) as target:
                source.backup(target, pages=400, sleep=.01)  # aos poucos: não segura quem está gravando
            with closing(sqlite3.connect(working)) as target:
                target.execute("PRAGMA journal_mode=DELETE")
            os.replace(working, copy)
            made += 1
        except (OSError, sqlite3.Error):
            working.unlink(missing_ok=True)
    return made


__all__ = ["heal", "keep_copies"]
