"""O preço de prateleira do relatório 208, sem o custo: a única porta das Verduras para o relatório (Beta 1.48).

O mesmo PDF traz o custo de cada produto. Quem recebe um ``ShelfBook`` só alcança código, nome e preço de varejo.
"""
from __future__ import annotations

from pathlib import Path

from srstudio.products.costs import GREENS, OFFERS, REPORT, CostBook, Shelf, read_report


class ShelfBook:
    __slots__ = ("__costs",)

    def __init__(self, costs: CostBook) -> None:
        self.__costs = costs

    def __len__(self) -> int:
        return len(self.__costs)

    @property
    def report_at(self) -> str:
        """A última vez que as verduras mudaram: PDF importado ou consulta ao CISS (1.53)."""
        return self.__costs.updated_at(REPORT, GREENS)

    def rows(self) -> list[Shelf]:
        return self.__costs.shelf()

    def read(self, path: str | Path) -> None:
        """Importa o PDF do 208. Ele vale para o programa todo, igual ao importado pela Biblioteca."""
        self.__costs.apply(read_report(path))


__all__ = ["GREENS", "OFFERS", "Shelf", "ShelfBook"]
