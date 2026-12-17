"""PSD no encarte: abrir um arquivo do Photoshop como página nova e salvar a página com camadas."""
from __future__ import annotations

import os
import re
from collections.abc import Callable
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from typing import Any

from .model import AssetRef, GraphicsDocument, GraphicsNode, GraphicsPage, NodeKind, Transform
from .psd_file import Layer, flatten, read_psd, write_psd

PAGE_W = 1080.0
MOST_LAYERS = 400


def psd_folder() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home() / ".srstudio5") / "SRStudio" / "psd"


def _slug(name: str, other: str) -> str:
    return re.sub(r"[^\w-]+", "-", name)[:40].strip("-") or other


# --------------------------------------------------------------------------
# Abrir
# --------------------------------------------------------------------------
def unpack(path: str | Path, folder: Path | None = None) -> dict[str, Any]:
    """Lê o PSD e grava cada camada em PNG. Não mexe no encarte: pode rodar fora da linha da tela."""
    from PIL import Image, ImageChops, ImageStat
    path = Path(path)
    psd = read_psd(path)
    if len(psd.layers) > MOST_LAYERS:
        psd.layers, psd.notes = [Layer("Imagem", psd.merged or flatten(psd), 0, 0)], [f"mais de {MOST_LAYERS} camadas (entrou como imagem única)"]
    key = sha256(f"{path.resolve()}|{path.stat().st_mtime_ns}|{path.stat().st_size}".encode()).hexdigest()[:16]
    home = (folder or psd_folder()) / f"{_slug(path.stem, 'psd')}-{key}"
    home.mkdir(parents=True, exist_ok=True)
    layers = []
    for number, layer in enumerate(psd.layers):
        target = home / f"{number + 1:03d}-{_slug(layer.name, 'camada')}.png"
        if not target.is_file():
            partial = target.with_suffix(".parte.png")
            layer.image.save(partial, format="PNG")
            partial.replace(target)
        layers.append({"name": layer.name, "file": str(target), "x": layer.x, "y": layer.y, "width": layer.image.width, "height": layer.image.height,
                       "opacity": layer.opacity, "visible": layer.visible, "groups": list(layer.groups), "text": layer.text})
    gap = 0.0
    if psd.merged is not None and len(layers) > 1:
        small = (max(1, round(psd.width / max(psd.width, psd.height) * 400)), max(1, round(psd.height / max(psd.width, psd.height) * 400)))
        ours, theirs = (image.convert("RGB").resize(small, Image.Resampling.BOX) for image in (flatten(psd), psd.merged))
        gap = sum(ImageStat.Stat(ImageChops.difference(ours, theirs)).mean) / 3
    whole = ""
    if gap > 2.5:  # o Photoshop fez algo que as camadas sozinhas não mostram: guarda a imagem pronta também
        target = home / "000-imagem-pronta.png"
        psd.merged.convert("RGB").save(target)
        whole = str(target)
    return {"name": path.stem, "width": psd.width, "height": psd.height, "layers": layers, "notes": psd.notes, "gap": round(gap, 2), "whole": whole}


def add_psd_page(session, found: dict[str, Any]) -> tuple[str, int]:
    """Página nova com uma camada por item, na mesma posição do Photoshop."""
    width, height = float(found["width"]), float(found["height"])
    if not found.get("layers"):
        raise ValueError("O PSD não tem nenhuma camada com desenho.")
    k = PAGE_W / width
    page = GraphicsPage(name=str(found["name"])[:60] or "Photoshop", width=PAGE_W, height=height * k)
    page.metadata["psd"] = {"name": found["name"], "width": width, "height": height}
    with session.transaction("Abrir PSD"):
        session.document.add_page(page)
        if found.get("whole"):  # fica escondida embaixo, para comparar ou usar no lugar das camadas
            _picture(session.document, page, "Imagem pronta do Photoshop", found["whole"], Transform(x=0, y=0, width=page.width, height=page.height)).visible = False
        for layer in found["layers"]:
            node = _picture(session.document, page, " / ".join([*layer.get("groups", [])[-1:], layer["name"]])[:80], layer["file"],
                            Transform(x=layer["x"] * k, y=layer["y"] * k, width=layer["width"] * k, height=layer["height"] * k))
            node.z_index = len(page.nodes)
            node.opacity, node.visible = float(layer.get("opacity", 1)), bool(layer.get("visible", True))
            if layer.get("text"):
                node.metadata["psd_text"] = {**layer["text"], "scale": k}
    session.clear_selection()
    return page.id, len(found["layers"])


def _picture(document: GraphicsDocument, page: GraphicsPage, name: str, file: str, place: Transform) -> GraphicsNode:
    asset = document.add_asset(AssetRef(kind="image", source=str(Path(file).resolve()), embedded=False, metadata={"source": "psd"}))
    node = GraphicsNode(kind=NodeKind.IMAGE, name=name, asset_id=asset.id, transform=place, style={"fit": "fill"},
                        metadata={"bound_image_source": asset.source, "free_image": True})
    page.add_node(node)
    return node


def text_from_layer(session, node_id: str) -> str:
    """Camada de texto do Photoshop vira texto de verdade, no mesmo lugar. A imagem sai."""
    node = session.page.node(str(node_id or ""))
    kept = node.metadata.get("psd_text") if node is not None else None
    if not kept:
        raise ValueError("Este item não veio de uma camada de texto.")
    if session.effective_locked(node.id):
        raise ValueError("O item está bloqueado.")
    t, text = node.transform, str(kept["text"])
    lines = max(1, len(text.splitlines()))
    size = float(kept.get("size") or 0) * float(kept.get("scale") or 1)
    if size <= 0:
        size = t.height / lines * .8
    room = size * .45  # a caixa do Photoshop é justa na tinta; a letra precisa de folga
    made = GraphicsNode(kind=NodeKind.TEXT, name=node.name, text=text, transform=replace(t, x=t.x - room, y=t.y - room, width=t.width + 2 * room, height=t.height + 2 * room),
                        opacity=node.opacity, style={"font_family": str(kept.get("font") or "Segoe UI").split("-")[0], "font_size": size, "font_size_unit": "px", "font_weight": 700 if "Bold" in str(kept.get("font")) or "Black" in str(kept.get("font")) else 400,
                                                     "color": kept.get("color") or "#111827", "align": kept.get("align") or "center", "fit_inside_box": True})
    with session.transaction("Virar texto"):
        session.page.add_node(made)
        made.z_index = node.z_index
        session.page.remove_node(node.id)
    session.select(made.id)
    return made.id


# --------------------------------------------------------------------------
# Salvar
# --------------------------------------------------------------------------
def page_layers(document: GraphicsDocument, page: GraphicsPage, scale: float, progress: Callable[[float], None] | None = None) -> list[Layer]:
    """Cada item da página numa camada, com giro e efeitos já aplicados; os itens de um produto ficam numa pasta."""
    import math

    from PIL import Image

    from .qt_renderer import _configure_painter, _effect_room, _effective_opacity, _has_hidden_ancestor, _qt, _render_node, node_effects
    QtCore, QtGui = _qt()
    owner: dict[str, str] = {}
    for slot in page.slots.values():
        product = slot.metadata.get("product_snapshot") or {}
        label = str(product.get("display_name") or product.get("name") or slot.name or "Produto")
        members = {str(slot.metadata.get("root_node_id") or ""), *map(str, slot.node_by_role.values()), *map(str, slot.metadata.get("decorative_nodes") or [])}
        owner.update({member: label for member in members if member})
    whole = QtCore.QRectF(0, 0, page.width, page.height)
    nodes = [node for node in page.ordered_nodes() if node.kind is not NodeKind.GROUP and node.visible and not _has_hidden_ancestor(page, node)]
    base = Image.new("RGBA", (max(1, round(page.width * scale)), max(1, round(page.height * scale))), QtGui.QColor(page.background).name())
    layers = [Layer("Cor do fundo", base, 0, 0)]
    for number, node in enumerate(nodes):
        if progress is not None:
            progress(number / max(1, len(nodes)))
        room, t = _effect_room(node, node_effects.clean(node.style.get("effects")), QtCore), node.transform
        turn = QtGui.QTransform()
        cx, cy = t.x + t.width * t.pivot_x, t.y + t.height * t.pivot_y
        turn.translate(cx, cy)
        turn.rotate(float(t.rotation))
        turn.scale(float(t.scale_x), float(t.scale_y))
        turn.translate(-cx, -cy)
        box = turn.mapRect(room.adjusted(-30, -30, 30, 30) if node.style.get("shadow") else room).intersected(whole)
        if box.width() < .5 or box.height() < .5:
            continue
        x0, y0 = math.floor(box.x() * scale), math.floor(box.y() * scale)
        x1, y1 = min(base.width, math.ceil(box.right() * scale)), min(base.height, math.ceil(box.bottom() * scale))
        if x1 <= x0 or y1 <= y0:
            continue
        image = QtGui.QImage(x1 - x0, y1 - y0, QtGui.QImage.Format_ARGB32_Premultiplied)
        image.fill(QtCore.Qt.transparent)
        painter = QtGui.QPainter(image)
        try:
            _configure_painter(painter, QtGui)
            painter.translate(-x0, -y0)
            painter.scale(scale, scale)
            _render_node(painter, document, page, replace(node, opacity=1.0, parent_id=None), [], QtCore, QtGui)
        finally:
            painter.end()
        flat = image.convertToFormat(QtGui.QImage.Format_RGBA8888)
        picture = Image.frombuffer("RGBA", (flat.width(), flat.height()), bytes(flat.constBits()), "raw", "RGBA", flat.bytesPerLine(), 1).copy()
        ink = picture.getchannel("A").getbbox()
        if ink is None:
            continue
        name = node.name or {"text": node.text}.get(node.kind.value) or node.kind.value
        if node.kind is NodeKind.TEXT and node.text:
            name = " ".join(node.text.split())
        group = _group_of(page, node, owner)
        layers.append(Layer(name[:80], picture.crop(ink), x0 + ink[0], y0 + ink[1], _effective_opacity(page, node), True, (group,) if group else ()))
    return layers


def _group_of(page: GraphicsPage, node: GraphicsNode, owner: dict[str, str]) -> str:
    seen, current = set(), node
    while current is not None and current.id not in seen:
        if current.id in owner:
            return owner[current.id][:60]
        seen.add(current.id)
        current = page.node(current.parent_id) if current.parent_id else None
    return ""


def export_psd(document: GraphicsDocument, target: Path, *, page_index: int = 0, dpi: int = 300, progress: Callable[[float], None] | None = None) -> tuple[Path, int]:
    import tempfile

    from PIL import Image

    from .fonts import register_qt_document_fonts
    from .qt_renderer import _raster_scale, render_png
    page = document.pages[page_index]
    register_qt_document_fonts(document)
    scale = _raster_scale(page, dpi=dpi, target_width=None)
    layers = page_layers(document, page, scale, progress)
    with tempfile.TemporaryDirectory(prefix="sr-psd-") as folder:
        render_png(document, Path(folder) / "pagina.png", page_index=page_index, dpi=dpi)
        with Image.open(Path(folder) / "pagina.png") as opened:
            merged = opened.convert("RGB")
    write_psd(target, merged.size, layers, merged, dpi=dpi)
    return target, len(layers)


__all__ = ["add_psd_page", "export_psd", "page_layers", "psd_folder", "text_from_layer", "unpack"]
