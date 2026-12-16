from __future__ import annotations

"""Banco de fotos que acompanha o SR Studio, ligado ao produto pelo nome.

As fotos vieram dos encartes originais do SR e cada par nome/foto foi conferido.
A ligação só acontece quando o nome diz o MESMO produto: mesmas palavras, mesma
marca e mesmo peso. Diferenças de escrita (acento, ordem, "LT"/"LATA", "KG"
solto, "18X1" de cerveja) não impedem; qualquer palavra a mais impede.

Foto escolhida pelo usuário ou aprovada no banco local sempre vence esta.
"""

import json
import re
import shutil
from functools import lru_cache
from pathlib import Path
from typing import Any

from srstudio.images.association import strip_accents

_PACK = {
    "LATA": "lata", "LT": "lata", "PET": "garrafa", "GARRAFA": "garrafa", "GFA": "garrafa", "LN": "longneck",
    "VIDRO": "vidro", "VD": "vidro", "SACHE": "sache", "SH": "sache", "SCH": "sache", "POTE": "pote", "PT": "pote",
    "COPO": "pote", "TP": "caixinha", "CAIXA": "caixa", "CX": "caixa", "SACO": "saco", "SC": "saco",
    "BANDEJA": "bandeja", "BDJ": "bandeja", "BJ": "bandeja", "PCT": "pacote", "PACOTE": "pacote", "PC": "pacote",
    "CARTELA": "cartela",
}
_NEUTRAL = {"KG", "UN", "UND", "UNID", "UNIDADE", "DE", "DA", "DO", "DAS", "DOS", "C", "COM", "E", "O", "A", "P", "PARA",
            "TRADICIONAL", "TRAD", "GRANEL", "QUILO", "CADA"}
_SAME = {
    "HIG": "HIGIENICO", "REFRI": "REFRIGERANTE", "REFRIG": "REFRIGERANTE", "ACHOC": "ACHOCOLATADO", "CERV": "CERVEJA",
    "LING": "LINGUICA", "BISC": "BISCOITO", "MAC": "MACARRAO", "MACARR": "MACARRAO", "DET": "DETERGENTE",
    "AMAC": "AMACIANTE", "FGO": "FRANGO", "SUINA": "SUINO", "BOVINA": "BOVINO", "INT": "INTEGRAL", "DESN": "DESNATADO",
    "S": "SEM", "QJO": "QUEIJO", "CHOC": "CHOCOLATE", "OVOS": "OVO", "BOLACHA": "BISCOITO", "FD": "FOLHA DUPLA",
}
_MEASURE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(KG|GR|G|MG|ML|LTS|LT|L|CM|M)\b")


def bank_root() -> Path:
    """Pasta das fotos. Na instalação elas ficam só junto do estúdio de encartes;
    o SR Studio usa as de lá em vez de carregar uma segunda cópia."""
    own = Path(__file__).resolve().parent.parent / "assets" / "product_bank"
    return own if (own / "index.json").is_file() else _studio_bank_root() or own


@lru_cache(maxsize=1)
def _studio_bank_root() -> Path | None:
    from .studio_bridge import discover_packaged_host
    try:
        host = discover_packaged_host()
    except (OSError, ValueError, RuntimeError):
        host = None
    if host is None:
        return None
    for base in (host.parent / "_internal", host.parent):
        bank = base / "srstudio" / "assets" / "product_bank"
        if (bank / "index.json").is_file():
            return bank
    return None


@lru_cache(maxsize=8192)
def product_signature(name: str) -> tuple[frozenset[str], frozenset[str]]:
    """(palavras que identificam o produto, tipos de embalagem citados)."""
    text = strip_accents(str(name or "")).upper().replace("\n", " ")
    words: set[str] = set()

    def measure(match: re.Match[str]) -> str:
        amount, unit = float(match.group(1).replace(",", ".")), match.group(2)
        unit = {"GR": "G", "LT": "L", "LTS": "L"}.get(unit, unit)
        if unit == "KG":
            amount, unit = amount * 1000, "G"
        elif unit == "L":
            amount, unit = amount * 1000, "ML"
        words.add(f"{amount:g}{unit}")
        return " "

    # "PURO1KG" e "350ML18X1" aparecem colados em planilhas.
    text = re.sub(r"(?<=[A-Z])(?=\d+(?:[.,]\d+)?\s*(?:KG|G|ML|L)\b)", " ", text)
    text = _MEASURE.sub(measure, text)
    tokens = re.findall(r"[A-Z]+|\d+X\d+|\d+", text)
    packs = {_PACK[token] for token in tokens if token in _PACK}
    if "LONG" in tokens and "NECK" in tokens:
        packs = (packs - {"garrafa"}) | {"longneck"}
        tokens = [token for token in tokens if token not in {"LONG", "NECK"}]
    beer = any(token in {"CERVEJA", "CERV"} for token in tokens)
    for token in tokens:
        if token in _PACK or token in _NEUTRAL:
            continue
        if re.fullmatch(r"\d+X\d+", token) and beer:
            continue  # a foto é a mesma lata, vendida em caixa de 12 ou 18
        if token.isdigit():
            token = str(int(token))
        words.update(_SAME.get(token, token).split())
    return frozenset(words), frozenset(packs)


@lru_cache(maxsize=4)
def _index(path: str) -> dict[frozenset[str], tuple[dict[str, Any], ...]]:
    root = Path(path)
    try:
        items = json.loads((root / "index.json").read_text(encoding="utf-8"))["items"]
    except (OSError, ValueError, KeyError):
        return {}
    result: dict[frozenset[str], list[dict[str, Any]]] = {}
    for item in items:
        words, packs = product_signature(item["name"])
        if words:
            result.setdefault(words, []).append({**item, "packs": packs})
    return {key: tuple(sorted(value, key=lambda i: (-int(i.get("seen") or 0), i["name"])))
            for key, value in result.items()}


def find_bank_photo(name: str, *, root: Path | None = None) -> dict[str, Any] | None:
    base = Path(root) if root is not None else bank_root()
    words, packs = product_signature(name)
    if not words:
        return None
    best = None
    for item in _index(str(base)).get(words, ()):
        if packs and item["packs"] and not packs & item["packs"]:
            continue  # lata não recebe foto de garrafa
        path = base / "images" / item["image"]
        if not path.is_file():
            continue
        if packs == item["packs"]:
            return {"name": item["name"], "path": path, "sha256": item["sha256"]}
        best = best or {"name": item["name"], "path": path, "sha256": item["sha256"]}
    return best


@lru_cache(maxsize=4)
def _codes(path: str) -> dict[str, str]:
    try:
        codes = json.loads((Path(path) / "index.json").read_text(encoding="utf-8")).get("codes") or {}
    except (OSError, ValueError):
        return {}
    return {str(code): str(name) for code, name in codes.items()}


def find_bank_photo_by_code(code: str, names: list[str], *, root: Path | None = None) -> dict[str, Any] | None:
    """Código da loja conferido numa planilha real; o nome ainda precisa combinar."""
    base = Path(root) if root is not None else bank_root()
    known = _codes(str(base)).get(str(code or "").strip())
    if not known:
        return None
    words = {word for word in product_signature(known)[0] if word.isalpha()}
    measures = {word for word in product_signature(known)[0] if re.fullmatch(r"[\d.]+(G|ML)", word)}
    for name in names:
        other = product_signature(name)[0]
        other_measures = {word for word in other if re.fullmatch(r"[\d.]+(G|ML)", word)}
        if words & other and not (measures and other_measures and measures != other_measures):
            return find_bank_photo(known, root=root)
    return None


def _local_copy(source: Path, digest: str) -> Path:
    """Cópia na pasta do usuário: a da instalação muda a cada atualização."""
    from .product_image_library import library_root
    target = library_root() / "banco-sr" / f"{digest[:24]}{source.suffix}"
    try:
        if target.is_file() and target.stat().st_size == source.stat().st_size:
            return target
        target.parent.mkdir(parents=True, exist_ok=True)
        partial = target.with_suffix(".tmp")
        shutil.copyfile(source, partial)
        partial.replace(target)
        return target
    except OSError:
        return source


def bundled_product_image(product: dict[str, Any]) -> dict[str, str] | None:
    names = [str(product[field]) for field in ("name", "display_name", "original_name") if product.get(field)]
    others = [str(name) for name in product.get("other_names") or [] if name]
    found, method = None, ""
    for name in names:
        if found := find_bank_photo(name):
            method = "sr_bank_name"
            break
    if found is None and (found := find_bank_photo_by_code(str(product.get("code") or ""), names)):
        method = "sr_bank_code"
    if found is None:
        for name in others:  # nome do mesmo código em outra aba da planilha
            if found := find_bank_photo(name):
                method = "sr_bank_other_name"
                break
    if found is None:
        return None
    path = str(_local_copy(found["path"], found["sha256"]).resolve())
    return {"image_path": path, "image": path, "image_linked_by": method, "image_bank_name": found["name"]}


def bank_inventory() -> list[dict[str, Any]]:
    """Fotos do banco para a galeria; podem ser vinculadas manualmente."""
    base = bank_root()
    rows = []
    for items in _index(str(base)).values():
        for item in items:
            path = base / "images" / item["image"]
            if path.is_file():
                rows.append({"id": "sr-bank:" + item["sha256"][:24] + ":" + item["name"], "name": item["name"],
                             "image_path": str(path.resolve()), "source": "Encartes SR", "status": "approved",
                             "can_link": True, "product_id": "", "kind": "product", "metadata": {}, "brand": ""})
    return rows
