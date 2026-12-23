"""Preço em bloco para peças redondas, como a tampinha e a etiqueta de promoção.

Nos modelos comuns só os reais encolhem quando o preço tem mais dígitos. Numa tampinha isso deixaria "129" do tamanho
dos centavos; aqui R$, reais, centavos e unidade andam juntos: ficam no centro da peça e só diminuem se não couberem.
"""
from __future__ import annotations

from typing import Any, Callable

COLUMN = ("cents", "unit")  # ficam um embaixo do outro, à direita dos reais
LOOSE = {"unit": 1.5, "cents": 1.06}  # quanto cada texto pode passar da largura do original


def arrange(parts: dict[str, dict[str, Any]], texts: dict[str, str], measure: Callable[[str, dict[str, Any]], float]
            ) -> dict[str, tuple[float, float, float]]:
    """(centro x, centro y, tamanho da letra) de cada texto. ``parts["integer"]["box"]`` é (centro, largura livre)."""
    integer = parts["integer"]
    center, room = (float(value) for value in integer["box"])

    def left(item: dict[str, Any]) -> float:
        return item["cx"] - item["w"] / 2

    sizes, widths = {}, {}
    for key, item in parts.items():
        em = measure(texts.get(key, ""), item)
        sizes[key] = item["px"] if key == "integer" or not em else min(item["px"], item["w"] * LOOSE.get(key, 1.06) / em)
        widths[key] = em * sizes[key]
    column = [key for key in COLUMN if key in parts]
    start = min((left(parts[key]) for key in column), default=0.0)
    gap = max(start - (integer["cx"] + integer["w"] / 2), integer["px"] * .04) if column else 0.0
    aside = max((left(parts[key]) - start + widths[key] for key in column), default=0.0)
    currency = parts.get("currency")
    lead = widths["currency"] + max(left(integer) - (currency["cx"] + currency["w"] / 2), integer["px"] * .04) if currency else 0.0
    total = lead + widths["integer"] + gap + aside
    k = min(1.0, room / max(total, 1e-6))
    x = center - total * k / 2

    def at(offset: float, key: str) -> tuple[float, float, float]:
        item = parts[key]
        return x + (offset + widths[key] / 2) * k, integer["cy"] + (item["cy"] - integer["cy"]) * k, sizes[key] * k

    placed = {"integer": at(lead, "integer")}
    if currency:
        placed["currency"] = at(0.0, "currency")
    for key in column:
        placed[key] = at(lead + widths["integer"] + gap + left(parts[key]) - start, key)
    return placed
