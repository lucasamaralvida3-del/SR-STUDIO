"""A planilha mudou depois do encarte pronto: mostra a diferença e atualiza a página.

Preço, nome e limite mudam no lugar. Produto novo entra no espaço de quem saiu; sem
troca possível, vai para a página do mesmo enunciado e só essa página se ajusta.
Nada é aplicado sem a pessoa ver a lista, e tudo volta com um Desfazer.
"""
from __future__ import annotations

import copy
from collections import Counter
from pathlib import Path
from typing import Any

from . import flyer_check as check
from . import reference_flyers as ref
from .product_categories import category_of
from .sheet_sections import _section_of, section_key

PENDING = "pending_products"
# Com menos produtos em comum do que isto, é outra promoção e não uma correção desta.
SAME_PROMOTION = .5


def _section(product: dict[str, Any]) -> str:
    return section_key(_section_of(product)[0])


def _filled(document):
    return [(index, page, slot) for index, page in enumerate(document.pages, 1) for slot in check._filled(page)]


def same_promotion(document, products: list[dict[str, Any]]) -> bool:
    """A lista nova é desta promoção? Sem encarte montado, não há o que preservar."""
    placed = [check._snapshot(slot) for _index, _page, slot in _filled(document)]
    catalog = check._Catalog(products)
    found = sum(catalog.find(item, same_sheet=False) is not None for item in placed)
    return bool(placed) and found / len(placed) >= SAME_PROMOTION


def _pending(document) -> list[dict[str, Any]]:
    found = document.metadata.get(PENDING)
    return [copy.deepcopy(p) for p in found if isinstance(p, dict)] if isinstance(found, list) else []


def new_sheet(document, source: str | Path = "") -> list[dict[str, Any]]:
    """Produtos da planilha escolhida ou, sem arquivo, os que o SR Studio trouxe."""
    from .catalog_identity import stabilize_product_ids
    products = check._read_sheet(source) if source else _pending(document)
    if not products:
        raise ValueError("Não há planilha nova para comparar.")
    stabilize_product_ids(products)
    return products


def plan(document, products: list[dict[str, Any]], previous: list[dict[str, Any]]) -> dict[str, Any]:
    """O que fazer com quem entrou e quem saiu. Só lê."""
    from .layout_swap import _is_automatic, adapted_layout
    catalog, before = check._Catalog(products), check._Catalog(previous)
    gone, used = [], set()
    counts, free, sections, kinds = Counter(), Counter(), {}, {}
    for page in document.pages:
        counts[page.id] = len(check._filled(page))
        free[page.id] = sum(not slot.product_id and not slot.locked and ref.is_reference_slot(slot) for slot in page.slots.values())
    for index, page, slot in _filled(document):
        placed = check._snapshot(slot)
        sections.setdefault(page.id, set()).add(_section(placed))
        kinds.setdefault(page.id, Counter())[category_of(placed)] += 1
        product = catalog.find(placed, same_sheet=False)
        if product is not None:
            used.add(check._id(product))
        else:
            gone.append({"name": check._name(placed), "page": index, "page_id": page.id, "slot_id": slot.id, "product_id": slot.product_id,
                         "locked": slot.locked, "_product": placed, "replaced_by": ""})
    # "Novo" é quem não existia na lista anterior: o que você deixou de fora antes continua de fora.
    new = [p for p in products if check._id(p) not in used and before.find(p, same_sheet=False) is None]
    rows = []
    taken: set[int] = set()

    def row(product, **extra) -> None:
        rows.append({"name": check._name(product), "product_id": check._id(product), "price": check._price_text(check._wanted(product, "auto")),
                     "page": 0, "page_id": "", "replaces": "", "slot_id": "", "why": "", **extra})

    waiting = []
    for product in new:
        if not check._wanted(product, "auto")[0]:
            row(product, why="Sem preço na planilha")
            continue
        places = [i for i, item in enumerate(gone) if i not in taken and not item["locked"] and _section(item["_product"]) == _section(product)]
        same = [i for i in places if category_of(gone[i]["_product"]) == category_of(product)]
        if places:
            chosen = (same or places)[0]
            taken.add(chosen)
            item = gone[chosen]
            item["replaced_by"] = check._name(product)
            row(product, page=item["page"], page_id=item["page_id"], replaces=item["name"], slot_id=item["slot_id"])
        else:
            waiting.append(product)
    numbers = {page.id: index for index, page in enumerate(document.pages, 1)}
    for product in waiting:
        own = [page for page in document.pages if _section(product) in sections.get(page.id, ())]
        kind = category_of(product)
        own.sort(key=lambda page: (not free[page.id], not kinds.get(page.id, {}).get(kind), counts[page.id], numbers[page.id]))
        target = next((page for page in own if free[page.id]
                       or _is_automatic(page) and adapted_layout(page, counts[page.id] + 1)), None)
        if target is None:
            row(product, why="As páginas deste enunciado já estão cheias" if own else "O encarte não tem página deste enunciado")
            continue
        if free[target.id]:
            free[target.id] -= 1
        counts[target.id] += 1
        row(product, page=numbers[target.id], page_id=target.id)
    for item in gone:
        item.pop("_product")
    return {"new": rows, "gone": gone}


def renamed(slot_text: str, placed: dict[str, Any], product: dict[str, Any]) -> str:
    """Nome novo da planilha, se ninguém escreveu outro nome em cima no encarte."""
    old, new = check._plain(placed.get("original_name")), check._plain(product.get("original_name"))
    if not old or not new or old == new:
        return ""
    shown = " ".join(check._name(placed).split()).casefold()
    if slot_text and slot_text.casefold() != shown:
        return ""
    return " ".join(check._name(product).split())


def _names(document, products: list[dict[str, Any]]) -> list[dict[str, Any]]:
    catalog, found = check._Catalog(products), []
    for index, page, slot in _filled(document):
        placed = check._snapshot(slot)
        product = catalog.find(placed, same_sheet=False)
        name = renamed(check._node_text(page, slot, "name"), placed, product) if product is not None else ""
        if name:
            found.append({"name": check._name(placed), "page": index, "old": check._name(placed), "new": name, "locked": slot.locked})
    return found


def preview(document, source: str | Path = "") -> dict[str, Any]:
    """Tudo o que muda no encarte com a planilha nova; não altera nada."""
    products = new_sheet(document, source)
    previous = [p for p in document.metadata.get("products") or [] if isinstance(p, dict)]
    report = check.compare_sheet(document, products)
    steps = plan(document, products, previous)
    name = Path(source).name if source else _sheet_name(products)
    return {**report, **steps, "names": _names(document, products), "source": str(source), "file": name,
            "fits": sum(bool(item["page"]) for item in steps["new"]),
            # Planilha de um setor só não pode esvaziar o resto do encarte sem querer.
            "suggest_removal": bool(steps["gone"]) and len(steps["gone"]) <= max(1, report["placed"] // 4)}


def _sheet_name(products: list[dict[str, Any]]) -> str:
    files = Counter(Path(str((p.get("metadata") or {}).get("source_file") or "").replace("\\", "/")).name for p in products)
    return next((name for name, _count in files.most_common() if name), "Planilha importada no SR Studio")


def _install_pending(session) -> None:
    """A lista que veio do SR Studio passa a ser a do encarte."""
    from .legacy_image_bank_bridge import complete_product_image
    from .product_image_library import read_product_links
    from .sheet_sections import adopt_studio_sheet
    document = session.document
    products = new_sheet(document)
    links = read_product_links()
    products = [complete_product_image(product, manual_links=links) for product in products]
    check.remember_sheet_values(products)
    document.metadata["products"] = products
    document.metadata["product_catalog_count"] = len(products)
    for key in ("promo_date", "product_catalog_period"):
        document.metadata.pop(key, None)
    adopt_studio_sheet(document)
    from .campaign_tools import update_campaign_date
    for page in document.pages:
        if page.metadata.get("campaign_date_node") or page.metadata.get("campaign_background_node"):
            update_campaign_date(document, page)


def apply(session, source: str | Path = "", *, add_new: bool = True, remove_gone: bool = True) -> dict[str, Any]:
    """Atualiza o encarte numa única ação desfazível."""
    from .layout_swap import _is_automatic, _restore, _take_out, send_to_page
    document = session.document
    report = preview(document, source)
    if not report["matched"]:
        raise ValueError("Nenhum produto do encarte está nesta planilha. Use Importar para começar outro encarte.")
    previous = [copy.deepcopy(p) for p in document.metadata.get("products") or [] if isinstance(p, dict)]
    result = {"added": 0, "removed": 0, "removed_pages": 0, "left_out": []}
    with session.transaction("Atualizar o encarte pela planilha"):
        active = document.active_page_id
        updated = check.apply_price_update(session, source, install=None if source else _install_pending, rename=True)
        document = session.document
        document.metadata.pop(PENDING, None)
        products = [p for p in document.metadata.get("products") or [] if isinstance(p, dict)]
        by_id = {check._id(p): p for p in products}
        steps = plan(document, products, previous)
        swapped: set[str] = set()
        if add_new and remove_gone:
            for item in steps["new"]:
                if not item["replaces"]:
                    continue
                page = document.page(item["page_id"])
                slot = page.slots[item["slot_id"]]
                if not ref.is_reference_slot(slot):
                    continue
                document.active_page_id = page.id
                _restore(session, slot, {"product": copy.deepcopy(by_id[item["product_id"]]), "photo": None,
                                         "price_mode": slot.metadata.get("price_mode"), "locked": False})
                swapped.add(item["slot_id"])
                result["added"] += 1
                result["removed"] += 1
        if remove_gone:
            for item in steps["gone"]:
                page = document.page(item["page_id"])
                if item["slot_id"] in swapped or item["locked"] or page is None:
                    continue
                # A página se refaz a cada saída: procura pelo produto, não pelo espaço antigo.
                slot = next((s for s in check._filled(page) if s.product_id == item["product_id"]), None)
                if slot is None:
                    continue
                document.active_page_id = page.id
                if not _is_automatic(page) and ref.is_reference_slot(slot):
                    ref.release_reference_slot(session, page, slot)
                else:
                    result["removed_pages"] += _take_out(session, page, slot)
                result["removed"] += 1
        if add_new:
            # As páginas mudaram: escolhe de novo o lugar de quem ainda não entrou.
            for item in plan(document, products, previous)["new"]:
                if item["page_id"] and not item["replaces"]:
                    try:
                        send_to_page(session, page_id=item["page_id"], product_id=item["product_id"])
                        result["added"] += 1
                        continue
                    except ValueError as error:
                        item["why"] = str(error)
                result["left_out"].append({"name": item["name"], "why": item["why"] or "Entraria no lugar de um produto que ficou"})
        document.active_page_id = active if document.page(active) is not None else document.pages[0].id
        session.clear_selection()
    return {**report, **result, "updated": updated["updated"]}


def keep_flyer(session) -> None:
    """Fica com o encarte como está; a lista nova vale para conferir e para os próximos."""
    with session.transaction("Usar a lista nova"):
        _install_pending(session)
        session.document.metadata.pop(PENDING, None)


def message(result: dict[str, Any]) -> str:
    def some(number: int, one: str, many: str) -> str:
        return f"{number} {one if number == 1 else many}" if number else ""
    parts = [some(len(result["changes"]), "preço ou limite", "preços ou limites"), some(len(result["names"]), "nome", "nomes"),
             some(result["added"], "produto novo", "produtos novos"), some(result["removed"], "retirado", "retirados")]
    parts = [part for part in parts if part]
    text = "Encarte atualizado: " + ", ".join(parts) + "." if parts else "O encarte já estava igual à planilha."
    if result["left_out"]:
        text += f" {len(result['left_out'])} ainda fora do encarte."
    return text

