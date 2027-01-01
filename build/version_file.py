from __future__ import annotations

"""Identificação que o Windows mostra em Propriedades > Detalhes: nome, empresa e versão dos dois programas.

Sem ela o arquivo sai anônimo, e um programa anônimo é mais fácil de o antivírus desconfiar.
"""

from pathlib import Path
import re

COMPANY = "Supermercado Rodrigues"
PRODUCT = "SR Studio"


def version_numbers(name: str) -> tuple[int, int, int, int]:
    """``Beta 2.20`` vira (2, 20, 0, 0)."""
    parts = [min(int(part), 65535) for part in re.findall(r"\d+", name)[:4]]
    return tuple((parts + [0, 0, 0, 0])[:4])


def version_text(*, description: str, filename: str, version_name: str) -> str:
    numbers = version_numbers(version_name)
    dotted = ".".join(str(number) for number in numbers)
    rows = {"CompanyName": COMPANY, "FileDescription": description, "FileVersion": dotted, "InternalName": Path(filename).stem,
            "LegalCopyright": COMPANY, "OriginalFilename": filename, "ProductName": PRODUCT, "ProductVersion": version_name}
    strings = ",\n        ".join(f"StringStruct({key!r}, {value!r})" for key, value in rows.items())
    return f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('041604B0', [
        {strings}])]),
    VarFileInfo([VarStruct('Translation', [0x0416, 1200])])
  ]
)
"""


def write_version_file(target: Path, *, description: str, filename: str, version_name: str) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(version_text(description=description, filename=filename, version_name=version_name), encoding="utf-8")
    return target
