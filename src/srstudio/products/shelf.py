"""O preço de prateleira do relatório 208, sem o custo: a única porta das Verduras para o relatório (Beta 1.48).

O mesmo PDF traz o custo de cada produto. Quem recebe um ``ShelfBook`` só alcança código, nome e preço de varejo.
"""
from __future__ import annotations

from pathlib import Path

from srstudio.products.costs import GREENS, OFFERS, REPORT, CostBook, Shelf, read_report

STORE = "loja"  # em ``cost_updates``: a consulta por setor (Beta 2.0)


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
        return self.__costs.updated_at(REPORT, STORE)

    def rows(self) -> list[Shelf]:
        from srstudio.products.greens import belongs, has_mark

        stamp = self.__costs.updated_at(REPORT, GREENS, OFFERS, STORE, "avulso")
        if stamp != self.__stamp:  # são milhares de produtos: só lê de novo quando algum preço foi consultado
            listed = self.__costs.shelf()
            marked = any(has_mark(shelf.name) for shelf in listed)
            self.__kept, self.__stamp = [shelf for shelf in listed if not belongs(shelf, marked=marked)], stamp
        return self.__kept

    def read(self, path: str | Path) -> None:
        self.__costs.apply(read_report(path))


__all__ = ["GREENS", "OFFERS", "STORE", "Shelf", "ShelfBook", "StoreShelf"]
