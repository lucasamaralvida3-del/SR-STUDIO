from __future__ import annotations

"""Renderizador de produção do SR Graphics Engine 2 usando o mesmo stack Qt.

O editor interativo usa Qt Quick; este módulo usa QPainter/QPdfWriter para
exportar PNG/PDF sem depender do tamanho da janela ou do zoom do usuário.
A geometria persistida em SR Scene continua sendo a única fonte de verdade.
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable
import copy
import math
import unicodedata

from . import node_effects
from .fonts import register_qt_document_fonts
from .image_crop import crop_pixel_box
from .image_fill import drawingml_fill_destination, has_drawingml_fill_rect
from .model import CoordinateUnit, GraphicsDocument, GraphicsNode, GraphicsPage, NodeKind, Rect
from .preflight import run_preflight


@dataclass(slots=True)
class RenderWarning:
    code: str
    message: str
    page_id: str = ""
    node_id: str = ""


@dataclass(slots=True)
class RenderReport:
    output: Path
    format: str
    pages: int
    width: int = 0
    height: int = 0
    warnings: list[RenderWarning] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.output.is_file() and self.output.stat().st_size > 0


def qt_renderer_available() -> bool:
    try:
        import PySide6  # noqa: F401
    except Exception:
        return False
    return True


def render_png(
    document: GraphicsDocument,
    output: str | Path,
    *,
    page_index: int = 0,
    dpi: int = 300,
    target_width: int | None = None,
    transparent: bool = False,
) -> RenderReport:
    QtCore, QtGui = _qt()
    if not 0 <= page_index < len(document.pages):
        raise IndexError("Página inexistente.")
    font_report = register_qt_document_fonts(document)
    page = document.pages[page_index]
    scale = _raster_scale(page, dpi=dpi, target_width=target_width)
    width = max(1, round(page.width * scale))
    height = max(1, round(page.height * scale))
    image = QtGui.QImage(width, height, QtGui.QImage.Format_ARGB32_Premultiplied)
    image.fill(QtCore.Qt.transparent if transparent else QtGui.QColor(page.background))
    painter = QtGui.QPainter(image)
    if not painter.isActive():
        raise RuntimeError("Qt não conseguiu iniciar o renderizador raster.")
    warnings: list[RenderWarning] = [RenderWarning("FONT_REGISTRATION", item) for item in font_report.warnings]
    try:
        _configure_painter(painter, QtGui)
        painter.scale(scale, scale)
        # O QImage já foi inicializado com o background opaco ou transparente.
        # Repintar a página quando transparent=True destruía o canal alpha.
        _render_page(painter, document, page, warnings, QtCore, QtGui, paint_background=False)
    finally:
        painter.end()
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.suffix.lower() != ".png":
        target = target.with_suffix(".png")
    # No Qt, qualidade 100 grava o PNG sem compressão (57 MB por página). O padrão
    # tem os mesmos pixels; sem transparência, o canal alpha também não vai.
    if not transparent:
        image = image.convertToFormat(QtGui.QImage.Format_RGB32)
    if not image.save(str(target), "PNG", -1):
        raise RuntimeError(f"Falha ao salvar PNG: {target}")
    return RenderReport(target, "png", 1, width, height, warnings)


def render_pdf(
    document: GraphicsDocument,
    output: str | Path,
    *,
    dpi: int = 600,
    page_indices: Iterable[int] | None = None,
) -> RenderReport:
    QtCore, QtGui = _qt()
    indices = list(range(len(document.pages))) if page_indices is None else [int(i) for i in page_indices]
    if not indices:
        raise ValueError("Nenhuma página selecionada para PDF.")
    if any(index < 0 or index >= len(document.pages) for index in indices):
        raise IndexError("Página inexistente na seleção de PDF.")
    font_report = register_qt_document_fonts(document)
    target = Path(output)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.suffix.lower() != ".pdf":
        target = target.with_suffix(".pdf")
    writer = QtGui.QPdfWriter(str(target))
    writer.setResolution(max(72, int(dpi)))
    writer.setCreator("SR Graphics Engine 2.0")
    writer.setTitle(document.name)
    first = document.pages[indices[0]]
    writer.setPageSize(_qt_page_size(first, QtCore, QtGui))
    painter = QtGui.QPainter(writer)
    if not painter.isActive():
        raise RuntimeError("Qt não conseguiu iniciar o renderizador PDF.")
    warnings: list[RenderWarning] = [RenderWarning("FONT_REGISTRATION", item) for item in font_report.warnings]
    try:
        _configure_painter(painter, QtGui)
        for position, index in enumerate(indices):
            page = document.pages[index]
            if position:
                writer.setPageSize(_qt_page_size(page, QtCore, QtGui))
                if not writer.newPage():
                    raise RuntimeError("Falha ao criar nova página no PDF.")
            painter.save()
            try:
                logical_width_px = writer.width()
                logical_height_px = writer.height()
                scale = min(logical_width_px / max(page.width, 1e-6), logical_height_px / max(page.height, 1e-6))
                painter.scale(scale, scale)
                _render_page(painter, document, page, warnings, QtCore, QtGui, paint_background=True)
            finally:
                painter.restore()
    finally:
        painter.end()
    return RenderReport(target, "pdf", len(indices), warnings=warnings)


def validate_renderability(document: GraphicsDocument) -> list[RenderWarning]:
    warnings = [RenderWarning(issue.code, issue.message, issue.page_id, issue.node_id) for issue in run_preflight(document)]
    for page in document.pages:
        for node in page.nodes.values():
            if node.kind is NodeKind.PATH and not node.metadata.get("svg_path") and not node.metadata.get("custom_path"):
                warnings.append(RenderWarning("PATH_UNSUPPORTED", "Path sem geometria vetorial; será ignorado até a conversão de geometria.", page.id, node.id))
            if node.kind in {NodeKind.IMAGE, NodeKind.BACKGROUND} and _image_source(document, node):
                source = _image_source(document, node)
                if not _source_is_local(source):
                    warnings.append(RenderWarning("REMOTE_ASSET", "Asset remoto deve ser materializado antes da exportação de produção.", page.id, node.id))
    return warnings


def _qt():
    try:
        from PySide6 import QtCore, QtGui
    except Exception as exc:
        raise RuntimeError("Renderização Qt requer o extra 'graphics2' (PySide6).") from exc
    return QtCore, QtGui


def _configure_painter(painter, QtGui) -> None:
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    painter.setRenderHint(QtGui.QPainter.TextAntialiasing, True)
    painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform, True)
    painter.setRenderHint(QtGui.QPainter.LosslessImageRendering, True)


def _render_page(painter, document: GraphicsDocument, page: GraphicsPage, warnings: list[RenderWarning], QtCore, QtGui, *, paint_background: bool) -> None:
    if paint_background:
        painter.save()
        painter.setPen(QtCore.Qt.NoPen)
        painter.setBrush(QtGui.QBrush(QtGui.QColor(page.background)))
        painter.drawRect(QtCore.QRectF(0, 0, page.width, page.height))
        painter.restore()
    selected_roots = [node for node in page.ordered_nodes() if node.visible and not _has_hidden_ancestor(page, node)]
    for node in selected_roots:
        if node.kind is NodeKind.GROUP:
            continue
        _render_node(painter, document, page, node, warnings, QtCore, QtGui)


def _render_node(painter, document: GraphicsDocument, page: GraphicsPage, node: GraphicsNode, warnings: list[RenderWarning], QtCore, QtGui) -> None:
    t = node.transform
    if t.width <= 0 and t.height <= 0 and node.kind is not NodeKind.LINE:
        return
    painter.save()
    try:
        painter.setOpacity(_effective_opacity(page, node))
        cx = t.x + t.width * t.pivot_x
        cy = t.y + t.height * t.pivot_y
        if t.rotation:
            painter.translate(cx, cy)
            painter.rotate(float(t.rotation))
            painter.translate(-cx, -cy)
        if t.scale_x != 1.0 or t.scale_y != 1.0:
            painter.translate(cx, cy)
            painter.scale(float(t.scale_x), float(t.scale_y))
            painter.translate(-cx, -cy)

        effects = node_effects.clean(node.style.get("effects"))
        if effects:
            _draw_with_effects(painter, document, page, node, effects, warnings, QtCore, QtGui)
        else:
            _draw_outer_shadow(painter, node, QtCore, QtGui)
            _draw_body(painter, document, page, node, warnings, QtCore, QtGui)
    finally:
        painter.restore()


def _draw_body(painter, document: GraphicsDocument, page: GraphicsPage, node: GraphicsNode, warnings: list[RenderWarning], QtCore, QtGui) -> None:
    if node.kind is NodeKind.TEXT and isinstance(node.style.get("gradient"), dict):
        _draw_gradient_text(painter, document, page, node, warnings, QtCore, QtGui)
    elif node.kind is NodeKind.TEXT:
        _draw_text(painter, node, QtCore, QtGui)
    elif node.kind in {NodeKind.IMAGE, NodeKind.BACKGROUND}:
        _draw_image(painter, document, page, node, warnings, QtCore, QtGui)
    elif node.kind is NodeKind.RECT:
        _draw_rect(painter, node, QtCore, QtGui)
    elif node.kind is NodeKind.ELLIPSE:
        _draw_ellipse(painter, node, QtCore, QtGui)
    elif node.kind is NodeKind.LINE:
        _draw_line(painter, node, QtCore, QtGui)
    elif node.kind is NodeKind.PATH:
        _draw_path(painter, page, node, warnings, QtCore, QtGui)


def _draw_gradient_text(painter, document, page, node, warnings, QtCore, QtGui) -> None:
    """A letra serve de molde para o degradê."""
    room = _effect_room(node, {}, QtCore)
    scale = max(.05, min(math.sqrt(abs(painter.worldTransform().determinant())) or 1.0, EFFECT_SIDE / max(1.0, room.width(), room.height())))
    plain = copy.copy(node)
    plain.style = {key: value for key, value in node.style.items() if key != "gradient"}
    image = _body_picture(document, page, plain, room, scale, warnings, QtCore, QtGui)
    t = node.transform
    brush = _linear_gradient_brush(node.style["gradient"], QtCore.QRectF(t.x, t.y, t.width, t.height), QtCore, QtGui)
    if brush is not None:
        inner = QtGui.QPainter(image)
        inner.scale(scale, scale)
        inner.translate(-room.x(), -room.y())
        inner.setCompositionMode(QtGui.QPainter.CompositionMode_SourceIn)
        inner.fillRect(room, brush)
        inner.end()
    painter.drawImage(QtCore.QRectF(room.x(), room.y(), image.width() / scale, image.height() / scale), image)


# --------------------------------------------------------------------------
# Efeitos
# --------------------------------------------------------------------------
EFFECT_SIDE = 2600  # maior lado, em pontos, da figura de sombra e contorno


def _effect_room(node: GraphicsNode, effects: dict, QtCore):
    """A caixa do item com o espaço dos efeitos e do que ele mesmo desenha para fora (texto em curva, traço)."""
    t = node.transform
    extra = float(node.style.get("stroke_width") or 0.0) if node.kind is not NodeKind.TEXT else 0.0
    if node.kind is NodeKind.TEXT:
        extra = max(extra, .35 * t.height) if not node.style.get("curve") else max(extra, t.width * .5, t.height)
    left, top, right, bottom = (side + math.ceil(extra) for side in (node_effects.margins(effects) if effects else (2, 2, 2, 2)))
    return QtCore.QRectF(min(t.x, t.x + t.width) - left, min(t.y, t.y + t.height) - top, abs(t.width) + left + right, abs(t.height) + top + bottom)


def _body_picture(document, page, node, room, scale: float, warnings, QtCore, QtGui):
    image = QtGui.QImage(max(1, math.ceil(room.width() * scale)), max(1, math.ceil(room.height() * scale)), QtGui.QImage.Format_ARGB32_Premultiplied)
    image.fill(QtCore.Qt.transparent)
    inner = QtGui.QPainter(image)
    try:
        _configure_painter(inner, QtGui)
        inner.scale(scale, scale)
        inner.translate(-room.x(), -room.y())
        _draw_body(inner, document, page, node, warnings, QtCore, QtGui)
    finally:
        inner.end()
    return image


def _effect_pictures(image, effects: dict, scale: float, rotation: float, QtGui):
    """As figuras de baixo e de cima, no tamanho de ``image``."""
    from PIL import Image
    alpha = image.convertToFormat(QtGui.QImage.Format_Alpha8)
    mask = Image.frombuffer("L", (alpha.width(), alpha.height()), bytes(alpha.constBits()), "raw", "L", alpha.bytesPerLine(), 1).copy()

    def back(picture):
        if picture is None:
            return None
        return QtGui.QImage(picture.tobytes(), picture.width, picture.height, picture.width * 4, QtGui.QImage.Format_RGBA8888).copy()
    under, over = node_effects.under_and_over(mask, effects, scale, rotation)
    return back(under), back(over)


def _draw_with_effects(painter, document, page, node, effects: dict, warnings, QtCore, QtGui) -> None:
    room = _effect_room(node, effects, QtCore)
    world = painter.worldTransform()
    device = math.sqrt(abs(world.determinant())) or 1.0
    scale = max(.05, min(device, EFFECT_SIDE / max(1.0, room.width(), room.height())))
    image = _body_picture(document, page, node, room, scale, warnings, QtCore, QtGui)
    under, over = _effect_pictures(image, effects, scale, float(node.transform.rotation or 0.0), QtGui)
    target = QtCore.QRectF(room.x(), room.y(), image.width() / scale, image.height() / scale)
    if painter.opacity() < .999:  # transparente: junta tudo antes, senão o contorno aparece por dentro do item
        inner = QtGui.QPainter(under)
        inner.drawImage(0, 0, image)
        if over is not None:
            inner.drawImage(0, 0, over)
        inner.end()
        painter.drawImage(target, under)
        return
    painter.drawImage(target, under)
    _draw_body(painter, document, page, node, [], QtCore, QtGui)  # o item continua em vetor no PDF
    if over is not None:
        painter.drawImage(target, over)


def needs_picture(style: dict) -> bool:
    """Itens que o editor mostra como figura pronta, feita aqui, porque o Qt Quick não sabe desenhar igual."""
    return bool(style.get("curve") or isinstance(style.get("gradient"), dict) or node_effects.clean(style.get("effects")))


def picture_room(node: GraphicsNode) -> tuple[float, float, float, float]:
    """Quanto a figura passa da caixa do item, para o editor pôr no lugar certo: esquerda, cima, direita, baixo."""
    from PySide6 import QtCore
    room, t = _effect_room(node, node_effects.clean(node.style.get("effects")), QtCore), node.transform
    return t.x - room.x(), t.y - room.y(), room.right() - t.x - t.width, room.bottom() - t.y - t.height


def node_picture(document: GraphicsDocument, page: GraphicsPage, node: GraphicsNode, scale: float):
    """O item sozinho com os efeitos, sem giro nem opacidade: usado na tela e nas camadas do PSD."""
    QtCore, QtGui = _qt()
    effects = node_effects.clean(node.style.get("effects"))
    room = _effect_room(node, effects, QtCore)
    warnings: list[RenderWarning] = []
    image = _body_picture(document, page, node, room, scale, warnings, QtCore, QtGui)
    if not effects:
        return image, room
    under, over = _effect_pictures(image, effects, scale, float(node.transform.rotation or 0.0), QtGui)
    inner = QtGui.QPainter(under)
    inner.drawImage(0, 0, image)
    if over is not None:
        inner.drawImage(0, 0, over)
    inner.end()
    return under, room


def _draw_text(painter, node: GraphicsNode, QtCore, QtGui, *, color_override: str | None = None) -> None:
    t = node.transform
    style = node.style
    insets = dict(style.get("text_insets") or {})
    left = max(0.0, float(insets.get("left", 0.0) or 0.0))
    top = max(0.0, float(insets.get("top", 0.0) or 0.0))
    right = max(0.0, float(insets.get("right", 0.0) or 0.0))
    bottom = max(0.0, float(insets.get("bottom", 0.0) or 0.0))
    rect = QtCore.QRectF(
        t.x + left,
        t.y + top,
        max(0.1, t.width - left - right),
        max(0.1, t.height - top - bottom),
    )
    family = str(style.get("font_family") or style.get("source_font_family") or "Segoe UI")
    base_size = max(1.0, float(style.get("font_size") or 20.0))
    unit = str(style.get("font_size_unit") or "pt").lower()
    logical_px = base_size * (96.0 / 72.0) if unit in {"pt", "point", "points"} else base_size
    font = QtGui.QFont(family)
    font.setPixelSize(max(1, round(logical_px)))
    _set_font_weight(font, style.get("font_weight"), QtGui)
    font.setItalic(bool(style.get("italic")))
    if style.get("letter_spacing") not in (None, ""):
        font.setLetterSpacing(QtGui.QFont.AbsoluteSpacing, float(style.get("letter_spacing") or 0))
    flags = _text_flags(style, QtCore)
    render_text = (" ".join(str(node.text or "").split())
                   if style.get("single_line") else str(node.text or ""))
    if style.get("single_line"):
        flags |= QtCore.Qt.TextSingleLine
    if _should_fit_text(style):
        font = _fit_font(
            font,
            render_text,
            rect,
            flags,
            QtCore,
            QtGui,
            min_px=max(3, round(float(style.get("min_font_size") or 4))),
        )
    painter.setFont(_device_font(painter, font, QtGui))
    painter.setPen(QtGui.QPen(QtGui.QColor(str(color_override or style.get("color") or "#111827"))))
    text = render_text
    if style.get("curve"):
        _draw_curved_text(painter, text, rect, style, font, QtCore, QtGui)
        return
    layout = _explicit_multiline_layout(text, rect, style, font, QtCore, QtGui)
    if layout is not None:
        painter.save()
        try:
            if not _text_may_overflow(style):
                painter.setClipRect(rect)
            for line, x, baseline in layout:
                painter.drawText(QtCore.QPointF(x, baseline), line)
        finally:
            painter.restore()
        return
    wrapped_layout = _pptx_shape_autofit_wrapped_layout(text, rect, style, font, QtCore, QtGui)
    if wrapped_layout is not None:
        for line, x, baseline in wrapped_layout:
            painter.drawText(QtCore.QPointF(x, baseline), line)
        return
    shape_layout = _pptx_shape_autofit_single_line_layout(text, rect, style, font, QtGui)
    if shape_layout is not None:
        x, baseline = shape_layout
        painter.drawText(QtCore.QPointF(x, baseline), text)
        return
    if _text_may_overflow(style):
        flags |= QtCore.Qt.TextDontClip
    painter.drawText(rect, flags, text)


def _draw_curved_text(painter, text: str, rect, style: dict, font, QtCore, QtGui) -> None:
    """Texto em arco, centrado na caixa. ``curve`` vai de -100 (sorriso) a 100 (arco-íris): 100 é meia volta."""
    bend = _clamp(float(style.get("curve") or 0.0), -100.0, 100.0)
    if abs(bend) < 1:
        bend = 1.0
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    if not lines:
        return
    sweep = math.radians(abs(bend) * 1.8)
    for _attempt in range(2):
        metrics = QtGui.QFontMetricsF(font)
        longest = max(metrics.horizontalAdvance(line) for line in lines)
        radius = longest / sweep
        # Largura e altura que o arco ocupa; se passar da caixa, a letra diminui.
        wide = 2 * (radius + metrics.ascent()) * math.sin(min(sweep, math.pi) / 2)
        share = min(1.0, rect.width() / max(1.0, wide))
        if share > .985 or _attempt:
            break
        font = QtGui.QFont(font)
        font.setPixelSize(max(3, int(font.pixelSize() * share)))
        if font.letterSpacingType() == QtGui.QFont.AbsoluteSpacing and font.letterSpacing():
            font.setLetterSpacing(QtGui.QFont.AbsoluteSpacing, font.letterSpacing() * share)
    advance = metrics.height() * 1.0
    up = bend > 0
    depth = radius * (1 - math.cos(min(sweep, math.pi) / 2))  # quanto o arco sobe no meio
    block = depth + metrics.ascent() + metrics.descent() + advance * (len(lines) - 1)
    top = rect.center().y() - block / 2
    painter.save()
    try:
        painter.setFont(_device_font(painter, font, QtGui))
        for number, line in enumerate(lines):
            # Linhas de baixo ficam num raio menor (arco) ou maior (sorriso), com o mesmo centro.
            own = max(metrics.ascent(), radius - advance * number if up else radius + advance * number)
            center = QtCore.QPointF(rect.center().x(), top + metrics.ascent() + radius if up else top + metrics.ascent() + depth - radius)
            total = metrics.horizontalAdvance(line)
            for start, cluster in _clusters_with_place(line, metrics, QtCore):
                middle = start + metrics.horizontalAdvance(cluster) / 2 - total / 2
                angle = math.degrees(middle / own)
                painter.save()
                painter.translate(center)
                painter.rotate(angle if up else -angle)
                painter.drawText(QtCore.QPointF(-metrics.horizontalAdvance(cluster) / 2, -own if up else own), cluster)
                painter.restore()
    finally:
        painter.restore()


def _clusters_with_place(line: str, metrics, QtCore):
    """Cada letra e onde ela começa na linha reta, para manter o espaço entre os pares de letras."""
    done = ""
    for cluster in _pptx_grapheme_clusters(line, QtCore):
        yield metrics.horizontalAdvance(done + cluster) - metrics.horizontalAdvance(cluster), cluster
        done += cluster


def _text_may_overflow(style: dict) -> bool:
    """Texto já medido pelo layout: a caixa só posiciona, como no editor.

    O Qt arredonda a letra para pixel inteiro; a linha fica um pouco mais larga
    que a caixa e a exportação cortava a curva dos parênteses do rodapé.
    """
    return bool(style.get("nowrap")) and style.get("fit_inside_box") is False


def _device_font(painter, font, QtGui):
    """Compensa a escala de DPI que o Qt aplica ao espaçamento absoluto.

    A cena usa pixels lógicos, mas o Qt multiplica ``AbsoluteSpacing`` por
    DPI do arquivo / DPI da tela: 3x em PNG de 300 dpi e 6x em PDF de 600 dpi.
    As métricas continuam com a fonte original; só o desenho é corrigido.
    """
    spacing = float(font.letterSpacing())
    if not spacing or font.letterSpacingType() != QtGui.QFont.AbsoluteSpacing:
        return font
    screen = QtGui.QGuiApplication.primaryScreen()
    base = round(screen.logicalDotsPerInchY()) if screen is not None else 100
    device = painter.device().logicalDpiY() if painter.device() is not None else base
    if device <= 0 or base <= 0 or device == base:
        return font
    result = QtGui.QFont(font)
    result.setLetterSpacing(QtGui.QFont.AbsoluteSpacing, spacing * base / device)
    return result


def _pptx_shape_autofit_single_line_layout(text: str, rect, style: dict, font, QtGui):
    """Return point-text coordinates for DrawingML ``spAutoFit``.

    ``spAutoFit`` grows the shape to its text; it does not shrink the
    font to the persisted xfrm rectangle.  QPainter's QRect overload
    performs its own line-box layout and can clip a source-faithful
    single line whenever Qt's font metrics are larger than Office's.
    For the measured top-anchored contract, preserve font metrics and
    paragraph alignment and place the baseline explicitly instead.
    """

    normalized = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not normalized or "\n" in normalized:
        return None
    if str(style.get("pptx_auto_fit") or "").lower() != "shape":
        return None
    if _should_fit_text(style):
        return None
    vertical = str(style.get("v_align") or style.get("vertical_align") or "center").lower()
    if vertical not in {"top", "t"}:
        return None

    metrics = QtGui.QFontMetricsF(font)
    advance = float(metrics.horizontalAdvance(normalized))
    if (
        _pptx_effective_wrap(style) == "square"
        and not bool(style.get("nowrap", False))
        and _pptx_source_layout_width(normalized, style, font, QtGui) > float(rect.width()) + 0.01
        and not _pptx_should_preserve_overflowing_latin_word(normalized, style)
    ):
        return None
    tight = metrics.tightBoundingRect(normalized)
    horizontal = str(style.get("align") or "center").lower()
    if horizontal in {"left", "l"}:
        x = float(rect.left())
    elif horizontal in {"right", "r"}:
        x = float(rect.right()) - advance
    else:
        x = float(rect.left()) + (float(rect.width()) - advance) * 0.5

    # QPointF drawText() receives a baseline. Align the measured ink
    # top with the zero-inset top anchor and deliberately do not clip
    # to the stale source rectangle: spAutoFit is shape-growth semantics.
    baseline = float(rect.top()) - float(tight.top())
    return x, baseline


def _pptx_effective_wrap(style: dict) -> str:
    """Return the explicit DrawingML wrapping contract carried by the scene.

    ``bodyPr@wrap`` defaults to ``square`` in DrawingML, but legacy scene
    objects did not preserve whether that semantic was known or merely implied
    by ``nowrap=False``. Only an explicit PPTX value opts text into this route.
    """

    if bool(style.get("nowrap", False)):
        return "none"
    value = str(style.get("pptx_wrap") or "").strip().lower()
    if value in {"square", "wrap", "wordwrap", "word_wrap"}:
        return "square"
    if value in {"none", "nowrap", "no_wrap"}:
        return "none"
    return ""


def _pptx_has_drawingml_text_semantics(style: dict) -> bool:
    """Whether this style is on a known PPTX/DrawingML text route."""

    return any(
        key in style
        for key in (
            "pptx_wrap",
            "pptx_auto_fit",
            "pptx_latin_ln_brk",
            "latin_ln_brk",
            "pptx_horz_overflow",
            "horz_overflow",
        )
    )


def _pptx_effective_latin_line_break(style: dict) -> bool | None:
    """Resolve DrawingML paragraph ``latinLnBrk`` with the Office-effective default.

    Outside a known PPTX/DrawingML route the result is ``None`` so generic scene
    text keeps its pre-existing Qt behavior. For a known PPTX shape, omission is
    Office-effective ``false`` as certified by the exact Meat Strip source.
    """

    for key in ("pptx_latin_ln_brk", "latin_ln_brk"):
        if key not in style or style.get(key) in (None, ""):
            continue
        value = style.get(key)
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in {"1", "true", "on", "yes"}:
            return True
        if text in {"0", "false", "off", "no"}:
            return False
    return False if _pptx_has_drawingml_text_semantics(style) else None


def _pptx_effective_horizontal_overflow(style: dict) -> str:
    """Resolve DrawingML ``bodyPr@horzOverflow`` for known PPTX text."""

    for key in ("pptx_horz_overflow", "horz_overflow"):
        if key not in style or style.get(key) in (None, ""):
            continue
        value = str(style.get(key)).strip().lower()
        if value:
            return value
    return "overflow" if _pptx_has_drawingml_text_semantics(style) else ""


def _pptx_source_layout_font(style: dict, font, QtGui):
    """Use the unrounded source point size for line-break decisions only.

    Rendering keeps the established #106 pixel-sized QFont so text that fits
    remains byte-for-byte on the explicit-baseline path. DrawingML line
    breaking, however, is based on the source point size and must not silently
    inherit the integer pixel rounding used by QPainter output.
    """

    unit = str(style.get("font_size_unit") or "pt").strip().lower()
    if unit not in {"pt", "point", "points"}:
        return font
    try:
        source_pt = float(style.get("font_size") or 0.0)
    except (TypeError, ValueError):
        return font
    if source_pt <= 0.0:
        return font
    result = QtGui.QFont(font)
    result.setPointSizeF(source_pt)
    return result


def _pptx_source_layout_width(text: str, style: dict, font, QtGui) -> float:
    """Ink-aware source width used for both route and prefix selection."""

    layout_font = _pptx_source_layout_font(style, font, QtGui)
    metrics = QtGui.QFontMetricsF(layout_font)
    return max(float(metrics.horizontalAdvance(text)), float(metrics.tightBoundingRect(text).width()))


def _pptx_wrapped_line_advance(style: dict, metrics) -> float:
    if style.get("line_spacing_px") not in (None, ""):
        try:
            value = float(style.get("line_spacing_px") or 0.0)
        except (TypeError, ValueError):
            value = 0.0
        if value > 0.0:
            return value
    if style.get("line_spacing_percent") not in (None, ""):
        try:
            percent = float(style.get("line_spacing_percent") or 0.0)
        except (TypeError, ValueError):
            percent = 0.0
        if percent > 0.0:
            return float(metrics.height()) * percent / 100.0
    return float(metrics.lineSpacing())


def _pptx_boundary_positions(text: str, boundary_name: str, QtCore) -> set[int]:
    """Return internal Qt/Unicode boundaries for one boundary class."""

    value = str(text or "")
    if not value:
        return set()
    boundary_type = getattr(QtCore.QTextBoundaryFinder, boundary_name, None)
    if boundary_type is None:
        boundary_type = getattr(QtCore.QTextBoundaryFinder.BoundaryType, boundary_name)
    finder = QtCore.QTextBoundaryFinder(boundary_type, value)
    finder.setPosition(0)
    positions: set[int] = set()
    while True:
        position = int(finder.toNextBoundary())
        if position < 0:
            break
        if 0 < position < len(value):
            positions.add(position)
    return positions


def _pptx_grapheme_clusters(text: str, QtCore) -> list[str]:
    """Split text on Unicode grapheme boundaries using Qt's text engine."""

    value = str(text or "")
    if not value:
        return []
    positions = sorted(_pptx_boundary_positions(value, "Grapheme", QtCore))
    boundaries = [0, *positions, len(value)]
    return [value[left:right] for left, right in zip(boundaries, boundaries[1:]) if right > left]


def _pptx_is_latin_letter(character: str) -> bool:
    if not character or not unicodedata.category(character).startswith("L"):
        return False
    return "LATIN" in unicodedata.name(character, "")


def _pptx_latin_word_spans(text: str) -> list[tuple[int, int]]:
    """Find continuous LATIN_WORD spans without knowing role or value."""

    value = str(text or "")
    spans: list[tuple[int, int]] = []
    start: int | None = None
    for index, character in enumerate(value):
        if _pptx_is_latin_letter(character):
            if start is None:
                start = index
            continue
        if start is not None:
            spans.append((start, index))
            start = None
    if start is not None:
        spans.append((start, len(value)))
    return spans


def _pptx_is_continuous_latin_word(text: str) -> bool:
    value = str(text or "")
    return bool(value) and all(_pptx_is_latin_letter(character) for character in value)


def _pptx_should_preserve_overflowing_latin_word(text: str, style: dict) -> bool:
    return (
        _pptx_effective_latin_line_break(style) is False
        and _pptx_effective_horizontal_overflow(style) == "overflow"
        and _pptx_is_continuous_latin_word(text)
    )


def _pptx_office_break_candidates(text: str, style: dict, QtCore) -> list[int]:
    """Generate generic Office-effective candidates and protect LATIN_WORD spans."""

    value = str(text or "")
    if len(value) <= 1:
        return []
    candidates = (
        _pptx_boundary_positions(value, "Line", QtCore)
        | _pptx_boundary_positions(value, "Word", QtCore)
        | _pptx_boundary_positions(value, "Grapheme", QtCore)
    )
    latin_break = _pptx_effective_latin_line_break(style)
    if latin_break is False:
        spans = _pptx_latin_word_spans(value)
        candidates = {
            position
            for position in candidates
            if not any(left < position < right for left, right in spans)
        }
    return sorted(position for position in candidates if 0 < position < len(value))


def _pptx_office_line_break_segments(
    text: str,
    available_width: float,
    style: dict,
    measure_width,
    QtCore,
) -> list[str]:
    """Build Office-effective segments by longest allowed ink-fitting prefix.

    Candidate generation is Unicode/Qt based. ``latinLnBrk=false`` removes only
    boundaries internal to continuous LATIN_WORD spans. Every iteration chooses
    the longest permitted prefix whose ink-aware source width fits. If no legal
    unit fits, the next indivisible unit is emitted intact; with
    ``horzOverflow=overflow`` that is the certified Office behavior for narrow
    LATIN_WORD tokens.
    """

    value = str(text or "")
    if not value:
        return []
    width = max(0.1, float(available_width))
    allowed = _pptx_office_break_candidates(value, style, QtCore)
    endpoints = [*allowed, len(value)]
    result: list[str] = []
    start = 0
    tolerance = 0.01
    while start < len(value):
        fitting = [
            end
            for end in endpoints
            if end > start and float(measure_width(value[start:end])) <= width + tolerance
        ]
        if fitting:
            end = max(fitting)
        else:
            end = next((position for position in endpoints if position > start), len(value))
        result.append(value[start:end])
        start = end
    return result


def _pptx_shape_autofit_wrapped_layout(text: str, rect, style: dict, font, QtCore, QtGui):
    """Lay out DrawingML ``wrap=square`` + ``spAutoFit`` using Office semantics."""

    normalized = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not normalized or "\n" in normalized:
        return None
    if str(style.get("pptx_auto_fit") or "").lower() != "shape":
        return None
    if _should_fit_text(style):
        return None
    vertical = str(style.get("v_align") or style.get("vertical_align") or "center").lower()
    if vertical not in {"top", "t"}:
        return None
    if _pptx_effective_wrap(style) != "square":
        return None

    available_width = max(0.1, float(rect.width()))
    measure_width = lambda value: _pptx_source_layout_width(value, style, font, QtGui)
    if float(measure_width(normalized)) <= available_width + 0.01:
        return None

    fragments = _pptx_office_line_break_segments(
        normalized,
        available_width,
        style,
        measure_width,
        QtCore,
    )
    if len(fragments) <= 1:
        return None

    draw_metrics = QtGui.QFontMetricsF(font)
    line_advance = _pptx_wrapped_line_advance(style, draw_metrics)
    horizontal = str(style.get("align") or "center").lower()
    first_tight = draw_metrics.tightBoundingRect(fragments[0])
    first_baseline = float(rect.top()) - float(first_tight.top())
    result: list[tuple[str, float, float]] = []
    for index, fragment in enumerate(fragments):
        advance = float(draw_metrics.horizontalAdvance(fragment))
        if horizontal in {"left", "l"}:
            x = float(rect.left())
        elif horizontal in {"right", "r"}:
            x = float(rect.right()) - advance
        else:
            x = float(rect.left()) + (float(rect.width()) - advance) * 0.5
        result.append((fragment, x, first_baseline + line_advance * index))
    return result


def _set_font_weight(font, value: object, QtGui) -> None:
    """Preserva pesos tipográficos CSS/DrawingML em vez de colapsá-los em bold.

    A SR Scene usa a escala CSS 100..900. ``QFont.setBold`` converte qualquer
    peso >=700 para Bold (700), perdendo ExtraBold/Black — justamente comuns em
    preços e títulos. Qt 6 expõe os mesmos degraus na enum ``QFont.Weight``.
    """

    try:
        requested = float(400 if value in (None, "") else value)
    except (TypeError, ValueError):
        requested = 400.0
    requested = _clamp(requested, 100.0, 900.0)
    weights = tuple(range(100, 1000, 100))
    resolved = min(weights, key=lambda candidate: (abs(candidate - requested), candidate))
    font.setWeight(QtGui.QFont.Weight(resolved))


def _explicit_multiline_layout(text: str, rect, style: dict, font, QtCore, QtGui):
    """Calcula linhas explícitas com o baseline spacing DrawingML exato.

    ``a:lnSpc/a:spcPts`` define a distância vertical entre baselines, não um
    fator genérico de fonte. O QPainter ``drawText(QRectF, ...)`` não expõe esse
    controle. Para textos que já possuem quebras explícitas e cabem horizontalmente
    na caixa, desenhamos cada linha no baseline calculado. Se uma linha precisar
    de word-wrap, retornamos ``None`` e mantemos a rota nativa do Qt para não
    inventar quebras diferentes do Office.
    """

    normalized = str(text or "").replace("\r\n", "\n").replace("\r", "\n")
    if "\n" not in normalized:
        return None
    lines = normalized.split("\n")
    while len(lines) > 1 and lines[-1] == "":
        lines.pop()
    if len(lines) <= 1:
        return None

    metrics = QtGui.QFontMetricsF(font)
    line_advance = 0.0
    if style.get("line_spacing_px") not in (None, ""):
        try:
            line_advance = float(style.get("line_spacing_px") or 0.0)
        except (TypeError, ValueError):
            line_advance = 0.0
    elif style.get("line_spacing_percent") not in (None, ""):
        try:
            percent = float(style.get("line_spacing_percent") or 0.0)
        except (TypeError, ValueError):
            percent = 0.0
        if percent > 0:
            line_advance = metrics.height() * percent / 100.0
    if line_advance <= 0.0:
        return None

    widths = [float(metrics.horizontalAdvance(line)) for line in lines]
    if not bool(style.get("nowrap")) and any(width > rect.width() + 0.75 for width in widths):
        return None

    ascent = float(metrics.ascent())
    descent = float(metrics.descent())
    block_height = ascent + descent + line_advance * (len(lines) - 1)
    vertical = str(style.get("v_align") or style.get("vertical_align") or "center").lower()
    if vertical in {"top", "t"}:
        block_top = rect.top()
    elif vertical in {"bottom", "b"}:
        block_top = rect.bottom() - block_height
    else:
        block_top = rect.top() + (rect.height() - block_height) * 0.5
    first_baseline = block_top + ascent

    horizontal = str(style.get("align") or "center").lower()
    result: list[tuple[str, float, float]] = []
    for index, (line, width) in enumerate(zip(lines, widths)):
        if horizontal in {"left", "l"}:
            x = rect.left()
        elif horizontal in {"right", "r"}:
            x = rect.right() - width
        else:
            x = rect.left() + (rect.width() - width) * 0.5
        result.append((line, float(x), float(first_baseline + index * line_advance)))
    return result


def _draw_outer_shadow(painter, node: GraphicsNode, QtCore, QtGui) -> None:
    shadow = node.style.get("shadow")
    if not isinstance(shadow, dict) or str(shadow.get("type") or "").lower() != "outer":
        return
    if node.kind not in {NodeKind.TEXT, NodeKind.RECT, NodeKind.ELLIPSE, NodeKind.PATH}:
        return

    color = QtGui.QColor(str(shadow.get("color") or ""))
    if not color.isValid():
        return
    alpha = _clamp(float(shadow.get("alpha", 1.0) or 0.0), 0.0, 1.0)
    if alpha <= 0.0:
        return
    distance = max(0.0, float(shadow.get("distance", 0.0) or 0.0))
    blur = max(0.0, float(shadow.get("blur", 0.0) or 0.0))
    direction = float(shadow.get("direction", 0.0) or 0.0)
    rot_with_shape = bool(shadow.get("rot_with_shape", False))

    # O transform do node já está ativo no painter. DrawingML rotWithShape=0
    # mantém a direção da sombra no espaço da página, então compensamos a
    # rotação local antes de converter distância em deslocamento.
    if not rot_with_shape:
        direction -= float(node.transform.rotation or 0.0)
    radians = math.radians(direction)
    dx = math.cos(radians) * distance
    dy = math.sin(radians) * distance
    if not rot_with_shape:
        if abs(float(node.transform.scale_x or 1.0)) > 1e-9:
            dx /= float(node.transform.scale_x or 1.0)
        if abs(float(node.transform.scale_y or 1.0)) > 1e-9:
            dy /= float(node.transform.scale_y or 1.0)

    base_opacity = float(painter.opacity())
    for ox, oy, weight in _shadow_samples(blur):
        painter.save()
        try:
            painter.setOpacity(_clamp(base_opacity * alpha * weight, 0.0, 1.0))
            painter.translate(dx + ox, dy + oy)
            _draw_shadow_silhouette(painter, node, color, QtCore, QtGui)
        finally:
            painter.restore()


def _shadow_samples(blur: float) -> list[tuple[float, float, float]]:
    """Aproxima blur DrawingML com amostragem determinística do silhouette.

    QPainter puro não expõe blur de primitivas. Para manter a mesma rota PNG/PDF
    e evitar rasterizar o node inteiro, distribuímos 17 cópias leves em dois
    anéis. Blur zero continua sendo uma única cópia exata.
    """

    if blur <= 0.25:
        return [(0.0, 0.0, 1.0)]
    radius = min(24.0, max(0.75, blur * 0.70))
    samples: list[tuple[float, float, float]] = [(0.0, 0.0, 0.25)]
    for ring_radius, ring_weight in ((radius * 0.48, 0.075), (radius, 0.01875)):
        for index in range(8):
            angle = math.tau * index / 8.0
            samples.append((math.cos(angle) * ring_radius, math.sin(angle) * ring_radius, ring_weight))
    return samples


def _draw_shadow_silhouette(painter, node: GraphicsNode, color, QtCore, QtGui) -> None:
    if node.kind is NodeKind.TEXT:
        _draw_text(painter, node, QtCore, QtGui, color_override=color.name())
        return

    rect = QtCore.QRectF(node.transform.x, node.transform.y, node.transform.width, node.transform.height)
    painter.setPen(QtGui.QPen(QtCore.Qt.NoPen))
    painter.setBrush(QtGui.QBrush(color))
    if node.kind is NodeKind.ELLIPSE:
        painter.drawEllipse(rect)
        return
    if node.kind is NodeKind.PATH:
        custom = _custom_path(node.metadata.get("custom_path"), rect, QtGui)
        if custom is not None:
            painter.drawPath(custom)
        return
    if node.kind is NodeKind.RECT:
        custom = _custom_path(node.metadata.get("custom_path"), rect, QtGui)
        if custom is not None:
            painter.drawPath(custom)
            return
        radius = float(node.style.get("radius") or 0.0)
        if not radius and node.style.get("radius_ratio") not in (None, ""):
            radius = min(rect.width(), rect.height()) * max(0.0, float(node.style.get("radius_ratio") or 0.0))
        painter.drawRoundedRect(rect, radius, radius) if radius > 0 else painter.drawRect(rect)


def _should_fit_text(style: dict) -> bool:
    """Decide se o renderer pode reduzir o tamanho da fonte.

    ``nowrap`` desativa somente a quebra automática e nunca deve, sozinho,
    mudar a tipografia nem apagar quebras explícitas de parágrafo. Esse
    acoplamento fazia tokens como R$, 25, ,77 e KG receberem tamanhos diferentes
    no render de produção. ``overflow_only`` é reservado aos PriceBlocks: mantém
    o tamanho original e só permite redução caso o conteúdo realmente não caiba
    na caixa de origem.
    """

    if bool(style.get("fit_inside_box")):
        return True
    return str(style.get("semantic_fit_policy") or "").lower() == "overflow_only"


def _fit_font(font, text: str, rect, flags, QtCore, QtGui, *, min_px: int) -> object:
    if not text or rect.width() <= 0 or rect.height() <= 0:
        return font
    hi = max(min_px, font.pixelSize())
    lo = min(min_px, hi)
    best = lo
    for _ in range(16):
        mid = (lo + hi) / 2.0
        trial = QtGui.QFont(font)
        trial.setPixelSize(max(1, round(mid)))
        metrics = QtGui.QFontMetricsF(trial)
        measured = metrics.boundingRect(QtCore.QRectF(0, 0, rect.width(), rect.height()), flags, text)
        if measured.width() <= rect.width() + 0.75 and measured.height() <= rect.height() + 0.75:
            best = mid
            lo = mid
        else:
            hi = mid
    result = QtGui.QFont(font)
    result.setPixelSize(max(1, round(best)))
    return result


def _text_flags(style: dict, QtCore) -> object:
    """Espelha o contrato QML Text.NoWrap/WordWrap no QPainter.

    DrawingML ``wrap=\"none\"`` significa *sem quebra automática*, não
    *forçar uma única linha*. Portanto não usamos ``Qt.TextSingleLine``: esse
    flag ignora caracteres de nova linha, enquanto o QML ``Text.NoWrap`` mantém
    quebras explícitas. Sem ``TextWordWrap`` o QPainter também preserva ``\n`` e
    deixa linhas longas excederem a largura, sendo recortadas pela caixa.
    """

    horizontal = str(style.get("align") or "center").lower()
    vertical = str(style.get("v_align") or style.get("vertical_align") or "center").lower()
    flags = QtCore.Qt.AlignLeft if horizontal in {"left", "l"} else QtCore.Qt.AlignRight if horizontal in {"right", "r"} else QtCore.Qt.AlignHCenter
    flags |= QtCore.Qt.AlignTop if vertical in {"top", "t"} else QtCore.Qt.AlignBottom if vertical in {"bottom", "b"} else QtCore.Qt.AlignVCenter
    if not bool(style.get("nowrap")):
        flags |= QtCore.Qt.TextWordWrap
    return flags


def _draw_image(painter, document: GraphicsDocument, page: GraphicsPage, node: GraphicsNode, warnings: list[RenderWarning], QtCore, QtGui) -> None:
    source = _image_source(document, node)
    if not source:
        warnings.append(RenderWarning("IMAGE_SOURCE_EMPTY", "Imagem sem origem local.", page.id, node.id))
        return
    local = _local_path(source, QtCore)
    if not local or not Path(local).is_file():
        warnings.append(RenderWarning("IMAGE_NOT_LOCAL", f"Imagem indisponível para exportação: {source}", page.id, node.id))
        return
    image = QtGui.QImage(str(local))
    if image.isNull():
        warnings.append(RenderWarning("IMAGE_DECODE_FAILED", f"Qt não conseguiu abrir a imagem: {local}", page.id, node.id))
        return
    crop = dict(node.style.get("crop") or {})
    if crop:
        image = _crop_image(image, crop, QtCore)
    if bool(node.style.get("flip_x")) or bool(node.style.get("flip_y")):
        image = _flipped(image, bool(node.style.get("flip_x")), bool(node.style.get("flip_y")), QtCore)
    target = QtCore.QRectF(node.transform.x, node.transform.y, node.transform.width, node.transform.height)
    clip_path = _custom_path(node.metadata.get("clip_path"), target, QtGui)
    fill_rect = node.style.get("fill_rect")
    drawingml_stretch = has_drawingml_fill_rect(fill_rect)
    needs_clip = drawingml_stretch or clip_path is not None
    if needs_clip:
        painter.save()
        if drawingml_stretch:
            # fillRect pode ter offsets negativos e estender a fotografia para
            # fora da forma. O Office sempre recorta o preenchimento na forma.
            painter.setClipRect(target)
        if clip_path is not None:
            operation = QtCore.Qt.ClipOperation.IntersectClip if drawingml_stretch else QtCore.Qt.ClipOperation.ReplaceClip
            painter.setClipPath(clip_path, operation)
    try:
        if drawingml_stretch:
            destination = drawingml_fill_destination(target.width(), target.height(), fill_rect)
            dest = QtCore.QRectF(
                target.x() + destination.x,
                target.y() + destination.y,
                destination.width,
                destination.height,
            )
            painter.drawImage(dest, image)
            return

        fit = str(node.style.get("fit") or "contain").lower()
        focus_x = min(1.0, max(0.0, float(node.style.get("focus_x", 0.5) or 0.5)))
        focus_y = min(1.0, max(0.0, float(node.style.get("focus_y", 0.5) or 0.5)))
        zoom = max(0.05, float(node.style.get("zoom", 1.0) or 1.0))
        if fit == "fill":
            painter.drawImage(target, image)
            return
        iw, ih = float(image.width()), float(image.height())
        tw, th = max(0.1, target.width()), max(0.1, target.height())
        if node.metadata.get("manual_item_slot_child") and fit == "contain" and zoom > 1.0001:
            # Smooth product-only zoom: start from 'contain', not the abrupt
            # legacy jump to 'cover'. Clip to the product rectangle so price
            # badges and neighboring Smart Slots cannot be covered.
            factor = min(tw / iw, th / ih) * zoom
            dw, dh = iw * factor, ih * factor
            painter.save()
            try:
                painter.setClipRect(target)
                painter.drawImage(QtCore.QRectF(
                    target.x() + (tw - dw) * focus_x,
                    target.y() + (th - dh) * focus_y, dw, dh), image)
            finally:
                painter.restore()
            return
        if fit == "cover" or zoom > 1.0001:
            scale = max(tw / iw, th / ih) * zoom
            source_w = min(iw, tw / scale)
            source_h = min(ih, th / scale)
            source_x = (iw - source_w) * focus_x
            source_y = (ih - source_h) * focus_y
            source_rect = QtCore.QRectF(source_x, source_y, source_w, source_h)
            painter.drawImage(target, image, source_rect)
            return
        scale = min(tw / iw, th / ih)
        dw, dh = iw * scale, ih * scale
        dest = QtCore.QRectF(target.x() + (tw - dw) * focus_x, target.y() + (th - dh) * focus_y, dw, dh)
        painter.drawImage(dest, image)
    finally:
        if needs_clip:
            painter.restore()


def _crop_image(image, crop: dict, QtCore):
    x, y, width, height = crop_pixel_box(image.width(), image.height(), crop)
    if x == 0 and y == 0 and width == image.width() and height == image.height():
        return image
    return image.copy(QtCore.QRect(x, y, width, height))


def _draw_rect(painter, node: GraphicsNode, QtCore, QtGui) -> None:
    style = node.style
    rect = QtCore.QRectF(node.transform.x, node.transform.y, node.transform.width, node.transform.height)
    painter.setPen(_pen(style, QtCore, QtGui))
    painter.setBrush(_brush(style, QtCore, QtGui, rect=rect))
    custom = _custom_path(node.metadata.get("custom_path"), rect, QtGui)
    if custom is not None:
        painter.drawPath(custom)
        return
    radius = float(style.get("radius") or 0.0)
    if not radius and style.get("radius_ratio") not in (None, ""):
        radius = min(rect.width(), rect.height()) * max(0.0, float(style.get("radius_ratio") or 0.0))
    painter.drawRoundedRect(rect, radius, radius) if radius > 0 else painter.drawRect(rect)


def _draw_ellipse(painter, node: GraphicsNode, QtCore, QtGui) -> None:
    rect = QtCore.QRectF(node.transform.x, node.transform.y, node.transform.width, node.transform.height)
    painter.setPen(_pen(node.style, QtCore, QtGui))
    painter.setBrush(_brush(node.style, QtCore, QtGui, rect=rect))
    painter.drawEllipse(rect)


def _draw_line(painter, node: GraphicsNode, QtCore, QtGui) -> None:
    painter.setPen(_pen(node.style, QtCore, QtGui, default="#111827"))
    t = node.transform
    painter.drawLine(QtCore.QPointF(t.x, t.y), QtCore.QPointF(t.x + t.width, t.y + t.height))


def _draw_path(painter, page: GraphicsPage, node: GraphicsNode, warnings: list[RenderWarning], QtCore, QtGui) -> None:
    rect = QtCore.QRectF(node.transform.x, node.transform.y, node.transform.width, node.transform.height)
    custom = _custom_path(node.metadata.get("custom_path"), rect, QtGui)
    if custom is not None:
        painter.setPen(_pen(node.style, QtCore, QtGui))
        painter.setBrush(_brush(node.style, QtCore, QtGui, rect=rect))
        painter.drawPath(custom)
        return
    path_text = str(node.metadata.get("svg_path") or "").strip()
    if not path_text:
        warnings.append(RenderWarning("PATH_UNSUPPORTED", "Path sem geometria vetorial; elemento ignorado.", page.id, node.id))
        return
    warnings.append(RenderWarning("PATH_DEFERRED", "Path SVG preservado no SR Scene; parser SVG dedicado ainda não aplicado neste render.", page.id, node.id))


def _custom_path(spec: object, target, QtGui):
    if not isinstance(spec, dict):
        return None
    paths = list(spec.get("paths") or [])
    if not paths:
        return None
    result = QtGui.QPainterPath()
    for item in paths:
        if not isinstance(item, dict):
            continue
        width = max(1e-9, float(item.get("width") or spec.get("width") or 0.0))
        height = max(1e-9, float(item.get("height") or spec.get("height") or 0.0))
        sx = target.width() / width
        sy = target.height() / height

        def point(raw):
            return QtCorePoint(target.x() + float(raw[0]) * sx, target.y() + float(raw[1]) * sy, QtGui)

        for command in item.get("commands") or []:
            if not isinstance(command, dict):
                continue
            op = str(command.get("op") or "")
            points = list(command.get("points") or [])
            if op == "M" and points:
                p = point(points[0]); result.moveTo(p)
            elif op == "L" and points:
                p = point(points[0]); result.lineTo(p)
            elif op == "C" and len(points) >= 3:
                a, b, c = point(points[0]), point(points[1]), point(points[2]); result.cubicTo(a, b, c)
            elif op == "Q" and len(points) >= 2:
                a, b = point(points[0]), point(points[1]); result.quadTo(a, b)
            elif op == "Z":
                result.closeSubpath()
    return result if not result.isEmpty() else None


def QtCorePoint(x: float, y: float, QtGui):
    from PySide6.QtCore import QPointF
    return QPointF(x, y)


def _pen(style: dict, QtCore, QtGui, *, default: str = "transparent"):
    color = str(style.get("stroke") or style.get("outline") or default)
    width = max(0.0, float(style.get("stroke_width") or style.get("line_width") or 0.0))
    if color.lower() in {"", "none", "transparent"} or width <= 0:
        return QtGui.QPen(QtCore.Qt.NoPen)
    pen = QtGui.QPen(QtGui.QColor(color)); pen.setWidthF(width); pen.setJoinStyle(QtCore.Qt.RoundJoin); pen.setCapStyle(QtCore.Qt.RoundCap); return pen


def _brush(style: dict, QtCore, QtGui, *, rect=None):
    gradient = style.get("gradient")
    if rect is not None and isinstance(gradient, dict):
        brush = _linear_gradient_brush(gradient, rect, QtCore, QtGui)
        if brush is not None:
            return brush
    color = str(style.get("fill") or "transparent")
    if color.lower() in {"", "none", "transparent"}:
        return QtGui.QBrush(QtCore.Qt.NoBrush)
    return QtGui.QBrush(QtGui.QColor(color))


def _linear_gradient_brush(spec: dict, rect, QtCore, QtGui):
    if str(spec.get("type") or "").lower() != "linear":
        return None
    raw_stops = spec.get("stops")
    if not isinstance(raw_stops, list) or len(raw_stops) < 2:
        return None
    stops: list[tuple[float, object]] = []
    for item in raw_stops:
        if not isinstance(item, dict):
            continue
        color = QtGui.QColor(str(item.get("color") or ""))
        if not color.isValid():
            continue
        try:
            alpha = _clamp(float(item.get("alpha", 1.0)), 0.0, 1.0)
            position = _clamp(float(item.get("position", 0.0)), 0.0, 1.0)
        except (TypeError, ValueError):
            continue
        color.setAlphaF(alpha)
        stops.append((position, color))
    if len(stops) < 2:
        return None
    stops.sort(key=lambda item: item[0])

    angle = math.radians(float(spec.get("angle", 0.0) or 0.0))
    dx = math.cos(angle)
    dy = math.sin(angle)
    center = rect.center()
    half_span = abs(dx) * rect.width() * 0.5 + abs(dy) * rect.height() * 0.5
    half_span = max(0.5, half_span)
    start = QtCore.QPointF(center.x() - dx * half_span, center.y() - dy * half_span)
    end = QtCore.QPointF(center.x() + dx * half_span, center.y() + dy * half_span)
    gradient = QtGui.QLinearGradient(start, end)
    for position, color in stops:
        gradient.setColorAt(position, color)
    return QtGui.QBrush(gradient)


def _clamp(value: float, minimum: float, maximum: float) -> float:
    return max(minimum, min(maximum, value))


def _image_source(document: GraphicsDocument, node: GraphicsNode) -> str:
    if node.asset_id and node.asset_id in document.assets:
        source = str(document.assets[node.asset_id].source or "")
        if source:
            return source
    return str(node.metadata.get("bound_image_source") or node.metadata.get("source_url") or "")


def _source_is_local(source: str) -> bool:
    text = str(source or "")
    return text.startswith("file:") or Path(text).is_absolute()


def _local_path(source: str, QtCore) -> str:
    text = str(source or "").strip()
    if not text:
        return ""
    if text.startswith("file:"):
        return str(QtCore.QUrl(text).toLocalFile())
    return text if Path(text).is_absolute() else ""


def _effective_opacity(page: GraphicsPage, node: GraphicsNode) -> float:
    opacity = _clamp(float(node.opacity), 0.0, 1.0)
    parent_id = node.parent_id
    seen: set[str] = set()
    while parent_id and parent_id not in seen:
        seen.add(parent_id)
        parent = page.node(parent_id)
        if parent is None:
            break
        opacity *= _clamp(float(parent.opacity), 0.0, 1.0)
        if opacity <= 0.0:
            return 0.0
        parent_id = parent.parent_id
    return _clamp(opacity, 0.0, 1.0)


def _has_hidden_ancestor(page: GraphicsPage, node: GraphicsNode) -> bool:
    parent_id = node.parent_id
    seen: set[str] = set()
    while parent_id and parent_id not in seen:
        seen.add(parent_id)
        parent = page.node(parent_id)
        if parent is None:
            return False
        if not parent.visible:
            return True
        parent_id = parent.parent_id
    return False


def _raster_scale(page: GraphicsPage, *, dpi: int, target_width: int | None) -> float:
    if target_width:
        return max(0.01, int(target_width) / max(page.width, 1e-6))
    if page.unit is CoordinateUnit.MILLIMETER:
        return max(0.01, int(dpi) / 25.4)
    if page.unit is CoordinateUnit.POINT:
        return max(0.01, int(dpi) / 72.0)
    return max(0.01, int(dpi) / 96.0)


def _qt_page_size(page: GraphicsPage, QtCore, QtGui):
    width_mm, height_mm = _page_size_mm(page)
    return QtGui.QPageSize(QtCore.QSizeF(width_mm, height_mm), QtGui.QPageSize.Millimeter, page.name)


def _page_size_mm(page: GraphicsPage) -> tuple[float, float]:
    if page.unit is CoordinateUnit.MILLIMETER:
        return page.width, page.height
    if page.unit is CoordinateUnit.POINT:
        return page.width * 25.4 / 72.0, page.height * 25.4 / 72.0
    return page.width * 25.4 / 96.0, page.height * 25.4 / 96.0


def _flipped(image, horizontal: bool, vertical: bool, QtCore):
    """Espelha a imagem. ``mirrored`` sai das versões novas do Qt; ``flipped`` (Qt 6.9+) é o substituto."""
    if hasattr(image, "flipped"):
        Qt = QtCore.Qt
        orientation = Qt.Orientation(0)
        if horizontal:
            orientation |= Qt.Orientation.Horizontal
        if vertical:
            orientation |= Qt.Orientation.Vertical
        return image.flipped(orientation)
    return image.mirrored(horizontal, vertical)
