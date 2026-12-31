#!/usr/bin/env python3
"""Hora da Gelada do Ano Novo: a do Natal, com a logo dourada no lugar da logo com gorro. Refaz fundos, modelos e miniaturas."""
from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parents[1] / "src" / "srstudio" / "assets"
MEMORY = ASSETS / "layout_memory"
OLD, NEW = "hora-da-gelada-natal", "hora-da-gelada-ano-novo"
GOLD = ASSETS / "reference_campaigns" / "ofertas-churrasco-ano-novo-background.webp"
GOLD_BOX = (96, 18, 474, 296)  # a logo inteira, dentro da plaquinha branca
CLEAR = (1106, 16, 1494, 352)  # a logo azul com o gorro, também só em cima do branco
PLACE = (1111, 62)
TUCK = .07


def background(name: str) -> str:
    image = Image.open(MEMORY / "art" / name).convert("RGB")
    ImageDraw.Draw(image).rectangle(CLEAR, fill="white")
    image.paste(Image.open(GOLD).convert("RGB").crop(GOLD_BOX), PLACE)
    made = f"{hashlib.sha256((name + NEW).encode()).hexdigest()[:20]}.webp"
    image.save(MEMORY / "art" / made, "WEBP", quality=92, method=6)
    return made


def promotion_beside_cap(slot: dict) -> None:
    """O preço da promoção sai de cima e fica à esquerda da tampinha, na altura do preço dela."""
    pieces = [plate for plate in slot["plates"] if plate.get("when") == "promo"]
    if not pieces:
        return
    price = slot["integer"]
    cap = max((plate for plate in slot["plates"] if "art" in plate and plate["rect"][0] < price["cx"] < plate["rect"][0] + plate["rect"][2]
               and plate["rect"][1] < price["cy"] < plate["rect"][1] + plate["rect"][3]), key=lambda plate: plate["z"])
    top = min(plate["rect"][1] for plate in pieces)
    right, bottom = (max(plate["rect"][side] + plate["rect"][side + 2] for plate in pieces) for side in (0, 1))
    dx, dy = cap["rect"][0] + cap["rect"][2] * TUCK - right, price["cy"] - (top + bottom) / 2
    cap["z"] = 28  # a beirada da plaquinha entra por baixo da tampinha e por cima da foto
    for order, plate in enumerate(sorted(pieces, key=lambda plate: plate["z"])):
        plate["rect"] = [round(plate["rect"][0] + dx, 2), round(plate["rect"][1] + dy, 2), *plate["rect"][2:]]
        plate["z"] = 25 + order
    seen = dx - cap["rect"][2] * TUCK / 2  # no meio da parte que a tampinha não cobre
    for text in slot["promo"].values():
        text.update(cx=round(text["cx"] + seen, 2), cy=round(text["cy"] + dy, 2), z=27)
        if "box" in text:
            text["box"] = [round(text["box"][0] + seen, 2), text["box"][1]]
    limit = slot.get("limit")
    if limit:  # em pé ao lado da foto, sobe para não ficar embaixo da plaquinha
        limit["cy"] = round(min(limit["cy"], top + dy - 6 - limit["w"] / 2), 2)


def thumbnail(name: str, back: str) -> None:
    """A miniatura do Natal, só com a plaquinha da logo trocada."""
    image = Image.open(MEMORY / "thumbs" / f"{name.replace(NEW, OLD)}.webp").convert("RGB")
    full = Image.open(MEMORY / "art" / back).convert("RGB")
    ratio = image.width / full.width
    box = (round(CLEAR[0] * ratio), 0, round(CLEAR[2] * ratio), round(CLEAR[3] * ratio))
    image.paste(full.resize(image.size, Image.Resampling.LANCZOS).crop(box), box[:2])
    image.save(MEMORY / "thumbs" / f"{name}.webp", "WEBP", quality=88)


def main() -> int:
    path = MEMORY / "memory.json"
    memory = json.loads(path.read_text(encoding="utf-8"))
    memory["campaigns"] = [item for item in memory["campaigns"] if item["id"] != NEW]
    place = next(index for index, item in enumerate(memory["campaigns"]) if item["id"] == OLD)
    made = copy.deepcopy(memory["campaigns"][place])
    made.update(id=NEW, label="Hora da Gelada · Ano Novo")
    backs = {name: background(name) for name in sorted({layout["background"] for layout in made["layouts"]})}
    names = {}
    for layout in made["layouts"]:
        names[layout["id"]] = layout["id"].replace(OLD, NEW)
        layout.update(id=names[layout["id"]], campaign=NEW, ground=NEW, background=backs[layout["background"]])
        thumbnail(layout["id"], layout["background"])
        for slot in layout["slots"]:
            promotion_beside_cap(slot)
    memory["campaigns"].insert(place + 1, made)
    path.write_text(json.dumps(memory, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for name in ("date_plates.json", "date_labels.json"):  # a data fica no mesmo lugar, e o recorte dela não mudou
        file = MEMORY / name
        rows = json.loads(file.read_text(encoding="utf-8"))
        for old, new in names.items():
            rows[new] = copy.deepcopy(rows[old])
            if isinstance(rows[new], dict):
                rows[new]["art"] = backs[rows[new]["art"]]
        body = ",\n".join(f"{json.dumps(key)}:{json.dumps(rows[key], ensure_ascii=False, separators=(',', ':'))}" for key in sorted(rows))
        file.write_text("{" + body + "}\n", encoding="utf-8")
    print(len(names), "modelos,", len(backs), "fundos")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
