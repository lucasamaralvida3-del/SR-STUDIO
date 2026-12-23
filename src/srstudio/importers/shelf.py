"""Estante das planilhas importadas (Beta 1.26).

Cada planilha que entra no SR Studio fica guardada como veio, com o enunciado, a validade e quantos produtos tinha.
Achar a oferta do ano passado deixa de depender de lembrar em que pasta ou conversa o arquivo ficou.
"""
from __future__ import annotations

import json
import shutil
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import date, datetime
from hashlib import sha256
from pathlib import Path

from srstudio.core.promo_dates import find_period

KINDS = {"promotion": "Promoções", "wholesale": "Atacado", "flyer": "Encarte"}
MOST = 600  # planilhas guardadas; passando disso, sai a que não é usada há mais tempo
TYPES = {".xlsx", ".xlsm", ".pdf"}


@dataclass(slots=True)
class Sheet:
    id: str
    name: str
    kind: str
    titles: list[str]
    validity: str
    products: int
    added_at: str
    used_at: str

    @property
    def title(self) -> str:
        return " · ".join(self.titles) or Path(self.name).stem

    @property
    def day(self) -> date:
        """O dia da oferta; sem validade, o dia em que a planilha entrou."""
        added = datetime.fromisoformat(self.added_at).date()
        period = find_period(self.validity, today=added) if self.validity else None
        return period.start if period else added


def _file_id(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()[:20]


class SheetShelf:
    def __init__(self, root: str | Path | None = None) -> None:
        self.root = Path(root) if root is not None else Path.home() / ".srstudio5" / "planilhas"

    @property
    def _index(self) -> Path:
        return self.root / "planilhas.json"

    def _read(self) -> dict[str, Sheet]:
        try:
            raw = json.loads(self._index.read_text(encoding="utf-8"))
            return {row["id"]: Sheet(**{key: row[key] for key in Sheet.__dataclass_fields__}) for row in raw["sheets"]}
        except (OSError, ValueError, KeyError, TypeError):
            return {}

    def _write(self, sheets: Iterable[Sheet]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        working = self._index.with_suffix(".tmp")
        working.write_text(json.dumps({"sheets": [asdict(sheet) for sheet in sheets]}, ensure_ascii=False, indent=1), encoding="utf-8")
        working.replace(self._index)

    def path(self, sheet: Sheet) -> Path:
        return self.root / sheet.id / sheet.name

    def keep(self, source: str | Path, *, kind: str, titles: Iterable[str] = (), validity: str = "", products: int = 0) -> Sheet | None:
        """Guarda uma cópia. A mesma planilha importada de novo só atualiza a ficha dela."""
        source = Path(source)
        if source.suffix.lower() not in TYPES or not source.is_file():
            return None
        now = datetime.now().isoformat(timespec="seconds")
        sheets, key = self._read(), _file_id(source)
        clean = list(dict.fromkeys(text for title in titles if (text := " ".join(str(title or "").split()).strip(" !"))))[:6]
        old = sheets.get(key)
        sheet = Sheet(key, old.name if old else source.name, kind, clean or (old.titles if old else []), validity or (old.validity if old else ""),
                      products or (old.products if old else 0), old.added_at if old else now, now)
        target = self.path(sheet)
        if not target.is_file():
            target.parent.mkdir(parents=True, exist_ok=True)
            working = target.with_name(target.name + ".tmp")
            shutil.copyfile(source, working)
            working.replace(target)
        sheets[key] = sheet
        for extra in sorted(sheets.values(), key=lambda item: item.used_at, reverse=True)[MOST:]:
            sheets.pop(extra.id)
            shutil.rmtree(self.root / extra.id, ignore_errors=True)
        self._write(sheets.values())
        return sheet

    def list(self, text: str = "", kind: str = "") -> list[Sheet]:
        """Da oferta mais nova para a mais antiga. A busca olha enunciado, arquivo, validade e mês."""
        from srstudio.diagnostics.day_panel import fold
        words = fold(text).split()
        months = ("JANEIRO", "FEVEREIRO", "MARCO", "ABRIL", "MAIO", "JUNHO", "JULHO", "AGOSTO", "SETEMBRO", "OUTUBRO", "NOVEMBRO", "DEZEMBRO")
        found = []
        for sheet in self._read().values():
            if kind and sheet.kind != kind or not self.path(sheet).is_file():
                continue
            day = sheet.day
            where = fold(f"{sheet.title} {sheet.name} {sheet.validity} {day:%d/%m/%Y} {months[day.month - 1]} {day.year}")
            if all(word in where for word in words):
                found.append(sheet)
        return sorted(found, key=lambda sheet: (sheet.day, sheet.used_at), reverse=True)

    def remove(self, sheet: Sheet) -> None:
        sheets = self._read()
        sheets.pop(sheet.id, None)
        self._write(sheets.values())
        shutil.rmtree(self.root / sheet.id, ignore_errors=True)


def describe(products) -> tuple[list[str], str]:
    """(enunciados, validade) do que foi importado; várias validades viram a primeira e a última."""
    titles = list(dict.fromkeys(str(getattr(product, "campaign", "") or "") for product in products))
    validities = list(dict.fromkeys(str(getattr(product, "validity", "") or "") for product in products if getattr(product, "validity", "")))
    if len(validities) < 2:
        return titles, validities[0] if validities else ""
    periods = [period for text in validities if (period := find_period(text)) is not None]
    if not periods:
        return titles, validities[0]
    return titles, f"{min(period.start for period in periods):%d/%m/%Y} A {max(period.end for period in periods):%d/%m/%Y}"


__all__ = ["KINDS", "MOST", "Sheet", "SheetShelf", "describe"]
