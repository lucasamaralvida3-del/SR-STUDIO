"""Ano Novo de Ofertas (Beta 2.17): o Réveillon de Ofertas com outra logo. A logo é desenho próprio da loja, em ``tools/logo_ano_novo_3d.py`` (Blender).

Uso: python tools/build_reveillon_ano_novo.py LOGO.png
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

from PIL import Image, ImageFilter

ASSETS = Path(__file__).resolve().parents[1] / "src/srstudio/assets"
FLYERS, MEMORY = ASSETS / "reference_campaigns", ASSETS / "layout_memory"
OLD, NEW, NAME = "reveillon-ofertas", "reveillon-ofertas-ano-novo", "Ano Novo de Ofertas · original"


def seal(logo: Path) -> Image.Image:
    """Na mesma caixa da placa de antes, para os produtos ficarem nos mesmos lugares."""
    box = Image.open(FLYERS / f"{OLD}-seal.webp").size
    art = Image.open(logo).convert("RGBA")
    art = art.crop(art.getbbox())
    scale = min((box[0] - 12) / art.width, (box[1] - 40) / art.height)
    art = art.resize((round(art.width * scale), round(art.height * scale)), Image.LANCZOS)
    at = (box[0] - art.width) // 2, (box[1] - art.height) // 2 - 10
    made = Image.new("RGBA", box)
    shade = Image.new("RGBA", box, (60, 35, 5, 0))
    alpha = Image.new("L", box)
    alpha.paste(art.getchannel("A").point(lambda value: value * 45 // 100), (at[0], at[1] + 12))
    shade.putalpha(alpha.filter(ImageFilter.GaussianBlur(11)))
    made.alpha_composite(shade)
    made.alpha_composite(art, at)
    return made


def main(logo: str) -> None:
    path = FLYERS / f"{NEW}-seal.webp"
    made = seal(Path(logo))
    made.save(path, quality=93, method=6)
    with Image.open(FLYERS / f"thumb-{OLD}-seal.webp") as usual:
        made.resize(usual.size, Image.LANCZOS).save(FLYERS / f"thumb-{NEW}-seal.webp", quality=85, method=6)
    catalog = json.loads((FLYERS / "catalog.json").read_text(encoding="utf-8"))
    rows = [row for row in catalog["assets"] if row["campaign_id"] != NEW]
    for row in [row for row in rows if row["campaign_id"] == OLD]:
        fresh = {**row, "id": f"ref:{NEW}:{row['kind']}", "campaign_id": NEW, "name": NAME}
        if row["kind"] == "seal":
            fresh |= {"path": path.name, "thumbnail": f"thumb-{path.name}", "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
        rows.append(fresh)
    catalog["assets"] = rows
    (FLYERS / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, old, new in (("date_plates.json", f'"{OLD}"', f'"{NEW}"'), ("date_labels.json", f'"ref:{OLD}:background"', f'"ref:{NEW}:background"')):
        lines = [line for line in (MEMORY / name).read_text(encoding="utf-8").split("\n") if not line.startswith(f"{new}:")]
        at = next(i for i, line in enumerate(lines) if line.startswith(f"{old}:"))
        lines.insert(at, lines[at].rstrip(",").replace(old, new, 1) + ",")
        text = "\n".join(lines)
        json.loads(text)
        (MEMORY / name).write_text(text, encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
