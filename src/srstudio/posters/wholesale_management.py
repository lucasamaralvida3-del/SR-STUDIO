"""Persistent wholesale workflow state, separate from commercial SKU history."""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from dataclasses import replace
import hashlib
import json
import sqlite3

from srstudio.core.models import Product
from srstudio.posters.wholesale_grouping import group_wholesale_variants, _commercial, _signature, _tokens

SECTORS = ("Mercearia", "Bebidas", "Higiene pessoal", "Limpeza", "Frios e congelados", "Outros")
KEY = "atacado_management_v1"


def state(project):
    return project.settings.setdefault(KEY, {"posters": {}, "names": {}, "never_group": [],
                                             "manual_groups": [], "prints": [], "removed": []})


def codes(product):
    return tuple(sorted(set(product.metadata.get("atacado_group_codes") or [product.code or product.ean or product.id])))


def identity(product):
    return "|".join(codes(product))


def fingerprint(product):
    data = [codes(product), product.name, str(product.retail_price), str(product.wholesale_price),
            product.quantity, product.unit, product.cpf_limit, product.validity]
    return hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()


def sector(product):
    explicit = product.metadata.get("atacado_sector")
    if explicit in SECTORS:
        return explicit
    n = " ".join(_tokens(product.category + " " + product.original_name))
    if any(x in n for x in ("SABONETE", "SHAMPOO", "CONDICIONADOR", "DESODORANTE", "CREME DENTAL", "FRALDA")):
        return "Higiene pessoal"
    if any(x in n for x in ("DETERGENTE", "AMACIANTE", "DESINFETANTE", "SABAO", "LIMPADOR", "AGUA SANITARIA")):
        return "Limpeza"
    if any(x in n for x in ("REFRIGERANTE", "SUCO", "CERVEJA", "ENERGETICO", "BEBIDA", "REFRESCO", "AGUA MINERAL")):
        return "Bebidas"
    if any(x in n for x in ("SORVETE", "CONGELADO", "IOGURTE", "PRESUNTO", "MUSSARELA", "QUEIJO", "MORTADELA")):
        return "Frios e congelados"
    if any(x in n for x in ("ARROZ", "FEIJAO", "BISCOITO", "MACARRAO", "CAFE", "ACUCAR", "FARINHA", "OLEO", "GELATINA", "MOLHO")):
        return "Mercearia"
    return "Outros"


def checked(product):
    return bool(product.metadata.get("atacado_print_selected",
                product.metadata.get("atacado_status") in (None, "", "NOVO", "ALTERADO")))


def printed(product):
    return product.metadata.get("atacado_printed_fingerprint") == fingerprint(product)


def copies(product):
    try:
        return min(100, max(1, int(product.metadata.get("atacado_copies", 1))))
    except (ValueError, TypeError):
        return 1


def remember(project, product):
    data = state(project)
    data["posters"][identity(product)] = {
        "fingerprint": fingerprint(product),
        "checked": checked(product),
        "printed_fingerprint": product.metadata.get("atacado_printed_fingerprint"),
        "printed_at": product.metadata.get("atacado_printed_at"),
        "copies": copies(product), "sector": sector(product),
        "name": product.name,
    }


def remember_name(project, product):
    state(project)["names"][identity(product)] = product.name
    remember(project, product)


def restore(project, product):
    data = state(project)
    key = identity(product)
    if key in data["names"]:
        product.display_name = data["names"][key]
    row = data["posters"].get(key, {})
    product.metadata["atacado_sector"] = row.get("sector") or sector(product)
    product.metadata["atacado_copies"] = row.get("copies", 1)
    from srstudio.posters.commercial import ensure_imported_snapshot
    product.metadata.pop("imported_snapshot", None)
    ensure_imported_snapshot(product)
    if row.get("fingerprint") == fingerprint(product):
        product.metadata["atacado_print_selected"] = bool(row.get("checked"))
        product.metadata["atacado_printed_fingerprint"] = row.get("printed_fingerprint")
        product.metadata["atacado_printed_at"] = row.get("printed_at")
    else:
        # Any changed offer, membership or name requires a new poster.
        product.metadata["atacado_print_selected"] = True
        if row and product.metadata.get("atacado_status") != "NOVO":
            product.metadata["atacado_status"] = "ALTERADO"
            product.metadata["atacado_reason"] = "Cartaz ou composição alterada"
    remember(project, product)


def merge_manual(products, name):
    if len(products) < 2:
        raise ValueError("Selecione pelo menos dois produtos.")
    signatures = [_signature(p.original_name) for p in products]
    terms = [_commercial(p) for p in products]
    if any(s is None for s in signatures) or len({s[0] for s in signatures}) != 1:
        raise ValueError("Os produtos precisam pertencer à mesma marca, embalagem e família de variantes.")
    if terms[0] is None or any(t != terms[0] for t in terms):
        raise ValueError("Preços, quantidade e condições comerciais precisam ser iguais.")
    first = products[0]
    metadata = dict(first.metadata)
    metadata.update(atacado_grouped=True, atacado_group_codes=[p.code for p in products],
                    atacado_group_members=[p.to_dict() for p in products],
                    atacado_print_selected=True, atacado_status="ALTERADO")
    return replace(first, display_name=name, metadata=metadata)


def prepare_import(project, products, history):
    data = state(project)
    queue_ids = set(project.settings.get("poster_queues", {}).get("wholesale", []))
    old = [p for p in project.products if p.id in queue_ids]
    for p in old:
        remember(project, p)
    raw = {p.code: p for p in products if p.code}
    removed = set(history.removed_codes if history else ())
    records = data.setdefault("removed", [])
    existing = {r["identity"] for r in records if not r.get("resolved")}
    # Compare physical poster composition, not merely individual SKU disappearance.
    for p in old:
        if set(codes(p)) & removed and identity(p) not in existing:
            records.append({"identity": identity(p), "name": p.name, "codes": list(codes(p)),
                            "date": datetime.now().isoformat(timespec="seconds"), "resolved": False})
    blocked = set(data["never_group"])
    manual = []
    consumed = set()
    for rule in data["manual_groups"]:
        members = [raw[c] for c in rule["codes"] if c in raw and c not in blocked and c not in consumed]
        if len(members) != len(rule["codes"]):
            continue
        try:
            merged = merge_manual(members, rule["name"])
        except ValueError:
            continue
        manual.append(merged)
        consumed.update(p.code for p in members)
    remaining = [p for p in products if p.code not in consumed]
    for p in remaining:
        if p.code in blocked:
            p.metadata["never_group"] = True
    grouped = manual + group_wholesale_variants(remaining)
    for p in grouped:
        restore(project, p)
    new_keys = {identity(p) for p in grouped}
    for record in records:  # voltou para a lista: o cartaz não é mais para retirar da loja
        if record["identity"] in new_keys and not record.get("resolved"):
            record["resolved"] = True
    for p in old:
        key = identity(p)
        if key not in new_keys and key not in existing and not any(r["identity"] == key and not r.get("resolved") for r in records):
            records.append({"identity": key, "name": p.name, "codes": list(codes(p)),
                            "date": datetime.now().isoformat(timespec="seconds"), "resolved": False})
    return grouped


def record_print(project, products, pdf):
    now = datetime.now().isoformat(timespec="seconds")
    data = state(project)
    for p in products:
        p.metadata["atacado_printed_fingerprint"] = fingerprint(p)
        p.metadata["atacado_printed_at"] = now
        p.metadata["atacado_print_selected"] = False
        data["prints"].append({"date": now, "name": p.name, "codes": list(codes(p)),
                               "copies": copies(p), "pdf": str(pdf), "fingerprint": fingerprint(p)})


def backup_history(path):
    path = Path(path)
    if not path.is_file():
        return
    folder = path.parent / "atacado-backups"
    folder.mkdir(exist_ok=True)
    dest = folder / ("atacado-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".sqlite3")
    with sqlite3.connect(path) as source, sqlite3.connect(dest) as target:
        source.backup(target)
    for old in sorted(folder.glob("atacado-*.sqlite3"))[:-20]:
        old.unlink(missing_ok=True)


def export_workbook(project, products, path):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "Atacado"
    ws.append(["Códigos", "Produto", "Setor", "Varejo", "Atacado", "Qtd.", "Un.", "Limite", "Status comercial", "Impressão", "Cópias", "Selecionado"])
    for p in products:
        ws.append([", ".join(codes(p)), p.name, sector(p), p.retail_price, p.wholesale_price, p.quantity,
                   p.unit, p.cpf_limit, p.metadata.get("atacado_status"), "Impresso" if printed(p) else "Pendente",
                   copies(p), "Sim" if checked(p) else "Não"])
    for sheet, rows, columns in (
        ("Retirar", state(project)["removed"], ["date", "name", "codes", "resolved"]),
        ("Impressões", state(project)["prints"], ["date", "name", "codes", "copies", "pdf"]),
    ):
        tab = wb.create_sheet(sheet)
        tab.append(columns)
        for row in rows:
            tab.append([", ".join(row.get(k, [])) if isinstance(row.get(k), list) else row.get(k) for k in columns])
    for tab in wb:
        tab.freeze_panes = "A2"
        tab.auto_filter.ref = tab.dimensions
    wb.save(path)
