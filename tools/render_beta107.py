#!/usr/bin/env python3
"""O que o celular pede e este PC faz: encarte inteiro a partir da planilha e foto de produto sem o fundo."""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src")]
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, required=True)
    root = parser.parse_args().output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    for key in ("APPDATA", "LOCALAPPDATA", "HOME", "USERPROFILE"):
        os.environ[key] = str(root / "casa107")
    from openpyxl import Workbook
    from PIL import Image, ImageDraw, ImageFilter
    from PySide6.QtGui import QGuiApplication

    from srstudio.graphics2 import mobile_job, photo_engine, product_bank
    from srstudio.graphics2.export_center import export_images
    from srstudio.graphics2.product_categories import category_of_name
    _app = QGuiApplication.instance() or QGuiApplication(["beta107"])
    failures: list[str] = []
    names = [item["name"] for item in json.loads((product_bank.bank_root() / "index.json").read_text(encoding="utf-8"))["items"]]
    rows = [name for name in names if category_of_name(name) in ("hortifruti", "acougue")][:22]

    # A planilha como chega pelo WhatsApp: título com a data, códigos e dois preços.
    book = Workbook()
    sheet = book.active
    sheet.append(["OFERTA TERÇA VERDE SANJU 15/12/2026"])
    sheet.append(["codigos", "ENTRADA", "PRODUTO", "VENDA", "PROMOÇÃO"])
    for number, name in enumerate(rows):
        sheet.append([1000 + number, "KG", name, round(9.9 + number * .7, 2), round(6.49 + number * .5, 2)])
    book.save(root / "planilha.xlsx")
    for campaign in ("terca-verde", "auto"):
        document, note = mobile_job.build_flyer(root / "planilha.xlsx", {"campaign_id": campaign, "city": "santa-juliana"})
        placed = sum(1 for page in document.pages for slot in page.slots.values() if slot.product_id)
        print(campaign, len(document.pages), "páginas,", placed, "produtos.", note)
        if placed != len(rows):
            failures.append(f"{campaign}: {placed} de {len(rows)} produtos")
        if campaign == "terca-verde":
            _out, reports = export_images(document, root / "export", image_format="png", quality_name="alta")
            for index, report in enumerate(reports):
                Image.open(report.output).convert("RGB").save(root / f"pedido-encarte-{index + 1}.png")

    # Foto "do celular": o produto do banco sobre uma mesa com sombra e luz torta.
    item = product_bank.find_bank_photo(rows[0])
    product = Image.open(item["path"]).convert("RGBA")
    scale = 1000 / max(product.size)  # no celular o produto enche a foto
    product = product.resize((round(product.width * scale), round(product.height * scale)), Image.LANCZOS)
    table = Image.new("RGB", (1500, 2000), (182, 160, 128))
    pen = ImageDraw.Draw(table)
    for y in range(0, 2000, 90):
        pen.line((0, y, 1500, y + 40), fill=(170, 146, 112), width=14)
    table = table.filter(ImageFilter.GaussianBlur(3))
    shade = Image.new("L", table.size, 0)
    ImageDraw.Draw(shade).ellipse((300, 1250, 1200, 1550), fill=120)
    table.paste((70, 55, 40), mask=shade.filter(ImageFilter.GaussianBlur(40)))
    table.paste(product, ((1500 - product.width) // 2, 1450 - product.height), product)
    table = table.point(lambda v: int(v * .82))
    table.save(root / "foto-do-celular.jpg", quality=88)
    made, said = mobile_job.cut_out(root / "foto-do-celular.jpg", root / "fotos")
    print("foto:", said, made)
    with Image.open(made) as cut:
        board = Image.new("RGB", (cut.width + 40, cut.height + 40), "white")
        squares = ImageDraw.Draw(board)
        for y in range(0, board.height, 24):
            for x in range(0, board.width, 24):
                if (x + y) // 24 % 2:
                    squares.rectangle((x, y, x + 23, y + 23), fill=(225, 225, 225))
        board.paste(cut, (20, 20), cut if cut.mode == "RGBA" else None)
        board.save(root / "pedido-foto-recortada.png")
        if photo_engine.available() and (cut.mode != "RGBA" or cut.getpixel((1, 1))[3] > 40):
            failures.append("o fundo da foto não saiu")
    print("falhas:", failures)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
