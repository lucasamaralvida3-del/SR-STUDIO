from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import UUID

from srstudio.access import fit_text
from srstudio.core.models import Product
from srstudio.posters import PosterKind

if TYPE_CHECKING:
    from srstudio.mobile.catalog import PosterCatalog

MAX_COPIES = 100
REQUEST_TABLES = ("requests", "catalog_requests")
DONE = ("sent", "rejected")
CLEARED_NOTE = "Retirado da fila no computador."


class InvalidRequest(ValueError):
    pass


def _text(data: dict, field: str, label: str, size: int, *, required: bool = False) -> str:
    value = data.get(field, "")
    if not isinstance(value, str):
        raise InvalidRequest(f"Confira o campo {label}.")
    value = value.strip()
    if len(value) > size or (required and not value) or not all(c.isprintable() for c in value):
        raise InvalidRequest(f"Confira o campo {label} (até {size} caracteres).")
    return value


def _price(data: dict, field: str, label: str, *, required: bool = True) -> str:
    value = _text(data, field, label, 10, required=required)
    if not value:
        return ""
    if not re.fullmatch(r"[0-9]{1,6}([.,][0-9]{1,2})?", value):
        raise InvalidRequest(f"Informe {label} com até duas casas decimais.")
    whole, _, cents = value.replace(",", ".").partition(".")
    if not int(whole) and not int(cents or "0"):
        raise InvalidRequest(f"Informe {label} maior que zero.")
    return f"{int(whole)}.{cents.ljust(2, '0')}"


def _request_id(data: dict) -> str:
    try:
        return str(UUID(_text(data, "id", "identificador", 36, required=True)))
    except ValueError as exc:
        raise InvalidRequest("Identificador da solicitação inválido.") from exc


@dataclass(frozen=True)
class CatalogSelection:
    id: str
    requester: str
    items: dict[str, int]

    @classmethod
    def parse(cls, data: dict) -> CatalogSelection:
        requested = data.get("items")
        if not isinstance(requested, list) or not requested:
            raise InvalidRequest("Selecione pelo menos um produto.")
        items = {}
        for item in requested:
            if not isinstance(item, dict):
                raise InvalidRequest("Seleção de cartaz inválida.")
            key = item.get("id")
            copies = item.get("copies")
            if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{24}", key) or key in items:
                raise InvalidRequest("Seleção de cartaz inválida ou repetida.")
            if type(copies) is not int or not 1 <= copies <= MAX_COPIES:
                raise InvalidRequest(f"Informe uma quantidade de 1 a {MAX_COPIES} cartazes por produto.")
            items[key] = copies
        return cls(_request_id(data), _text(data, "requester", "solicitante", 60, required=True), items)


@dataclass(frozen=True)
class PosterRequest:
    id: str
    form: dict[str, Any]

    @classmethod
    def parse(cls, data: object) -> PosterRequest:
        if not isinstance(data, dict):
            raise InvalidRequest("Envie uma solicitação de cartaz.")
        request_id = _request_id(data)
        kind = _text(data, "kind", "tipo de cartaz", 12, required=True)
        if kind not in ("promotion", "club", "wholesale"):
            raise InvalidRequest("Escolha o tipo de cartaz.")
        unit = _text(data, "unit", "unidade", 2, required=True)
        if unit not in ("UN", "KG"):
            raise InvalidRequest("Escolha UN ou KG.")
        form = {
            "kind": kind,
            "unit": unit,
            "name": _text(data, "name", "produto", 120, required=True),
            "code": _text(data, "code", "código do produto", 30),
            "requester": _text(data, "requester", "solicitante", 60, required=True),
            "price": _price(data, "price", "o preço principal"),
        }
        if kind == "wholesale":
            form["secondary_price"] = _price(data, "secondary_price", "o preço de atacado")
            quantity = _text(data, "quantity", "quantidade mínima", 6, required=True)
            pattern = r"[0-9]{1,3}([.,][0-9]{1,2})?" if unit == "KG" else r"[0-9]{1,6}"
            if not re.fullmatch(pattern, quantity) or not float(quantity.replace(",", ".")):
                raise InvalidRequest("Informe uma quantidade mínima válida para a unidade escolhida.")
            form["quantity"] = quantity.replace(".", ",")
        else:
            if kind == "promotion":
                form["secondary_price"] = _price(data, "secondary_price", "o preço Clube", required=False)
            form["campaign"] = _text(data, "campaign", "campanha", 60)
            form["validity"] = _text(data, "validity", "validade", 60)
            form["limit"] = _text(data, "limit", "limite por CPF", 30)
        return cls(request_id, form)

    @property
    def kind(self) -> PosterKind:
        return PosterKind.WHOLESALE if self.form["kind"] == "wholesale" else PosterKind.PROMOTION

    def product(self) -> Product:
        form = self.form
        common = dict(id=self.id, original_name=form["name"], code=form["code"], unit=form["unit"], source="android")
        if self.kind == PosterKind.WHOLESALE:
            return Product(**common, retail_price=form["price"], wholesale_price=form["secondary_price"],
                           quantity=form["quantity"])
        return Product(
            **common, price=form["price"], app_price=form.get("secondary_price"),
            campaign=form["campaign"], validity=form["validity"], cpf_limit=form["limit"],
            metadata={"promotion_type": 3} if form["kind"] == "club" else {},
        )

    def products_with_copies(self) -> list[tuple[Product, int]]:
        if "items" in self.form:
            return [(Product.from_dict(item["product"]), item["copies"]) for item in self.form["items"]]
        return [(self.product(), 1)]


class RequestStore:
    def __init__(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        with closing(self._connect()) as db, db:
            # Older desktop builds only understand the single-poster rows.
            for table in REQUEST_TABLES:
                db.execute(f"""CREATE TABLE IF NOT EXISTS {table} (
                    id TEXT PRIMARY KEY,
                    form TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    note TEXT NOT NULL DEFAULT ''
                )""")
            # Os pedidos limpos só saem da tela: apagar a linha faria o mesmo pedido entrar de novo se o
            # celular ou o servidor o mandasse outra vez, e o celular perderia a resposta dele.
            db.execute("CREATE TABLE IF NOT EXISTS cleared_requests (id TEXT PRIMARY KEY, cleared_at TEXT NOT NULL)")

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=3)
        db.row_factory = sqlite3.Row
        return db

    def submit(self, request: PosterRequest) -> tuple[str, bool]:
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM catalog_requests WHERE id = ?", (request.id,)).fetchone():
                raise InvalidRequest("O protocolo já existe com dados diferentes.")
            return self._submit(db, request, "requests")

    def submit_catalog(self, selection: CatalogSelection, catalog: PosterCatalog, *, today=None) -> tuple[str, bool]:
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT status, form FROM catalog_requests WHERE id = ?", (selection.id,)).fetchone()
            if row:
                saved = json.loads(row["form"])
                if saved.get("selection") != selection.items or saved.get("requester") != selection.requester:
                    raise InvalidRequest("O protocolo já existe com dados diferentes.")
                return row["status"], False
            if db.execute("SELECT 1 FROM requests WHERE id = ?", (selection.id,)).fetchone():
                raise InvalidRequest("O protocolo já existe com dados diferentes.")
            matches = catalog.resolve(tuple(selection.items), today)
            if not matches:
                raise InvalidRequest("A lista mudou ou a promoção encerrou. Volte à lista e atualize a seleção.")
            first = matches[0]
            form = {
                "kind": first.kind.value,
                "name": first.title or f"Atacado · {len(matches)} produto(s)",
                "requester": selection.requester,
                "selection": selection.items,
                "items": [
                    {"copies": copies, "product": match.product.to_dict()}
                    for match, copies in zip(matches, selection.items.values(), strict=True)
                ],
            }
            return self._submit(db, PosterRequest(selection.id, form), "catalog_requests")

    @staticmethod
    def _submit(db: sqlite3.Connection, request: PosterRequest, table: str, *, created_at=None) -> tuple[str, bool]:
        form = json.dumps(request.form, ensure_ascii=False, sort_keys=True)
        now = created_at or datetime.now().astimezone().isoformat(timespec="seconds")
        result = db.execute(
            f"INSERT INTO {table} (id, form, created_at) VALUES (?, ?, ?) ON CONFLICT(id) DO NOTHING",
            (request.id, form, now),
        )
        row = db.execute(f"SELECT status, form FROM {table} WHERE id = ?", (request.id,)).fetchone()
        if row["form"] != form:
            raise InvalidRequest("O protocolo já existe com dados diferentes.")
        return row["status"], bool(result.rowcount)

    def receive_synced(self, raw: dict) -> str:
        request_id = _request_id(raw)
        try:
            form = raw["form"]
            created = datetime.fromisoformat(raw["created_at"])
        except (KeyError, TypeError, ValueError) as exc:
            raise InvalidRequest("Dados da solicitação sincronizada inválidos.") from exc
        if not isinstance(form, dict):
            raise InvalidRequest("Dados da solicitação sincronizada inválidos.")
        if created.tzinfo is None:
            raise InvalidRequest("Horário de solicitação inválido.")
        if "items" in form:
            request = PosterRequest(request_id, form)
            try:
                products = request.products_with_copies()
            except (KeyError, TypeError, ValueError) as exc:
                raise InvalidRequest("Produtos da solicitação inválidos.") from exc
            if not products or any(type(copies) is not int or not 1 <= copies <= MAX_COPIES for _, copies in products):
                raise InvalidRequest("Quantidade de cartazes inválida.")
            if form.get("kind") not in (PosterKind.WHOLESALE.value, PosterKind.PROMOTION.value):
                raise InvalidRequest("Tipo de solicitação inválido.")
            _text(form, "name", "nome da lista", 1000, required=True)
            _text(form, "requester", "solicitante", 60, required=True)
            if any(not isinstance(item, dict) or not isinstance(item.get("product"), dict)
                   for item in form["items"]):
                raise InvalidRequest("Produtos da solicitação inválidos.")
            table, other = "catalog_requests", "requests"
        else:
            request = PosterRequest.parse({**form, "id": request_id})
            table, other = "requests", "catalog_requests"
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(f"SELECT 1 FROM {other} WHERE id = ?", (request_id,)).fetchone():
                raise InvalidRequest("O protocolo já existe com dados diferentes.")
            self._submit(db, request, table, created_at=created.astimezone().isoformat(timespec="seconds"))
        return request_id

    def list(self, *, limit: int = 250) -> list[sqlite3.Row]:
        with closing(self._connect()) as db:
            return db.execute(
                """SELECT id, form, created_at, status, note FROM (
                       SELECT *, rowid AS receipt FROM requests
                       UNION ALL
                       SELECT *, rowid AS receipt FROM catalog_requests
                   ) WHERE id NOT IN (SELECT id FROM cleared_requests)
                   ORDER BY (status IN ('sent', 'rejected')), created_at DESC, receipt DESC LIMIT ?""",
                (limit,),
            ).fetchall()

    def waiting(self) -> list[tuple[str, str, str]]:
        """Pedidos que ainda esperam aprovação: (protocolo, produto, quem pediu), do mais antigo ao mais novo."""
        found = []
        with closing(self._connect()) as db:
            for table in REQUEST_TABLES:
                for row in db.execute(f"SELECT id, form, created_at FROM {table} WHERE status = 'pending'"):
                    form = json.loads(row["form"])
                    found.append((row["created_at"], row["id"], str(form.get("name") or ""), str(form.get("requester") or "")))
        return [item[1:] for item in sorted(found)]

    def outcomes(self, *, days: int = 30) -> dict[str, tuple[str, str]]:
        """Situação de cada pedido recente, para contar ao celular: protocolo -> (situação, recado)."""
        since = (datetime.now().astimezone() - timedelta(days=days)).isoformat(timespec="seconds")
        with closing(self._connect()) as db:
            return {row["id"]: (row["status"], fit_text(str(row["note"] or ""), 200) if row["status"] == "rejected" else "") for table in REQUEST_TABLES
                    for row in db.execute(f"SELECT id, status, note FROM {table} WHERE created_at >= ?", (since,))}

    def clear(self, *, everything: bool = False) -> int:
        """Tira da fila os pedidos já resolvidos; com ``everything``, também os que ainda esperavam.

        Os que esperavam ficam como recusados, para o celular saber que não vão sair. Um pedido que está
        indo para a impressora nunca é limpo: ainda falta conferir se o cartaz saiu.
        """
        states = (*DONE, "pending", "approved") if everything else DONE
        marks = ", ".join("?" for _ in states)
        now = datetime.now().astimezone().isoformat(timespec="seconds")
        cleared = 0
        with closing(self._connect()) as db, db:
            db.execute("BEGIN IMMEDIATE")
            for table in REQUEST_TABLES:
                cleared += db.execute(
                    f"""INSERT INTO cleared_requests (id, cleared_at) SELECT id, ? FROM {table}
                        WHERE status IN ({marks}) AND id NOT IN (SELECT id FROM cleared_requests)""", (now, *states),
                ).rowcount
                if everything:
                    db.execute(f"UPDATE {table} SET status = 'rejected', note = ? WHERE status IN ('pending', 'approved')", (CLEARED_NOTE,))
        return cleared

    def approve(self, request_id: str) -> bool:
        return self._transition(request_id, "pending", "approved")

    def reject(self, request_id: str, note: str = "") -> bool:
        """``note``: o motivo, que aparece no celular de quem pediu."""
        return self._transition_from(request_id, ("pending", "approved"), "rejected", " ".join(note.split())[:200])

    def reserve_print(self, request_id: str) -> bool:
        return self._transition(request_id, "approved", "printing")

    def finish_print(self, request_id: str, *, sent: bool, note: str = "") -> None:
        self._transition(request_id, "printing", "sent" if sent else "approved", note)

    def _transition(self, request_id: str, before: str, after: str, note: str = "") -> bool:
        return self._transition_from(request_id, (before,), after, note)

    def _transition_from(self, request_id: str, before: tuple[str, ...], after: str, note: str = "") -> bool:
        placeholders = ", ".join("?" for _ in before)
        with closing(self._connect()) as db, db:
            for table in REQUEST_TABLES:
                changed = db.execute(
                    f"UPDATE {table} SET status = ?, note = ? WHERE id = ? AND status IN ({placeholders})",
                    (after, note, request_id, *before),
                )
                if changed.rowcount:
                    return True
            return False
