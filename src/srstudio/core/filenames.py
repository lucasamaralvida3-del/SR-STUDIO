"""O nome que a pessoa digitou fica inteiro no arquivo, mesmo quando tem uma data com ponto."""
from __future__ import annotations

from pathlib import Path

# Só o que é mesmo final de arquivo. Em "Ofertas 24.12" o ".12" é a data, e trocá-lo gravava por cima de "Ofertas 24".
KNOWN = frozenset(""".pdf .png .jpg .jpeg .webp .bmp .gif .tif .tiff .svg .psd .psb .mp4 .mov .avi .wmv .srproject .srpack .srscene .zip .xlsx .xlsm .xls .csv
.pptx .ppt .potx .docx .doc .txt .json .bin .tmp""".split())


def with_extension(target: str | Path, extension: str) -> Path:
    """Troca o final pelo certo quando ele é mesmo um final (".png", ".tmp"); números, espaços e maiúsculas são parte do nome."""
    path = Path(target)
    if path.suffix.lower() == extension.lower():
        return path
    ending = path.suffix.lower() in KNOWN or (path.suffix[1:].isalpha() and path.suffix.islower())
    return path.with_suffix(extension) if ending else path.with_name(path.name.rstrip(". ") + extension)


__all__ = ["with_extension"]
