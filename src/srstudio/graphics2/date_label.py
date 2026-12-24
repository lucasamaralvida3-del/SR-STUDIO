"""A frase em cima da data: "Válidas somente dia" quando a promoção é de um dia só, "Válidas de" quando é um período (Beta 1.35).

A frase faz parte da arte original. Aqui um recorte pequeno do mesmo fundo, já com a frase certa, entra por cima da antiga.
Os recortes vêm de ``tools/build_date_labels.py`` e só valem para o fundo de onde saíram: fundo trocado não recebe recorte.
"""
from __future__ import annotations

import json
import math
from functools import lru_cache
from pathlib import Path

from srstudio.core.promo_dates import find_period

from .model import AssetRef, GraphicsDocument, GraphicsNode, GraphicsPage, NodeKind, Transform

NODE = "campaign_date_label_node"


@lru_cache(maxsize=1)
def _labels() -> dict[str, dict]:
    from .layout_memory import memory_root
    try:
        return json.loads((memory_root() / "date_labels.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def wanted(text: str) -> str:
    """"one": um dia só. "span": de um dia a outro. Vazio: dias soltos ou texto que não é data, e a arte fica como está."""
    found = find_period(text)
    if found is None:
        return ""
    return "one" if found.start == found.end else "span" if " A " in found.text and " E " not in found.text and "," not in found.text else ""


def _dates(page: GraphicsPage) -> list[tuple[str, float, float, float]]:
    """Cada data da página: (nome do recorte, centro x, centro y, giro), na escala de 1080."""
    if layout := str(page.metadata.get("layout_memory") or ""):
        specs = [node.metadata["layout_memory_spec"] for node in page.nodes.values() if node.metadata.get("layout_memory_text") == "date"]
        return [(layout + (f"#{index}" if index else ""), float(spec["cx"]), float(spec["cy"]), float(spec.get("rot") or 0)) for index, spec in enumerate(specs)]
    from .reference_flyers import reference_campaign_assets
    key = str(page.metadata.get("campaign_background_asset") or "")
    own = next((asset["date"] for asset in reference_campaign_assets() if asset["id"] == key and "date" in asset), None)
    return [(key, own["cx"], own["cy"], own["rot"]) if own else (key, 191.0, 363.2, 0.0)]


def _same_art(document: GraphicsDocument, page: GraphicsPage, art: str) -> bool:
    ground = page.node(str(page.metadata.get("campaign_background_node") or ""))
    asset = document.assets.get(str(ground.asset_id or "")) if ground is not None and ground.visible else None
    return asset is not None and art in (asset.sha256, str(asset.metadata.get("layout_memory_art") or ""))


def _asset(document: GraphicsDocument, path: Path) -> str:
    for existing in document.assets.values():
        if existing.metadata.get("date_label") == path.name:
            return existing.id
    from hashlib import sha256
    asset = AssetRef(kind="image", source=str(path), mime="image/webp", sha256=sha256(path.read_bytes()).hexdigest(), metadata={"date_label": path.name})
    document.add_asset(asset)
    return asset.id


def show_label(document: GraphicsDocument, page: GraphicsPage) -> bool:
    """Põe, troca ou tira a frase conforme a data que está na página. Devolve se algo mudou."""
    if not page.metadata.get("reference_flyer"):
        return False
    from .layout_memory import memory_root
    kind, changed, scale = wanted(str(page.metadata.get("campaign_date_display") or "")), False, page.width / 1080.0
    for index, (key, cx, cy, rotation) in enumerate(_dates(page)):
        slot = NODE + (f"_{index}" if index else "")
        node = page.node(str(page.metadata.get(slot) or ""))
        entry = _labels().get(key) or {}
        found = entry.get(kind) if kind and _same_art(document, page, str(entry.get("art") or "")) else None
        path = memory_root() / "labels" / found["file"] if found else None
        if path is None or not path.is_file():
            if node is not None:
                page.remove_node(node.id, recursive=True)
                changed = True
            page.metadata.pop(slot, None)
            continue
        left, top, width, height = found["rect"]
        turn, across, down = math.radians(rotation), left + width / 2, top + height / 2
        x = cx + across * math.cos(turn) - down * math.sin(turn)
        y = cy + across * math.sin(turn) + down * math.cos(turn)
        place = Transform(x=(x - width / 2) * scale, y=(y - height / 2) * scale, width=width * scale, height=height * scale, rotation=rotation)
        asset = _asset(document, path)
        if node is not None and node.asset_id == asset and node.transform == place:
            continue
        date = page.node(str(page.metadata.get("campaign_date_node") or ""))
        if node is None:
            node = GraphicsNode(kind=NodeKind.IMAGE, name="Frase da validade", locked=True, z_index=(date.z_index if date is not None else 110) - 2, style={"fit": "fill"},
                                metadata={"reference_flyer": True, "campaign_date_label": True})
            page.add_node(node)
            page.metadata[slot] = node.id
        node.asset_id, node.transform, changed = asset, place, True
    return changed


def show_labels(document: GraphicsDocument) -> int:
    """Encarte feito antes: a frase certa entra ao abrir."""
    return sum(show_label(document, page) for page in document.pages)


__all__ = ["show_label", "show_labels", "wanted"]
