"""Enunciados da planilha: "OFERTAS DA LIMPEZA", "OFERTA DAS CERVEJAS"...

Cada enunciado vira um grupo de páginas com o fundo da sua campanha. Quando o
usuário troca a campanha de um enunciado, a escolha fica lembrada para as
próximas planilhas com o mesmo enunciado.
"""
from __future__ import annotations

import json
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from .catalog_identity import sheet_context

_GENERIC = {"oferta", "ofertas", "promocao", "promocoes", "da", "das", "do", "dos", "de", "a", "e", "o", "ate", "dia",
            "sanju", "santa", "juliana", "nova", "ponte", "sta", "n", "sr"}


def _meta(product: dict[str, Any], key: str) -> Any:
    found = product.get(key)
    return found if found not in (None, "") else (product.get("metadata") or {}).get(key)


def section_key(title: str) -> str:
    from .reference_flyers import _tokens
    return " ".join(word for word in _tokens(title) if word not in _GENERIC)


def section_label(title: str) -> str:
    """"OFERTAS DA LIMPEZA SANJU 14 A 15/12/2026" → "Limpeza"."""
    words = [word for word in re.findall(r"[^\W\d_]+", str(title or "")) if section_key(word)]
    return " ".join(words).title() or "Ofertas"


def _section_of(product: dict[str, Any]) -> tuple[str, int]:
    """Enunciado do produto, seja qual for a tela em que a planilha foi aberta.

    A tela de Cartazes tem o próprio leitor e guarda o título em
    ``source_campaign_title``; a de Encartes, em ``section``.
    """
    title = str(_meta(product, "section") or "").strip()
    if title:
        return title, int(_meta(product, "section_number") or 0)
    if product.get("source") == "promotion_workbook":
        return str(_meta(product, "source_campaign_title") or product.get("campaign") or "").strip(), 0
    return "", 0


def adopt_studio_sheet(document) -> bool:
    """Produtos vindos da tela de Cartazes: assume a planilha deles (cidade, nome do arquivo e favoritos)."""
    from collections import Counter

    from .auto_promotion import HighlightStore
    found = [p for p in document.metadata.get("products") or []
             if isinstance(p, dict) and p.get("source") == "promotion_workbook" and _meta(p, "source_file")]
    if not found:
        return False
    source = Counter(str(_meta(p, "source_file")) for p in found).most_common(1)[0][0]
    previous = str(document.metadata.get("product_catalog_source") or "")
    if source == previous:
        return False
    title = next(str(_meta(p, "source_campaign_title") or "") for p in found if str(_meta(p, "source_file")) == source)
    HighlightStore().start_sheet(source, previous)
    document.metadata["product_catalog_source"] = source
    city = sheet_context(title, source)["city"]
    if city:
        document.metadata["product_catalog_city"] = city
    else:
        document.metadata.pop("product_catalog_city", None)
    return True


@lru_cache(maxsize=8)
def _sheet_rows(source: str, _stamp: int) -> tuple[tuple[str, int], ...]:
    from srstudio.importers.excel.reader import ExcelImporter
    parsed = ExcelImporter().import_file(source)
    return tuple((str(item["name"]), int(item["source_row"])) for item in parsed.products)


def left_out_of_posters(document) -> list[str]:
    """Produtos que a tela de Cartazes não traz porque a coluna PROMOÇÃO está vazia."""
    found = [p for p in document.metadata.get("products") or []
             if isinstance(p, dict) and p.get("source") == "promotion_workbook"]
    source = str(document.metadata.get("product_catalog_source") or "")
    if not found or not source.lower().endswith((".xlsx", ".xlsm")):
        return []
    try:
        rows = _sheet_rows(source, Path(source).stat().st_mtime_ns)
    except Exception:  # aviso é conveniência: planilha movida ou aberta não impede a montagem
        return []
    present = {int(_meta(p, "source_row") or 0) for p in found}
    return [name for name, row in rows if row not in present] if any(row in present for _name, row in rows) else []


def split_sections(document) -> list[dict[str, Any]]:
    """Blocos da planilha, na ordem em que aparecem. Planilha sem enunciado devolve lista vazia."""
    found: dict[str, dict[str, Any]] = {}
    for product in document.metadata.get("products") or []:
        if not isinstance(product, dict):
            continue
        title, number = _section_of(product)
        key = f"{number}:{section_key(title)}"
        item = found.setdefault(key, {"key": key, "title": title, "label": section_label(title) if title else "Outras ofertas",
                                      "ids": []})
        item["ids"].append(str(product.get("id") or product.get("product_id") or ""))
    if not any(item["title"] for item in found.values()):
        return []
    for item in found.values():
        context = sheet_context(item["title"])
        item["date"] = context["period"] or context["date"]
        item["city"] = context["city"]
    return list(found.values())


def _choices_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".srstudio")
    return Path(base) / "SRStudio" / "section-campaigns.json"


def remembered_campaigns() -> dict[str, str]:
    try:
        value = json.loads(_choices_path().read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in value.items()} if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def remember_campaign(title: str, campaign_id: str) -> None:
    key = section_key(title)
    known = remembered_campaigns()
    if not key or known.get(key) == campaign_id:
        return
    known[key] = campaign_id
    path = _choices_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(known, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(temporary, path)
    except OSError:
        pass  # lembrar é conveniência; nunca impede a montagem


def section_campaign(title: str, products: list[dict[str, Any]]) -> str:
    """Escolha lembrada > palavras do enunciado > produtos do bloco."""
    from .layout_memory import is_learned_campaign
    from .reference_flyers import CAMPAIGN_STYLE, hinted_campaign, suggest_campaign
    kept = remembered_campaigns().get(section_key(title), "")
    if kept in CAMPAIGN_STYLE or (kept and is_learned_campaign(kept)):
        return kept
    return hinted_campaign(section_key(title)) or suggest_campaign(products)
