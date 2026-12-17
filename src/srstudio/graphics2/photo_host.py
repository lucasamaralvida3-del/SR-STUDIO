"""Liga a janela "Editar foto" (QML) à mesa de edição. Todo o trabalho pesado fica fora da linha da tela."""
from __future__ import annotations

import json
import threading
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import photo_engine
from .photo_desk import PRESETS, TONES, PhotoDesk

VIEW, LIVE = 1600, 900  # lado maior mostrado; menor enquanto o controle é arrastado
PROVIDER = "photodesk"
# Ações que a tela pode pedir: nome -> (argumentos aceitos, o que aparece enquanto roda)
ACTIONS: dict[str, tuple[tuple[str, ...], str]] = {
    "select_brush": (("points", "size", "mode"), "Selecionando…"), "select_box": (("x0", "y0", "x1", "y1", "mode"), "Procurando o objeto…"),
    "select_lasso": (("points", "mode"), "Selecionando…"), "select_subject": ((), "Procurando o produto…"), "select_invert": ((), ""), "select_none": ((), ""),
    "select_edge": (("smooth", "grow"), ""), "fill": ((), "Apagando e completando o fundo…"), "heal": (("points", "size"), "Apagando…"),
    "stamp": (("points", "size", "dx", "dy", "soft"), ""), "erase": (("points", "size", "soft"), ""), "restore": (("points", "size", "soft"), ""),
    "keep": ((), ""), "cut": ((), ""), "crop": (("x0", "y0", "x1", "y1"), ""), "turn": (("right",), ""), "flip": ((), ""), "straighten": (("degrees",), ""),
    "preset": (("name",), ""), "tone_here": ((), ""), "back_to_start": ((), ""), "undo": ((), ""), "redo": ((), ""),
}


class PhotoWorker:
    """Uma fila e uma linha: as ações acontecem na ordem em que foram pedidas. Sem Qt, para poder testar."""

    def __init__(self, on_state: Callable[[dict[str, Any]], None], on_saved: Callable[[str, bool], None]) -> None:
        self.on_state, self.on_saved = on_state, on_saved
        self.desk: PhotoDesk | None = None
        self.pictures: dict[str, Any] = {}
        self.serial = 0
        self._jobs: deque[tuple[str, dict[str, Any]]] = deque()
        self._turn = threading.Condition()
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None
        self._busy, self._share = "", 0.0

    def ask(self, name: str, /, **values: Any) -> None:
        with self._turn:
            if name == "tone_live" and self._jobs and self._jobs[-1][0] == "tone_live":
                self._jobs.pop()  # só o último lugar do controle interessa
            if name in ("open", "close"):
                self._jobs.clear()
            self._jobs.append((name, values))
            if self._thread is None:
                self._thread = threading.Thread(target=self._loop, name="sr-foto", daemon=True)
                self._thread.start()
            self._turn.notify_all()

    def cancel(self) -> None:
        self._cancel.set()

    def _progress(self, share: float) -> bool:
        if share - self._share >= .05:
            self._share = share
            self.on_state({"busy": self._busy, "share": round(share, 2)})
        return not self._cancel.is_set()

    def _loop(self) -> None:
        while True:
            with self._turn:
                while not self._jobs:
                    self._turn.wait()
                name, values = self._jobs.popleft()
            self._cancel.clear()
            message = ""
            try:
                message = self._run(name, values)
            except (ValueError, photo_engine.EngineMissing, photo_engine.Cancelled) as exc:
                message = str(exc)
            except Exception as exc:  # noqa: BLE001 - a janela mostra o erro e continua aberta
                message = f"Não deu certo ({type(exc).__name__}). A foto continua como estava."
            if name != "close":
                self._show(message, live=name == "tone_live")

    def _run(self, name: str, values: dict[str, Any]) -> str:
        if name == "open":
            self._busy = "Abrindo a foto…"
            self.on_state({"busy": self._busy, "share": 0})
            self.desk = None
            self.desk = PhotoDesk(Path(values["path"]), original=values.get("original"), progress=self._progress)
            self.pictures = {"original": self.desk.original_picture(VIEW)}
            return ""
        if name == "close":
            self.desk, self.pictures = None, {}
            return ""
        if self.desk is None:
            return ""
        if name == "save":
            self._busy = "Salvando a foto…"
            self.on_state({"busy": self._busy, "share": 0})
            self.on_saved(str(self.desk.save()), bool(values.get("bank")))
            return ""
        if name in ("tone", "tone_live", "tone_done"):
            self.desk.tone({key: value for key, value in values.items() if key in TONES}, keep_step=name == "tone")
            return ""
        if name == "tone_start":  # guarda como estava antes de a pessoa começar a arrastar
            self.desk.tone(self.desk.state.tone)
            return ""
        accepted, words = ACTIONS[name]
        self._busy, self._share = words, 0.0
        if words:
            self.on_state({"busy": words, "share": 0})
        result = getattr(self.desk, name)(**{key: values[key] for key in accepted if key in values})
        return f"{'Desfeito' if name == 'undo' else 'Refeito'}: {result}" if name in ("undo", "redo") and result else ""

    def _show(self, message: str, live: bool = False) -> None:
        self._busy = ""
        desk = self.desk
        if desk is None:
            self.on_state({"open": False, "busy": "", "message": message})
            return
        self.serial += 1
        # Troca o dicionário inteiro: a tela pode estar lendo o anterior.
        self.pictures = {**self.pictures, "view": desk.picture(LIVE if live else VIEW), "marks": desk.marks(VIEW)}
        self.on_state({
            "open": True, "busy": "", "share": 0, "message": message, "serial": self.serial, "width": desk.size[0], "height": desk.size[1], "tone": {key: desk.state.tone.get(key, 0) for key in TONES},
            "selected": desk.state.selection is not None, "can_undo": bool(desk.past), "can_redo": bool(desk.future), "changed": desk.changed, "undo": desk.past[-1][0] if desk.past else "",
        })


def create_photo_bridge(*, source_of: Callable[[str], dict[str, str]], apply: Callable[[str, str, str, bool], str], parent=None):
    """``source_of(node_id)`` diz que foto abrir; ``apply(node_id, foto, original, guardar_no_banco)`` põe no encarte."""
    from PySide6.QtCore import Property, QObject, Signal, Slot

    class PhotoBridge(QObject):
        stateChanged = Signal(str)
        savedFile = Signal(str, bool)
        closed = Signal(str)

        def __init__(self) -> None:
            super().__init__(parent)
            self._node, self._original = "", ""
            self.worker = PhotoWorker(lambda state: self.stateChanged.emit(json.dumps(state, ensure_ascii=False)), lambda path, bank: self.savedFile.emit(path, bank))
            self.savedFile.connect(self._apply)

        @Property(bool, constant=True)
        def smart(self) -> bool:
            """A seleção inteligente e o apagar dependem do motor de foto."""
            return photo_engine.available()

        @Property(str, constant=True)
        def presetsJson(self) -> str:
            return json.dumps([{"id": key, "label": label} for key, (label, _values) in PRESETS.items()], ensure_ascii=False)

        @Slot(str, result=str)
        def open(self, node_id: str) -> str:
            """Vazio se abriu; senão, o motivo."""
            try:
                found = source_of(str(node_id))
            except ValueError as exc:
                return str(exc)
            self._node, self._original = str(node_id), found.get("original") or found["path"]
            self.worker.ask("open", path=found["path"], original=self._original)
            return ""

        @Slot(str, str)
        def act(self, name: str, raw: str) -> None:
            values = json.loads(raw or "{}")
            if name in ACTIONS or name in ("tone", "tone_live", "tone_done", "tone_start"):
                self.worker.ask(name, **values)

        @Slot()
        def cancel(self) -> None:
            self.worker.cancel()

        @Slot(bool)
        def use(self, bank: bool) -> None:
            self.worker.ask("save", bank=bank)

        @Slot()
        def close(self) -> None:
            self.worker.cancel()
            self.worker.ask("close")
            self.closed.emit("")

        @Slot(str, bool)
        def _apply(self, path: str, bank: bool) -> None:
            try:
                message = apply(self._node, path, self._original, bank)
            except ValueError as exc:
                self.stateChanged.emit(json.dumps({"message": str(exc)}, ensure_ascii=False))
                return
            self.worker.ask("close")
            self.closed.emit(message)

    return PhotoBridge()


def create_photo_provider(bridge):
    from PySide6.QtGui import QImage
    from PySide6.QtQuick import QQuickImageProvider
    image_type = getattr(getattr(QQuickImageProvider, "ImageType", QQuickImageProvider), "Image")

    class PhotoProvider(QQuickImageProvider):
        def __init__(self) -> None:
            super().__init__(image_type)

        def requestImage(self, image_id, size, requested_size):  # noqa: N802 - contrato Qt
            del size, requested_size
            picture = bridge.worker.pictures.get(str(image_id or "").split("/")[0])
            if picture is None:
                blank = QImage(2, 2, QImage.Format.Format_RGBA8888)
                blank.fill(0)
                return blank
            return QImage(picture.tobytes(), picture.width, picture.height, picture.width * 4, QImage.Format.Format_RGBA8888).copy()

    return PhotoProvider()


__all__ = ["ACTIONS", "PROVIDER", "PhotoWorker", "create_photo_bridge", "create_photo_provider"]
