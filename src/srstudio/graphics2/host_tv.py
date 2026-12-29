from __future__ import annotations

"""Aba TV.

A janela é montada em camadas (ver ``launch_qt_quick_editor``): cada arquivo acrescenta os seus comandos.
"""

import json
from datetime import date
from pathlib import Path

DATA = Path.home() / ".srstudio5"  # o mesmo lugar do programa principal


def tv_slots(Base, host):
    from PySide6.QtCore import Property, QSettings, Slot
    session = host.session

    class TvSlots(Base):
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
                host.player.load(session.document.to_dict())

        @Slot(str)
        def tvShelf(self, name: str) -> None:
            host.player.choose_shelf(name)

        @Slot(str, int)
        def tvShow(self, mode: str, screen: int) -> None:
            host.player.show(mode, screen)

        @Slot(bool)
        def tvPlay(self, on: bool) -> None:
            host.player.play(on)

        @Slot(float)
        def tvSeek(self, seconds: float) -> None:
            host.player.seek(seconds)

        @Slot()
        def tvHide(self) -> None:
            host.player.hide()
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

        # ---- Mandar para as TVs do meio (Beta 2.0) --------------------------
        @Slot(result=str)
        def tvSendJson(self) -> str:
            """O vídeo que acabou de ser gerado e até que dia ele fica, tirado da validade do encarte."""
            from srstudio.products.ciss import CissLink
            from srstudio.products.tv_site import default_until

            from .reference_flyers import sheet_validity
            shown = next((str(page.metadata["campaign_date_display"]) for page in session.document.pages if page.metadata.get("campaign_date_display")), "")
            until = default_until(shown or str(sheet_validity(session.document) or ""))
            video = Path(self._last_video) if self._last_video else None
            return json.dumps({"video": video.name if video is not None and video.is_file() else "", "ready": CissLink(DATA / "ciss.json").ready(),
                               "until": f"{until:%d/%m/%Y}"})

        @Slot(str, result=str)
        def sendToTvs(self, until: str) -> str:
            """Manda o vídeo. Devolve o que falta corrigir; vazio quando o envio começou."""
            from srstudio.core.promo_dates import find_period
            from srstudio.products.ciss import CissLink
            from srstudio.products.tv_site import TvSite

            from .export_center import flyer_title
            found, link = find_period(f"DIA {until.strip()}") if until.strip() else None, CissLink(DATA / "ciss.json")
            if found is None:
                return "Escreva o dia assim: 31/12/2026."
            if found.end < date.today():
                return "Esta data já passou."
            if not link.ready():
                return "No SR Studio, entre no CISS (aba Verduras, Atualizar do CISS) e clique aqui de novo."
            title = flyer_title(session.document)

            def task(_snapshot, video: Path) -> str:
                TvSite(link, DATA / "tvs.json").send(video, title, found.end, lambda done: self.fileJobProgress.emit(f"Mandando para as TVs · {done}%"))
                return f"Vídeo nas TVs do meio até {found.end:%d/%m}. Ele sai sozinho no dia seguinte, quando o SR Studio entrar no CISS."
            self._start_file_job("tvs", Path(self._last_video), task)
            return ""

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

    return TvSlots
