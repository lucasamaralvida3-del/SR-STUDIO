from __future__ import annotations

"""Abrir, importar, salvar, recuperar e ler PSD.

A janela é montada em camadas (ver ``launch_qt_quick_editor``): cada arquivo acrescenta os seus comandos.
"""

from pathlib import Path
import json
import threading

from srstudio.diagnostics.error_log import explain, note_error
from .host_common import _autosave_root, _snapshot_document, _document_digest, import_into_open_editor, _qml_file_path
from .model import GraphicsDocument
from .project_session import keep_link, replaced_flyer


def _remember_prices(rows: list[dict]) -> None:
    """O mesmo que a importação no SR Studio faz: sem isto, a oferta aberta só aqui não aparecia em "Ofertas anteriores"."""
    import sqlite3

    from srstudio.access import home
    from srstudio.core.models import Product, StudioProject
    from srstudio.products.database import ProductDatabase
    from srstudio.products.sync import ProductKnowledgeSync
    try:
        products = [Product.from_dict({key: value for key, value in row.items() if key in Product.__dataclass_fields__ and value is not None}) for row in rows]
        ProductKnowledgeSync(ProductDatabase(home() / "products.sqlite3")).sync_project(StudioProject(products=products))
    except (OSError, sqlite3.Error, ValueError, TypeError):
        note_error("Histórico de preços")


def _keep_sheet(path: Path, products: list) -> None:
    """A planilha aberta no Estúdio também vai para a estante e para o histórico de preço do SR Studio. Falhar aqui não atrapalha a importação."""
    from types import SimpleNamespace

    from srstudio.importers.shelf import SheetShelf, describe
    rows = [SimpleNamespace(campaign=str((row.get("metadata") or {}).get("section") or row.get("campaign") or ""), validity=str(row.get("validity") or ""))
            for row in products if isinstance(row, dict)]
    titles, validity = describe(rows)
    copies = [dict(row) for row in products if isinstance(row, dict)]

    def work() -> None:
        try:
            SheetShelf().keep(path, kind="flyer", titles=titles, validity=validity, products=len(rows))
        except (OSError, ValueError):
            pass
        _remember_prices(copies)
    threading.Thread(target=work, name="sr-guardar-planilha", daemon=True).start()


def file_slots(Base, host):
    from PySide6.QtCore import Slot, QUrl
    from .product_image_library import apply_stored_product_links
    from .legacy_image_bank_bridge import hydrate_legacy_bank
    session, router, context = host.session, host.router, host.context

    class FileSlots(Base):
        @Slot()
        def flushAutosave(self) -> None:
            self._autosave_timer.stop()
            snapshot = _snapshot_document(session)
            digest = _document_digest(snapshot)
            if digest == self._last_autosave_digest:
                if self._status.startswith("Falha ao guardar o encarte:"):
                    self.set_status("")  # já guardou depois da falha
                return
            try:
                path = self._autosave_manager.save(snapshot)
                self._last_autosave_digest = digest
                self._recovery_point = self._autosave_manager.latest(snapshot.id) or self._autosave_manager.latest_any()
                self._status = f"Encarte guardado."
            except Exception as exc:
                self._status = f"Falha ao guardar o encarte: {explain('Salvamento automático do Estúdio', exc)}"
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
                self._status = f"Não consegui recuperar o encarte: {explain('Recuperar encarte', exc)}"
                self.statusChanged.emit()
                return False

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
        def importSource(self, raw_source: str) -> None:
            """Import a catalog into this flyer, never replace it with a spreadsheet."""
            from PySide6.QtCore import QUrl
            path = _qml_file_path(raw_source, "", QUrl)
            if path is None or not path.is_file():
                self._status = "Arquivo de importação não encontrado."
                self.statusChanged.emit()
                return
            try:
                before = session.document
                if path.suffix.lower() == ".pptx":
                    self._keep_before_swap()
                result = import_into_open_editor(session, router, path)
                if not result.ok:
                    self._status = result.message or "Falha ao importar arquivo."
                    self.statusChanged.emit()
                    return
                if path.suffix.lower() in (".xlsx", ".xlsm"):
                    from srstudio.access import note
                    note("sheet_imported", path.name)
                    _keep_sheet(path, session.document.metadata.get("products") or [])
                apply_stored_product_links(session.document)
                hydrate_legacy_bank(session.document)
                if path.suffix.lower() == ".pptx":
                    # PPTX is an explicit new layout. The product catalog is
                    # retained by import_template_source; the session changed.
                    if host.home is not None:
                        keep_link(session.document, before)
                    context.document = session.document
                    context.source = path
                    self._reset_autosave_manager(path)
                    self._schedule_autosave()
                else:
                    # XLSX updates only products: preserve artwork, slot IDs,
                    # selection, project identity and existing autosave path.
                    self._schedule_autosave()
                self._status = result.message or f"Importado: {path.name}"
                self.statusChanged.emit()
                self._publish_scene()
                self._cut_catalog()
            except Exception as exc:
                self._status = f"Erro ao importar: {explain('Importar no Estúdio', exc)}"
                self.statusChanged.emit()

        def _keep_before_swap(self) -> None:
            """O encarte que vai sair da tela ganha um último ponto salvo; falhar aqui não impede a troca."""
            try:
                if any(page.nodes for page in session.document.pages):
                    self._autosave_manager.save(_snapshot_document(session))
            except (OSError, ValueError, RuntimeError):
                pass

        @Slot(str)
        def openScene(self, raw_source: str) -> None:
            """Continua um encarte guardado com Salvar."""
            source = _qml_file_path(raw_source, "", QUrl)
            if source is None or not source.is_file():
                self.set_status("Escolha um encarte salvo.")
                return
            self._open_flyer(source, source, f"Encarte aberto: {source.stem}")

        @Slot()
        def openPreviousFlyer(self) -> None:
            """O encarte de antes de a lista virar outra promoção. O que está na tela fica guardado no lugar dele: dá para ir e voltar."""
            if host.home is None or not replaced_flyer(host.home).is_file():
                self.set_status("Não há encarte anterior guardado.")
                return
            self._open_flyer(replaced_flyer(host.home), host.home, "Este é o encarte anterior. O outro ficou guardado no lugar dele.", swap=True)

        def _open_flyer(self, source: Path, address: Path, said: str, *, swap: bool = False) -> None:
            if self._busy:
                self.set_status("Aguarde a operação de arquivo atual terminar.")
                return
            try:
                from .fonts import register_qt_document_fonts
                from .package import load_package, save_package
                folder = _autosave_root(host.home or source) / "recovered-assets" / f"{source.stem[:40]}-{source.stat().st_mtime_ns:x}"
                opened = load_package(source, extract_assets_to=folder)
                before = session.document
                self._keep_before_swap()
                if swap:
                    if any(page.nodes for page in before.pages):
                        getattr(save_package, "direct", save_package)(_snapshot_document(session), source)  # sem o espelho no arquivo do projeto
                    else:
                        source.unlink(missing_ok=True)
                if host.home is not None:
                    keep_link(opened, before)
                else:
                    opened.id = GraphicsDocument().id  # não se confunde com o projeto de onde o arquivo saiu
                register_qt_document_fonts(opened)
                session.document = opened
                apply_stored_product_links(session.document)
                hydrate_legacy_bank(session.document)
                session.history.clear()
                session.clear_selection()
                context.document, context.source = opened, address
                self._reset_autosave_manager(address)
                self._schedule_autosave()
                self.set_status(said)
                self._publish_scene()
            except Exception as exc:
                self.set_status(f"Não consegui abrir o encarte: {explain('Abrir encarte salvo', exc)}")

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

    return FileSlots
