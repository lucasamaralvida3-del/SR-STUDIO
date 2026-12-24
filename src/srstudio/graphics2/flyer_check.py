"""Conferência do encarte com a planilha e atualização de preços em encarte pronto.

Nada aqui muda a cena sozinho: ``check_flyer`` só lê; ``use_sheet_prices`` e
``apply_price_update`` trocam preço, unidade e limite e preservam layout, fotos e
ajustes feitos à mão.
"""
from __future__ import annotations

import copy
from pathlib import Path
from typing import Any, Iterable

from . import reference_flyers as ref
from .model import GraphicsPage, NodeKind, SmartSlot
from .sheet_sections import _section_of, section_key, split_sections
from .date_label import show_label
from srstudio.posters.validity import is_over, validity_note

# Campos que mandam no preço impresso; nome, foto e categoria não entram.
PRICE_FIELDS = ("price", "app_price", "club_price", "promotion_price", "retail_price", "wholesale_price", "unit", "cpf_limit",
                "limit")
SHEET_KEY = "sheet_values"


# --------------------------------------------------------------------------
# Produto da planilha x oferta da página
# --------------------------------------------------------------------------
def _id(product: dict[str, Any]) -> str:
    return str(product.get("id") or product.get("product_id") or "")


def _name(product: dict[str, Any]) -> str:
    return str(product.get("display_name") or product.get("name") or product.get("original_name") or "Produto")


def _codes(product: dict[str, Any]) -> set[str]:
    return {text for key in ("code", "ean") if (text := str(product.get(key) or "").strip())}


def _plain(text: object) -> str:
    from srstudio.images.association import normalize_product_name
    return normalize_product_name(str(text or ""))


def _names(product: dict[str, Any]) -> set[str]:
    return {plain for key in ("original_name", "name", "display_name") if (plain := _plain(product.get(key)))}


def remember_sheet_values(products: Iterable[dict[str, Any]]) -> None:
    """Guarda o que veio da planilha: uma edição manual depois não apaga a referência."""
    for product in products:
        if isinstance(product, dict) and product.get("source") in {"excel", "promotion_workbook"}:
            meta = product.setdefault("metadata", {})
            if isinstance(meta, dict) and SHEET_KEY not in meta:
                meta[SHEET_KEY] = {key: copy.deepcopy(product.get(key)) for key in PRICE_FIELDS if key in product}


def sheet_product(product: dict[str, Any]) -> dict[str, Any]:
    """O produto com os preços exatamente como estão na planilha."""
    values = (product.get("metadata") or {}).get(SHEET_KEY)
    return {**product, **values} if isinstance(values, dict) else dict(product)


def changed_by_corrector(product: dict[str, Any], printed: str) -> str:
    """O nome certo, quando o impresso é o que o corretor antigo trocou sozinho.

    Só vale se ninguém mexeu no nome depois: o impresso tem que ser exatamente o
    que o corretor escreveu, e o corretor de hoje tem que discordar das letras.
    """
    meta = product.get("metadata") or {}
    sheet, written = str(meta.get("orthography_original") or ""), str(meta.get("orthography_corrected") or "")
    if not sheet or not written or " ".join(printed.split()).casefold() != " ".join(written.split()).casefold():
        return ""
    from srstudio.posters.orthography import PosterOrthographyCorrector
    today = PosterOrthographyCorrector().correct(sheet)
    return today if _plain(today) != _plain(written) else ""


class _Catalog:
    def __init__(self, products: Iterable[dict[str, Any]]) -> None:
        self.products = [p for p in products if isinstance(p, dict)]
        self.by_id = {_id(p): p for p in self.products if _id(p)}
        self.by_code: dict[str, list[dict[str, Any]]] = {}
        self.by_name: dict[str, list[dict[str, Any]]] = {}
        for product in self.products:
            for code in _codes(product):
                self.by_code.setdefault(code, []).append(product)
            for name in _names(product):
                self.by_name.setdefault(name, []).append(product)

    def find(self, placed: dict[str, Any], *, same_sheet: bool = True) -> dict[str, Any] | None:
        """Código primeiro, nome depois; o mesmo item em dois enunciados fica no seu."""
        if same_sheet and (found := self.by_id.get(_id(placed))) is not None:
            return found
        section = section_key(_section_of(placed)[0])
        codes = _codes(placed)
        options = [p for code in sorted(codes) for p in self.by_code.get(code, [])]
        if not options:
            options = [p for name in sorted(_names(placed)) for p in self.by_name.get(name, [])
                       # mesmo nome com códigos diferentes são produtos diferentes
                       if not codes or not _codes(p)]
        if not options:
            return None
        return next((p for p in options if section_key(_section_of(p)[0]) == section), options[0])


def _snapshot(slot: SmartSlot) -> dict[str, Any]:
    return ref.slot_product(slot)


def _node_text(page: GraphicsPage, slot: SmartSlot, role: str) -> str:
    node = page.node(str(slot.node_by_role.get(role) or ""))
    return " ".join(str(node.text or "").split()) if node is not None and node.visible else ""


def _wanted(product: dict[str, Any], mode: str) -> tuple[str, str]:
    """(preço grande, preço da plaquinha) como sairiam impressos."""
    from .operations import _price_parts
    main, promo = ref.reference_prices(product, mode)
    return "".join(_price_parts(main)), "".join(_price_parts(promo)) if promo is not None else ""


def _printed(page: GraphicsPage, slot: SmartSlot) -> tuple[str, str]:
    """O que está escrito na página agora, inclusive o que foi digitado em cima."""
    whole = _node_text(page, slot, "price_reais")
    cents = _node_text(page, slot, "price_cents").strip(",. ")
    promo = ""
    extra = slot.metadata.get("reference_extra") or {}
    for prefix in ("second_", "promo_"):
        parts = [page.node(str(extra.get(prefix + key) or "")) for key in ("integer", "cents")]
        if all(node is not None and node.visible for node in parts):
            promo = f"{str(parts[0].text).strip()},{str(parts[1].text).strip(',. ')}"
            break
    return (f"{whole},{cents}" if whole and cents else whole), promo


def _filled(page: GraphicsPage) -> list[SmartSlot]:
    return [slot for slot in page.slots.values() if slot.product_id and _snapshot(slot)]


def _price_text(value: tuple[str, str]) -> str:
    return f"{value[0] or 'sem preço'} no clube e {value[1]} na promoção" if value[1] else value[0] or "sem preço"


# --------------------------------------------------------------------------
# Conferência
# --------------------------------------------------------------------------
def check_flyer(document, *, page_id: str = "") -> dict[str, Any]:
    """Lista o que conferir antes de publicar. ``page_id`` limita à página que vai sair."""
    from .auto_promotion import product_code
    products = [p for p in document.metadata.get("products") or [] if isinstance(p, dict)]
    catalog = _Catalog(products)
    sections = {key: item for item in split_sections(document) for key in item["ids"]}
    rows: list[dict[str, Any]] = []
    matched = total = placed_count = 0
    places: dict[str, list[tuple[int, GraphicsPage, SmartSlot]]] = {}
    offers: dict[tuple[str, str, str, bool], list[tuple[str, int, GraphicsPage, SmartSlot]]] = {}
    checked: set[str] = set()
    late: list[tuple[dict[str, Any], GraphicsPage, SmartSlot, int]] = []

    notes: list[dict[str, Any]] = []  # conferência comercial e validade: avisos à parte da comparação com a planilha

    def note(kind: str, level: str, title: str, detail: str, page=None, slot=None, index: int = 0) -> None:
        add(kind, level, title, detail, page, slot, index, into=notes)

    def add(kind: str, level: str, title: str, detail: str, page=None, slot=None, index: int = 0, fix: bool = False,
            into: list | None = None) -> None:
        (rows if into is None else into).append({"kind": kind, "level": level, "title": title, "detail": detail, "fix": fix,
                     "page": index, "page_id": page.id if page else "", "slot_id": slot.id if slot else "",
                     "node_id": str(slot.node_by_role.get("image") or "") if slot else ""})

    for index, page in enumerate(document.pages, 1):
        if page_id and page.id != page_id:
            continue
        filled = _filled(page)
        placed_count += len(filled)
        found = {slot.id: catalog.find(_snapshot(slot)) for slot in filled}
        bare: list[SmartSlot] = []
        stranger = bool(products) and bool(filled) and not any(found.values())
        if stranger:
            add("other_sheet", "warning", "Página de outra planilha",
                "Nenhum produto desta página está na planilha aberta. Os preços dela não foram conferidos.", page, None, index)
            for slot in filled:
                if not _printed(page, slot)[0]:
                    add("no_price", "error", _name(_snapshot(slot)), "Está sem preço no encarte.", page, slot, index)
            continue
        for slot in filled:
            placed, product = _snapshot(slot), found[slot.id]
            printed = _printed(page, slot)
            places.setdefault(_id(placed), []).append((index, page, slot))
            if printed[0]:
                only_club = str((placed.get("metadata") or {}).get("promotion_type") or "") == "3"
                offers.setdefault((str(placed.get("code") or "").strip(), _plain(_name(placed)), str(page.metadata.get("campaign_date_display") or ""), only_club),
                                  []).append((_price_text(printed), index, page, slot))
            if not printed[0]:
                add("no_price", "error", _name(placed), "Está sem preço no encarte.", page, slot, index, fix=product is not None)
            elif product is not None:
                total += 1
                wanted = _wanted(sheet_product(product), str(slot.metadata.get("price_mode") or "auto"))
                if not wanted[0]:
                    add("sheet_no_price", "warning", _name(placed),
                        f"No encarte {_price_text(printed)}. Na planilha está sem preço.", page, slot, index)
                elif printed != wanted:
                    both = printed[1] and wanted[1]
                    text = (f"No encarte {printed[0]}. Na planilha {wanted[0]}." if printed[1] == wanted[1] else
                            f"Preço da promoção: no encarte {printed[1]}. Na planilha {wanted[1]}." if both and printed[0] == wanted[0]
                            else f"No encarte {_price_text(printed)}. Na planilha {_price_text(wanted)}.")
                    add("price", "error", _name(placed), text, page, slot, index, fix=not slot.locked)
                else:
                    matched += 1
            elif products:
                add("not_in_sheet", "warning", _name(placed), f"Está no encarte por {_price_text(printed)}, mas não está na planilha.",
                    page, slot, index)
            if product is not None and _id(product) not in checked:
                checked.add(_id(product))
                # A mesma conferência comercial dos cartazes: abaixo do custo, acima da venda, Clube maior.
                for level, text in commercial_notes(sheet_product(product)):
                    note("commercial", level, _name(placed), text, page, slot, index)
                if is_over(str(product.get("validity") or "")):  # a que termina hoje ainda vale o dia inteiro
                    late.append((product, page, slot, index))
            right_name = changed_by_corrector(placed, _node_text(page, slot, "name"))
            if right_name:
                add("name", "error", _name(placed), f"O nome foi trocado na importação. Na planilha: {right_name}.",
                    page, slot, index, fix=not slot.locked)
            image = page.node(str(slot.node_by_role.get("image") or ""))
            if image is None or not image.visible or not ref.has_photo(image):
                bare.append(slot)
        if bare:
            add("no_photo", "warning", f"{len(bare)} produto{'s' if len(bare) > 1 else ''} sem foto",
                _some([_snapshot(slot) for slot in bare]), page, bare[0], index)
        if filled:
            empty = [slot for slot in page.slots.values() if not slot.product_id]
            if empty:
                add("empty_slot", "warning", f"{len(empty)} espaço{'s' if len(empty) > 1 else ''} sem produto",
                    "Arraste um produto da lista ou troque o layout da página.", page, empty[0], index)
            _check_date_and_city(document, page, index, [p for p in found.values() if p], sections, add)

    if late:
        product, page, slot, index = late[0]
        many = len(late) > 1
        note("validity", "warning", f"{len(late)} produto{'s' if many else ''} com a validade vencida" if many
            else _name(product), validity_note(str(product.get("validity") or "")) + (" " + _some([item[0] for item in late]) if many else ""),
            page, slot, index)
    for rows_of in places.values():
        pages = sorted({item[0] for item in rows_of})
        if len(rows_of) > 1:
            index, page, slot = rows_of[-1]
            add("repeated", "warning", _name(_snapshot(slot)), f"Aparece {len(rows_of)} vezes: página "
                + " e ".join(str(number) for number in pages) + ".", page, slot, index)
    for same in offers.values():
        if len(shown_prices := list(dict.fromkeys(item[0] for item in same))) > 1:  # planilha velha e nova juntas, por exemplo
            _text, index, page, slot = same[-1]
            add("two_prices", "warning", _name(_snapshot(slot)), "O mesmo produto está com preços diferentes na mesma data: "
                + " e ".join(f"{text} (página {next(item[1] for item in same if item[0] == text)})" for text in shown_prices) + ".", page, slot, index)
    if not page_id and places:
        inactive = set(document.metadata.get("inactive_product_codes") or [])
        used = set(places) | {_id(p) for items in places.values() for *_x, slot in items if (p := catalog.find(_snapshot(slot)))}
        outside = [p for p in products if _id(p) not in used and product_code(p) not in inactive]
        if outside:
            add("outside", "warning", f"{len(outside)} produto{'s' if len(outside) > 1 else ''} da planilha fora do encarte",
                _some(outside))
    shown = {pid for pid in places} if page_id else None
    blank = [p for p in products if (p.get("metadata") or {}).get("promo_missing") and (shown is None or _id(p) in shown)]
    if blank and places:
        add("promo_blank", "warning", f"{len(blank)} com a PROMOÇÃO em branco na planilha",
            "Estão com o preço de VENDA: " + _some(blank))
    order = {"error": 0, "warning": 1}
    rows.sort(key=lambda row: (order[row["level"]], row["page"] or 999))
    notes.sort(key=lambda row: (order[row["level"]], row["page"] or 999))
    return {"notes": notes, "note_errors": sum(row["level"] == "error" for row in notes), "rows": rows, "errors": sum(row["level"] == "error" for row in rows),
            "warnings": sum(row["level"] == "warning" for row in rows),
            "fixable": sum(bool(row["fix"]) for row in rows), "prices_ok": matched, "prices_total": total,
            "has_sheet": bool(products), "placed": placed_count}


def commercial_notes(product: dict[str, Any]) -> list[tuple[str, str]]:
    """(nível, frase) da conferência comercial dos cartazes para um produto da planilha."""
    from dataclasses import fields

    from srstudio.core.models import Product, to_decimal
    from srstudio.posters.commercial import PosterCommercialValidator
    from srstudio.posters.core import PosterKind

    known = {item.name for item in fields(Product)}
    data = {key: value for key, value in product.items() if key in known}
    for key in ("price", "app_price", "wholesale_price", "retail_price"):
        data[key] = to_decimal(data.get(key)) if data.get(key) not in (None, "") else None
    data["metadata"] = dict(product.get("metadata") or {})
    try:
        item = Product(**data)
    except (TypeError, ValueError):
        return []
    kind = PosterKind.WHOLESALE if item.price is None and item.wholesale_price is not None else PosterKind.PROMOTION
    validator = PosterCommercialValidator()
    return [("error" if issue.severity == validator.ERROR else "warning", issue.message)
            for issue in validator.evaluate(item, kind).issues if issue.code != "PRECO_INVALIDO"]


def _some(products: list[dict[str, Any]], limit: int = 4) -> str:
    return ", ".join(_name(p) for p in products[:limit]) + (f" e mais {len(products) - limit}." if len(products) > limit else ".")


def _expected(document, products: list[dict[str, Any]], sections: dict[str, dict[str, Any]]) -> tuple[str, str]:
    """(data, cidade) que a planilha dá para os produtos da página."""
    dates = {sections[_id(p)].get("date") or "" for p in products if _id(p) in sections}
    cities = {sections[_id(p)].get("city") or "" for p in products if _id(p) in sections}
    date = dates.pop() if len(dates) == 1 else ""
    city = cities.pop() if len(cities) == 1 else ""
    return date or ref.sheet_validity(document), city or str(document.metadata.get("product_catalog_city") or "")


def _check_date_and_city(document, page, index, products, sections, add) -> None:
    if not page.metadata.get("reference_flyer"):
        return
    date, city = _expected(document, products, sections) if products else ("", "")
    shown = " ".join(str(page.metadata.get("campaign_date_display") or "").split())
    if not shown:
        add("date", "warning", "Página sem data de validade", f"A planilha diz {date}." if date else
            "Escreva a data em \"Data\" ao montar, ou direto na página.", page, None, index, fix=bool(date))
    elif date and shown.casefold() != date.casefold():
        add("date", "error", "Data diferente da planilha", f"No encarte {shown}. Na planilha {date}.", page, None, index, fix=True)
    printed = str(page.metadata.get("campaign_city") or "")
    if city in ref.CITIES and printed in ref.CITIES and city != printed:
        add("city", "error", "Cidade diferente da planilha",
            f"No encarte {ref.CITIES[printed].title()}. Na planilha {ref.CITIES[city].title()}.", page, None, index, fix=True)


# --------------------------------------------------------------------------
# Troca de preço sem perder o que foi ajustado à mão
# --------------------------------------------------------------------------
def _placement(page: GraphicsPage, slot: SmartSlot) -> dict[str, tuple]:
    root = str(slot.metadata.get("root_node_id") or "")
    image = str(slot.node_by_role.get("image") or "")
    found = {}
    for node_id in page.descendants(root) if page.node(root) is not None else ():
        node = page.node(node_id)
        if node is not None and node_id != image and node.kind is not NodeKind.GROUP:
            t = node.transform
            found[node_id] = (t.x + t.width / 2, t.y + t.height / 2, float(node.style.get("font_size") or 0),
                              node.style.get("color"), bool(node.visible), float(t.rotation or 0), t.width, t.height)
    return found


def relayout_keeping_edits(page: GraphicsPage, slot: SmartSlot, change) -> None:
    """Compara com a posição automática antiga e reaplica no resultado novo o que o usuário mexeu."""
    current = _placement(page, slot)
    ref.refresh_reference_content(page, slot)
    automatic = _placement(page, slot)
    change()
    ref.refresh_reference_content(page, slot)
    for node_id, (x, y, size, color, visible, turn, width, height) in current.items():
        old, node = automatic.get(node_id), page.node(node_id)
        if old is None or node is None:
            continue
        t = node.transform
        if size and old[2] and abs(size / old[2] - 1) > .02:
            center = (t.x + t.width / 2, t.y + t.height / 2)
            ratio = size / old[2]
            ref.rescale_reference_text(node, ratio)
            t.width, t.height = t.width * ratio, t.height * ratio
            t.x, t.y = center[0] - t.width / 2, center[1] - t.height / 2
        elif not size and (abs(width - old[6]) > .6 or abs(height - old[7]) > .6):
            t.width, t.height = width, height
        if abs(x - old[0]) > .6 or abs(y - old[1]) > .6:
            t.x += x - old[0]
            t.y += y - old[1]
        if color != old[3] and color:
            node.style["color"] = color
        if abs(turn - old[5]) > .01:
            t.rotation = turn
        if old[4] and not visible:
            node.visible = False


def _reprice(session, page: GraphicsPage, slot: SmartSlot, product: dict[str, Any], *, rename: bool = False) -> bool:
    """Só preço, unidade e limite; nome, foto e posição continuam como o usuário deixou."""
    if slot.locked or not ref.is_reference_slot(slot):
        return False
    before = _snapshot(slot)
    written = _node_text(page, slot, "name")
    kept = " ".join(_name(before).split())
    name = written if written and written.casefold() != kept.casefold() else ""
    fresh = ""
    if rename:
        from .sheet_update import renamed
        fresh = renamed(written, before, product)

    def change() -> None:
        if slot.metadata.get(ref.TYPED):
            slot.metadata[ref.TYPED] = {key: value for key, value in slot.metadata[ref.TYPED].items() if key != "price"}
        for key in ("product_snapshot", "original_product_snapshot"):
            snapshot = dict(slot.metadata.get(key) or before)
            for field in PRICE_FIELDS:
                if field in product:
                    snapshot[field] = copy.deepcopy(product[field])
                else:
                    snapshot.pop(field, None)
            snapshot["id"] = _id(product) or _id(snapshot)
            snapshot["metadata"] = copy.deepcopy(product.get("metadata") or snapshot.get("metadata") or {})
            if product.get("validity"):
                snapshot["validity"] = product["validity"]
            if fresh:
                snapshot.update({"original_name": product.get("original_name"), "name": fresh, "display_name": fresh})
            slot.metadata[key] = snapshot

    if name:
        for key in ("product_snapshot", "original_product_snapshot"):
            if isinstance(slot.metadata.get(key), dict):
                slot.metadata[key]["display_name"] = name
    relayout_keeping_edits(page, slot, change)
    slot.product_id = _id(product) or slot.product_id
    whole = _node_text(page, slot, "price_reais")
    slot.metadata["price_missing"] = not whole
    return True


def _rename(document, page: GraphicsPage, slot: SmartSlot) -> bool:
    """Volta o nome da planilha no encarte e na lista; foto, preço e posição ficam."""
    name = changed_by_corrector(_snapshot(slot), _node_text(page, slot, "name"))
    if not name:
        return False

    def right(product: dict[str, Any]) -> None:
        wrong = str((product.get("metadata") or {}).get("orthography_corrected") or "")
        for key in ("display_name", "name"):
            if str(product.get(key) or "").casefold() == wrong.casefold():
                product[key] = name
        product["display_name"] = name
        product["metadata"] = {**(product.get("metadata") or {}), "orthography_corrected": name}

    pid = _id(_snapshot(slot))

    def change() -> None:
        for key in ("product_snapshot", "original_product_snapshot"):
            if isinstance(slot.metadata.get(key), dict):
                slot.metadata[key] = copy.deepcopy(slot.metadata[key])
                right(slot.metadata[key])

    relayout_keeping_edits(page, slot, change)
    for product in document.metadata.get("products") or []:
        if isinstance(product, dict) and pid and _id(product) == pid and changed_by_corrector(product, _name(product)):
            right(product)
    return True


def use_sheet_prices(session, *, slot_id: str = "", page_id: str = "", kinds: Iterable[str] = ()) -> int:
    """Corrige no encarte o que a conferência apontou, com o valor da planilha. Uma ação desfazível."""
    wanted = set(kinds)
    fixed = 0
    with session.transaction("Corrigir pela planilha"):
        document = session.document
        rows = [row for row in check_flyer(document)["rows"] if row["fix"] and (not wanted or row["kind"] in wanted)
                and (not slot_id or row["slot_id"] == slot_id) and (not page_id or row["page_id"] == page_id)]
        catalog = _Catalog(document.metadata.get("products") or [])
        sections = {key: item for item in split_sections(document) for key in item["ids"]}
        for row in rows:
            page = document.page(row["page_id"])
            if row["kind"] in {"price", "no_price"}:
                slot = page.slots[row["slot_id"]]
                product = catalog.find(_snapshot(slot))
                values = sheet_product(product)
                for field in PRICE_FIELDS:  # a lista volta a mostrar o preço da planilha também
                    if field in values:
                        product[field] = copy.deepcopy(values[field])
                fixed += _reprice(session, page, slot, values)
            elif row["kind"] == "name":
                fixed += _rename(document, page, page.slots[row["slot_id"]])
            else:
                date, city = _expected(document, [p for slot in _filled(page) if (p := catalog.find(_snapshot(slot)))], sections)
                if row["kind"] == "date" and date:
                    ref.set_reference_date(page, date)
                    show_label(document, page)
                    page.metadata["campaign_date_mode"] = "auto"
                elif row["kind"] == "city" and city:
                    ref.set_reference_city(page, city)
                fixed += 1
    return fixed


# --------------------------------------------------------------------------
# Planilha corrigida em cima do encarte pronto
# --------------------------------------------------------------------------
def _read_sheet(source: str | Path) -> list[dict[str, Any]]:
    from srstudio.core.models import StudioProject
    from srstudio.importers.pipeline import UnifiedImportPipeline
    path = Path(source)
    if path.suffix.lower() not in {".xlsx", ".xlsm"} or not path.is_file():
        raise ValueError("Escolha uma planilha XLSX ou XLSM.")
    project = StudioProject(name=path.stem)
    UnifiedImportPipeline().import_file(path, project)
    products = [product.to_dict() for product in project.products]
    if not products:
        raise ValueError("A planilha não tem nenhum produto reconhecido.")
    return products


def preview_price_update(document, source: str | Path) -> dict[str, Any]:
    """O que muda nos preços com a planilha nova; não altera nada."""
    from .catalog_identity import stabilize_product_ids
    products = _read_sheet(source)
    stabilize_product_ids(products)
    return {"source": str(source), "file": Path(source).name, **compare_sheet(document, products)}


def compare_sheet(document, products: list[dict[str, Any]]) -> dict[str, Any]:
    catalog = _Catalog(products)
    changes, same, gone, placed_ids = [], 0, [], set()
    placed = 0
    for index, page in enumerate(document.pages, 1):
        for slot in _filled(page):
            placed += 1
            product = catalog.find(_snapshot(slot), same_sheet=False)
            if product is None:
                gone.append({"name": _name(_snapshot(slot)), "page": index})
                continue
            placed_ids.add(_id(product))
            mode = str(slot.metadata.get("price_mode") or "auto")
            old, new = _printed(page, slot), _wanted(product, mode)
            limits = [str(p.get("cpf_limit") or "").strip() for p in (_snapshot(slot), product)]
            if old == new and limits[0] == limits[1]:
                same += 1
            else:
                changes.append({"name": _name(_snapshot(slot)), "page": index, "old": _price_text(old), "new": _price_text(new),
                                "missing": not new[0], "locked": slot.locked,
                                "note": "" if limits[0] == limits[1] else
                                f"Limite por CPF: {limits[0] or 'sem limite'} → {limits[1] or 'sem limite'}"})
    new_items = [p for p in products if _id(p) not in placed_ids]
    return {"placed": placed, "matched": placed - len(gone),
            "changes": changes, "same": same, "gone": gone, "added": [_name(p) for p in new_items],
            "products": len(products)}


def apply_price_update(session, source: str | Path, *, install=None, rename: bool = False) -> dict[str, Any]:
    """Importa a planilha e troca só os preços das páginas prontas, num único desfazer.

    ``install`` coloca a lista que não veio de arquivo; ``rename`` acompanha também
    o nome que mudou na planilha.
    """
    from .auto_promotion import HighlightStore
    document = session.document
    if install is None:
        report = preview_price_update(document, source)
    else:
        from .sheet_update import new_sheet
        report = compare_sheet(document, new_sheet(document))
    if not report["matched"]:
        raise ValueError("Nenhum produto do encarte está nesta planilha. Use Importar para começar outro encarte.")
    sections = {key: item for item in split_sections(document) for key in item["ids"]}
    catalog = _Catalog(document.metadata.get("products") or [])
    expected = {page.id: _expected(document, [p for slot in _filled(page) if (p := catalog.find(_snapshot(slot)))], sections)
                for page in document.pages}
    edited = {_id(p): p for p in catalog.products}
    stars = HighlightStore().codes()
    inactive = list(document.metadata.get("inactive_product_codes") or [])
    updated = 0
    with session.transaction("Atualizar preços do encarte"):
        if install is None:
            session.import_product_catalog(str(source))
        else:
            install(session)
        document = session.document
        if inactive:
            document.metadata["inactive_product_codes"] = inactive
        fresh = _Catalog(document.metadata.get("products") or [])
        for product in fresh.products:
            # Foto escolhida à mão continua valendo na lista quando a planilha nova não traz outra.
            old = edited.get(_id(product))
            if old and not (product.get("image_path") or product.get("image")):
                for key in ("image_path", "image", "image_asset_id", "image_linked_by"):
                    if old.get(key):
                        product[key] = copy.deepcopy(old[key])
        new_sections = {key: item for item in split_sections(document) for key in item["ids"]}
        for page in document.pages:
            products = []
            for slot in _filled(page):
                product = fresh.find(_snapshot(slot), same_sheet=False)
                if product is None:
                    continue
                products.append(product)
                if _wanted(product, str(slot.metadata.get("price_mode") or "auto"))[0]:
                    updated += _reprice(session, page, slot, product, rename=rename)
            if products and page.metadata.get("reference_flyer"):
                # Data e cidade acompanham a planilha, menos quando o usuário escolheu outras na montagem.
                date, city = _expected(document, products, new_sections)
                old_date, old_city = expected[page.id]
                if date and date != old_date and str(page.metadata.get("campaign_date_display") or "") in {"", old_date}:
                    ref.set_reference_date(page, date)
                    show_label(document, page)
                if city in ref.CITIES and city != old_city and page.metadata.get("campaign_city") == old_city:
                    ref.set_reference_city(page, city)
        session.clear_selection()
    # É a mesma promoção corrigida: os produtos exclusivos continuam marcados.
    store = HighlightStore()
    for code in stars - store.codes():
        store.set(code, True)
    return {**report, "updated": updated}
