"""A faixa "PRODUTO PRÓXIMO À VALIDADE" do Cartaz manual (Beta 1.47).

Entra depois do cartaz pronto, em cima do PDF: o modelo e o motor do PowerPoint não mudam. Onde não há vão entre o nome e o que
vem embaixo, o nome fica um pouco mais baixo para abrir espaço. A prévia usa as mesmas medidas.
"""
from __future__ import annotations

import zlib
from dataclasses import dataclass
from typing import Any

from PIL import Image, ImageDraw

from srstudio.posters.live_preview import _face

TEXT = "PRODUTO PRÓXIMO À VALIDADE"


@dataclass(frozen=True, slots=True)
class Spot:
    """Medidas em milímetros, na página do modelo."""

    page: tuple[float, float]
    band: tuple[float, float, float, float]  # x, y, largura, altura
    name: tuple[float, float, float] | None = None  # onde o nome começa e termina, e onde passa a terminar


BIG, CLUB, TWO = (190.5, 275.17), (150.02, 209.99), (149.36, 199.14)
SPOTS = {  # (modelo, tem limite)
    ("one", False): Spot(BIG, (31.0, 157.0, 140.0, 12.2)),
    ("one", True): Spot(BIG, (31.1, 142.0, 142.9, 11.6), (77.0, 154.0, 140.6)),
    ("two", False): Spot(TWO, (20.0, 79.2, 110.0, 8.6), (48.6, 88.9, 78.0)),
    ("two", True): Spot(TWO, (21.1, 80.0, 110.0, 8.6), (49.4, 89.7, 78.8)),
    ("club", False): Spot(CLUB, (16.0, 99.6, 118.0, 9.6), (50.5, 111.2, 98.3)),
    ("club", True): Spot(CLUB, (16.0, 97.1, 118.0, 9.6), (48.6, 108.8, 95.8)),
    ("wholesale", False): Spot(CLUB, (16.0, 96.6, 118.0, 9.6), (50.5, 104.4, 95.2)),
    ("sale", False): Spot(BIG, (31.0, 127.5, 128.5, 12.2)),
}


def spot_for(model: str, limit: bool) -> Spot:
    return SPOTS.get((model, limit)) or SPOTS[(model, False)]


def _band(width: int, height: int) -> Image.Image:
    image = Image.new("L", (max(1, width), max(1, height)), 0)
    size = max(6, round(height * .56))
    face = _face(False, True, size)
    left, top, right, bottom = face.getbbox(TEXT)
    if right - left > width * .94:
        face = _face(False, True, max(6, int(size * width * .94 / (right - left))))
        left, top, right, bottom = face.getbbox(TEXT)
    ImageDraw.Draw(image).text(((width - right - left) / 2, (height - bottom - top) / 2), TEXT, font=face, fill=255)
    return image


def on_image(image: Image.Image, spot: Spot) -> Image.Image:
    """A mesma faixa na prévia."""
    result = image.convert("RGB")
    kx, ky = image.width / spot.page[0], image.height / spot.page[1]
    if spot.name:
        first, last, new = (round(value * ky) for value in spot.name)
        name = result.crop((0, first, image.width, last)).resize((image.width, new - first), Image.Resampling.LANCZOS)
        result.paste("white", (0, first, image.width, last))
        result.paste(name, (0, first))
    x, y, w, h = spot.band
    result.paste(_band(round(w * kx), round(h * ky)).convert("RGB"), (round(x * kx), round(y * ky)))
    return result


def on_page(page: Any, spot: Spot) -> Any:
    """Devolve uma página nova, com a original inteira dentro: as letras continuam em vetor."""
    from pypdf import PageObject, PdfWriter
    from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject, NumberObject, StreamObject

    page = PdfWriter().add_page(page)  # o pypdf só mexe em página que já tem dono
    if page.rotation:
        page.transfer_rotation_to_content()
    box = page.mediabox
    left, bottom, width, height = float(box.left), float(box.bottom), float(box.width), float(box.height)
    kx, ky = width / spot.page[0], height / spot.page[1]

    form = DecodedStreamObject()
    contents = page.get_contents()
    form.set_data(contents.get_data() if contents is not None else b"")
    form.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Form"),
                 NameObject("/BBox"): ArrayObject([FloatObject(v) for v in (left, bottom, left + width, bottom + height)]),
                 NameObject("/Resources"): page.get("/Resources") or DictionaryObject()})
    if "/Group" in page:  # transparência do PowerPoint
        form[NameObject("/Group")] = page["/Group"]

    x, y, w, h = spot.band
    drawn = _band(round(w * 20), round(h * 20))  # 508 pontos por polegada
    picture = StreamObject()
    picture._data = zlib.compress(drawn.tobytes(), 9)
    picture.update({NameObject("/Type"): NameObject("/XObject"), NameObject("/Subtype"): NameObject("/Image"),
                    NameObject("/Width"): NumberObject(drawn.width), NameObject("/Height"): NumberObject(drawn.height),
                    NameObject("/ColorSpace"): NameObject("/DeviceGray"), NameObject("/BitsPerComponent"): NumberObject(8),
                    NameObject("/Filter"): NameObject("/FlateDecode")})

    def part(first: float, last: float, scale: float = 1.0, start: float | None = None) -> str:
        """Um pedaço da página, de ``first`` a ``last`` mm contados de cima, desenhado a partir de ``start``."""
        start = first if start is None else start
        high = height - start * ky
        tall = (last - first) * ky * scale
        # O ponto que estava em ``first`` vai para ``start``.
        shift = high - (height - first * ky) * scale
        return f"q 0 {high - tall:.4f} {width:.4f} {tall:.4f} re W n 1 0 0 {scale:.6f} {-left:.4f} {shift - bottom * scale:.4f} cm /SRPage Do Q\n"

    if spot.name:
        first, last, new = spot.name
        steps = part(0, first) + part(first, last, (new - first) / (last - first)) + part(last, spot.page[1])
    else:
        steps = part(0, spot.page[1])
    steps += f"q {w * kx:.4f} 0 0 {h * ky:.4f} {x * kx:.4f} {height - (y + h) * ky:.4f} cm /SRBand Do Q\n"

    result = PageObject.create_blank_page(width=width, height=height)
    body = DecodedStreamObject()
    body.set_data(steps.encode("ascii"))
    result[NameObject("/Contents")] = body
    result[NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"): DictionaryObject({
        NameObject("/SRPage"): form, NameObject("/SRBand"): picture})})
    return result


__all__ = ["SPOTS", "TEXT", "Spot", "on_image", "on_page", "spot_for"]
