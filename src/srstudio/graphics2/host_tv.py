from __future__ import annotations

"""Aba TV.

A janela é montada em camadas (ver ``launch_qt_quick_editor``): cada arquivo acrescenta os seus comandos.
"""

import json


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
