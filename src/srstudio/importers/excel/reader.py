from __future__ import annotations

import re
import unicodedata
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

from srstudio.core.office import load_workbook
from srstudio.importers.columns import UnknownColumns, explain, field_of, is_total_row, learned, price_problem, unknown_columns


ALIASES = {
    "code": {"CODIGO", "CODIGOS", "COD", "CODS", "COD INTERNO", "CODIGO INTERNO", "ID", "COD PRODUTO", "CODIGO PRODUTO"},
    "ean": {"EAN", "COD BARRAS", "CODIGO BARRAS", "CODBARRAS", "GTIN"},
    "name": {"PRODUTO", "PRODUTOS", "ITEM", "DESCRICAO", "NOME", "DESCRICAO PRODUTO", "MERCADORIA", "MERCADORIAS",
             "DESCRICAO DO PRODUTO", "DESCRICAO DO ITEM", "NOME DO PRODUTO"},
    "promo_price": {
        "PROMOCAO", "PRECO PROMOCAO", "PRECO PROMO", "PRECO", "OFERTA", "PRECO OFERTA", "PRECO DE OFERTA",
        "PRECO PROMOCIONAL", "PRECO POR", "POR", "VALOR", "VALOR PROMOCAO", "VALOR OFERTA",
        "PROMO", "PRECO DA PROMOCAO", "PRECO DA OFERTA", "VALOR PROMOCIONAL",
    },
    "app_price": {"APP", "PRECO APP", "CLUBE", "PRECO CLUBE", "CLUBE SR", "PRECO CLUBE SR", "PRECO NO CLUBE"},
    "retail_price": {
        "VAREJO", "PRECO VAREJO", "VENDA", "PRECO VENDA", "PRECO DE VENDA", "PRECO NORMAL", "PRECO DE", "VALOR VENDA",
        "VALOR DE VENDA",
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
    "unit": {"UNIDADE", "UN", "UND", "UNID", "ENTRADA", "TIPO VENDA", "EMBALAGEM"},
    "limit": {"LIMITE", "LIMITE CPF", "LIMITE POR CPF"},
    "category": {"CATEGORIA", "SETOR", "DEPARTAMENTO", "SECAO"},
    "validity": {"VALIDADE", "VALIDO ATE", "FIM PROMOCAO"},
}
PRICE_FIELDS = {"promo_price": "o preço da promoção", "app_price": "o preço do Clube", "retail_price": "o preço de venda", "wholesale_price": "o preço de atacado"}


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
    unknown: UnknownColumns | None = None  # cabeçalho que não foi entendido, para a pessoa apontar


class ExcelImporter:
    """Importador tolerante a variações de cabeçalho e planilhas operacionais."""

    # Planilhas com milhares de estilos levam segundos para abrir, e a mesma é lida várias vezes seguidas.
    _recent: ClassVar[dict[tuple, ExcelImportResult]] = {}

    def import_file(self, path: str | Path, sheet: str | None = None) -> ExcelImportResult:
        file_path = Path(path)
        stat = file_path.stat()
        key = (str(file_path.resolve()), stat.st_mtime_ns, stat.st_size, sheet, tuple(sorted(learned().items())))
        found = self._recent.get(key)
        if found is None:
            found = self._read(file_path, sheet)
            while len(self._recent) >= 3:
                self._recent.pop(next(iter(self._recent)), None)
            self._recent[key] = found
        return deepcopy(found)

    def _read(self, file_path: Path, sheet: str | None) -> ExcelImportResult:
        wb = load_workbook(file_path, data_only=True, read_only=True)
        # Aba de gráfico não tem células; a planilha da Limpeza começa com uma.
        sheets = [item.title for item in wb.worksheets]
        if not sheets:
            raise ValueError("A planilha não tem nenhuma aba com produtos.")
        ws = wb[sheet] if sheet else wb[sheets[0]]
        header_row, mapping = self._detect_header(ws)
        if sheet is None and "name" not in mapping:
            # Planilhas com capa/resumo: usa a primeira aba que traz produtos.
            for other in sheets[1:]:
                candidate = self._detect_header(wb[other])
                if "name" in candidate[1]:
                    ws = wb[other]
                    header_row, mapping = candidate
                    break
        result = ExcelImportResult(column_map=mapping, sheet_name=ws.title, header_row=header_row)
        result.title = self._title(ws, header_row)
        result.other_names = self._other_names(wb, ws.title)
        if "name" not in mapping:
            result.unknown = unknown_columns(ws.title, ws.iter_rows(min_row=1, max_row=20, values_only=True), ALIASES)
            result.issues.append(ImportIssue(header_row, "name", "Não foi possível identificar a coluna de produto. " + explain(result.unknown), "critical"))
            return result
        if not any(key in mapping for key in PRICE_FIELDS):
            result.unknown = unknown_columns(ws.title, ws.iter_rows(min_row=1, max_row=20, values_only=True), ALIASES)

        seen: set[str] = set()
        rows = list(ws.iter_rows(min_row=header_row + 1, values_only=True))
        section = self._section_title(ws, header_row)
        section_number = 0
        for offset, row in enumerate(rows):
            row_index = header_row + 1 + offset
            # Cada enunciado ("OFERTA DAS CERVEJAS ...") abre um bloco, muitas vezes com outras colunas.
            block = self._map_header(row)
            if "name" in block and len(block) >= 2:
                mapping = block
                continue
            title = self._block_title(row, rows[offset + 1:offset + 4], mapping["name"])
            if title:
                section, section_number = title, section_number + 1
                continue
            values = {field: row[index] if index < len(row) else None for field, index in mapping.items()}
            name = self._text(values.get("name"))
            if not name:
                continue
            code = self._text(values.get("code"))
            if is_total_row(name, code):
                continue
            for key in PRICE_FIELDS:
                problem = price_problem(values.get(key))
                if problem:
                    result.issues.append(ImportIssue(row_index, "price", f"{name}: {PRICE_FIELDS[key]} {problem}. Ficou sem esse preço."))
                    values[key] = None
            if hasattr(values.get("validity"), "strftime"):
                values["validity"] = values["validity"].strftime("%d/%m/%Y")  # célula de data do Excel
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
                "section": section,
                "section_number": section_number,
                # A coluna PROMOÇÃO existe, mas a célula está vazia: o preço virá da VENDA.
                "promo_missing": "promo_price" in mapping and values.get("promo_price") in (None, "")
                                 and values.get("retail_price") not in (None, ""),
            }
            if not product["limit"]:
                product["limit"] = self._loose_limit(row, mapping)
            identity = f"{section_number}:{identity}"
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

    @classmethod
    def _map_header(cls, row) -> dict[str, int]:
        mapping: dict[str, int] = {}
        taught = learned()
        for index, value in enumerate(row):
            name = field_of(value, ALIASES, taught) if isinstance(value, str) else ""
            if name and name not in mapping:
                mapping[name] = index
        return mapping

    def _block_title(self, row, following, name_column: int) -> str:
        """Texto sozinho na linha que anuncia um novo bloco de ofertas."""
        filled = [(index, value) for index, value in enumerate(row) if self._text(value)]
        if len(filled) != 1 or not isinstance(filled[0][1], str):
            return ""
        index, text = filled[0][0], " ".join(filled[0][1].split())
        upcoming = next((item for item in following if any(self._text(value) for value in item)), ())
        header = self._map_header(upcoming)
        if "name" in header and len(header) >= 2:
            return text
        # Sem repetir o cabeçalho: só vale se estiver escrito como enunciado.
        return text if re.match(r"(OFERTAS?|PROMOCAO|PROMOCOES|CAMPANHA)\b", self._norm(text)) and (
            index != name_column or re.search(r"\d{1,2}/\d{1,2}", text)) else ""

    def _section_title(self, ws, header_row: int) -> str:
        """Enunciado do primeiro bloco: a linha escrita mais próxima do cabeçalho."""
        if header_row <= 1:
            return ""
        found = ""
        for row in ws.iter_rows(min_row=1, max_row=header_row - 1, values_only=True):
            texts = [self._text(value) for value in row if isinstance(value, str) and self._text(value)]
            if texts:
                found = " ".join(texts[0].split())
        return found

    @classmethod
    def _loose_limit(cls, row, mapping: dict[str, int]) -> str:
        """"6CX" digitado numa coluna de apoio (KD/BZ/SD) é o limite das cervejas."""
        used = set(mapping.values())
        for index, value in enumerate(row):
            if index not in used and isinstance(value, str) and re.fullmatch(r"\s*\d{1,3}\s*(CX|FD)S?\s*", value.upper()):
                return value.strip()
        return ""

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
        for title in (item.title for item in wb.worksheets):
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
        taught = learned()
        for row_index, row in enumerate(
            ws.iter_rows(min_row=1, max_row=min(ws.max_row, 20), values_only=True),
            start=1,
        ):
            mapping: dict[str, int] = {}
            for idx, value in enumerate(row):
                field = field_of(value, ALIASES, taught)
                if field and field not in mapping:
                    mapping[field] = idx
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
