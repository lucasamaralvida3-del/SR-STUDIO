"""A lista de uma promoção, do caderno à planilha (Beta 2.0). Sem janela e sem rede: só os dados e as regras.

Cada linha é um cartaz e pode juntar vários códigos (os sabores). O preço é digitado uma vez, a conferência é na hora, e a planilha sai no formato que
Promoções e o Estúdio já leem.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

from srstudio.core.models import to_decimal
from srstudio.core.money import reais
from srstudio.core.saved import fields_of
from srstudio.products.greens import fold

LOW_MARGIN = Decimal("0.10")  # sobre o custo, como no Montador da versão 4
CLEANING = ("DETERGENTE", "DET ", "AMACIANTE", "DESINFETANTE", "DESINF ", "AGUA SANITARIA", "SABAO", "LIMPADOR", "LIMP ", "LIMPA ", "ESPONJA", "LA DE ACO", "LA ACO", "RODO", "VASSOURA", "VASS ", "SAPONACEO",
            "SACO LIXO", "SACO DE LIXO", "SACO P LIXO", "CERA ", "LAVA ROUPA", "ALVEJANTE", "MULTIUSO", "ODORIZ", "PANO ", "SODA ", "FLANELA", "INSETICIDA", "LUSTRA", "TIRA MANCHA", "AROMATIZ")
MEAT = ("ACEM", "ALMONDEGA", "BACON", "BIFE", "CARNE ", "COSTELA", "COXA ", "COXAO", "LINGUICA", "LOMBO", "MOCOTO", "MUSCULO", "PANCETA", "PERNIL", "PICANHA", "SALSICHA", "FRANGO", "FILE", "ALCATRA",
        "FRALDINHA", "MAMINHA", "PATINHO", "CONTRA", "SUINO", "BOVINO")
GREENS = ("BANANA", "ABACAXI", "ABACATE", "ALFACE", "ALHO ", "BATATA ", "BETERRABA", "CENOURA", "CEBOLA", "CHUCHU", "LARANJA", "LIMAO", "MACA ", "MAMAO", "MANGA", "MELANCIA", "MORANGO", "PERA ", "REPOLHO",
          "TOMATE", "UVA ", "VAGEM", "BROCOLIS", "PEPINO", "PIMENTAO", "ABOBORA", "MANDIOCA", "QUIABO", "JILO")


SCAN = "scan"  # as promoções aceitas na Scanntech: vêm prontas do site, com código, preço e limite (Beta 2.02)


@dataclass(frozen=True, slots=True)
class Campaign:
    id: str
    label: str
    titles: tuple[tuple[str, str], ...]  # (bloco, enunciado), na ordem da planilha da loja
    rest: str = "main"  # o bloco que recebe o que não é dos outros


CAMPAIGNS = {item.id: item for item in (
    Campaign("segunda", "Segunda da Limpeza", (("limpeza", "OFERTAS DA LIMPEZA SANJU"), ("economia", "OFERTAS DA ECONOMIA SANJU"), ("cervejas", "OFERTAS DAS CERVEJAS SANJU"), (SCAN, "OFERTAS SCAN SANJU")), "economia"),
    Campaign("terca", "Terça Verde", (("main", "OFERTA TERÇA VERDE SANJU"),)),
    Campaign("quarta", "Quarta Café com Pão", (("main", "CAFÉ COM PÃO SANJU"),)),
    Campaign("quinta", "Quinta Filé", (("main", "OFERTA QUINTA FILÉ SANJU"), ("cervejas", "OFERTA DAS CERVEJAS SANJU"))),
    Campaign("fds", "Fim de Semana", (("main", "OFERTA FIM DE SEMANA SANJU"), ("cervejas", "OFERTA DAS CERVEJAS SANJU"), (SCAN, "OFERTA SCAN SANJU"))),
    Campaign("carnes", "Carnes e Verduras", (("verduras", "OFERTAS DAS VERDURAS SANJU"), ("carnes", "OFERTAS DAS CARNES SANJU")), "carnes"),
    Campaign("clube", "Ofertas do Clube", (("main", "OFERTAS EXCLUSIVAS CLUBE SANJU"),)),
    Campaign("outra", "Outra", (("main", "OFERTAS ESPECIAIS SANJU"),)),
)}
PART_NAMES = {"limpeza": "Limpeza", "economia": "Economia", "cervejas": "Cervejas", "verduras": "Verduras", "carnes": "Carnes", SCAN: "Scanntech"}


@dataclass(slots=True)
class Variant:
    code: str
    ean: str
    name: str
    retail: str = "0"
    cost: str = "0"
    by_weight: bool = False


@dataclass(slots=True)
class Line:
    text: str  # como a pessoa escreveu
    id: str = field(default_factory=lambda: uuid4().hex[:10])
    name: str = ""
    unit: str = "UN"
    variants: list[Variant] = field(default_factory=list)
    promo: str = ""
    club: str = ""
    limit: str = ""
    last_price: str = ""  # última promoção no sistema
    last_when: str = ""
    last_club: str = ""
    last_club_when: str = ""
    checked: bool = False  # última promoção já consultada
    until: str = ""  # o mesmo cartaz vale até o fim da outra lista
    covered: str = ""  # o cartaz desta linha já saiu em outra lista
    block: str = ""  # a parte da planilha que a pessoa escolheu; vazio, o programa separa pelo nome
    scan: str = ""  # número da promoção na Scanntech; esta linha não é consultada no CISS
    scan_end: str = ""  # até quando a Scanntech paga

    @property
    def ready(self) -> bool:
        return bool(self.variants)

    @property
    def cost(self) -> Decimal:
        """O maior custo entre os sabores: o preço é um só."""
        return max((Decimal(item.cost) for item in self.variants), default=Decimal(0))

    @property
    def retail(self) -> Decimal:
        prices = [Decimal(item.retail) for item in self.variants if Decimal(item.retail) > 0]
        return min(prices, default=Decimal(0))

    @property
    def codes(self) -> set[str]:
        return {item.code for item in self.variants}

    @property
    def lowest(self) -> Decimal | None:
        prices = [value for value in (amount(self.promo), amount(self.club)) if value]
        return min(prices, default=None)

    @property
    def margin(self) -> Decimal | None:
        """Quanto sobra de cada real vendido."""
        return (self.lowest - self.cost) / self.lowest if self.lowest and self.cost > 0 else None

    def fill(self, variants: Iterable[Variant]) -> None:
        self.variants = list(variants)
        if self.variants:
            self.unit = "KG" if all(item.by_weight for item in self.variants) else "UN"
            self.name = shared_name([item.name for item in self.variants])
        self.checked = False
        self.last_price = self.last_when = self.last_club = self.last_club_when = ""


@dataclass(frozen=True, slots=True)
class Issue:
    tone: str  # "danger", "warning" ou "info"
    text: str


@dataclass(slots=True)
class PromoList:
    campaign: str = "fds"
    start: str = ""
    end: str = ""
    title: str = ""  # só para "Outra"
    lines: list[Line] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid4().hex[:12])
    created: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    changed: str = ""
    saved: str = ""  # onde a planilha com preço foi salva
    draft: str = ""  # onde a planilha ainda sem preço foi salva
    stamp: str = ""  # como o arquivo ficou ao salvar: se alguém mexer nele fora daqui, o programa pergunta antes de trocar
    saved_mark: str = ""  # o ``sheet_mark`` do que está na planilha salva
    phone: str = ""  # o que chegou do celular e ninguém abriu ainda
    approved: str = ""  # quem aprovou pelo celular, e quando
    approved_mark: str = ""  # o ``mark`` do que foi aprovado

    @property
    def spec(self) -> Campaign:
        return CAMPAIGNS.get(self.campaign, CAMPAIGNS["outra"])

    @property
    def label(self) -> str:
        return self.title.strip() or self.spec.label if self.campaign == "outra" else self.spec.label

    @property
    def days(self) -> tuple[date, date] | None:
        try:
            first, last = date.fromisoformat(self.start), date.fromisoformat(self.end)
        except ValueError:
            return None
        return (first, last) if first <= last else None

    @property
    def mark(self) -> str:
        """Muda com qualquer produto, preço ou data: quem aprova, aprova o que viu."""
        text = json.dumps([self.campaign, self.start, self.end, [[line.id, sorted(line.codes), line.promo, line.club, line.limit, line.unit] for line in self.lines]], ensure_ascii=False)
        return sha256(text.encode()).hexdigest()[:16]

    @property
    def sheet_mark(self) -> str:
        """Muda com tudo o que o cliente vê na planilha: nome, códigos, preços, limite, parte e datas."""
        text = json.dumps([self.campaign, self.title, self.start, self.end, [[line.id, line.name, sorted(line.codes), line.unit, line.promo, line.club, line.limit, line.block, line.until, line.covered,
                                                                              str(line.retail)] for line in self.lines]], ensure_ascii=False)
        return sha256(text.encode()).hexdigest()[:16]

    @property
    def approval(self) -> str:
        """Quem aprovou, enquanto a lista for a mesma."""
        return self.approved if self.approved and self.approved_mark == self.mark else ""

    @property
    def average_margin(self) -> Decimal | None:
        found = [line.margin for line in self.lines if line.margin is not None]
        return sum(found) / len(found) if found else None

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, raw: dict) -> PromoList:
        def many(rows: object) -> list:
            return rows if isinstance(rows, list) else []
        made = cls(**fields_of(cls, raw))
        for row in many(raw.get("lines")):
            try:  # um produto estragado não leva a lista junto
                line = Line(**fields_of(Line, row))
                line.variants = [Variant(**fields_of(Variant, item)) for item in many(row.get("variants"))]
            except ValueError:
                continue
            for item in line.variants:
                item.retail, item.cost = (value if (to_decimal(value) is not None and _plain(value)) else "0" for value in (item.retail, item.cost))
            made.lines.append(line)
        return made


def _plain(text: str) -> bool:
    try:
        return Decimal(text).is_finite()
    except ArithmeticError:
        return False


def amount(text: object) -> Decimal | None:
    value = to_decimal(text) if str(text or "").strip() else None
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP) if value is not None and value > 0 else None


def shared_name(names: list[str]) -> str:
    """O nome do cartaz: o do produto, ou a parte que os sabores têm em comum."""
    clean = [re.sub(r"^V\s+", "", " ".join(name.upper().split())) for name in names]
    if len(clean) == 1:
        return clean[0]
    rest = [name.split() for name in clean[1:]]
    kept = [word for word in clean[0].split() if all(word in other for other in rest)]
    return " ".join([*kept, "SABORES"]) if kept else clean[0]


def span(first: date, last: date) -> str:
    if first == last:
        return f"{first:%d/%m/%Y}"
    return f"{first:%d} A {last:%d/%m/%Y}" if (first.month, first.year) == (last.month, last.year) else f"{first:%d/%m/%Y} A {last:%d/%m/%Y}"


# ---- Conferência -------------------------------------------------------------------
def check(line: Line) -> list[Issue]:
    if not line.ready:
        return [Issue("danger", "Escolha o produto.")]
    promo, club, found = amount(line.promo), amount(line.club), []
    for label, text, value in (("promoção", line.promo, promo), ("Clube", line.club, club)):
        if text.strip() and value is None:
            found.append(Issue("danger", f"Não entendi o preço de {label}: {text}."))
    if promo is None and club is None:
        return found or [Issue("danger", "Falta o preço.")]
    if promo and club and (club > promo or club == promo and not fold(line.name).startswith("CERVEJA")):  # nas cervejas da loja os dois são iguais
        found.append(Issue("danger", "O preço do Clube tem que ser menor que o da promoção."))
    low, cost, retail = line.lowest, line.cost, line.retail
    if cost > 0 and low < cost:
        found.append(Issue("danger", f"Abaixo do custo: custa {_money(cost)}, perde {_money(cost - low)} em cada um."))
    elif cost > 0 and (low - cost) / cost < LOW_MARGIN:
        found.append(Issue("warning", f"Margem baixa: sobra {_money(low - cost)} ({(low - cost) / cost * 100:.0f}% sobre o custo)."))
    elif cost <= 0 and not line.scan:
        found.append(Issue("info", "Sem custo no CISS: não dá para saber se sobra."))
    if retail > 0:
        first = promo or club
        if first >= retail:
            found.append(Issue("danger", f"Não é oferta: o preço de venda é {_money(retail)}."))
        elif low < retail * Decimal("0.4"):
            found.append(Issue("warning", f"Menos da metade da venda ({_money(retail)}). Confira a vírgula."))
    if promo and club and club < promo / 2:
        found.append(Issue("warning", "Clube menor que a metade da promoção. Confira se não faltou um número."))
    for label, now, before in (("sistema", promo, amount(line.last_price)), ("Clube", club, amount(line.last_club))):
        if now and before and now > before:
            found.append(Issue("info", f"Mais caro que a última promoção no {label} ({_money(before)})."))
    if len({item.retail for item in line.variants}) > 1:
        found.append(Issue("info", "Os sabores têm preços de venda diferentes."))
    if line.last_when and (day := _iso(line.last_when)) and date.today() - day < timedelta(days=21) and day <= date.today():
        found.append(Issue("info", f"Esteve em promoção há pouco ({day:%d/%m})."))
    return found


def problems(made: PromoList) -> list[str]:
    """O que impede de salvar."""
    found = []
    if made.days is None:
        found.append("Confira as datas: de quando até quando vale.")
    if not made.lines:
        found.append("A lista está vazia.")
    waiting = [line.text or line.name for line in made.lines if not line.ready]
    if waiting:
        found.append(f"Falta escolher o produto de: {', '.join(waiting[:6])}{'...' if len(waiting) > 6 else ''}.")
    seen: dict[str, Line] = {}
    for line in made.lines:
        for code in line.codes:
            if code in seen and seen[code] is not line:
                found.append(f"Produto repetido: {line.name}.")
                break
            seen[code] = line
    return list(dict.fromkeys(found))


def scan_line(offer) -> Line:
    """A linha de uma promoção da Scanntech. O código é o de barras que o site paga; custo e venda ficam em branco, como na planilha da loja."""
    line = Line(offer.title, scan=offer.id, scan_end=offer.end, block=SCAN, checked=True)
    line.variants = [Variant(code, code, offer.name) for code in offer.codes]
    line.name, line.limit = offer.name, offer.limit_text
    line.promo = reais(offer.price) if offer.price else ""
    return line


def scan_short(made: PromoList, line: Line) -> Issue | None:
    """A Scanntech para de pagar antes de a promoção da loja terminar."""
    end = _iso(line.scan_end) if line.scan else None
    if end is None or made.days is None or end >= made.days[1]:
        return None
    return Issue("danger", f"Na Scanntech vale só até {end:%d/%m}, antes do fim desta promoção ({made.days[1]:%d/%m}).")


def twins(made: PromoList, others: Iterable[PromoList]) -> list[tuple[Line, PromoList, Line]]:
    """Produtos que também estão em outra lista com datas coladas ou cruzadas."""
    if made.days is None:
        return []
    first, last = made.days
    found = []
    for other in others:
        if other.id == made.id or other.days is None or other.days[0] > last + timedelta(days=1) or other.days[1] < first - timedelta(days=1):
            continue
        for line in made.lines:
            for match in other.lines:
                if line.codes and line.codes == match.codes and not (line.scan or match.scan):  # cada promoção da Scanntech tem a data dela
                    found.append((line, other, match))
    return found


def same_price(line: Line, other: Line) -> bool:
    return line.lowest is not None and (amount(line.promo), amount(line.club)) == (amount(other.promo), amount(other.club))


def _iso(text: str) -> date | None:
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _money(value: Decimal) -> str:
    return f"R$ {reais(value)}"


# ---- Planilha --------------------------------------------------------------------------
def parts_of(campaign: str) -> list[tuple[str, str]]:
    """As partes da planilha, com o nome que aparece na tela; vazio quando a promoção tem uma parte só."""
    spec = CAMPAIGNS.get(campaign, CAMPAIGNS["outra"])
    return [(key, spec.label if key == "main" else PART_NAMES[key]) for key, _title in spec.titles] if len(spec.titles) > 1 else []


def part_tag(campaign: str, part: str) -> str:
    """Promoção e parte em duas letras, para caber no pedido de foto do celular (30 letras ao todo)."""
    keys = [key for key, _title in CAMPAIGNS[campaign].titles]
    return f"{list(CAMPAIGNS).index(campaign):x}{keys.index(part) if part in keys else 0:x}"


def read_tag(tag: str) -> tuple[str, str]:
    if not re.fullmatch(r"[0-9a-f]{2}", tag) or int(tag[0], 16) >= len(CAMPAIGNS):
        return "", ""
    campaign = list(CAMPAIGNS)[int(tag[0], 16)]
    parts = parts_of(campaign)
    return campaign, parts[int(tag[1], 16)][0] if int(tag[1], 16) < len(parts) else ""


def block_of(made: PromoList, line: Line) -> str:
    name, blocks = f"{fold(line.name)} ", {key for key, _title in made.spec.titles}
    if line.scan and SCAN in blocks:
        return SCAN
    if line.block in blocks and line.block != SCAN:
        return line.block
    if "cervejas" in blocks and "CERVEJA" in name:
        return "cervejas"
    if "limpeza" in blocks and name.startswith(CLEANING):
        return "limpeza"
    if "verduras" in blocks and not name.startswith(MEAT) and (name.startswith(GREENS) or any(item.name.upper().startswith("V ") for item in line.variants)):
        return "verduras"
    return made.spec.rest


def sections(made: PromoList) -> list[tuple[str, list[Line]]]:
    first, last = made.days or (date.today(), date.today())
    found = []
    for key, title in made.spec.titles:
        if made.campaign == "outra" and made.title.strip():
            title = f"{made.title.strip().upper()} SANJU"
        rows = [line for line in made.lines if line.ready and not line.covered and block_of(made, line) == key]
        by_end: dict[date, list[Line]] = {}
        for line in rows:
            by_end.setdefault(max(last, _iso(line.until) or last), []).append(line)
        found += [(f"{title} {span(first, end)}", group) for end, group in sorted(by_end.items())]
    return found


def file_name(made: PromoList) -> str:
    """Com as datas da lista: elas cabem dentro de qualquer enunciado da planilha, também no que vale por mais dias."""
    first, last = made.days or (date.today(), date.today())
    text = f"{first:%d-%m-%Y}" if first == last else f"{first:%d-%m-%Y} A {last:%d-%m-%Y}"
    return re.sub(r'[\\/:*?"<>|]+', " ", f"{made.label.upper()} SANJU {text}.xlsx")


def write_sheet(made: PromoList, path: str | Path, *, priced: bool = True) -> Path:
    from srstudio.posters.promo_sheet import write_sheet as write
    return write(made, path, priced=priced)


# ---- Guardar -------------------------------------------------------------------------------
class ListShelf:
    """As listas deste PC: a que está sendo feita e as anteriores."""

    MOST = 120

    def __init__(self, folder: str | Path) -> None:
        self.folder = Path(folder)

    def save(self, made: PromoList) -> None:
        made.changed = datetime.now().isoformat(timespec="seconds")
        path = self._file(made)
        self.folder.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(made.to_json(), ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)

    def all(self) -> list[PromoList]:
        found = []
        for path in self.folder.glob("*.json") if self.folder.is_dir() else ():
            try:
                made = PromoList.from_json(json.loads(path.read_text(encoding="utf-8")))
                made.id = path.stem
                found.append(made)
            except (OSError, ValueError, TypeError, AttributeError):
                continue
        found.sort(key=lambda item: item.changed or item.created, reverse=True)
        for old in found[self.MOST:]:
            self.remove(old)
        return found[:self.MOST]

    def remove(self, made: PromoList) -> None:
        self._file(made).unlink(missing_ok=True)

    def _file(self, made: PromoList) -> Path:
        if not re.fullmatch(r"[\w-]{1,60}", made.id):  # o número da lista também chega do celular: nunca sai desta pasta
            raise ValueError("Lista com número inválido.")
        return self.folder / f"{made.id}.json"


def repeat(old: PromoList) -> PromoList:
    """A promoção de novo: os mesmos produtos, sem preço e sem data. As da Scanntech são escolhidas outra vez, porque mudam no site."""
    made = PromoList(old.campaign, title=old.title)
    for line in (line for line in old.lines if not line.scan):
        fresh = Line(line.text or line.name)
        fresh.fill(line.variants)
        fresh.name, fresh.unit, fresh.limit, fresh.block = line.name, line.unit, line.limit, line.block
        made.lines.append(fresh)
    return made


__all__ = ["CAMPAIGNS", "PART_NAMES", "SCAN", "Issue", "Line", "ListShelf", "PromoList", "Variant", "amount", "block_of", "check", "file_name", "part_tag", "parts_of", "problems", "read_tag", "repeat", "same_price", "scan_line", "scan_short", "sections", "shared_name", "span", "twins",
           "write_sheet"]
