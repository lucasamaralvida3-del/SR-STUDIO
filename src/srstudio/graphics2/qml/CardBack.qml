import QtQuick

// Fundo de uma janela do Estúdio.
Rectangle {
    required property var host
    radius: 14
    color: host.uiColor("#FFFFFF", "auto")
    border.color: host.uiColor("#CFD9EA", "border")
}
