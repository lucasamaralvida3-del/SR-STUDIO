"""Miniaturas dos encartes para o aplicativo do celular: python tools/build_phone_themes.py PASTA_ASSETS/encartes"""
from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

from PIL import Image

from srstudio.graphics2.flyer_themes import flyer_themes

WIDE, TALL = 200, 250


def _open(url: str) -> Image.Image:
    return Image.open(unquote(urlsplit(url).path)).convert("RGBA")


def main(folder: str) -> None:
    target = Path(folder)
    target.mkdir(parents=True, exist_ok=True)
    for row in flyer_themes():
        if row["tag"] == "Seu":
            continue
        made = _open(row["picture"]).resize((WIDE, TALL), Image.LANCZOS)
        if row["seal"]:
            x, y, w, h = row["box"]
            seal = _open(row["seal"]).resize((max(1, round(w * WIDE)), max(1, round(h * TALL))), Image.LANCZOS)
            made.alpha_composite(seal, (max(0, round(x * WIDE)), max(0, round(y * TALL))))
        made.convert("RGB").save(target / f"{row['id']}.webp", quality=72, method=6)


if __name__ == "__main__":
    main(sys.argv[1])
