"""Personagens dos encartes: a página com personagem abre o encarte e nenhuma oferta passa por cima dele.

``figures.json`` guarda, por layout aprendido, as faixas ocupadas pelo personagem na página de 1080x1350
(esquerda, topo, direita, base) e quais dessas páginas não têm o título da campanha. Nas campanhas do padrão SR o personagem é uma peça própria (``kind: figure``)
e as faixas acompanham a peça se ela for movida, redimensionada ou apagada.
"""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any, Callable, Iterable

from .model import GraphicsPage, Rect

COVER_LIMIT = .06  # parte do personagem que uma oferta pode encostar
STRIP_LIMIT = .16  # contando também a barra do rodapé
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


def _page_record(page: GraphicsPage) -> dict | None:
    """Personagem que está na página; a de um só produto pode usar outro."""
    from .reference_flyers import reference_campaign_assets
    wanted = page.metadata.get("campaign_figure_asset")
    node = page.node(str(page.metadata.get("campaign_figure_node") or ""))
    if not wanted or node is None or not node.visible:
        return None
    return next((asset for asset in reference_campaign_assets() if asset["id"] == wanted and "zones" in asset), None)


def figure_place(page: GraphicsPage) -> str:
    """Onde o personagem fica no padrão SR: "side" (lado direito), "edge" e "peek" (espiando na beirada), "low" (canto direito, sobe quando há barra), "corner" (canto de baixo), "front" (atrás da oferta) ou vazio."""
    record = _page_record(page)
    return str(record.get("place") or "side") if record else ""


def page_figure(page: GraphicsPage) -> list[Rect]:
    """Faixas do personagem desta página, na escala de 1080."""
    if page.metadata.get("layout_memory"):
        return list(layout_figure(page.metadata["layout_memory"]))
    record = _page_record(page)
    if record is None:
        return []
    from .reference_flyers import PAGE_W
    k = PAGE_W / page.width
    box = page.node(page.metadata["campaign_figure_node"]).rect.normalized()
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
    found = []
    for i, x0 in enumerate(across):
        for x1 in across[i + 1:]:
            near = [z for z in zones if z.x < x1 and z.right > x0]  # só o que está nestas colunas é conferido nas linhas
            found += [Rect(x0, y0, x1 - x0, y1 - y0) for j, y0 in enumerate(down) for y1 in down[j + 1:]
                      if not any(z.y < y1 and z.bottom > y0 for z in near)]
    # Do maior para o menor: quem contém um pedaço aparece logo, sem comparar todos com todos.
    known = sorted(((r.x, r.y, r.right, r.bottom, r) for r in found), key=lambda k: -k[4].width * k[4].height)
    largest = []
    for a in found:
        x, y, right, bottom = a.x, a.y, a.right, a.bottom
        if not any(k[0] <= x and k[1] <= y and k[2] >= right and k[3] >= bottom and k[4] is not a for k in known):
            largest.append(a)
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
    own = _campaign_asset(campaign_id, "figure-single")
    art = {"cover": _campaign_asset(campaign_id, "background-figure"), "": _campaign_asset(campaign_id, "background-multi"),
           "single": _campaign_asset(campaign_id, "background" if own else "background-figure")}
    return [{**page, "preview": found["preview_url"]} if (found := art[shows_figure(index, page["count"])]) else page
            for index, page in enumerate(pages)]


def shows_figure(index: int, count: int) -> str:
    """O personagem aparece na capa ("cover") e nas páginas de um único produto ("single"), como nos originais."""
    return "single" if count == 1 else "cover" if index == 0 and count > 1 else ""


def cover_planner(campaign_id: str, planner: Callable, *, more: bool = False) -> Callable:
    """Planejador para ``plan_by_category``: só o primeiro grupo com mais de um produto abre com a capa."""
    record, waiting = campaign_figure(campaign_id), [True]

    def plan(ordinary: list[str], starred: list[str]) -> list[dict[str, Any]]:
        opens = waiting[0] and len(ordinary) > 1
        if opens:
            waiting[0] = False
        return planner(ordinary, starred, cover=str(record.get("place") or "side") if opens and record else "", more=more)
    return plan
