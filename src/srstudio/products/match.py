"""Do que a pessoa escreveu ("Leite pó Camponesa 400gr sc") ao produto do CISS (Beta 2.0).

O CISS só acha palavra igual e devolve poucos produtos. Aqui as abreviações do caderno viram palavras, os candidatos vêm do CISS e do que este PC já
conhece, e cada um ganha uma nota. Só entra sozinho o que não deixa dúvida; o que a pessoa confirma fica em ``lista-aprendida.json``.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path

from srstudio.products.ciss import BARCODE, CissLink, Hit, bare
from srstudio.products.greens import fold

_SHORT = {
    "SH": "SHAMPOO", "SHAMP": "SHAMPOO", "COND": "CONDENSADO", "SAB": "SABONETE", "DESOD": "DESODORANTE", "DES": "DESODORANTE", "MARG": "MARGARINA", "DET": "DETERGENTE",
    "ABS": "ABSORVENTE", "MAC": "MACARRAO", "AMAC": "AMACIANTE", "REFRI": "REFRIGERANTE", "CERV": "CERVEJA", "BISC": "BISCOITO", "ACHOC": "ACHOCOLATADO", "FARINHA": "FARINHA",
    "ST": "SANTA", "STA": "SANTA", "COB": "COBERTURA", "INT": "INTEGRAL", "AERO": "AEROSOL", "SC": "SACHE", "PCT": "PACOTE", "PO": "PO", "Δ": "DELTA", "COCA": "COCA"}
_STOP = frozenset("DE DO DA DOS DAS E COM C S P PARA SEM AO A O EM KG UN UND UNID CADA SABORES SORTIDOS TIPO PACOTE".split())
_SIZE = re.compile(r"(?<![\dX])(\d+(?:[.,]\d+)?)\s?(KILOS?|QUILOS?|KG|K|GRS?|GR|G|ML|LTS?|LITROS?|L)\b")
_PACK = re.compile(r"\b(?:C\s?/\s?|COM\s)(\d+)\b|\b(\d+)\s?X\s?(\d+)\b")
_ENDING = re.compile(r"\bFINAL\s+(?:DO\s+)?(?:COD(?:IGO)?\.?\s*)?(\d{3,})\b")
SURE, GAP, MAYBE = .86, .08, .5


def _plain(text: str) -> str:
    clean = fold(str(text or "").replace("△", " DELTA ").replace("Δ", " DELTA ").replace("∆", " DELTA "))
    return re.sub(r"\b(?:C\s?/|COM)\s?GAS\b", "COMGAS", re.sub(r"\b(?:S\s?/|SEM)\s?GAS\b", "SEMGAS", clean))


def size_of(text: str) -> tuple[str, float] | None:
    """O peso ou volume, em gramas ou mililitros, para "1L" e "1000ML" serem iguais."""
    match = _SIZE.search(_plain(text))
    if not match:
        return None
    value, unit = float(match[1].replace(",", ".")), match[2]
    if unit.startswith(("K", "Q")):
        return "G", round(value * 1000, 1)
    if unit.startswith("G"):
        return "G", round(value, 1)
    return "ML", round(value if unit == "ML" else value * 1000, 1)


def words(text: str) -> list[str]:
    clean = _PACK.sub(" ", _SIZE.sub(" ", _ENDING.sub(" ", _plain(text))))
    found = [_SHORT.get(word, word) for word in re.sub(r"[^A-Z0-9 ]+", " ", clean).split()]
    return [word for word in dict.fromkeys(found) if word not in _STOP and len(word) > 1]


def _alike(word: str, other: str) -> float:
    if word == other:
        return 1.0
    short, long = sorted((word, other), key=len)
    if len(short) >= 3 and long.startswith(short):
        return .97
    if len(short) >= 4 and len(long) >= 4:
        ratio = SequenceMatcher(None, word, other, autojunk=False).ratio()
        return ratio if ratio >= .78 else 0.0
    return 0.0


def score(text: str, name: str) -> float:
    asked, given = words(text), words(name)
    if not asked or not given:
        return 0.0
    joined = "".join(given)
    total = weight = 0.0
    for word in asked:
        best = max(_alike(word, other) for other in given)
        if best < .9 and len(word) >= 6 and word in joined:  # "PASSATEMPO" e "PASSA TEMPO"
            best = .95
        value = min(len(word), 8)
        total, weight = total + best * value, weight + value
    points = total / weight
    mine, theirs = size_of(text), size_of(name)
    if mine and theirs:
        points += .1 if mine == theirs else -.25
    elif mine:
        points -= .04
    extra = sum(1 for other in given if max(_alike(other, word) for word in asked) < .78)
    return max(0.0, min(1.0, points - .012 * extra))


@dataclass(slots=True)
class Found:
    text: str
    options: list[Hit] = field(default_factory=list)
    chosen: list[str] = field(default_factory=list)  # preenchido quando não há dúvida
    several: list[str] = field(default_factory=list)  # parecem o mesmo produto em vários sabores
    how: str = ""  # "barras", "lembrado", "nome" ou vazio
    why: str = ""  # por que não entrou sozinho, para a linha dizer


class Memory:
    """O que a pessoa já confirmou: a escrita do caderno e os códigos dela."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.known = {str(key): [str(code) for code in codes] for key, codes in raw.items() if isinstance(codes, list) and codes}
        except (OSError, ValueError, AttributeError):
            self.known = {}

    @staticmethod
    def key(text: str) -> str:
        size = size_of(text)
        return " ".join([*sorted(words(text)), f"{size[1]:g}{size[0]}" if size else ""]).strip()

    def get(self, text: str) -> list[str]:
        return list(self.known.get(self.key(text), ()))

    def learn(self, text: str, codes: Iterable[str]) -> None:
        codes = [code for code in codes if code]
        if not (key := self.key(text)) or not codes or self.known.get(key) == codes:
            return
        self.known[key] = codes
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temporary = self.path.with_suffix(".tmp")
            temporary.write_text(json.dumps(self.known, ensure_ascii=False, indent=0), encoding="utf-8")
            temporary.replace(self.path)
        except OSError:
            pass


class Matcher:
    def __init__(self, link: CissLink, memory: Memory, names: Iterable[tuple[str, str]] = ()) -> None:
        self.link, self.memory = link, memory
        self._names = dict(names)
        self._index: dict[str, set[str]] = {}
        for code, name in self._names.items():
            for word in words(name):
                self._index.setdefault(word[:4], set()).add(code)

    def _here(self, text: str) -> list[Hit]:
        """Os mais parecidos entre os produtos que este PC conhece."""
        seen: dict[str, int] = {}
        for word in words(text):
            for code in self._index.get(word[:4], ()):
                seen[code] = seen.get(code, 0) + 1
        best = sorted(seen, key=seen.get, reverse=True)[:80]
        return [Hit(code, "", self._names[code], True) for code in best]

    def _queries(self, text: str) -> list[str]:
        """Do mais específico para o mais solto. O CISS acha por pedaço, então o começo da palavra basta."""
        # A abreviação fica como está: "DET" acha "DET YPE" e "DETERGENTE YPE".
        raw = [word for word in re.sub(r"[^A-Z0-9 ]+", " ", _PACK.sub(" ", _SIZE.sub(" ", _ENDING.sub(" ", _plain(text))))).split() if word not in _STOP and len(word) > 1 and word not in ("SEMGAS", "COMGAS")]
        stems = list(dict.fromkeys(word[:6] for word in raw if len(word) >= 3)) or raw
        size = _SIZE.search(_plain(text))
        number = re.sub(r"[.,].*", "", size[1]) if size else ""
        tries = [" ".join(stems[:3] + ([number] if number else [])), " ".join(stems[:3]), " ".join(sorted(stems, key=len, reverse=True)[:2])]
        tries += [stem for stem in reversed(stems) if len(stem) >= 3 and not (stem.isdigit() or stem in _SHORT)][:1]
        return list(dict.fromkeys(query for query in tries if len(query) >= 3))

    def find(self, text: str) -> Found:
        text = " ".join(str(text or "").split())
        found = Found(text)
        code = bare(text)
        if code and code != "0":
            hits = self.link.search(text)
            same = [hit for hit in hits if code in (hit.code, hit.ean)]
            if not same and len(code) >= BARCODE:  # treze números só batem com código de barras: é outro código do mesmo produto
                same = hits
            found.options = [hit for hit in same if hit.active] or same
            if len(found.options) == 1:
                found.chosen, found.how = [found.options[0].code], "barras"
            else:
                found.why = f"{len(found.options)} produtos com este código: escolha" if found.options else "não achei este código no CISS"
            return found
        if known := self.memory.get(text):
            hits = {hit.code: hit for code in known for hit in self.link.search(code) if hit.code == code}
            if hits:
                found.options, found.chosen, found.how = list(hits.values()), list(hits), "lembrado"
                return found
        options = {hit.code: hit for hit in self._here(text)}
        ending = _ENDING.search(_plain(text))
        ranked: list[tuple[float, Hit]] = []
        for query in self._queries(text):
            for hit in self.link.search(query):
                if hit.active:
                    options[hit.code] = hit
            ranked = sorted(((score(text, hit.name), hit) for hit in options.values()), key=lambda row: (-row[0], row[1].name))
            if ending and any(hit.ean.endswith(ending[1]) or hit.code.endswith(ending[1]) for _points, hit in ranked if hit.ean):
                break
            if ranked and ranked[0][0] >= SURE:
                break
        if ending and (same := [hit for points, hit in ranked if points >= .3 and (hit.ean.endswith(ending[1]) or hit.code.endswith(ending[1]))]):
            found.options = same
            if len(same) == 1:
                found.chosen, found.how = [same[0].code], "nome"
            return found
        good = [(points, hit) for points, hit in ranked if points >= MAYBE][:30]
        found.options = [hit for _points, hit in good]
        if good and good[0][0] >= SURE:
            top = good[0][0]
            close = [hit for points, hit in good if top - points < GAP]
            if len(close) == 1:
                found.chosen, found.how = [close[0].code], "nome"
            else:
                sizes = {size_of(hit.name) for hit in close}
                if len(sizes) == 1:
                    found.several = [hit.code for hit in close]
        return found


__all__ = ["Found", "Matcher", "Memory", "score", "size_of", "words"]
