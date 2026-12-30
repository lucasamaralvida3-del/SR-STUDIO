"""O encarte aberto pelo projeto do SR Studio continua sendo o do projeto.

"Salvar" em outra pasta e trocar o layout por um PPTX faziam o Estúdio passar a guardar o trabalho no endereço do arquivo
escolhido. O SR Studio, ao reabrir, procurava no do projeto e mostrava o encarte como estava antes disso.
"""
from __future__ import annotations

import os
from pathlib import Path

from .legacy_merge import LEGACY_SOURCE_SNAPSHOT_KEY
from .model import GraphicsDocument

COPIES = (".previous.srscene", ".saved.srscene", ".anterior.srscene")  # cópias de segurança ao lado do encarte do projeto
STARTED_OVER = "started_over"
RESCUED = "rescued_flyer"  # o arquivo do encarte estava estragado: "copia" quando voltou de uma cópia, "novo" quando não havia nenhuma
LINKS = ("legacy_project_id", "legacy_source_fingerprint", LEGACY_SOURCE_SNAPSHOT_KEY)


def project_package(source: str | Path | None) -> Path | None:
    """O arquivo do projeto, quando foi por ele que o Estúdio abriu."""
    if os.environ.get("SR_GRAPHICS_ENGINE_2_BRIDGE", "").strip() != "1" or not os.environ.get("SR_GRAPHICS_ENGINE_2_SOURCE_PROJECT", "").strip():
        return None
    path = Path(source) if source is not None else None
    return path if path is not None and path.suffix.lower() == ".srscene" else None


def keep_link(new: GraphicsDocument, old: GraphicsDocument) -> None:
    """``new`` entra no lugar de ``old``: o projeto precisa reconhecê-lo quando for reaberto."""
    new.id = old.id
    for key in LINKS:
        if key in old.metadata:
            new.metadata[key] = old.metadata[key]
        else:
            new.metadata.pop(key, None)


def replaced_flyer(package: Path) -> Path:
    """O encarte que saiu de cena quando a lista do projeto virou outra promoção."""
    return package.with_name(package.stem + ".anterior.srscene")


__all__ = ["COPIES", "RESCUED", "STARTED_OVER", "keep_link", "project_package", "replaced_flyer"]
