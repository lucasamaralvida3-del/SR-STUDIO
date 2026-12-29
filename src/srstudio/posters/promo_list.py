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
from srstudio.products.greens import fold

LOW_MARGIN = Decimal("0.10")  # sobre o custo, como no Montador da versão 4
CLEANING = ("DETERGENTE", "AMACIANTE", "DESINFETANTE", "AGUA SANITARIA", "SABAO", "LIMPADOR", "ESPONJA", "RODO", "VASSOURA", "SAPONACEO", "SACO LIXO", "CERA ", "LAVA ROUPA", "ALVEJANTE", "MULTIUSO")
MEAT = ("ACEM", "ALMONDEGA", "BACON", "BIFE", "CARNE ", "COSTELA", "COXA ", "COXAO", "LINGUICA", "LOMBO", "MOCOTO", "MUSCULO", "PANCETA", "PERNIL", "PICANHA", "SALSICHA", "FRANGO", "FILE", "ALCATRA",
        "FRALDINHA", "MAMINHA", "PATINHO", "CONTRA", "SUINO", "BOVINO")
GREENS = ("BANANA", "ABACAXI", "ABACATE", "ALFACE", "ALHO ", "BATATA ", "BETERRABA", "CENOURA", "CEBOLA", "CHUCHU", "LARANJA", "LIMAO", "MACA ", "MAMAO", "MANGA", "MELANCIA", "MORANGO", "PERA ", "REPOLHO",
          "TOMATE", "UVA ", "VAGEM", "BROCOLIS", "PEPINO", "PIMENTAO", "ABOBORA", "MANDIOCA", "QUIABO", "JILO")
DRINKS = ("CERVEJA", "REFRIGERANTE", "SUCO", "AGUA ", "VINHO", "ENERGETICO", "VODKA", "WHISKY", "CACHACA", "GIN ", "ESPUMANTE", "CAMPARI", "COCA", "GUARANA")


@dataclass(frozen=True, slots=True)
class Campaign:
    id: str
    label: str
    titles: tuple[tuple[str, str], ...]  # (bloco, enunciado); o primeiro recebe o que não é dos outros
    headers: tuple[str, ...]


CAMPAIGNS = {item.id: item for item in (
    Campaign("segunda", "Segunda da Limpeza", (("economia", "OFERTAS DA ECONOMIA SANJU"), ("limpeza", "OFERTAS DA LIMPEZA SANJU"), ("cervejas", "OFERTA CERVEJAS SANJU")),
             ("EAN", "ENTRADA", "PRODUTO", "CUSTO", "VENDA", "PROMOÇÃO", "CLUBE", "KD/BZ/SD", "LIMITE")),
    Campaign("terca", "Terça Verde", (("main", "OFERTA TERÇA VERDE SANJU"),), ("EAN", "ENTRADA", "PRODUTO", "CUSTO", "VENDA", "PROMOÇÃO", "CLUBE", "KD", "DIA", "BZ", "LIMITE")),
    Campaign("quarta", "Quarta Café com Pão", (("main", "QUARTA CAFÉ COM PÃO SANJU"),), ("CÓDIGO", "ENTRADA", "PRODUTO", "CUSTO", "VENDA", "PROMOÇÃO", "CLUBE", "LIMITE")),
    Campaign("quinta", "Quinta Filé", (("main", "QUINTA FILÉ SANJU"), ("cervejas", "OFERTA CERVEJAS SANJU")),
             ("CÓDIGO", "ENTRADA", "PRODUTO", "PROMOÇÃO", "CLUBE", "VENDA", "CUSTO", "BZ", "KD", "PAI", "DIA", "LIMITE")),
    Campaign("fds", "Fim de Semana", (("main", "FIM DE SEMANA SANJU"), ("bebidas", "OFERTA BEBIDAS SANJU")), ("CÓDIGO", "ENTRADA", "PRODUTOS", "CUSTO", "VENDA", "PROMOÇÃO", "CLUBE", "KD/SD/BZ", "LIMITE")),
    Campaign("carnes", "Carnes e Verduras", (("carnes", "OFERTAS DAS CARNES SANJU"), ("verduras", "OFERTAS DAS VERDURAS SANJU")),
             ("EAN", "ENTRADA", "PRODUTO", "CUSTO", "VENDA", "PROMOÇÃO", "CLUBE", "KD", "DIA", "BZ/PV", "LIMITE")),
    Campaign("clube", "Ofertas do Clube", (("main", "OFERTAS EXCLUSIVAS CLUBE SANJU"),), ("CÓDIGO", "ENTRADA", "PRODUTO", "CUSTO", "VENDA", "CLUBE", "LIMITE")),
    Campaign("outra", "Outra", (("main", "OFERTAS ESPECIAIS SANJU"),), ("CÓDIGO", "ENTRADA", "PRODUTO", "CUSTO", "VENDA", "PROMOÇÃO", "CLUBE", "LIMITE")),
)}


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
    printed: str = ""
    saved: str = ""  # onde a planilha foi salva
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
        def only(kind, data: dict) -> dict:
            return {key: value for key, value in data.items() if key in kind.__dataclass_fields__}
        made = cls(**only(cls, {key: value for key, value in raw.items() if key != "lines"}))
        for row in raw.get("lines") or []:
            line = Line(**only(Line, {key: value for key, value in row.items() if key != "variants"}))
            line.variants = [Variant(**only(Variant, item)) for item in row.get("variants") or []]
            made.lines.append(line)
        return made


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
    if promo and club and club >= promo:
        found.append(Issue("danger", "O preço do Clube tem que ser menor que o da promoção."))
    low, cost, retail = line.lowest, line.cost, line.retail
    if cost > 0 and low < cost:
        found.append(Issue("danger", f"Abaixo do custo: custa {_money(cost)}, perde {_money(cost - low)} em cada um."))
    elif cost > 0 and (low - cost) / cost < LOW_MARGIN:
        found.append(Issue("warning", f"Margem baixa: sobra {_money(low - cost)} ({(low - cost) / cost * 100:.0f}% sobre o custo)."))
    elif cost <= 0:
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
                if line.codes and line.codes == match.codes:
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
def block_of(made: PromoList, line: Line) -> str:
    name, blocks = f"{fold(line.name)} ", {key for key, _title in made.spec.titles}
    if "cervejas" in blocks and "CERVEJA" in name:
        return "cervejas"
    if "limpeza" in blocks and name.startswith(CLEANING):
        return "limpeza"
    if "bebidas" in blocks and name.startswith(DRINKS):
        return "bebidas"
    if "verduras" in blocks and not name.startswith(MEAT) and (name.startswith(GREENS) or any(item.name.upper().startswith("V ") for item in line.variants)):
        return "verduras"
    return made.spec.titles[0][0]


def _sections(made: PromoList) -> list[tuple[str, list[Line]]]:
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


def _value(header: str, line: Line):
    first = line.variants[0]
    code = first.ean or first.code
    return {"EAN": int(code), "CÓDIGO": int(code), "ENTRADA": line.unit, "PRODUTO": line.name, "PRODUTOS": line.name, "CUSTO": line.cost or None, "VENDA": line.retail or None,
            "PROMOÇÃO": amount(line.promo), "CLUBE": amount(line.club), "LIMITE": line.limit.strip() or None,
            "ÚLT. SISTEMA": amount(line.last_price), "ÚLT. CLUBE": amount(line.last_club)}.get(header)


def write_sheet(made: PromoList, path: str | Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    if stop := problems(made):
        raise ValueError(stop[0])
    path = Path(path)
    book = Workbook()
    page = book.active
    page.title = "PROMOÇÃO"
    headers = [*made.spec.headers, "ÚLT. SISTEMA", "ÚLT. CLUBE"]
    if made.campaign == "clube" and any(line.promo.strip() for line in made.lines):
        headers.insert(headers.index("CLUBE"), "PROMOÇÃO")
    thin = Side(style="thin", color="9AA7C2")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    row = 1
    for title, lines in _sections(made):
        if not lines:
            continue
        page.merge_cells(start_row=row, start_column=1, end_row=row, end_column=len(headers))
        cell = page.cell(row, 1, title)
        cell.font, cell.fill, cell.alignment = Font(bold=True, size=16, color="FFFFFF"), PatternFill("solid", fgColor="1F3FBF"), Alignment(horizontal="center", vertical="center")
        page.row_dimensions[row].height = 28
        for column, header in enumerate(headers, 1):
            cell = page.cell(row + 1, column, header)
            cell.font, cell.fill, cell.border, cell.alignment = Font(bold=True), PatternFill("solid", fgColor="FFE066"), border, Alignment(horizontal="center")
        row += 2
        for line in lines:
            for column, header in enumerate(headers, 1):
                cell = page.cell(row, column, _value(header, line))
                cell.border = border
                if header in ("EAN", "CÓDIGO"):
                    cell.number_format = "0"
                elif header in ("CUSTO", "VENDA", "PROMOÇÃO", "CLUBE", "ÚLT. SISTEMA", "ÚLT. CLUBE"):
                    cell.number_format = "#,##0.00"
                if header in ("PROMOÇÃO", "CLUBE"):
                    cell.font = Font(bold=True, size=12, color="C00000" if header == "PROMOÇÃO" else "1F3FBF")
            row += 1
        row += 1
    for column, header in enumerate(headers, 1):
        page.column_dimensions[get_column_letter(column)].width = {"PRODUTO": 48, "PRODUTOS": 48, "EAN": 17, "CÓDIGO": 17}.get(header, 11)
    page.page_setup.orientation, page.page_setup.fitToWidth, page.page_setup.fitToHeight = "landscape", 1, 0
    page.sheet_properties.pageSetUpPr.fitToPage = True
    # Todos os códigos de cada cartaz, para cadastrar no CISS e no Clube. Os títulos são outros para esta aba não virar cartaz.
    codes = book.create_sheet("CÓDIGOS")
    for column, (header, width) in enumerate((("CÓD. BARRAS", 17), ("CÓD. CISS", 11), ("DESCRIÇÃO NO CISS", 46), ("NO SISTEMA", 12), ("NO CLUBE APP", 13), ("CARTAZ", 46)), 1):
        codes.cell(1, column, header).font = Font(bold=True)
        codes.column_dimensions[get_column_letter(column)].width = width
    row = 2
    for line in made.lines:
        for item in line.variants:
            note = f"{line.name} (cartaz já sai na outra lista)" if line.covered else line.name
            for column, value in enumerate((int(item.ean) if item.ean else None, int(item.code), item.name, amount(line.promo), amount(line.club), note), 1):
                cell = codes.cell(row, column, value)
                cell.number_format = "0" if column < 3 else "#,##0.00" if column in (4, 5) else "General"
            row += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
    return path


# ---- Guardar -------------------------------------------------------------------------------
class ListShelf:
    """As listas deste PC: a que está sendo feita e as anteriores."""

    MOST = 120

    def __init__(self, folder: str | Path) -> None:
        self.folder = Path(folder)

    def save(self, made: PromoList) -> None:
        made.changed = datetime.now().isoformat(timespec="seconds")
        self.folder.mkdir(parents=True, exist_ok=True)
        path = self.folder / f"{made.id}.json"
        temporary = path.with_suffix(".tmp")
        temporary.write_text(json.dumps(made.to_json(), ensure_ascii=False), encoding="utf-8")
        temporary.replace(path)

    def all(self) -> list[PromoList]:
        found = []
        for path in self.folder.glob("*.json") if self.folder.is_dir() else ():
            try:
                found.append(PromoList.from_json(json.loads(path.read_text(encoding="utf-8"))))
            except (OSError, ValueError, TypeError, AttributeError):
                continue
        found.sort(key=lambda item: item.changed or item.created, reverse=True)
        for old in found[self.MOST:]:
            self.remove(old)
        return found[:self.MOST]

    def remove(self, made: PromoList) -> None:
        (self.folder / f"{made.id}.json").unlink(missing_ok=True)


def repeat(old: PromoList) -> PromoList:
    """A promoção de novo: os mesmos produtos, sem preço e sem data."""
    made = PromoList(old.campaign, title=old.title)
    for line in old.lines:
        fresh = Line(line.text or line.name)
        fresh.fill(line.variants)
        fresh.name, fresh.unit, fresh.limit = line.name, line.unit, line.limit
        made.lines.append(fresh)
    return made


__all__ = ["CAMPAIGNS", "Issue", "Line", "ListShelf", "PromoList", "Variant", "amount", "block_of", "check", "file_name", "problems", "repeat", "same_price", "shared_name", "span", "twins",
           "write_sheet"]
