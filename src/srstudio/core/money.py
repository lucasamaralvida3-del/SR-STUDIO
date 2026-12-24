from __future__ import annotations

"""Leitura única de preços digitados em planilhas brasileiras."""

import re
from decimal import ROUND_HALF_UP, Decimal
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
    # "9 99" não é 999: espaço entre algarismos só separa milhares ("1 299,90").
    if re.search(r"\d\s+\d", text) and not re.fullmatch(r"\D*\d{1,3}(?:\s\d{3})+(?:[.,]\d+)?\D*", text):
        return text
    if re.fullmatch(r"R\$\s*\d{1,3}(?:\.\d{3})+", text, flags=re.IGNORECASE):  # com o R$ é preço escrito à mão: "R$ 1.299"
        text = text.replace(".", "")
    text = re.sub(r"R\$|\s", "", text, flags=re.IGNORECASE)
    comma, dot = text.rfind(","), text.rfind(".")
    if comma >= 0 and dot >= 0:
        thousands, decimal = (".", ",") if comma > dot else (",", ".")
        return text.replace(thousands, "").replace(decimal, ".")
    if comma >= 0:
        return text.replace(",", ".") if text.count(",") == 1 else _joined(text, ",")
    return _joined(text, ".") if text.count(".") > 1 else text


def _joined(text: str, mark: str) -> str:
    """"1.234.567" são milhares; "9.99.9" é erro de digitação, e não 9999."""
    return text.replace(mark, "") if re.fullmatch(rf"-?\d{{1,3}}(?:\{mark}\d{{3}})+", text) else text


def typed_price(text: Any) -> str:
    """O que a pessoa digitou em um campo de preço: "1.299" são mil duzentos e noventa e nove. Só para texto digitado: em número
    calculado pelo computador o ponto é decimal."""
    clean = re.sub(r"(?i)r\$|\s", "", str(text if text is not None else ""))
    return clean.replace(".", "") if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", clean) else str(text if text is not None else "").strip()


def cents(amount: Decimal) -> Decimal:
    """O preço com centavos. Um arredondamento só no programa inteiro: 2,885 é 2,89 no cartaz, no encarte e nas telas."""
    return amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def reais(amount: Decimal) -> str:
    return f"{cents(amount):.2f}".replace(".", ",")
