"""Salvar um arquivo sem susto no Windows da loja.

Todo lugar que salva grava ao lado e troca com ``os.replace``. Duas coisas estragavam isso:

- o antivírus, o Excel ou o outro programa do SR Studio lendo o arquivo por um instante: a troca falhava. Aqui ela insiste um pouco;
- faltar luz logo depois de salvar: o Windows já tinha trocado o nome, mas o conteúdo ainda estava na memória, e o arquivo voltava vazio.
  Aqui o conteúdo dos nossos dados vai para o disco antes da troca.
"""
from __future__ import annotations

import os
import time

TRIES, WAIT = 8, .05
OURS = (".json", ".srproject", ".srscene", ".srpack")
LIGHT = ("notificacoes", "cache")  # refaz-se sozinho e é gravado toda hora: esperar o disco aqui só deixava a tela pesada


def _to_disk(path) -> None:
    try:
        with open(path, "r+b") as file:
            os.fsync(file.fileno())
    except OSError:
        pass  # a troca ainda vale; só não fica garantida contra falta de luz


def install() -> bool:
    """Vale para o programa todo e pode ser chamado mais de uma vez."""
    if getattr(os.replace, "_sr_steady", False):
        return True
    real = os.replace

    def replace(src, dst, **more):
        name = os.fspath(dst)
        if isinstance(name, str) and name.lower().endswith(OURS) and not any(part in LIGHT for part in name.replace("\\", "/").split("/")):
            _to_disk(src)
        for left in range(TRIES - 1, -1, -1):
            try:
                return real(src, dst, **more)
            except PermissionError:
                if not left or os.path.isdir(dst) or not os.path.exists(src):
                    raise
                time.sleep(WAIT)

    replace._sr_steady, replace._sr_real = True, real
    os.replace = replace
    return True


__all__ = ["install"]
