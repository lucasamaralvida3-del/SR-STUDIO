#!/usr/bin/env python3
"""Desenha as figuras do tutorial do primeiro acesso, com cartazes, encartes e fotos do próprio programa.

    python tools/build_tutorial_art.py      (grava em assets/brand/tutorial)
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from PIL import Image, ImageDraw, ImageFilter  # noqa: E402

from srstudio.app import shell_look as shell  # noqa: E402
from srstudio.app.look import icon_image, rounded  # noqa: E402
from srstudio.app.notices import _face  # noqa: E402
from srstudio.graphics2.product_bank import find_bank_photo  # noqa: E402
from srstudio.posters import manual  # noqa: E402

W, H = 880, 280
ASSETS = ROOT / "src/srstudio/assets"
WHITE, INK, SOFT = (255, 255, 255, 255), "#152033", "#8C98AA"


def sheet(color: str) -> Image.Image:
    image = Image.new("RGBA", (W, H), color)
    light = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(light)
    draw.ellipse((-160, -260, 420, 260), fill=(255, 255, 255, 34))
    draw.ellipse((560, 90, 1080, 560), fill=(0, 0, 0, 26))
    return Image.alpha_composite(image, light)


def put(page: Image.Image, item: Image.Image, cx: float, cy: float, *, turn: float = 0, radius: int = 8, round_it: bool = True) -> None:
    item = item.convert("RGBA")
    if round_it and item.getchannel("A").getextrema()[0] == 255:  # quem já vem recortado fica como está
        mask = rounded(item.width, item.height, radius, WHITE).getchannel("A")
        item.putalpha(mask)
    if turn:
        item = item.rotate(turn, expand=True, resample=Image.Resampling.BICUBIC)
    x, y = round(cx - item.width / 2), round(cy - item.height / 2)
    shadow = Image.new("RGBA", page.size, (0, 0, 0, 0))
    dark = Image.new("RGBA", item.size, (0, 0, 0, 110))
    dark.putalpha(item.getchannel("A").point(lambda value: value * 100 // 255))
    shadow.paste(dark, (x, y + 8), dark)
    page.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(9)))
    layer = Image.new("RGBA", page.size, (0, 0, 0, 0))
    layer.paste(item, (x, y), item)
    page.alpha_composite(layer)


def poster(model: str, name: str, price: str, height: int = 236, **more) -> Image.Image:
    image = manual.preview(manual.ManualPoster(model, name, "OFERTA ESPECIAL", price, validity="31/12/2026", **more), 420).convert("RGB")
    return image.resize((round(image.width * height / image.height), height), Image.Resampling.LANCZOS)


def flyer(path: str, height: int = 240) -> Image.Image:
    image = Image.open(ASSETS / path).convert("RGB")
    return image.resize((round(image.width * height / image.height), height), Image.Resampling.LANCZOS)


def panel(width: int, height: int) -> tuple[Image.Image, ImageDraw.ImageDraw]:
    image = rounded(width, height, 14, WHITE)
    return image, ImageDraw.Draw(image)


def rows(width: int, height: int, items) -> Image.Image:
    """Uma lista do programa: ícone, texto e um botão ou chave à direita."""
    image, draw = panel(width, height)
    step = (height - 16) / len(items)
    for index, (icon, color, text, right) in enumerate(items):
        y = round(8 + step * index + step / 2)
        tile = shell.solid_tile(icon, color, 34)
        image.alpha_composite(tile, (16, y - 17))
        draw.text((64, y), text, font=_face("body", 21), fill=INK, anchor="lm")
        if right in ("on", "off"):
            image.alpha_composite(rounded(52, 28, 14, (22, 163, 74, 255) if right == "on" else (195, 206, 232, 255)), (width - 70, y - 14))
            left = width - 44 if right == "on" else width - 67
            draw.ellipse((left, y - 11, left + 22, y + 11), fill="white")
        elif right:
            room = round(_face("body", 18).getlength(right)) + 26
            image.alpha_composite(rounded(room, 32, 9, (234, 238, 255, 255)), (width - room - 16, y - 16))
            draw.text((width - 16 - room / 2, y), right, font=_face("body", 18), fill="#2C4BFA", anchor="mm")
        if index:
            draw.line((16, round(8 + step * index), width - 16, round(8 + step * index)), fill="#E8EDF9", width=2)
    return image


def photo(name: str, size: int = 118) -> Image.Image:
    found = find_bank_photo(name)
    assert found, name
    card, _draw = panel(size, size)
    item = Image.open(found["path"]).convert("RGBA")
    item.thumbnail((size - 22, size - 22), Image.Resampling.LANCZOS)
    card.alpha_composite(item, ((size - item.width) // 2, (size - item.height) // 2))
    return card


def build() -> dict[str, Image.Image]:
    made: dict[str, Image.Image] = {}
    page = made["promocoes"] = sheet(shell.TONES["Promoções"])
    put(page, poster("one", "CAFÉ 500G", "14,99"), 232, 146, turn=5)
    put(page, poster("two", "ARROZ 5KG", "24,90", second="21,90"), 440, 140)
    put(page, poster("club", "AZEITE 500ML", "31,90"), 648, 146, turn=-5)
    page = made["atacado"] = sheet(shell.TONES["Atacado"])
    put(page, poster("wholesale", "LEITE 1L", "4,99", second="4,49", quantity="12"), 300, 142, turn=3)
    put(page, rows(330, 150, (("precos", "#7C3AED", "Varejo", "R$ 4,99"), ("atacado", "#7C3AED", "Leve 12 ou mais", "R$ 4,49"))), 590, 140)
    page = made["montador"] = sheet(shell.TONES["Montador"])
    note, draw = panel(250, 214)
    for index, text in enumerate(("Maionese 500gr", "Arroz 5K", "Café 500gr", "Leite cond. 395gr")):
        draw.line((18, 50 + index * 46, 232, 50 + index * 46), fill=(195, 206, 232, 255), width=2)
        draw.text((22, 44 + index * 46), text, font=_face("body", 20), fill=INK, anchor="ls")
    put(page, note, 210, 140, turn=4)
    put(page, rows(420, 216, (("certo", "#0E7490", "Maionese 500g", "R$ 7,99"), ("certo", "#0E7490", "Arroz 5kg", "R$ 24,90"), ("aviso", "#DC2626", "Café 500g", "Abaixo do custo"))), 590, 140)
    page = made["cartaz-manual"] = sheet(shell.TONES["Cartaz manual"])
    form, draw = panel(360, 214)
    for index, (label, value) in enumerate((("Nome do produto", "PICANHA KG"), ("Preço", "59,90"), ("Validade", "31/12/2026"))):
        y = 14 + index * 64
        draw.text((18, y), label, font=_face("body", 16), fill=SOFT)
        form.alpha_composite(rounded(324, 32, 7, (247, 249, 255, 255), (195, 206, 232, 255)), (18, y + 22))
        draw.text((30, y + 38), value, font=_face("body", 19), fill=INK, anchor="lm")
    put(page, form, 300, 140)
    put(page, poster("one", "PICANHA", "59,90", unit="KG"), 616, 142, turn=-3)
    page = made["verduras"] = sheet(shell.TONES["Verduras"])
    put(page, rows(380, 216, (("certo", "#4D7C0F", "Vagem", "R$ 14,78"), ("certo", "#4D7C0F", "Jiló", "R$ 8,99"), ("certo", "#4D7C0F", "Pimentão verde", "R$ 7,98"))), 310, 140)
    put(page, poster("half", "VAGEM", "14,78", unit="KG", below_name="JILÓ", below_price="8,99"), 630, 142, turn=-3)
    page = made["scanntech"] = sheet(shell.TONES["Scanntech"])
    put(page, rows(400, 216, (("certo", "#4338CA", "Cerveja 18x350ml", "R$ 2,99"), ("certo", "#4338CA", "Refrigerante 2L", "R$ 7,49"), ("aviso", "#EA580C", "Energético", "Confira"))), 310, 140)
    put(page, poster("one", "REFRIGERANTE 2L", "7,49", limit="6"), 640, 142, turn=-3)
    page = made["clube"] = sheet(shell.TONES["Clube SR"])
    put(page, rows(430, 216, (("certo", "#BE185D", "Amaciante 1L", "11 códigos"), ("certo", "#BE185D", "Sabonete 85g", "8 códigos"), ("certo", "#BE185D", "Refrigerante 2L", "1 código"))), 330, 140)
    when, draw = panel(220, 214)
    for index, (label, value) in enumerate((("Começa", "01/01 05:30"), ("Termina", "05/01 23:59"))):
        draw.text((20, 18 + index * 94), label, font=_face("body", 18), fill=SOFT)
        when.alpha_composite(rounded(180, 42, 8, (247, 249, 255, 255), (195, 206, 232, 255)), (20, 46 + index * 94))
        draw.text((34, 67 + index * 94), value, font=_face("body", 22), fill=INK, anchor="lm")
    put(page, when, 700, 140, turn=-3)
    page = made["inicio"] = sheet(shell.TONES["Início"])
    for index, (day, text, state) in enumerate((("Terça", "Terça Verde", "Pronto"), ("Quarta", "Quarta Café", "Pronto"), ("Quinta", "Quinta Filé", "Hoje"), ("Sexta", "Fim de Semana", "Fazer"))):
        box, draw = panel(178, 150)
        draw.text((16, 16), day, font=_face("body", 17), fill=SOFT)
        draw.text((16, 44), text, font=_face("body", 21), fill=INK)
        color = {"Pronto": (22, 163, 74, 255), "Hoje": (44, 75, 250, 255), "Fazer": (234, 88, 12, 255)}[state]
        room = round(_face("body", 17).getlength(state)) + 24
        box.alpha_composite(rounded(room, 30, 8, color), (16, 98))
        draw.text((16 + room / 2, 113), state, font=_face("body", 17), fill="white", anchor="mm")
        put(page, box, 140 + index * 200, 140)
    page = made["estudio"] = sheet(shell.TONES["Encartes Studio"])
    for name, x, turn in (("volta-as-aulas-1", 214, 6), ("pescados-1", 364, 2), ("limpeza-1", 516, -2), ("pascoa-1", 666, -6)):
        put(page, flyer(f"layout_memory/thumbs/{name}.webp", 200), x, 142, turn=turn)
    page = made["biblioteca"] = sheet(shell.TONES["Biblioteca"])
    for index, name in enumerate(("RED BULL 250ML LT", "BATATA PRINGLES 109G", "SALAMINHO ITALIANO SADIA 275G", "LÁPIS DE COR STARSCHOOL 12 CORES", "FEIJÃO CARIOCA VASCONCELOS 1KG")):
        put(page, photo(name, 140), 128 + index * 156, 140)
    page = made["central"] = sheet(shell.TONES["Central 5.0"])
    put(page, rows(520, 216, (("aviso", "#EA580C", "3 produtos sem foto", "Resolver"), ("promocao", "#E5322D", "Promoção vence hoje", "Ver"), ("precos", "#0EA5A4", "Café 500g", "R$ 14,99"))), 440, 140)
    page = made["configuracoes"] = sheet(shell.TONES["Configurações"])
    put(page, rows(520, 216, (("ajustes", "#2C4BFA", "Modo noturno", "off"), ("conferir", "#7C3AED", "Som dos avisos", "on"), ("salvar" if icon_image("salvar", "#FFFFFF", 20) else "exportar", "#16A34A", "Cópia de segurança", "on"))), 440, 140)
    page = made["celular"] = sheet("#7C3AED")
    phone = rounded(138, 236, 24, (11, 28, 63, 255))
    phone.alpha_composite(rounded(122, 206, 14, WHITE), (8, 15))
    small = poster("one", "CAFÉ 500G", "14,99", 150).convert("RGBA")
    phone.alpha_composite(small, ((138 - small.width) // 2, 28))
    phone.alpha_composite(rounded(96, 24, 8, (124, 58, 237, 255)), (21, 188))
    ImageDraw.Draw(phone).text((69, 200), "Pedir", font=_face("body", 15), fill="white", anchor="mm")
    put(page, phone, 250, 142, round_it=False)
    put(page, rows(400, 130, (("celular", "#7C3AED", "Café 500g", "Aprovar"), ("celular", "#7C3AED", "Arroz 5kg", "Aprovar"))), 580, 140)
    page = made["boas-vindas"] = sheet(shell.NAVY)
    logo = shell.logo_square(92)
    face = _face("title", 44)
    ImageDraw.Draw(logo).text((46, 45), "SR", font=face, fill="white", anchor="mm")
    put(page, logo, 236, 104, round_it=False)
    page.alpha_composite(shell.title_image("SR STUDIO", 74), (306, 58))
    ImageDraw.Draw(page).text((308, 146), "Cartazes, encartes e ofertas do dia", font=_face("body", 24), fill=shell.TEXT_SOFT)
    for index, (icon, color) in enumerate(shell.OPENING_TILES):
        put(page, shell.solid_tile(icon, color, 52), 236 + index * 68, 222, round_it=False)
    page = made["perfil"] = sheet(shell.LOGO_BLUE)
    put(page, rows(480, 216, (("conferir", "#2C4BFA", "Trocar minha senha", ""), ("varinha", "#DB2777", "Ver o tutorial", ""), ("inicio", "#64748B", "Trocar de usuário", ""))), 440, 140)
    return made


def main() -> int:
    folder = ASSETS / "brand" / "tutorial"
    folder.mkdir(parents=True, exist_ok=True)
    for name, image in build().items():
        image.convert("RGB").save(folder / f"{name}.webp", quality=90, method=6)
        print(name, (folder / f"{name}.webp").stat().st_size // 1024, "KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
