"""A planilha de cada promoção, igual às que a loja usa: colunas, cores, letras e larguras (Beta 2.01)."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path

from srstudio.core.money import reais
from srstudio.posters.promo_list import Line, PromoList, amount, problems, sections

LAST_SYSTEM, LAST_CLUB = "ULTIMO SISTEMA", "ULTIMO CLUBE"  # "CLUBE" repetido esconderia o preço novo do Clube em Promoções
MONEY = '_-"R$"\\ * #,##0.00_-;\\-"R$"\\ * #,##0.00_-;_-"R$"\\ * "-"??_-;_-@_-'
PRICES = ("CUSTO", "VENDA", "PROMOÇÃO", "CLUBE")
RIVALS = ("KD", "BZ", "PAI", "DIA", "BZ/PV", "KD/BZ/SD")  # preço dos concorrentes, escrito à mão
OPTIONAL = ("CLUBE", "LIMITE")  # onde a planilha da loja não tem, só aparece se algum produto usar
RED, BLACK, WHITE, YELLOW, SALMON = "FF0000", "000000", "FFFFFF", "FFFF00", "F8CBAD"


@dataclass(frozen=True, slots=True)
class Look:
    columns: tuple[tuple[str, float], ...]  # título e largura, na ordem da loja
    title: tuple[str, str, float, bool]  # fundo, letra, tamanho, inclinada
    head: tuple[str, str, float, bool]
    size: float  # letra dos produtos
    price_size: float
    heights: tuple[float, float, float]  # título, cabeçalho e produto
    entry: str  # fundo da ENTRADA
    price: str  # fundo da PROMOÇÃO e do CLUBE
    last_width: float
    fixed: tuple[str, ...] = ()  # das opcionais, as que a loja sempre deixa
    rivals: dict[str, tuple[str, str]] = field(default_factory=dict)  # cabeçalho dos concorrentes: fundo e letra
    landscape: bool = False
    gap: bool = False  # linha em branco entre os blocos
    closing: bool = True  # faixa no fim
    logo: bool = False
    own_first: bool = False  # os produtos da casa antes dos de código de barras
    stars: tuple[str, ...] = ()  # os que abrem a planilha


_RED_HEAD, _YELLOW_HEAD = ("DC3939", BLACK), (YELLOW, BLACK)
LOOKS = {
    "segunda": Look((("CODIGOS", 19.6), ("ENTRADA", 9.6), ("PRODUTO", 52.1), ("CUSTO", 12.4), ("VENDA", 12.4), ("PROMOÇÃO", 12.7), ("CLUBE", 12.7), ("KD/BZ/SD", 12.6), ("LIMITE", 9)),
                    (BLACK, WHITE, 18, False), (SALMON, BLACK, 11, False), 11, 11, (23.25, 18, 15), "E2F0D9", "FFFFCC", 18, fixed=("CLUBE",)),
    "terca": Look((("CODIGOS", 19.3), ("ENTRADA", 9.6), ("PRODUTO", 40.6), ("VENDA", 12.1), ("PROMOÇÃO", 12.1), ("CLUBE", 12.1), ("LIMITE", 9)),
                  (BLACK, WHITE, 16, False), (SALMON, BLACK, 11, False), 11, 11, (21, 15, 15), "FFFFCC", "FFF2CC", 18, landscape=True, closing=False),
    "quarta": Look((("CÓDIGO", 37.6), ("ENTRADA", 24), ("PRODUTO", 117.7), ("CUSTO", 25), ("VENDA", 25), ("PROMOÇÃO", 32), ("CLUBE", 32), ("LIMITE", 25)),
                   (BLACK, WHITE, 32, False), ("FFEB9C", "9C5700", 28, False), 25, 25, (42, 42, 32.25), "FDEADA", "FCD5B5", 42, landscape=True, own_first=True, stars=("CAFE CAJUBA", "PAO FRANCES")),
    "quinta": Look((("CÓDIGO", 53.3), ("ENTRADA", 25.3), ("PRODUTO", 108.7), ("PROMOÇÃO", 30.6), ("CLUBE", 30.6), ("VENDA", 30.6), ("CUSTO", 30.6), ("BZ", 24.1), ("KD", 24.1), ("PAI", 24.1), ("DIA", 24.1),
                    ("LIMITE", 16)),
                   ("1F497D", WHITE, 32, True), (YELLOW, BLACK, 22, True), 25, 30, (42, 30, 39), "FFFFCC", "FCD5B5", 40, fixed=("LIMITE",),
                   rivals=dict.fromkeys(("BZ", "KD", "PAI", "DIA"), (RED, WHITE)), landscape=True, closing=False, logo=True, own_first=True),
    "fds": Look((("CÓDIGO", 40.6), ("ENTRADA", 21), ("PRODUTOS", 125.1), ("CUSTO", 32), ("VENDA", 32), ("PROMOÇÃO", 32), ("CLUBE", 32), ("LIMITE", 18)),
                (BLACK, WHITE, 30, True), (YELLOW, BLACK, 24, True), 26, 30, (44.25, 36, 39), "FCD5B5", "FCD5B5", 42, fixed=("CLUBE", "LIMITE")),
    "carnes": Look((("CODIGOS", 19), ("ENTRADA", 9.6), ("PRODUTO", 40.1), ("CUSTO", 11.5), ("VENDA", 11.5), ("PROMOÇÃO", 12.1), ("CLUBE", 12.1), ("KD", 10.4), ("DIA", 10.4), ("BZ/PV", 10.4), ("LIMITE", 8)),
                   (BLACK, WHITE, 16, False), (SALMON, BLACK, 11, False), 11, 11, (21, 15, 15), "FFFFCC", "FFF2CC", 18, fixed=("LIMITE",),
                   rivals={"KD": _RED_HEAD, "DIA": _YELLOW_HEAD, "BZ/PV": _YELLOW_HEAD}, landscape=True, gap=True, closing=False),
    "clube": Look((("CÓDIGO", 46.4), ("ENTRADA", 21), ("PRODUTO", 98.9), ("CUSTO", 30.3), ("VENDA", 30.3), ("PROMOÇÃO", 34), ("CLUBE", 34), ("LIMITE", 24)),
                  ("FFC7CE", BLACK, 36, False), ("FFEB9C", BLACK, 26, False), 28, 32, (46.5, 42, 46.5), "FDEADA", "FFFFCC", 46, fixed=("CLUBE", "LIMITE")),
}
LOOKS["outra"] = LOOKS["fds"]


def last_text(price: str, when: str) -> str | None:
    """"7,26 em 24/12", como na planilha da loja; sem promoção anterior, fica em branco."""
    value = amount(price)
    if value is None:
        return None
    return f"{reais(value)} em {when[8:10]}/{when[5:7]}" if re.match(r"\d{4}-\d\d-\d\d", when) else reais(value)


def entry_of(line: Line) -> str:
    if line.unit == "KG":
        return "KG"
    name = line.name.upper()
    can = re.search(r"\b(LT|LATA|SLEEK|(269|350|473)\s*ML)\b", name) and not re.search(r"\b(LN|LONG|GARRAFA|GFA|VD|VIDRO)\b", name)
    return "LATA" if name.startswith("CERVEJA") and can else "CADA"


def headers_of(made: PromoList) -> list[str]:
    look, used = LOOKS[made.spec.id], {"CLUBE": any(line.club.strip() for line in made.lines), "LIMITE": any(line.limit.strip() for line in made.lines)}
    names = [name for name, _width in look.columns if name not in OPTIONAL or name in look.fixed or used[name]]
    if made.campaign == "clube" and not any(line.promo.strip() for line in made.lines):
        names.remove("PROMOÇÃO")
    if made.campaign == "segunda" and used["LIMITE"]:
        names.remove("LIMITE")  # o "6CX" vai na coluna KD/BZ/SD, como na loja; o título do bloco muda para LIMITE
    return [*names, LAST_SYSTEM, LAST_CLUB]


def _value(header: str, line: Line):
    first = line.variants[0]
    return {"CÓDIGO": int(first.ean or first.code), "CODIGOS": int(first.ean or first.code), "ENTRADA": entry_of(line), "PRODUTO": line.name, "PRODUTOS": line.name,
            "CUSTO": line.cost or None, "VENDA": line.retail or None, "PROMOÇÃO": amount(line.promo), "CLUBE": amount(line.club), "LIMITE": line.limit.strip() or None,
            LAST_SYSTEM: last_text(line.last_price, line.last_when), LAST_CLUB: last_text(line.last_club, line.last_club_when)}.get(header)


def _order(look: Look, line: Line) -> tuple:
    from srstudio.products.greens import fold
    name = fold(line.name)
    star = next((place for place, text in enumerate(look.stars) if name.startswith(text)), len(look.stars))
    return star, look.own_first and bool(line.variants[0].ean), name


def write_sheet(made: PromoList, path: str | Path, *, priced: bool = True) -> Path:
    """Grava a planilha. ``priced=False`` é a lista que ainda vai para quem decide os preços."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    if priced and (stop := problems(made)):
        raise ValueError(stop[0])
    path, look = Path(path), LOOKS[made.spec.id]
    book = Workbook()
    page = book.active
    page.title = "PROMOÇÃO"
    headers = headers_of(made)
    thin = Side(style="thin", color=BLACK)
    border, middle = Border(left=thin, right=thin, top=thin, bottom=thin), Alignment(horizontal="center", vertical="center")
    side = Alignment(vertical="center")

    def paint(cell, fill: str, color: str, size: float, *, italic: bool = False, align=middle) -> None:
        cell.font, cell.alignment, cell.border = Font(name="Calibri", bold=True, italic=italic, size=size, color=color), align, border
        if fill:
            cell.fill = PatternFill("solid", fgColor=fill)

    def band(row: int, text: str | None) -> None:
        back, color, size, italic = look.title
        for column in range(1, len(headers) + 1):
            paint(page.cell(row, column), back, color, size, italic=italic)
        page.cell(row, 1).value = text
        page.merge_cells(start_row=row, start_column=1, end_row=row, end_column=len(headers))
        page.row_dimensions[row].height = look.heights[0]

    row = _logo(page, headers, border, middle) if look.logo else 1
    blocks = [(title, lines) for title, lines in sections(made) if lines]
    for number, (title, lines) in enumerate(blocks):
        if number and look.gap:
            row += 1
        band(row, title)
        names = ["LIMITE" if name == "KD/BZ/SD" and any(line.limit.strip() for line in lines) else name for name in headers]
        for column, header in enumerate(names, 1):
            back, color, size, italic = look.head
            back, color = look.rivals.get(header, (back, color))
            paint(page.cell(row + 1, column, header), back, color, size, italic=italic and header not in RIVALS)
        page.row_dimensions[row + 1].height = look.heights[1]
        row += 2
        for line in sorted(lines, key=lambda item: _order(look, item)):
            for column, header in enumerate(names, 1):
                cell = page.cell(row, column, _value(header, line))
                price = header in PRICES
                paint(cell, look.entry if header == "ENTRADA" else look.price if header in ("PROMOÇÃO", "CLUBE") else "", RED if header == "CUSTO" else BLACK,
                      look.price_size if price else look.size, align=side if price or header in ("PRODUTO", "PRODUTOS", LAST_SYSTEM, LAST_CLUB) else middle)
                cell.number_format = "0" if column == 1 else MONEY if price or header in RIVALS else "General"
            page.row_dimensions[row].height = look.heights[2]
            row += 1
    if look.closing:
        band(row, None)
        row += 1
    widths = {**dict(look.columns), LAST_SYSTEM: look.last_width, LAST_CLUB: look.last_width}
    for column, header in enumerate(headers, 1):
        page.column_dimensions[get_column_letter(column)].width = widths[header]
    page.print_area = f"A1:{get_column_letter(len(headers))}{row - 1}"
    page.page_setup.orientation, page.page_setup.paperSize = "landscape" if look.landscape else "portrait", 9
    page.page_setup.fitToWidth, page.page_setup.fitToHeight = 1, 0
    page.sheet_properties.pageSetUpPr.fitToPage = True
    page.print_options.horizontalCentered = True
    margins = page.page_margins
    margins.left = margins.right = 0.2
    margins.top = margins.bottom = 0.3
    _codes(book, made)
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(path)
    return path


def _logo(page, headers: list[str], border, middle) -> int:
    """O alto da Quinta Filé: o logo e o que quer dizer o @ nos preços dos concorrentes."""
    from openpyxl.drawing.image import Image as Picture
    from openpyxl.styles import Font, PatternFill
    from PIL import Image as Logo

    from srstudio.graphics2.style_copy import _STORE_LOGO, _art  # o mesmo logo dos encartes
    start = headers.index("BZ") + 1
    for row, (text, size, fill) in enumerate((("DETALHE DOS PREÇOS DE PROMO ABAIXO:", 23, YELLOW), ("PREÇO COM @ SÃO AS ULTIMAS PROMOS MANDADAS", 20, WHITE), ("PREÇO SEM @ É A PROMO ATUAL", 20, WHITE)), 2):
        for column in range(start, len(headers) + 1):
            page.cell(row, column).border = border
        cell = page.cell(row, start, text)
        cell.font, cell.fill, cell.alignment = Font(name="Calibri", bold=True, size=size), PatternFill("solid", fgColor=fill), middle
        page.merge_cells(start_row=row, start_column=start, end_row=row, end_column=len(headers))
    for row in range(1, 5):
        page.row_dimensions[row].height = 38
    if (art := _art(_STORE_LOGO)) is None:
        return 5
    art = art.crop(art.getchannel("A").getbbox())
    art.thumbnail((400, 400))
    paper = Logo.new("RGBA", art.size, "white")  # fundo branco: transparente sai preto em algumas impressoras
    paper.alpha_composite(art)
    data = BytesIO()
    paper.convert("RGB").save(data, "PNG")
    data.seek(0)
    picture = Picture(data)
    picture.height, picture.width = 190, round(190 * art.width / art.height)
    picture.anchor = "D1"
    page.add_image(picture)
    return 5


def _codes(book, made: PromoList) -> None:
    """Todos os códigos de cada cartaz, para cadastrar no CISS e no Clube. Os títulos são outros para esta aba não virar cartaz."""
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    codes = book.create_sheet("CÓDIGOS")
    for column, (header, width) in enumerate((("CÓD. BARRAS", 17), ("CÓD. CISS", 11), ("DESCRIÇÃO NO CISS", 46), ("NO SISTEMA", 12), ("NO CLUBE APP", 13), ("CARTAZ", 46)), 1):
        codes.cell(1, column, header).font = Font(bold=True)
        codes.column_dimensions[get_column_letter(column)].width = width
    row = 2
    for line in made.lines:
        for item in line.variants:
            note = f"{line.name} (cartaz já sai na outra lista)" if line.covered else line.name
            for column, value in enumerate((int(item.ean) if item.ean else None, None if line.scan else int(item.code), item.name, amount(line.promo), amount(line.club), note), 1):
                cell = codes.cell(row, column, value)
                cell.number_format = "0" if column < 3 else "#,##0.00" if column in (4, 5) else "General"
            row += 1


__all__ = ["LAST_CLUB", "LAST_SYSTEM", "LOOKS", "entry_of", "headers_of", "last_text", "write_sheet"]
