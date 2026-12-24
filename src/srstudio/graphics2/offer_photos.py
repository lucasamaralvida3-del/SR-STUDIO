"""A foto que o produto ganhou depois de estar na página entra na oferta.

Colar a imagem copiada, escolher no Banco SR ou clicar em Fotos mudava só a lista: o cartão continuava vazio até arrastar o produto de novo.
"""
from __future__ import annotations

from pathlib import Path

from . import reference_flyers as ref


def bring(session, product_ids: set[str] | None = None) -> int:
    """Quantas ofertas mudaram. Sem ``product_ids``, só as vazias são preenchidas; foto posta à mão na página não é trocada."""
    from . import binding_runtime, import_bridge
    document = session.document
    photos = {}
    for product in document.metadata.get("products") or []:
        if isinstance(product, dict):
            source = str(product.get("image_path") or product.get("image") or "")
            if source and Path(source).is_file():
                photos[str(product.get("id") or product.get("product_id") or "")] = source
    count = 0
    with session.transaction("Fotos dos produtos"):
        for page in document.pages:
            for slot in page.slots.values():
                source = photos.get(str(slot.product_id or ""))
                node = page.node(str(slot.node_by_role.get("image") or ""))
                if not source or node is None or slot.locked or (product_ids is not None and slot.product_id not in product_ids):
                    continue
                if ref.has_photo(node) and (product_ids is None or node.metadata.get("manual_image_override")):
                    continue
                if ref.is_reference_slot(slot):
                    count += ref.change_offer_photo(session, page, slot, source)
                elif not ref.has_photo(node):
                    binding_runtime._bind_image(import_bridge, session, node, {"image_path": source})
                    count += 1
    return count


def paths(document) -> dict[str, str]:
    return {str(product.get("id") or product.get("product_id") or ""): str(product.get("image_path") or "")
            for product in document.metadata.get("products") or [] if isinstance(product, dict)}


def follow(session, before: dict[str, str]) -> int:
    """A Biblioteca mudou com o Estúdio aberto: a foto trocada lá troca também na página. ``before``: ``paths`` de antes."""
    now = paths(session.document)
    changed = {key for key, path in now.items() if before.get(key) and before[key] != path}
    return bring(session) + (bring(session, changed) if changed else 0)


def told(count: int) -> str:
    return "" if not count else " Já está no encarte." if count == 1 else f" Já está em {count} ofertas do encarte."


__all__ = ["bring", "follow", "paths", "told"]
