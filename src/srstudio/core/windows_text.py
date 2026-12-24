"""Como ler o que o PowerShell escreve.

A saída vem na página de código do console (850 no Windows em português), não na do sistema (1252). Lida errado, um "É" no
nome do arquivo derrubava a leitura inteira: o lote de cartazes parava e o resto saía um por um, abrindo o PowerPoint a cada vez.
"""
from __future__ import annotations

import codecs


def _console() -> str:
    try:
        return codecs.lookup("oem").name  # só existe no Windows
    except LookupError:
        return "utf-8"


CONSOLE_TEXT: dict[str, str] = {"encoding": _console(), "errors": "replace"}

__all__ = ["CONSOLE_TEXT"]
