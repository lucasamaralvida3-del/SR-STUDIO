"""O que as telas pedem ao CISS (Beta 1.53): as verduras da loja e o custo dos produtos em oferta."""
from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime

from srstudio.core.models import Product
from srstudio.products.ciss import CissLink, Hit, Item, bare
from srstudio.products.greens import GreensBook, fold
from srstudio.products.greens_catalog import CATALOG
from srstudio.products.shelf import GREENS, OFFERS, Shelf

BARCODE = 8  # daqui para cima o código é de barras; menor pode ser de outro produto


class LiveShelf:
    """As Verduras direto do CISS. Como o ``ShelfBook``, só entrega código, nome e preço de varejo: o custo não sai daqui."""

    __slots__ = ("__costs", "__found", "link")

    def __init__(self, link: CissLink, costs) -> None:
        self.link, self.__costs = link, costs
        self.__found: dict[str, Item] = {}

    @property
    def at(self) -> str:
        return self.__costs.updated_at(GREENS)

    def refresh(self, book: GreensBook, shown: Iterable[str] = ()) -> tuple[int, int]:
        """Todas as verduras da loja, as que a pessoa pôs e as que estão na tela. Devolve (quantas vieram, quantas mudaram de preço)."""
        wanted = [code for code in dict.fromkeys([*CATALOG, *shown, *(code for code, yes in book.picked.items() if yes)]) if book.picked.get(code, True)]
        items = self.link.prices(wanted)
        _new, changed = self.__costs.refresh(items.values(), GREENS)
        return len(items), changed

    def search(self, text: str) -> list[Shelf]:
        """Produtos ativos e com preço, para "Falta alguma?"."""
        hits = [hit for hit in self.link.search(text) if hit.active]
        items = self.link.prices(hit.code for hit in hits) if hits else {}
        self.__found.update(items)
        now = datetime.now().isoformat(timespec="seconds")
        return [Shelf(item.code, item.name, item.retail, None, now) for item in items.values() if item.active and item.retail > 0]

    def keep(self, code: str) -> None:
        """Guarda o preço de um produto achado em ``search``, sem mexer na data da lista toda."""
        if item := self.__found.get(code):
            self.__costs.refresh([item], "avulso")


@dataclass(slots=True)
class OfferCosts:
    found: int = 0
    without_cost: int = 0
    unknown: list[str] = field(default_factory=list)  # nomes que não deu para ligar a um produto do CISS


def _choose(code: str, name: str, hits: Iterable[Hit]) -> str:
    """O produto deste código da planilha. Código curto pode ser o interno de um e o de barras de outro: aí o nome decide."""
    same = [hit for hit in hits if code in (hit.code, hit.ean)]
    if len(code) >= BARCODE and len(same) == 1:
        return same[0].code
    words = {word for word in fold(name).split() if len(word) > 2}
    scores = sorted(((len(words & set(fold(hit.name).split())), hit.code) for hit in same), reverse=True)
    if not scores or not scores[0][0] or len(scores) > 1 and scores[0][0] == scores[1][0]:
        return ""
    return scores[0][1]


def refresh_offers(link: CissLink, costs, products: Iterable[Product], progress: Callable[[str], None] | None = None) -> OfferCosts:
    """Custo e varejo dos produtos em oferta. Nada é guardado se alguma consulta falhar."""
    result, targets, links = OfferCosts(), {}, []
    todo: dict[tuple[str, str], Product] = {}
    for product in products:
        code = bare(product.code)
        if code and code != "0":
            todo.setdefault((code, "" if len(code) >= BARCODE else fold(product.name)), product)
        else:
            result.unknown.append(product.name)
    for number, ((code, key), product) in enumerate(todo.items(), 1):
        if progress and number % 5 == 1:
            progress(f"Consultando o CISS: {number} de {len(todo)}")
        # O relatório 782 já traz o código interno.
        target = code if product.source == "atacado_report_782" else _choose(code, product.name, link.search(code.zfill(3)))
        if target:
            targets[target] = product.name
            links.append((code, key, target))
        else:
            result.unknown.append(product.name)
    items = link.prices(targets) if targets else {}
    result.unknown += [name for code, name in targets.items() if code not in items]
    if items:
        costs.refresh(items.values(), OFFERS, [row for row in links if row[2] in items])
    result.found, result.without_cost = len(items), sum(item.cost <= 0 for item in items.values())
    return result


__all__ = ["LiveShelf", "OfferCosts", "refresh_offers"]
