"""Troca de preço da loja toda, por setor (Beta 2.0): o que mudou no CISS e ainda não teve a etiqueta ou o cartaz trocado.

A comparação é com o preço que está na loja: o do dia em que a pessoa começou a usar, e depois o do último cartaz. Assim não importa se a mudança
veio do CISS, das Verduras ou do relatório 208: ela fica na lista até alguém trocar. Os setores são os do relatório 208.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from srstudio.core.models import to_decimal
from srstudio.products.ciss import CissLink
from srstudio.products.costs import GREENS, OFFERS, REPORT, Shelf
from srstudio.products.greens import Green, GreensBook, belongs, fold, has_mark, split_name

EVERY = "Todos os setores"
SOURCE = "loja"  # em ``cost_updates``
_STEP = 240


def sector_of(shelf: Shelf) -> str:
    return " ".join(shelf.section.split("/")[0].split()) or "SEM SETOR"


class StoreShelf:
    """Os preços da loja, sem o custo e sem as verduras, que têm a aba delas."""

    __slots__ = ("__costs", "__kept", "__stamp")

    def __init__(self, costs) -> None:
        self.__costs = costs
        self.__kept: list[Shelf] = []
        self.__stamp: str | None = None

    def __len__(self) -> int:
        return len(self.rows()) if self.__costs.report_at else 0

    @property
    def report_at(self) -> str:
        return self.__costs.updated_at(REPORT, SOURCE)

    def rows(self) -> list[Shelf]:
        stamp = self.__costs.updated_at(REPORT, GREENS, OFFERS, SOURCE, "avulso")
        if stamp != self.__stamp:  # são milhares de produtos: só lê de novo quando algum preço foi consultado
            listed = self.__costs.shelf()
            marked = any(has_mark(shelf.name) for shelf in listed)
            self.__kept, self.__stamp = [shelf for shelf in listed if not belongs(shelf, marked=marked)], stamp
        return self.__kept

    def read(self, path: str | Path) -> None:
        from srstudio.products.costs import read_report

        self.__costs.apply(read_report(path))


@dataclass(slots=True)
class StoreBook(GreensBook):
    """``printed`` guarda o preço que está na loja; ``names`` e ``units``, o que a pessoa corrigiu para o cartaz."""

    sector: str = EVERY
    weights: set[str] = field(default_factory=set)  # vendidos por quilo, pelo que o CISS disse

    def sectors(self, shelves: StoreShelf) -> list[str]:
        return [EVERY, *sorted({sector_of(shelf) for shelf in shelves.rows()}, key=fold)]

    def start(self, shelves: StoreShelf) -> None:
        """No primeiro uso, o preço de agora passa a ser o da loja; só o que o último relatório mudou já entra como troca."""
        rows = [] if self.printed else shelves.rows()
        if rows:
            self.printed = {shelf.code: str(shelf.before or shelf.retail) for shelf in rows}
            self.save()

    def _row(self, shelf: Shelf, first: bool = False) -> Green:
        name, unit = split_name(shelf.name)
        unit = "KG" if shelf.code in self.weights else unit if unit == "UN" or fold(shelf.name).endswith(" KG") else "UN"
        return Green(shelf.code, self.names.get(shelf.code, name), self.units.get(shelf.code, unit), shelf.retail, to_decimal(self.printed.get(shelf.code, "")), shelf.report_at)

    def rows(self, shelves: StoreShelf) -> list[Green]:
        self.start(shelves)
        found = []
        for shelf in shelves.rows():
            if self.picked.get(shelf.code) or self.sector in (EVERY, sector_of(shelf)) and self.printed.get(shelf.code) != str(shelf.retail):
                row = self._row(shelf)
                if row.changed or self.picked.get(shelf.code):
                    found.append(row)
        return sorted(found, key=lambda item: fold(item.name))

    def mark_printed(self, prices: Iterable[tuple[str, Decimal]]) -> None:
        prices = list(prices)
        for code, _price in prices:
            self.picked.pop(code, None)
        GreensBook.mark_printed(self, prices)


class LiveStore:
    """Os preços de um setor, direto do CISS. O custo vai para o banco deste PC e não sai daqui."""

    __slots__ = ("__costs", "__found", "link")

    def __init__(self, link: CissLink, costs) -> None:
        self.link, self.__costs = link, costs
        self.__found: dict = {}

    @property
    def at(self) -> str:
        return self.__costs.updated_at(SOURCE)

    def refresh(self, book: StoreBook, shown: Iterable[str] = (), tell: Callable[[str], None] | None = None) -> tuple[int, int]:
        """Consulta o setor escolhido, em partes: o que já veio fica guardado mesmo se a rede cair no meio."""
        shelves = StoreShelf(self.__costs)
        book.start(shelves)
        wanted = list(dict.fromkeys([*(shelf.code for shelf in shelves.rows() if book.sector in (EVERY, sector_of(shelf))), *shown]))
        total = changed = 0
        for start in range(0, len(wanted), _STEP):
            if tell:
                tell(f"Consultando o CISS: {start} de {len(wanted)} produtos")
            items = self.link.prices(wanted[start:start + _STEP])
            changed += self.__costs.refresh(items.values(), SOURCE)[1]
            book.weights.update(code for code, item in items.items() if item.by_weight)
            total += len(items)
        return total, changed

    def search(self, text: str) -> list[Shelf]:
        hits = [hit for hit in self.link.search(text) if hit.active]
        items = self.link.prices(hit.code for hit in hits) if hits else {}
        self.__found.update(items)
        return [Shelf(item.code, item.name, item.retail, None, "") for item in items.values() if item.active and item.retail > 0]

    def keep(self, code: str) -> None:
        if item := self.__found.get(code):
            self.__costs.refresh([item], "avulso")


__all__ = ["EVERY", "LiveStore", "StoreBook", "StoreShelf", "sector_of"]
