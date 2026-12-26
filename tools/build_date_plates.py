"""Mede, em cada arte de encarte, a etiqueta da validade e o espaço livre para a data crescer.

Gera ``assets/layout_memory/date_plates.json``. Rode de novo quando entrar arte nova:
    python tools/build_date_plates.py
"""
from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from srstudio.graphics2 import layout_memory as memory  # noqa: E402
from srstudio.graphics2 import reference_flyers as ref  # noqa: E402

WIDTH, HEIGHT, MIDDLE = 480, 240, 120
SAFE = 8.0  # distância das ofertas
EDGE = 3.0  # distância da borda da página
RINGS = {"reveillon-ofertas": "#FFBE00", "natal-de-ofertas": "#EAC14A"}  # etiqueta com filete colorido
UNLABELED = ("bateu-a-fome",)  # sem a palavra "Validade" em cima e com as ofertas logo embaixo: cresce para cima


def flat(background: Path, overlays=()) -> np.ndarray:
    page = Image.open(background).convert("RGBA").resize((1080, 1350), Image.LANCZOS)
    for path, (x, y, width, height) in overlays:
        art = Image.open(path).convert("RGBA").resize((max(1, round(width)), max(1, round(height))), Image.LANCZOS)
        left, top = round(x), round(y)
        page.alpha_composite(art.crop((max(0, -left), max(0, -top), art.width, art.height)), (max(0, left), max(0, top)))
    return np.asarray(page.convert("RGB"))


def upright(image: np.ndarray, cx: float, cy: float, rotation: float) -> np.ndarray:
    """Recorte em volta da data, girado para ela ficar na horizontal."""
    matrix = cv2.getRotationMatrix2D((cx, cy), rotation, 1)
    matrix[0, 2] += WIDTH / 2 - cx
    matrix[1, 2] += MIDDLE - cy
    return cv2.warpAffine(image, matrix, (WIDTH, HEIGHT))


def tag(crop: np.ndarray) -> tuple[list[float], str] | None:
    """Etiqueta lisa atrás da data: (esquerda, topo, largura, altura) em relação ao centro da data."""
    middle = WIDTH // 2
    seed = np.median(crop[MIDDLE - 3:MIDDLE + 4, middle - 20:middle + 21].reshape(-1, 3), 0)
    for tolerance in (26, 18, 12, 8, 5):
        mask = (np.abs(crop.astype(int) - seed).max(2) < tolerance).astype(np.uint8)
        _count, labels, stats, _centers = cv2.connectedComponentsWithStats(mask, connectivity=4)
        found = [index for index in np.bincount(labels[MIDDLE - 3:MIDDLE + 4, middle - 20:middle + 21].ravel()).argsort()[::-1] if index]
        if not found:
            continue
        x, y, width, height, area = stats[found[0]]
        if 80 <= width <= 330 and 10 <= height <= 60 and area / (width * height) > .8:
            return [float(x - middle), float(y - MIDDLE), float(width), float(height)], "#%02X%02X%02X" % tuple(int(v) for v in seed)
    return None


def room(cx: float, cy: float, rotation: float, start: float, half: float, way: int, blocks) -> float:
    """Quanto dá para andar a partir de ``start`` sem encostar na borda da página nem em uma oferta."""
    angle = math.radians(rotation)

    def at(along: float, across: float) -> tuple[float, float]:
        return cx + along * math.cos(angle) - across * math.sin(angle), cy + along * math.sin(angle) + across * math.cos(angle)

    def inside(point, block) -> bool:
        return block[0] <= point[0] <= block[0] + block[2] and block[1] <= point[1] <= block[1] + block[3]

    marks = (-half, -half / 2, 0, half / 2, half)
    # Moldura de foto que já passava por trás da data no original não conta como obstáculo.
    blocks = [block for block in blocks if not any(inside(at(along, start), block) for along in marks)]
    for step in range(1, 80):
        for along in marks:
            x, y = at(along, start + way * (step + EDGE))
            if not (0 <= x <= 1080 and 0 <= y <= 1350) or any(inside(at(along, start + way * (step + SAFE)), block) for block in blocks):
                return float(step - 1)
    return 80.0


def ring(crop: np.ndarray, top: float) -> bool:
    """Algumas etiquetas têm um filete branco em volta."""
    middle, row = WIDTH // 2, MIDDLE + int(top)
    line, inner = (np.median(crop[y, middle - 40:middle + 41], 0).min() for y in (row - 2, row + 6))
    return bool(line > 215 and inner < 200)


def measure(image: np.ndarray, cx: float, cy: float, rotation: float, width: float, height: float, blocks) -> dict:
    crop = upright(image, cx, cy, rotation)
    found = tag(crop)
    if found is None:  # a data fica solta, em cima da palavra "Validade": cresce para longe dela
        behind = crop[MIDDLE - 20:MIDDLE + 4, WIDTH // 2 - 90:WIDTH // 2 + 91].reshape(-1, 3)
        ground = np.median(behind, 0)
        flat_ground = (np.abs(behind - ground).max(1) < 40).mean() > .8  # foto atrás: a cor da arte fica
        return {"foot": round(height / 2 - 2, 1), "width": round(width, 1), "room": room(cx, cy, rotation, height / 2, width / 2, -1, blocks),
                **({"color": "#%02X%02X%02X" % tuple(int(v) for v in ground)} if flat_ground else {})}
    (left, top, wide, tall), color = found
    return {"box": [round(v, 1) for v in (left, top, wide, tall)], "color": color,
            "room": room(cx, cy, rotation, top, wide / 2, 1, blocks), **({"ring": "#FFFFFF"} if ring(crop, top) else {})}


def main() -> None:
    result: dict[str, list[dict]] = {}
    for record in ref.reference_campaign_assets():
        if record["kind"] == "background":
            own = record.get("date")
            if own:  # validade em outro lugar: a medida deste fundo fica com o nome dele
                result[record["id"]] = [measure(flat(record["path"]), own["cx"], own["cy"], own["rot"], own["width"], 15.0, [])]
            usual = next((item for item in ref.reference_campaign_assets() if own and item["campaign_id"] == record["campaign_id"]
                          and item["kind"] == "background-multi"), record)
            result[record["campaign_id"]] = [
                measure(flat(usual["path"]), 191.0, 363.2, 0.0, 170.0, 9.0, [])]
            if record["campaign_id"] in RINGS:
                found = result[record["campaign_id"]][0]
                left, top, wide, tall = found["box"]
                found.update(ring=RINGS[record["campaign_id"]], box=[left - 4, top - 4, wide + 8, tall + 8])  # o filete da arte fica embaixo do novo
    art = memory.memory_root() / "art"
    for campaign in memory._memory().values():
        for layout in campaign["layouts"]:
            dates = [text for text in layout["texts"] if text["role"] == "date"]
            if not dates:
                continue
            image = flat(art / layout["background"], [(art / item["art"], item["rect"]) for item in sorted(layout["overlays"], key=lambda item: item["z"])])
            blocks = [rect for slot in layout["slots"] for rect in (slot["image"], *(plate["rect"] for plate in slot["plates"]))]
            rows = [measure(image, text["cx"], text["cy"], float(text.get("rot") or 0), text["w"], text["px"] * .72, blocks)
                    for text in dates]
            if campaign["id"] in UNLABELED:
                for row in rows:
                    left, top, wide, tall = row["box"]
                    row.update(box=[left, top + tall - 40, wide, tall], room=40.0)
            result[layout["id"]] = rows
    target = memory.memory_root() / "date_plates.json"
    target.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":"), sort_keys=True).replace('],"', '],\n"') + "\n", encoding="utf-8")
    print(len(result), "artes;", sum("box" in item for rows in result.values() for item in rows), "com etiqueta")


if __name__ == "__main__":
    main()
