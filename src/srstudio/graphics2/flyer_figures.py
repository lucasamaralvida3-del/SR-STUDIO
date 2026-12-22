"""Personagens dos encartes: a página com personagem abre o encarte e nenhuma oferta passa por cima dele.

``figures.json`` guarda, por layout aprendido, as faixas ocupadas pelo personagem na página de 1080x1350
(esquerda, topo, direita, base) e quais dessas páginas não têm o título da campanha. Nas campanhas do padrão SR o personagem é uma peça própria (``kind: figure``)
e as faixas acompanham a peça se ela for movida, redimensionada ou apagada.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Iterable

from .model import GraphicsPage, Rect

COVER_LIMIT = .06  # parte do personagem que uma oferta pode encostar
_EDGE = .05  # as faixas são retas e o personagem não: a beirada delas é quase sempre fundo


@lru_cache(maxsize=1)
def _learned_figures() -> tuple[dict[str, tuple[Rect, ...]], frozenset[str]]:
    from .layout_memory import memory_root
    try:
        raw = json.loads((memory_root() / "figures.json").read_text(encoding="utf-8"))
        zones = {key: tuple(Rect(x0, y0, x1 - x0, y1 - y0) for x0, y0, x1, y1 in rows) for key, rows in raw["zones"].items()}
        return zones, frozenset(raw["untitled"])
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}, frozenset()


def layout_figure(layout_id: str) -> tuple[Rect, ...]:
    return _learned_figures()[0].get(str(layout_id or ""), ())


def has_title(layout_id: str) -> bool:
    return layout_id not in _learned_figures()[1]


def opens_flyer(layout: dict[str, Any]) -> bool:
    """Layout de vários produtos com personagem: é a capa do encarte."""
    return int(layout.get("count") or 0) > 1 and bool(layout_figure(layout.get("id", "")))


def campaign_figure(campaign_id: str) -> dict | None:
    from .reference_flyers import _campaign_asset
    return _campaign_asset(campaign_id, "figure")


def page_figure(page: GraphicsPage) -> list[Rect]:
    """Faixas do personagem desta página, na escala de 1080."""
    if page.metadata.get("layout_memory"):
        return list(layout_figure(page.metadata["layout_memory"]))
    node = page.node(str(page.metadata.get("campaign_figure_node") or ""))
    record = campaign_figure(str(page.metadata.get("campaign_id") or ""))
    if node is None or not node.visible or record is None:
        return []
    from .reference_flyers import PAGE_W
    k = PAGE_W / page.width
    box = node.rect.normalized()
    return [Rect((box.x + x * box.width) * k, (box.y + y * box.height) * k, w * box.width * k, h * box.height * k)
            for x, y, w, h in record["zones"]]


def covered(figure: Iterable[Rect], boxes: Iterable[Rect]) -> float:
    """Parte do personagem que fica embaixo das ofertas."""
    figure, boxes = list(figure), list(boxes)
    total = sum(zone.width * zone.height for zone in figure)
    hidden = 0.0
    for zone in figure:
        for box in boxes:
            wide = min(zone.right, box.right) - max(zone.x, box.x)
            tall = min(zone.bottom, box.bottom) - max(zone.y, box.y)
            hidden += max(0.0, wide) * max(0.0, tall)
    return hidden / total if total else 0.0


def free_areas(area: Rect, figure: Iterable[Rect]) -> list[Rect]:
    """Maiores retângulos da área que não tocam o personagem."""
    zones = [Rect(z.x + z.width * _EDGE, z.y, z.width * (1 - 2 * _EDGE), z.height) for z in figure]
    zones = [z for z in zones if z.x < area.right and z.right > area.x and z.y < area.bottom and z.bottom > area.y]
    if not zones:
        return [area]
    across = sorted({area.x, area.right, *(v for z in zones for v in (z.x, z.right) if area.x < v < area.right)})
    down = sorted({area.y, area.bottom, *(v for z in zones for v in (z.y, z.bottom) if area.y < v < area.bottom)})
    found = [Rect(x0, y0, x1 - x0, y1 - y0) for i, x0 in enumerate(across) for x1 in across[i + 1:]
             for j, y0 in enumerate(down) for y1 in down[j + 1:]
             if not any(z.x < x1 and z.right > x0 and z.y < y1 and z.bottom > y0 for z in zones)]
    largest = [a for a in found if not any(
        b is not a and b.x <= a.x and b.y <= a.y and b.right >= a.right and b.bottom >= a.bottom for b in found)]
    return sorted(largest, key=lambda r: -r.width * r.height)


def _lead(pages: list[dict[str, Any]], first: dict[str, Any] | None) -> list[dict[str, Any]]:
    return pages if first is None else [first, *(page for page in pages if page is not first)]


def opening_first(pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Campanha aprendida: a página do personagem vem antes de todas."""
    return _lead(pages, next((page for page in pages if page["count"] > 1 and layout_figure(page["layout"])), None))


def cover_pages(campaign_id: str, pages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Padrão SR com personagem: a primeira página de vários produtos abre o encarte, com a miniatura da capa."""
    from .reference_flyers import _campaign_asset
    pages = _lead(pages, next((page for page in pages if page["count"] > 1), None))
    art = _campaign_asset(campaign_id, "background-figure")
    return [{**page, "preview": art["preview_url"]} if art and shows_figure(index, page["count"]) else page
            for index, page in enumerate(pages)]


def shows_figure(index: int, count: int) -> bool:
    """O personagem aparece na capa e nas páginas de um único produto, como nos originais."""
    return count == 1 or index == 0 and count > 1
