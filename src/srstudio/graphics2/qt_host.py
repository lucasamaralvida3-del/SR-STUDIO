from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json
import os

from srstudio.diagnostics.error_log import note_error
import sys

from .command_router import GraphicsCommandRouter
from .fonts import register_qt_document_fonts
from .host_common import (  # noqa: F401 - outros módulos importam daqui
    AUTOSAVE_DELAY_MS,
    GRAPHICS_API_CHOICES,
    GraphicsLaunchContext,
    HostParts,
    _Canceled,
    _autosave_root,
    _document_digest,
    _normalize_graphics_api,
    _note_flyer,
    _qml_file_path,
    _remember_flyer,
    _require_reference_prices,
    _snapshot_document,
    _startup_status,
    build_editor_diagnostics,
    import_into_open_editor,
    prepare_qml_payload,
)
from .cutout_queue import NEW_PHOTOS_KEY
from .host_bridge import bridge_core
from .host_edit import edit_slots
from .host_export import export_slots
from .host_files import file_slots
from .host_photos import photo_slots
from .host_tv import tv_slots
from .model import GraphicsDocument
from .operations import GraphicsSession
from .photo_host import PROVIDER as PHOTO_PROVIDER, create_photo_bridge, create_photo_provider
from .project_session import RESCUED, STARTED_OVER, project_package
from .quality import inspect_production_gate
from .qt_image_provider import (
    PREVIEW_PROVIDER_NAME,
    create_live_scene_image_provider,
    create_panel_image_provider,
)


@dataclass(slots=True, frozen=True)
class GraphicsApiProbe:
    requested: str
    resolved: str


def qt_quick_available() -> bool:
    try:
        import PySide6  # noqa: F401
    except Exception:
        return False
    return True


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(
        prog="sr-graphics-engine-2",
        description="SR Graphics Engine 2 — editor Qt Quick/GPU e host direto de projetos reais.",
    )
    parser.add_argument(
        "source",
        nargs="?",
        type=Path,
        help="PPTX/XLSX suportado pelo importador ou pacote .srscene/.zip. Sem arquivo abre projeto vazio.",
    )
    parser.add_argument(
        "--graphics-api",
        choices=GRAPHICS_API_CHOICES,
        default="auto",
        help="Backend do Qt Quick. 'auto' deixa o Qt escolher conforme a plataforma/GPU.",
    )
    parser.add_argument("--project-name", default="", help="Nome opcional para o projeto importado.")
    parser.add_argument(
        "--probe-graphics-api",
        action="store_true",
        help="Inicializa uma janela mínima, informa o backend Qt Quick realmente resolvido e encerra.",
    )
    return parser


def load_launch_context(source: str | Path | None, *, project_name: str = "") -> GraphicsLaunchContext:
    if source is None:
        document = GraphicsDocument(name=project_name or "Novo Projeto SR — Graphics Engine 2")
        return GraphicsLaunchContext(document=document, gate=inspect_production_gate(document))

    path = Path(source).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")

    if path.suffix.lower() in {".srscene", ".zip"}:
        from .package import load_package

        cache_dir = _runtime_cache_dir(path)
        document = load_package(path, extract_assets_to=cache_dir / "assets")
        if project_name:
            document.name = project_name
        gate = inspect_production_gate(document, require_visual_fidelity=False)
        return GraphicsLaunchContext(document=document, source=path, cache_dir=cache_dir, gate=gate)

    from .import_bridge import GraphicsImportService

    imported = GraphicsImportService().import_file(path, project_name=project_name or path.stem)
    gate = inspect_production_gate(imported.document, require_visual_fidelity=False)
    return GraphicsLaunchContext(
        document=imported.document,
        source=path,
        cache_dir=None,
        gate=gate,
        import_audit=imported.audit.to_dict(),
    )


def _attach_context_qml_tool(
    engine,
    root_window,
    qml_path: Path,
    *,
    QQmlComponent,
    QQuickItem,
    QQuickWindow,
    QUrl,
):
    component = QQmlComponent(engine, QUrl.fromLocalFile(str(qml_path.resolve())))
    if component.isError():
        details = "; ".join(error.toString() for error in component.errors())
        raise RuntimeError(f"Falha ao carregar {qml_path.name}: {details}")
    tool = component.create(engine.rootContext())
    if tool is None:
        details = "; ".join(error.toString() for error in component.errors())
        raise RuntimeError(f"Falha ao criar {qml_path.name}: {details or 'erro QML desconhecido'}")
    parent_item = root_window.contentItem() if isinstance(root_window, QQuickWindow) else None
    if parent_item is not None and isinstance(tool, QQuickItem):
        tool.setParentItem(parent_item)
    tool.setParent(root_window)
    return component, tool


QUIET = ("QML Shortcut", "does not support customization", "Binding loop")  # recados do Qt para quem programa: a tela funciona


def _note_screen(found, problems: list[str]) -> None:
    """Uma falha na tela não fecha o Estúdio nem avisa ninguém: o botão só não faz nada. Aqui ela vai para o registro, uma vez."""
    for item in found:
        text = item.toString()
        if text not in problems and len(problems) < 50 and not any(quiet in text for quiet in QUIET):
            problems.append(text)
            note_error(f"tela do Estúdio {len(problems)}", RuntimeError(text))


def choose_control_style() -> None:
    """No escuro, botões e listas são desenhados com as cores do Estúdio. O desenho próprio do Windows ignora essas
    cores e deixava caixas brancas com letra branca. O Qt só aceita a escolha antes de abrir a janela."""
    from srstudio.app.ui_theme import normalized_theme
    from srstudio.settings.store import SettingsStore

    if normalized_theme(SettingsStore().load().theme) == "dark":
        os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Fusion")


def launch_qt_quick_editor(
    document: GraphicsDocument | None = None,
    *,
    graphics_api: str = "auto",
    launch_context: GraphicsLaunchContext | None = None,
) -> int:
    try:
        from PySide6.QtCore import QObject, QUrl
        from PySide6.QtGui import QGuiApplication, QWindow
        from PySide6.QtQml import QQmlApplicationEngine
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
    except Exception as exc:
        raise RuntimeError("SR Graphics Engine 2 requer a dependência opcional 'graphics2' (PySide6).") from exc

    requested_api = _normalize_graphics_api(graphics_api)
    choose_control_style()
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)
    app.setApplicationName("SR Graphics Engine 2")
    _set_graphics_api(requested_api, QQuickWindow, QSGRendererInterface)

    context = launch_context or GraphicsLaunchContext(document=document or GraphicsDocument())
    if document is not None and launch_context is not None and document is not launch_context.document:
        context = GraphicsLaunchContext(document=document, source=launch_context.source, cache_dir=launch_context.cache_dir)
    session = GraphicsSession(context.document)
    router = GraphicsCommandRouter(session)
    from .price_guard import watch_prices
    watch_prices(router)
    gate = context.gate or inspect_production_gate(session.document, require_visual_fidelity=False)
    from .product_image_library import apply_stored_product_links
    from .legacy_image_bank_bridge import hydrate_legacy_bank
    apply_stored_product_links(session.document)
    hydrate_legacy_bank(session.document)
    from .offer_photos import bring
    if bring(session):  # a foto escolhida na Biblioteca depois da montagem: entra ao abrir, e não é um passo do Ctrl+Z
        session.history.clear()
    from .date_label import show_labels
    show_labels(session.document)  # "Válidas somente dia" nos encartes montados antes
    from .legacy_image_bank_bridge import ProductPhotoSync
    from .scene_update import SceneUpdates
    from .tv_player import Player

    photo_sync = ProductPhotoSync()
    scene_updates = SceneUpdates()
    preview_provider = create_live_scene_image_provider()

    # A ponte com a tela em camadas: cada arquivo acrescenta os comandos de um assunto.
    host = HostParts(session, router, context, gate, requested_api, preview_provider, photo_sync, scene_updates, home=project_package(context.source))
    layer = QObject
    for add in (bridge_core, file_slots, photo_slots, export_slots, tv_slots, edit_slots):
        layer = add(layer, host)
    SceneBridge = layer

    font_report = register_qt_document_fonts(session.document)
    engine = QQmlApplicationEngine()
    problems: list[str] = []  # sem isto, uma falha da tela não deixava pista nenhuma no registro
    engine.warnings.connect(lambda found: _note_screen(found, problems))
    engine.addImageProvider(PREVIEW_PROVIDER_NAME, preview_provider)
    bridge = SceneBridge()
    player = Player(on_frame=bridge.tvFrame.emit, on_thumb=lambda style, _shots: bridge.tvThumb.emit(style),
                    on_ready=lambda info: bridge.tvReady.emit(json.dumps(info, ensure_ascii=False)), on_problem=bridge.tvProblem.emit)
    engine.addImageProvider("tvpanel", create_panel_image_provider(player))
    host.player = player
    app.aboutToQuit.connect(player.stop)
    engine.rootContext().setContextProperty("sceneBridge", bridge)

    def photo_source(node_id: str) -> dict[str, str]:
        from .image_autofit import fitted_product_source
        from .image_replace import normalize_local_image_source
        from .direct_edit import original_photo
        from .model import NodeKind
        node = session.page.node(node_id)
        if node is None or node.kind is not NodeKind.IMAGE:
            raise ValueError("Selecione uma foto.")
        if session.effective_locked(node.id):
            raise ValueError("A foto está bloqueada. Desbloqueie em Camadas para editar.")
        source = str(normalize_local_image_source(str(fitted_product_source(session.document, node))))
        return {"path": source, "original": original_photo(node, source)}

    def photo_apply(node_id: str, path: str, original: str, bank: bool) -> str:
        result = router.dispatch({"name": "apply_photo_edit", "node_id": node_id, "source": path, "original": original})
        if not result.ok:
            raise ValueError(result.message or "Não consegui pôr a foto no encarte.")
        bridge._schedule_autosave()
        bridge._publish_scene()
        slot = next((item for item in session.page.slots.values() if item.node_by_role.get("image") == node_id), None) if bank else None
        product = dict(slot.metadata.get("product_snapshot") or {}) if slot is not None else {}
        name = str(product.get("name") or product.get("original_name") or product.get("display_name") or "")
        if name:
            from .studio_gallery import choose_photo
            choose_photo(name, path, product_id=str(product.get("id") or ""))
            return "Foto editada no encarte e guardada para as próximas vezes."
        return "Foto editada no encarte. Ctrl+Z volta à anterior."

    photo_bridge = create_photo_bridge(source_of=photo_source, apply=photo_apply, parent=bridge)
    engine.addImageProvider(PHOTO_PROVIDER, create_photo_provider(photo_bridge))
    engine.rootContext().setContextProperty("photoBridge", photo_bridge)
    qml_dir = Path(__file__).with_name("qml")
    qml = qml_dir / "GraphicsEditor.qml"
    if app.platformName() != "offscreen":  # as conferências sem tela medem a janela no tamanho do projeto
        # Já nasce na tela inteira, sem aparecer pequena e crescer (Beta 1.20).
        engine.setInitialProperties({"visibility": QWindow.Visibility.Maximized})
    engine.load(QUrl.fromLocalFile(str(qml.resolve())))
    roots = engine.rootObjects()
    if not roots:
        raise RuntimeError("Falha ao carregar a interface Qt Quick do SR Graphics Engine 2. " + " | ".join(problems[:5]))

    root_window = roots[0]
    # All editing controls now live in GraphicsEditor.qml. Attaching these
    # legacy QQuickItems to the window's contentItem previously painted over
    # the studio header, canvas and right properties at z=897000..900000.
    # Do not re-create ProjectActions, QualityInspector or ImageInspector.
    # PageInspector (the obsolete "Ordem das páginas" float) is intentionally
    # not installed either. The host still computes quality data for diagnostics.
    _context_tools = (preview_provider,)

    app.aboutToQuit.connect(bridge.flushAutosave)
    app.processEvents()
    resolved_value = _resolved_api_from_window(root_window, QQuickWindow)
    resolved_api = _graphics_api_name(resolved_value, QSGRendererInterface)
    details = [f"GPU: {resolved_api}"]
    if context.source:
        details.insert(0, context.source.name)
    live_gate = inspect_production_gate(session.document, require_visual_fidelity=False)
    details.append(f"gate {live_gate.score}/100")
    if font_report.families:
        details.append("fontes: " + ", ".join(font_report.families))
    elif font_report.warnings:
        details.append(font_report.warnings[0])
    if bridge._recovery_point is not None:
        details.append("recovery disponível")
    bridge.set_status(" · ".join(details))
    rescued = session.document.metadata.pop(RESCUED, "")
    if rescued:
        bridge.set_status("O arquivo deste encarte estava estragado. " + ("Voltei a última gravação boa: confira antes de exportar." if rescued == "copia" else "Não achei cópia dele neste computador, e um encarte novo começou."))
    elif session.document.metadata.pop(STARTED_OVER, False):
        bridge.set_status("A lista de produtos é de outra promoção: começamos um encarte novo. O anterior está em Projeto, Voltar ao encarte anterior.")
    fresh = session.document.metadata.pop(NEW_PHOTOS_KEY, False)
    if fresh or (context.source is not None and context.source.suffix.lower() in {".xlsx", ".xlsm", ".pptx"}):
        bridge._cut_catalog()
    return int(app.exec())


def probe_graphics_api(graphics_api: str = "auto") -> GraphicsApiProbe:
    try:
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQuick import QQuickWindow, QSGRendererInterface
    except Exception as exc:
        raise RuntimeError("Diagnóstico GPU requer a dependência opcional 'graphics2' (PySide6).") from exc

    requested = _normalize_graphics_api(graphics_api)
    app = QGuiApplication.instance() or QGuiApplication(["sr-graphics-engine-2-probe"])
    _set_graphics_api(requested, QQuickWindow, QSGRendererInterface)
    window = QQuickWindow()
    try:
        window.resize(64, 64)
        window.show()
        app.processEvents()
        value = window.rendererInterface().graphicsApi()
        return GraphicsApiProbe(requested=requested, resolved=_graphics_api_name(value, QSGRendererInterface))
    finally:
        window.close()
        window.deleteLater()
        app.processEvents()


def _set_graphics_api(name: str, QQuickWindow, QSGRendererInterface) -> None:
    api = QSGRendererInterface.GraphicsApi
    mapping = {
        "auto": api.Unknown,
        "d3d11": api.Direct3D11,
        "d3d12": api.Direct3D12,
        "vulkan": api.Vulkan,
        "opengl": api.OpenGL,
        "software": api.Software,
    }
    QQuickWindow.setGraphicsApi(mapping[name])


def _resolved_api_from_window(root: object, QQuickWindow):
    if isinstance(root, QQuickWindow):
        try:
            return root.rendererInterface().graphicsApi()
        except Exception:  # noqa: BLE001 - vale o que o Qt informar abaixo
            note_error("Placa de vídeo do Estúdio")
    return QQuickWindow.graphicsApi()


def _graphics_api_name(value, QSGRendererInterface) -> str:
    api = QSGRendererInterface.GraphicsApi
    labels = {
        api.Unknown: "Auto/Unknown",
        api.Software: "Software",
        api.OpenGL: "OpenGL",
        api.Direct3D11: "Direct3D 11",
        api.Direct3D12: "Direct3D 12",
        api.Vulkan: "Vulkan",
        api.Metal: "Metal",
        api.Null: "Null",
    }
    return labels.get(value, str(value))


def _runtime_cache_dir(source: Path) -> Path:
    stat = source.stat()
    identity = f"{source.resolve()}:{stat.st_size}:{stat.st_mtime_ns}".encode("utf-8")
    digest = sha256(identity).hexdigest()[:20]
    root = Path.home() / ".srstudio5" / "runtime-g2" / digest
    root.mkdir(parents=True, exist_ok=True)
    os.utime(root)  # aberta agora: a limpeza das cópias antigas deixa esta
    return root


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.probe_graphics_api:
            probe = probe_graphics_api(args.graphics_api)
            print(f"SR Graphics Engine 2 GPU: solicitado={probe.requested} | resolvido={probe.resolved}")
            return 0
        context = load_launch_context(args.source, project_name=args.project_name)
        return launch_qt_quick_editor(
            context.document,
            graphics_api=args.graphics_api,
            launch_context=context,
        )
    except Exception as exc:
        print(f"SR Graphics Engine 2: ERRO: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
