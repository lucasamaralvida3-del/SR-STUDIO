from __future__ import annotations

"""Identidade estável dos produtos e leitura do título da planilha.

O importador cria um id aleatório por produto. Com ele, a foto escolhida para
"TOMATE PERA" hoje não era encontrada na planilha da semana seguinte. Aqui o id
passa a ser o código da loja (ou o EAN, ou o próprio nome).
"""

import re
from pathlib import Path
from typing import Any

from srstudio.images.association import normalize_product_name, strip_accents

_CITIES = (("santa-juliana", ("SANTA JULIANA", "SANJU", "STA JULIANA")), ("nova-ponte", ("NOVA PONTE", "N PONTE")))
_RANDOM_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
_DATE = r"\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?"


def stabilize_product_ids(products: list[dict[str, Any]]) -> None:
    def given(product: dict[str, Any]) -> str:
        value = str(product.get("id") or "").strip()
        return "" if _RANDOM_ID.fullmatch(value) else value

    used: set[str] = set()
    for product in products:
        if (fixed := given(product)) and fixed not in used:
            used.add(fixed)  # só o id aleatório do importador é trocado
            continue
        name = normalize_product_name(str(product.get("original_name") or product.get("name")
                                          or product.get("display_name") or ""))
        code = str(product.get("code") or product.get("ean") or "").strip()
        stable = code or (f"nome:{name}" if name else "")
        if stable in used and name:
            stable = f"{stable}:{name}"  # mesmo código em duas ofertas diferentes
        if not stable or stable in used:
            stable = str(product.get("id") or f"item:{len(used)}")
        used.add(stable)
        product["id"] = stable


def sheet_context(title: str, filename: str = "") -> dict[str, str]:
    """Data, período e cidade escritos no título da planilha ou no nome do arquivo."""
    from .campaign_tools import parse_promo_date
    result = {"date": "", "period": "", "city": ""}
    for text in (title, Path(str(filename or "")).stem):
        plain = " ".join(strip_accents(str(text or "")).upper().replace("_", " ").split())
        if not result["city"]:
            hits = [city for city, names in _CITIES
                    if any(re.search(rf"\b{name}\b", plain) for name in names)]
            if len(hits) == 1:
                result["city"] = hits[0]
        if result["date"] or result["period"]:
            continue
        period = re.search(rf"\b((?:\d{{1,2}}|{_DATE}))\s*(A|E|ATE)\s*({_DATE})\b", plain)
        if period:
            first, joiner, last = (part.replace(".", "/").replace("-", "/") for part in period.groups())
            result["period"] = f"{first} {'ATÉ' if joiner == 'ATE' else joiner} {last}"
            continue
        dates = {value for raw in re.findall(r"\b\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}\b", plain)
                 if (value := _full_date(raw.replace(".", "/").replace("-", "/"), parse_promo_date))}
        if len(dates) == 1:
            result["date"] = dates.pop()
    return result


def _full_date(raw: str, parse) -> str:
    day, month, year = raw.split("/")
    return parse(f"{int(day):02d}/{int(month):02d}/{year}") if year else ""


def catalog_extras(path: str | Path) -> tuple[dict[str, str], dict[str, list[str]]]:
    """(contexto do título, outros nomes por código) de uma planilha."""
    from srstudio.importers.excel.reader import ExcelImporter
    parsed = ExcelImporter().import_file(path)
    return sheet_context(parsed.title, str(path)), parsed.other_names
