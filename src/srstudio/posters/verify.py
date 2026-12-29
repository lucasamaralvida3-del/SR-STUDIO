"""Conferência antes de imprimir (Beta 2.0): o cartaz contra a oferta cadastrada no CISS e o preço do Clube.

``look`` consulta fora da janela e não mexe em nada; ``keep`` guarda o resultado em cada produto. A partir daí quem mostra é a validação
comercial de sempre, então o aviso aparece na lista, no filtro de erros e antes de imprimir. O custo não passa por aqui.
"""
from __future__ import annotations

from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from srstudio.core.models import Product
from srstudio.core.money import reais
from srstudio.products.ciss import CissError, CissLink, Deal, NeedLogin, bare
from srstudio.products.club import ClubLink

KEY = "conferencia"
ERROR, WARNING = "ERRO", "ALERTA"
Note = tuple[str, str, str]  # (gravidade, grupo da tela, frase)


@dataclass(slots=True)
class Checked:
    notes: dict[str, list[Note]] = field(default_factory=dict)  # por produto; lista vazia é "conferido e certo"
    club: str = ""  # por que o Clube não foi conferido

    @property
    def wrong(self) -> int:
        return sum(any(note[0] == ERROR for note in notes) for notes in self.notes.values())

    @property
    def doubts(self) -> int:
        return sum(bool(notes) and all(note[0] == WARNING for note in notes) for notes in self.notes.values())


def prices_of(product: Product) -> tuple[Decimal | None, Decimal | None]:
    """(promoção, Clube) deste cartaz. No Clube Exclusivo o preço principal já é o do Clube."""
    if int(product.metadata.get("promotion_type", 0) or 0) == 3:
        return None, product.price
    return product.price, product.app_price


def period_of(product: Product) -> tuple[date, date] | None:
    from srstudio.mobile.catalog import validity_bounds

    try:
        return validity_bounds(product.validity) if product.validity.strip() else None
    except (ValueError, TypeError, AttributeError):
        return None


def mark_of(product: Product) -> str:
    """Muda quando a pessoa mexe no cartaz: a conferência antiga deixa de valer."""
    return "|".join(str(part or "") for part in (product.code, *prices_of(product), product.validity))


def _span(deal: Deal) -> str:
    return f"{deal.start:%d/%m}" if deal.start == deal.end else f"{deal.start:%d/%m} a {deal.end:%d/%m}"


def system_notes(price: Decimal | None, period: tuple[date, date] | None, deal: Deal | None, today: date) -> list[Note]:
    if price is None:
        return []
    if deal is None:
        return [(WARNING, "sale", "Esta oferta ainda não está cadastrada no CISS.")]
    start, end = period or (today, today)
    if deal.end < start or deal.start > end:
        return [(WARNING, "sale", f"Para estas datas a oferta ainda não está no CISS (lá vale de {_span(deal)}, a R$ {reais(deal.price)}).")]
    if deal.price != price:
        return [(ERROR, "sale", f"No CISS está R$ {reais(deal.price)} e no cartaz R$ {reais(price)}.")]
    if period and (deal.start > start or deal.end < end):
        return [(WARNING, "sale", f"No CISS a oferta vale só de {_span(deal)}.")]
    return []


def club_notes(price: Decimal | None, period: tuple[date, date] | None, shown: Decimal | None, today: date) -> list[Note]:
    if price is None:
        return []
    if shown is None:
        return [(WARNING, "club", "Não achei este produto no Clube.")]
    if shown != price:
        later = period is not None and period[0] > today  # o preço do Clube costuma ser trocado só no dia
        return [(WARNING if later else ERROR, "club", f"No Clube está R$ {reais(shown)} e no cartaz R$ {reais(price)}.")]
    return []


def look(link: CissLink, club: ClubLink, products: Iterable[Product], tell: Callable[[str], None] | None = None, today: date | None = None) -> Checked:
    """Consulta cada produto. Sem o acesso do CISS levanta ``NeedLogin``; o Clube fora do ar só deixa a parte dele sem conferir."""
    today, result = today or date.today(), Checked()
    todo = [product for product in products if bare(product.code) or bare(product.ean)]
    if any(prices_of(product)[1] for product in todo) and not club.ready():
        result.club = "O preço do Clube não foi conferido: falta entrar no site do Clube."

    def one(product: Product) -> tuple[str, list[Note]]:
        promo, member = prices_of(product)
        period, code = period_of(product), bare(product.code) or bare(product.ean)
        notes: list[Note] = []
        if promo is not None:
            found, deal = link.offer(code, product.name)
            notes += system_notes(promo, period, deal, today) if found else [(WARNING, "sale", "Não achei este código no CISS.")]
        if member is not None and not result.club:
            try:
                discount = club.find(code)
                notes += club_notes(member, period, discount.price if discount else None, today)
            except CissError as exc:
                result.club = str(exc)
        return product.id, notes

    with ThreadPoolExecutor(max_workers=4, thread_name_prefix="sr-conferir") as pool:
        for number, (key, notes) in enumerate(pool.map(one, todo), 1):
            result.notes[key] = notes
            if tell:
                tell(f"Conferindo: {number} de {len(todo)}")
    return result


def keep(products: Iterable[Product], result: Checked) -> None:
    now = datetime.now().isoformat(timespec="minutes")
    for product in products:
        if product.id in result.notes:
            product.metadata[KEY] = {"mark": mark_of(product), "at": now, "notes": [list(note) for note in result.notes[product.id]]}


def notes_of(product: Product) -> list[Note]:
    """O que a conferência achou, se o cartaz não mudou depois dela."""
    kept = product.metadata.get(KEY)
    if not isinstance(kept, dict) or kept.get("mark") != mark_of(product):
        return []
    return [tuple(str(part) for part in note) for note in kept.get("notes") or [] if len(note) == 3]  # type: ignore[misc]


__all__ = ["Checked", "NeedLogin", "club_notes", "keep", "look", "notes_of", "system_notes"]
