import QtQuick
import QtQuick.Controls

// Botão da barra rápida que acompanha o item selecionado.
Rectangle {
    id: quick
    required property var host
    property string label: ""
    property string hint: ""
    property bool strong: false
    signal clicked()
    implicitWidth: quickLabel.implicitWidth + 16
    implicitHeight: 28
    radius: 6
    color: quickMouse.containsMouse ? host.uiColor("#E8EEFF", "auto") : "transparent"
    Label {
        id: quickLabel
        anchors.centerIn: parent
        text: quick.label
        font.pixelSize: 12
        font.bold: quick.strong
        color: host.uiColor("#1C2B4D", "auto")
    }
    MouseArea {
        id: quickMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: quick.clicked()
    }
    ToolTip.visible: hint !== "" && quickMouse.containsMouse
    ToolTip.delay: 500
    ToolTip.text: hint
}
