"""O texto da promoção para o WhatsApp, feito da mesma lista dos cartazes (Beta 2.0)."""
from __future__ import annotations

import re

from srstudio.core.money import reais
from srstudio.posters.promo_list import Line, PromoList, amount

_SMALL = {"de", "da", "do", "das", "dos", "com", "sem", "e", "a", "o", "em", "para"}
_KEEP = {"SR", "UHT", "TP", "SC", "UN", "LED", "TV", "MPA"}
_SIZE = re.compile(r"^(C/)?\d+(?:[.,]\d+)?(KG|G|GR|MG|ML|L|LT|CM|M|UN|X\d+)?$")


def nice_name(name: str) -> str:
    """"ARROZ VASCONCELOS 5KG TP1" → "Arroz Vasconcelos 5kg TP1"."""
    words = []
    for word in " ".join(name.split()).split(" "):
        if _SIZE.match(word):
            words.append(word.lower().replace("lt", "L") if not word.endswith("L") or word.endswith("ML") else word[:-1] + "L")
        elif word in _KEEP or any(char.isdigit() for char in word):
            words.append(word)
        else:
            low = word.lower()
            words.append(low if words and low in _SMALL else low[:1].upper() + low[1:])
    return " ".join(words)


def _row(line: Line) -> str:
    promo, club = amount(line.promo), amount(line.club)
    unit = " o kg" if line.unit == "KG" else ""
    price = f"*R$ {reais(promo)}*{unit}" if promo else f"*R$ {reais(club)}*{unit} no Clube"
    if promo and club:
        price += f" (no Clube *R$ {reais(club)}*)"
    limit = f" · limite {line.limit.strip()}" if line.limit.strip() else ""
    return f"✅ {nice_name(line.name)}: {price}{limit}"


def whatsapp(made: PromoList) -> str:
    rows = [_row(line) for line in made.lines if line.ready and line.lowest is not None]
    if not rows or made.days is None:
        raise ValueError("Coloque as datas e os preços primeiro.")
    first, last = made.days
    when = f"Só em {first:%d/%m}" if first == last else f"De {first:%d/%m} a {last:%d/%m}"
    return "\n".join([f"🛒 *{made.label.upper()}*", f"📅 {when}", "", *rows, "", "Supermercado Rodrigues, Santa Juliana.", "Enquanto durarem os estoques."])


__all__ = ["nice_name", "whatsapp"]
