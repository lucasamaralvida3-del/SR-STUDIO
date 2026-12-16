from __future__ import annotations

"""Leitura única de preços digitados em planilhas brasileiras."""

import re
from typing import Any

_UNIT_TAIL = re.compile(
    r"(?<=\d)\s*/?\s*(?:o\s+|a\s+)?(?:un|und|unid|unidade|cada|cd|kg|quilo|kilo|pct|pacote|cx|caixa|bdj|bandeja|lt|litro|l|100\s?g)\.?$",
    re.IGNORECASE)


def price_text(value: Any, *, unit_tail: bool = False) -> str:
    """Devolve o número com ponto decimal, pronto para ``Decimal``.

    Com os dois separadores, o último é o decimal: "1.299,90" e "1,299.90" são
    o mesmo preço. ``unit_tail`` aceita a unidade colada ("2,99 UN", "7.49/kg").
    """
    text = str(value).replace("\xa0", " ").strip()
    if unit_tail:
        text = _UNIT_TAIL.sub("", text)
    text = re.sub(r"R\$|\s", "", text, flags=re.IGNORECASE)
    comma, dot = text.rfind(","), text.rfind(".")
    if comma >= 0 and dot >= 0:
        thousands, decimal = (".", ",") if comma > dot else (",", ".")
        return text.replace(thousands, "").replace(decimal, ".")
    if comma >= 0:
        return text.replace(",", ".") if text.count(",") == 1 else text.replace(",", "")
    return text.replace(".", "") if text.count(".") > 1 else text
