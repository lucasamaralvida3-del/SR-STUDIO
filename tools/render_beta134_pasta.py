#!/usr/bin/env python3
"""Beta 1.34: qual jeito de abrir a janela de escolher pasta funciona no Windows."""
from __future__ import annotations

import ctypes
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_beta134_exportar import native_dialogs

QML = """
import QtQuick
import QtQuick.Window
import QtQuick.Dialogs
Window {
    id: w; width: 500; height: 300; visible: true
    property string folder: ""
    FolderDialog { id: a; objectName: "a"; title: "A" }
    FolderDialog { id: b; objectName: "b"; title: "B" }
    FolderDialog { id: c; objectName: "c"; title: "C"; currentFolder: w.folder }
    FileDialog { id: d; objectName: "d"; title: "D"; fileMode: FileDialog.SaveFile }
    function run(name) {
        if (name === "a sem pasta") a.open()
        if (name === "b com pasta") { b.currentFolder = folder; b.open() }
        if (name === "b de novo") { b.currentFolder = folder; b.open() }
        if (name === "a depois") { a.currentFolder = folder; a.open() }
        if (name === "c ligada") c.open()
        if (name === "d arquivo") { d.currentFile = folder + "/Encarte 1.png"; d.open() }
        if (name === "d pasta e arquivo") { d.currentFolder = folder; d.currentFile = folder + "/Encarte 2.png"; d.open() }
        return "a=" + a.visible + " b=" + b.visible + " c=" + c.visible + " d=" + d.visible + " | " + b.currentFolder
    }
}
"""


def main() -> None:
    from PySide6.QtCore import Q_ARG, Q_RETURN_ARG, QMetaObject, Qt, QUrl, qInstallMessageHandler
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlApplicationEngine
    qInstallMessageHandler(lambda _kind, _context, text: print("    Qt:", text, flush=True))
    app = QGuiApplication(["pasta"])
    engine = QQmlApplicationEngine()
    engine.loadData(QML.encode())
    window = engine.rootObjects()[0]
    folder = Path(tempfile.mkdtemp()) / "Encartes da loja"
    folder.mkdir()
    window.setProperty("folder", QUrl.fromLocalFile(str(folder)).toString())

    def settle(seconds: float) -> None:
        limit = time.time() + seconds
        while time.time() < limit:
            app.processEvents()
            time.sleep(.01)
    settle(1.5)
    for name in ("a sem pasta", "b com pasta", "b de novo", "a depois", "c ligada", "d arquivo", "d pasta e arquivo"):
        said = QMetaObject.invokeMethod(window, "run", Qt.DirectConnection, Q_RETURN_ARG("QVariant"), Q_ARG("QVariant", name))
        settle(2)
        found = native_dialogs()
        print(f"{name}: {found} | {said}", flush=True)
        if name == "d arquivo":
            from PIL import ImageGrab
            Path("review").mkdir(exist_ok=True)
            ImageGrab.grab().save("review/pasta-134-d.png")
        for handle, *_rest in found:
            ctypes.windll.user32.PostMessageW(ctypes.c_void_p(handle), 0x0111, 2, 0)
        settle(1)


if __name__ == "__main__":
    main()
