"""O que a aba TV mostra: telas com as ofertas no lugar, estilos e opções; e o sorteio de combinações."""
from __future__ import annotations

from pathlib import Path
from random import Random
from typing import Any

from .layout_swap import _colors
from .model import GraphicsDocument
from .operations import _price_parts
from .reference_flyers import reference_prices
from .tv_layouts import LAYOUTS, plan_of
from .tv_motion import ENTRANCES, GIANTS, TRANSITIONS, TURNS, Effect
from .tv_plan import FEWEST, PHOTOS, SPECIALS, duel_pair, offers, options, plan_walls, saved
from .tv_scenery import SCENES
from .tv_styles import STYLES
from .wall_export import ART_W, HEIGHT, WIDTH, date_of

EFFECT_NAMES = {"nenhum": "Nenhum", "brasas": "Brasas", "neve": "Neve", "confete": "Confete", "bolhas": "Bolhas", "estrelas": "Estrelas"}
ACCENTS = ("#FFD23F", "#FF8A1F", "#FF4D9D", "#39FFC8", "#7FE3FF", "#FFFFFF", "#FF3B30", "#8CE563")
SPECIAL_NAMES = {
    "leap": ("Produto que sai da tela", "O destaque vem do fundo de uma caixa e passa por cima da moldura, em 3D"),
    "alive": ("Foto viva", "Brilho passando nas fotos, gotas na bebida gelada e vapor no café e no pão"),
    "duel": ("Duelo de ofertas", "Duas ofertas se enfrentam no fim do vídeo, uma de cada lado"),
    "cart": ("Carrinho de compras", "Como um comercial gravado: o carrinho passa no mercado e as ofertas pulam para dentro"),
    "brand": ("Assinatura da loja", "Abre e fecha o vídeo com o logo do supermercado"),
}
LOOKS = ("transition", "entrance", "turns", "giant", "effect", "accent")


def _photo(document: GraphicsDocument, item: dict[str, Any]) -> str:
    asset = document.assets.get(str((item.get("photo") or {}).get("asset_id") or ""))
    for source in (getattr(asset, "source", ""), item["product"].get("image_path")):
        path = Path(str(source or ""))
        if str(source or "") and path.is_file():
            return path.resolve().as_uri()
    return ""


def _row(document: GraphicsDocument, key: str, item: dict[str, Any]) -> dict[str, Any]:
    product = item["product"]
    price, _promo = reference_prices(product, str(item.get("price_mode") or "auto"))
    try:
        reais, cents = _price_parts(price)
    except (TypeError, ValueError, ArithmeticError):
        reais, cents = "", ""
    return {"key": key, "name": str(product.get("display_name") or product.get("name") or product.get("original_name") or "Oferta"),
            "price": f"R$ {reais},{str(cents).strip(',. ')}" if reais else "", "photo": _photo(document, item)}


def desk(document: GraphicsDocument) -> dict[str, Any]:
    """Retrato do painel para a tela. Posições vão de 0 a 1 dentro das três TVs."""
    rows, walls, chosen = offers(document), plan_walls(document), options(document)
    screens = []
    for wall in walls:
        plan = plan_of(wall.layout, len(wall.items))
        # Oferta repetida em mais de uma TV aparece uma vez só, no primeiro lugar dela.
        places = [next(spot.rect for spot in plan.spots if spot.item == number) for number in range(len(wall.items))]
        screens.append({
            "color": _colors(wall.page)[0], "date": date_of(wall.page), "arts": [x / WIDTH for x in plan.arts], "art_width": ART_W / WIDTH,
            "items": [{**_row(document, key, item), "lead": place == 0, "giant": wall.giants.index(place) + 1 if place in wall.giants else 0,
                       "x": cell.x / WIDTH, "y": cell.y / HEIGHT, "w": cell.width / WIDTH, "h": cell.height / HEIGHT}
                      for place, (key, item, cell) in enumerate(zip(wall.keys, wall.items, places, strict=True))]})
    pair = [walls[number].keys[place] for number, place in duel_pair(document, walls)]
    for screen in screens:
        for row in screen["items"]:
            row["duel"] = row["key"] in pair
    hidden = [key for key in saved(document).get("hidden") or [] if key in rows]
    return {
        "options": chosen, "screens": screens, "hidden": [_row(document, key, rows[key][1]) for key in hidden], "total": len(rows),
        "own_screens": isinstance(saved(document).get("screens"), list) or bool(hidden) or isinstance(saved(document).get("giants"), list),
        "started": bool(saved(document)), "most": LAYOUTS[chosen["layout"]].most, "fewest": FEWEST,
        "layouts": [{"id": key, "label": layout.label, "detail": layout.detail, "most": layout.most} for key, layout in LAYOUTS.items()],
        "photos": [{"id": key, "label": label} for key, label in PHOTOS.items()],
        "styles": [{"id": key, "label": style.label, "detail": style.detail, "kind": style.kind, "effect": style.effect, "accent": style.accent, "face": style.face,
                    **{part: getattr(style, part) for part in ("transition", "entrance", "turns", "giant")}} for key, style in STYLES.items()],
        "choices": {**{part: [{"id": key, "label": value[0]} for key, value in table.items()]
                       for part, table in (("transition", TRANSITIONS), ("entrance", ENTRANCES), ("turns", TURNS), ("giant", GIANTS))},
                    "effect": [{"id": key, "label": label} for key, label in EFFECT_NAMES.items()]},
        "accents": list(ACCENTS),
        "specials": [{"id": key, "label": SPECIAL_NAMES[key][0], "detail": SPECIAL_NAMES[key][1]} for key in SPECIAL_NAMES if key in SPECIALS],
        "scenes": [{"id": key, "label": label, "detail": detail} for key, (label, detail) in SCENES.items()],
        "duel": [row["name"] for key in pair for screen in screens for row in screen["items"] if row["key"] == key],
        "duel_chosen": len(saved(document).get("duel") or []),
    }


def surprise(seed: int | None = None) -> dict[str, str]:
    """Uma combinação nova de peças, sempre de cartões."""
    chance = Random(seed)
    return {"transition": chance.choice([*TRANSITIONS]), "entrance": chance.choice([*ENTRANCES]), "turns": chance.choice([*TURNS]),
            "giant": chance.choice([*GIANTS]), "effect": chance.choice([*Effect.KINDS, "nenhum"]), "accent": chance.choice(ACCENTS)}
