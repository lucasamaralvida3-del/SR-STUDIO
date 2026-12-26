#!/usr/bin/env python3
"""Desenha as figuras do tutorial do Estúdio de Encartes, com encartes e fotos do próprio programa.

    python tools/build_studio_tutorial_art.py      (grava em graphics2/qml/tutorial)
"""
from __future__ import annotations

from build_tutorial_art import ASSETS, INK, ROOT, SOFT, WHITE, _face, find_bank_photo, flyer, panel, photo, put, rounded, rows, sheet, shell
from PIL import Image, ImageDraw

THUMBS = "layout_memory/thumbs"


def thumb(name: str, height: int = 200) -> Image.Image:
    return flyer(f"{THUMBS}/{name}.webp", height)


def button(text: str, color: str, *, size: int = 24, height: int = 52) -> Image.Image:
    face = _face("body", size)
    width = round(face.getlength(text)) + 44
    image = rounded(width, height, 12, (*(int(color[i:i + 2], 16) for i in (1, 3, 5)), 255))
    ImageDraw.Draw(image).text((width / 2, height / 2), text, font=face, fill="white", anchor="mm")
    return image


def arrow(page: Image.Image, x: int, y: int = 140) -> None:
    ImageDraw.Draw(page).polygon(((x - 13, y - 20), (x - 13, y + 20), (x + 15, y)), fill="white")


def pointer(page: Image.Image, x: int, y: int) -> None:
    shape = Image.new("RGBA", (120, 160), (0, 0, 0, 0))
    points = [(12, 8), (12, 116), (38, 92), (56, 134), (76, 126), (58, 84), (94, 84)]
    draw = ImageDraw.Draw(shape)
    draw.polygon(points, fill="white")
    draw.line([*points, points[0]], fill=INK, width=9, joint="curve")
    page.alpha_composite(shape.resize((45, 60), Image.Resampling.LANCZOS), (x, y))


def products(width: int, height: int, items) -> Image.Image:
    """A lista de produtos: foto, nome, preço e a faixa verde ou laranja."""
    image, draw = panel(width, height)
    step = (height - 12) / len(items)
    for index, (name, text, price, placed) in enumerate(items):
        top = round(6 + step * index)
        middle = round(top + step / 2)
        image.alpha_composite(rounded(6, round(step) - 18, 3, (22, 163, 74, 255) if placed else (245, 158, 11, 255)), (12, top + 9))
        item = Image.open(find_bank_photo(name)["path"]).convert("RGBA")
        item.thumbnail((48, round(step) - 14), Image.Resampling.LANCZOS)
        image.alpha_composite(item, (54 - item.width // 2, middle - item.height // 2))
        draw.text((92, middle), text, font=_face("body", 21), fill=INK, anchor="lm")
        draw.text((width - 18, middle), price, font=_face("body", 22), fill="#E5322D", anchor="rm")
    return image


def group(title: str, color: str, names) -> Image.Image:
    """Uma página só com um setor."""
    image, draw = panel(210, 212)
    draw.rounded_rectangle((0, 0, 210, 60), 14, fill=color)
    draw.rectangle((0, 30, 210, 46), fill=color)
    draw.rectangle((0, 46, 210, 60), fill="white")
    draw.text((105, 23), title, font=_face("body", 23), fill="white", anchor="mm")
    for index, name in enumerate(names):
        item = Image.open(find_bank_photo(name)["path"]).convert("RGBA")
        item.thumbnail((84, 66), Image.Resampling.LANCZOS)
        cx, cy = 56 + index % 2 * 98, 88 + index // 2 * 78
        image.alpha_composite(item, (cx - item.width // 2, cy - item.height // 2))
    return image


def choices(items, chosen: int, color: str, width: int = 150) -> Image.Image:
    image = Image.new("RGBA", (len(items) * (width + 14) - 14, 108), (0, 0, 0, 0))
    for index, (title, detail) in enumerate(items):
        box, draw = panel(width, 108)
        if index == chosen:
            draw.rounded_rectangle((2, 2, width - 3, 105), 13, outline=color, width=5)
        draw.text((width / 2, 42), title, font=_face("title", 32), fill=INK, anchor="mm")
        draw.text((width / 2, 78), detail, font=_face("body", 18), fill=SOFT, anchor="mm")
        image.alpha_composite(box, (index * (width + 14), 0))
    return image


def ready_text(text: str, ground: str, color: str, width: int = 210) -> Image.Image:
    image = rounded(width, 74, 12, (*(int(ground[i:i + 2], 16) for i in (1, 3, 5)), 255))
    ImageDraw.Draw(image).text((width / 2, 37), text, font=_face("title", 34), fill=color, anchor="mm")
    return image


def build() -> dict[str, Image.Image]:
    made: dict[str, Image.Image] = {}
    goods = (("ARROZ PATOSUL 5KG", "Arroz 5kg", "24,90", True), ("CAFÉ 3 CORAÇÕES 500G", "Café 500g", "14,99", True), ("COCA COLA 2L", "Refrigerante 2L", "9,99", False))

    page = made["boas-vindas"] = sheet(shell.NAVY)
    put(page, products(270, 176, goods), 186, 140)
    arrow(page, 356)
    put(page, thumb("volta-as-aulas-1", 210), 470, 140)
    arrow(page, 584)
    phone = rounded(132, 232, 24, (44, 75, 250, 255))
    phone.alpha_composite(rounded(116, 202, 14, WHITE), (8, 15))
    small = thumb("volta-as-aulas-1", 136).convert("RGBA")
    phone.alpha_composite(small, ((132 - small.width) // 2, 28))
    phone.alpha_composite(rounded(92, 26, 8, (22, 163, 74, 255)), (20, 178))
    ImageDraw.Draw(phone).text((66, 191), "Divulgar", font=_face("body", 16), fill="white", anchor="mm")
    put(page, phone, 702, 140, round_it=False)

    page = made["planilha"] = sheet("#2C4BFA")
    table, draw = panel(300, 196)
    draw.rounded_rectangle((0, 0, 299, 40), 14, fill="#16A34A")
    draw.rectangle((0, 24, 299, 40), fill="#16A34A")
    draw.text((18, 20), "Planilha", font=_face("body", 21), fill="white", anchor="lm")
    for index, (_name, text, price, _placed) in enumerate(goods):
        y = 66 + index * 50
        draw.text((18, y), text, font=_face("body", 20), fill=INK, anchor="lm")
        draw.text((282, y), price, font=_face("body", 20), fill=INK, anchor="rm")
        draw.line((0, y + 25, 300, y + 25), fill="#DCE5F1", width=2)
    draw.line((206, 40, 206, 196), fill="#DCE5F1", width=2)
    put(page, table, 218, 140)
    arrow(page, 424)
    put(page, products(330, 206, goods), 642, 140)

    page = made["gerar"] = sheet("#7C3AED")
    put(page, button("Montar automaticamente", "#2C4BFA"), 190, 140)
    arrow(page, 372)
    for name, x, turn in (("limpeza-1", 482, 5), ("terca-verde-hortifruti-1", 616, 0), ("quinta-do-file-1", 750, -5)):
        put(page, thumb(name, 190), x, 142, turn=turn)

    page = made["categoria"] = sheet("#0D9488")
    for index, (title, color, names) in enumerate((
            ("Cesta básica", "#EA580C", ("ARROZ PATOSUL 5KG", "FEIJÃO CARIOCA VASCONCELOS 1KG", "ÓLEO ABC PET 900ML", "AÇÚCAR DELTA 5KG")),
            ("Limpeza", "#2C4BFA", ("DETERGENTE YPÊ 500ML", "SABÃO EM PÓ BRILHANTE 2,2KG", "AMACIANTE DOWNY 1L", "ÁGUA SANITÁRIA QBOA 2L")),
            ("Bebidas", "#E5322D", ("RED BULL 250ML LT", "CERVEJA HEINEKEN 330ML", "COCA COLA 2L", "SUCO DE UVA AURORA TINTO GARRAFA 1,5L")))):
        put(page, group(title, color, names), 190 + index * 250, 140, round_it=False)

    page = made["ajustar"] = sheet("#0EA5A4")
    card, draw = panel(330, 206)
    item = Image.open(find_bank_photo("RED BULL 250ML LT")["path"]).convert("RGBA")
    item.thumbnail((120, 176), Image.Resampling.LANCZOS)
    card.alpha_composite(item, (76 - item.width // 2, 103 - item.height // 2))
    draw.text((150, 46), "Red Bull 250ml", font=_face("body", 24), fill=INK, anchor="lm")
    draw.rounded_rectangle((148, 76, 306, 168), 14, fill="#E5322D")
    draw.text((227, 122), "7,99", font=_face("title", 58), fill="white", anchor="mm")
    put(page, card, 290, 140)
    draw = ImageDraw.Draw(page)
    left, top, right, bottom = 118, 30, 462, 250
    draw.rectangle((left, top, right, bottom), outline="white", width=4)
    for x in (left, (left + right) // 2, right):
        for y in (top, (top + bottom) // 2, bottom):
            if (x, y) != ((left + right) // 2, (top + bottom) // 2):
                draw.rectangle((x - 8, y - 8, x + 8, y + 8), fill="white", outline="#2C4BFA", width=3)
    pointer(page, 420, 170)
    put(page, rows(280, 190, (("foto", "#7C3AED", "Trocar foto", ""), ("ajustes", "#2C4BFA", "Mudar nome", ""), ("precos", "#16A34A", "Mudar preço", ""))), 650, 140)

    page = made["paginas"] = sheet("#4F46E5")
    for index, name in enumerate(("muito-economia-1", "muito-economia-2", "muito-economia-3", "muito-economia-4")):
        put(page, thumb(name, 176), 150 + index * 160, 140)
        if index == 1:
            ImageDraw.Draw(page).rounded_rectangle((150 + 160 - 78, 44, 150 + 160 + 78, 236), 12, outline="white", width=6)
    plus = rounded(96, 176, 12, (255, 255, 255, 60))
    ImageDraw.Draw(plus).text((48, 88), "+", font=_face("title", 80), fill="white", anchor="mm")
    page.alpha_composite(plus, (740, 52))

    page = made["conferir"] = sheet("#16A34A")
    put(page, rows(560, 216, (("certo", "#16A34A", "18 de 20 preços iguais à planilha", ""), ("aviso", "#EA580C", "Café 500g com preço diferente", "Corrigir"), ("foto", "#7C3AED", "Sabão em pó sem foto", "Ver"))), 440, 140)

    page = made["exportar"] = sheet("#EA580C")
    put(page, choices((("JPG", "WhatsApp"), ("PNG", "Sem perda"), ("PDF", "Imprimir"), ("TV", "Painel"), ("Vídeo", "Animado")), 0, "#2C4BFA", 136), 440, 96, round_it=False)
    put(page, button("Compartilhar com o app", "#2C4BFA"), 440, 212, round_it=False)

    page = made["mudou"] = sheet("#0F9D63")
    change, draw = panel(560, 206)
    for index, (name, before, after) in enumerate((("Arroz 5kg", "24,90", "22,90"), ("Café 500g", "14,99", "16,99"), ("Refrigerante 2L", "9,99", "8,99"))):
        y = 40 + index * 63
        draw.text((24, y), name, font=_face("body", 24), fill=INK, anchor="lm")
        draw.text((330, y), before, font=_face("body", 24), fill=SOFT, anchor="lm")
        draw.line((324, y, 394, y), fill=SOFT, width=2)
        draw.polygon(((416, y - 8), (416, y + 8), (430, y)), fill="#0F9D63")
        draw.text((536, y), after, font=_face("title", 32), fill="#0F9D63", anchor="rm")
        if index:
            draw.line((16, y - 32, 544, y - 32), fill="#E8EDF9", width=2)
    put(page, change, 440, 140)

    page = made["pedir"] = sheet("#DB2777")
    talk, draw = panel(540, 84)
    draw.text((28, 42), "Destaca a picanha e muda o fundo", font=_face("body", 28), fill=INK, anchor="lm")
    talk.alpha_composite(shell.solid_tile("varinha", "#9333EA", 52), (472, 16))
    put(page, talk, 440, 100)
    put(page, button("Pronto!", "#16A34A"), 440, 202, round_it=False)

    page = made["layouts"] = sheet("#0D9488")
    for index, spots in enumerate((((10, 10, 126, 76), (10, 84, 64, 150), (72, 84, 126, 150)), ((10, 10, 64, 76), (72, 10, 126, 76), (10, 84, 64, 150), (72, 84, 126, 150)),
                                   ((10, 10, 126, 54), (10, 62, 126, 104), (10, 112, 126, 150)), ((10, 10, 126, 100), (10, 108, 126, 150)))):
        box, draw = panel(136, 172)
        for spot in spots:
            draw.rounded_rectangle(spot, 7, fill="#CFEDE9")
            draw.rounded_rectangle((spot[2] - 34, spot[3] - 18, spot[2] - 6, spot[3] - 6), 5, fill="#E5322D")
        put(page, box, 170 + index * 180, 140)

    page = made["fundos"] = sheet("#16A34A")
    for index, name in enumerate(("terca-verde", "quarta-cafe", "ofertas-limpeza", "ofertas-especiais", "ofertas-churrasco")):
        put(page, flyer(f"reference_campaigns/thumb-{name}-background.webp", 188), 116 + index * 162, 140)

    page = made["texto"] = sheet("#EA6A0C")
    for index, (text, ground, color) in enumerate((("SÓ HOJE", "#E5322D", "white"), ("OFERTA", "#FACC15", INK), ("LEVE 3 PAGUE 2", "#0B1C3F", "white"),
                                                    ("IMPERDÍVEL", "#FFFFFF", "#E5322D"), ("NOVIDADE", "#7C3AED", "white"), ("ÚLTIMO DIA", "#16A34A", "white"))):
        put(page, ready_text(text, ground, color), 200 + index % 3 * 240, 92 + index // 3 * 98, round_it=False)

    page = made["projeto"] = sheet("#D08700")
    put(page, rows(520, 216, (("projeto", "#D08700", "Salvar", "Ctrl+S"), ("encartes", "#2C4BFA", "Abrir encarte salvo", ""), ("planilha", "#16A34A", "Importar planilha", ""))), 440, 140)

    page = made["tv"] = sheet("#DC2626")
    screen = Image.open(ASSETS / "tv_commercial/corredor.webp").convert("RGB").resize((690, 180), Image.Resampling.LANCZOS)
    for index in range(3):
        tv = rounded(226, 150, 10, (11, 20, 40, 255))
        piece = screen.crop((index * 230, 20, index * 230 + 210, 154))
        tv.paste(piece, (8, 8))
        name = ("RED BULL 250ML LT", "BATATA PRINGLES 109G", "FEIJÃO CARIOCA VASCONCELOS 1KG")[index]
        box = photo(name, 96)
        tv.alpha_composite(box, (20, 28))
        price = rounded(78, 50, 10, (229, 50, 45, 255))
        ImageDraw.Draw(price).text((39, 25), ("7,99", "12,90", "6,49")[index], font=_face("title", 30), fill="white", anchor="mm")
        tv.alpha_composite(price, (128, 52))
        put(page, tv, 212 + index * 228, 140, round_it=False)

    page = made["ajuda"] = sheet("#2C4BFA")
    put(page, rows(520, 216, (("planilha", "#2C4BFA", "Traga a planilha", ""), ("varinha", "#7C3AED", "Monte o encarte", ""), ("exportar", "#EA580C", "Exporte", ""))), 440, 140)
    return made


def main() -> int:
    folder = ROOT / "src/srstudio/graphics2/qml/tutorial"
    folder.mkdir(parents=True, exist_ok=True)
    for name, image in build().items():
        # Os cantos de cima acompanham os do cartão.
        image.putalpha(rounded(image.width, image.height + 60, 36, WHITE).getchannel("A").crop((0, 0, image.width, image.height)))
        image.save(folder / f"{name}.webp", quality=90, method=6)
    print(len(list(folder.glob("*.webp"))), "figuras,", sum(path.stat().st_size for path in folder.glob("*.webp")) // 1024, "KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
