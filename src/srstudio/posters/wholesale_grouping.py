"""Conservative grouping of wholesale poster variants, after SKU-level history."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
import re
import unicodedata

from srstudio.core.models import Product, to_decimal


def _tokens(name: str) -> tuple[str, ...]:
    name = unicodedata.normalize("NFD", name.upper())
    name = "".join(ch for ch in name if unicodedata.category(ch) != "Mn")
    # Preserve decimal measures and pack sizes: 1,5L is not 15L.
    name = re.sub(r"(\d)\s*[,.]\s*(?=\d)", r"\1.", name)
    name = re.sub(r"(\d)\s*(KG|MG|ML|G|L)\b", r"\1\2", name)
    return tuple(re.findall(r"[A-Z0-9]+(?:\.[0-9]+[A-Z]*)?", name))


_FRAGRANCE_CATEGORIES = (
    "SABONETE LIQUIDO", "SABONETE", "AMACIANTE", "DESINFETANTE",
    "DETERGENTE", "LAVA LOUCAS", "LIMPADOR", "SHAMPOO",
    "CONDICIONADOR", "SABAO LIQUIDO", "SABAO EM PO",
    "DESODORANTE", "AROMATIZADOR",
)
_FLAVOR_CATEGORIES = (
    "REFRESCO EM PO", "REFRIGERANTE", "SUCO", "NECTAR", "REFRESCO",
    "ENERGETICO", "ISOTONICO", "BISCOITO RECHEADO", "BISCOITO",
    "BOLACHA", "IOGURTE", "BEBIDA LACTEA", "GELATINA", "SORVETE",
    "MACARRAO INSTANTANEO", "MACARRAO INST", "CHICLETE",
    "BALA", "DROPS", "CHA", "BEBIDA", "AGUA SABORIZADA", "AGUA",
)
_FRAGRANCES = (
    "LAVANDA", "ERVA DOCE", "ERVAS", "CAMOMILA", "ALOE VERA", "ALOE",
    "BABOSA", "ROSA", "ROSAS", "JASMIM", "FLORAL", "FLORES", "COCO",
    "LEITE", "MEL", "AVEIA", "ALGODAO", "TALCO", "LIMAO", "CITRUS",
    "MARACUJA", "ORQUIDEA", "BAUNILHA", "MACA", "NEUTRO",
    "ORIGINAL", "FRESH", "FRESCOR", "SUAVE", "LIRIO", "FRUTAS VERMELHAS",
    "ACONCHEGO", "CARINHO", "DELICADEZA", "TERNURA", "ENCANTO",
    "PERFUME DE FLORES", "FLOR DE LOTUS", "LAVANDA E BAUNILHA",
)
_FLAVORS = (
    "MORANGO", "UVA", "LARANJA", "LIMAO", "MARACUJA", "ABACAXI",
    "MANGA", "PESSEGO", "GOIABA", "ACEROLA", "CAJU", "MACA",
    "MELANCIA", "MELAO", "TANGERINA", "GUARANA", "COLA",
    "CHOCOLATE", "BAUNILHA", "COCO", "CREME", "NAPOLITANO", "BANANA",
    "FRUTAS VERMELHAS", "FRUTAS TROPICAIS", "FRUTAS CITRICAS",
    "ABACAXI COM HORTELA", "LIMAO COM HORTELA", "HORTELA",
    "GALINHA CAIPIRA", "GALINHA", "FRANGO", "CARNE", "LEGUMES",
    "TOMATE", "QUEIJO", "PIZZA", "BACON", "CHURRASCO", "PIMENTA",
    "CEBOLA E SALSA", "PRESUNTO", "CALABRESA", "DOCE DE LEITE",
    "LIMONETO",
)


def _signature(name: str):
    tokens = _tokens(name)
    families = [
        (tuple(category.split()), label, terms)
        for categories, label, terms in (
            (_FRAGRANCE_CATEGORIES, "FRAGRÂNCIAS", _FRAGRANCES),
            (_FLAVOR_CATEGORIES, "SABORES", _FLAVORS),
        )
        for category in categories
    ]
    for prefix, label, terms in sorted(families, key=lambda x: -len(x[0])):
        if tokens[:len(prefix)] != prefix:
            continue
        # Require a shared brand token immediately following the category.
        # Never treat that first brand token as a variant.
        start = len(prefix) + 1
        if len(tokens) <= start:
            return None
        variants = sorted((tuple(x.split()) for x in terms), key=len, reverse=True)
        matches = []
        i = start
        while i < len(tokens):
            hit = next((v for v in variants if tokens[i:i+len(v)] == v), None)
            if hit is None:
                i += 1
                continue
            matches.append((i, hit))
            i += len(hit)
        # Ambiguous descriptions (multiple independent variant terms) stay separate.
        if len(matches) != 1:
            return None
        i, variant = matches[0]
        base = tokens[:i] + tokens[i+len(variant):]
        # Variant may occur before or after the measure in CISS descriptions.
        return (label, base), variant
    return None


def _commercial(product: Product):
    retail = product.retail_price
    wholesale = product.wholesale_price
    quantity = to_decimal(product.quantity)
    if retail is None or wholesale is None or quantity is None:
        return None
    if min(retail, wholesale, quantity) <= 0 or wholesale >= retail:
        return None
    return (
        retail, wholesale, quantity, product.unit, product.cpf_limit,
        product.category, product.validity, product.campaign,
        product.price, product.app_price,
        str(product.metadata.get("discount") or ""),
        str(product.metadata.get("total") or ""),
    )


def group_wholesale_variants(products: list[Product]) -> list[Product]:
    """One poster per unambiguous variant family; never merge differing offers.

    Call only after the history has stored the original SKU rows. All member
    codes, names and history statuses remain available on the grouped row.
    """
    buckets = defaultdict(list)
    for index, product in enumerate(products):
        if product.metadata.get("never_group") or not product.code:
            continue
        signature = _signature(product.original_name or product.name)
        commercial = _commercial(product)
        if signature is not None and commercial is not None:
            key, variant = signature
            buckets[(key, commercial)].append((index, product, variant))

    replacements = {}
    consumed = set()
    for ((label, base), _), members in buckets.items():
        if len({variant for _, _, variant in members}) < 2:
            continue
        if len({p.code for _, p, _ in members}) != len(members):
            continue
        first_index, first, _ = members[0]
        from srstudio.posters.orthography import PosterOrthographyCorrector
        # Keep all non-variant tokens, restore Brazilian decimal commas and
        # append the variant label after the full description/measure.
        base_name = " ".join(base)
        base_name = re.sub(r"(?<=\d)\.(?=\d)", ",", base_name)
        base_name = PosterOrthographyCorrector().correct(base_name)
        base_name = re.sub(r"\bYPE\b", "YPÊ", base_name)
        name = f"{base_name} {label}"
        metadata = dict(first.metadata)
        metadata["atacado_grouped"] = True
        metadata["atacado_group_label"] = label
        metadata["atacado_group_codes"] = [p.code for _, p, _ in members]
        metadata["atacado_group_members"] = [p.to_dict() for _, p, _ in members]
        statuses = {p.metadata.get("atacado_status") for _, p, _ in members}
        if "NOVO" in statuses or "ALTERADO" in statuses:
            metadata["atacado_status"] = "NOVO" if statuses == {"NOVO"} else "ALTERADO"
        metadata["atacado_reason"] = " | ".join(
            dict.fromkeys(str(p.metadata.get("atacado_reason") or "")
                          for _, p, _ in members if p.metadata.get("atacado_reason"))
        )
        metadata["atacado_alert"] = " | ".join(
            dict.fromkeys(str(p.metadata.get("atacado_alert") or "")
                          for _, p, _ in members if p.metadata.get("atacado_alert"))
        )
        replacements[first_index] = replace(first, display_name=name, metadata=metadata)
        consumed.update(index for index, _, _ in members[1:])

    return [replacements.get(i, product) for i, product in enumerate(products)
            if i not in consumed]
