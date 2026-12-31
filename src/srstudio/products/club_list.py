"""Uma lista inteira para o Clube SR (Beta 2.12). Sem janela: a leitura da lista, a conferência e o envio.

Os códigos de barras vêm do CISS: o produto e todos os da cadeia de preço dele vão no mesmo cadastro. Os cadastros antigos do Clube só servem para o nome,
a foto e para avisar de algum código que não está na cadeia. Quem grava é sempre o ``ClubSender``, com as mesmas travas do Cartaz manual.
"""
from __future__ import annotations

import re
import threading
import uuid
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path

from srstudio.core.models import to_decimal
from srstudio.core.money import reais
from srstudio.posters.manual import money
from srstudio.posters.promo_list import shared_name
from srstudio.products.ciss import BARCODE, CissError, CissLink, Hit, Linked, NeedLogin, bare, pick
from srstudio.products.club_photos import PhotoBank
from srstudio.products.club_send import ABOUT_MAX, CAROUSELS, NAME_MAX, OPENS, ClubSender, Found, Offer, Old, Photo, Result, Unsure, plain, problems
from srstudio.products.club_shelf import GENERAL, LOOSE, said_units, shelf_of, with_unit
from srstudio.products.greens_list import _NOISE, _STAMP
from srstudio.products.match import Memory
from srstudio.products.promo_data import PromoData

Tell = Callable[[str], None]
MOST = 150  # produtos numa lista
STOP_AFTER = 3  # erros seguidos
CHECK_EXTRAS = 25  # códigos de cadastro antigo que são procurados no CISS, por produto
_PRICE = re.compile(r"(?:\b(?:DE|POR|CLUBE|APP|PRE[ÇC]O|NORMAL|PROMO[ÇC][ÃA]O|A)\s*[:=]?\s*)*(?:R\$\s*(\d{1,3}(?:\.\d{3})+(?:,\d{1,2})?|\d{1,3}(?: \d{3})+,\d{2}|\d{1,6}(?:[.,]\d{1,2})?)(?!\d|[.,]\d)"
                    r"|(?<![\d.,])(\d{1,3}(?:\.\d{3})+,\d{2}|\d{1,4}[.,]\d{2})(?![\d.,]|\s*(?:L|LT|LTS|ML|G|GR|KG|LITROS?|M|MTS?|METROS?|CM|MM)\b))", re.IGNORECASE)
_BOX = r"(?:CXS?|CAIXAS?|FDS?|FARDOS?)"
_LIMIT = re.compile(rf"\bLIM(?:ITE)?\.?\s*(?:DE\s*)?[:=]?\s*(\d{{1,3}})\s*({_BOX}\b)?(?:\s*(?:UN|UND|UNID|UNIDADES?|KG|POR CPF|P/ CPF))*\b", re.IGNORECASE)
_BOXES = re.compile(rf"^\s*(\d{{1,3}})\s*({_BOX})\b", re.IGNORECASE)
_PACK = re.compile(r"\b(\d{1,2})\s*X\s*1\b|\b(?:C\s*/|COM|CX|CAIXA|FD|FARDO)\s*(\d{1,2})(?!\d|[.,]\d|\s*(?:ML|L|LT|G|GR|KG)\b)", re.IGNORECASE)
_CODE = re.compile(r"^\D{0,3}(\d{8,14})\b")
_WORDS = _NOISE | {"CLUBE", "PRODUTO", "PRODUTOS", "CODIGO", "OFERTA", "OFERTAS", "PROMOCAO", "SR", "VALIDADE", "LIMITE", "NOME"}


@dataclass(slots=True)
class Code:
    code: str
    name: str = ""
    sub: str = ""  # código interno do CISS


@dataclass(slots=True)
class Item:
    """Um cadastro do Clube: um produto, ou a cadeia de preço inteira."""

    text: str  # como veio na lista
    query: str = ""  # o que procurar no CISS
    typed: str = ""  # o nome que a pessoa escreveu, quando a lista traz também o código
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    code: str = ""  # código interno do CISS; vazio, falta escolher o produto
    options: list[Hit] = field(default_factory=list)
    name: str = ""
    codes: list[Code] = field(default_factory=list)
    chain: str = ""
    chain_id: str = ""
    normal: str = ""
    club: str = ""
    limit: str = ""  # em unidades, como o Clube conta
    boxes: int = 0  # a planilha diz em caixas, e ainda não se sabe quantas unidades são
    limit_note: str = ""
    by_weight: bool = False
    carousel: str = CAROUSELS[0]
    start: str = ""  # só deste produto; vazio, o da lista
    end: str = ""
    flavours: list[Code] = field(default_factory=list)  # os outros sabores do mesmo cartaz, que a pessoa juntou no Montador
    extras: list[Code] = field(default_factory=list)  # estão num cadastro antigo do Clube e não estão na cadeia do CISS
    found: Found | None = None
    lead: str = ""  # o código usado para procurar no Clube
    photos: list[Photo] = field(default_factory=list)
    photo: Photo | None = None
    named: bool = False  # a pessoa mexeu no nome
    shelved: bool = False  # a pessoa escolheu a categoria
    note: str = ""
    error: str = ""
    result: Result | None = None

    @property
    def title(self) -> str:
        return self.name or self.text

    @property
    def ready_codes(self) -> tuple[str, ...]:
        """O da busca vem primeiro: é por ele que o envio procura o cadastro depois."""
        every = tuple(dict.fromkeys(row.code for row in self.codes))
        return (self.lead, *(code for code in every if code != self.lead)) if self.lead in every else every


# --------------------------------------------------------------------------
# A lista
# --------------------------------------------------------------------------
def parse(text: str) -> tuple[list[Item], list[str]]:
    """Uma linha por produto: nome ou código, com preço e limite se tiver. Também devolve o que foi deixado de lado."""
    items, skipped = [], []
    for raw in re.sub(r"[\u200b-\u200f\u202a-\u202e\u2060\ufeff]", "", str(text or "")).splitlines():
        line = " ".join(_STAMP.sub("", raw).replace("*", " ").replace("_", " ").replace("~", " ").split())
        if not line:
            continue
        limit = _LIMIT.search(line)
        rest = _LIMIT.sub(" ", line)
        prices = [value for first, second in _PRICE.findall(rest) if (value := to_decimal(f"R$ {first or second}")) and value > 0]  # com o R$, "1.299" é mil e duzentos
        rest = re.sub(r"^[^\w]+|[^\w)]+$", "", " ".join(_PRICE.sub(" ", rest).split()))
        code = _CODE.match(rest)
        name = re.sub(r"^[^\w]+", "", rest[code.end():]).strip() if code else rest
        words = set(re.sub(r"[^A-Z ]+", " ", plain(name).upper()).split())
        if not code and not bare(rest) and (not words or words <= _WORDS or not any(len(word) > 1 for word in words)):
            skipped.append(line)
            continue
        item = Item(line, query=code[1] if code else rest, typed=name.upper() if code and words else "")
        if limit:
            set_limit(item, f"{limit[1]} {limit[2] or ''}")
        if len(prices) == 1:
            item.club = reais(prices[0])
        elif len(prices) == 2:
            item.normal, item.club = reais(max(prices)), reais(min(prices))
        elif prices:
            item.note = "Vieram vários preços na linha. Escreva o preço Clube."  # pode ter custo no meio
        items.append(item)
    return items, skipped


def set_limit(item: Item, text: object) -> None:
    """"6 UN" é 6; "10CX" fica guardado em caixas, para virar unidades depois."""
    text = str(text or "")
    if box := _BOXES.match(text):
        item.limit, item.boxes = "", int(box[1])
    else:
        item.limit, item.boxes = (number[0] if (number := re.search(r"\d+", text)) else ""), 0


def pack_of(*names: str) -> int:
    """Quantas unidades vêm na caixa, quando o nome diz: "LATA 12X1 350ML", "C/18"."""
    for name in names:
        if match := _PACK.search(str(name or "")):
            if (many := int(match[1] or match[2])) > 1:
                return many
    return 0


def _open_book(path: str | Path):
    from openpyxl import load_workbook

    try:
        return load_workbook(path, data_only=True)
    except Exception:  # noqa: BLE001 - a planilha já foi lida uma vez; sem isto, só fica sem o limite solto e sem os sabores
        return None


def _loose_limits(book) -> Callable[[str, int], str]:
    """Na Segunda, o "6CX" da cerveja fica solto em outra coluna da linha."""
    def find(sheet: str, row: int) -> str:
        try:
            return next((cell.strip() for cell in next(book[sheet].iter_rows(min_row=row, max_row=row, values_only=True)) if isinstance(cell, str) and re.fullmatch(rf"\s*\d{{1,3}}\s*{_BOX}\s*", cell, re.IGNORECASE)), "")
        except (KeyError, StopIteration, TypeError, ValueError):
            return ""
    return find


def _poster_codes(book) -> dict[str, list[Code]]:
    """A aba CÓDIGOS do Montador: para cada código, todos os do mesmo cartaz. Na aba da promoção só cabe o primeiro."""
    if book is None or "CÓDIGOS" not in book.sheetnames:
        return {}
    posters: dict[tuple, list[Code]] = {}
    for row in book["CÓDIGOS"].iter_rows(min_row=2, max_col=6, values_only=True):
        ean, code, name, promo, club, poster = (*row, *[None] * 6)[:6]
        if poster and (mine := bare(ean or code)):
            posters.setdefault((poster, promo, club), []).append(Code(mine, str(name or ""), bare(code)))
    return {row.code: rows for rows in posters.values() for row in rows}


def from_sheet(path: str | Path) -> tuple[list[Item], tuple[date, date] | None, list[str]]:
    """Os produtos com preço Clube de uma planilha de promoção, o período dela e o que ficou de fora."""
    from srstudio.mobile.catalog import validity_bounds
    from srstudio.posters.importers import PromotionWorkbookImporter

    read = PromotionWorkbookImporter().import_file(path)
    if not read.products:
        raise ValueError(" ".join(read.errors[:1]) or "Não achei produtos nesta planilha.")
    book = _open_book(path)
    items, without, days, loose, posters = [], [], None, _loose_limits(book), _poster_codes(book)
    for product in read.products:
        promo = product.price if product.metadata.get("promotion_type") != 3 else None
        club = product.app_price or (product.price if promo is None else to_decimal(product.metadata.get("club_price_original") or ""))
        if not club:
            without.append(product.original_name)
            continue
        name = " ".join(product.original_name.upper().split())
        items.append(Item(name, query=bare(product.code) or name, typed=name, club=reais(club), normal=reais(promo) if promo and promo > club else ""))
        set_limit(items[-1], product.cpf_limit or loose(str(product.metadata.get("sheet") or ""), int(product.metadata.get("source_row") or 0)))
        items[-1].flavours = [row for row in posters.get(items[-1].query, ()) if row.code != items[-1].query]
        try:
            mine = validity_bounds(product.validity or "")
        except (ValueError, TypeError, AttributeError):
            mine = None
        days = days or mine
        if mine and mine != days:  # o cartaz que vale também na promoção seguinte
            own_period(items[-1], mine)
    if not items:
        raise ValueError("Nenhum produto desta planilha tem preço na coluna CLUBE.")
    return items, days, without


def own_period(item: Item, days: tuple[date, date]) -> None:
    """A data só deste produto, na hora em que a loja liga as ofertas."""
    item.start, item.end = f"{days[0]:%d/%m/%Y} {OPENS:%H:%M}", f"{days[1]:%d/%m/%Y}"


def moment(day: str, hour: str, *, today: date | None = None) -> datetime:
    """"05/01" e "5:30" viram data e hora. Sem o ano, é a próxima vez que esse dia chega."""
    today = today or date.today()
    match = re.fullmatch(r"\s*(\d{1,2})\s*[/.-]\s*(\d{1,2})(?:\s*[/.-]\s*(\d{4}|\d{2}))?\s*", str(day or ""))
    clock = re.fullmatch(r"\s*(\d{1,2})\s*(?:[:hH.]\s*(\d{2})?)?\s*(?:h|H)?\s*", str(hour or "")) or re.fullmatch(r"\s*(\d{2})(\d{2})\s*", str(hour or ""))
    try:
        if not match:
            raise ValueError
        year = int(match[3]) + (2000 if len(match[3]) == 2 else 0) if match[3] else today.year
        made = date(year, int(match[2]), int(match[1]))
        if not match[3] and made < today:
            made = date(year + 1, made.month, made.day)
    except ValueError:
        raise ValueError(f"Não entendi a data \"{str(day).strip()}\". Escreva como 05/01/2027.") from None
    try:
        if not clock:
            raise ValueError
        return datetime.combine(made, time(int(clock[1]), int(clock[2] or 0)))
    except ValueError:
        raise ValueError(f"Não entendi o horário \"{str(hour).strip()}\". Escreva como 05:30.") from None


def split_moment(text: str) -> tuple[str, str]:
    day, _space, hour = " ".join(str(text or "").split()).partition(" ")
    return day, hour


# --------------------------------------------------------------------------
# A conferência e o envio
# --------------------------------------------------------------------------
class ClubList:
    """A lista aberta. Fica viva mesmo se a pessoa trocar de aba no meio do envio."""

    def __init__(self, data: PromoData, sender: ClubSender, bank: PhotoBank | None = None) -> None:
        self.data, self.sender, self.bank = data, sender, bank or PhotoBank()
        self.shelves = Memory(data.memory.path.with_name("clube-categorias.json"))  # as que a pessoa trocou
        self.items: list[Item] = []
        self.start_day = self.start_hour = self.end_day = ""
        self.end_hour = "23:59"
        self.busy = ""  # "ciss", "clube" ou "mandar"
        self.current = ""  # o que está sendo mandado
        self.stop = threading.Event()

    @property
    def link(self) -> CissLink:
        return self.data.link

    # ---- Datas -------------------------------------------------------------------
    def period(self, item: Item | None = None, now: datetime | None = None) -> tuple[datetime, datetime]:
        now = (now or datetime.now()).replace(second=0, microsecond=0)
        own_start, own_end = split_moment(item.start) if item else ("", ""), split_moment(item.end) if item else ("", "")
        start = moment(own_start[0], own_start[1] or "00:00", today=now.date()) if own_start[0] else (
            moment(self.start_day, self.start_hour or "00:00", today=now.date()) if self.start_day.strip() else now)
        if not own_end[0] and not self.end_day.strip():
            raise ValueError("Diga até quando a oferta vale.")
        end = moment(own_end[0], own_end[1] or "23:59", today=now.date()) if own_end[0] else moment(self.end_day, self.end_hour or "23:59", today=now.date())
        start = max(start, now)  # hora que já passou é "agora"
        if end <= now:
            raise ValueError(f"A data de terminar já passou: {end:%d/%m/%Y às %H:%M}.")
        if end <= start:
            raise ValueError("A oferta termina antes de começar.")
        return start, end

    def fix_dates(self, now: datetime | None = None) -> None:
        """Ao confirmar, a data ganha o ano: "05/01" virava a do ano seguinte se o envio passasse da meia-noite."""
        now = now or datetime.now()

        def whole(day: str) -> str:
            return f"{moment(day, '0:00', today=now.date()):%d/%m/%Y}" if day.strip() else day
        self.start_day, self.end_day = whole(self.start_day), whole(self.end_day)
        for item in self.waiting():
            for key in ("start", "end"):
                day, hour = split_moment(getattr(item, key))
                setattr(item, key, f"{whole(day)} {hour}".strip())

    # ---- O que falta ---------------------------------------------------------------
    def offer(self, item: Item, now: datetime | None = None) -> Offer:
        start, end = self.period(item, now)
        if item.boxes and not item.limit.strip():
            raise ValueError(f"O limite está em caixas ({item.boxes} CX). Escreva quantas unidades são.")
        if item.limit.strip() and not item.limit.strip().isdigit():
            raise ValueError("O limite por cliente é só o número.")
        name = with_unit(item.name, item.by_weight, item.carousel, NAME_MAX)
        return Offer(name, name[:ABOUT_MAX], item.ready_codes, money(item.normal) or Decimal(0), money(item.club) or Decimal(0), start, end, int(item.limit.strip() or 0), item.by_weight,
                     item.carousel)

    def missing(self, item: Item, now: datetime | None = None) -> str:
        """O primeiro motivo para este produto ainda não poder ir. Vazio: pronto."""
        if not item.code:
            return "Escolha o produto"
        if not item.codes:
            return "Falta o código de barras"
        if (money(item.club) or 0) <= 0:
            return "Falta o preço Clube"
        if (other := self.rival(item)) is not None:
            return f"O mesmo código está em \"{other.title}\". Deixe em uma linha só"
        if len(owners := self.owners(item)) > 1:
            return f"Códigos em {len(owners)} cadastros do SR Studio (nº {', '.join(str(row.get('id') or '?') for row in owners[:3])}). Tire os que já estão no outro"
        try:
            offer = self.offer(item, now)
        except ValueError as exc:
            return str(exc).rstrip(".")
        if wrong := problems(offer):
            return wrong[0].rstrip(".")
        if item.found is not None and item.photo is None:
            return "Falta a foto: escolha uma das parecidas" if item.photos else "Falta a foto"
        return ""

    def owners(self, item: Item) -> list[dict]:
        try:
            return self.sender.book.owners(row.code for row in item.codes)
        except CissError:
            return []

    def rival(self, item: Item) -> Item | None:
        mine = {row.code for row in item.codes}
        return next((other for other in self.items if other is not item and other.result is None and mine & {row.code for row in other.codes}), None)

    def warnings(self, item: Item, now: datetime | None = None) -> list[str]:
        """O que não impede, mas a pessoa precisa saber antes."""
        now, found = now or datetime.now(), []
        found += [text for text in (item.note, item.limit_note) if text]
        if item.extras:
            found.append(f"O Clube antigo tem {_many(len(item.extras), 'código que não está', 'códigos que não estão')} na cadeia do CISS")
        if item.found is not None and item.found.id and (row := next(iter(self.owners(item)), None)):
            try:
                start, _end = self.period(item, now)
                if start > now and datetime.fromisoformat(row["start"]) <= now <= datetime.fromisoformat(row["end"]):
                    found.append(f"Ele já está no ar por R$ {reais(Decimal(row['price']))} e sai até a data nova: o cadastro é o mesmo")
            except (ValueError, KeyError, TypeError, ArithmeticError):
                pass
        if item.found is not None and item.found.running:
            found.append(f"Um cadastro antigo está valendo agora: {item.found.running[0]}")
        return found

    def waiting(self) -> list[Item]:
        """Os prontos que ainda não foram."""
        return [item for item in self.items if item.result is None and item.found is not None and not self.missing(item)]

    # ---- Achar no CISS ----------------------------------------------------------------
    def resolve(self, tell: Tell | None = None) -> None:
        """Acha os produtos que faltam, com o preço de venda e a cadeia de preço de cada um."""
        tell = tell or (lambda _text: None)
        todo = [item for item in self.items if not item.code and item.result is None]
        groups: dict[str, list[str]] = {}
        for item, (_line, found) in zip(todo, self.data.find([item.query or item.text for item in todo], tell), strict=True) if todo else ():
            item.options = found.options
            groups[item.id] = found.chosen[:1] or found.several  # vários sabores: vale se todos forem da mesma cadeia
            code = bare(item.query)
            if groups[item.id] and code and len(code) < BARCODE and item.typed and not pick(code, item.typed, found.options):  # o código de balança de um é o interno de outro
                item.error, groups[item.id] = f"No CISS, o código {code} é {found.options[0].name}. Escolha o produto certo", []
        tell("Buscando a cadeia de preço no CISS...")
        hits = {hit.code: hit for item in todo for hit in item.options if hit.code in groups[item.id]}
        linked = self.link.chains(hits.values()) if hits else {}
        chosen: list[tuple[Item, Hit]] = []
        for item in todo:
            codes = groups[item.id]
            chain = linked[codes[0]].chain if codes and codes[0] in linked else None
            if len(codes) == 1 or codes and chain is not None and set(codes) <= {row.code for row in chain.members}:
                chosen.append((item, hits[codes[0]]))
        self._fill(chosen, linked)
        self.join()

    def choose(self, item: Item, hit: Hit) -> None:
        """A pessoa escolheu o produto desta linha. Roda fora da janela."""
        if item.code and item.code != hit.code:
            item.flavours = []  # eram do produto anterior
        self._fill([(item, hit)], self.link.chains([hit]))
        if not bare(item.query):
            self.data.memory.learn(item.query or item.text, [hit.code])
        self.join()

    def _fill(self, chosen: list[tuple[Item, Hit]], linked: dict[str, Linked]) -> None:
        prices = self.link.prices(hit.code for _item, hit in chosen) if chosen else {}
        for item, hit in chosen:
            link, price = linked.get(hit.code), prices.get(hit.code)
            item.code, item.found, item.lead, item.extras, item.photos, item.photo, item.error = hit.code, None, "", [], [], None, ""
            item.by_weight = price.by_weight if price is not None else said_units(item.typed) == {"KG"}
            mine = hit.ean or hit.code
            chain = link.chain if link else None
            if chain is not None:
                rows = sorted(chain.members, key=lambda row: (row.code != hit.code, row.name))
                item.codes = [Code(row.ean, row.name, row.code) for row in rows]
                item.chain, item.chain_id = chain.name, chain.id
            else:
                item.codes = [Code(link.member.ean if link and len(link.member.ean) >= BARCODE else mine, hit.name, hit.code)]
                item.chain = item.chain_id = ""
                if link is None:
                    item.note = "Não consegui ver a cadeia de preço deste produto. Confira os códigos"
            if price is None:  # sem ele não dá para saber se a carne é por quilo
                item.note = ". ".join(filter(None, (item.note, "O CISS não deu o preço deste produto. Confira o preço normal e se é por KG ou UN")))
            item.codes += [row for row in item.flavours if row.code not in {have.code for have in item.codes}]
            if not item.named:
                item.name = (item.typed or (shared_name([row.name for row in item.codes]) if chain is not None else hit.name)).upper().strip()[:NAME_MAX].strip()
            if not item.shelved:
                item.carousel = self.shelf(item)
            self.put_unit(item)
            if not item.normal and price is not None and price.retail > 0:
                item.normal = reais(price.retail)

    def join(self) -> None:
        """Dois produtos da mesma cadeia com o mesmo preço são um cadastro só. Com preços diferentes ficam os dois, para a pessoa decidir."""
        kept: list[Item] = []
        for item in self.items:
            twin = next((other for other in kept if item.code and other.result is None and item.result is None and {row.code for row in other.codes} & {row.code for row in item.codes}
                         and (item.start, item.end) == (other.start, other.end) and (not item.club or not other.club or money(item.club) == money(other.club))), None)
            if twin is None:
                kept.append(item)
                continue
            twin.club = twin.club or item.club
            if not twin.limit and not twin.boxes:
                twin.limit, twin.boxes = item.limit, item.boxes
            twin.codes += [row for row in item.codes if row.code not in {have.code for have in twin.codes}]
            if not twin.named and twin.typed and item.typed and twin.typed != item.typed:  # "DOWNY ALFAZEMA" e "DOWNY BRISA"
                twin.name = shared_name([twin.typed, item.typed])[:NAME_MAX].strip()
        self.items[:] = kept

    def shelf(self, item: Item, olds: Iterable[Old] = ()) -> str:
        """A categoria: a que a pessoa já escolheu para ele, a do Clube se disser o que o produto é, ou a do nome."""
        known = self.shelves.get(_shelf_key(item))
        if known and known[0] in CAROUSELS:
            return known[0]
        for old in olds:
            if (name := next((name for name in CAROUSELS if plain(name) == plain(old.carousel)), "")) and name not in LOOSE:
                return name
        return next((name for text in (item.name, item.typed, *(row.name for row in item.codes[:1])) if (name := shelf_of(text)) not in ("Mercearia", GENERAL)), shelf_of(item.name))

    @staticmethod
    def put_unit(item: Item) -> None:
        """Carne, verdura e padaria: KG ou UN no fim do nome."""
        item.name = with_unit(item.name, item.by_weight, item.carousel, NAME_MAX)

    def _unit_limit(self, item: Item, olds: Iterable[Old]) -> None:
        """O Clube conta em unidades. Com o tamanho da caixa no nome é só multiplicar; sem ele, vale o limite que o Clube já usou."""
        if not item.boxes or item.limit.strip():
            return
        olds = list(olds)
        pack = pack_of(item.typed, item.text, *(old.name for old in olds), *(row.name for row in item.codes[:3]))
        before = next((old.limit for old in olds if old.limit > 0), 0)
        if pack:
            item.limit = str(item.boxes * pack)
            item.limit_note = f"Limite: {item.boxes} CX de {pack} são {item.limit} unidades. No Clube antigo era {before}" if before and before != item.boxes * pack else ""
        elif before:
            item.limit = str(before)
            item.limit_note = f"Limite de {before} unidades, igual ao do Clube antigo (a planilha diz {item.boxes} CX)"

    # ---- Olhar no Clube -----------------------------------------------------------------
    def look(self, tell: Tell | None = None, items: Iterable[Item] | None = None) -> None:
        """Nome, foto e códigos que o Clube já tem. Só leitura."""
        tell = tell or (lambda _text: None)
        todo = [item for item in (self.items if items is None else items) if item.code and item.found is None and item.result is None]
        done = 0
        self.bank.refresh()
        for item in todo:
            item.error = ""

        def one(item: Item) -> None:
            try:
                self._look(item, self.sender.twin())
            except NeedLogin:
                raise
            except CissError as exc:
                item.error = str(exc)

        with ThreadPoolExecutor(max_workers=3, thread_name_prefix="sr-clube-lista") as pool:
            for _ in pool.map(one, todo):
                done += 1
                tell(f"Conferindo no Clube, sem mudar nada: {done} de {len(todo)}")

    def _look(self, item: Item, sender: ClubSender) -> None:
        codes = [row.code for row in item.codes]
        owned = {code for row in sender.book.owners(codes) for code in row.get("codes", [])}
        order = sorted(codes, key=lambda code: code not in owned)
        found, lead = None, ""
        for code in order[:3]:  # o cadastro antigo pode ter só outro sabor
            tried = sender.look(code)
            if found is None or tried.id or tried.olds:
                found, lead = tried, code
            if tried.id or tried.olds:
                break
        have = set(codes)
        family = [code for code in dict.fromkeys((*(found.codes if found.id else ()), *(code for old in found.olds for code in old.codes))) if code not in have]
        item.extras = self._extras(item, family)
        item.photos = list(found.photos)
        names = (item.name, item.typed, *(row.name for row in item.codes), *(old.name for old in found.olds))
        if (own := self.bank.exact(names, ("", "", *(row.code for row in item.codes)))) is not None:
            item.photos.append(own)
        if not item.photos:
            item.photos = self.bank.like(item.typed or item.name)
        item.photo = item.photo or next((photo for photo in item.photos if photo.sure), None)
        if old := next((old for old in found.olds if old.name and (len(old.codes) > 1 or len(item.codes) == 1)), None):
            if not item.named and not item.typed:
                item.name = old.name.upper()[:NAME_MAX].strip()
        known = (*((found.mine,) if found.mine else ()), *found.olds)
        if not item.shelved:
            item.carousel = self.shelf(item, known)
        self._unit_limit(item, known)
        self.put_unit(item)
        item.lead, item.found = lead, found

    def _extras(self, item: Item, family: list[str]) -> list[Code]:
        """Dos códigos que só o Clube tem: outro código de barras de um produto da cadeia entra sozinho; os outros a pessoa decide."""
        extras, members = [], {row.sub for row in item.codes if row.sub}
        for number, code in enumerate(family):
            hits = []
            if number < CHECK_EXTRAS:
                try:
                    hits = [hit for hit, _deal in self.link.exact(code)]
                except CissError:
                    pass
            if any(hit.code in members for hit in hits):
                item.codes.append(Code(code, hits[0].name, hits[0].code))
            else:
                extras.append(Code(code, hits[0].name if hits else "não está no CISS"))
        return extras

    def take_extras(self, item: Item) -> None:
        item.codes += item.extras
        item.extras = []

    def set_codes(self, item: Item, codes: Iterable[str]) -> None:
        """Os códigos que a pessoa deixou na caixa."""
        known = {row.code: row for row in (*item.codes, *item.extras)}
        item.codes = [known.get(code, Code(code)) for code in codes]
        item.extras = [row for row in item.extras if row.code not in {have.code for have in item.codes}]

    # ---- Mandar ---------------------------------------------------------------------------
    def send(self, tell: Tell | None = None, sent: Callable[[Item, Offer], None] | None = None) -> int:
        """Um por um. O que der errado fica na lista com o motivo, e os outros continuam."""
        tell = tell or (lambda _text: None)
        todo, many, bad = self.waiting(), 0, 0
        self.stop.clear()
        try:
            for number, item in enumerate(todo, 1):
                if self.stop.is_set():
                    break
                self.current = item.id
                say = f"Mandando {number} de {len(todo)}: {item.name}"
                tell(say)
                try:
                    offer = self.offer(item)
                    photo = None if item.found.id and item.photo in item.found.photos else item.photo.data
                    item.result = self.sender.send(offer, item.found, photo)
                except NeedLogin:
                    raise  # entra de novo e continua do que falta
                except (CissError, ValueError) as exc:
                    item.error, bad = str(exc), bad + 1
                    if isinstance(exc, Unsure):
                        item.found = None  # a próxima tentativa procura antes de mandar
                    if bad >= STOP_AFTER:
                        raise CissError(f"Parei depois de {STOP_AFTER} erros seguidos. O último: {exc}") from exc
                    continue
                item.error, many = "", many + 1
                if item.result.withdrawn:  # o site gravou errado e a oferta foi tirada do ar: três assim e a lista para
                    if (bad := bad + 1) >= STOP_AFTER:
                        raise CissError(f"Parei: o site do Clube gravou {STOP_AFTER} produtos seguidos com dados diferentes. Todos foram tirados do ar.")
                    continue
                bad = 0
                if item.shelved:
                    self.shelves.learn(_shelf_key(item), [item.carousel])
                if sent is not None:
                    sent(item, offer)
        finally:
            self.current = ""
        return many


def _shelf_key(item: Item) -> str:
    return item.chain or (item.codes[0].name if item.codes else item.name)


def _many(count: int, one: str, more: str) -> str:
    return f"{count} {one if count == 1 else more}"


__all__ = ["ClubList", "Code", "Item", "from_sheet", "moment", "own_period", "pack_of", "parse", "set_limit", "split_moment"]
