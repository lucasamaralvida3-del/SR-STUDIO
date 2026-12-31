"""Posição da foto sem invadir preço nem nome.

A foto ocupa o maior tamanho possível dentro da sua área, medido pelos pixels
visíveis do produto (e não pela caixa do arquivo). Uma ponta pequena pode
encostar atrás da plaqueta, como nos encartes originais, mas nunca chega à
região onde ficam os números: mesmo que a ordem das camadas seja perdida em
alguma tela, o preço e o nome continuam legíveis.
"""
from __future__ import annotations

from functools import lru_cache
from queue import Empty, SimpleQueue
from threading import Lock, Thread
from typing import Any, Iterable
import time

from .model import BindingRole, GraphicsPage, Rect, SmartSlot

SOFT_LIMIT = .05  # parte do produto que pode ficar atrás da plaqueta
# Nos encartes originais a foto enche o cartão e passa por trás da plaqueta (camada 40 sobre a 10).
CARD_LIMIT = .22
TAG_LIMIT = .08
HARD_LIMIT = 0.0  # parte do produto que pode alcançar a região dos números
_GRID = 56
AUTO_KEY = "auto_photo_rect"
FIT_KEY = "photo_clearance"
FIT_REVISION = 87


@lru_cache(maxsize=512)
def _silhouette(path: str, _stamp: int, crop: tuple[float, float, float, float]):
    """(proporção, tabela acumulada dos pixels visíveis) da foto já recortada."""
    from PIL import Image
    with Image.open(path) as image:
        width, height = image.size
        box = (round(crop[0] * width), round(crop[1] * height),
               max(round(crop[0] * width) + 1, round((1 - crop[2]) * width)),
               max(round(crop[1] * height) + 1, round((1 - crop[3]) * height)))
        ratio = (box[2] - box[0]) / (box[3] - box[1])
        if "A" in image.getbands() or "transparency" in image.info:
            alpha = image.convert("RGBA").getchannel("A").crop(box).resize((_GRID, _GRID), Image.BOX)
            cells = [value >= 40 for value in alpha.tobytes()]
        else:
            cells = [True] * (_GRID * _GRID)
    table = [[0] * (_GRID + 1)]
    for row in range(_GRID):
        line, total = [0], 0
        for column in range(_GRID):
            total += cells[row * _GRID + column]
            line.append(table[-1][column + 1] + total)
        table.append(line)
    return ratio, table


def photo_silhouette(document, node):
    from .image_autofit import fitted_product_source, source_path
    try:
        path = source_path(fitted_product_source(document, node))
        crop = node.style.get("crop") if isinstance(node.style.get("crop"), dict) else {}
        return _measured(path, crop)
    except (OSError, ValueError, TypeError, AttributeError):
        return None


def _measured(path, crop: dict[str, Any]):
    return _silhouette(str(path), path.stat().st_mtime_ns,
                       tuple(min(.95, max(0.0, float(crop.get(side) or 0))) for side in "ltrb"))


class PhotosAhead:
    """Mede as fotos da lista em segundo plano. Montar o encarte abria e media foto por foto com a tela parada.

    São as mesmas contas, guardadas no mesmo lugar: o que ainda não foi medido na hora de montar é medido ali, como sempre.
    """

    MOST = 400  # menos do que _silhouette guarda

    def __init__(self) -> None:
        self._asked: set[str] = set()
        self._queue: SimpleQueue[str] = SimpleQueue()
        self._lock, self._running = Lock(), False

    def ask(self, sources: Iterable[str]) -> None:
        fresh = [source for source in dict.fromkeys(sources) if source and source not in self._asked][:max(0, self.MOST - len(self._asked))]
        if not fresh:
            return
        self._asked.update(fresh)
        for source in fresh:
            self._queue.put(source)
        with self._lock:
            if not self._running:
                self._running = True
                Thread(target=self._work, name="sr-medir-fotos", daemon=True).start()

    def _work(self) -> None:
        from .image_autofit import product_content_crop, source_path
        while True:
            with self._lock:
                try:
                    source = self._queue.get_nowait()
                except Empty:
                    self._running = False
                    return
            try:
                _measured(source_path(source), product_content_crop(source))
            except Exception:  # noqa: BLE001 - foto que não abre: quem monta decide, como sempre
                pass
            time.sleep(.01)  # a tela vem primeiro


def _covered(table, photo: Rect, obstacle: Rect) -> float:
    """Fração do produto visível que cai dentro do obstáculo."""
    def cell(value: float, start: float, size: float) -> int:
        return round(min(1.0, max(0.0, (value - start) / size)) * _GRID)
    x0, x1 = cell(obstacle.x, photo.x, photo.width), cell(obstacle.right, photo.x, photo.width)
    y0, y1 = cell(obstacle.y, photo.y, photo.height), cell(obstacle.bottom, photo.y, photo.height)
    if x1 <= x0 or y1 <= y0:
        return 0.0
    return (table[y1][x1] - table[y0][x1] - table[y1][x0] + table[y0][x0]) / max(1, table[-1][-1])


def best_photo_rect(silhouette, area: Rect, plates: Iterable[Rect], limit: float = SOFT_LIMIT,
                    sway: float = .5, behind: bool = False) -> Rect:
    """Maior foto que deixa as plaquetas livres; empate fica com a mais central."""
    ratio, table = silhouette
    plates = list(plates)
    width = min(area.width, area.height * ratio)
    height = width / ratio
    # Números e letras começam a ~10% da borda da plaqueta.
    texts = [Rect(p.x + p.height * .10, p.y + p.height * .10, p.width - p.height * .20, p.height * .80) for p in plates]
    steps = [i / 8 for i in range(9)]
    spots = sorted(((fx, fy) for fx in steps for fy in steps if abs(fx - .5) <= sway), key=lambda f: ((f[0] - .5) ** 2 + (f[1] - .5) ** 2, f))
    fallback: tuple[float, Rect] | None = None
    for step in range(26):
        scale = 1 - step * .025
        w, h = width * scale, height * scale
        for fx, fy in spots:
            photo = Rect(area.x + (area.width - w) * fx, area.y + (area.height - h) * fy, w, h)
            soft = sum(_covered(table, photo, plate) for plate in plates)
            hard = sum(_covered(table, photo, text) for text in texts)
            if soft <= limit and (behind or hard <= HARD_LIMIT):
                return photo
            if fallback is None or soft + hard < fallback[0] - 1e-9:
                fallback = (soft + hard, photo)
    return fallback[1] if fallback else area


def free_photo_area(photo: Rect, obstacles: Iterable[Rect], frames: Iterable[Rect], page: Rect, *,
                    growth: float = .45) -> Rect:
    """Espaço que a foto pode ocupar: cresce a partir da caixa original até encostar em algo.

    A caixa original tem a forma do produto que estava nela. Um produto deitado
    numa caixa em pé ficava minúsculo; com a área livre ele mantém a mesma escala.
    """
    bounds = page
    for frame in frames:  # cartão que contém a foto: ela não sai dele
        if frame.x <= photo.x + 2 and frame.y <= photo.y + 2 and frame.right >= photo.right - 2 \
                and frame.bottom >= photo.bottom - 2:
            left, top = max(bounds.x, frame.x + 3), max(bounds.y, frame.y + 3)
            bounds = Rect(left, top, min(bounds.right, frame.right - 3) - left, min(bounds.bottom, frame.bottom - 3) - top)

    def overlap(a: Rect, b: Rect) -> bool:
        return min(a.right, b.right) - max(a.x, b.x) > 0 and min(a.bottom, b.bottom) - max(a.y, b.y) > 0
    blocked = [item for item in obstacles if not overlap(photo, item)]
    x0, y0, x1, y1 = photo.x, photo.y, photo.right, photo.bottom
    reach_x, reach_y = photo.width * growth / 2, photo.height * growth / 2
    steps = 24
    alive = {"left", "right", "top"}  # a base fica onde o original apoia o produto
    for _ in range(steps):
        for side in ("left", "right", "top"):
            if side not in alive:
                continue
            nx0, ny0, nx1, ny1 = x0, y0, x1, y1
            if side == "left":
                nx0 -= reach_x / steps
            elif side == "right":
                nx1 += reach_x / steps
            else:
                ny0 -= reach_y / steps
            grown = Rect(nx0, ny0, nx1 - nx0, ny1 - ny0)
            outside = (side == "left" and nx0 < bounds.x) or (side == "right" and nx1 > bounds.right) \
                or (side == "top" and ny0 < bounds.y)
            if outside or any(overlap(grown, item) for item in blocked):
                alive.discard(side)
            else:
                x0, y0, x1, y1 = nx0, ny0, nx1, ny1
    return Rect(x0, y0, x1 - x0, y1 - y0)


def balanced_size(ratio: float, original: Rect, area: Rect) -> tuple[float, float]:
    """Mesmo peso visual da foto original, sem passar da área livre."""
    mass = original.width * original.height * .92
    width = (mass * ratio) ** .5
    width = min(width, area.width, area.height * ratio)
    width = max(width, min(original.width, original.height * ratio))  # nunca menor que antes
    return width, width / ratio


def text_ink(node) -> Rect:
    """Caixa das letras, sem a folga da linha da fonte."""
    from .reference_flyers import CAP, LINE_SPACING
    size, rows = float(node.style.get("font_size") or 0), str(node.text or "").count("\n")
    height = (CAP + LINE_SPACING * rows) * size
    return Rect(node.transform.x + size * .2, node.transform.y + (node.transform.height - height) / 2,
                max(1.0, node.transform.width - size * .4), max(1.0, height))


def clear_of_texts(silhouette, page: GraphicsPage, slot: SmartSlot, current: Rect, area: Rect, *,
                   limit: float = SOFT_LIMIT) -> Rect:
    """Modelos aprendidos: mantém a posição original, a não ser que o texto esconda o produto.

    ``limit``: parte do produto que a própria arte já deixa atrás do preço.
    """
    ids = [slot.node_by_role.get(role.value) for role in (
        BindingRole.NAME, BindingRole.CURRENCY, BindingRole.PRICE_REAIS, BindingRole.PRICE_CENTS, BindingRole.UNIT)]
    texts = [text_ink(node) for node in (page.node(str(i or "")) for i in ids) if node is not None and node.text]
    _ratio, table = silhouette
    hidden = sum(_covered(table, current, text) for text in texts)
    if hidden <= limit:
        return current
    # Continua alinhada com o próprio preço: sobe ou diminui, sem fugir para o lado.
    center = current.x + current.width / 2
    half = max(current.width / 2, min(center - area.x, area.right - center))
    bottom = min(area.bottom, current.bottom)
    best = best_photo_rect(silhouette, Rect(center - half, area.y, half * 2, max(1.0, bottom - area.y)), texts, limit, sway=.13)
    if best.width < current.width * .55 or sum(_covered(table, best, text) for text in texts) > hidden * .5:
        return current
    return best


def _relative(rect: Rect, root: Rect) -> list[float]:
    return [(rect.x - root.x) / root.width, (rect.y - root.y) / root.height, rect.width / root.width,
            rect.height / root.height]


def _same(a: Iterable[float], b: Iterable[float]) -> bool:
    return all(abs(x - y) < .004 for x, y in zip(a, b, strict=True))


def _regions(page: GraphicsPage, slot: SmartSlot, root: Rect) -> tuple[Rect, list[Rect], Rect] | None:
    """(área da foto, plaquetas, caixa usada até a Beta 84)."""
    from . import reference_flyers as ref
    style = str(slot.metadata.get(ref.STYLE_KEY) or "")
    geometry = dict(slot.metadata.get("reference_geometry") or {})
    # A plaquinha "NA PROMOÇÃO" pode encostar na foto, mas não esconder o produto.
    second = [ref._abs(slot.metadata["second_price_rect"], root)] if slot.metadata.get("second_price_rect") else []
    if style == "strip":
        dense = bool(geometry.get("dense"))
        origin, first = (1056.0, 1088.0) if dense else (ref.STRIP_TOP, 1042.0)
        k = root.height / (ref.STRIP_BAND_Y + ref.STRIP_BAND_H - origin)
        band = root.bottom - ref.STRIP_BAND_H * k
        top = root.y + (first - origin) * k
        old = Rect(root.x + 6 * k, top, root.width - 12 * k, (1222.0 - first) * k)
        name = page.node(str(slot.node_by_role.get(BindingRole.NAME.value) or ""))
        if name is not None and str(name.text or "").strip():
            size = float(name.style.get("font_size") or 0)
            rows = str(name.text).count("\n")
            baseline = name.transform.y + (ref.ASCENT / ref.UPM + ref.LINE_SPACING * rows) * size
            top = max(root.y, baseline + size * .10 + 3 * k)
        return Rect(old.x, top, old.width, max(1.0, band - 3 * k - top)), second, old
    if style == "card":
        frame = ref._abs(geometry["frame"], root)
        k = frame.width / 310.0
        old = Rect(frame.x + 15.7 * k, frame.y + 65.7 * k, 278.6 * k, 228.0 * k)
        area = Rect(frame.x + 7 * k, frame.y + 63 * k, 296 * k, 232 * k)
        return area, [ref._abs(geometry["plate"], root)], old
    if style == "tag" and geometry.get("photo"):
        plate = ref._abs(geometry["plate"], root)
        k = plate.width / ref.PLATE_W
        area = ref._abs(geometry["photo"], root)
        label = Rect(plate.x + 2 * k, plate.y - 99 * k, plate.width - 4 * k, plate.height + 99 * k)
        return area, [label, *second], area
    return None


def place_reference_photo(document, page: GraphicsPage, slot: SmartSlot, *, force: bool = True) -> bool:
    """Reposiciona a foto. Sem ``force``, respeita a foto movida pelo usuário."""
    node = page.node(str(slot.node_by_role.get(BindingRole.IMAGE.value) or ""))
    root_node = page.node(str(slot.metadata.get("root_node_id") or ""))
    if node is None or root_node is None:
        return False
    root = root_node.rect.normalized()
    found = _regions(page, slot, root) if root.width > 0 and root.height > 0 else None
    if found is None:
        return False
    area, plates, old = found
    if not force and not _same(_relative(node.rect, root), node.metadata.get(AUTO_KEY) or _relative(old, root)):
        return False
    silhouette = photo_silhouette(document, node)
    limit = TAG_LIMIT if slot.metadata.get("reference_style") == "tag" else CARD_LIMIT
    rect = best_photo_rect(silhouette, area, plates, limit, behind=True) if silhouette else area
    node.transform.x, node.transform.y = rect.x, rect.y
    node.transform.width, node.transform.height = rect.width, rect.height
    node.metadata[AUTO_KEY] = _relative(rect, root)
    return True


def place_product_photo(document, page: GraphicsPage, slot: SmartSlot, *, force: bool = True) -> bool:
    """Posição automática em qualquer modelo. Sem ``force``, a foto ajustada à mão fica como está."""
    from .reference_flyers import STYLE_KEY
    style = str(slot.metadata.get(STYLE_KEY) or "")
    if style != "learned" and not style.startswith("grid"):
        return place_reference_photo(document, page, slot, force=force)
    node = page.node(str(slot.node_by_role.get(BindingRole.IMAGE.value) or ""))
    root_node = page.node(str(slot.metadata.get("root_node_id") or ""))
    if node is None or root_node is None:
        return False
    root = root_node.rect.normalized()
    if not force and node.metadata.get(AUTO_KEY) and not _same(_relative(node.rect, root), node.metadata[AUTO_KEY]):
        return False
    if style == "learned":
        from .layout_memory import place_learned_image
        place_learned_image(document, page, slot)
    else:
        from .grid_flyers import place_grid_image
        place_grid_image(document, page, slot)
    node.metadata[AUTO_KEY] = _relative(node.rect, root)
    return True


def upgrade_reference_photo(document, page: GraphicsPage, slot: SmartSlot) -> None:
    """Corrige uma vez os encartes montados até a Beta 84, sem mexer no que foi ajustado à mão."""
    from .reference_flyers import STRIP_PHOTO_Z, STYLE_KEY, layout_reference_slot
    if slot.metadata.get("reference_promo") and not slot.metadata.get("second_price_rect") and not slot.locked \
            and str(slot.metadata.get(STYLE_KEY) or "") in {"card", "tag", "strip"}:
        layout_reference_slot(page, slot)  # encarte salvo com o selo branco das versões anteriores
        place_reference_photo(document, page, slot, force=False)
    if int(slot.metadata.get(FIT_KEY) or 0) >= FIT_REVISION:
        return
    slot.metadata[FIT_KEY] = FIT_REVISION
    style = str(slot.metadata.get(STYLE_KEY) or "")
    node = page.node(str(slot.node_by_role.get(BindingRole.IMAGE.value) or ""))
    if style not in {"card", "tag", "strip"} or node is None or slot.locked:
        return
    geometry: dict[str, Any] = dict(slot.metadata.get("reference_geometry") or {})
    root_node = page.node(str(slot.metadata.get("root_node_id") or ""))
    if style == "tag" and not geometry.get("photo") and root_node is not None:
        # A área original não era gravada: a caixa atual é a referência.
        geometry["photo"] = _relative(node.rect, root_node.rect.normalized())
        slot.metadata["reference_geometry"] = geometry
    if style == "strip" and node.z_index == 45:
        node.z_index = STRIP_PHOTO_Z
    if style == "card":
        _upgrade_card_name(page, slot, layout_reference_slot)
    if node.asset_id or node.metadata.get("bound_image_source"):
        place_reference_photo(document, page, slot, force=False)


def _upgrade_card_name(page: GraphicsPage, slot: SmartSlot, layout) -> None:
    """Nome em duas linhas saía por cima do painel branco; reposiciona só se não foi movido."""
    name = page.node(str(slot.node_by_role.get(BindingRole.NAME.value) or ""))
    root = page.node(str(slot.metadata.get("root_node_id") or ""))
    if name is None or root is None or "\n" not in str(name.text or ""):
        return
    frame = (slot.metadata.get("reference_geometry") or {}).get("frame")
    if not frame:
        return
    side = frame[2] * root.rect.width
    top = root.rect.y + frame[1] * root.rect.height
    if abs(name.transform.y + name.transform.height / 2 - (top + side * .101)) < side * .03:
        layout(page, slot)
