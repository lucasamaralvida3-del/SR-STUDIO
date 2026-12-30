"""As colunas das planilhas, com um só dicionário para os cartazes e para o Estúdio (Beta 1.23).

Quando o cabeçalho tem um nome que o programa não conhece, a pessoa aponta a coluna uma vez e o nome fica guardado
neste computador.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from srstudio.core.models import to_decimal
from srstudio.core.money import reais

FIELDS = {
    "name": "Produto", "promo_price": "Preço da promoção", "app_price": "Preço do Clube", "retail_price": "Preço de venda",
    "unit": "Unidade", "code": "Código", "limit": "Limite por CPF", "validity": "Validade",
}
_TOTALS = {"TOTAL", "TOTAIS", "TOTAL GERAL", "SUBTOTAL", "SUB TOTAL", "SOMA", "TOTAL DE ITENS", "TOTAL DE PRODUTOS", "QUANTIDADE TOTAL"}


@dataclass(frozen=True, slots=True)
class UnknownColumns:
    """O cabeçalho que não foi entendido: linha e nomes, para a pessoa apontar."""

    sheet: str
    row: int
    headers: tuple[str, ...]
    known: tuple[tuple[str, str], ...] = ()  # (campo, cabeçalho) que já foram reconhecidos


def header_key(value: Any) -> str:
    text = "".join(char for char in unicodedata.normalize("NFD", str(value or "").upper()) if unicodedata.category(char) != "Mn")
    return re.sub(r"[^A-Z0-9]+", " ", text).strip()


def _path() -> Path:
    return Path(os.environ.get("SR_STUDIO_COLUMNS") or Path.home() / ".srstudio5" / "colunas.json")


def learned() -> dict[str, str]:
    """{cabeçalho: campo} apontados pela pessoa."""
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return {str(key): str(value) for key, value in data.items() if isinstance(value, str) and value in FIELDS} if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def learn(choices: Mapping[str, str]) -> None:
    """Guarda {campo: cabeçalho}. Um cabeçalho aponta para um campo só."""
    data = learned()
    for field, header in choices.items():
        key = header_key(header)
        if field in FIELDS and key:
            data = {name: value for name, value in data.items() if name != key}
            data[key] = field
    path = _path()
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(temporary, path)


def field_of(header: Any, aliases: Mapping[str, set[str]], taught: Mapping[str, str]) -> str:
    key = header_key(header)
    if not key:
        return ""
    if key in taught:
        return taught[key]
    return next((field for field, names in aliases.items() if key in names), "")


def unknown_columns(sheet: str, rows: Iterable[tuple], aliases: Mapping[str, set[str]]) -> UnknownColumns | None:
    """A linha que mais parece cabeçalho: a primeira com duas ou mais células, todas de texto."""
    taught = learned()
    for number, row in enumerate(rows, 1):
        filled = [value for value in row if value is not None and str(value).strip()]
        if len(filled) >= 2 and all(isinstance(value, str) and not re.search(r"\d{2,}", value) and len(value) <= 40 for value in filled):
            headers = tuple(" ".join(value.split()) for value in filled)
            known = tuple((field, header) for header in headers if (field := field_of(header, aliases, taught)))
            return UnknownColumns(sheet, number, headers, known)
    return None


def explain(unknown: UnknownColumns | None) -> str:
    if unknown is None:
        return "Não encontrei a linha com os nomes das colunas. A planilha precisa de uma linha com PRODUTO e PROMOÇÃO (ou PREÇO, ou CLUBE)."
    return f"Não reconheci as colunas desta planilha. Na linha {unknown.row} encontrei: {', '.join(unknown.headers)}."


def price_problem(value: Any) -> str:
    """Por que este preço não serve; vazio quando serve ou quando a célula está vazia."""
    if value is None or not str(value).strip() or str(value).strip() in {"-", "–", "—"}:
        return ""
    text = str(value).strip()
    if text.startswith("#"):
        return f"tem um erro do Excel ({text})"
    if isinstance(value, str) and re.fullmatch(r"\d{1,3}\.\d{3}", text):  # texto: não dá para saber se o ponto é de milhar
        return f"pode ser R$ {text.replace('.', '')},00 ou R$ {reais(to_decimal(text))}; escreva com vírgula ({text})"
    amount = to_decimal(value, unit_tail=True)
    if amount is None:
        return f"não é um número ({text[:24]})"
    if amount < 0:
        return f"tem valor negativo ({text})"
    return "vale zero" if amount == 0 else ""


def is_total_row(name: Any, code: Any = "") -> bool:
    return not str(code or "").strip() and header_key(name) in _TOTALS


__all__ = ["FIELDS", "UnknownColumns", "explain", "field_of", "header_key", "is_total_row", "learn", "learned", "price_problem", "unknown_columns"]
