"""As cervejas da última promoção (Beta 2.01): quase sempre são as mesmas, com o mesmo preço.

Procura nas listas do Montador e nas planilhas guardadas de Promoções, e fica com a promoção mais nova que teve cerveja com preço. O custo e a venda
não vêm daqui: quem usa busca de novo no CISS.
"""
from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

from srstudio.core.models import to_decimal
from srstudio.core.money import reais
from srstudio.core.promo_dates import find_period
from srstudio.posters.promo_list import PromoList, amount
from srstudio.products.greens import fold

LOOK = 12  # planilhas olhadas, da mais nova para a mais antiga


@dataclass(frozen=True, slots=True)
class Beer:
    name: str
    codes: tuple[str, ...]  # do CISS; da planilha vem só o código de barras
    ean: str
    promo: str
    club: str
    limit: str


@dataclass(frozen=True, slots=True)
class Beers:
    where: str  # "Fim de Semana, 25/12 a 27/12"
    day: date
    rows: tuple[Beer, ...] = field(default=())


def is_beer(name: str) -> bool:
    return fold(name).startswith("CERVEJA")


def _when(first: date, last: date) -> str:
    return f"{first:%d/%m}" if first == last else f"{first:%d/%m} a {last:%d/%m}"


def of_list(made: PromoList) -> Beers | None:
    if made.days is None:
        return None
    rows = tuple(Beer(line.name, tuple(item.code for item in line.variants), line.variants[0].ean, line.promo, line.club, line.limit)
                 for line in made.lines if line.ready and not line.scan and line.lowest is not None and is_beer(line.name))
    return Beers(f"{made.label}, {_when(*made.days)}", made.days[0], rows) if rows else None


def _money(value: object) -> str:
    number = to_decimal(value) if value not in (None, "") else None
    return reais(number) if number else ""


@lru_cache(maxsize=64)
def _read_sheet(path: str, _stamp: int) -> tuple[Beers, ...]:
    from openpyxl import load_workbook

    from srstudio.posters.importers import PromotionWorkbookImporter
    try:
        products = [item for item in PromotionWorkbookImporter().import_file(Path(path)).products if item.code and is_beer(item.original_name)]
        if not products:
            return ()
        book = load_workbook(path, read_only=False, data_only=True)
    except Exception:  # noqa: BLE001 - uma planilha estragada não impede as outras
        return ()
    found: dict[str, list[Beer]] = {}
    for item in products:
        loose = ""  # na Segunda, o "6CX" fica na coluna KD/BZ/SD
        try:
            loose = next((str(cell).strip() for cell in next(book[item.metadata["sheet"]].iter_rows(min_row=item.metadata["source_row"], max_row=item.metadata["source_row"], values_only=True))
                          if isinstance(cell, str) and re.fullmatch(r"\s*\d{1,3}\s*(CX|FD)S?\s*", cell.upper())), "")
        except (KeyError, StopIteration, TypeError):
            pass
        promo, club = _money(item.price), _money(item.app_price) or _money(item.metadata.get("club_price_original"))
        if item.metadata.get("promotion_type") == 3:  # só do Clube
            promo, club = "", promo
        found.setdefault(item.validity, []).append(Beer(item.original_name, (), str(item.code), promo, club, item.cpf_limit or loose))
    made = []
    for validity, rows in found.items():
        if (period := find_period(validity)) is not None:
            made.append(Beers(f"planilha de {_when(period.start, period.end)}", period.start, tuple(rows)))
    return tuple(made)


def newest(lists: Iterable[PromoList], sheets=None, skip: str = "") -> Beers | None:
    """A promoção mais nova com cerveja. ``skip`` é a lista que está sendo feita."""
    found = [beers for made in lists if made.id != skip and (beers := of_list(made)) is not None]
    best = max(found, key=lambda item: item.day, default=None)
    # A planilha que também foi para o Estúdio passa a ser "Encarte" na estante: só as do Atacado ficam de fora.
    for sheet in [item for item in sheets.list() if item.kind != "wholesale"][:LOOK] if sheets is not None else ():
        if best is not None and sheet.day <= best.day:
            break  # vêm da mais nova para a mais antiga
        path = sheets.path(sheet)
        if beers := max(_read_sheet(str(path), path.stat().st_mtime_ns), key=lambda item: item.day, default=None):
            return beers if best is None or beers.day > best.day else best
    return best


def price_text(value: str) -> str:
    number = amount(value)
    return reais(number) if number else ""


__all__ = ["Beer", "Beers", "is_beer", "newest", "of_list", "price_text"]
