"""O que a pessoa escolheu no celular para o encarte: individuais, destaques e categorias (Beta 2.21).

Vem no campo ``note`` do pedido, que o servidor já aceita: ``v1;c1;i=12a,15k;d=20z``. Cada produto é a linha da planilha e uma letra que confere o nome,
para uma planilha lida de outro jeito no celular nunca pôr o produto errado em destaque.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any

_MARKS = "0123456789abcdefghijklmnopqrstuvwxyz"
_PICK = re.compile(r"(\d{1,5})([0-9a-z])")
AUTO = "auto"


def name_mark(name: object) -> str:
    """A mesma conta do celular (``SheetRows.mark``): só letras sem acento e números, para espaço e pontuação não contarem."""
    plain = unicodedata.normalize("NFD", str(name or "").upper())
    return _MARKS[sum(ord(char) for char in plain if char.isascii() and char.isalnum()) % 36]


@dataclass(slots=True)
class PhoneChoices:
    given: bool = False  # o aplicativo antigo não manda nada: vale o jeito de sempre
    by_category: bool = False
    auto_singles: bool = False
    singles: list[tuple[int, str]] = field(default_factory=list)
    leads: list[tuple[int, str]] = field(default_factory=list)

    @classmethod
    def read(cls, note: object) -> PhoneChoices:
        parts = str(note or "").strip().split(";")
        if parts[0] != "v1":
            return cls()
        made = cls(given=True)
        for part in parts[1:]:
            key, _sign, value = part.partition("=")
            if part == "c1":
                made.by_category = True
            elif key == "i" and value == AUTO:
                made.auto_singles = True
            elif key in ("i", "d"):
                found = [(int(match[1]), match[2]) for item in value.split(",") if (match := _PICK.fullmatch(item))]
                (made.singles if key == "i" else made.leads).extend(found)
        return made


def chosen_products(products: list[dict[str, Any]], picks: list[tuple[int, str]]) -> tuple[list[str], int]:
    """Os identificadores dos escolhidos, na ordem da planilha, e quantos não foram achados."""
    wanted = dict(picks)
    found = [str(product.get("id") or product.get("product_id")) for product in products
             if (row := int((product.get("metadata") or {}).get("source_row") or 0)) in wanted
             and wanted[row] == name_mark(product.get("original_name") or product.get("name"))]
    return found, len(wanted) - len(found)


def put_in_front(session, ids: list[str], *, across: bool = True) -> list[str]:
    """Cada escolhido no lugar grande da página dele. Com dois na mesma, um troca com o destaque de outra página. Devolve os que não couberam."""
    from .page_lead import lead_slots, make_lead
    from .talk import run_own
    document, wanted, left = session.document, set(ids), []

    def where(product_id: str):
        return next(((page, slot) for page in document.pages for slot in page.slots.values() if slot.product_id == product_id), (None, None))

    for product_id in ids:
        page, slot = where(product_id)
        if slot is None:
            left.append(product_id)
            continue
        leads = lead_slots(page)
        if slot in leads:
            page.metadata["lead_product"] = product_id
            continue
        free = [item for item in leads if item.product_id not in wanted]
        try:
            if free or not leads:
                make_lead(session, slot.id, instead_of=free[0].id if free else "")
                continue
            other = next((item for near in document.pages if across and near is not page and near.metadata.get("campaign_id") == page.metadata.get("campaign_id")
                          and sum(bool(one.product_id) for one in near.slots.values()) > 1 for item in lead_slots(near) if item.product_id not in wanted), None)
            if other is None:
                left.append(product_id)
                continue
            run_own(session, {"name": "swap_offers", "slot_id": slot.id, "other_slot_id": other.id})
            now, _slot = where(product_id)
            now.metadata["lead_product"] = product_id
        except ValueError:
            left.append(product_id)
    return left


def photo_in_front(session, chosen: set[str]) -> None:
    """Ninguém confere antes de sair: o lugar grande que o programa preencheu sem foto fica com uma oferta da página que tenha."""
    from .page_lead import lead_options, lead_slots, make_lead
    from .reference_flyers import has_photo

    def shown(page, slot) -> bool:
        image = page.node(str(slot.node_by_role.get("image") or ""))
        return image is not None and image.visible and has_photo(image)

    for page in list(session.document.pages):
        if sum(bool(slot.product_id) for slot in page.slots.values()) < 2:
            continue
        leads = lead_slots(page)
        bare = next((slot for slot in leads if slot.product_id not in chosen and not shown(page, slot)), None)
        small = {slot.id for slot in page.slots.values() if slot.product_id and slot not in leads and shown(page, slot)}
        better = next((row["slot_id"] for row in lead_options(page)["products"] if row["slot_id"] in small), "")
        if bare is not None and better:
            try:
                make_lead(session, better, instead_of=bare.id)
            except ValueError:
                continue


__all__ = ["PhoneChoices", "chosen_products", "name_mark", "photo_in_front", "put_in_front"]
