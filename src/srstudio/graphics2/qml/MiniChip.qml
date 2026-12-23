import QtQuick
import QtQuick.Controls

// Etiqueta pequena de situação.
Rectangle {
    // Botão pequeno com palavra: quem abre pela primeira vez sabe o que ele faz.
    id: chip
    required property var host
    property string label: ""
    property string hint: ""
    property bool on: false
    property color tone: "#2C4BFA"
    signal clicked()
    implicitWidth: chipText.implicitWidth + 16
    implicitHeight: 25
    radius: 7
    opacity: enabled ? 1 : .45
    color: on ? tone : chipMouse.containsMouse ? Qt.rgba(tone.r, tone.g, tone.b, .20) : Qt.rgba(tone.r, tone.g, tone.b, .10)
    Label { id: chipText; anchors.centerIn: parent; text: chip.label; font.pixelSize: 11; font.bold: true
            color: chip.on ? "white" : host.darkMode ? Qt.lighter(chip.tone, 1.5) : chip.tone }
    MouseArea { id: chipMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: chip.clicked() }
    ToolTip.visible: hint !== "" && chipMouse.containsMouse
    ToolTip.delay: 500
    ToolTip.text: hint
}
