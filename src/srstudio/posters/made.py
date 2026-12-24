"""Os cartazes que este computador já gerou (Beta 1.20).

Promoções, Atacado e Cartaz manual deixam uma ficha em ``auditoria-cartazes``. A Central lê as fichas para
abrir o PDF ou imprimir de novo sem refazer o lote.
"""
from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

FOLDER = "auditoria-cartazes"
TITLES = {"promotion": "Promoções", "wholesale": "Atacado", "manual": "Cartaz manual"}


@dataclass(frozen=True, slots=True)
class MadePosters:
    at: datetime
    kind: str
    count: int
    names: tuple[str, ...]
    pdf: Path
    sheet: Path
    replaced: bool = False  # um lote mais novo saiu com este mesmo nome de arquivo

    @property
    def title(self) -> str:
        return TITLES.get(self.kind, "Cartazes")

    @property
    def available(self) -> bool:
        """O botão Imprimir usa sempre o mesmo arquivo: se ele mudou depois, já é outro lote."""
        try:
            return not self.replaced and self.pdf.is_file() and self.pdf.stat().st_mtime <= self.at.timestamp() + 90
        except OSError:
            return False


def record(data_dir: Path, pdf: Path, names: Iterable[str], count: int, *, warnings: Iterable[str] = (), now: datetime | None = None) -> Path:
    """A ficha do Cartaz manual, no mesmo formato das Promoções e do Atacado."""
    now = (now or datetime.now()).astimezone()
    folder = Path(data_dir) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{now:%Y-%m-%d_%H%M%S}_{Path(pdf).stem}.json"
    path.write_text(json.dumps({
        "schema": "SR_CARTAZES_AUDIT_1", "generated_at": now.isoformat(timespec="seconds"), "kind": "manual", "output": str(pdf),
        "generated": int(count), "skipped": 0, "warnings": list(warnings), "products": [{"name": name} for name in names],
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def recent(data_dir: Path, limit: int = 12) -> list[MadePosters]:
    folder = Path(data_dir) / FOLDER
    try:
        sheets = sorted(folder.glob("*.json"), key=lambda path: path.name, reverse=True)
    except OSError:
        return []
    found: list[MadePosters] = []
    seen: set[str] = set()
    for sheet in sheets:
        if len(found) >= limit:
            break
        try:
            data = json.loads(sheet.read_text(encoding="utf-8"))
            at = datetime.fromisoformat(data["generated_at"])
            names = tuple(dict.fromkeys(str(item.get("name") or "") for item in data.get("products", [])))
            found.append(MadePosters(at.astimezone(), str(data.get("kind") or ""), int(data.get("generated") or 0),
                                     tuple(name for name in names if name), Path(str(data["output"])), sheet, str(data["output"]) in seen))
            seen.add(str(data["output"]))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue  # ficha incompleta não esconde as outras
    return found


def prune_manual(folder: Path, keep: int = 80) -> int:
    """Os PDFs do Cartaz manual que foram direto para a impressora: guarda os mais novos."""
    removed = 0
    try:
        files = sorted(Path(folder).glob("*.pdf"), key=lambda path: path.stat().st_mtime, reverse=True)
    except OSError:
        return 0
    for path in files[keep:]:
        try:
            path.unlink()
            removed += 1
        except OSError:
            continue
    return removed


__all__ = ["MadePosters", "TITLES", "prune_manual", "recent", "record"]
