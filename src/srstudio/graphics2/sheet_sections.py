"""Enunciados da planilha: "OFERTAS DA LIMPEZA", "OFERTA DAS CERVEJAS"...

Cada enunciado vira um grupo de páginas com o fundo da sua campanha. Quando o
usuário troca a campanha de um enunciado, a escolha fica lembrada para as
próximas planilhas com o mesmo enunciado.
"""
from __future__ import annotations

import json
import os
import re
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


def split_sections(document) -> list[dict[str, Any]]:
    """Blocos da planilha, na ordem em que aparecem. Planilha sem enunciado devolve lista vazia."""
    found: dict[str, dict[str, Any]] = {}
    for product in document.metadata.get("products") or []:
        if not isinstance(product, dict):
            continue
        title = str(_meta(product, "section") or "")
        key = f"{_meta(product, 'section_number') or 0}:{section_key(title)}"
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
