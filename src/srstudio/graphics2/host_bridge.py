from __future__ import annotations

"""Base da conversa entre a tela (QML) e o encarte: sinais, cena, situação, tema e salvamento automático.

A janela é montada em camadas (ver ``launch_qt_quick_editor``): cada arquivo acrescenta os seus comandos.
"""

from pathlib import Path
from typing import Callable
import json
import os
import threading

from srstudio.diagnostics.error_log import explain
from .autosave import AutosaveManager
from .host_common import build_editor_diagnostics, prepare_qml_payload, _Canceled, _snapshot_document, _document_digest, _note_flyer, _remember_flyer, _autosave_root, _startup_status, AUTOSAVE_DELAY_MS
from .model import GraphicsDocument
from .picked_photos import bring_back
from .project_session import replaced_flyer
from .qt_image_provider import inject_preview_image_urls
from .scene_update import scene_json


def bridge_core(Base, host):
    from PySide6.QtCore import Property, QTimer, QSettings, Signal, Slot
    from srstudio.app.ui_theme import color_for_theme, normalized_theme
    from srstudio.settings.store import SettingsStore
    session, router, context, gate, requested_api, preview_provider, photo_sync, scene_updates = host.session, host.router, host.context, host.gate, host.requested_api, host.preview_provider, host.photo_sync, host.scene_updates

    class SceneBridge(Base):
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
        cutoutDone = Signal(str)
        cutoutFound = Signal(str)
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
            self._photos_told: tuple[int, ...] | None = None
            self._ui_theme_timer.timeout.connect(self._sync_chosen_photos)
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
            self._saved_digest = ""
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
            self._last_video = ""  # para "Mandar para as TVs"
            self.autosaveDone.connect(self._finish_autosave)
            self.backgroundRemovalDone.connect(self._finish_background_removal)
            self.productImageDone.connect(self._finish_product_image)
            self.productImagesBatchDone.connect(self._finish_product_images_batch)
            self.historicalImageBankDone.connect(self._finish_historical_bank_import)
            from .cutout_queue import CutoutQueue
            self._cutouts = CutoutQueue(lambda answer: self.cutoutDone.emit(json.dumps(answer, ensure_ascii=False)))
            from .photo_clearance import PhotosAhead
            self._photos_ahead = PhotosAhead()
            self._cut_after: dict[str, object] = {}  # a foto da oferta que entrou -> o passo do Ctrl+Z que a pôs
            self._ready_cutouts: list[list[str]] = []  # recortadas esperando o grupo encher
            self.cutoutDone.connect(self._finish_cutout)
            self.cutoutFound.connect(self._queue_cutouts)
            self._bg_running = False
            self._psd_running = False
            self._alive = QTimer(self)  # as fotos deste encarte estão em uso: a limpeza não pode levar a pasta
            self._alive.setInterval(6 * 3600 * 1000)
            self._alive.timeout.connect(self._mark_alive)
            self._alive.start()
            self._mark_alive()
            self.psdReady.connect(self._finish_psd)
            self._slot_previews_json: str | None = None
            self._tutorial_people, self._tutorial_person = None, ""
            # Vários painéis leem a mesma cena a cada mudança: ela é montada uma vez só.
            self._scene_json_cache: str | None = None
            self._scene_update_cache: str | None = None
            self._image_bank_cache_key = None
            self._image_bank_cache = None

        def _mark_alive(self) -> None:
            try:
                if context.cache_dir is not None:
                    os.utime(context.cache_dir)
            except OSError:
                pass

        @Property(str, notify=uiThemeChanged)
        def uiTheme(self) -> str:
            return self._ui_theme

        @Slot(str)
        def setUiTheme(self, value: str) -> None:
            chosen = normalized_theme(value)
            if chosen == self._ui_theme:
                return
            self._ui_theme_settings = self._ui_theme_store.update(theme=chosen)
            self._ui_theme = chosen
            self.uiThemeChanged.emit()

        def _sync_ui_theme(self) -> None:
            settings = self._ui_theme_store.load()
            chosen = normalized_theme(settings.theme)
            if chosen != self._ui_theme:
                self._ui_theme_settings = settings
                self._ui_theme = chosen
                self.uiThemeChanged.emit()

        def _sync_chosen_photos(self) -> None:
            """Foto trocada na Biblioteca do SR Studio: o encarte parado na tela só percebia no clique seguinte."""
            if self._busy or self._tv_open or self._ready_cutouts or self._cutouts.waiting:
                return  # os recortes em andamento também gravam o registro, e entram em grupos
            stamp = photo_sync.new_choices()
            if stamp is None or stamp == self._photos_told:
                return
            self._photos_told = stamp  # um aviso por mudança, mesmo se a tela não ler
            self._publish_scene()
            self._schedule_autosave()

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

        @Property(bool, constant=True)
        def advancedTools(self) -> bool:
            """Quem usa todo dia pode deixar Slots, Camadas, réguas e grade à vista."""
            return str(QSettings("SRStudio", "GraphicsEditor").value("advancedTools", "false")).lower() == "true"

        @Slot(bool)
        def saveAdvancedTools(self, value: bool) -> None:
            QSettings("SRStudio", "GraphicsEditor").setValue("advancedTools", "true" if value else "false")

        tutorialChanged = Signal()

        @Property(bool, notify=tutorialChanged)
        def tutorialPending(self) -> bool:
            """A pessoa que entrou ainda não viu o tutorial do Estúdio neste PC."""
            if self._tutorial_people is None:
                from srstudio import access
                from srstudio.tutorial_seen import SeenTutorial
                person = access.current()
                self._tutorial_person = person.username if person else ""
                self._tutorial_people = SeenTutorial(access.Door(), key="studio") if person else False
            return bool(self._tutorial_people) and self._tutorial_people.pending(self._tutorial_person)

        @Slot()
        def tutorialSeen(self) -> None:
            if self.tutorialPending:
                self._tutorial_people.done(self._tutorial_person)
                self.tutorialChanged.emit()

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
                    self._status = f"Prévias dos espaços: {explain('Prévias dos espaços', exc)}"
            return self._slot_previews_json

        def _publish_scene(self, update: str = "") -> None:
            """Limpa antes de avisar: o QML recebe o sinal antes de qualquer função Python ligada a ele.

            Com a aba TV aberta o encarte está escondido atrás dela. Redesenhá-lo a cada escolha
            travava a tela; ele é atualizado uma vez só, quando a pessoa sai da aba.
            ``update``: o que mudou, quando quem chama já sabe; senão a tela pede e a diferença é calculada.
            """
            self._scene_json_cache = None
            self._scene_update_cache = update or None
            if self._tv_open:
                session.fresh = None
                self._scene_stale = True
                self.tvChanged.emit()
            else:
                self._scene_stale = False
                self.sceneChanged.emit()

        def _publish_result(self, name: str, ok: bool, changed: bool) -> None:
            """Escolher um item não muda o encarte: a tela recebe só a seleção nova.

            Refazer e reler o encarte inteiro a cada clique era o que deixava a seleção pesada.
            """
            if name == "select_page" and ok and not changed and not self._tv_open:
                # Trocar de página também não: as peças de todas elas já estão na tela.
                self._publish_scene(scene_updates.turn_page(session.document.active_page_id, {
                    "selection": [], "anchor_id": "", "campaign": dict(session.page.metadata),
                    "recovery_available": self._recovery_point is not None}))
                return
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
                payload = self._scene_payload(diagnostics=False)
                payload["editor"].pop("item_slots", None)  # a janela não usa, e a lista inteira mudava a cada movimento
                self._scene_update_cache = scene_updates.pack(prepare_qml_payload(payload))
            return self._scene_update_cache

        def _build_scene_json(self) -> str:
            return scene_json(prepare_qml_payload(self._scene_payload()))

        def _scene_payload(self, *, diagnostics: bool = True) -> dict:
            preview_provider.sync_document(session.document)
            # Rehydrate after spreadsheet/catalog imports, without serializing
            # image bytes into the scene or mutating project image ownership.
            products = [item for item in session.document.metadata.get("products") or [] if isinstance(item, dict)]
            from .offer_photos import follow, paths
            known = paths(session.document)
            before = {str(item.get("image_path") or "") for item in products}
            if photo_sync.run(session.document):
                if not session.history.can_redo:  # quem acabou de desfazer ainda pode refazer
                    follow(session, known)
                session.fresh = None
                # Foto que acabou de chegar da biblioteca ou do banco para este encarte.
                self._cut_catalog({str(item.get("image_path") or "") for item in products} - before)
            self._photos_ahead.ask(str(item.get("image_path") or "") for item in products)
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
                _autosave_root(host.home or source),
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
                    self.autosaveDone.emit(False, explain("Salvamento automático do Estúdio", exc), digest)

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
                self._status = f"Falha no salvamento automático: {detail}"
                self.statusChanged.emit()
            if had_point != (self._recovery_point is not None):
                self._publish_scene()  # o autosave não muda o encarte: só o aviso de recuperação depende dele
            if self._autosave_pending:
                self._autosave_timer.start(250)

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
            bring_back(snapshot)
            self._busy = True
            self._cancel_job.clear()
            self._can_cancel = kind == "video"
            host.player.rest(True)
            labels = {"save": "Salvando projeto", "pdf": "Exportando PDF", "png": "Exportando imagem",
                      "images": "Exportando as páginas em", "psd": "Exportando o PSD com camadas", "app": "Preparando para o celular", "video": "Gerando o vídeo", "tvs": "Mandando para as TVs"}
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
                    if kind == "save":
                        self._saved_digest = _document_digest(snapshot)
                    if kind in ("pdf", "images", "app", "video"):
                        _remember_flyer(snapshot, kind, message.partition("\n")[2] or ("" if kind == "app" else str(target.parent)))
                    if kind != "save":
                        _note_flyer(snapshot, kind)
                    self.fileJobDone.emit(True, kind, str(target), message)
                except _Canceled:
                    self.fileJobDone.emit(False, kind, str(target), "Gravação cancelada. Nenhum arquivo foi criado.")
                except Exception as exc:
                    self.fileJobDone.emit(False, kind, str(target), explain("Exportar do Estúdio", exc))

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
            host.player.rest(False)
            if ok and kind == "save":
                context.source = Path(target)
                self._reset_autosave_manager(context.source)
                self._last_autosave_digest = self._saved_digest  # igual ao arquivo que acabou de ser salvo: não precisa de outra cópia
                self._schedule_autosave()
            if ok and kind != "app":
                QSettings("SRStudio", "GraphicsEditor").setValue("saveFolder", str(target if kind == "images" else Path(target).parent))
            if ok and kind in ("pdf", "png", "images", "video", "psd"):
                # "images" devolve a pasta nova junto com o aviso.
                message, _, folder = message.partition("\n")
                self._last_export = folder or str(Path(target).parent)
                if kind == "video":
                    self._last_video = target
            self._status = message if ok else f"Falha: {message}"
            if not ok and kind in ("app", "video", "tvs"):
                self._status = f"TVs: {message}" if kind == "tvs" else message
            self.statusChanged.emit()
            self._publish_scene()

        def _show_file_progress(self, message: str) -> None:
            if self._busy and not self._cancel_job.is_set():
                self._status = message
                self.statusChanged.emit()

        @Property(str, notify=statusChanged)
        def lastExportFolder(self) -> str:
            return self._last_export

        @Property(str, constant=True)
        def exportChoiceJson(self) -> str:
            """Formato, páginas e qualidade usados da última vez."""
            return str(QSettings("SRStudio", "GraphicsEditor").value("exportChoice", "") or "{}")

        psdReady = Signal(str, str)

        @Property(bool, notify=sceneChanged)
        def hasPreviousFlyer(self) -> bool:
            return host.home is not None and replaced_flyer(host.home).is_file()

        @Property(str, notify=sceneChanged)
        def videoName(self) -> str:
            from .video_export import video_name
            return video_name(session.document)

        @Property(bool, notify=statusChanged)
        def tvGpu(self) -> bool:
            return str(QSettings("SRStudio", "GraphicsEditor").value("tvGpu", "true")).lower() != "false"

        @Property(bool, notify=statusChanged)
        def tvDetail(self) -> bool:
            return str(QSettings("SRStudio", "GraphicsEditor").value("tvDetail", "false")).lower() == "true"

        @Slot(str, result=str)
        def wallVideoName(self, style: str) -> str:
            from .wall_video import wall_video_name
            return wall_video_name(session.document, style)

    return SceneBridge
