"""Edição direta na página: tamanho, letra, recorte, imagem solta e fundo branco.

Cada função é uma única ação desfazível, chamada quando o usuário solta o mouse.
"""
from __future__ import annotations

import copy
import math
from hashlib import sha256
from pathlib import Path
from typing import Any

from . import free_text, hand_changes
from .model import AssetRef, GraphicsNode, NodeKind, Rect, Transform

_FONT_KEYS = ("font_size", "letter_spacing", "line_spacing_px", "min_font_size")


def _editable(session, node_id: str) -> GraphicsNode:
    node = session.page.node(str(node_id or ""))
    if node is None:
        raise ValueError("Elemento não encontrado.")
    if session.effective_locked(node.id):
        raise ValueError("O elemento está bloqueado.")
    return node


def _rect(values: dict[str, Any]) -> Rect:
    numbers = [float(values[key]) for key in ("x", "y", "width", "height")]
    if not all(math.isfinite(number) for number in numbers) or min(numbers[2:]) <= 0:
        raise ValueError("Tamanho inválido.")
    return Rect(*numbers)


def scale_element(session, node_id: str, bounds: dict[str, Any]) -> None:
    """Canto arrastado: a letra cresce junto com a caixa, como no Canva."""
    node, new = _editable(session, node_id), _rect(bounds)
    old = node.rect.normalized()
    factor = min(new.width / max(old.width, 1e-6), new.height / max(old.height, 1e-6))
    with session.transaction("Redimensionar"):
        ids = session._tree_ids(node.id) if node.kind is NodeKind.GROUP else [node.id]
        for item in (session.page.node(key) for key in ids):
            # Textos dos encartes já escalam a letra em _scale_tree.
            if item is not None and item.kind is NodeKind.TEXT and not (
                    node.kind is NodeKind.GROUP and "reference_font_ratio" in item.metadata):
                for key in _FONT_KEYS:
                    if isinstance(item.style.get(key), (int, float)):
                        item.style[key] = float(item.style[key]) * factor
        if node.kind is NodeKind.GROUP:
            session._scale_tree(node.id, old, new)
        else:
            t = node.transform
            t.x, t.y, t.width, t.height = new.x, new.y, new.width, new.height


def update_text_style(session, command: dict[str, Any]) -> int:
    """Letra dos textos selecionados. Aumentar a letra aumenta a caixa pelo centro."""
    nodes = [node for node in session._editable_selection() if node.kind is NodeKind.TEXT]
    ids = {node.id for node in nodes}
    for group in (node for node in session._editable_selection() if node.kind is NodeKind.GROUP):
        nodes += [item for item in (session.page.node(key) for key in session._tree_ids(group.id))
                  if item is not None and item.kind is NodeKind.TEXT and item.id not in ids]
    if not nodes:
        raise ValueError("Selecione um texto.")
    factor = float(command.get("font_factor") or 1)
    if not math.isfinite(factor) or not .05 <= factor <= 20:
        raise ValueError("Tamanho de letra inválido.")
    align = command.get("align")
    if align is not None and align not in {"left", "center", "right"}:
        raise ValueError("Alinhamento inválido.")
    with session.transaction("Formatar texto"):
        for node in nodes:
            if factor != 1:
                for key in _FONT_KEYS:
                    if isinstance(node.style.get(key), (int, float)):
                        node.style[key] = float(node.style[key]) * factor
                t = node.transform
                cx, cy = t.x + t.width / 2, t.y + t.height / 2
                t.width, t.height = t.width * factor, t.height * factor
                t.x, t.y = cx - t.width / 2, cy - t.height / 2
                free_text.scaled(node, factor)
            chosen = {"color": str(command.get("color") or "") or None, "align": align or None, "font_family": str(command.get("font_family") or "") or None,
                      "font_weight": None if command.get("bold") is None else 700 if command["bold"] else 400,
                      "italic": None if command.get("italic") is None else bool(command["italic"])}
            hand_changes.mark(node, **{key: value for key, value in chosen.items() if value is not None})
            if command.get("color"):
                node.style["color"] = str(command["color"])
            if align:
                node.style["align"] = align
            if command.get("bold") is not None:
                node.style["font_weight"] = 700 if command["bold"] else 400
            if command.get("italic") is not None:
                node.style["italic"] = bool(command["italic"])
            if command.get("font_family"):
                node.style["font_family"] = str(command["font_family"])
            free_text.grow(session.page, node)
    return len(nodes)


def write_name(session, node_id: str, text: str) -> bool:
    """Nome escrito na própria página: a letra se ajusta ao espaço, como nos nomes da planilha. Só o texto é da pessoa; o produto não muda."""
    from .reference_flyers import TYPED, refresh_reference_content
    page, node = session.page, session.page.node(node_id)
    slot = next((slot for slot in page.slots.values() if slot.node_by_role.get("name") == node_id), None)
    if (slot is None or node is None or not text.strip() or not slot.metadata.get("reference_style") or not isinstance(slot.metadata.get("product_snapshot"), dict)
            or session.effective_locked(node_id) or str(node.text or "") == text):
        return False
    with session.transaction("Editar texto"):
        before, about = copy.deepcopy(page.nodes), copy.deepcopy(slot.metadata)
        slot.metadata[TYPED] = {**(slot.metadata.get(TYPED) or {}), "name": text.strip()}
        refresh_reference_content(page, slot)
        fitted = page.nodes[node_id]
        slot.metadata = {**about, TYPED: slot.metadata[TYPED]}
        page.nodes.clear()
        page.nodes.update({**before, node_id: fitted})
    return True


def write_date(session, node_id: str, text: str) -> bool:
    """Validade escrita na própria página: ela passa a ser a data da página. Antes, trocar a campanha trazia a data velha de volta,
    e a Conferência e a TV continuavam com ela."""
    from .reference_flyers import set_reference_date
    page, node = session.page, session.page.node(node_id)
    if (node is None or not page.metadata.get("reference_flyer") or session.effective_locked(node_id)
            or not (node_id == page.metadata.get("campaign_date_node") or node.metadata.get("campaign_date") or node.metadata.get("layout_memory_text") == "date")):
        return False
    old, new = str(page.metadata.get("campaign_date_display") or ""), " ".join(text.split())
    if new == old and str(node.text or "") == text:
        return False

    def look(item) -> tuple:
        place = item.transform
        return (*(round(value) for value in (place.x, place.y, place.width, place.height)), round(place.rotation, 1), item.style.get("color"), item.style.get("font_family"))
    with session.transaction("Mudar a data"):
        kept = copy.deepcopy(page.nodes)
        set_reference_date(page, old)
        if node_id in page.nodes and look(page.nodes[node_id]) == look(kept[node_id]):
            set_reference_date(page, new)
        else:  # a pessoa mudou o lugar ou a cor da data: só o texto troca
            page.nodes.clear()
            page.nodes.update(kept)
            page.nodes[node_id].text = new
            page.metadata["campaign_date_display"] = new
        from .date_label import show_label
        show_label(session.document, page)
    return True


def write_offer(session, node_id: str, text: str) -> None:
    """Unidade e preço digitados em cima do cartão passam a ser os desta oferta. A janela do produto mostra o mesmo valor, e mudar outra
    coisa nela não traz o antigo de volta; a Conferência continua comparando com a planilha."""
    from .layout_swap import written_price
    from .reference_flyers import STYLE_KEY, TYPED, slot_product
    page = session.page
    slot, role = next(((slot, role) for slot in page.slots.values() for role, key in slot.node_by_role.items() if key == node_id), (None, ""))
    if slot is None or not slot.metadata.get(STYLE_KEY):
        return
    if role == "unit":
        slot.metadata[TYPED] = {**(slot.metadata.get(TYPED) or {}), "unit": " ".join(text.split())}
    elif role in ("price_reais", "price_cents"):
        price = written_price(page, slot, slot_product(slot))
        for key in ("product_snapshot", "original_product_snapshot"):
            if price is not None and isinstance(slot.metadata.get(key), dict):
                slot.metadata[key] = {**slot.metadata[key], price[0]: price[1]}
        if price is not None:
            slot.metadata[TYPED] = {**(slot.metadata.get(TYPED) or {}), "price": list(price)}


def write_city(session, node_id: str, text: str) -> None:
    """A frase da cidade fica como foi escrita; se ela fala de outra cidade nossa, a página passa a ser de lá."""
    from .reference_flyers import CITIES
    page, node = session.page, session.page.node(node_id)
    if node is None or not (node_id == page.metadata.get("campaign_city_node") or node.metadata.get("layout_memory_text") == "city"):
        return
    named = [key for key, name in CITIES.items() if name.casefold() in " ".join(text.split()).casefold()]
    if len(named) == 1:
        page.metadata["campaign_city"] = named[0]


def crop_photo(session, node_id: str, bounds: dict[str, Any]) -> None:
    """Alça lateral da foto: corta (ou devolve) a borda, sem deformar o produto."""
    node, new = _editable(session, node_id), _rect(bounds)
    if node.kind is not NodeKind.IMAGE:
        raise ValueError("Selecione uma imagem.")
    old = node.rect.normalized()
    crop = {side: float((node.style.get("crop") or {}).get(side) or 0) for side in "ltrb"}
    # Tamanho que a foto inteira teria na página, sem corte nenhum.
    full_w = old.width / max(.02, 1 - crop["l"] - crop["r"])
    full_h = old.height / max(.02, 1 - crop["t"] - crop["b"])
    left, top = old.x - crop["l"] * full_w, old.y - crop["t"] * full_h
    x0, y0 = max(left, new.x), max(top, new.y)
    x1, y1 = min(left + full_w, new.right), min(top + full_h, new.bottom)
    if x1 - x0 < full_w * .03 or y1 - y0 < full_h * .03:
        raise ValueError("O corte ficaria pequeno demais.")
    with session.transaction("Cortar imagem"):
        node.style["crop"] = {"l": (x0 - left) / full_w, "t": (y0 - top) / full_h,
                              "r": max(0.0, 1 - (x1 - left) / full_w), "b": max(0.0, 1 - (y1 - top) / full_h)}
        node.style["zoom"] = 1.0
        node.metadata["manual_crop"] = True
        t = node.transform
        t.x, t.y, t.width, t.height = x0, y0, x1 - x0, y1 - y0


def top_layer(page) -> int:
    return max([0, *(node.z_index for node in page.nodes.values() if node.z_index < 900)])


def add_image(session, source: str, *, x: float | None = None, y: float | None = None) -> GraphicsNode:
    """Imagem do computador solta na página, livre para mover e redimensionar."""
    from PIL import Image

    from .image_replace import normalize_local_image_source, replace_image_source
    path = normalize_local_image_source(source)
    with Image.open(path) as image:
        ratio = image.width / max(1, image.height)
    page = session.page
    width = min(page.width * .42, page.height * .42 * ratio)
    height = width / ratio
    cx = page.width / 2 if x is None else float(x)
    cy = page.height / 2 if y is None else float(y)
    top = top_layer(page)
    with session.transaction("Adicionar imagem"):
        node = session.add_node(GraphicsNode(
            kind=NodeKind.IMAGE, name=path.stem[:60] or "Imagem", z_index=top + 1,
            transform=Transform(x=cx - width / 2, y=cy - height / 2, width=width, height=height),
            style={"fit": "contain"}, metadata={"free_image": True}), label="Adicionar imagem")
        node.z_index = top + 1
        replace_image_source(session, node.id, str(path))
    session.select(node.id)
    return node


def _same_photo(noted: Any, source: str) -> bool:
    """Reaberto o encarte, a mesma foto está em outra pasta: vale o conteúdo, e não o endereço."""
    if noted == source:
        return True
    try:
        first, second = Path(str(noted or "")), Path(source)
        return first.stat().st_size == second.stat().st_size and first.read_bytes() == second.read_bytes()
    except OSError:
        return False


def original_photo(node: GraphicsNode, source: str) -> str:
    """A foto de antes da primeira edição. Só vale se a foto atual ainda for a editada (e não outra trocada depois)."""
    kept = node.metadata.get("photo_original")
    return str(kept["path"]) if isinstance(kept, dict) and _same_photo(kept.get("of"), source) and Path(str(kept.get("path") or "")).is_file() else source


def apply_photo_edit(session, node_id: str, source: str, original: str = "") -> None:
    """Foto editada na mesa: entra no lugar da outra e guarda de onde veio, para poder voltar."""
    from PIL import Image

    from .image_replace import replace_image_source
    node = _editable(session, node_id)
    if node.kind is not NodeKind.IMAGE:
        raise ValueError("Selecione uma imagem.")
    before = str(node.metadata.get("bound_image_source") or getattr(session.document.assets.get(node.asset_id), "source", "") or "")

    def ratio(path: str) -> float:
        try:
            with Image.open(path) as image:
                return image.width / max(1, image.height)
        except (OSError, ValueError):
            return 0.0
    old, new = ratio(before), ratio(source)
    first = original or original_photo(node, before)
    with session.transaction("Editar foto"):
        replace_image_source(session, node_id, source)
        node.metadata["photo_original"] = {"of": str(node.metadata["bound_image_source"]), "path": first}
        reshaped = not old or not new or abs(old / new - 1) > .01
        in_slot = any(slot.node_by_role.get("image") == node_id for slot in session.page.slots.values())
        if reshaped and new and not in_slot:  # solta na página: mantém a largura e o centro
            t = node.transform
            height = t.width / new
            t.y, t.height = t.y + (t.height - height) / 2, height
        if reshaped:
            node.style.pop("crop", None)
        refit_replaced_photo(session, node_id)


def _use_source(document, node: GraphicsNode, source: str) -> None:
    from .image_replace import _same_local_source
    asset = next((item for item in document.assets.values() if _same_local_source(item.source, source)), None)
    if asset is None:
        asset = AssetRef(kind="image", source=source, embedded=False, metadata={"source": "recorte"})
        document.assets[asset.id] = asset
    node.asset_id = asset.id
    node.metadata["bound_image_source"] = source


def _photo_ratio(path: str) -> float:
    from PIL import Image
    try:
        with Image.open(path) as image:
            return image.width / max(1, image.height)
    except (OSError, ValueError):
        return 0.0


def _swap_photo(document, page, node: GraphicsNode, source: str) -> None:
    """Troca a imagem sem o produto sair do lugar: no slot ela se ajusta; solta, a caixa passa a abraçar o produto."""
    from types import SimpleNamespace

    from .image_autofit import product_content_crop
    crop = {side: float((node.style.get("crop") or {}).get(side) or 0) for side in "ltrb"}
    _use_source(document, node, source)
    if any(slot.node_by_role.get("image") == node.id for slot in page.slots.values()):
        node.style.pop("crop", None)
        refit_replaced_photo(SimpleNamespace(document=document, page=page), node.id)
        return
    t = node.transform
    if t.rotation or node.metadata.get("manual_crop"):
        return
    full_w, full_h = t.width / max(.02, 1 - crop["l"] - crop["r"]), t.height / max(.02, 1 - crop["t"] - crop["b"])
    left, top = t.x - crop["l"] * full_w, t.y - crop["t"] * full_h
    ratio = _photo_ratio(source)
    if ratio and abs(full_w / full_h / ratio - 1) > .01:  # foto deitada do celular, que o recorte já endireitou
        height = full_w / ratio
        top, full_h = top + (full_h - height) / 2, height
    crop = {side: float(product_content_crop(source).get(side) or 0) for side in "ltrb"}
    if any(crop.values()):
        node.style["crop"] = crop
    else:
        node.style.pop("crop", None)
    t.x, t.y = left + crop["l"] * full_w, top + crop["t"] * full_h
    t.width, t.height = full_w * (1 - crop["l"] - crop["r"]), full_h * (1 - crop["t"] - crop["b"])


def apply_cutout(session, source: str, cut: str, node_id: str = "") -> int:
    """Põe a foto sem fundo no lugar da original. Sem ``node_id``, em todos os produtos do encarte que usam a foto.

    O recorte termina depois da importação: se a foto já foi trocada ou apagada nesse meio-tempo, nada muda.
    """
    from .image_autofit import fitted_product_source, source_path
    from .image_replace import _same_local_source
    document, name = session.document, source_path(source).name.casefold()

    def same(value: object) -> bool:  # o nome primeiro: perguntar ao disco por cada peça do encarte seria lento
        text = str(value or "")
        return bool(text) and source_path(text).name.casefold() == name and _same_local_source(str(source_path(text)), str(source_path(source)))
    if node_id:
        found = [(page, page.nodes[node_id]) for page in document.pages if node_id in page.nodes]
    else:
        ids = {(page.id, slot.node_by_role.get("image")) for page in document.pages for slot in page.slots.values()}
        found = [(page, node) for page in document.pages for node in page.nodes.values() if (page.id, node.id) in ids]
    found = [(page, node) for page, node in found if node.kind is NodeKind.IMAGE and same(fitted_product_source(document, node))]
    products = [] if node_id else [item for item in document.metadata.get("products") or []
                                   if isinstance(item, dict) and same(item.get("image_path") or item.get("image"))]
    if not found and not products:
        return 0
    with session.transaction("Remover o fundo"):
        for page, node in found:
            _swap_photo(document, page, node, cut)
        for item in products:
            item["image_path"] = item["image"] = cut
    return len(found) + len(products)


def restore_background(session, node_id: str) -> str:
    """A foto como ela veio."""
    from .image_autofit import fitted_product_source
    from .product_cutout import keep_background, original_of
    node = _editable(session, node_id)
    original = original_of(fitted_product_source(session.document, node))
    if original is None:
        raise ValueError("Esta foto não teve o fundo tirado pelo SR Studio.")
    keep_background(original)
    with session.transaction("Devolver o fundo"):
        _swap_photo(session.document, session.page, node, str(original))
    return str(original)


def refit_replaced_photo(session, node_id: str) -> None:
    """Foto trocada num slot: recorta a margem e usa a área livre; se foi ajustada à mão, mantém o lugar."""
    from .image_autofit import fitted_product_source, product_content_crop
    from .photo_clearance import AUTO_KEY, photo_silhouette, place_product_photo
    from .reference_flyers import is_reference_slot
    page = session.page
    node = page.node(node_id)
    slot = next((item for item in page.slots.values() if item.node_by_role.get("image") == node_id), None)
    if node is None or slot is None or not is_reference_slot(slot):
        return
    crop = product_content_crop(fitted_product_source(session.document, node))
    node.metadata.pop("manual_crop", None)
    if crop:
        node.style["crop"] = crop
    if node.metadata.get(AUTO_KEY) and place_product_photo(session.document, page, slot, force=False):
        return
    shape = photo_silhouette(session.document, node)
    if shape:
        t = node.transform
        area, cx, cy = t.width * t.height, t.x + t.width / 2, t.y + t.height / 2
        t.width = (area * shape[0]) ** .5
        t.height = t.width / shape[0]
        t.x, t.y = cx - t.width / 2, cy - t.height / 2


def white_background_removed(source: str, folder: Path, *, tolerance: int = 22) -> Path:
    """PNG sem o fundo claro ligado à borda. O branco de dentro da embalagem fica."""
    from PIL import Image, ImageChops, ImageDraw, ImageFilter

    from .image_replace import normalize_local_image_source
    path = normalize_local_image_source(source)
    target = folder / f"{sha256(f'{path}|{path.stat().st_mtime_ns}|{tolerance}'.encode()).hexdigest()[:20]}.png"
    if target.is_file():
        return target
    with Image.open(path) as opened:
        image = opened.convert("RGBA")
    if max(image.size) > 2000:
        image.thumbnail((2000, 2000), Image.LANCZOS)
    flat = Image.new("RGB", image.size, "white")
    flat.paste(image.convert("RGB"), mask=image.getchannel("A"))
    # Moldura de 1 px: o preenchimento alcança todo o contorno de uma vez.
    framed = Image.new("RGB", (image.width + 2, image.height + 2), "white")
    framed.paste(flat, (1, 1))
    difference = ImageChops.difference(framed, Image.new("RGB", framed.size, "white"))
    bands = difference.split()
    distance = ImageChops.lighter(ImageChops.lighter(bands[0], bands[1]), bands[2])
    light = distance.point(lambda value: 255 if value <= tolerance else 0)
    ImageDraw.floodfill(light, (0, 0), 128)
    outside = light.point(lambda value: 255 if value == 128 else 0).crop((1, 1, image.width + 1, image.height + 1))
    share = outside.histogram()[255] / (image.width * image.height)
    if share < .01:
        raise ValueError("Esta foto não tem fundo branco em volta.")
    if share > .985:
        raise ValueError("Não encontrei o produto nesta foto.")
    keep = outside.point(lambda value: 255 - value).filter(ImageFilter.MinFilter(3)).filter(ImageFilter.GaussianBlur(.8))
    image.putalpha(ImageChops.darker(image.getchannel("A"), keep))
    folder.mkdir(parents=True, exist_ok=True)
    image.save(target)
    return target
