from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openpyxl import load_workbook


ALIASES = {
    "code": {"CODIGO", "CODIGOS", "COD", "CODS", "COD INTERNO", "CODIGO INTERNO", "ID", "COD PRODUTO", "CODIGO PRODUTO"},
    "ean": {"EAN", "COD BARRAS", "CODIGO BARRAS", "CODBARRAS", "GTIN"},
    "name": {"PRODUTO", "PRODUTOS", "ITEM", "DESCRICAO", "NOME", "DESCRICAO PRODUTO"},
    "promo_price": {
        "PROMOCAO", "PRECO PROMOCAO", "PRECO PROMO", "PRECO", "OFERTA", "PRECO OFERTA", "PRECO DE OFERTA",
        "PRECO PROMOCIONAL", "PRECO POR", "POR", "VALOR", "VALOR PROMOCAO", "VALOR OFERTA",
    },
    "app_price": {"APP", "PRECO APP", "CLUBE", "PRECO CLUBE", "CLUBE SR", "PRECO CLUBE SR", "PRECO NO CLUBE"},
    "retail_price": {
        "VAREJO", "PRECO VAREJO", "VENDA", "PRECO VENDA", "PRECO DE VENDA", "PRECO NORMAL", "PRECO DE", "VALOR VENDA",
    },
    "wholesale_price": {"ATACADO", "PRECO ATACADO"},
    "quantity": {
        "QUANTIDADE",
        "QTD",
        "QTD ATACADO",
        "QUANTIDADE ATACADO",
        "A PARTIR DE",
        "MINIMO ATACADO",
        "QUANTIDADE MINIMA",
    },
    "unit": {"UNIDADE", "UN", "ENTRADA", "TIPO VENDA"},
    "limit": {"LIMITE", "LIMITE CPF", "LIMITE POR CPF"},
    "category": {"CATEGORIA", "SETOR", "DEPARTAMENTO", "SECAO"},
    "validity": {"VALIDADE", "VALIDO ATE", "FIM PROMOCAO"},
}


@dataclass(slots=True)
class ImportIssue:
    row: int
    field: str
    message: str
    severity: str = "warning"


@dataclass(slots=True)
class ExcelImportResult:
    products: list[dict[str, Any]] = field(default_factory=list)
    issues: list[ImportIssue] = field(default_factory=list)
    column_map: dict[str, int] = field(default_factory=dict)
    sheet_name: str = ""
    header_row: int = 0
    title: str = ""
    other_names: dict[str, list[str]] = field(default_factory=dict)


class ExcelImporter:
    """Importador tolerante a variações de cabeçalho e planilhas operacionais."""

    def import_file(self, path: str | Path, sheet: str | None = None) -> ExcelImportResult:
        file_path = Path(path)
        wb = load_workbook(file_path, data_only=True, read_only=True)
        ws = wb[sheet] if sheet else wb[wb.sheetnames[0]]
        header_row, mapping = self._detect_header(ws)
        if sheet is None and "name" not in mapping:
            # Planilhas com capa/resumo: usa a primeira aba que traz produtos.
            for other in wb.sheetnames[1:]:
                candidate = self._detect_header(wb[other])
                if "name" in candidate[1]:
                    ws = wb[other]
                    header_row, mapping = candidate
                    break
        result = ExcelImportResult(column_map=mapping, sheet_name=ws.title, header_row=header_row)
        result.title = self._title(ws, header_row)
        result.other_names = self._other_names(wb, ws.title)
        if "name" not in mapping:
            result.issues.append(
                ImportIssue(header_row, "name", "Não foi possível identificar a coluna de produto.", "critical")
            )
            return result

        seen: set[str] = set()
        for row_index, row in enumerate(ws.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1):
            values = {field: row[index] if index < len(row) else None for field, index in mapping.items()}
            name = self._text(values.get("name"))
            if not name:
                continue
            code = self._text(values.get("code"))
            ean = self._text(values.get("ean"))
            if not ean and re.fullmatch(r"\d{13}", code):
                ean = code  # código de barras digitado na coluna do código interno
            unit = self._normalize_unit(values.get("unit"), name)
            identity = ean or code or self._norm(name)
            product = {
                "code": code,
                "ean": ean,
                "name": name,
                "promo_price": values.get("promo_price"),
                "app_price": values.get("app_price"),
                "retail_price": values.get("retail_price"),
                "wholesale_price": values.get("wholesale_price"),
                "quantity": self._text(values.get("quantity")),
                "unit": unit,
                "limit": self._text(values.get("limit")),
                "category": self._text(values.get("category")),
                "validity": values.get("validity"),
                "source_row": row_index,
            }
            if identity in seen:
                result.issues.append(ImportIssue(row_index, "product", f"Produto duplicado: {name}"))
            seen.add(identity)
            if not any(
                product.get(k) not in (None, "")
                for k in ("promo_price", "app_price", "retail_price", "wholesale_price")
            ):
                result.issues.append(ImportIssue(row_index, "price", f"Produto sem preço: {name}"))
            result.products.append(product)
        return result

    def _title(self, ws, header_row: int) -> str:
        """Textos acima do cabeçalho: "OFERTA TERÇA VERDE SANJU 15/12/2026"."""
        if header_row <= 1:
            return ""
        cells = []
        for row in ws.iter_rows(min_row=1, max_row=header_row - 1, values_only=True):
            for value in row:
                text = value.strftime("%d/%m/%Y") if hasattr(value, "strftime") else self._text(value)
                if text:
                    cells.append(text)
        return " ".join(" ".join(cells).split())

    def _other_names(self, wb, main_sheet: str) -> dict[str, list[str]]:
        """Outros nomes do mesmo código em abas de apoio (nome no ERP, lista recebida)."""
        found: dict[str, list[str]] = {}
        for title in wb.sheetnames:
            if title == main_sheet:
                continue
            code_column, name_columns = None, []
            for number, row in enumerate(wb[title].iter_rows(max_row=2000, values_only=True)):
                if code_column is None:
                    headers = [self._norm(value) for value in row]
                    code_column = next((i for i, h in enumerate(headers) if h in ALIASES["code"]), None)
                    name_columns = [i for i, h in enumerate(headers) if h.startswith(("PRODUTO", "DESCRICAO", "NOME"))]
                    if code_column is not None and not name_columns:
                        break
                    if code_column is None and number >= 10:
                        break
                    continue
                code = self._text(row[code_column]) if code_column < len(row) else ""
                for index in name_columns:
                    # O "V " na frente é a marca de pesável do ERP, não faz parte do nome.
                    name = re.sub(r"^V\s+", "", self._text(row[index]) if index < len(row) else "")
                    if code and name and name not in found.setdefault(code, []):
                        found[code].append(name)
        return found

    def _detect_header(self, ws) -> tuple[int, dict[str, int]]:
        best_row = 1
        best_mapping: dict[str, int] = {}
        best_score = -1
        for row_index, row in enumerate(
            ws.iter_rows(min_row=1, max_row=min(ws.max_row, 20), values_only=True),
            start=1,
        ):
            mapping: dict[str, int] = {}
            for idx, value in enumerate(row):
                normalized = self._norm(value)
                if not normalized:
                    continue
                for field, aliases in ALIASES.items():
                    if normalized in aliases and field not in mapping:
                        mapping[field] = idx
                        break
            score = len(mapping) + (3 if "name" in mapping else 0) + (
                2 if any(k in mapping for k in ("promo_price", "retail_price", "app_price")) else 0
            )
            if score > best_score:
                best_row, best_mapping, best_score = row_index, mapping, score
        return best_row, best_mapping

    @classmethod
    def _norm(cls, value: Any) -> str:
        text = cls._text(value).upper()
        text = unicodedata.normalize("NFD", text)
        text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
        return re.sub(r"[^A-Z0-9]+", " ", text).strip()

    @staticmethod
    def _text(value: Any) -> str:
        if value is None:
            return ""
        if isinstance(value, float) and value.is_integer():
            return str(int(value))
        return str(value).strip()

    @classmethod
    def _normalize_unit(cls, raw: Any, name: str) -> str:
        unit = cls._norm(raw)
        words = unit.split()
        # "PCT 1KG" é um pacote vendido por unidade; só "KG"/"POR KG" é peso.
        weighed = any(word in {"KG", "KGS", "KILO", "QUILO", "PESO", "PESAVEL", "PESADO"} for word in words)
        if weighed and not any(char.isdigit() for char in unit):
            return "KG"
        if any(token in unit for token in ("UN", "UNIDADE", "PC", "PCT")):
            return "UN"
        normalized_name = cls._norm(name)
        if "A GRANEL" in normalized_name:
            return "KG"
        return "UN"
