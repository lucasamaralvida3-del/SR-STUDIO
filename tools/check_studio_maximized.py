#!/usr/bin/env python3
"""Confere que a propriedade usada pelo Estúdio de Encartes abre uma janela Qt já maximizada."""
import sys

from PySide6.QtCore import QTimer
from PySide6.QtGui import QGuiApplication, QWindow
from PySide6.QtQml import QQmlApplicationEngine

app = QGuiApplication(sys.argv)
engine = QQmlApplicationEngine()
engine.setInitialProperties({"visibility": QWindow.Visibility.Maximized})
engine.loadData(b"import QtQuick\nimport QtQuick.Controls\nApplicationWindow { width: 900; height: 600; minimumWidth: 700; visible: true }")
window = engine.rootObjects()[0]
seen = []
QTimer.singleShot(1500, lambda: (seen.append(window.visibility()), app.quit()))  # ao sair, o Qt esconde a janela
app.exec()
print("plataforma", app.platformName(), "| estado", seen, "| tamanho", window.width(), window.height(), "| tela", app.primaryScreen().availableGeometry())
raise SystemExit(0 if seen == [QWindow.Visibility.Maximized] else 1)
