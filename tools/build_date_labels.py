"""A frase em cima da data, desenhada na arte, trocada pela certa: um dia só ou um período.

Para cada fundo, apaga a frase original e desenha a nova no mesmo lugar, na mesma cor. Só o recorte (1 a 2 KB) vai para
``assets/layout_memory/labels``. As letras vêm dos PPTX da loja e ficam só desenhadas: as fontes não entram no projeto.
    python tools/build_date_labels.py --fonts PASTA
    python tools/build_date_labels.py --fonts PASTA --only reveillon-ofertas terca-verde-ano-novo   (só essas; o resto fica)
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import cv2
import numpy as np
from build_date_plates import memory, ref
from PIL import Image, ImageDraw, ImageFont

ONE, SPAN = "VÁLIDAS SOMENTE DIA", "VÁLIDAS DE"
SAYS_ONE = {"terca-verde", "quarta-cafe", "quinta-file", "quarta-cafe-natal", "terca-verde-ano-novo", "quarta-cafe-ano-novo", "quinta-file-ano-novo"}  # a arte já diz "SOMENTE DIA"
SAYS_UNTIL = {"ofertas-especiais"}  # "VÁLIDAS ATÉ DIA" não combina com "21 A 23/12"
_BLUE, _GREEN, _BROWN, _AMBER = (0x0B, 0x3F, 0x73), (0x07, 0x48, 0x02), (0x55, 0x35, 0x22), (0x80, 0x55, 0x00)
GLOW = {  # letra branca em fundo claro: sombra na cor escura do tema, para dar para ler
    "ofertas-hortifruti": _GREEN,
    "reveillon-ofertas": (0xE8, 0x89, 0x0C), "natal-de-ofertas": (0x8A, 0x4E, 0x20), "ofertas-especiais-natal": (0x8A, 0x4E, 0x20), "dia-do-consumidor": _BLUE, "terca-verde": _GREEN, "selecao-ofertas": _GREEN, "quarta-cafe": _BROWN, "ofertas-especiais": (0x8A, 0x4E, 0x20),
    "ofertas-bebidas": _AMBER, "hora-gelada-nova": _AMBER, "aniversario": _BLUE, "ofertas-economia": _BLUE, "ofertas-limpeza": _BLUE, "ofertas-fim-de-semana": _BLUE}
GLOW.update({f"{key}-ano-novo": GLOW[key] for key in ref.NEW_YEAR if key in GLOW})
SAYS_FROM = {"dia-do-consumidor", "ofertas-hortifruti", "natal-de-ofertas", "ofertas-especiais-natal", "reveillon-ofertas", *(f"{key}-ano-novo" for key in ref.NEW_YEAR)} - SAYS_ONE  # as outras dizem só "VALIDADE"
OVERFLOW = {"acougue-premiado-7", "acougue-premiado-11", "quinta-do-file-7"}  # o "V" original passa da ponta da etiqueta
BASE = -11.9  # linha de base da frase nos fundos do padrão SR, a partir do centro da data
K = 2  # recorte com o dobro da página de 1080
W, H = 480 * K, 240 * K


def art_of(background: Path, overlays=()) -> np.ndarray:
    page = Image.open(background).convert("RGBA").resize((1080 * K, 1350 * K), Image.LANCZOS)
    for path, (x, y, width, height) in overlays:
        art = Image.open(path).convert("RGBA").resize((max(1, round(width * K)), max(1, round(height * K))), Image.LANCZOS)
        left, top = round(x * K), round(y * K)
        page.alpha_composite(art.crop((max(0, -left), max(0, -top), art.width, art.height)), (max(0, left), max(0, top)))
    return np.asarray(page.convert("RGB"))


def upright(image: np.ndarray, cx: float, cy: float, rotation: float) -> np.ndarray:
    matrix = cv2.getRotationMatrix2D((cx * K, cy * K), rotation, 1)
    matrix[0, 2] += W / 2 - cx * K
    matrix[1, 2] += H / 2 - cy * K
    return cv2.warpAffine(image, matrix, (W, H), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def ink_of(crop: np.ndarray, left: float, top: float, right: float, bottom: float, level: int = 45) -> np.ndarray:
    """Letras dentro do retângulo (em px da página, a partir do centro da data)."""
    x0, y0, x1, y1 = (max(0, round(v)) for v in (left * K + W / 2, top * K + H / 2, right * K + W / 2, bottom * K + H / 2))
    behind = cv2.medianBlur(crop, 61)
    mask = np.zeros(crop.shape[:2], np.uint8)
    mask[y0:y1, x0:x1] = (np.abs(crop.astype(int) - behind).max(2) > level)[y0:y1, x0:x1]
    return mask


def white_of(crop: np.ndarray, left: float, top: float, right: float, bottom: float) -> np.ndarray:
    """O mesmo, só com o que é branco: para foto agitada atrás."""
    x0, y0, x1, y1 = (max(0, round(v)) for v in (left * K + W / 2, top * K + H / 2, right * K + W / 2, bottom * K + H / 2))
    mask = np.zeros(crop.shape[:2], np.uint8)
    mask[y0:y1, x0:x1] = (crop.min(2) > 235)[y0:y1, x0:x1]
    return mask


def box_of(mask: np.ndarray, *, near_bottom: bool) -> tuple[int, int, int, int] | None:
    """Linha de letras: as fileiras juntas mais perto da etiqueta."""
    rows = mask.sum(1) > 5
    where = np.flatnonzero(rows)
    if not len(where):
        return None
    if near_bottom:
        top = bottom = where[-1]
        for row in where[::-1]:
            if top - row > 5 * K:
                break
            top = row
    else:
        top, bottom = where[0], where[-1]
    columns = np.flatnonzero(mask[top:bottom + 1].sum(0))
    return int(columns[0]), int(top), int(columns[-1]) + 1, int(bottom) + 1


def patch(crop: np.ndarray, mask: np.ndarray, box, text: str, font: Path, *, size: float, wide: float, color, room, plate=None, glow=None) -> tuple[Image.Image, list[float]]:
    x0, y0, x1, y1 = box
    fat = cv2.dilate(mask, np.ones((3 * K + 1, 3 * K + 1), np.uint8))
    if plate:  # a etiqueta de baixo não pode "vazar" para o lugar da letra apagada
        fat[plate[1]:plate[1] + 44 * K, max(0, plate[0]):plate[2]] = 1
    if fat.any():
        rows, columns = np.flatnonzero(fat.any(1)), np.flatnonzero(fat.any(0))
        near = np.s_[max(0, rows[0] - 9 * K):rows[-1] + 9 * K, max(0, columns[0] - 9 * K):columns[-1] + 9 * K]
        clean = crop.copy()
        clean[near] = cv2.inpaint(crop[near].copy(), fat[near].copy(), 4 * K, cv2.INPAINT_TELEA)
    else:
        clean = crop
    up = 4
    face = ImageFont.truetype(str(font), 1000)
    unit = face.getlength(text) / 1000
    px = min(size, wide / unit)
    letters = Image.new("L", (W * up, H * up))
    middle, base = (plate[0] + plate[2]) / 2 if plate else (x0 + x1) / 2, y1
    if px < size:  # letra menor fica no meio da altura da original
        cap = -face.getbbox("D", anchor="ls")[1] / 1000
        base = y1 - (size - px) * cap / 2
    ImageDraw.Draw(letters).text((middle * up, base * up), text, font=ImageFont.truetype(str(font), px * up), fill=255, anchor="ms")
    alpha = np.asarray(letters.resize((W, H), Image.BOX)).astype(np.float32)[..., None] / 255
    if glow:  # letra branca em fundo claro: brilho colorido atrás, como no original
        halo = np.clip(cv2.GaussianBlur(cv2.dilate(alpha, np.ones((3, 3), np.uint8)), (0, 0), 1.3 * K) * 1.9, 0, 1)[..., None]
        clean = clean * (1 - halo) + np.array(glow, np.float32) * halo
    made = clean * (1 - alpha) + np.array(color, np.float32) * alpha
    drawn = np.flatnonzero(alpha[..., 0].max(0) > 0)
    pad = 5 * K
    left, right = max(0, min(x0, drawn[0]) - pad), min(W, max(x1, drawn[-1] + 1) + pad)
    above = int(np.flatnonzero(alpha[..., 0].max(1) > 0)[0])
    top, bottom = max(room[0], min(y0, above) - pad), min(room[1], y1 + pad)
    if fat.any():
        left, right = min(left, max(0, int(np.flatnonzero(mask.any(0))[0]) - pad)) if mask.any() else left, max(right, min(W, int(np.flatnonzero(mask.any(0))[-1]) + pad)) if mask.any() else right
    piece = Image.fromarray(made[top:bottom, left:right].round().clip(0, 255).astype(np.uint8))
    return piece, [round(v / K, 2) for v in (left - W / 2, top - H / 2, right - left, bottom - top)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--fonts", type=Path, required=True)
    parser.add_argument("--only", nargs="+", default=[], metavar="CAMPANHA", help="só estas campanhas; as outras ficam como estão")
    options = parser.parse_args()
    fonts, only = options.fonts, set(options.only)
    plates = json.loads((memory.memory_root() / "date_plates.json").read_text(encoding="utf-8"))
    folder = memory.memory_root() / "labels"
    folder.mkdir(exist_ok=True)
    result: dict[str, dict] = {}
    if only:
        result = json.loads((memory.memory_root() / "date_labels.json").read_text(encoding="utf-8"))
    else:
        for old in folder.glob("*.webp"):
            old.unlink()

    def add(key: str, art: str, kinds, crop, mask, box, font, **options) -> None:
        for kind in kinds:
            piece, rect = patch(crop, mask, box, (ONE if kind == "one" else SPAN).lower() if "Cruiser" in font.name else ONE if kind == "one" else SPAN, font, **options)
            name = f"{key.replace(':', '-')}-{kind}.webp"
            piece.save(folder / name, quality=88, method=6)
            if result.get(key, {}).get("art") != art:  # fundo refeito: os recortes antigos não servem mais
                result[key] = {"art": art}
            result[key][kind] = {"file": name, "rect": rect}

    for record in ref.reference_campaign_assets():
        if not record["kind"].startswith("background") or only and record["campaign_id"] not in only:
            continue
        campaign, own = record["campaign_id"], record.get("date")
        if own:  # etiqueta em pé, com a palavra dentro dela
            inside(add, record["id"], record["sha256"], upright(art_of(record["path"]), own["cx"], own["cy"], own["rot"]), plates[record["id"]][0], fonts)
            continue
        crop = upright(art_of(record["path"]), 191.0, 363.2, 0.0)
        top = plates[campaign][0]["box"][1]
        y1 = round(H / 2 + BASE * K)
        baby = campaign == "ofertas-baby"  # letra branca em fundo quase branco: não se lia
        glow = GLOW.get(campaign)
        mask = np.zeros(crop.shape[:2], np.uint8)
        spot = np.s_[y1 - 20 * K:y1 + K, W // 2 - (45 if baby else 82) * K:W // 2 + (45 if baby else 82) * K]
        mask[spot] = 1 if baby else (crop.min(2) > 190)[spot]
        if glow:  # fundo claro: apaga só o lugar das letras e do brilho delas
            letters = Image.fromarray(np.zeros(crop.shape[:2], np.uint8))
            says = ONE if campaign in SAYS_ONE else SPAN if campaign in SAYS_FROM else "VÁLIDAS ATÉ DIA" if campaign in SAYS_UNTIL else "VALIDADE"
            ImageDraw.Draw(letters).text((W / 2, y1), says.lower(), font=ImageFont.truetype(str(fonts / "HighCruiser.ttf"), 20.53 * K), fill=1, anchor="ms")
            mask = cv2.dilate(np.array(letters), np.ones((4 * K + 1, 4 * K + 1), np.uint8))
            mask[round(H / 2 + (top - 1.5) * K):] = 0
        box = (W // 2 - 60 * K, y1 - 15 * K, W // 2 + 60 * K, y1)
        kinds = ["one", "span"] if campaign in SAYS_UNTIL or glow and campaign != "reveillon-ofertas" else ["span"] if campaign in SAYS_ONE else ["one"]
        add(record["id"], record["sha256"], kinds, crop, mask, box, fonts / "HighCruiser.ttf", size=20.53 * K, wide=176 * K,
            color=(0x1E, 0x8F, 0xE0) if baby else (255, 255, 255), glow=glow, room=(0, round(H / 2 + top * K)), plate=(W // 2 - 92 * K, round(H / 2 + (top - 1.5) * K), W // 2 + 92 * K))
    root = memory.memory_root() / "art"
    for campaign in [item for item in memory._memory().values() if not only or item["id"] in only]:
        for layout in campaign["layouts"]:
            image = None
            for index, text in enumerate([item for item in layout["texts"] if item["role"] == "date"]):
                if image is None:
                    image = art_of(root / layout["background"], [(root / item["art"], item["rect"]) for item in sorted(layout["overlays"], key=lambda item: item["z"])])
                crop = upright(image, text["cx"], text["cy"], float(text.get("rot") or 0))
                measure, key = plates[layout["id"]][index], layout["id"] + (f"#{index}" if index else "")
                if "box" not in measure:
                    inside(add, key, layout["background"], crop, measure, fonts)
                    continue
                left, top, wide, _tall = measure["box"]
                box = None
                for mask in (ink_of(crop, left - 6, top - 46, left + wide + 6, top - 3), white_of(crop, left - 6, top - 46, left + wide + 6, top - 3)):
                    box = box_of(mask, near_bottom=True)
                    if box and 6 * K < box[3] - box[1] < 34 * K:
                        break
                if campaign["id"] == "bateu-a-fome" or box is None or not 6 * K < box[3] - box[1] < 34 * K:
                    print("sem frase:", key, box)
                    continue
                pixels = crop[box[1]:box[3], box[0]:box[2]][mask[box[1]:box[3], box[0]:box[2]] > 0]
                behind = cv2.medianBlur(crop, 61)[box[1]:box[3], box[0]:box[2]].reshape(-1, 3).mean(0)
                color = (255, 255, 255) if (pixels.min(1) > 225).mean() > .25 and behind.min() < 215 else strongest(pixels, behind)
                size = (box[3] - box[1]) / .70
                add(key, layout["background"], ["one"], crop, mask, box, fonts / "MontserratBold.ttf", size=size,
                    wide=(wide - 4) * K, color=color, room=(0, round(H / 2 + top * K)),
                    plate=(round(W / 2 + left * K), round(H / 2 + (top - 1.5) * K), round(W / 2 + (left + wide) * K)))
    target = memory.memory_root() / "date_labels.json"
    target.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":"), sort_keys=True).replace('}},"', '}},\n"') + "\n", encoding="utf-8")
    print(len(result), "fundos;", sum(path.stat().st_size for path in folder.glob("*.webp")) // 1024, "KB")


def strongest(pixels: np.ndarray, behind: np.ndarray) -> tuple[int, ...]:
    """A cor cheia da letra, sem a borda suave."""
    far = np.abs(pixels.astype(int) - behind).sum(1)
    return tuple(int(v) for v in np.median(pixels[far >= np.quantile(far, .6)], 0))


def inside(add, key, art, crop, measure, fonts) -> None:
    """A palavra "VALIDADE" dentro da etiqueta, embaixo da data."""
    foot, half = measure["foot"], measure["width"] / 2
    band = slice(round(H / 2 + (foot - 2) * K), round(H / 2 + (foot + 26) * K))
    area = crop[band, round(W / 2 - 30 * K):round(W / 2 + 30 * K)].astype(int)
    best = None
    for seed_row in range(2 * K, area.shape[0] - 2 * K, K):  # a etiqueta é a cor lisa mais comum em uma faixa de 10 a 30 px
        seed = np.median(area[seed_row - 1:seed_row + 2].reshape(-1, 3), 0)
        flat = (np.abs(crop.astype(int) - seed).max(2) < 28).astype(np.uint8)
        flat = cv2.morphologyEx(flat, cv2.MORPH_CLOSE, np.ones((9 * K + 1, 15 * K + 1), np.uint8))
        _count, labels, stats, _centers = cv2.connectedComponentsWithStats(flat, connectivity=4)
        label = labels[band.start + seed_row, W // 2]
        x, y, width, height, filled = stats[label]
        if label and 100 * K <= width <= 280 * K and 9 * K <= height <= 34 * K and filled / (width * height) > .85:
            best = (x, y, width, height, seed)
            break
    if best is None:
        print("sem etiqueta:", key)
        return
    x, y, width, height, _seed = best
    whole = crop[y + 2 * K:y + height - 2 * K, x + 4 * K:x + width - 4 * K].reshape(-1, 3)
    coarse, counts = np.unique(whole // 16, axis=0, return_counts=True)
    common = coarse[counts.argmax()]
    seed = np.median(whole[(whole // 16 == common).all(1)], 0)
    mask = np.zeros(crop.shape[:2], np.uint8)
    inner = np.s_[y + 2 * K:y + height - 2 * K, x + 4 * K:x + width - 4 * K]
    mask[inner] = (np.abs(crop.astype(int) - seed).max(2) > 40)[inner]
    box = box_of(mask, near_bottom=False)
    if box is None:
        print("sem frase:", key)
        return
    color = strongest(crop[inner][mask[inner] > 0], seed)
    plain = crop.copy()
    plain[inner] = seed.astype(np.uint8)
    if key in OVERFLOW:
        edge = np.s_[y + 2 * K:y + height - 2 * K, max(0, x - 8 * K):x + 4 * K]  # letra que passava da ponta da etiqueta
        plain[edge][np.abs(plain[edge].astype(int) - color).sum(2) < 90] = seed.astype(np.uint8)
    box = (x, box[1], x + width, box[3])
    add(key, art, ["one"], plain, np.zeros_like(mask), box, fonts / "MontserratBold.ttf", size=(box[3] - box[1]) / .70, wide=width - 14 * K, color=color,
        room=(y + K, y + height - K))


if __name__ == "__main__":
    main()
