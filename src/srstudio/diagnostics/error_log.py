"""Registro de erros que, no programa instalado, sumiam sem deixar rastro."""
from __future__ import annotations

import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

from srstudio.core.plain_error import plain_error  # já carregado: se o antivírus tirar o programa do lugar, ainda dá para avisar

NAME = "erros.log"
_LIMIT = 512 * 1024


def log_error(directory: str | Path, where: str, exc_type, exc, trace) -> Path | None:
    """Acrescenta o erro ao registro. Nunca levanta outro erro por causa disso."""
    try:
        root = Path(directory)
        root.mkdir(parents=True, exist_ok=True)
        path = root / NAME
        if path.is_file() and path.stat().st_size > _LIMIT:
            path.replace(root / "erros.anterior.log")
        text = "".join(traceback.format_exception(exc_type, exc, trace))
        with path.open("a", encoding="utf-8", errors="replace") as output:
            output.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] {where}\n{text}")
        return path
    except OSError:
        return None


_noted: set[tuple[str, str]] = set()
_home: list[Path] = []


def note_error(where: str, exc: BaseException | None = None) -> None:
    """Chame dentro do ``except`` quando o programa segue sem avisar: a falha fica no registro, uma vez por abertura."""
    exc = exc or sys.exc_info()[1]
    if exc is None or (where, type(exc).__name__) in _noted:
        return
    _noted.add((where, type(exc).__name__))
    log_error(_home[0] if _home else Path.home() / ".srstudio5" / "logs", where, type(exc), exc, exc.__traceback__)


def explain(where: str, exc: BaseException) -> str:
    """Guarda o detalhe no registro e devolve a frase para a pessoa."""
    if not isinstance(exc, ValueError):  # ValueError é aviso nosso ("escolha uma planilha"), não defeito
        note_error(where, exc)
    return plain_error(exc)


def watch_threads(directory: str | Path) -> None:
    """Uma tarefa em segundo plano que falha também fica registrada."""
    _home[:] = [Path(directory)]
    previous = threading.excepthook

    def hook(args) -> None:
        if args.exc_type is not SystemExit:
            log_error(directory, f"tarefa {args.thread.name if args.thread else ''}", args.exc_type, args.exc_value, args.exc_traceback)
        if previous is not threading.__excepthook__:
            previous(args)
    if not getattr(previous, "_sr_hook", False):
        hook._sr_hook = True
        threading.excepthook = hook
