"""A folha que vai para quem decide os preços: a lista com custo, venda e a última promoção, e os quadros em branco (Beta 2.0)."""
from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from srstudio.core.money import reais
from srstudio.posters.promo_list import Line, PromoList, amount, span

DPI = 150
WIDTH, HEIGHT = round(11.69 * DPI), round(8.27 * DPI)  # A4 deitada
EDGE, HEAD, ROW = 54, 128, 45
COLUMNS = (("Nº", 44), ("CÓDIGO", 178), ("PRODUTO", 470), ("CUSTO", 92), ("VENDA", 92), ("ÚLT. SISTEMA", 178), ("ÚLT. CLUBE", 178), ("PROMOÇÃO", 150), ("CLUBE", 150), ("LIMITE", 113))
PER_PAGE = (HEIGHT - 2 * EDGE - HEAD - 40 - 34) // ROW
FONTS = Path(__file__).resolve().parents[1] / "assets" / "fonts"


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS / ("SRAnton-Regular.ttf" if bold else "RobotoCondensed-Regular.ttf")), size)


def _fit(draw: ImageDraw.ImageDraw, text: str, width: int, size: int) -> tuple[str, ImageFont.FreeTypeFont]:
    for smaller in range(size, 14, -1):
        font = _font(smaller)
        if draw.textlength(text, font=font) <= width:
            return text, font
    while text and draw.textlength(text + "…", font=font) > width:
        text = text[:-1]
    return text + "…", font


def _last(price: str, when: str) -> str:
    value = amount(price)
    if value is None:
        return "—"
    try:
        return f"{reais(value)}  ({date.fromisoformat(when[:10]):%d/%m})"
    except ValueError:
        return reais(value)


def _cells(number: int, line: Line) -> list[str]:
    first = line.variants[0] if line.variants else None
    name = f"{line.name}  ({len(line.variants)} códigos)" if len(line.variants) > 1 else line.name or line.text
    return [str(number), (first.ean or first.code) if first else "—", name, reais(line.cost) if line.cost > 0 else "—", reais(line.retail) if line.retail > 0 else "—",
            _last(line.last_price, line.last_when), _last(line.last_club, line.last_club_when), line.promo, line.club, line.limit]


def pages(made: PromoList) -> list[Image.Image]:
    rows = list(enumerate(made.lines, 1))
    parts = [rows[start:start + PER_PAGE] for start in range(0, len(rows), PER_PAGE)] or [[]]
    return [_page(made, part, number, len(parts)) for number, part in enumerate(parts, 1)]


def _page(made: PromoList, rows: list[tuple[int, Line]], number: int, total: int) -> Image.Image:
    page = Image.new("RGB", (WIDTH, HEIGHT), "white")
    draw = ImageDraw.Draw(page)
    draw.text((EDGE, EDGE - 8), made.label.upper(), font=_font(52, True), fill="#12235A")
    when = span(*made.days) if made.days else "DATA: ____ /____  A  ____ /____"
    draw.text((WIDTH - EDGE, EDGE + 2), when, font=_font(38, True), fill="#C1121F", anchor="ra")
    draw.text((EDGE, EDGE + 68), "Preencha PROMOÇÃO e CLUBE. Custo e venda são do CISS, na hora da impressão.", font=_font(23), fill="#4A5670")
    draw.text((WIDTH - EDGE, EDGE + 68), f"{datetime.now():%d/%m/%Y %H:%M}  ·  folha {number} de {total}", font=_font(23), fill="#4A5670", anchor="ra")
    top = EDGE + HEAD - 18
    left = EDGE
    for title, width in COLUMNS:
        draw.rectangle((left, top, left + width, top + 40), fill="#12235A", outline="#12235A")
        text, font = _fit(draw, title, width - 10, 23)
        draw.text((left + width / 2, top + 20), text, font=font, fill="white", anchor="mm")
        left += width
    top += 40
    for count, line in rows:
        left = EDGE
        for column, ((title, width), text) in enumerate(zip(COLUMNS, _cells(count, line), strict=True)):
            blank = title in ("PROMOÇÃO", "CLUBE", "LIMITE")
            draw.rectangle((left, top, left + width, top + ROW), fill="#FFFBE6" if blank else "#F5F7FC" if count % 2 == 0 else "white", outline="#8C99B8", width=2 if blank else 1)
            text, font = _fit(draw, text, width - 14, 26)
            if column == 2:
                draw.text((left + 8, top + ROW / 2), text, font=font, fill="#101828", anchor="lm")
            else:
                draw.text((left + width / 2, top + ROW / 2), text, font=font, fill="#101828", anchor="mm")
            left += width
        top += ROW
    draw.text((EDGE, HEIGHT - EDGE + 4), "Responsável: ______________________________", font=_font(24), fill="#101828")
    return page


def make_pdf(made: PromoList, target: str | Path) -> Path:
    target = Path(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    first, *rest = pages(made)
    first.save(target, "PDF", resolution=DPI, save_all=True, append_images=rest)
    return target


__all__ = ["PER_PAGE", "make_pdf", "pages"]
