from __future__ import annotations

import json
import re
from collections import defaultdict
from copy import copy
from dataclasses import dataclass
from datetime import date
from hashlib import sha256

from srstudio.core.models import Product, StudioProject
from srstudio.posters import PosterKind
from srstudio.posters.importers import PromotionWorkbookImporter


ARCHIVED_PROMOTIONS = "android_previous_promotions"
_DATE = re.compile(r"(?P<day>\d{1,2})(?:/(?P<month>\d{1,2})(?:/(?P<year>\d{4}))?)?")
PRINT_METADATA = ("promotion_type", "cost", "custo", "sale_poster", "cartaz_venda")


def validity_bounds(value: str) -> tuple[date, date] | None:
    period = PromotionWorkbookImporter.period_from(value)
    if not period:
        return None
    parts = period.split(" A ")
    try:
        dates = [_DATE.fullmatch(part).groupdict() for part in parts]
        end = date(*(int(dates[-1][key]) for key in ("year", "month", "day")))
        first = dates[0]
        month = int(first["month"] or end.month)
        year = int(first["year"] or end.year - (month > end.month))
        start = date(year, month, int(first["day"]))
    except ValueError:
        return None
    return (start, end) if start <= end else None


def queue_products(project: StudioProject, kind: PosterKind) -> list[Product]:
    queues = project.settings.get("poster_queues", {})
    ids = queues.get(kind.value, []) if isinstance(queues, dict) else []
    by_id = {product.id: product for product in project.products}
    return [by_id[item_id] for item_id in ids if item_id in by_id]


def _campaign_name(product: Product, project: StudioProject) -> str:
    headline = str(product.metadata.get("source_campaign_title") or "")
    if headline:
        match = re.search(r"\b\d{1,2}(?:[/-]\d{1,2})?(?:\s*A\s*\d|[/-]\d{1,2}[/-]\d{4})", headline, re.I)
        name = (headline[:match.start()] if match else headline).strip(" -–—:!")
        if name:
            return name
    if product.campaign.upper() == "CLUBE EXCLUSIVO":
        matches = {
            str(row.get("name", "")).strip(" !")
            for row in project.settings.get("poster_campaigns", [])
            if row.get("sheet") == product.metadata.get("sheet") and row.get("validity") == product.validity
        }
        if len(matches) == 1:
            return matches.pop() or product.campaign
    return product.campaign.strip(" !") or "Promoção"


def _campaign_key(name: str, bounds: tuple[date, date]) -> tuple[str, date, date]:
    # Older projects stored the cleaned print title without the store name.
    normalized = re.sub(r"\bSANJU\b|\bSANTA\s+JULIANA\b", "", name, flags=re.I)
    return " ".join(normalized.casefold().split()).strip(" -–—:!") or name.casefold(), *bounds


def _promotion_groups(products: list[Product], project: StudioProject, today: date) -> dict:
    groups = {}
    for product in products:
        bounds = validity_bounds(product.validity)
        if not bounds or bounds[1] < today:
            continue
        title = _campaign_name(product, project)
        key = _campaign_key(title, bounds)
        if key not in groups:
            groups[key] = (title, [])
        groups[key][1].append(product)
    return groups


def _previous_products(project: StudioProject) -> list[Product]:
    return [Product.from_dict(item) for item in project.settings.get(ARCHIVED_PROMOTIONS, [])]


def _print_snapshot(product: Product) -> Product:
    snapshot = copy(product)
    snapshot.metadata = {key: product.metadata[key] for key in PRINT_METADATA if key in product.metadata}
    return snapshot


def retain_other_campaigns(project: StudioProject, new_products: list[Product], today: date | None = None) -> None:
    today = today or date.today()
    previous = _promotion_groups(_previous_products(project), project, today)
    previous.update(_promotion_groups(queue_products(project, PosterKind.PROMOTION), project, today))
    imported = _promotion_groups(new_products, project, today)
    snapshots = []
    for key, (title, products) in previous.items():
        if key not in imported:
            for product in products:
                data = product.to_dict()
                data["metadata"]["source_campaign_title"] = title
                snapshots.append(data)
    project.settings[ARCHIVED_PROMOTIONS] = snapshots


@dataclass(frozen=True)
class CatalogItem:
    kind: PosterKind
    product: Product
    group: str = ""
    title: str = ""
    bounds: tuple[date, date] | None = None

    @property
    def id(self) -> str:
        payload = json.dumps(self.product.to_dict(), sort_keys=True, ensure_ascii=False, default=str)
        return sha256(f"{self.kind.value}/{self.group}/{payload}".encode()).hexdigest()[:24]

    def active(self, today: date) -> bool:
        return self.bounds is None or self.bounds[0] <= today <= self.bounds[1]

    def public(self, item_id: str) -> dict:
        p = self.product
        wholesale = self.kind == PosterKind.WHOLESALE
        return {
            "id": item_id, "name": p.name, "code": p.code, "unit": p.unit,
            "price": str((p.retail_price if wholesale else p.price) or ""),
            "secondary_price": str((p.wholesale_price if wholesale else p.app_price) or ""),
            "minimum": p.quantity if wholesale else "",
            "club": not wholesale and str(p.metadata.get("promotion_type")) == "3",
        }


class PosterCatalog:
    def __init__(self) -> None:
        self._items: dict[str, CatalogItem] = {}

    def refresh(self, project: StudioProject, today: date | None = None) -> None:
        today = today or date.today()
        promotions = _promotion_groups(_previous_products(project), project, today)
        promotions.update(_promotion_groups(queue_products(project, PosterKind.PROMOTION), project, today))
        items = {}
        for key, (title, products) in promotions.items():
            group = sha256(repr(key).encode()).hexdigest()[:24]
            for product in products:
                item = CatalogItem(PosterKind.PROMOTION, _print_snapshot(product), group, title, key[1:])
                items[item.id] = item
        for product in queue_products(project, PosterKind.WHOLESALE):
            item = CatalogItem(PosterKind.WHOLESALE, _print_snapshot(product))
            items[item.id] = item
        # The LAN server always reads a complete snapshot and never touches Tk or the live project.
        self._items = items

    def public(self, kind: PosterKind, today: date | None = None) -> dict:
        today = today or date.today()
        available = ((key, item) for key, item in self._items.items() if item.kind == kind and item.active(today))
        if kind == PosterKind.WHOLESALE:
            return {"items": [item.public(key) for key, item in available]}
        campaigns: dict[str, list] = defaultdict(list)
        for key, item in available:
            campaigns[item.group].append((key, item))
        groups = []
        for rows in campaigns.values():
            first = rows[0][1]
            start, end = first.bounds
            groups.append({
                "id": first.group, "name": first.title, "validity": f"{start:%d/%m/%Y} a {end:%d/%m/%Y}",
                "items": [item.public(key) for key, item in rows],
            })
        return {"campaigns": groups}

    def export_relay(self) -> list[dict]:
        rows = []
        for item in self._items.values():
            product = item.product.to_dict()
            product["image_path"] = ""
            clean = CatalogItem(item.kind, Product.from_dict(product), item.group, item.title, item.bounds)
            rows.append({
                "id": clean.id, "public": clean.public(clean.id),
                "kind": item.kind.value, "product": product, "group": item.group,
                "title": item.title, "bounds": [d.isoformat() for d in item.bounds] if item.bounds else None,
            })
        return rows

    @classmethod
    def from_relay(cls, rows: list) -> PosterCatalog:
        catalog = cls()
        for row in rows:
            kind = PosterKind(row["kind"])
            bounds = tuple(date.fromisoformat(d) for d in row["bounds"]) if row["bounds"] is not None else None
            if kind == PosterKind.PROMOTION:
                if bounds is None or len(bounds) != 2 or bounds[0] > bounds[1] or not row["group"]:
                    raise ValueError("Validade de promoção inválida.")
            elif bounds is not None:
                raise ValueError("O catálogo de atacado não usa validade de campanha.")
            product = Product.from_dict({**row["product"], "image_path": ""})
            item = CatalogItem(kind, product, row["group"], row["title"], bounds)
            catalog._items[item.id] = item
        return catalog

    def resolve(self, item_ids: tuple[str, ...], today: date | None = None) -> list[CatalogItem] | None:
        today = today or date.today()
        items = self._items
        selected = [items.get(key) for key in item_ids]
        if any(item is None or not item.active(today) for item in selected):
            return None
        if len({(item.kind, item.group) for item in selected}) != 1:
            return None
        return selected
