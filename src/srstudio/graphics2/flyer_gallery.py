from __future__ import annotations

"""Fundos, logos e personagens dos encartes SR, soltos para montar à mão."""

import json
from functools import lru_cache
from pathlib import Path

from .model import AssetRef, GraphicsNode, NodeKind, Transform

KINDS = {"background": "Fundo", "logo": "Logo", "figure": "Personagem ou enfeite"}


def gallery_root() -> Path:
    return Path(__file__).resolve().parent.parent / "assets" / "flyer_gallery"


@lru_cache(maxsize=1)
def gallery_items() -> tuple[dict, ...]:
    root = gallery_root()
    try:
        items = json.loads((root / "index.json").read_text(encoding="utf-8"))["items"]
    except (OSError, ValueError, KeyError):
        return ()
    rows = []
    for item in items:
        path, thumb = root / item["file"], root / "thumbs" / item["file"]
        if item.get("kind") in KINDS and path.is_file() and thumb.is_file():
            rows.append({"id": item["id"], "kind": item["kind"], "name": item["name"], "path": str(path.resolve()),
                         "preview_url": thumb.resolve().as_uri(), "sha256": item["sha256"],
                         "width": item["width"], "height": item["height"]})
    return tuple(rows)


def insert_gallery_art(session, art_id: str) -> str:
    """Fundo troca o fundo atual da página; o resto entra solto e selecionado."""
    item = next((row for row in gallery_items() if row["id"] == art_id), None)
    if item is None:
        raise ValueError("Arte não encontrada na galeria de encartes.")
    document, page = session.document, session.page
    with session.transaction("Inserir arte dos encartes"):
        asset = next((a for a in document.assets.values() if a.sha256 == item["sha256"]), None)
        if asset is None:
            asset = AssetRef(kind="image", source=item["path"], mime="image/webp", sha256=item["sha256"],
                             width=item["width"], height=item["height"])
            document.add_asset(asset)
        if item["kind"] == "background":
            node = page.node(str(page.metadata.get("campaign_background_node") or ""))
            if node is None:
                node = GraphicsNode(kind=NodeKind.IMAGE, z_index=-950, locked=True,
                                    metadata={"campaign_art": "background"})
                page.add_node(node)
                page.metadata["campaign_background_node"] = node.id
            node.transform = Transform(width=page.width, height=page.height)
            node.style = {"fit": "cover"}
            node.visible = True
        else:
            size = min(page.width * .5 / item["width"], page.height * .4 / item["height"])
            width, height = item["width"] * size, item["height"] * size
            top = max((other.z_index for other in page.nodes.values()), default=0)
            node = GraphicsNode(kind=NodeKind.IMAGE, z_index=top + 1, style={"fit": "contain"},
                                transform=Transform(x=(page.width - width) / 2, y=(page.height - height) / 2,
                                                    width=width, height=height))
            page.add_node(node)
        node.asset_id = asset.id
        node.name = item["name"]
        node.metadata["flyer_gallery"] = item["id"]
        page.metadata["flyer_gallery_background" if item["kind"] == "background" else "flyer_gallery_last"] = item["id"]
    return node.id
