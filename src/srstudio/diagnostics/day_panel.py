"""O que a Central 5.0 mostra: o que precisa de atenção hoje e a consulta rápida de preço (Beta 1.20)."""
from __future__ import annotations

import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from srstudio.core.models import Product
from srstudio.core.money import reais
from srstudio.posters.validity import validity_end

ORDER = {"danger": 0, "warning": 1, "info": 2, "success": 3}


@dataclass(frozen=True, slots=True)
class DayItem:
    key: str
    tone: str  # danger, warning, info ou success
    title: str
    detail: str
    action: str = ""  # o texto do botão


def fold(text: str) -> str:
    """Maiúsculas e sem acento, para "acucar" achar "AÇÚCAR"."""
    plain = unicodedata.normalize("NFD", str(text or "").upper())
    return "".join(char for char in plain if unicodedata.category(char) != "Mn")


def plural(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _listed(names: list[str], limit: int = 3) -> str:
    shown = ", ".join(names[:limit])
    return f"{shown} e mais {len(names) - limit}" if len(names) > limit else shown


def _reais(value: object) -> str:
    return reais(Decimal(str(value)))


def queue(project, kind: str) -> list[Product]:
    queues = project.settings.get("poster_queues") or {}
    ids = queues.get(kind, []) if isinstance(queues, dict) else []
    lookup = {product.id: product for product in project.products}
    return [lookup[key] for key in ids if key in lookup]


def errors_today(log: Path, today: date) -> int:
    try:
        text = Path(log).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 0
    return sum(line.startswith(f"[{today:%Y-%m-%d} ") for line in text.splitlines())


def day_items(*, promotions: Iterable[Product], wholesale: Iterable[Product], today: date, pending: int = 0, approved: int = 0,
              report_ready: bool | None = None, report_reason: str = "", missing_photos: list[str] | None = None,
              phone: str = "", printer: str | None = None, errors: int = 0,
              dearer: list[dict] | None = None, losses: list | None = None, extra: Iterable[DayItem] = ()) -> list[DayItem]:
    """Só o que está acontecendo de verdade neste computador; nada de enfeite."""
    promotions, wholesale = list(promotions), list(wholesale)
    items: list[DayItem] = list(extra)  # o resumo da manhã (Beta 2.0)
    if pending or approved:
        parts = [plural(pending, "aguardando aprovação", "aguardando aprovação")] if pending else []
        if approved:
            parts.append(plural(approved, "aprovado para imprimir", "aprovados para imprimir"))
        items.append(DayItem("phone_requests", "warning", "Pedidos de cartaz do celular", " · ".join(parts), "Ver pedidos"))

    ended, ending = [], []
    for product in promotions:
        last = validity_end(product.validity)
        if last is not None and last < today:
            ended.append(product.name)
        elif last == today:
            ending.append(product.name)
    if ended:
        items.append(DayItem("ended", "danger", f"{plural(len(ended), 'oferta já terminou', 'ofertas já terminaram')}",
                             f"Retire os cartazes: {_listed(ended)}.", "Abrir Promoções"))
    if ending:
        items.append(DayItem("ending", "warning", f"{plural(len(ending), 'oferta termina hoje', 'ofertas terminam hoje')}",
                             f"{_listed(ending)}. Prepare a próxima planilha.", "Abrir Promoções"))
    unpriced = [p.name for p in promotions if p.price is None and p.app_price is None and p.retail_price is None]
    if unpriced:
        items.append(DayItem("unpriced", "danger", f"{plural(len(unpriced), 'produto sem preço', 'produtos sem preço')} em Promoções",
                             f"{_listed(unpriced)}.", "Abrir Promoções"))
    if not promotions:
        items.append(DayItem("no_promotions", "info", "Nenhuma promoção carregada",
                             "Importe a planilha para gerar cartazes, consultar preços e montar o encarte.", "Abrir Promoções"))
    if report_ready is False:
        title = "Relatório do Atacado vencido" if wholesale else "Relatório do Atacado não importado"
        items.append(DayItem("report", "warning" if wholesale else "info", title, report_reason or "Importe um relatório 782 atualizado.", "Abrir Atacado"))
    if missing_photos:
        items.append(DayItem("photos", "warning", plural(len(missing_photos), "produto sem foto", "produtos sem foto"),
                             f"{_listed(missing_photos)}.", "Resolver fotos"))
    if phone:
        items.append(DayItem("phone", "warning", "Celular sem conexão com este computador", phone, "Ver conexão"))
    if dearer:
        shown = ", ".join(f"{row['name']} (de {_reais(row['before'])} para {_reais(row['now'])})" for row in dearer[:3])
        items.append(DayItem("dearer", "info", plural(len(dearer), "oferta mais cara que da última vez", "ofertas mais caras que da última vez"),
                             shown + (f" e mais {len(dearer) - 3}." if len(dearer) > 3 else "."), "Abrir Promoções"))
    if losses:
        shown = ", ".join(f"{row.name} (vende a {_reais(row.price)}, custa {_reais(row.cost)})" for row in losses[:3])
        items.append(DayItem("losses", "danger", plural(len(losses), "oferta abaixo do custo", "ofertas abaixo do custo"),
                             shown + (f" e mais {len(losses) - 3}." if len(losses) > 3 else "."), "Abrir Promoções"))
    if printer == "":
        items.append(DayItem("printer", "warning", "Nenhuma impressora encontrada", "O botão Imprimir precisa de uma impressora instalada no Windows.", "Configurações"))
    if errors:
        items.append(DayItem("errors", "warning", f"{plural(errors, 'falha registrada', 'falhas registradas')} hoje",
                             "O detalhe está no registro de erros.", "Ver registro"))
    return sorted(items, key=lambda item: ORDER[item.tone])


# --------------------------------------------------------------------------
# Consulta rápida
# --------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class PastRow:
    """Produto que não está na planilha de agora, mas já passou pelo programa."""

    product: Product
    wholesale: bool = False
    second: None = None
    condition: str = "não está na planilha aberta"
    origin: str = "Já foi oferta"

    @property
    def main(self):
        return self.product.price


def search_past(database, text: str, shown: Iterable, limit: int = 20) -> list[PastRow]:
    """Completa a consulta com o que já saiu em planilhas anteriores."""
    words = fold(text).split()
    if not words:
        return []
    taken = {(row.product.ean or row.product.code or fold(row.product.name)) for row in shown}
    found = []
    for item in database.search(max(text.split(), key=len), limit=300):
        name = str(item.get("display_name") or item.get("name") or "")
        key = str(item.get("ean") or item.get("code") or fold(name))
        if key in taken or not (text.strip() in (item.get("code"), item.get("ean")) or all(word in fold(name) for word in words)):
            continue
        taken.add(key)
        found.append(PastRow(Product(code=str(item.get("code") or ""), ean=str(item.get("ean") or ""), original_name=name,
                                     unit=str(item.get("unit") or "UN"), price=item.get("last_price") or None)))
        if len(found) >= limit:
            break
    return found


@dataclass(frozen=True, slots=True)
class PriceRow:
    product: Product
    wholesale: bool

    @property
    def origin(self) -> str:
        return "Atacado" if self.wholesale else "Promoção"

    @property
    def main(self):
        return (self.product.retail_price or self.product.price) if self.wholesale else (self.product.price or self.product.retail_price)

    @property
    def second(self):
        return self.product.wholesale_price if self.wholesale else self.product.app_price

    @property
    def condition(self) -> str:
        product = self.product
        if self.wholesale:
            return f"a partir de {product.quantity} {product.unit}" if product.quantity else ""
        return " · ".join(part for part in (product.validity, f"limite {product.cpf_limit}" if product.cpf_limit else "") if part)


def search_prices(project, text: str, limit: int = 40) -> list[PriceRow]:
    """Procura pelo nome (as palavras em qualquer ordem, com ou sem acento), pelo código ou pelo código de barras."""
    words = fold(text).split()
    if not words:
        return []
    wholesale = {product.id for product in queue(project, "wholesale")}
    promotion = {product.id for product in queue(project, "promotion")}
    found: list[tuple[int, str, PriceRow]] = []
    for product in project.products:
        name = fold(product.name)
        codes = (product.code.strip(), product.ean.strip())
        if text.strip() and text.strip() in codes:
            rank = 0
        elif all(word in name for word in words):
            rank = 1 if name.startswith(words[0]) else 2
        else:
            continue
        only_wholesale = product.id in wholesale and product.id not in promotion
        is_wholesale = only_wholesale or (product.id not in promotion and product.wholesale_price is not None)
        found.append((rank, name, PriceRow(product, is_wholesale)))
    found.sort(key=lambda item: item[:2])
    return [row for _rank, _name, row in found[:limit]]


__all__ = ["DayItem", "PriceRow", "day_items", "errors_today", "fold", "plural", "queue", "search_prices"]
