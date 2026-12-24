"""O preço das ofertas anteriores de cada produto (Beta 1.23).

O programa já guardava o preço a cada importação; aqui ele vira resposta: por quanto saiu da última vez, em que
campanha, e quais ofertas da planilha nova estão mais caras do que antes.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from srstudio.core.money import reais
from srstudio.core.models import Product, to_decimal
from srstudio.core.promo_dates import find_period


@dataclass(frozen=True, slots=True)
class Offer:
    price: Decimal
    club: Decimal | None
    campaign: str
    validity: str
    seen: date

    @property
    def best(self) -> Decimal:
        """O menor preço que o cliente pagou."""
        return min(self.price, self.club) if self.club is not None else self.price

    @property
    def day(self) -> date:
        period = find_period(self.validity, today=self.seen) if self.validity else None
        return period.end if period else self.seen


@dataclass(frozen=True, slots=True)
class Rise:
    name: str
    before: Decimal
    now: Decimal

    @property
    def share(self) -> Decimal:
        return (self.now - self.before) / self.before if self.before else Decimal(0)


def product_key(product: Product) -> str:
    return product.ean or product.code or product.name.casefold()


def is_wholesale(product: Product) -> bool:
    return str(product.metadata.get("poster_kind") or "") == "wholesale" or (product.price is None and product.wholesale_price is not None)


def money(value: Decimal | None) -> str:
    return "" if value is None else f"R$ {reais(value)}"


def _offer(row: dict) -> Offer | None:
    price, club = to_decimal(row.get("price")), to_decimal(row.get("app_price"))
    if price is None or price <= 0 or row.get("kind") == "wholesale" or (not row.get("kind") and str(row.get("campaign") or "").strip().casefold() == "atacado"):
        return None
    try:
        seen = datetime.fromisoformat(str(row["recorded_at"])).date()
    except ValueError:
        return None
    campaign = str(row.get("campaign") or "").strip(" !")
    return Offer(price, club if club and club > 0 else None, "" if campaign.casefold() in {"promoção", "promoções", "promocao"} else campaign, str(row.get("validity") or ""), seen)


def past_offers(database, product: Product, *, limit: int = 4, before_current: bool = True) -> list[Offer]:
    """As ofertas anteriores, da mais nova para a mais antiga, sem repetir a mesma importação."""
    found: list[Offer] = []
    known: set[tuple] = set()
    now = (product.price, product.app_price, product.validity)
    for row in database.price_history(product_key(product), limit=200):
        offer = _offer(row)
        if offer is None:
            continue
        # A mesma planilha importada duas vezes é uma oferta só.
        same = (offer.price, offer.club, offer.validity or offer.seen.isoformat())
        if same in known or (before_current and (offer.price, offer.club, offer.validity) == now):
            continue
        # A planilha aberta foi gravada hoje, por uma versão que não guardava a validade.
        if before_current and not offer.validity and offer.seen == date.today() and offer.price == product.price:
            continue
        known.add(same)
        found.append(offer)
        if len(found) >= limit:
            break
    return found


def history_line(offers: Iterable[Offer]) -> str:
    parts = [f"{offer.day:%d/%m} {money(offer.price)}" + (f" (Clube {money(offer.club)})" if offer.club is not None else "") for offer in offers]
    return "Ofertas anteriores: " + " · ".join(parts) if parts else ""


def dearer(database, products: Iterable[Product]) -> list[Rise]:
    """Ofertas que ficaram mais caras que da última vez, da maior alta para a menor. Chame antes de gravar a planilha nova."""
    rises = []
    for product in products:
        if is_wholesale(product) or product.price is None:
            continue
        last = past_offers(database, product, limit=1)
        if not last:
            continue
        now = min(product.price, product.app_price) if product.app_price else product.price
        if now > last[0].best:
            rises.append(Rise(product.name, last[0].best, now))
    return sorted(rises, key=lambda rise: -rise.share)


__all__ = ["Offer", "Rise", "dearer", "history_line", "is_wholesale", "money", "past_offers", "product_key"]
