"""Verduras, legumes e frutas do relatório 208 do CISSPoder, para os cartazes "Meio a meio" (Beta 1.48).

Quem é verdura, nesta ordem: o que a pessoa corrigiu na tela, a lista da loja (``greens_catalog``), e por último o "V" que a loja põe na frente
do nome junto com a seção do relatório. As correções (nome, unidade, "não é verdura", "é verdura") ficam por código em ``verduras.json``, junto com
o último preço que virou cartaz. O custo nunca sai daqui.
"""
from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from srstudio.core.models import to_decimal
from srstudio.products.greens_catalog import CATALOG, DOUBT
from srstudio.products.shelf import Shelf, ShelfBook

# A primeira palavra do nome. "BATATA PALHA" e "MAÇÃ DO PEITO" caem depois, em _NOT.
_HEADS = frozenset("""
ABACATE ABACAXI ABIU ABOBORA ABOBRINHA ACELGA ACEROLA AGRIAO AIPIM AIPO ALECRIM ALFACE ALHO ALMEIRAO AMEIXA AMORA ASPARGO ATEMOIA BANANA BATATA
BERINGELA BERINJELA BETERRABA BROCOLI BROCOLIS CAJA CAJU CAQUI CARA CARAMBOLA CEBOLA CEBOLINHA CENOURA CEREJA CHEIRO CHICORIA CHUCHU COCO COENTRO
COGUMELO COUVE CUPUACU ESCAROLA ESPINAFRE FIGO FRAMBOESA FRUTA GENGIBRE GOIABA GRAVIOLA GUARIROBA GUEROBA HORTELA INHAME JABUTICABA JACA JILO KINKAN
KIWI LARANJA LICHIA LIMAO MACA MACAXEIRA MAMAO MANDIOCA MANDIOQUINHA MANGA MANJERICAO MARACUJA MAXIXE MELANCIA MELAO MEXERICA MILHO MIRTILO
MORANGA MORANGO MURICOTA NABO NECTARINA PEPINO PEQUI PERA PESSEGO PIMENTA PIMENTAO PINHA PINHAO PITAYA POKAN PONKAN QUIABO RABANETE REPOLHO ROMA
RUCULA SALSA SALSAO SALSINHA SERIGUELA TAIOBA TANGERINA TOMATE TOMATINHO UVA VAGEM
""".split())
_NOT = re.compile(
    r"\b(PALHA|PALITO|CHIPS|CONGELAD[AO]S?|CONSERVA|EXTRATO|MOLHO|SUCO|NECTAR|POLPA|EM PO|PO|GELEIA|PASSA|RALAD[AO]|FLOCOS|TRITURAD[AO]|FRIT[AO]S?|PASTA|"
    r"CREME|CALDA|LATA|VIDRO|SACHE|REINO|CALABRESA|SIRIA|MOID[AO]|(?<!SEM )SEMENTES?|(?:AMEIXA|TOMATE|FIGO|BANANA) SEC[AO]|TAMARAS?|LONGA(?! VIDA)|CURTA|PELAD[AO]|DESIDRATAD[AO]|CRISTALIZAD[AO]|TEMPERO|PEITO|SABONETE|SHAMPOO|"
    r"DOCE DE|BALA|CHICLETE|BISCOITO|IOGURTE|SORVETE|REFRESCO|SNACK|ONDULAD[AO]|PIPOCA|ERVILHA|SELETA|PRE FRITA|PRE COZID[AO]|NOISETTES?|SMILES|"
    r"BEM BRASIL|MCCAIN|PRINGLES|LAYS|RUFFLES|ELMA|YOKI|SEARA|SADIA|QUERO|FUGINI|PREDILECTA|BONARE|OLE|ZAELI|AMAFIL|HEMMER|KISABOR|DA TERRINHA|"
    r"VASO|FLOR DE|PLASTICO|BRINQUEDO|ESCOVA|ESSENCIA|AROMA|DESINFETANTE|CHA)\b|\d ?ML\b|\d ?L\b")
_WEIGHT = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:G|GR|KG)\b")
# Fresco que vem em bandeja ou pacote com o peso no nome; nos outros, peso no nome é produto industrializado.
_PACKED = frozenset("ACELGA ALFACE ALHO AMEIXA AMORA CEREJA COGUMELO FRAMBOESA FIGO KIWI MACA MANDIOCA MIRTILO MORANGO PIMENTA RUCULA TOMATE TOMATINHO UVA VAGEM".split())
_EACH = frozenset("""ABACAXI ACELGA AGRIAO ALECRIM ALFACE ALMEIRAO BROCOLI BROCOLIS CEBOLINHA CHEIRO CHICORIA COCO COENTRO COUVE ESCAROLA ESPINAFRE HORTELA
MANJERICAO MILHO RUCULA SALSA SALSAO SALSINHA TAIOBA""".split())
_UNIT_WORDS = {"KG": "KG", "KILO": "KG", "QUILO": "KG", "KGS": "KG", "UN": "UN", "UND": "UN", "UNID": "UN", "UNIDADE": "UN", "CADA": "UN"}


def fold(text: str) -> str:
    text = unicodedata.normalize("NFD", str(text or "").upper())
    return " ".join("".join(ch for ch in text if unicodedata.category(ch) != "Mn").split())


_MARK = re.compile(r"^\s*V\s+", re.IGNORECASE)  # a loja põe "V" na frente de tudo o que é do hortifruti
_FRESH = re.compile(r"HORTIFRUTI\s*/.*\b(FRUTAS|LEGUMES|VERDURAS|ALHO)\b")
_CUT = re.compile(r"^\s*V\s+(?:FRUTA?S?\b|UVA PICAD)", re.IGNORECASE)  # fruta picada: a loja não usa cartaz para ela
_SHORT = {"BDJ": "BANDEJA", "BJ": "BANDEJA", "BD": "BANDEJA", "TRAD": "TRADICIONAL", "NAC": "NACIONAL"}


def has_mark(name: str) -> bool:
    return bool(_MARK.match(name))


def belongs(shelf: Shelf, *, marked: bool) -> bool:
    """``marked``: o relatório usa o "V"; aí produto sem ele não é do hortifruti, mesmo com nome de fruta."""
    if _CUT.match(shelf.name):
        return False
    if shelf.code in CATALOG and (has_mark(shelf.name) or not marked):
        return True
    if marked and not has_mark(shelf.name):
        return False
    name = _MARK.sub("", shelf.name)
    if shelf.section and "HORTIFRUTI" in fold(shelf.section):  # empório (castanhas e temperos a granel) e ovos ficam em "Falta alguma?"
        return bool(_FRESH.search(fold(shelf.section))) and not _NOT.search(fold(name))
    if shelf.section and not fold(shelf.section).startswith("GERAL"):  # mandioca cozida da rotisseria, polpa congelada, coco ralado
        return False
    return is_green(name)


def is_green(name: str) -> bool:
    clean = re.sub(r"[^A-Z0-9,. ]+", " ", fold(name))
    words = clean.split()
    if not words or words[0].strip(".,") not in _HEADS or _NOT.search(clean):
        return False
    return not _WEIGHT.search(clean) or words[0] in _PACKED


def split_name(name: str) -> tuple[str, str]:
    """(nome sem a unidade, unidade): "ABOBORA CABOTIA KG" → ("ABOBORA CABOTIA", "KG")."""
    words, unit = " ".join(_MARK.sub("", str(name or "")).split()).split(" "), ""
    kept = []
    for index, word in enumerate(words):
        found = _UNIT_WORDS.get(fold(word).strip(".,/-"))
        if found and index:
            unit = unit or found
        else:
            kept.append(_SHORT.get(fold(word), word) if index else word)
    while len(kept) > 1 and kept[-1] in "-/.":
        kept.pop()
    if not unit:
        flat = fold(name)
        unit = "UN" if fold(kept[0]) in _EACH or _WEIGHT.search(flat) or re.search(r"\b(MACO|MC|BANDEJA|BDJ|BJ|BD|PCT|PACOTE)\b|\bC/ ?\d", flat) else "KG"
    return " ".join(kept), unit


@dataclass(slots=True)
class Green:
    code: str
    name: str
    unit: str
    price: Decimal
    before: Decimal | None  # o preço do último cartaz ou, sem cartaz, o do relatório anterior
    report_at: str = ""
    first: bool = False  # só há um relatório: ainda não dá para saber o que mudou
    doubt: bool = False  # nem o relatório nem os encartes dizem se é por quilo ou por unidade

    @property
    def changed(self) -> bool:
        """Precisa de cartaz novo: o preço é outro, ou o produto apareceu depois do primeiro relatório."""
        return not self.first if self.before is None else self.before != self.price


@dataclass(slots=True)
class GreensBook:
    """O que a pessoa corrigiu, por código do CISS."""

    path: Path
    names: dict[str, str] = field(default_factory=dict)
    units: dict[str, str] = field(default_factory=dict)
    picked: dict[str, bool] = field(default_factory=dict)  # True: é verdura; False: não é
    printed: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.path = Path(self.path)
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        if not isinstance(raw, dict):
            return
        for key in ("names", "units", "printed"):
            if isinstance(raw.get(key), dict):
                setattr(self, key, {str(code): str(value) for code, value in raw[key].items() if value})
        if isinstance(raw.get("picked"), dict):
            self.picked = {str(code): value is True for code, value in raw["picked"].items()}

    def _data(self) -> dict:
        return {"names": self.names, "units": self.units, "picked": self.picked, "printed": self.printed}

    def save(self) -> None:
        data = self._data()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
            temporary.replace(self.path)
        except OSError:
            pass  # sem gravar, a correção vale só até fechar

    # ---- Lista -------------------------------------------------------------
    def rows(self, shelves: ShelfBook) -> list[Green]:
        listed = shelves.rows()
        marked = any(has_mark(shelf.name) for shelf in listed)
        first = all(shelf.before is None for shelf in listed)
        found = [self._row(shelf, first) for shelf in listed if self.picked.get(shelf.code, belongs(shelf, marked=marked))]
        return sorted(found, key=lambda item: fold(item.name))

    def _row(self, shelf: Shelf, first: bool = False) -> Green:
        name, unit = CATALOG[shelf.code] if shelf.code in CATALOG else split_name(shelf.name)
        doubt = shelf.code not in self.units and (shelf.code in DOUBT or shelf.code not in CATALOG and has_mark(shelf.name))
        return Green(shelf.code, self.names.get(shelf.code, name), self.units.get(shelf.code, unit), shelf.retail,
                     to_decimal(self.printed.get(shelf.code, "")) or shelf.before, shelf.report_at, first, doubt)

    def others(self, shelves: ShelfBook, text: str, limit: int = 60) -> list[Green]:
        """Produtos do 208 que ficaram de fora, para quem sentiu falta de algum."""
        words = fold(text).split()
        if not words:
            return []
        shown = {row.code for row in self.rows(shelves)}
        found = [self._row(shelf) for shelf in shelves.rows()
                 if shelf.code not in shown and (all(word in fold(shelf.name) for word in words) or shelf.code == words[0].lstrip("0"))]
        granel = {shelf.code for shelf in shelves.rows() if has_mark(shelf.name)}  # castanhas e temperos com "V" primeiro
        return sorted(found, key=lambda item: (item.code not in granel, fold(item.name)))[:limit]

    def outside(self, found: Iterable[Shelf], shown: Iterable[str]) -> list[Green]:
        """Produtos achados no CISS que ainda não estão na lista (Beta 1.53)."""
        shown = set(shown)
        return sorted((self._row(shelf) for shelf in found if shelf.code not in shown), key=lambda item: fold(item.name))

    # ---- Correções ------------------------------------------------------------
    def rename(self, code: str, name: str, unit: str) -> None:
        if name := " ".join(str(name or "").split()):
            self.names[code] = name
        self.units[code] = unit
        self.save()

    def confirm(self, units: Iterable[tuple[str, str]]) -> None:
        """A pessoa disse que a unidade está certa: não pergunta de novo."""
        self.units.update(units)
        self.save()

    def pick(self, code: str, is_one: bool) -> None:
        self.picked[code] = is_one
        self.save()

    def mark_printed(self, prices: Iterable[tuple[str, Decimal]]) -> None:
        for code, price in prices:
            self.printed[code] = str(price)
        self.save()


__all__ = ["Green", "GreensBook", "fold", "is_green", "split_name"]
