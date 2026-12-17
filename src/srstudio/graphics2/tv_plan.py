"""O que a pessoa escolheu na aba TV: telas, destaques e jeito da animação.

Fica guardado no próprio encarte (``metadata["tv"]``), com desfazer. Sem escolha
nenhuma, o painel se monta sozinho: até 11 ofertas por tela, o destaque de cada
página abrindo a tela e tomando as três TVs no fim dela.
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any

from . import reference_flyers as ref
from .grid_flyers import discount
from .layout_swap import _filled, _remembered
from .model import GraphicsDocument, GraphicsPage
from .page_lead import lead_slots

KEY = "tv"
PER_WALL = 11
OPTIONS: dict[str, Any] = {
    "layout": "solto", "photo": "solta", "style": "risco", "pace": "normal", "who": "todas", "per_wall": PER_WALL, "opening": False, "open_left": "", "open_right": "", "note": "",
    # Vazio: o que o estilo já traz.
    "transition": "", "entrance": "", "turns": "", "giant": "", "effect": "", "accent": "",
    # Efeitos especiais: todos começam desligados, e desligar volta ao painel de sempre.
    "scene": "", "alive": False, "leap": False, "duel": False, "cart": False, "brand": False, "brand_text": "",
}
SPECIALS = ("alive", "leap", "duel", "cart", "brand")
PACES = {"calma": 1.35, "normal": 1.0, "rapida": .72}
WHO = ("todas", "destaques", "nenhuma")
PHOTOS = {"solta": "Solta", "tela": "Enche a TV", "quadro": "No quadro"}
FEWEST = 3


@dataclass(slots=True)
class Wall:
    """Uma tela do painel: a página que empresta a arte e os produtos, o destaque primeiro."""

    page: GraphicsPage
    items: list[dict[str, Any]]
    keys: list[str] = field(default_factory=list)
    giants: list[int] = field(default_factory=list)  # quem toma as três TVs, na ordem
    layout: str = "cartoes"


def split_walls(count: int, most: int = PER_WALL) -> list[int]:
    if count <= 0:
        return []
    walls = -(-count // most)
    return [count // walls + (i < count % walls) for i in range(walls)]


def saved(document: GraphicsDocument) -> dict[str, Any]:
    found = document.metadata.get(KEY)
    return found if isinstance(found, dict) else {}


def options(document: GraphicsDocument) -> dict[str, Any]:
    """Opções válidas; valor estranho volta para o padrão."""
    from .tv_layouts import LAYOUTS
    from .tv_motion import ENTRANCES, GIANTS, TRANSITIONS, TURNS, Effect
    from .tv_scenery import SCENES
    from .tv_styles import STYLES
    chosen = {**OPTIONS, **{key: value for key, value in (saved(document).get("options") or {}).items() if key in OPTIONS}}
    valid = {"layout": LAYOUTS, "photo": PHOTOS, "style": STYLES, "pace": PACES, "who": WHO}
    for key, allowed in valid.items():
        if not isinstance(chosen[key], str) or chosen[key] not in allowed:
            chosen[key] = OPTIONS[key]
    for key, allowed in (("transition", TRANSITIONS), ("entrance", ENTRANCES), ("turns", TURNS), ("giant", GIANTS), ("effect", (*Effect.KINDS, "nenhum")),
                         ("scene", SCENES)):
        if chosen[key] and chosen[key] not in allowed:
            chosen[key] = ""
    accent = str(chosen["accent"])
    if accent and not (len(accent) == 7 and accent[0] == "#" and all(c in "0123456789abcdefABCDEF" for c in accent[1:])):
        chosen["accent"] = ""
    chosen["per_wall"] = min(PER_WALL, max(FEWEST, int(chosen["per_wall"] or PER_WALL)))
    for key in ("open_left", "open_right", "note", "brand_text"):
        chosen[key] = " ".join(str(chosen[key] or "").split())[:40]
    for key in ("opening", *SPECIALS):
        chosen[key] = bool(chosen[key])
    return chosen


def offers(document: GraphicsDocument) -> dict[str, tuple[GraphicsPage, dict[str, Any], bool]]:
    """Todas as ofertas montadas, na ordem do encarte: chave -> (página, produto, é destaque da página)."""
    found: dict[str, tuple[GraphicsPage, dict[str, Any], bool]] = {}
    for page in document.pages:
        leads = {slot.id for slot in lead_slots(page)}
        for slot in _filled(page):
            if not ref.is_reference_slot(slot):
                continue
            item = _remembered(page, slot)
            product = item["product"]
            # Código e nome: a planilha da semana que vem repete os números das linhas, não os produtos.
            base = "|".join(str(value) for value in (product.get("code"), product.get("original_name") or product.get("name")) if value) or slot.id
            key, number = base, 2
            while key in found:
                key, number = f"{base}#{number}", number + 1
            found[key] = (page, item, slot.id in leads)
    return found


def most_of(chosen: dict[str, Any]) -> int:
    """Ofertas por tela: o que a pessoa pediu, até onde o layout aguenta."""
    from .tv_layouts import LAYOUTS
    return min(chosen["per_wall"], LAYOUTS[chosen["layout"]].most)


def _automatic(rows: dict[str, tuple[GraphicsPage, dict[str, Any], bool]], most: int) -> list[list[str]]:
    """Junta as páginas da mesma campanha e divide por igual; o destaque abre cada tela."""
    groups: dict[str, list[str]] = {}
    for key, (page, _item, _lead) in rows.items():
        groups.setdefault(str(page.metadata.get("campaign_id") or page.id), []).append(key)
    screens = []
    for keys in groups.values():
        sizes = split_walls(len(keys), most)
        order = sorted(range(len(keys)), key=lambda i: (not rows[keys[i]][2], -discount(rows[keys[i]][1]["product"]), i))
        leads = sorted(order[: len(sizes)])
        rest = [key for i, key in enumerate(keys) if i not in leads]
        for lead, size in zip(leads, sizes, strict=True):
            screens.append([keys[lead], *rest[: size - 1]])
            rest = rest[size - 1:]
    return screens


def screens_of(document: GraphicsDocument, rows=None) -> list[list[str]]:
    """Chaves por tela, já acertadas com o que existe hoje no encarte."""
    rows = offers(document) if rows is None else rows
    plan, hidden = saved(document), set(saved(document).get("hidden") or [])
    shown = {key: row for key, row in rows.items() if key not in hidden}
    chosen = options(document)
    most = most_of(chosen)
    kept = plan.get("screens")
    if not isinstance(kept, list):
        return _automatic(shown, most)
    from .tv_layouts import LAYOUTS
    limit = LAYOUTS[chosen["layout"]].most
    used: set[str] = set()
    screens: list[list[str]] = []
    for screen in kept:
        keys = [key for key in screen if key in shown and not (key in used or used.add(key))]
        # Layout com menos lugares: a tela montada à mão vira duas ou mais, na mesma ordem.
        for size in split_walls(len(keys), limit):
            screens.append(keys[:size])
            keys = keys[size:]
    # Produto que entrou depois no encarte vai para a última tela da campanha dele que tiver lugar.
    for key, (page, _item, _lead) in shown.items():
        if any(key in screen for screen in screens):
            continue
        campaign = page.metadata.get("campaign_id")
        home = next((screen for screen in reversed(screens) if len(screen) < most and shown[screen[0]][0].metadata.get("campaign_id") == campaign), None)
        if home is None:
            screens.append([key])
        else:
            home.append(key)
    return screens


def plan_walls(document: GraphicsDocument) -> list[Wall]:
    from .tv_layouts import LAYOUTS
    rows = offers(document)
    screens = screens_of(document, rows)
    chosen, layout = saved(document).get("giants"), options(document)["layout"]
    pages: dict[str, int] = {}
    walls = []
    for keys in screens:
        page = rows[keys[0]][0]
        campaign = str(page.metadata.get("campaign_id") or page.id)
        same = [p for p in document.pages if str(p.metadata.get("campaign_id") or p.id) == campaign and _filled(p)]
        place = pages.get(campaign, 0)
        pages[campaign] = place + 1
        # Com uma oferta por TV todas já aparecem enormes: só vira destaque quem a pessoa marcar.
        automatic = [0] if LAYOUTS[layout].most > 3 else []
        giants = automatic if not isinstance(chosen, list) else sorted((keys.index(key) for key in chosen if key in keys), key=lambda i: chosen.index(keys[i]))
        walls.append(Wall(same[min(place, len(same) - 1)], [rows[key][1] for key in keys], keys, giants, layout))
    return walls


def duel_pair(document: GraphicsDocument, walls: list[Wall]) -> list[tuple[int, int]]:
    """Quem se enfrenta: as duas que a pessoa marcou ou, sem escolha, o destaque mais forte e o rival mais parecido."""
    from .product_categories import category_of
    marked = [(number, wall.keys.index(key)) for key in saved(document).get("duel") or [] for number, wall in enumerate(walls) if key in wall.keys]
    everyone = [(number, place) for number, wall in enumerate(walls) for place in range(len(wall.items))]

    def product(at: tuple[int, int]) -> dict[str, Any]:
        return walls[at[0]].items[at[1]]["product"]
    if not marked:
        stars = [(number, place) for number, wall in enumerate(walls) for place in (wall.giants or [0])]
        marked = sorted(stars, key=lambda at: -discount(product(at)))[:1]
    if len(marked) == 1:
        rivals = [at for at in everyone if at not in marked]
        if not rivals:
            return []
        kind = category_of(product(marked[0]))
        marked.append(min(rivals, key=lambda at: (category_of(product(at)) != kind, at[1] not in (walls[at[0]].giants or [0]), -discount(product(at)), at)))
    return marked[:2]


def cart_picks(walls: list[Wall], most: int = 9) -> list[tuple[int, int]]:
    """As ofertas do carrinho: os destaques primeiro, depois as outras, uma tela de cada vez."""
    found: list[tuple[int, int]] = []
    for depth in range(max((len(wall.items) for wall in walls), default=0)):
        for number, wall in enumerate(walls):
            order = [*(wall.giants or [0]), *(place for place in range(len(wall.items)) if place not in (wall.giants or [0]))]
            if depth < len(order):
                found.append((number, order[depth]))
    return found[:most]


# --------------------------------------------------------------------------
# Escolhas da pessoa
# --------------------------------------------------------------------------
@contextmanager
def _edit(session, label: str) -> Iterator[dict[str, Any]]:
    """Uma ação desfazível sobre uma cópia das escolhas."""
    import copy
    plan = copy.deepcopy(saved(session.document))
    yield plan  # erro aqui dentro não muda nada
    session.set_metadata(label, KEY, plan)


def _fixed(session, plan: dict[str, Any]) -> list[list[str]]:
    """Daqui em diante as telas são as da pessoa, e não mais as automáticas."""
    plan["screens"] = [list(screen) for screen in screens_of(session.document)]
    return plan["screens"]


def _giants(session, plan: dict[str, Any]) -> list[str]:
    if not isinstance(plan.get("giants"), list):
        plan["giants"] = [wall.keys[place] for wall in plan_walls(session.document) for place in wall.giants]
    return plan["giants"]


def _find(screens: list[list[str]], key: str) -> tuple[int, int]:
    for number, screen in enumerate(screens):
        if key in screen:
            return number, screen.index(key)
    raise ValueError("Esta oferta não está em nenhuma tela do painel.")


def _name(session, key: str) -> str:
    row = offers(session.document).get(key)
    if row is None:
        raise ValueError("Esta oferta não está mais no encarte.")
    product = row[1]["product"]
    return str(product.get("display_name") or product.get("name") or product.get("original_name") or "A oferta")


def set_options(session, values: dict[str, Any]) -> str:
    unknown = set(values) - set(OPTIONS)
    if unknown:
        raise ValueError("Opção do painel desconhecida.")
    with _edit(session, "Painel da TV") as plan:
        before = options(session.document)
        chosen = {**(plan.get("options") or {}), **values}
        if "style" in values and values["style"] != before["style"]:
            # Estilo novo chega inteiro: as trocas de peça eram do estilo anterior.
            for key in ("transition", "entrance", "turns", "giant", "effect", "accent"):
                if key not in values:
                    chosen.pop(key, None)
        plan["options"] = {key: value for key, value in chosen.items() if value != OPTIONS[key]}
        if "per_wall" in values and values["per_wall"] != before["per_wall"]:
            plan.pop("screens", None)
        if not plan["options"]:
            plan.pop("options")
    return "Painel atualizado."


def make_lead(session, key: str) -> str:
    name = _name(session, key)
    with _edit(session, "Destaque da tela") as plan:
        giants = plan.get("giants")
        screens = _fixed(session, plan)
        number, place = _find(screens, key)
        old = screens[number][0]
        screens[number][0], screens[number][place] = screens[number][place], old
        if isinstance(giants, list) and old in giants and key not in giants:
            giants[giants.index(old)] = key
    return f"{name} abre a tela {number + 1}."


def set_giant(session, key: str, on: bool) -> str:
    name = _name(session, key)
    with _edit(session, "Destaque nas 3 TVs") as plan:
        _find(screens_of(session.document), key)
        giants = _giants(session, plan)
        if on and key not in giants:
            giants.append(key)
        elif not on and key in giants:
            giants.remove(key)
    return f"{name} toma as 3 TVs." if on else f"{name} não toma mais as 3 TVs."


def set_duel(session, key: str, on: bool) -> str:
    """Marca quem entra no duelo. São sempre duas: a terceira tira a mais antiga."""
    name = _name(session, key)
    with _edit(session, "Duelo de ofertas") as plan:
        _find(screens_of(session.document), key)
        pair = [k for k in plan.get("duel") or [] if k != key]
        plan["duel"] = [*pair, key][-2:] if on else pair
        if not plan["duel"]:
            plan.pop("duel")
        if on:
            plan["options"] = {**(plan.get("options") or {}), "duel": True}
    return f"{name} está no duelo." if on else f"{name} saiu do duelo."


def hide(session, key: str) -> str:
    name = _name(session, key)
    with _edit(session, "Tirar da TV") as plan:
        if len(offers(session.document)) - len(set(plan.get("hidden") or []) | {key}) < 1:
            raise ValueError("O painel precisa de pelo menos uma oferta.")
        if isinstance(plan.get("screens"), list):
            plan["screens"] = [[k for k in screen if k != key] for screen in plan["screens"]]
        if isinstance(plan.get("giants"), list):
            plan["giants"] = [k for k in plan["giants"] if k != key]
        if key in (plan.get("duel") or []):
            plan["duel"] = [k for k in plan["duel"] if k != key]
        plan["hidden"] = [*(k for k in plan.get("hidden") or [] if k != key), key]
    return f"{name} saiu do painel. No encarte continua igual."


def show(session, key: str) -> str:
    name = _name(session, key)
    with _edit(session, "Voltar para a TV") as plan:
        plan["hidden"] = [k for k in plan.get("hidden") or [] if k != key]
        if not plan["hidden"]:
            plan.pop("hidden")
    return f"{name} voltou para o painel."


def swap(session, key: str, other: str) -> str:
    """Troca duas ofertas de lugar, na mesma tela ou entre telas."""
    _name(session, key)
    _name(session, other)
    with _edit(session, "Trocar ofertas no painel") as plan:
        screens = _fixed(session, plan)
        (a, i), (b, j) = _find(screens, key), _find(screens, other)
        screens[a][i], screens[b][j] = other, key
    return "Ofertas trocadas de lugar no painel."


def move(session, key: str, screen: int) -> str:
    """Leva a oferta para o fim de outra tela; o número depois da última cria uma tela."""
    from .tv_layouts import LAYOUTS
    name = _name(session, key)
    with _edit(session, "Mudar a oferta de tela") as plan:
        screens = _fixed(session, plan)
        number, _place = _find(screens, key)
        if not 0 <= screen <= len(screens):
            raise ValueError("Tela não encontrada.")
        if screen == number:
            return f"{name} já está nesta tela."
        limit = LAYOUTS[options(session.document)["layout"]].most
        if screen < len(screens) and len(screens[screen]) >= limit:
            raise ValueError(f"A tela {screen + 1} já está com {limit} ofertas, o máximo deste layout. Troque com uma delas.")
        if screen == len(screens):
            screens.append([])
        screens[number].remove(key)
        screens[screen].append(key)
        plan["screens"] = [row for row in screens if row]
    return f"{name} foi para a tela {min(screen, len(plan['screens']) - 1) + 1}."


def reset(session, *, everything: bool = False) -> str:
    """Telas e destaques voltam ao automático; as escolhas da animação só se pedirem."""
    with _edit(session, "Painel automático") as plan:
        for key in ("screens", "giants", "hidden", "duel", *(("options",) if everything else ())):
            plan.pop(key, None)
    return "As telas voltaram para a montagem automática."
