"""O encarte aberto pelo projeto do SR Studio continua sendo o do projeto.

"Salvar" em outra pasta e trocar o layout por um PPTX faziam o Estúdio passar a guardar o trabalho no endereço do arquivo
escolhido. O SR Studio, ao reabrir, procurava no do projeto e mostrava o encarte como estava antes disso.
"""
from __future__ import annotations

import os
from pathlib import Path

from .legacy_merge import LEGACY_SOURCE_SNAPSHOT_KEY
from .model import GraphicsDocument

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


__all__ = ["keep_link", "project_package"]
