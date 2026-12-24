from __future__ import annotations

"""PDF, imagem, PSD, vídeo, painel e envio para o celular.

A janela é montada em camadas (ver ``launch_qt_quick_editor``): cada arquivo acrescenta os seus comandos.
"""

from pathlib import Path

from .host_common import _require_reference_prices, _qml_file_path
from .model import GraphicsDocument


def save_folder(settings) -> Path:
    """A última pasta usada; se ela sumiu (pendrive tirado), Documentos."""
    from PySide6.QtCore import QStandardPaths
    last = str(settings("SRStudio", "GraphicsEditor").value("saveFolder", "") or "")
    if last and Path(last).is_dir():
        return Path(last)
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation) or Path.home())


def export_slots(Base, host):
    from PySide6.QtCore import QSettings, Slot, QUrl
    session = host.session

    class ExportSlots(Base):
        @Slot()
        def openLastExport(self) -> None:
            from PySide6.QtGui import QDesktopServices
            if not self._last_export or not QDesktopServices.openUrl(QUrl.fromLocalFile(self._last_export)):
                self._status = "Não foi possível abrir a pasta da exportação."
                self.statusChanged.emit()

        @Slot(str, result=str)
        def suggestedFile(self, kind: str) -> str:
            """Nome pronto na janela de salvar, na pasta usada da última vez."""
            from .export_center import flyer_title
            from .video_export import video_name
            from .wall_video import wall_video_name
            videos = {"video": lambda: video_name(session.document), "wall": lambda: wall_video_name(session.document, "")}
            if kind in videos:
                return QUrl.fromLocalFile(str(save_folder(QSettings) / videos[kind]())).toString()
            page = [session.document.pages.index(session.page)] if kind in ("png", "jpg", "psd") else None
            name = flyer_title(session.document, page)
            source = host.context.source
            if kind == "srscene" and source is not None and source.suffix.lower() == ".srscene" and source != host.home:
                return QUrl.fromLocalFile(str(source)).toString()  # salvar de novo o mesmo encarte
            return QUrl.fromLocalFile(str(save_folder(QSettings) / f"{name}.{kind}")).toString()

        @Slot(result=str)
        def suggestedFolder(self) -> str:
            return QUrl.fromLocalFile(str(save_folder(QSettings))).toString()

        @Slot(str)
        def saveExportChoice(self, raw: str) -> None:
            QSettings("SRStudio", "GraphicsEditor").setValue("exportChoice", str(raw)[:400])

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

    return ExportSlots
