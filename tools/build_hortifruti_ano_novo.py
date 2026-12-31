#!/usr/bin/env python3
"""Ofertas do Hortifruti do Ano Novo: o mesmo encarte, com a logo dourada da Terça Verde de Ano Novo, que fica no mesmo lugar."""
from __future__ import annotations

import copy
import json
from hashlib import sha256
from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).resolve().parents[1] / "src" / "srstudio" / "assets"
CAMPAIGNS, MEMORY = ASSETS / "reference_campaigns", ASSETS / "layout_memory"
OLD, NEW = "ofertas-hortifruti", "ofertas-hortifruti-ano-novo"
LOGO = (84, 14, 490, 300)  # a logo inteira, dentro da plaquinha branca


def main() -> int:
    image = Image.open(CAMPAIGNS / f"{OLD}-background.webp").convert("RGB")
    gold = Image.open(CAMPAIGNS / "terca-verde-ano-novo-background.webp").convert("RGB")
    assert image.size == gold.size
    image.paste(gold.crop(LOGO), LOGO[:2])
    art = CAMPAIGNS / f"{NEW}-background.webp"
    image.save(art, "WEBP", quality=92, method=6)
    with Image.open(CAMPAIGNS / f"thumb-{OLD}-background.webp") as small:
        size = small.size
    image.resize(size, Image.Resampling.LANCZOS).save(CAMPAIGNS / f"thumb-{NEW}-background.webp", "WEBP", quality=88, method=6)
    digest = sha256(art.read_bytes()).hexdigest()

    path = CAMPAIGNS / "catalog.json"
    catalog = json.loads(path.read_text(encoding="utf-8"))
    rows = [row for row in catalog["assets"] if row["campaign_id"] != NEW]
    for row in [row for row in rows if row["campaign_id"] == OLD]:
        made = copy.deepcopy(row) | {"id": row["id"].replace(OLD, NEW), "campaign_id": NEW, "name": "Ofertas do Hortifruti · Ano Novo · original"}
        if row["kind"] == "background":  # o selo é o mesmo arquivo
            made |= {"path": art.name, "thumbnail": f"thumb-{NEW}-background.webp", "sha256": digest}
        rows.append(made)
    catalog["assets"] = rows
    path.write_text(json.dumps(catalog, ensure_ascii=False, indent=1), encoding="utf-8")

    for name, old, new in (("date_plates.json", OLD, NEW), ("date_labels.json", f"ref:{OLD}:background", f"ref:{NEW}:background")):
        file = MEMORY / name  # a data e a frase dela ficam no mesmo lugar, sobre o mesmo fundo
        found = json.loads(file.read_text(encoding="utf-8"))
        found[new] = copy.deepcopy(found[old])
        if isinstance(found[new], dict):
            found[new]["art"] = digest
        body = ",\n".join(f"{json.dumps(key)}:{json.dumps(found[key], ensure_ascii=False, separators=(',', ':'))}" for key in sorted(found))
        file.write_text("{" + body + "}\n", encoding="utf-8")
    print(art.name, digest[:12])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
