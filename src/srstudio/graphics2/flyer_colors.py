"""Cores e logo do encarte pronto: ofertas, barra da cidade e barra da data mudam sem trocar a arte (Beta 2.17).

A escolha fica em ``page.metadata["flyer_colors"]``: trocar o layout, a data ou a cidade continua com ela; trocar o encarte começa de novo.
"""
from __future__ import annotations

import re
from functools import lru_cache
from typing import Any

from . import slot_inks
from .contrast import ink_on, mix, readable
from .model import GraphicsNode, GraphicsPage, NodeKind, SmartSlot, Transform

KEY = "flyer_colors"
PARTS = ("slots", "city", "date")
BARS = ("campaign_city_bar_node", "campaign_city_bar_low_node")
OWN = "flyer_own_colors"  # na peça: as cores que ela tinha antes da primeira troca
TOP, BOTTOM, ROUND = 1296.0, 1350.0, 24.0  # a barra da cidade é a mesma em todas as artes atuais
_SOLID = re.compile(r"#[0-9A-Fa-f]{6}")


def chosen(page: GraphicsPage, part: str) -> str:
    return str((page.metadata.get(KEY) or {}).get(part) or "")


def clean(color: object) -> str:
    """``#rrggbb`` em maiúsculas. O Windows às vezes manda ``#aarrggbb``."""
    text = str(color or "").strip()
    if re.fullmatch(r"#[0-9A-Fa-f]{8}", text):
        text = "#" + text[3:]
    if not _SOLID.fullmatch(text):
        raise ValueError("Escolha uma cor válida.")
    return text.upper()


# ---- Barra da cidade ------------------------------------------------------------------
@lru_cache(maxsize=64)
def _rounded(path: str) -> bool:
    """Se os cantos de cima da barra da arte são arredondados."""
    from PIL import Image
    try:
        with Image.open(path) as image:
            small = image.convert("RGB").resize((1080, 1350))
    except OSError:
        return True
    bar = small.getpixel((540, 1302))
    return any(max(abs(a - b) for a, b in zip(small.getpixel((x, 1299)), bar, strict=True)) > 34 for x in (4, 1075))


def paint_city(page: GraphicsPage, text: GraphicsNode) -> None:
    """Chame depois de escrever a cidade: a barra colorida entra atrás do texto, por cima da que está na arte."""
    color = chosen(page, "city")
    if not color:
        for key in BARS:
            node = page.node(str(page.metadata.pop(key, "") or ""))
            if node is not None:
                page.remove_node(node.id, recursive=True)
        return
    k = page.width / 1080.0
    if page.metadata.get("layout_memory"):  # artes antigas: a faixa fica onde está o texto
        box = text.rect.normalized()
        middle = (box.y + box.height / 2) / k
        half = max(13.0, float(text.style.get("font_size") or 20) / k * .72)
        top, bottom, around, z = max(0.0, middle - half), min(page.height / k, middle + half), 0.0, text.z_index - 1
    else:
        from .reference_flyers import reference_campaign_assets
        path = next((row["path"] for row in reference_campaign_assets() if row["id"] == page.metadata.get("campaign_background_asset")), "")
        top, bottom, around, z = TOP, BOTTOM, ROUND if _rounded(str(path)) else 0.0, -940
    for key, start in zip(BARS, (top, (top + bottom) / 2), strict=True):  # a de baixo tapa os cantos arredondados do pé
        node = page.node(str(page.metadata.get(key) or ""))
        if node is None:
            node = GraphicsNode(kind=NodeKind.RECT, name="Barra da cidade", locked=True, transform=Transform(width=10, height=10),
                                metadata={"reference_flyer": True, "campaign_city_bar": True})
            page.add_node(node)
            page.metadata[key] = node.id
        node.z_index = z
        node.transform = Transform(x=0, y=start * k, width=page.width, height=(bottom - start) * k)
        node.style = {"fill": color, "stroke_width": 0, "radius_ratio": around / (bottom - top) if key == BARS[0] else 0}
    text.style["color"] = ink_on(color, str(text.style.get("color") or "#FFFFFF"))


# ---- Ofertas --------------------------------------------------------------------------
def _pieces(page: GraphicsPage, slot: SmartSlot) -> list[GraphicsNode]:
    root = page.node(str(slot.metadata.get("root_node_id") or ""))
    if root is None:
        return []
    found = [page.node(node_id) for node_id in page.descendants(root.id)]
    parent = page.node(str(root.parent_id or ""))
    if parent is not None and parent.metadata.get("reference_strip"):  # a barra de preços e as divisórias são do grupo
        found += [node for child in parent.children if (node := page.node(child)) is not None and node.kind is NodeKind.RECT]
    return [node for node in found if node is not None]


def _campaign_colors(page: GraphicsPage) -> set[str]:
    """As cores do encarte que mudam junto com a das ofertas. Branco nunca muda."""
    from .layout_swap import _learned_color
    from .reference_flyers import CAMPAIGN_STYLE
    style = CAMPAIGN_STYLE.get(str(page.metadata.get("campaign_id") or "")) or {}
    learned = _learned_color(str(page.metadata.get("layout_memory") or "")) if page.metadata.get("layout_memory") else ""
    return {str(value).upper() for value in (style.get("color"), style.get("strip_name"), style.get("tag_name"), page.metadata.get("slot_theme_color"), learned) if value}


def paint_slots(page: GraphicsPage) -> int:
    """Pinta as ofertas da página com a cor escolhida, ou devolve as cores de antes. Diz quantas peças mudaram."""
    color = chosen(page, "slots")
    campaign = _campaign_colors(page)
    for slot in page.slots.values():
        slot_inks.release(page, slot)
    seen: set[str] = set()
    painted = 0
    for slot in page.slots.values():
        before = {str(slot.metadata.get("color_hex") or "").upper(), *campaign} - {"", "#FFFFFF"}
        for node in _pieces(page, slot):
            if node.id in seen:
                continue
            seen.add(node.id)
            own = node.metadata.get(OWN) or {}
            for key in ("fill", "stroke", "color"):
                value = str(node.style.get(key) or "")
                if not _SOLID.fullmatch(value):
                    continue
                if key in own and value.upper() != own[key]["now"]:
                    own = {name: row for name, row in own.items() if name != key}  # a pessoa mudou esta peça na mão: fica
                    continue
                if color:
                    if key not in own and value.upper() not in before:
                        continue
                    was = own[key]["was"] if key in own else value
                    now = readable(color, "#FFFFFF") if key == "color" else color
                    own = {**own, key: {"was": was, "now": now.upper()}}
                    node.style[key] = now
                elif key in own:
                    node.style[key] = own[key]["was"]
            if color and own:
                node.metadata[OWN] = own
                painted += 1
            else:
                node.metadata.pop(OWN, None)
    for slot in page.slots.values():
        if color:
            slot.metadata.setdefault("flyer_own_hex", slot.metadata.get("color_hex"))
            slot.metadata["color_hex"] = color
        elif "flyer_own_hex" in slot.metadata:
            slot.metadata["color_hex"] = slot.metadata.pop("flyer_own_hex")
        slot_inks.fit(page, slot)
    return painted


# ---- Comandos -------------------------------------------------------------------------
def _pages(session, page_ids: list[str] | None) -> list[GraphicsPage]:
    found = [page for page in session.document.pages if page.metadata.get("reference_flyer") and (not page_ids or page.id in page_ids)]
    if not found:
        raise ValueError("Monte o encarte antes de mudar as cores ou a logo.")
    return found


def repaint(session, page: GraphicsPage) -> None:
    from . import reference_flyers as ref
    from .date_label import show_label
    ref.set_reference_city(page, str(page.metadata.get("campaign_city") or ""))
    ref.set_reference_date(page, str(page.metadata.get("campaign_date_display") or ""))
    show_label(session.document, page)


def set_colors(session, parts: list[str], color: str, *, page_ids: list[str] | None = None) -> dict[str, Any]:
    """Cor vazia volta às originais. Uma ação desfazível."""
    parts = [part for part in PARTS if part in parts]
    if not parts:
        raise ValueError("Escolha o que vai mudar de cor.")
    color = clean(color) if color else ""
    pages = _pages(session, page_ids)
    painted = 0
    with session.transaction("Cores do encarte" if color else "Cores originais do encarte"):
        for page in pages:
            kept = {**(page.metadata.get(KEY) or {}), **dict.fromkeys(parts, color)}
            page.metadata[KEY] = {key: value for key, value in kept.items() if value}
            if not page.metadata[KEY]:
                page.metadata.pop(KEY)
            if "slots" in parts:
                painted += paint_slots(page)
            if "city" in parts or "date" in parts:
                repaint(session, page)
    return {"pages": len(pages), "color": color, "drawn": bool(color and "slots" in parts and not painted and any(page.slots for page in pages))}


def logos() -> list[dict[str, Any]]:
    """As logos de todos os encartes e as da galeria, sem repetir."""
    from . import reference_flyers as ref
    from .campaign_change import campaign_label
    from .flyer_gallery import gallery_items
    from .style_copy import _STORE_LOGOS
    found: dict[str, dict[str, Any]] = {}
    for row in ref.reference_campaign_assets():
        if row["kind"] == "seal":
            found.setdefault(row["sha256"], {"id": row["id"], "name": campaign_label(row["campaign_id"]), "preview_url": row["preview_url"], "path": row["path"]})
    for row in gallery_items():
        if row["kind"] == "logo" and row["id"] not in _STORE_LOGOS:
            found.setdefault(row["sha256"], {"id": row["id"], "name": row["name"], "preview_url": row["preview_url"], "path": row["path"]})
    return sorted(found.values(), key=lambda row: row["name"].casefold())


def _shape(path: str) -> tuple[float, ...]:
    """(largura, altura) da imagem e (esquerda, alto, direita, pé) do desenho, sem a sobra transparente."""
    from PIL import Image
    try:
        with Image.open(path) as image:
            image.thumbnail((400, 400))
            solid = image.convert("RGBA").getchannel("A").point(lambda value: 255 if value > 24 else 0).getbbox()
            return (*image.size, *(solid or (0, 0, *image.size)))
    except (OSError, ValueError, Image.DecompressionBombError) as error:
        raise ValueError("Não consegui abrir esta imagem.") from error


def set_logo(session, *, logo_id: str = "", path: str = "", page_ids: list[str] | None = None) -> dict[str, Any]:
    """Troca só a logo da promoção, no lugar e no tamanho da que estava."""
    from .campaign_tools import _asset_for_file, local_campaign_path
    if logo_id:
        row = next((item for item in logos() if item["id"] == logo_id), None)
        if row is None:
            raise ValueError("Logo não encontrada.")
        path = row["path"]
    pages = [page for page in _pages(session, page_ids) if _seal(page) is not None]
    if not pages:
        raise ValueError("Neste encarte a logo faz parte do desenho do fundo. Use outro encarte ou ponha a logo solta, mais abaixo.")
    wide, tall, left, top, right, foot = _shape(str(local_campaign_path(path)))
    drawn_w, drawn_h = right - left, foot - top
    with session.transaction("Trocar a logo da promoção"):
        asset = _asset_for_file(session.document, path)
        for page in pages:
            node = _seal(page)
            place = node.metadata.setdefault("flyer_logo_place", [node.transform.x, node.transform.y, node.transform.width, node.transform.height])
            x, y, width, height = place
            size = min(width * .97 / drawn_w, height * .93 / drawn_h)
            node.transform.x = x + width / 2 - (left + drawn_w / 2) * size
            node.transform.y = y + height / 2 - (top + drawn_h / 2) * size
            node.transform.width, node.transform.height = wide * size, tall * size
            node.style = {"fit": "fill"}
            node.asset_id, node.visible = asset, True
            page.metadata["campaign_seal_asset"] = logo_id or "arquivo"
    return {"pages": len(pages)}


def _seal(page: GraphicsPage) -> GraphicsNode | None:
    return page.node(str(page.metadata.get("campaign_seal_node") or ""))


def date_ring(color: str) -> str:
    return mix(color, "#FFFFFF", .35)


def inherit(session, source: GraphicsPage, target: GraphicsPage) -> None:
    """Página nova do mesmo encarte: nasce com as cores e a logo das outras."""
    if source is target or source.metadata.get("campaign_id") != target.metadata.get("campaign_id"):
        return
    old, new = _seal(source), _seal(target)
    if old is not None and new is not None and old.metadata.get("flyer_logo_place"):
        new.asset_id, new.style = old.asset_id, dict(old.style)
        new.transform = Transform(**{key: getattr(old.transform, key) for key in ("x", "y", "width", "height", "rotation")})
        new.metadata["flyer_logo_place"] = list(old.metadata["flyer_logo_place"])
        target.metadata["campaign_seal_asset"] = source.metadata.get("campaign_seal_asset")
    if source.metadata.get(KEY):
        target.metadata[KEY] = dict(source.metadata[KEY])
        paint_slots(target)
        repaint(session, target)
