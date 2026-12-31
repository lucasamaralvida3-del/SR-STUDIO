"""Custo dos produtos, do relatório 208 do CISSPoder (Beta 1.26) ou direto do CISS (Beta 1.53, ``refresh``).

O custo é da loja: fica no banco deste computador e aparece só para quem pode mudar preços. Não entra no projeto
salvo, no encarte, no cartaz, no aplicativo nem no servidor.
"""
from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from pathlib import Path

from srstudio.core.models import Product, to_decimal
from srstudio.products.offers import is_wholesale, money

MARKER = "208-LISTAGEM DE PRECO VAREJO/ATACADO COM CUSTO"
# Código | Descrição | Situação | Custo de reposição | Preço de varejo | Preço de atacado. ",89" é zero reais.
_ROW = re.compile(r"^\s*(\d+)\s+(.+?)\s*(Ativo|Inativo)\s+([\d.]*,\d{2})\s+([\d.]*,\d{2})\s+([\d.]*,\d{2})\s*$", re.IGNORECASE)
_SECTION = re.compile(r"Seção:\s*\d+\s+(.*?)\s*Grupo:\s*\d+\s+(.*?)\s*Subgrupo:", re.IGNORECASE)
_WHEN = re.compile(r"\b(\d{2}/\d{2}/\d{4})\s+(\d{2}:\d{2}:\d{2})\b")


REPORT, GREENS, OFFERS = "208", "verduras", "ofertas"  # de onde veio cada atualização


@dataclass(frozen=True, slots=True)
class Cost:
    code: str
    name: str
    cost: Decimal
    retail: Decimal
    wholesale: Decimal
    active: bool = True
    section: str = ""  # "HORTIFRUTI / FRUTAS", quando o relatório traz a seção


@dataclass(frozen=True, slots=True)
class Shelf:
    """O preço de prateleira, sem o custo: é o que a aba Verduras enxerga."""

    code: str
    name: str
    retail: Decimal
    before: Decimal | None  # o preço que tinha antes da última mudança, quando ela veio no relatório mais novo
    report_at: str
    section: str = ""


@dataclass(slots=True)
class CostReport:
    rows: list[Cost] = field(default_factory=list)
    made_at: str = ""


@dataclass(frozen=True, slots=True)
class Loss:
    name: str
    price: Decimal
    cost: Decimal


def _fold(text: str) -> str:
    from srstudio.diagnostics.day_panel import fold
    return " ".join(fold(text).split())


def parse_pages(pages: Iterable[str]) -> CostReport:
    report, found, marked, section = CostReport(), {}, False, ""
    for text in pages:
        marked = marked or MARKER.replace(" ", "") in _fold(text).replace(" ", "")
        if not report.made_at and (when := _WHEN.search(text)):
            report.made_at = datetime.strptime(" ".join(when.groups()), "%d/%m/%Y %H:%M:%S").isoformat(timespec="seconds")
        for line in text.splitlines():
            if head := _SECTION.search(line):
                section = " / ".join(" ".join(part.split()) for part in head.groups())
            elif row := _ROW.match(line):
                code, name, state, *values = row.groups()
                code = code.lstrip("0") or "0"
                cost, retail, wholesale = (to_decimal("0" + value if value.startswith(",") else value) or Decimal(0) for value in values)
                found[code] = Cost(code, " ".join(name.split()), cost, retail, wholesale, state.casefold() == "ativo", section)
    if not marked:
        raise ValueError("Este PDF não é o relatório 208 (Listagem de Preço Varejo/Atacado com Custo) do CISSPoder.")
    if not found:
        raise ValueError("Não reconheci nenhum produto neste relatório 208. Exporte de novo em PDF, sem mudar as colunas.")
    report.rows = list(found.values())
    return report


def read_report(path: str | Path) -> CostReport:
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
    try:
        return parse_pages(page.extract_text() or "" for page in PdfReader(str(path)).pages)
    except (PyPdfError, OSError) as exc:
        raise ValueError("Não consegui abrir este PDF.") from exc


class CostBook:
    """Os custos no mesmo banco dos produtos (``products.sqlite3``)."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        with closing(self._connect()) as con, con:
            con.executescript("""
                CREATE TABLE IF NOT EXISTS costs(
                    code TEXT PRIMARY KEY, name TEXT NOT NULL, cost TEXT NOT NULL, retail TEXT NOT NULL, wholesale TEXT NOT NULL,
                    active INTEGER NOT NULL, report_at TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS cost_history(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL, cost TEXT NOT NULL, retail TEXT NOT NULL, wholesale TEXT NOT NULL,
                    report_at TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS ix_cost_history ON cost_history(code, id DESC);
                CREATE TABLE IF NOT EXISTS cost_updates(source TEXT PRIMARY KEY, made TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS cost_links(code TEXT NOT NULL, name TEXT NOT NULL, target TEXT NOT NULL, PRIMARY KEY(code, name));
                """)
            if "section" not in {row["name"] for row in con.execute("PRAGMA table_info(costs)")}:  # Beta 1.50
                con.execute("ALTER TABLE costs ADD COLUMN section TEXT NOT NULL DEFAULT ''")
            if "checked_at" not in {row["name"] for row in con.execute("PRAGMA table_info(costs)")}:  # Beta 1.53: última consulta ao CISS
                con.execute("ALTER TABLE costs ADD COLUMN checked_at TEXT NOT NULL DEFAULT ''")
            if con.execute("SELECT 1 FROM cost_updates").fetchone() is None:  # Beta 1.53: banco que só conhecia o PDF
                con.execute("INSERT INTO cost_updates SELECT ?, MAX(report_at) FROM costs HAVING COUNT(*) > 0", (REPORT,))
        self._known: dict[str, Cost] | None = None
        self._names: dict[str, str] = {}
        self._links: dict[tuple[str, str], str] = {}
        self._turn = 0  # sobe a cada gravação deste programa
        self._shelf: tuple[tuple, list[Shelf]] = ((), [])

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.path, timeout=20)
        con.row_factory = sqlite3.Row
        return con

    def _load(self) -> dict[str, Cost]:
        if self._known is None:
            with closing(self._connect()) as con:
                rows = con.execute("SELECT * FROM costs").fetchall()
                links = con.execute("SELECT code, name, target FROM cost_links").fetchall()
            self._links = {(row["code"], row["name"]): row["target"] for row in links}
            self._known = {row["code"]: Cost(row["code"], row["name"], Decimal(row["cost"]), Decimal(row["retail"]), Decimal(row["wholesale"]), bool(row["active"]), row["section"]) for row in rows}
            names: dict[str, list[str]] = {}
            for item in self._known.values():
                names.setdefault(_fold(item.name), []).append(item.code)
            self._names = {name: codes[0] for name, codes in names.items() if len(codes) == 1}  # nome repetido não diz qual é
        return self._known

    def __len__(self) -> int:
        return len(self._load())

    def names(self) -> list[tuple[str, str]]:
        """(código, nome) de todos os produtos ativos que este PC já viu."""
        return [(item.code, item.name) for item in self._load().values() if item.active]

    def updated_at(self, *sources: str) -> str:
        """A data mais nova entre estas origens (``REPORT``, ``GREENS``, ``OFFERS``); vazio quando nunca houve."""
        with closing(self._connect()) as con:
            return max((row["made"] for row in con.execute("SELECT source, made FROM cost_updates") if row["source"] in sources), default="")

    @property
    def report_at(self) -> str:
        """Quando saiu o último relatório 208 importado."""
        return self.updated_at(REPORT)

    @staticmethod
    def _stamp(con: sqlite3.Connection, source: str, made: str) -> None:
        con.execute("INSERT INTO cost_updates VALUES(?,?) ON CONFLICT(source) DO UPDATE SET made=excluded.made", (source, made))

    def apply(self, report: CostReport) -> tuple[int, int]:
        """Guarda o relatório. Devolve (novos, com custo ou preço diferente). Relatório mais velho que o guardado é recusado."""
        known, made = self._load(), report.made_at or datetime.now().isoformat(timespec="seconds")
        last = self.report_at
        if last and made < last:
            raise ValueError(f"Este relatório é de {datetime.fromisoformat(made):%d/%m/%Y}, mais antigo que o já importado "
                             f"({datetime.fromisoformat(last):%d/%m/%Y}).")
        new = changed = 0
        with closing(self._connect()) as con, con:
            self._stamp(con, REPORT, made)
            newer = {row["code"] for row in con.execute("SELECT code FROM costs WHERE checked_at > ?", (made,))}
            for row in report.rows:
                if row.code in newer:  # o CISS já foi consultado depois deste PDF: fica só o que a consulta não traz
                    con.execute("UPDATE costs SET wholesale=?, section=? WHERE code=?", (str(row.wholesale), row.section, row.code))
                    continue
                values = (str(row.cost), str(row.retail), str(row.wholesale))
                old = known.get(row.code)
                if old is None:
                    new += 1
                elif (old.cost, old.retail, old.wholesale) != (row.cost, row.retail, row.wholesale):
                    changed += 1
                if old is None or (old.cost, old.retail, old.wholesale) != (row.cost, row.retail, row.wholesale):
                    con.execute("INSERT INTO cost_history(code, cost, retail, wholesale, report_at) VALUES(?,?,?,?,?)", (row.code, *values, made))
                con.execute("""INSERT INTO costs(code, name, cost, retail, wholesale, active, report_at, section) VALUES(?,?,?,?,?,?,?,?)
                    ON CONFLICT(code) DO UPDATE SET name=excluded.name, cost=excluded.cost, retail=excluded.retail, wholesale=excluded.wholesale,
                    active=excluded.active, report_at=excluded.report_at, section=excluded.section""", (row.code, row.name, *values, int(row.active), made, row.section))
        self._known, self._turn = None, self._turn + 1
        return new, changed

    def refresh(self, items: Iterable, source: str, links: Iterable[tuple[str, str, str]] = (), *, made: str = "") -> tuple[int, int]:
        """Guarda o que veio do CISS agora (``ciss.Item``): só estes produtos. Devolve (novos, com preço de varejo diferente).

        Uma mudança de preço continua "nova" nas próximas consultas, até virar cartaz: por isso a data da linha só anda quando o preço muda.
        ``links`` traz (código da planilha, nome ou vazio, código interno).
        """
        known, made = self._load(), made or datetime.now().isoformat(timespec="milliseconds")
        new = changed = 0
        with closing(self._connect()) as con, con:
            once = {row["code"] for row in con.execute("SELECT code FROM cost_history GROUP BY code HAVING COUNT(*) = 1")}
            for item in items:
                old = known.get(item.code)
                moved = old is None or old.retail != item.retail
                new, changed = new + (old is None), changed + (old is not None and moved)
                wholesale, section = (str(old.wholesale), old.section) if old else ("0", "")
                if moved:
                    con.execute("INSERT INTO cost_history(code, cost, retail, wholesale, report_at) VALUES(?,?,?,?,?)",
                                (item.code, str(item.cost), str(item.retail), wholesale, made))
                con.execute("""INSERT INTO costs(code, name, cost, retail, wholesale, active, report_at, section, checked_at) VALUES(?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(code) DO UPDATE SET name=excluded.name, cost=excluded.cost, retail=excluded.retail, active=excluded.active, checked_at=excluded.checked_at""",
                            (item.code, item.name, str(item.cost), str(item.retail), wholesale, int(item.active), made, section, made))
                if moved or item.code in once:  # quem só apareceu uma vez deixa de ser novidade
                    con.execute("UPDATE costs SET report_at=? WHERE code=?", (made, item.code))
            con.executemany("INSERT INTO cost_links VALUES(?,?,?) ON CONFLICT(code, name) DO UPDATE SET target=excluded.target",
                            [(code, _fold(name), target) for code, name, target in links])
            self._stamp(con, source, made)
        self._known, self._turn = None, self._turn + 1
        return new, changed

    def version(self) -> tuple:
        """Muda sempre que algum preço é gravado. Só a data não basta: um PDF feito antes da última consulta não muda a data mais nova."""
        with closing(self._connect()) as con:
            return (self._turn, *sorted(tuple(row) for row in con.execute("SELECT source, made FROM cost_updates")))

    def shelf(self) -> list[Shelf]:
        """Produtos ativos com preço de varejo. ``before`` é igual ao preço quando ele não mudou no último relatório."""
        version = self.version()
        if version != self._shelf[0]:  # são milhares de produtos: só lê de novo quando algum preço foi gravado
            self._shelf = version, self._read_shelf()
        return self._shelf[1]

    def _read_shelf(self) -> list[Shelf]:
        with closing(self._connect()) as con:
            rows = con.execute("SELECT code, name, retail, report_at, section FROM costs WHERE active=1").fetchall()
            history: dict[str, list[tuple[str, str]]] = {}
            for row in con.execute("SELECT code, retail, report_at FROM cost_history ORDER BY id DESC"):
                if len(last := history.setdefault(row["code"], [])) < 2:
                    last.append((row["retail"], row["report_at"]))
        found = []
        for row in rows:
            retail = Decimal(row["retail"])
            if retail <= 0:
                continue
            last = history.get(row["code"], [])
            fresh = bool(last) and last[0][1] == row["report_at"]  # mudou, ou apareceu, neste relatório
            before = retail if not fresh else Decimal(last[1][0]) if len(last) > 1 else None
            found.append(Shelf(row["code"], row["name"], retail, before, row["report_at"], row["section"]))
        return found

    def of(self, product: Product) -> Cost | None:
        """Pelo código do CISS, ou pelo de barras que uma consulta já ligou; sem código, pelo nome igual, quando só um produto tem esse nome."""
        known, code = self._load(), product.code.strip().lstrip("0") or "-"
        found = known.get(self._links.get((code, "")) or self._links.get((code, _fold(product.name))) or code)
        if found is None and not product.code.strip():
            found = known.get(self._names.get(_fold(product.name), ""))
        return found if found is not None and found.cost > 0 else None

    def line(self, product: Product) -> str:
        """Uma linha para a consulta: custo, preço de sempre e quanto sobra na oferta."""
        found = self.of(product)
        if found is None:
            return ""
        parts = [f"Custo {money(found.cost)}"] + ([f"varejo {money(found.retail)}"] if found.retail > 0 else [])
        price = _sold(product)
        if price:
            share = (price - found.cost) / price * 100
            parts.append(f"nesta oferta {'sobra' if share >= 0 else 'falta'} {money(abs(price - found.cost))} ({share:.0f}%)")
        return " · ".join(parts)

    def losses(self, products: Iterable[Product]) -> list[Loss]:
        """Ofertas vendidas abaixo do custo, da maior perda para a menor."""
        found = []
        for product in products:
            price, cost = _sold(product), self.of(product)
            if price and cost is not None and price < cost.cost:
                found.append(Loss(product.name, price, cost.cost))
        return sorted(found, key=lambda loss: loss.price - loss.cost)


def _sold(product: Product) -> Decimal | None:
    """O menor preço que o cliente paga."""
    if is_wholesale(product):
        return product.wholesale_price or None
    prices = [price for price in (product.price, product.app_price) if price is not None and price > 0]
    return min(prices, default=None)


__all__ = ["GREENS", "OFFERS", "REPORT", "Cost", "CostBook", "CostReport", "Loss", "parse_pages", "read_report"]
