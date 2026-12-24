from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(slots=True)
class ProductRecord:
    code: str = ""
    ean: str = ""
    name: str = ""
    display_name: str = ""
    category: str = ""
    unit: str = "UN"
    image_path: str = ""
    last_price: str = ""
    metadata: dict | None = None


class ProductDatabase:
    """Banco local desacoplado do CISS, preparado para histórico e reconhecimento."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Grava no fim e fecha: uma conexão esquecida prende o arquivo no Windows."""
        con = sqlite3.connect(self.path, timeout=20)
        con.row_factory = sqlite3.Row
        try:
            with con:
                yield con
        finally:
            con.close()

    def _init_schema(self) -> None:
        with self.connect() as con:
            con.executescript(
                """
                PRAGMA journal_mode=WAL;
                CREATE TABLE IF NOT EXISTS products(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    code TEXT,
                    ean TEXT,
                    name TEXT NOT NULL,
                    display_name TEXT,
                    category TEXT,
                    unit TEXT,
                    image_path TEXT,
                    last_price TEXT,
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS ux_products_ean ON products(ean) WHERE ean <> '';
                CREATE INDEX IF NOT EXISTS ix_products_code ON products(code);
                CREATE INDEX IF NOT EXISTS ix_products_name ON products(name);
                CREATE TABLE IF NOT EXISTS price_history(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    product_key TEXT NOT NULL,
                    price TEXT NOT NULL,
                    campaign TEXT,
                    recorded_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS ix_price_product ON price_history(product_key, recorded_at DESC);
                """
            )
            have = {row["name"] for row in con.execute("PRAGMA table_info(price_history)")}
            for column in ("app_price", "validity", "kind"):  # Beta 1.23: o histórico também conta o Clube e a validade
                if column not in have:
                    con.execute(f"ALTER TABLE price_history ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")

    def upsert(self, record: ProductRecord) -> int:
        with self.connect() as con:
            return self._upsert(con, record, datetime.now().isoformat(timespec="seconds"))

    @staticmethod
    def _upsert(con: sqlite3.Connection, record: ProductRecord, now: str) -> int:
        metadata = json.dumps(record.metadata or {}, ensure_ascii=False)
        if record.ean:
            row = con.execute("SELECT id FROM products WHERE ean=?", (record.ean,)).fetchone()
        elif record.code:
            row = con.execute("SELECT id FROM products WHERE code=? ORDER BY id LIMIT 1", (record.code,)).fetchone()
        else:
            row = con.execute("SELECT id FROM products WHERE name=? ORDER BY id LIMIT 1", (record.name,)).fetchone()
        if row:
            con.execute(
                """UPDATE products SET code=?, ean=?, name=?, display_name=?, category=?, unit=?, image_path=?, last_price=?, metadata_json=?, updated_at=? WHERE id=?""",
                (record.code, record.ean, record.name, record.display_name, record.category, record.unit, record.image_path, record.last_price, metadata, now, row["id"]),
            )
            return int(row["id"])
        cur = con.execute(
            """INSERT INTO products(code,ean,name,display_name,category,unit,image_path,last_price,metadata_json,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (record.code, record.ean, record.name, record.display_name, record.category, record.unit, record.image_path, record.last_price, metadata, now),
        )
        return int(cur.lastrowid)

    def bulk_upsert(self, records: Iterable[ProductRecord]) -> int:
        """Uma gravação para a planilha inteira: uma por produto fazia o disco trabalhar milhares de vezes."""
        now, count = datetime.now().isoformat(timespec="seconds"), 0
        with self.connect() as con:
            for record in records:
                self._upsert(con, record, now)
                count += 1
        return count

    def search(self, query: str, limit: int = 100) -> list[dict]:
        value = f"%{query.strip()}%"
        if value == "%%":
            return []
        with self.connect() as con:
            rows = con.execute(
                """SELECT * FROM products WHERE code LIKE ? OR ean LIKE ? OR name LIKE ? OR display_name LIKE ? OR category LIKE ? ORDER BY updated_at DESC LIMIT ?""",
                (value, value, value, value, value, int(limit)),
            ).fetchall()
        return [self._decode(row) for row in rows]

    def price_history(self, product_key: str, limit: int = 20) -> list[dict]:
        with self.connect() as con:
            rows = con.execute(
                "SELECT price,campaign,recorded_at,app_price,validity,kind FROM price_history WHERE product_key=? ORDER BY recorded_at DESC, id DESC LIMIT ?",
                (product_key, int(limit)),
            ).fetchall()
        return [dict(row) for row in rows]

    def record_price(self, product_key: str, price: str, campaign: str = "") -> None:
        if not product_key or not price:
            return
        with self.connect() as con:
            con.execute(
                "INSERT INTO price_history(product_key,price,campaign,recorded_at) VALUES(?,?,?,?)",
                (product_key, price, campaign, datetime.now().isoformat(timespec="seconds")),
            )

    def record_prices(self, rows: Iterable[tuple[str, str, str, str, str, str]]) -> int:
        """(chave, preço, campanha, preço do Clube, validade, tipo) de uma planilha, em uma gravação só."""
        now = datetime.now().isoformat(timespec="seconds")
        ready = [(key, price, campaign, now, club, validity, kind) for key, price, campaign, club, validity, kind in rows if key and price]
        with self.connect() as con:
            con.executemany("INSERT INTO price_history(product_key,price,campaign,recorded_at,app_price,validity,kind) VALUES(?,?,?,?,?,?,?)", ready)
        return len(ready)

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict:
        data = dict(row)
        try:
            data["metadata"] = json.loads(data.pop("metadata_json") or "{}")
        except Exception:
            data["metadata"] = {}
        return data
