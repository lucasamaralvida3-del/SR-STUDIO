#!/usr/bin/env python3
"""Confere, no Windows, se o leitor de texto do sistema lê uma lista impressa (Beta 2.0). Só informa: há Windows sem o pacote de idioma."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def main() -> int:
    from PIL import Image, ImageDraw, ImageFont

    from srstudio.importers.photo_list import read_photo

    page = Image.new("RGB", (1400, 700), "white")
    letter = ImageFont.truetype(str(ROOT / "src/srstudio/assets/fonts/RobotoCondensed-Regular.ttf"), 64)
    lines = ("ARROZ VASCONCELOS 5KG", "MAIONESE HELLMANNS 500G", "CAFE PILAO 500G")
    for index, text in enumerate(lines):
        ImageDraw.Draw(page).text((80, 80 + index * 150), text, font=letter, fill="black")
    path = ROOT / "review" / "ocr.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    page.save(path)
    reading = read_photo(path)
    print(f"::notice title=Leitor do Windows::{reading.items}")
    return 0 if sum(any(word in item.upper() for item in reading.items) for word in ("ARROZ", "MAIONESE", "CAFE")) == 3 else 1


if __name__ == "__main__":
    raise SystemExit(main())
