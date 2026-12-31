"""Beta 2.16: Cartaz manual, Verduras, Colar lista e Loja toda com o mesmo preço e a mesma unidade. O CISS é de mentira."""
from __future__ import annotations

import os
from decimal import Decimal

import pytest
from test_loja_toda_200 import Link, book, costs  # noqa: F401 - fixtures
from test_montador_200 import _until

from srstudio.core.models import StudioProject
from srstudio.posters.manual import ManualPoster
from srstudio.products.ciss import Item
from srstudio.products.costs import Cost, CostBook, CostReport
from srstudio.products.greens import GreensBook
from srstudio.products.greens_list import ListReader, parse
from srstudio.products.live import LiveShelf
from srstudio.products.match import Memory
from srstudio.products.shelf import ShelfBook
from srstudio.products.store_prices import LiveStore, StoreBook, StoreShelf

needs_screen = pytest.mark.skipif(os.name != "nt" and not os.environ.get("DISPLAY"), reason="precisa de tela")


def test_what_is_sold_by_kilo_is_still_by_kilo_after_reopening(costs, book):  # noqa: F811
    link = Link()
    link.now["301"] = Decimal("42.00")
    LiveStore(link, costs).refresh(book)
    again = StoreBook(book.path)
    assert [(row.name, row.unit) for row in again.rows(StoreShelf(costs))] == [("QUEIJO MUSSARELA", "KG")]
    again.mark_printed([("301", Decimal("42.00"))])
    assert StoreBook(book.path).weights == {"301"}
    again.weigh([Item("301", "QUEIJO MUSSARELA", Decimal(42), Decimal(1), True, False)])  # passou a ser por unidade
    assert StoreBook(book.path).weights == set() and StoreBook(book.path).printed["301"] == "42.00"


def test_the_kilo_list_never_undoes_what_another_screen_saved(costs, book):  # noqa: F811
    book.start(StoreShelf(costs))
    other = StoreBook(book.path)
    other.mark_printed([("101", Decimal("26.90"))])  # imprimiu enquanto a primeira tela esperava o CISS
    book.weigh([Item("301", "QUEIJO MUSSARELA", Decimal(42), Decimal(1), True, True)])
    assert StoreBook(book.path).printed["101"] == "26.90"
