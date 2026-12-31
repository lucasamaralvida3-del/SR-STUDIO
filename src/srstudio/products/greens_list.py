"""A lista de verduras que chega pelo celular vira plaquinhas (Beta 2.07).

``parse`` lê o texto colado, com o que o WhatsApp põe junto (hora, nome de quem mandou, marcadores, "bom dia"). ``ListReader`` liga cada escrita
ao produto do CISS. Só entra sozinho o que não deixa dúvida: "tomate" com três tomates na loja fica para a pessoa escolher, e a escolha é lembrada.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from srstudio.products.ciss import bare
from srstudio.products.greens import _HEADS, Green, GreensBook, fold
from srstudio.products.greens_catalog import CATALOG
from srstudio.products.live import LiveShelf
from srstudio.products.match import Memory, size_of, words
from srstudio.products.shelf import ShelfBook

MOST = 20  # plaquinhas do mesmo produto
_STAMP = re.compile(r"^\W*\[?\d{1,2}[:/]\d{2}(?:[:/]\d{2,4})?,?\s+\d{1,2}[:/]\d{2}(?:[:/]\d{2,4})?\]?\s*(?:-\s*)?(?:[^:]{1,40}:\s*)?")
_PRICE = re.compile(r"R\$\s*\d{1,3}(?:[.,]\d{1,2})?|\b\d{1,3}[.,]\d{2}\b", re.IGNORECASE)
_THING = r"(?:PLACAS?|PLAQUINHAS?|PLAQUETAS?|CARTAZ(?:ES)?|ETIQUETAS?|COPIAS?|FOLHAS?|VIAS?|UN|UND|UNID|UNIDADES?|X)"
_ENDS = re.compile(rf"(?:^|[\s(x=:-])(\d{{1,2}})\s*{_THING}?\s*\)?$", re.IGNORECASE)
_STARTS = re.compile(rf"^(\d{{1,2}})\s*(?:{_THING}\b)?\s*[-)\].ºª°]*\s*(?=[^\W\d])", re.IGNORECASE)
_NUMBERED = re.compile(r"^\d{1,2}\s*[).\]ºª°]")
_ABOUT = re.compile(rf"^{_THING}\s+(?:D[AEO]S?\s+)?", re.IGNORECASE)
_SPELLED = {"UM": 1, "UMA": 1, "DOIS": 2, "DUAS": 2, "TRES": 3, "QUATRO": 4, "CINCO": 5, "SEIS": 6}
_NOISE = frozenset("""BOM BOA DIA TARDE NOITE OI OLA LUCAS SEGUE SEGUEM A O AS OS E DE DO DA DAS DOS EM NO NA QUE PRA PARA POR FAVOR OBRIGADO OBRIGADA VLW VALEU URGENTE LISTA
LISTAS PLACA PLACAS PLAQUINHA PLAQUINHAS CARTAZ CARTAZES PRECO PRECOS FALTA FALTAM FALTANDO FALTOU FALTOSO ESTA ESTAO TA TAO SEM VERDURA VERDURAS FRUTA FRUTAS LEGUME LEGUMES
HORTIFRUTI HORTI HOJE AMANHA SO MAIS ESSAS ESSES ESTAS ESTES AQUI FAZER FAZ IMPRIMIR PRECISO PRECISA TEM NAO SETOR LOJA MIDIA OCULTA""".split())
_VARIANT = frozenset("BANDEJA PICADA PICADO PICADOS DESCASCADA DESCASCADO BABY KIT CASADINHO SACO CAIXA GRANDE PEQUENA DUPLO SELETA".split())
_SAME = {"BDJ": "BANDEJA", "BJ": "BANDEJA", "BD": "BANDEJA", "BAND": "BANDEJA", "PIC": "PICADA", "DESC": "DESCASCADA", "GRANEL": "GRANEL", "BERINGELA": "BERINJELA", "AIPIM": "MANDIOCA",
         "MACAXEIRA": "MANDIOCA", "PONKAN": "MEXERICA", "PONCAN": "MEXERICA", "POKAN": "MEXERICA", "TANGERINA": "MEXERICA", "GUEROBA": "GUARIROBA", "HAWAI": "HAVAI", "PAPAIA": "HAVAI"}


@dataclass(slots=True)
class Asked:
    """Uma linha da lista."""

    text: str
    amount: int = 1
    said: bool = False  # a quantidade veio escrita
    code: str = ""  # vazio: a pessoa precisa escolher
    options: list[str] = field(default_factory=list)  # códigos parecidos
    printed: bool = False


def _single(word: str) -> str:
    """LIMÕES e LIMÃO, BANANAS e BANANA: a mesma palavra."""
    word = _SAME.get(word, word)
    if len(word) > 4 and word.endswith(("OES", "AES")):
        return word[:-3] + "AO"
    return word[:-1] if len(word) > 3 and word.endswith("S") and not word.endswith("SS") else word


def _words(text: str) -> list[str]:
    return list(dict.fromkeys(_single(word) for word in words(text)))


_FIRST = _HEADS | {fold(name).replace("-", " ").split()[0] for name, _unit in CATALOG.values()}


def _is_head(word: str) -> bool:
    word = word.strip(".,-")
    return word in _FIRST or _single(word) in _FIRST


def _memory_text(text: str) -> str:
    """A escolha guardada vale para "tomate" e "Tomates"."""
    size = size_of(text)
    return " ".join([*_words(text), f"{size[1]:g}{size[0]}" if size else ""]).strip() or text


def _pieces(line: str) -> list[str]:
    """Vários produtos na mesma linha: vírgula, ponto e vírgula, barra, mais e, entre dois produtos, o "e"."""
    found = []
    for part in re.split(r"[;|+•·]|,(?!\d)|(?<=[^\W\d])\s*/\s*(?=[^\W\d])", line):
        both = re.split(r"\s+[eE]\s+", part)
        heads = [_is_head(first[0]) if (first := re.sub(r"^[\W\d]+", "", fold(item)).split()) else False for item in both]
        if len(both) > 1 and all(heads) and not _VARIANT & set(_words(part)):
            found += both
        elif len(both) == 2 and heads[0] and len(_words(both[0])) == 2 and len(_words(both[1])) == 1 and not _VARIANT & set(_words(part)):
            found += [both[0], f"{re.sub(r'^[^a-zA-ZÀ-ÿ]+', '', both[0]).split()[0]} {both[1]}"]  # "repolho roxo e verde"
        else:
            found.append(part)
    return found


def parse(text: str) -> tuple[list[Asked], list[str]]:
    """As linhas de produto e o que foi deixado de lado."""
    lines, skipped = [], []
    for raw in re.sub(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]", "", str(text or "")).splitlines():
        line = _STAMP.sub("", raw).replace("*", " ").replace("_", " ").replace("~", " ").strip()
        before, colon, after = line.partition(":")
        if colon and not any(map(_is_head, fold(before).split())):
            line = after.strip()  # "Faltando:", "João: banana"
        for piece in _pieces(_PRICE.sub(" ", line)):
            piece = re.sub(r"^[^\w]+|[^\w)]+$", "", " ".join(piece.split()))
            if piece:
                lines.append(piece)
    leads = [int(match[1]) for line in lines if (match := _STARTS.match(line))]
    numbered = len(leads) >= 3 and leads == list(range(1, len(leads) + 1))  # "1 banana, 2 tomate, 3 cebola" é a ordem, não a quantidade
    asked = []
    for line in lines:
        if line.isdigit() and len(line) >= 2:
            asked.append(Asked(line))  # o código do produto
            continue
        amount, said, name = 1, False, line
        if (match := _STARTS.match(name)):
            if not numbered and not _NUMBERED.match(name):
                amount, said = int(match[1]), True
            name = name[match.end():]
        if (match := _ENDS.search(name)) and name[:match.start()].strip():
            amount, said, name = int(match[1]), True, name[:match.start()]
        first, _space, rest = name.partition(" ")
        if rest and (number := _SPELLED.get(fold(first))):
            amount, said, name = number, True, rest
        name = _ABOUT.sub("", " ".join(name.strip(" -=.:(").split()))
        seen = set(re.sub(r"[^A-Z ]+", " ", fold(name)).split())
        if not seen or seen <= _NOISE or not any(len(word) > 1 for word in seen):
            skipped.append(line)
            continue
        asked.append(Asked(name, max(1, min(MOST, amount)), said))
    return asked, skipped


def _alike(word: str, other: str) -> float:
    if word == other:
        return 1.0
    if len(word) >= 3 and other.startswith(word):
        return .9  # "abob"
    if len(word) >= 4 and len(other) >= 4:
        return ratio if (ratio := SequenceMatcher(None, word, other, autojunk=False).ratio()) >= .85 else 0.0
    return 0.0


def match(text: str, greens: Iterable[Green]) -> tuple[str, list[str]]:
    """(código certo ou vazio, códigos parecidos)."""
    mine = _words(text)
    if not mine:
        return "", []
    full: list[tuple[Green, list[str], bool]] = []
    for item in greens:
        given = _words(item.name)
        points = [max((_alike(word, other) for other in given), default=0) for word in mine]
        if given and all(points):
            full.append((item, given, min(points) == 1))
    if any(exact for _item, _given, exact in full):  # com a palavra certa na lista, a parecida não disputa ("pinha" e "pinhão")
        full = [row for row in full if row[2]]
    size = size_of(text)
    if len(sized := [row for row in full if size_of(row[0].name) == size]) == 1 and (size or len(sized[0][1]) == len(mine)):  # "bandeja 200g" e só "bandeja"
        return sized[0][0].code, [item.code for item, _given, _exact in full]
    options = [item.code for item, _given, _exact in sorted(full, key=lambda row: (len(row[1]), row[0].name))]

    def only(rows: list) -> str:
        return rows[0][0].code if len(rows) == 1 else ""

    plain = [row for row in full if not _VARIANT & set(row[1]) - set(mine)]
    chosen = (only([row for row in full if len(row[1]) == len(mine)]) or only([row for row in full if len(set(row[1]) - _VARIANT) == len(set(mine) - _VARIANT)] if not plain else [])
              or only(plain) or only(full))
    return chosen, options


class ListReader:
    def __init__(self, book: GreensBook, shelves: ShelfBook, live: LiveShelf | None, memory: Memory) -> None:
        self.book, self.shelves, self.live, self.memory = book, shelves, live, memory
        self.known: dict[str, Green] = {}

    def refresh(self) -> None:
        """Os preços de agora de todas as verduras, inclusive as que só estavam no relatório e o que foi achado na loja toda."""
        self.live.refresh(self.book, [*(item.code for item in self.book.rows(self.shelves)), *self.known])

    def load(self) -> None:
        self.known.update({item.code: item for item in self.book.rows(self.shelves) if item.price > 0})
        self.known.update({item.code: item for item in self.book.outside((shelf for shelf in self.shelves.rows() if shelf.code in self.known), ()) if item.price > 0})

    def read(self, asked: Iterable[Asked], before: Iterable[Asked] = (), *, online: bool = True, tell: Callable[[str], None] | None = None) -> list[Asked]:
        """Liga cada linha a um produto. As escolhas e quantidades da leitura anterior continuam."""
        self.load()
        old = {fold(item.text): item for item in before}
        found: list[Asked] = []
        for number, item in enumerate(asked, 1):
            last = old.get(fold(item.text))
            kept = last.code if last and last.code in self.known else next((code for code in self.memory.get(_memory_text(item.text)) if code in self.known), "")
            chosen, options = match(item.text, self.known.values())
            if not (kept or chosen or options) and online and self.live is not None:
                if tell:
                    tell(f"Procurando no CISS: {item.text} ({number})")
                chosen, options = self._outside(item.text)
            item.code, item.options = kept or chosen, options
            if last and not item.said:
                item.amount = last.amount
            twin = next((row for row in found if item.code and row.code == item.code), None)
            if twin is None:
                found.append(item)
            else:  # a mesma verdura escrita duas vezes: uma linha só
                twin.amount = max(twin.amount, item.amount)
        return found

    def _outside(self, text: str) -> tuple[str, list[str]]:
        """Fora da lista das verduras: procura na loja toda. Só o código escrito entra sozinho; nome a pessoa confirma."""
        rows = self.search(text)
        return (rows[0].code if bare(text) and len(rows) == 1 else ""), [item.code for item in rows[:30]]

    def search(self, text: str) -> list[Green]:
        here = [self.known[code] for code in match(text, self.known.values())[1]]
        away = self.book.outside(self.live.search(text), [item.code for item in here]) if self.live is not None else []
        for item in away:
            self.live.keep(item.code)
            self.known[item.code] = item
        return [*here, *away]

    def learn(self, text: str, code: str) -> None:
        self.memory.learn(_memory_text(text), [code])


def expand(rows: Iterable[tuple[Green, int]]) -> list[tuple[Green, Green, int]]:
    """(em cima, embaixo, folhas). Primeiro as folhas com a mesma verdura nas duas metades; depois as que sobraram, duas a duas."""
    sheets, single = [], []
    for item, amount in rows:
        if amount >= 2:
            sheets.append((item, item, amount // 2))
        if amount % 2:
            single.append(item)
    sheets += [(single[index], single[index + 1] if index + 1 < len(single) else single[index], 1) for index in range(0, len(single), 2)]
    return sheets


__all__ = ["MOST", "Asked", "ListReader", "expand", "match", "parse"]
