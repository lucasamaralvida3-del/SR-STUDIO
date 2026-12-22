from __future__ import annotations

from argparse import ArgumentParser
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any, Callable
import copy
import json
import os
import sys
import tempfile
import threading

from .autosave import AutosaveManager, source_autosave_root
from .command_router import GraphicsCommandRouter
from .fonts import register_qt_document_fonts
from .model import GraphicsDocument
from .operations import GraphicsSession
from .photo_host import PROVIDER as PHOTO_PROVIDER, create_photo_bridge, create_photo_provider
from .quality import ProductionGateReport, inspect_production_gate
from .qt_image_provider import (
    PREVIEW_PROVIDER_NAME,
    create_live_scene_image_provider,
    create_panel_image_provider,
    inject_preview_image_urls,
)

GRAPHICS_API_CHOICES = ("auto", "d3d11", "d3d12", "vulkan", "opengl", "software")
AUTOSAVE_DELAY_MS = 1500


@dataclass(slots=True)
class GraphicsLaunchContext:
    document: GraphicsDocument
    source: Path | None = None
    cache_dir: Path | None = None
    gate: ProductionGateReport | None = None
    import_audit: dict[str, Any] | None = None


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


def build_editor_diagnostics(
    document: GraphicsDocument,
    *,
    import_audit: dict[str, Any] | None = None,
    source: str | Path | None = None,
    graphics_api: str = "auto",
) -> dict[str, Any]:
    gate = inspect_production_gate(document, require_visual_fidelity=False)
    metadata = dict(document.metadata or {})
    audit = copy.deepcopy(import_audit if import_audit is not None else metadata.get("graphics2_import_audit") or {})
    visual = copy.deepcopy(metadata.get("visual_fidelity_last") or {})
    mapping = copy.deepcopy(metadata.get("pptx_mapping_audit") or {})
    pptx_fidelity = copy.deepcopy(metadata.get("pptx_fidelity") or {})
    semantic = copy.deepcopy(metadata.get("semantic_recovery_complete") or metadata.get("semantic_blocks") or {})
    return {
        "production_gate": gate.to_dict(),
        "import_audit": audit,
        "visual_fidelity": visual,
        "pptx_mapping": mapping,
        "pptx_fidelity": pptx_fidelity,
        "semantic_recovery": semantic,
        "graphics_api_requested": _normalize_graphics_api(graphics_api),
        "source": str(source or ""),
    }


def prepare_qml_payload(scene: dict[str, Any]) -> dict[str, Any]:
    """Entrega o SR Scene ao QML sem reescrever contratos de texto.

    O delegate de texto do GraphicsEditor separa diretamente ``nowrap`` de
    auto-fit. Manter esta função como ponto explícito de preparação evita
    mutações silenciosas no payload e preserva compatibilidade com os callers.
    """

    return scene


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


def _require_reference_prices(pages) -> None:
    """Impede publicar uma oferta do padrão original sem preço."""
    from types import SimpleNamespace

    from .reference_flyers import missing_price_products
    missing = missing_price_products(SimpleNamespace(pages=list(pages)))
    if missing:
        names = ", ".join(missing[:4]) + (f" e mais {len(missing) - 4}" if len(missing) > 4 else "")
        raise ValueError(f"Produto(s) sem preço: {names}. Corrija antes de exportar.")


class _Canceled(Exception):
    """A pessoa pediu para parar a gravação."""


def _snapshot_document(session: GraphicsSession) -> GraphicsDocument:
    return GraphicsDocument.from_dict(session.document.to_dict())


def _document_digest(document: GraphicsDocument) -> str:
    payload = json.dumps(document.to_dict(), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(payload.encode("utf-8")).hexdigest()


def _note_flyer(document: GraphicsDocument, kind: str) -> None:
    """Quem exportou ou mandou o quê, no registro da loja."""
    from srstudio.access import note
    names = list(dict.fromkeys(" ".join(str(page.name or "Encarte").split()) for page in document.pages if page.nodes))
    words = {"pdf": "PDF", "png": "imagem", "images": "imagens", "video": "vídeo", "psd": "PSD"}
    note("flyer_shared" if kind == "app" else "flyer_exported", ", ".join(names[:6]) + (f" e mais {len(names) - 6}" if len(names) > 6 else "")
         + (f" ({words[kind]})" if kind in words else ""))


def _remember_flyer(document: GraphicsDocument, kind: str, folder: str) -> None:
    """Anota para a agenda; uma falha aqui não estraga a exportação que já deu certo."""
    from .flyer_log import record
    try:
        record(document, kind, folder)
    except OSError:
        pass


def _autosave_root(source: str | Path | None) -> Path:
    root = source_autosave_root(source)
    root.mkdir(parents=True, exist_ok=True)
    return root



def import_into_open_editor(session: GraphicsSession, router: GraphicsCommandRouter,
                            source: str | Path):
    """Load a spreadsheet without replacing artwork or canonical Smart Slots.

    Template replacement remains explicit, preserving a preloaded catalog.
    Routes through the existing product-data runtime to keep scene operations
    and command responses identical to other editor callers.
    """
    path = Path(source).expanduser().resolve()
    if not path.is_file():
        raise FileNotFoundError(f"Arquivo de importação não encontrado: {path}")
    suffix = path.suffix.lower()
    if suffix not in {".xlsx", ".xlsm", ".pptx"}:
        raise ValueError("Use uma planilha XLSX/XLSM ou um modelo PPTX.")
    action = "import_template_source" if suffix == ".pptx" else "import_product_catalog"
    return router.dispatch({"name": action, "path": str(path)})


def launch_qt_quick_editor(
    document: GraphicsDocument | None = None,
    *,
    graphics_api: str = "auto",
    launch_context: GraphicsLaunchContext | None = None,
) -> int:
    try:
        from PySide6.QtCore import QObject, Property, QTimer, QSettings, Signal, Slot, QUrl
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
        from PySide6.QtQuick import QQuickItem, QQuickWindow, QSGRendererInterface
    except Exception as exc:
        raise RuntimeError("SR Graphics Engine 2 requer a dependência opcional 'graphics2' (PySide6).") from exc

    requested_api = _normalize_graphics_api(graphics_api)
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
    from srstudio.app.ui_theme import color_for_theme, normalized_theme
    from srstudio.settings.store import SettingsStore
    apply_stored_product_links(session.document)
    hydrate_legacy_bank(session.document)
    from .legacy_image_bank_bridge import ProductPhotoSync
    from .scene_update import SceneUpdates
    from .tv_player import Player

    photo_sync = ProductPhotoSync()
    scene_updates = SceneUpdates()
    preview_provider = create_live_scene_image_provider()

    class SceneBridge(QObject):
        sceneChanged = Signal()
        selectionOnly = Signal(str)  # só a seleção mudou: a tela não precisa refazer o encarte
        libraryChanged = Signal()
        statusChanged = Signal()
        uiThemeChanged = Signal()
        fileJobDone = Signal(bool, str, str, str)
        fileJobProgress = Signal(str)
        autosaveDone = Signal(bool, str, str)
        backgroundRemovalDone = Signal(bool, str, str, str)
        productImageDone = Signal(bool, str, str, str)
        productImagesBatchDone = Signal(bool, str, str)
        historicalImageBankDone = Signal(bool, str)
        tvFrame = Signal(int, float)
        tvReady = Signal(str)
        tvThumb = Signal(str)
        tvProblem = Signal(str)
        tvChanged = Signal()

        def __init__(self) -> None:
            super().__init__()
            self._ui_theme_store = SettingsStore()
            self._ui_theme_settings = self._ui_theme_store.load()
            self._ui_theme = normalized_theme(self._ui_theme_settings.theme)
            self._ui_theme_timer = QTimer(self)
            self._ui_theme_timer.setInterval(1500)
            self._ui_theme_timer.timeout.connect(self._sync_ui_theme)
            self._ui_theme_timer.start()
            self._status = _startup_status(context, gate, requested_api)
            self._busy = False
            self._autosave_manager = AutosaveManager(
                _autosave_root(context.source),
                generations=8,
                embed_local_assets=True,
            )
            self._autosave_running = False
            self._autosave_pending = False
            self._autosave_point = None
            self._tv_open = self._scene_stale = False
            self._cancel_job, self._can_cancel = threading.Event(), False
            self._last_autosave_digest = _document_digest(session.document)
            self._recovery_point = self._find_recovery_point()
            self._autosave_timer = QTimer(self)
            self._autosave_timer.setSingleShot(True)
            self._autosave_timer.setInterval(AUTOSAVE_DELAY_MS)
            self._autosave_timer.timeout.connect(self._start_autosave)
            self.fileJobDone.connect(self._finish_file_job)
            self.fileJobProgress.connect(self._show_file_progress)
            self._last_export = ""
            self.autosaveDone.connect(self._finish_autosave)
            self.backgroundRemovalDone.connect(self._finish_background_removal)
            self.productImageDone.connect(self._finish_product_image)
            self.productImagesBatchDone.connect(self._finish_product_images_batch)
            self.historicalImageBankDone.connect(self._finish_historical_bank_import)
            self._bg_running = False
            self._psd_running = False
            self.psdReady.connect(self._finish_psd)
            self._slot_previews_json: str | None = None
            # Vários painéis leem a mesma cena a cada mudança: ela é montada uma vez só.
            self._scene_json_cache: str | None = None
            self._scene_update_cache: str | None = None
            self._image_bank_cache_key = None
            self._image_bank_cache = None

        @Property(str, notify=uiThemeChanged)
        def uiTheme(self) -> str:
            return self._ui_theme

        @Slot(str)
        def setUiTheme(self, value: str) -> None:
            chosen = normalized_theme(value)
            if chosen == self._ui_theme:
                return
            self._ui_theme_settings.theme = chosen
            self._ui_theme_store.save(self._ui_theme_settings)
            self._ui_theme = chosen
            self.uiThemeChanged.emit()

        def _sync_ui_theme(self) -> None:
            settings = self._ui_theme_store.load()
            chosen = normalized_theme(settings.theme)
            if chosen != self._ui_theme:
                self._ui_theme_settings = settings
                self._ui_theme = chosen
                self.uiThemeChanged.emit()

        @Slot(str, str, result=str)
        def themeColor(self, value: str, role: str) -> str:
            return color_for_theme(value, role, self._ui_theme)

        @Property(int, constant=True)
        def productSidebarWidth(self) -> int:
            settings = QSettings("SRStudio", "GraphicsEditor")
            try:
                return max(340, min(565, int(settings.value("productsSidebarWidth", 440))))
            except (ValueError, TypeError):
                return 440

        @Slot(int)
        def saveProductSidebarWidth(self, width: int) -> None:
            settings = QSettings("SRStudio", "GraphicsEditor")
            settings.setValue("productsSidebarWidth", max(340, min(565, width)))

        @Property(bool, constant=True)
        def autoByCategory(self) -> bool:
            return str(QSettings("SRStudio", "GraphicsEditor").value("autoByCategory", "false")).lower() == "true"

        @Slot(bool)
        def saveAutoByCategory(self, value: bool) -> None:
            QSettings("SRStudio", "GraphicsEditor").setValue("autoByCategory", "true" if value else "false")

        @Slot()
        def refreshProductImages(self) -> None:
            """Resolve photos only for spreadsheet items, never load full bank into UI."""
            from .legacy_image_bank_bridge import hydrate_legacy_bank, image_bank_root
            from .product_image_library import apply_stored_product_links
            manual = apply_stored_product_links(session.document)
            approved = hydrate_legacy_bank(session.document)
            products = [p for p in (session.document.metadata.get("products") or [])
                        if isinstance(p, dict)]
            linked = sum(bool(p.get("image_path") or p.get("image")) for p in products)
            if linked:
                self._status = (f"Fotos: {linked}/{len(products)} produtos; "
                                f"{manual + approved} vínculos atualizados.")
            elif not (image_bank_root() / "index.json").is_file():
                self._status = ("Nenhuma foto encontrada. O banco histórico não está "
                                "instalado neste computador; adicione imagens aos "
                                "produtos ou importe o banco para revisão.")
            else:
                self._status = ("Nenhuma foto compatível e aprovada no banco. "
                                "Confira os códigos/EAN ou aprove as fotos "
                                "pendentes antes de aplicá-las.")
            self.statusChanged.emit()
            self._publish_scene()

        @Property(str, notify=libraryChanged)
        def libraryCatalogJson(self) -> str:
            from .layout_library import layout_catalog, slot_catalog
            return json.dumps({"layouts": layout_catalog(), "slots": slot_catalog()}, ensure_ascii=False)

        @Property(str, constant=True)
        def slotPreviewsJson(self) -> str:
            # Build preview files once, using the exact runtime scene
            # constructors and production QPainter renderer. No separately
            # drawn/decorated QML mini-cards can drift from actual slots.
            if self._slot_previews_json is None:
                try:
                    from .slot_preview import build_slot_preview_catalog
                    self._slot_previews_json = json.dumps(build_slot_preview_catalog())
                except Exception as exc:
                    self._slot_previews_json = "{}"
                    self._status = f"Prévias dos Smart Slots: {type(exc).__name__}: {exc}"
            return self._slot_previews_json

        def _publish_scene(self) -> None:
            """Limpa antes de avisar: o QML recebe o sinal antes de qualquer função Python ligada a ele.

            Com a aba TV aberta o encarte está escondido atrás dela. Redesenhá-lo a cada escolha
            travava a tela; ele é atualizado uma vez só, quando a pessoa sai da aba.
            """
            self._scene_json_cache = None
            self._scene_update_cache = None
            if self._tv_open:
                self._scene_stale = True
                self.tvChanged.emit()
            else:
                self._scene_stale = False
                self.sceneChanged.emit()

        def _publish_result(self, name: str, ok: bool, changed: bool) -> None:
            """Escolher um item não muda o encarte: a tela recebe só a seleção nova.

            Refazer e reler o encarte inteiro a cada clique era o que deixava a seleção pesada.
            """
            if self._tv_open or not ok or changed or name not in {"select", "clear_selection"}:
                self._publish_scene()
                return
            self._scene_update_cache = None
            self._scene_json_cache = None  # quem pedir a cena depois recebe com a seleção certa
            self.selectionOnly.emit(json.dumps({"selection": sorted(session.selection), "anchor_id": session.anchor_id or ""}))

        @Property(str, notify=sceneChanged)
        def sceneJson(self) -> str:
            if self._scene_json_cache is None:
                self._scene_json_cache = self._build_scene_json()
            return self._scene_json_cache

        @Property(str, notify=sceneChanged)
        def sceneUpdateJson(self) -> str:
            """O que mudou desde a última leitura. Só a janela principal lê: cada leitura conta como entregue."""
            if self._scene_update_cache is None:
                self._scene_update_cache = scene_updates.pack(prepare_qml_payload(self._scene_payload(diagnostics=False)))
            return self._scene_update_cache

        def _build_scene_json(self) -> str:
            return json.dumps(prepare_qml_payload(self._scene_payload()), ensure_ascii=False, separators=(",", ":"))

        def _scene_payload(self, *, diagnostics: bool = True) -> dict:
            preview_provider.sync_document(session.document)
            # Rehydrate after spreadsheet/catalog imports, without serializing
            # image bytes into the scene or mutating project image ownership.
            photo_sync.run(session.document)
            payload = inject_preview_image_urls(router.payload(), session.document)
            editor = payload.setdefault("editor", {})
            if diagnostics:  # a janela não mostra o diagnóstico: conferir o encarte todo a cada movimento era à toa
                editor["diagnostics"] = build_editor_diagnostics(
                    session.document,
                    import_audit=context.import_audit,
                    source=context.source,
                    graphics_api=requested_api,
                )
            editor["recovery_available"] = self._recovery_point is not None
            return payload

        @Property(str, notify=statusChanged)
        def status(self) -> str:
            return self._status

        @Property(bool, notify=statusChanged)
        def busy(self) -> bool:
            return self._busy

        def _run(self, command: dict) -> None:
            result = router.dispatch(command)
            self._status = result.message or ("Concluído" if result.ok else "Falha")
            if result.changed:
                self._schedule_autosave()
            self.statusChanged.emit()
            self._publish_result(str(command.get("name") or ""), result.ok, result.changed)

        @Slot(str)
        def setStatusText(self, text: str) -> None:
            self.set_status(text)

        def set_status(self, text: str) -> None:
            self._status = str(text)
            self.statusChanged.emit()

        def _find_recovery_point(self):
            preferred = self._autosave_manager.latest(session.document.id)
            return preferred or self._autosave_manager.latest_any()

        def _reset_autosave_manager(self, source: str | Path | None) -> None:
            self._autosave_manager = AutosaveManager(
                _autosave_root(source),
                generations=8,
                embed_local_assets=True,
            )
            self._recovery_point = self._find_recovery_point()
            self._last_autosave_digest = ""

        def _schedule_autosave(self) -> None:
            self._autosave_pending = True
            if not self._autosave_running:
                self._autosave_timer.start()

        def _start_autosave(self) -> None:
            if self._autosave_running:
                self._autosave_pending = True
                return
            # Na linha da tela fica só a cópia. Conferir, gravar e reler os pontos salvos (com as
            # fotos dentro) é feito fora dela.
            source, last = session.document.to_dict(), self._last_autosave_digest
            manager = self._autosave_manager
            self._autosave_running = True
            self._autosave_pending = False

            def worker() -> None:
                digest = ""
                try:
                    snapshot = GraphicsDocument.from_dict(source)
                    digest = _document_digest(snapshot)
                    if digest == last:
                        self.autosaveDone.emit(True, "", digest)
                        return
                    path = manager.save(snapshot)
                    self._autosave_point = manager.latest(snapshot.id) or manager.latest_any()
                    self.autosaveDone.emit(True, str(path), digest)
                except Exception as exc:
                    self.autosaveDone.emit(False, f"{type(exc).__name__}: {exc}", digest)

            threading.Thread(target=worker, name="sr-graphics2-autosave", daemon=True).start()

        def _finish_autosave(self, ok: bool, detail: str, digest: str) -> None:
            self._autosave_running = False
            had_point = self._recovery_point is not None
            if ok and detail:
                try:
                    current = self._autosave_manager.root.resolve() in Path(detail).resolve().parents
                except OSError:
                    current = True
                if current:  # o projeto pode ter sido trocado enquanto gravava
                    self._last_autosave_digest = digest
                    self._recovery_point = self._autosave_point
            elif not ok:
                self._status = f"Falha no autosave: {detail}"
                self.statusChanged.emit()
            if had_point != (self._recovery_point is not None):
                self._publish_scene()  # o autosave não muda o encarte: só o aviso de recuperação depende dele
            if self._autosave_pending:
                self._autosave_timer.start(250)

        @Slot()
        def flushAutosave(self) -> None:
            self._autosave_timer.stop()
            snapshot = _snapshot_document(session)
            digest = _document_digest(snapshot)
            if digest == self._last_autosave_digest:
                return
            try:
                path = self._autosave_manager.save(snapshot)
                self._last_autosave_digest = digest
                self._recovery_point = self._autosave_manager.latest(snapshot.id) or self._autosave_manager.latest_any()
                self._status = f"Autosave final preservado · {path.name}"
            except Exception as exc:
                self._status = f"Falha no autosave final: {type(exc).__name__}: {exc}"
            self.statusChanged.emit()

        @Slot(result=bool)
        def recoverLatest(self) -> bool:
            point = self._find_recovery_point()
            if point is None:
                self._status = "Nenhum ponto de recuperação disponível."
                self.statusChanged.emit()
                return False
            try:
                recovered = self._autosave_manager.recover(
                    point,
                    extract_assets_to=self._autosave_manager.root / "recovered-assets" / point.document_id,
                )
                session.document = recovered
                apply_stored_product_links(session.document)
                hydrate_legacy_bank(session.document)
                session.history.clear()
                session.clear_selection()
                context.document = recovered
                self._last_autosave_digest = _document_digest(recovered)
                self._recovery_point = point
                self._status = f"Projeto recuperado · {point.document_name} · {point.saved_at.astimezone().strftime('%d/%m %H:%M:%S')}"
                self.statusChanged.emit()
                self._publish_scene()
                return True
            except Exception as exc:
                self._status = f"Falha ao recuperar autosave: {type(exc).__name__}: {exc}"
                self.statusChanged.emit()
                return False

        def _start_file_job(
            self,
            kind: str,
            target: Path,
            task: Callable[[GraphicsDocument, Path], str],
        ) -> None:
            if self._busy:
                self._status = "Aguarde a operação de arquivo atual terminar."
                self.statusChanged.emit()
                return
            snapshot = _snapshot_document(session)
            self._busy = True
            self._cancel_job.clear()
            self._can_cancel = kind == "video"
            player.rest(True)
            labels = {"save": "Salvando projeto", "pdf": "Exportando PDF", "png": "Exportando imagem",
                      "images": "Exportando as páginas em", "psd": "Exportando o PSD com camadas", "app": "Preparando para o celular", "video": "Gerando o vídeo"}
            self._status = f"{labels.get(kind, 'Processando')} · {target.name}..."
            if kind in ("pdf", "png", "images", "app", "video", "psd"):
                from .slot_export_audit import inspect_smart_slot_flyer
                scope = ({snapshot.active_page_id} if kind in ("png", "psd") else None)
                warnings = inspect_smart_slot_flyer(snapshot, page_ids=scope)
                if warnings:
                    self._status += f" · {len(warnings)} aviso(s) detectados antes da exportação"
            self.statusChanged.emit()

            def worker() -> None:
                try:
                    message = task(snapshot, target)
                    if kind in ("pdf", "images", "app", "video"):
                        _remember_flyer(snapshot, kind, message.partition("\n")[2] or ("" if kind == "app" else str(target.parent)))
                    if kind != "save":
                        _note_flyer(snapshot, kind)
                    self.fileJobDone.emit(True, kind, str(target), message)
                except _Canceled:
                    self.fileJobDone.emit(False, kind, str(target), "Cancelado: Gravação cancelada. Nenhum arquivo foi criado.")
                except Exception as exc:
                    self.fileJobDone.emit(False, kind, str(target), f"{type(exc).__name__}: {exc}")

            threading.Thread(target=worker, name=f"sr-graphics2-{kind}", daemon=True).start()

        def _report(self, percent: int, text: str) -> None:
            """Andamento da gravação. Quem pediu para cancelar interrompe aqui."""
            if self._cancel_job.is_set():
                raise _Canceled
            self.fileJobProgress.emit(f"{text} · {percent}%")

        @Property(bool, notify=statusChanged)
        def canCancel(self) -> bool:
            return self._busy and self._can_cancel

        @Slot()
        def cancelFileJob(self) -> None:
            if self._busy and self._can_cancel:
                self._cancel_job.set()
                self._can_cancel = False
                self._status = "Cancelando a gravação..."
                self.statusChanged.emit()

        def _finish_file_job(self, ok: bool, kind: str, target: str, message: str) -> None:
            self._busy = False
            player.rest(False)
            if ok and kind == "save":
                context.source = Path(target)
                self._reset_autosave_manager(context.source)
                self._schedule_autosave()
            if ok and kind in ("pdf", "png", "images", "video", "psd"):
                # "images" devolve a pasta nova junto com o aviso.
                message, _, folder = message.partition("\n")
                self._last_export = folder or str(Path(target).parent)
            self._status = message if ok else f"Falha: {message}"
            if not ok and kind in ("app", "video"):
                self._status = message.partition(": ")[2] or message
            self.statusChanged.emit()
            self._publish_scene()

        def _show_file_progress(self, message: str) -> None:
            if self._busy and not self._cancel_job.is_set():
                self._status = message
                self.statusChanged.emit()

        @Property(str, notify=statusChanged)
        def lastExportFolder(self) -> str:
            return self._last_export

        @Slot()
        def openLastExport(self) -> None:
            from PySide6.QtGui import QDesktopServices
            if not self._last_export or not QDesktopServices.openUrl(QUrl.fromLocalFile(self._last_export)):
                self._status = "Não foi possível abrir a pasta da exportação."
                self.statusChanged.emit()

        @Property(str, constant=True)
        def exportChoiceJson(self) -> str:
            """Formato, páginas e qualidade usados da última vez."""
            return str(QSettings("SRStudio", "GraphicsEditor").value("exportChoice", "") or "{}")

        @Slot(str)
        def saveExportChoice(self, raw: str) -> None:
            QSettings("SRStudio", "GraphicsEditor").setValue("exportChoice", str(raw)[:400])

        @Slot(str)
        def selectNode(self, node_id: str) -> None:
            self._run({"name": "select", "node_id": node_id})

        @Slot(str, bool, bool)
        def selectNodeAdvanced(self, node_id: str, additive: bool, toggle: bool) -> None:
            self._run(
                {
                    "name": "select",
                    "node_id": node_id,
                    "additive": additive,
                    "toggle": toggle,
                    "semantic": True,
                    "semantic_scope": "auto",
                }
            )

        @Slot(float, float)
        def moveSelection(self, dx: float, dy: float) -> None:
            self._run({"name": "move", "dx": dx, "dy": dy, "snap": True})

        @Slot(float, float, float)
        def moveSelectionAtZoom(self, dx: float, dy: float, zoom: float) -> None:
            self._run({"name": "move", "dx": dx, "dy": dy, "snap": True, "zoom": zoom})

        @Slot()
        def undo(self) -> None:
            self._run({"name": "undo"})

        @Slot()
        def redo(self) -> None:
            self._run({"name": "redo"})

        @Slot(str, str)
        def editText(self, node_id: str, text: str) -> None:
            self._run({"name": "edit_text", "node_id": node_id, "text": text})

        psdReady = Signal(str, str)

        @Slot(str)
        def openPsd(self, raw_source: str) -> None:
            """Lê as camadas fora da linha da tela; a página entra quando tudo estiver pronto."""
            source = _qml_file_path(raw_source, "", QUrl)
            if source is None or not source.is_file():
                self.set_status("Escolha um arquivo PSD.")
                return
            if self._psd_running:
                self.set_status("Ainda estou abrindo o outro PSD.")
                return
            self._psd_running = True
            self.set_status(f"Abrindo {source.name}…")

            def work() -> None:
                try:
                    from .psd_pages import unpack
                    self.psdReady.emit(json.dumps(unpack(source), ensure_ascii=False), "")
                except Exception as exc:  # noqa: BLE001 - a pessoa vê o motivo e o encarte continua igual
                    self.psdReady.emit("", str(exc) if isinstance(exc, ValueError) else f"Não consegui abrir o PSD ({type(exc).__name__}).")
            threading.Thread(target=work, name="sr-psd", daemon=True).start()

        @Slot(str, str)
        def _finish_psd(self, raw: str, problem: str) -> None:
            self._psd_running = False
            if problem:
                self.set_status(problem)
                return
            found = json.loads(raw)
            result = router.dispatch({"name": "add_psd_page", "found": found})
            words = result.message
            if result.ok and found["notes"]:
                words += " O Photoshop tinha recursos que não dá para refazer: " + ", ".join(found["notes"]) + "."
            if result.ok and found["whole"]:
                words += " A imagem pronta ficou escondida em Camadas."
            if result.changed:
                self._schedule_autosave()
            self.set_status(words)
            self._publish_scene()

        @Slot(str)
        def exportPsd(self, raw_target: str) -> None:
            target = _qml_file_path(raw_target, ".psd", QUrl)
            if target is None:
                return

            def task(snapshot: GraphicsDocument, output: Path) -> str:
                from .psd_pages import export_psd
                _require_reference_prices([snapshot.active_page])
                index = next(number for number, page in enumerate(snapshot.pages) if page.id == snapshot.active_page.id)
                _path, count = export_psd(snapshot, output, page_index=index, progress=lambda share: self.fileJobProgress.emit(f"Separando as camadas · {round(share * 100)}%"))
                return f"PSD exportado com {count} camadas."
            self._start_file_job("psd", target, task)

        @Slot(str, result=str)
        def penPoints(self, node_id: str) -> str:
            from .vector_shapes import anchors_on_page
            node = session.page.node(str(node_id))
            try:
                if node is None:
                    raise ValueError("Elemento não encontrado.")
                points, closed = anchors_on_page(node)
            except ValueError as exc:
                return json.dumps({"problem": str(exc)}, ensure_ascii=False)
            return json.dumps({"points": points, "closed": closed})

        @Property(str, constant=True)
        def shapesJson(self) -> str:
            from .vector_shapes import library
            return json.dumps(library(), ensure_ascii=False)

        @Property(str, constant=True)
        def effectsJson(self) -> str:
            from .node_effects import COLORS, PRESETS, RANGES
            return json.dumps({"presets": [{"id": key, "label": label} for key, (label, _values) in PRESETS.items()], "ranges": RANGES, "colors": COLORS}, ensure_ascii=False)

        @Slot(str, result=str)
        def lookJson(self, node_id: str) -> str:
            """O que o item tem agora, para o painel de efeitos."""
            from .effects_desk import _role_of, look_of, size_of
            from .node_effects import clean
            node = session.page.node(str(node_id))
            if node is None:
                return "{}"
            look = look_of(node)
            return json.dumps({"effects": clean(look.get("effects")), "curve": look.get("curve", 0), "gradient": look.get("gradient"), "repeats": bool(_role_of(session.page, node.id)[1]),
                               "opacity": node.opacity, "size": size_of(node)}, ensure_ascii=False)

        @Slot(str, result=str)
        def dispatch(self, payload: str) -> str:
            # sceneChanged publishes the canonical scene once after commit. Avoid
            # embedding a second full-scene serialization in the synchronous QML
            # command response, which is latency-sensitive on mouse release.
            result_raw = router.dispatch_json(payload, include_scene_payload=False)
            name, ok, changed = "", False, True
            try:
                result_data = json.loads(result_raw)
                self._status = str(result_data.get("message") or "")
                ok, changed = bool(result_data.get("ok")), bool(result_data.get("changed"))
                name = str(json.loads(payload).get("name") or "").strip().lower()
                if changed:
                    self._schedule_autosave()
                if ok and name in {"save_style", "delete_style"}:
                    self.libraryChanged.emit()
            except Exception:
                self._status = "Comando processado"
            self.statusChanged.emit()
            self._publish_result(name, ok, changed)
            return result_raw

        def _image_bank_inventory(self):
            from .image_bank_browser import image_bank_inventory
            from .legacy_image_bank_bridge import image_bank_root
            from .product_image_library import library_root

            paths = (image_bank_root() / "index.json", library_root() / "products.json")
            key = tuple((str(path), path.stat().st_mtime_ns, path.stat().st_size)
                        if path.is_file() else (str(path), 0, 0) for path in paths)
            if key != self._image_bank_cache_key:
                self._image_bank_cache = image_bank_inventory()
                self._image_bank_cache_key = key
            return self._image_bank_cache

        @Slot(result=str)
        def flyerCheckJson(self) -> str:
            """Conferência do encarte com a planilha; só lê a cena."""
            from .flyer_check import check_flyer
            try:
                return json.dumps(check_flyer(session.document), ensure_ascii=False)
            except Exception as exc:
                return json.dumps({"rows": [], "errors": 0, "warnings": 0, "error": f"{type(exc).__name__}: {exc}"})

        @Slot(result=str)
        def layoutOptionsJson(self) -> str:
            """Layouts que servem na página aberta; consulta pura, sem mexer na cena."""
            from .layout_swap import layout_options
            try:
                from .page_lead import lead_options
                return json.dumps({**layout_options(session.page), "lead": lead_options(session.page)}, ensure_ascii=False)
            except Exception as exc:
                return json.dumps({"count": 0, "layouts": [], "error": f"{type(exc).__name__}: {exc}"})

        @Slot(result=str)
        def styleListJson(self) -> str:
            """Estilos criados pela pessoa e selos do SR para o topo do encarte."""
            from .style_copy import seals, user_styles
            return json.dumps({"styles": user_styles(), "seals": seals()}, ensure_ascii=False)

        @Slot(str, result=str)
        def readStyleJson(self, raw: str) -> str:
            """Mede a foto escolhida ou a imagem copiada; não mexe no encarte."""
            from .style_copy import read_photo
            try:
                if raw == "clipboard:":
                    picture = QGuiApplication.clipboard().image()
                    if picture.isNull():
                        raise ValueError("Não há imagem copiada. Copie a imagem do encarte e cole de novo.")
                    source = Path(tempfile.gettempdir()) / "sr-estilo-copiado.png"
                    if not picture.save(str(source)):
                        raise ValueError("Não consegui ler a imagem copiada.")
                else:
                    source = _qml_file_path(raw, "", QUrl)
                    if source is None:
                        raise ValueError("Escolha a foto do encarte.")
                return json.dumps(read_photo(source), ensure_ascii=False)
            except ValueError as exc:
                return json.dumps({"error": str(exc)}, ensure_ascii=False)
            except Exception as exc:
                return json.dumps({"error": f"Não consegui medir esta foto ({type(exc).__name__})."}, ensure_ascii=False)

        @Slot(str, result=str)
        def stylePreviewJson(self, raw: str) -> str:
            from .style_copy import preview, sample_photos
            try:
                return json.dumps({**preview(json.loads(raw)), "photos": sample_photos(session.document)}, ensure_ascii=False)
            except ValueError as exc:
                return json.dumps({"error": str(exc)}, ensure_ascii=False)
            except Exception as exc:
                return json.dumps({"error": f"Prévia indisponível ({type(exc).__name__})."}, ensure_ascii=False)

        @Slot(result=str)
        def imageBankJson(self) -> str:
            """Cached inventory for Produtos; no silent pending approvals."""
            try:
                return json.dumps(self._image_bank_inventory(), ensure_ascii=False)
            except Exception as exc:
                return json.dumps({"images": [], "counts": {}, "error":
                                   f"{type(exc).__name__}: {exc}"}, ensure_ascii=False)

        @Slot(str, result=str)
        def imageSuggestionsJson(self, product_id: str) -> str:
            """Rank candidates for one spreadsheet item without changing any link."""
            from .image_suggestions import suggest_product_images

            product = next((item for item in session.document.metadata.get("products") or []
                            if isinstance(item, dict) and str(item.get("id") or item.get("product_id") or "")
                            == product_id), None)
            if product is None:
                return "[]"
            return json.dumps(suggest_product_images(product, self._image_bank_inventory()["images"]),
                              ensure_ascii=False)

        @Slot(result=str)
        def imageReviewStatesJson(self) -> str:
            from .image_suggestions import image_review_states

            products = [item for item in session.document.metadata.get("products") or []
                        if isinstance(item, dict)]
            return json.dumps(image_review_states(products, self._image_bank_inventory()["images"]))

        @Slot()
        def openImageBankFolder(self) -> None:
            """Open the legacy bank actually used by the main SR Studio shell."""
            try:
                from PySide6.QtCore import QUrl
                from PySide6.QtGui import QDesktopServices
                from .legacy_image_bank_bridge import image_bank_root
                root = image_bank_root()
                root.mkdir(parents=True, exist_ok=True)
                if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(root.resolve()))):
                    self._status = "Não foi possível abrir a pasta do Banco de Imagens."
            except Exception as exc:
                self._status = f"Falha ao abrir Banco SR: {exc}"
            self.statusChanged.emit()

        @Slot()
        def downloadHistoricalReviewBank(self) -> None:
            """User-requested recovery of a pinned, SHA-256-verified release ZIP.

            The importer deliberately keeps every recovered photograph pending.
            The user must review its preview and confirm the exact product.
            """
            self._status = ("Baixando o acervo histórico oficial (36 MB). "
                            "As imagens não serão aprovadas automaticamente.")
            self.statusChanged.emit()

            def worker():
                try:
                    from .historical_bank_download import download_and_import_review_bank
                    result = download_and_import_review_bank()
                    self.historicalImageBankDone.emit(True, json.dumps(result))
                except Exception as exc:
                    self.historicalImageBankDone.emit(
                        False, f"{type(exc).__name__}: {exc}")

            threading.Thread(target=worker, name="sr-beta59-review-bank-download",
                             daemon=True).start()

        @Slot(str)
        def importHistoricalReviewZip(self, source: str) -> None:
            """Install only pending images from a separately downloaded bank ZIP."""
            target = _qml_file_path(source, ".zip", QUrl)
            if target is None or not target.is_file():
                self._status = "Selecione o ZIP histórico de revisão baixado do GitHub."
                self.statusChanged.emit()
                return
            self._status = "Conferindo e importando imagens para revisão..."
            self.statusChanged.emit()

            def worker():
                try:
                    from .historical_review_import import import_historical_review_zip
                    result = import_historical_review_zip(target)
                    self.historicalImageBankDone.emit(True, json.dumps(result))
                except Exception as exc:
                    self.historicalImageBankDone.emit(False, f"{type(exc).__name__}: {exc}")

            threading.Thread(target=worker, name="sr-historic-images-import", daemon=True).start()

        def _finish_historical_bank_import(self, ok: bool, response: str) -> None:
            if ok:
                data = json.loads(response)
                self._status = (
                    f"Banco SR: {data['installed_pending']} novas imagens para revisão; "
                    f"{data['already_present']} já existentes. Nenhuma aprovada automaticamente."
                )
                # The import only mutates the local photo library. Explicit
                # product associations are done separately in the review panel.
                self.refreshProductImages()
                self._publish_scene()
            else:
                self._status = "Falha na importação do Banco SR: " + response
            self.statusChanged.emit()

        @Slot(str)
        def searchProductImage(self, name: str) -> None:
            """Abre o Google Imagens no navegador com o nome do produto."""
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices

            from srstudio.images.web_search import PASTE_HINT, image_search_url
            try:
                url = image_search_url(name)
            except ValueError as error:
                self._status = str(error)
            else:
                QDesktopServices.openUrl(QUrl(url))
                self._status = "Google Imagens aberto. " + PASTE_HINT.replace("Copie uma foto primeiro: no", "No") + \
                    " Depois use \"Colar imagem copiada\" no produto."
            self.statusChanged.emit()

        @Slot(str, str)
        def pasteProductImage(self, product_id: str, name: str) -> None:
            """A foto copiada no navegador (ou um arquivo copiado) vira a foto do produto."""
            from PySide6.QtGui import QGuiApplication

            from srstudio.images.web_search import PASTE_HINT
            clipboard = QGuiApplication.clipboard()
            data = clipboard.mimeData()
            source = ""
            image = clipboard.image()
            try:
                if not image.isNull():
                    if image.width() < 40 or image.height() < 40:
                        raise ValueError("A imagem copiada é pequena demais para um encarte.")
                    folder = Path(tempfile.gettempdir()) / "sr-studio-colar"
                    folder.mkdir(parents=True, exist_ok=True)
                    target = folder / f"foto-colada-{sha256(str(id(image)).encode() + os.urandom(8)).hexdigest()[:12]}.png"
                    if not image.save(str(target), "PNG"):
                        raise ValueError("Não consegui guardar a imagem copiada.")
                    source = str(target)
                elif data is not None and data.hasUrls():
                    local = [url.toLocalFile() for url in data.urls() if url.isLocalFile()]
                    source = next((path for path in local if Path(path).suffix.lower() in
                                   {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"}), "")
                if not source:
                    raise ValueError(PASTE_HINT)
            except ValueError as error:
                self._status = str(error)
                self.statusChanged.emit()
                return
            self.attachProductImage(product_id, name, source)

        @Slot(str, str, str)
        def attachProductImage(self, product_id: str, name: str, source: str) -> None:
            if not product_id.strip():
                self._status = "Produto sem código; imagem não vinculada."
                self.statusChanged.emit()
                return
            self._status = "Salvando imagem do produto na biblioteca..."
            self.statusChanged.emit()

            def worker():
                try:
                    from .product_image_library import store_product_image
                    entry = store_product_image(product_id, name, source)
                    self.productImageDone.emit(True, product_id, json.dumps(entry), "")
                except Exception as exc:
                    self.productImageDone.emit(False, product_id, "", f"{type(exc).__name__}: {exc}")

            threading.Thread(target=worker, name="sr-product-image-library", daemon=True).start()

        def _finish_product_image(self, ok: bool, product_id: str, payload: str, error: str) -> None:
            if ok:
                from .product_image_library import attach_image_to_document
                entry = json.loads(payload)
                if attach_image_to_document(session.document, product_id, entry):
                    self._status = "Imagem vinculada ao produto e salva na biblioteca."
                    self._schedule_autosave()
                    self._publish_scene()
                else:
                    self._status = "Imagem salva pelo código; o produto não está no catálogo atual."
            else:
                self._status = "Não foi possível vincular a imagem: " + error
            self.statusChanged.emit()

        @Slot(str)
        def attachProductImagesBatch(self, payload: str) -> None:
            """Save only the product/photo pairs explicitly confirmed in Qt."""
            try:
                requests = json.loads(payload)
                if not isinstance(requests, list):
                    raise ValueError("Lista de imagens inválida.")
                catalog = {str(item.get("id") or item.get("product_id") or "")
                           for item in session.document.metadata.get("products") or []
                           if isinstance(item, dict)}
                if any(str(item.get("product_id") or "") not in catalog for item in requests):
                    raise ValueError("A revisão inclui um produto fora da planilha atual.")
            except (ValueError, TypeError, AttributeError) as exc:
                self._status = f"Revisão em lote inválida: {exc}"
                self.statusChanged.emit()
                return

            def worker():
                try:
                    from .product_image_library import store_product_images_batch
                    entries = store_product_images_batch(requests)
                    self.productImagesBatchDone.emit(True, json.dumps(entries), "")
                except Exception as exc:
                    self.productImagesBatchDone.emit(False, "", f"{type(exc).__name__}: {exc}")

            threading.Thread(target=worker, name="sr-product-image-batch", daemon=True).start()

        def _finish_product_images_batch(self, ok: bool, payload: str, error: str) -> None:
            if ok:
                from .product_image_library import attach_image_to_document
                entries = json.loads(payload)
                for entry in entries:
                    attach_image_to_document(session.document, entry["product_id"], entry)
                self._status = f"{len(entries)} imagens confirmadas e salvas para futuras planilhas."
                self._schedule_autosave()
                self._publish_scene()
            else:
                self._status = "Não foi possível confirmar o lote: " + error
            self.statusChanged.emit()

        @Slot(str)
        def removeSlotBackground(self, slot_id: str) -> None:
            from .model import BindingRole
            slot = session.page.slots.get(str(slot_id or ""))
            if slot is None:
                return
            image_id = str(slot.node_by_role.get(BindingRole.IMAGE.value) or "")
            if image_id:
                self.removeBackground(image_id)

        @Slot(str)
        def removeBackground(self, node_id: str) -> None:
            # Never download weights or run segmentation on the Qt UI thread.
            if self._bg_running:
                self._status = "withoutBG já está processando outra imagem."
                self.statusChanged.emit()
                return
            from .model import NodeKind
            node = session.page.node(str(node_id or ""))
            if node is None or node.kind not in (NodeKind.IMAGE, NodeKind.BACKGROUND):
                self._status = "Selecione uma imagem de produto para remover o fundo."
                self.statusChanged.emit()
                return
            source = str(node.metadata.get("bound_image_source") or node.metadata.get("source_url") or "")
            if not source and node.asset_id in session.document.assets:
                source = session.document.assets[node.asset_id].source
            from .image_replace import normalize_local_image_source
            try:
                source = str(normalize_local_image_source(source))
            except Exception as exc:
                self._status = "withoutBG aceita somente imagens locais: " + str(exc)
                self.statusChanged.emit()
                return
            self._bg_running = True
            self._status = "withoutBG: removendo fundo em segundo plano (primeiro uso baixa o modelo ~1,5 GB)..."
            self.statusChanged.emit()

            def worker():
                try:
                    from .background_removal import remove_product_background
                    result = remove_product_background(source)
                    self.backgroundRemovalDone.emit(True, node_id, str(result), "")
                except Exception as exc:
                    self.backgroundRemovalDone.emit(False, node_id, "", f"{type(exc).__name__}: {exc}")
            threading.Thread(target=worker, name="sr-g2-withoutbg", daemon=True).start()

        def _finish_background_removal(self, ok: bool, node_id: str, output: str, error: str) -> None:
            self._bg_running = False
            if ok:
                try:
                    result = router.dispatch({"name": "replace_image", "node_id": node_id, "source": output})
                    if result.changed:
                        self._schedule_autosave()
                    self._status = "Fundo removido com withoutBG · PNG transparente." if result.ok else result.message
                    self._publish_scene()
                except Exception as exc:
                    self._status = "Falha ao aplicar PNG: " + str(exc)
            else:
                self._status = "withoutBG indisponível; imagem original preservada: " + error
            self.statusChanged.emit()

        @Slot(str)
        def importSource(self, raw_source: str) -> None:
            """Import a catalog into this flyer, never replace it with a spreadsheet."""
            from PySide6.QtCore import QUrl
            path = _qml_file_path(raw_source, "", QUrl)
            if path is None or not path.is_file():
                self._status = "Arquivo de importação não encontrado."
                self.statusChanged.emit()
                return
            try:
                result = import_into_open_editor(session, router, path)
                if not result.ok:
                    self._status = result.message or "Falha ao importar arquivo."
                    self.statusChanged.emit()
                    return
                if path.suffix.lower() in (".xlsx", ".xlsm"):
                    from srstudio.access import note
                    note("sheet_imported", path.name)
                apply_stored_product_links(session.document)
                hydrate_legacy_bank(session.document)
                if path.suffix.lower() == ".pptx":
                    # PPTX is an explicit new layout. The product catalog is
                    # retained by import_template_source; the session changed.
                    context.document = session.document
                    context.source = path
                    self._reset_autosave_manager(path)
                else:
                    # XLSX updates only products: preserve artwork, slot IDs,
                    # selection, project identity and existing autosave path.
                    self._schedule_autosave()
                self._status = result.message or f"Importado: {path.name}"
                self.statusChanged.emit()
                self._publish_scene()
            except Exception as exc:
                self._status = f"Erro ao importar: {type(exc).__name__}: {exc}"
                self.statusChanged.emit()

        @Slot(str)
        def saveSceneAs(self, raw_target: str) -> None:
            target = _qml_file_path(raw_target, ".srscene", QUrl)
            if target is None:
                return

            def task(snapshot: GraphicsDocument, output: Path) -> str:
                from .package import save_package

                final = save_package(snapshot, output, embed_local_assets=True)
                return f"Projeto salvo · {final.name}"

            self._start_file_job("save", target, task)

        @Slot(str)
        def exportPdf(self, raw_target: str) -> None:
            target = _qml_file_path(raw_target, ".pdf", QUrl)
            if target is None:
                return

            def task(snapshot: GraphicsDocument, output: Path) -> str:
                from .qt_renderer import render_pdf
                from .slot_export_audit import inspect_smart_slot_flyer

                _require_reference_prices(snapshot.pages)
                issues = inspect_smart_slot_flyer(snapshot)
                report = render_pdf(snapshot, output, dpi=600)
                counts = len(issues) + len(report.warnings)
                warning = f" · {counts} aviso(s) de conteúdo/render" if counts else ""
                return f"PDF exportado · {report.pages} página(s){warning}"

            self._start_file_job("pdf", target, task)

        @Slot(str, str, str)
        def exportAllImages(self, raw_folder: str, image_format: str, quality: str) -> None:
            """Todas as páginas, uma por arquivo, em uma pasta nova dentro da escolhida."""
            parent = _qml_file_path(raw_folder, "", QUrl)
            if parent is None or not parent.is_dir():
                self._status = "Escolha uma pasta que exista para salvar as páginas."
                self.statusChanged.emit()
                return
            label = "JPG" if image_format == "jpg" else "PNG"

            def progress(done: int, total: int, name: str) -> None:
                self.fileJobProgress.emit(f"Exportando {done} de {total} em {label} · {name}")

            def task(snapshot: GraphicsDocument, output: Path) -> str:
                from .export_center import export_images

                _require_reference_prices(snapshot.pages)
                folder, reports = export_images(snapshot, output, image_format=image_format, quality_name=quality, progress=progress)
                count = len(reports)
                pages = "1 página exportada" if count == 1 else f"{count} páginas exportadas"
                return f"{pages} em {label} · pasta {folder.name}\n{folder}"

            self._start_file_job("images", parent, task)

        @Property(bool, constant=True)
        def canDictate(self) -> bool:
            return os.name == "nt"

        @Slot()
        def startDictation(self) -> None:
            """Abre o ditado do próprio Windows (tecla Windows + H) no campo que está com o cursor."""
            if os.name != "nt":
                return
            import ctypes
            for key, up in ((0x5B, 0), (0x48, 0), (0x48, 2), (0x5B, 2)):
                ctypes.windll.user32.keybd_event(key, 0, up, 0)

        @Slot(str, str)
        def exportVideo(self, raw_target: str, video_format: str) -> None:
            """Encarte animado em MP4, em pé para Status ou no formato do feed."""
            from .video_export import video_name
            target = _qml_file_path(raw_target, "", QUrl)
            if target is not None and target.is_dir():
                target = target / video_name(session.document)
            if target is None:
                self._status = "Escolha onde salvar o vídeo."
                self.statusChanged.emit()
                return

            def task(snapshot: GraphicsDocument, output: Path) -> str:
                from .video_export import export_video

                _require_reference_prices(snapshot.pages)
                path, seconds = export_video(snapshot, output, video_format=video_format, progress=self._report)
                return f"Vídeo pronto: {path.name}, {round(seconds)} segundos.\n{path.parent}"

            self._start_file_job("video", target, task)

        @Property(str, notify=sceneChanged)
        def videoName(self) -> str:
            from .video_export import video_name
            return video_name(session.document)

        # ---- Aba TV: prévia do painel --------------------------------------
        @Slot(result=str)
        def tvDeskJson(self) -> str:
            from .tv_desk import desk
            return json.dumps({**desk(session.document), "can_undo": session.history.can_undo, "can_redo": session.history.can_redo}, ensure_ascii=False)

        @Slot()
        def tvOpen(self) -> None:
            """A aba TV ficou na frente: o encarte só é redesenhado quando ela sair."""
            self._tv_open = True

        @Slot()
        def tvLoad(self) -> None:
            """O encarte ou as escolhas mudaram: a prévia recebe uma cópia. Sem mudança, segue tocando."""
            if session.document.pages:
                player.load(session.document.to_dict())

        @Slot(str)
        def tvShelf(self, name: str) -> None:
            player.choose_shelf(name)

        @Slot(str, int)
        def tvShow(self, mode: str, screen: int) -> None:
            player.show(mode, screen)

        @Slot(bool)
        def tvPlay(self, on: bool) -> None:
            player.play(on)

        @Slot(float)
        def tvSeek(self, seconds: float) -> None:
            player.seek(seconds)

        @Slot()
        def tvHide(self) -> None:
            player.hide()
            self._tv_open = False
            if self._scene_stale:
                self._publish_scene()

        @Slot(result=str)
        def tvSurpriseJson(self) -> str:
            from .tv_desk import surprise
            return json.dumps(surprise())

        @Property(str, constant=True)
        def tvLastJson(self) -> str:
            """Estilo e ritmo do último painel, para o próximo encarte começar igual."""
            return str(QSettings("SRStudio", "GraphicsEditor").value("tvOptions", "") or "{}")

        @Slot(str)
        def saveTvOptions(self, raw: str) -> None:
            QSettings("SRStudio", "GraphicsEditor").setValue("tvOptions", str(raw)[:1500])

        @Property(bool, notify=statusChanged)
        def tvGpu(self) -> bool:
            return str(QSettings("SRStudio", "GraphicsEditor").value("tvGpu", "true")).lower() != "false"

        @Property(bool, notify=statusChanged)
        def tvDetail(self) -> bool:
            return str(QSettings("SRStudio", "GraphicsEditor").value("tvDetail", "false")).lower() == "true"

        @Slot(bool)
        def setTvDetail(self, on: bool) -> None:
            """Desenhar as 2160 linhas do vídeo, para quem passa em TV 4K."""
            QSettings("SRStudio", "GraphicsEditor").setValue("tvDetail", "true" if on else "false")
            self.statusChanged.emit()

        @Slot(bool)
        def setTvGpu(self, on: bool) -> None:
            """Gravar pela placa de vídeo, quando ela passa no teste."""
            QSettings("SRStudio", "GraphicsEditor").setValue("tvGpu", "true" if on else "false")
            self.statusChanged.emit()

        @Slot(str, result=str)
        def wallVideoName(self, style: str) -> str:
            from .wall_video import wall_video_name
            return wall_video_name(session.document, style)

        @Slot(str, str)
        def exportWallVideo(self, raw_target: str, style: str) -> None:
            """Painel de 3 TVs em vídeo."""
            from .wall_video import wall_video_name
            target = _qml_file_path(raw_target, "", QUrl)
            if target is not None and target.is_dir():
                target = target / wall_video_name(session.document, style)
            if target is None:
                self._status = "Escolha onde salvar o vídeo do painel."
                self.statusChanged.emit()
                return

            use_card, detail = self.tvGpu, self.tvDetail

            def task(snapshot: GraphicsDocument, output: Path) -> str:
                from .video_gpu import NAMES, best_codec
                from .wall_video import SIZE, export_wall_video

                _require_reference_prices(snapshot.pages)
                codec = ""
                if use_card:
                    self._report(0, "Conferindo a placa de vídeo")
                    codec = best_codec(SIZE)
                path, seconds = export_wall_video(snapshot, output, style=style or None, progress=self._report, codec=codec, detail=detail)
                how = f", gravado pela placa de vídeo {NAMES[codec]}" if codec else ""
                return f"Painel animado pronto: {path.name}, {round(seconds)} segundos{how}.\n{path.parent}"

            self._start_file_job("video", target, task)

        @Slot(str)
        def exportWall(self, raw_folder: str) -> None:
            """Painel de 3 TVs parado: uma imagem de 5760 x 1080 por tela."""
            parent = _qml_file_path(raw_folder, "", QUrl)
            if parent is None or not parent.is_dir():
                self._status = "Escolha uma pasta que exista para salvar o painel."
                self.statusChanged.emit()
                return

            def task(snapshot: GraphicsDocument, output: Path) -> str:
                from .wall_export import export_wall

                _require_reference_prices(snapshot.pages)
                folder, count = export_wall(snapshot, output, progress=lambda done, total: self.fileJobProgress.emit(
                    f"Preparando a tela {done} de {total} do painel"))
                return f"{'1 imagem pronta' if count == 1 else f'{count} imagens prontas'} para o painel de 3 TVs.\n{folder}"

            self._start_file_job("images", parent, task)

        @Slot(str)
        def exportTv(self, raw_folder: str) -> None:
            """Telas deitadas e o apresentador, em uma pasta nova dentro da escolhida."""
            parent = _qml_file_path(raw_folder, "", QUrl)
            if parent is None or not parent.is_dir():
                self._status = "Escolha uma pasta que exista para salvar as telas."
                self.statusChanged.emit()
                return

            def task(snapshot: GraphicsDocument, output: Path) -> str:
                from .tv_export import PLAYER, export_tv

                _require_reference_prices(snapshot.pages)
                folder, count = export_tv(snapshot, output, progress=lambda done, total, name: self.fileJobProgress.emit(
                    f"Preparando tela {done} de {total} para a TV"))
                screens = "1 tela pronta" if count == 1 else f"{count} telas prontas"
                return f"{screens} para a TV. Abra o arquivo {PLAYER} da pasta.\n{folder}"

            self._start_file_job("images", parent, task)

        @Slot(bool)
        def shareWithApp(self, all_pages: bool) -> None:
            """Manda as páginas para o aplicativo do celular."""
            active_id = session.document.active_page_id
            indices = None if all_pages else [next((i for i, page in enumerate(session.document.pages) if page.id == active_id), 0)]

            def task(snapshot: GraphicsDocument, _output: Path) -> str:
                from srstudio import access
                from srstudio.mobile.flyer_share import share_document

                _require_reference_prices(snapshot.pages if indices is None else [snapshot.pages[i] for i in indices])
                person = access.current()
                approved = access.can("approve")
                title, count = share_document(snapshot, indices=indices, progress=self.fileJobProgress.emit, author=person.username if person else "",
                                              author_name=person.display_name if person else "", approved=approved)
                pages = "1 página" if count == 1 else f"{count} páginas"
                if not approved:
                    return f"Enviado para aprovação: {title}, {pages}. Aparece para compartilhar quando um Gestor aprovar no app."
                return f"Pronto no celular: {title}, {pages}. No app, abra Encartes para compartilhar."

            self._start_file_job("app", Path("celular"), task)

        @Slot(str)
        def setExportQuality(self, quality: str) -> None:
            self._export_quality = str(quality)

        @Slot(str)
        def exportPng(self, raw_target: str) -> None:
            # A mesma janela de salvar serve para PNG e JPG: vale a extensão escolhida.
            as_jpeg = str(raw_target).lower().endswith((".jpg", ".jpeg"))
            target = _qml_file_path(raw_target, ".jpg" if as_jpeg else ".png", QUrl)
            if target is None:
                return
            quality = getattr(self, "_export_quality", "alta")
            active_id = session.document.active_page_id
            page_index = next(
                (index for index, page in enumerate(session.document.pages) if page.id == active_id),
                0,
            )

            def task(snapshot: GraphicsDocument, output: Path) -> str:
                from .qt_renderer import render_png
                from .slot_export_audit import inspect_smart_slot_flyer

                _require_reference_prices([snapshot.pages[page_index]])
                issues = inspect_smart_slot_flyer(
                    snapshot, page_ids={snapshot.pages[page_index].id})
                if as_jpeg or quality != "alta":
                    from .export_center import page_dpi
                    from .export_center import quality as quality_options
                    from .export_output import export_jpeg
                    dpi = page_dpi(snapshot.pages[page_index], quality)
                    report = (export_jpeg(snapshot, output, page_index=page_index, dpi=dpi,
                                          quality=int(quality_options(quality)["jpeg"]))
                              if as_jpeg else render_png(snapshot, output, page_index=page_index, dpi=dpi))
                else:
                    report = render_png(snapshot, output, page_index=page_index, dpi=300)
                counts = len(issues) + len(report.warnings)
                warning = f" · {counts} aviso(s) de conteúdo/render" if counts else ""
                return f"{'JPG' if as_jpeg else 'PNG'} exportado · {report.width}×{report.height}px{warning}"

            self._start_file_job("png", target, task)

    font_report = register_qt_document_fonts(session.document)
    engine = QQmlApplicationEngine()
    engine.addImageProvider(PREVIEW_PROVIDER_NAME, preview_provider)
    bridge = SceneBridge()
    player = Player(on_frame=bridge.tvFrame.emit, on_thumb=lambda style, _shots: bridge.tvThumb.emit(style),
                    on_ready=lambda info: bridge.tvReady.emit(json.dumps(info, ensure_ascii=False)), on_problem=bridge.tvProblem.emit)
    engine.addImageProvider("tvpanel", create_panel_image_provider(player))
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
    engine.load(QUrl.fromLocalFile(str(qml.resolve())))
    roots = engine.rootObjects()
    if not roots:
        raise RuntimeError("Falha ao carregar a interface Qt Quick do SR Graphics Engine 2.")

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
    return int(app.exec())


def _qml_file_path(raw: str, suffix: str, QUrl) -> Path | None:
    text = str(raw or "").strip()
    if not text:
        return None
    url = QUrl(text)
    value = url.toLocalFile() if url.isLocalFile() else text
    if not value:
        return None
    path = Path(value).expanduser()
    if suffix and path.suffix.lower() != suffix.lower():
        path = path.with_suffix(suffix)
    return path.resolve()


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
        except Exception:
            pass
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


def _normalize_graphics_api(value: str) -> str:
    name = str(value or "auto").strip().lower()
    aliases = {
        "direct3d11": "d3d11",
        "direct3d12": "d3d12",
        "d3d": "d3d11",
        "gl": "opengl",
        "default": "auto",
    }
    name = aliases.get(name, name)
    if name not in GRAPHICS_API_CHOICES:
        raise ValueError(f"Backend gráfico inválido: {value}. Opções: {', '.join(GRAPHICS_API_CHOICES)}")
    return name


def _runtime_cache_dir(source: Path) -> Path:
    stat = source.stat()
    identity = f"{source.resolve()}:{stat.st_size}:{stat.st_mtime_ns}".encode("utf-8")
    digest = sha256(identity).hexdigest()[:20]
    root = Path.home() / ".srstudio5" / "runtime-g2" / digest
    root.mkdir(parents=True, exist_ok=True)
    return root


def _startup_status(context: GraphicsLaunchContext, gate: ProductionGateReport, requested_api: str) -> str:
    source = context.source.name if context.source else "Novo projeto"
    requested = "automático" if requested_api == "auto" else requested_api
    state = "pronto" if gate.ready else "em validação"
    return f"{source} · {state} · gate {gate.score}/100 · GPU {requested}"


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
