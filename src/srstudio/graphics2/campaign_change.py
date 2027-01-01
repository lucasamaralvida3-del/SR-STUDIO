"""Troca a campanha de um encarte pronto: fundo, selo e cores mudam, os produtos ficam."""
from __future__ import annotations

from typing import Any

from . import flyer_colors
from . import layout_memory as memory
from . import reference_flyers as ref
from .flyer_figures import figure_place, shows_figure
from .layout_swap import MAX_PRODUCTS, _art_ids, _filled, _is_grid_page, _rebuild, _restore, _with_hand, adapted_layout, layout_options
from .model import GraphicsPage
from .product_categories import COVER_PRODUCTS

_KEYS = ("campaign_background_node", "campaign_background_asset", "campaign_seal_node", "campaign_seal_asset", "campaign_figure_node", "campaign_figure_asset", "campaign_id", "slot_theme",
         "slot_theme_color", "slot_theme_changed", "campaign_city_node", "campaign_date_node", "layout_memory", "reference_layout",
         flyer_colors.KEY, *flyer_colors.BARS)


def campaign_label(campaign_id: str) -> str:
    found = ref.CAMPAIGN_STYLE.get(campaign_id) or memory.learned_campaigns().get(campaign_id) or {}
    return str(found.get("label") or campaign_id)


def campaign_gallery() -> list[dict[str, Any]]:
    """Campanhas para escolher por miniatura; ``seal`` é o selo por cima do fundo, em frações da página."""
    assets: dict[tuple[str, str], dict] = {}
    for row in ref.reference_campaign_assets():
        assets.setdefault((row["campaign_id"], row["kind"]), row)
    found = []
    for key, value in ref.CAMPAIGN_STYLE.items():
        ground, seal = assets.get((key, "background")), assets.get((key, "seal"))
        x, y, width, height = (seal or {}).get("rect") or (0, 0, 0, 0)
        found.append({"id": key, "label": value["label"], "preview": (ground or {}).get("preview_url", ""),
                      "seal": (seal or {}).get("preview_url", ""),
                      "box": [x / 1080, y / 1350, width / 1080, height / 1350]})
    found += [{"id": key, "label": value["label"], "preview": memory.learned_preview(key), "seal": "", "box": [0, 0, 0, 0]}
              for key, value in memory.learned_campaigns().items()]
    return sorted(found, key=lambda item: item["label"].casefold())


def _clear(page: GraphicsPage) -> None:
    """Tira a arte antiga. Texto, forma e foto que a pessoa acrescentou continuam."""
    for node_id in _art_ids(page):
        node = page.node(node_id)
        if node is not None and (node.metadata.get("reference_flyer") or node.metadata.get("campaign_art") or node.metadata.get("campaign_date")):
            page.remove_node(node_id, recursive=True)
    for key in _KEYS:
        page.metadata.pop(key, None)


def change_campaign(session, campaign_id: str, *, page_ids: list[str] | None = None) -> dict[str, Any]:
    """Uma ação desfazível. Sem ``page_ids``, vale para todas as páginas montadas."""
    learned = memory.is_learned_campaign(campaign_id)
    if not learned and campaign_id not in ref.CAMPAIGN_STYLE:
        raise ValueError("Campanha não encontrada.")
    document = session.document
    pages = [page for page in document.pages if (page_ids is None or page.id in page_ids) and page.metadata.get("reference_flyer")]
    if not pages:
        raise ValueError("Monte o encarte antes de trocar a campanha.")
    if any(slot.locked for page in pages for slot in _filled(page)):
        raise ValueError("Há ofertas bloqueadas nestas páginas. Desbloqueie antes de trocar a campanha.")
    if any(not ref.is_reference_slot(slot) for page in pages for slot in _filled(page)):
        raise ValueError("Estas páginas não foram montadas pelo estúdio.")
    active = document.active_page_id
    # A capa é a primeira página de vários produtos: a de um produto só, com estrela, não toma o lugar dela.
    built = [page for page in document.pages if page.metadata.get("reference_flyer")]
    cover = next((page.id for page in built if len(_filled(page)) > 1), built[0].id if built else "")
    extra = 0
    with session.transaction("Trocar campanha"):
        for page in pages:
            city = str(page.metadata.get("campaign_city") or document.metadata.get("reference_city") or "")
            date = str(page.metadata.get("campaign_date_display") or "")
            kept = [_with_hand(page, slot, colors=False) for slot in _filled(page)]
            old_label = campaign_label(str(page.metadata.get("campaign_id") or ""))
            layout = str((page.metadata.get("reference_layout") or {}).get("layout") or "")
            if _is_grid_page(page):
                layout = f"grid:{len(kept)}"
            _rebuild(session, page.id, [], "")
            _clear(page)
            document.active_page_id = page.id
            if learned:
                extra += _fill_learned(session, page, campaign_id, kept, city, date, opening=page.id == cover)
            else:
                ref.apply_reference_art(session, campaign_id, city=city, date=date,
                                        figure=shows_figure(0 if page.id == cover else 1, len(kept)))
                if len(kept) > COVER_PRODUCTS and figure_place(page) == "corner":
                    # Tudo não cabe ao lado do personagem: a capa fica leve e o resto vai para a página seguinte.
                    first = max(3, len(kept) - max(ref.LAYOUTS))
                    extra += _continue_page(session, page, campaign_id, kept[first:], city, date)
                    kept, document.active_page_id = kept[:first], page.id
                if kept:
                    valid = {row["id"] for row in layout_options(page, len(kept))["layouts"]}
                    _rebuild(session, page.id, kept, layout if layout in valid else adapted_layout(page, len(kept)))
            label = campaign_label(campaign_id)
            page.name = page.name.replace(old_label, label) if old_label and old_label in page.name else page.name
            if isinstance(page.metadata.get("auto_promotion"), dict):
                page.metadata["auto_promotion"]["campaign_id"] = campaign_id
        document.active_page_id = active if document.page(active) is not None else pages[0].id
        session.clear_selection()
    return {"pages": len(pages), "extra_pages": extra, "label": campaign_label(campaign_id)}


def _continue_page(session, page: GraphicsPage, campaign_id: str, kept: list[dict[str, Any]], city: str, date: str) -> int:
    document = session.document
    target = _next_page(document, page, 1)
    document.active_page_id = target.id
    ref.apply_reference_art(session, campaign_id, city=city, date=date, multi=len(kept) > 2)
    _rebuild(session, target.id, kept, adapted_layout(target, len(kept)))
    return 1


def _next_page(document, page: GraphicsPage, number: int) -> GraphicsPage:
    target = GraphicsPage(width=page.width, height=page.height, name=f"{page.name} ({number + 1})")
    for key in ("assembly_id", "auto_promotion"):
        if key in page.metadata:
            target.metadata[key] = dict(page.metadata[key]) if isinstance(page.metadata[key], dict) else page.metadata[key]
    document.pages.insert(document.pages.index(page) + number, target)
    return target


def _fill_learned(session, page: GraphicsPage, campaign_id: str, kept: list[dict[str, Any]], city: str, date: str,
                  *, opening: bool = False) -> int:
    """As campanhas vindas dos PPTX têm layout próprio; o que não couber vai para uma página ao lado."""
    document = session.document
    if len(kept) > MAX_PRODUCTS:
        raise ValueError(f"A página {page.name} tem produtos demais para esta campanha.")
    if not kept:
        layouts = memory._memory()[campaign_id]["layouts"]
        for slot in memory.build_learned_page(session, campaign_id, layouts[0]["id"], city=city, date=date, used=0):
            page.slots.pop(slot.id, None)
        return 0
    plan = memory.plan_learned_pages(campaign_id, [str(i) for i in range(len(kept))], opening=opening)
    target = page
    for number, planned in enumerate(plan):
        if number:
            target = _next_page(document, page, number)
        document.active_page_id = target.id
        slots = memory.build_learned_page(session, campaign_id, planned["layout"], city=city, date=date, used=planned["count"])
        for slot, index in zip(slots, planned["product_ids"], strict=True):
            _restore(session, slot, kept[int(index)])
        target.metadata["reference_layout"] = {"count": planned["count"], "source": "troca", "layout": planned["layout"]}
        memory.settle_cover(session, target)
    return len(plan) - 1
