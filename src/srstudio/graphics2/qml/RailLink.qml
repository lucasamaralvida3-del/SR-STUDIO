import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Atalho no pé da barra lateral.
Rectangle {
    id: link
    required property var host
    property string label: ""
    property string hint: ""
    property bool on: false
    signal clicked()
    Layout.alignment: Qt.AlignHCenter
    Layout.preferredWidth: 59; Layout.preferredHeight: 30
    radius: 8
    color: linkMouse.containsMouse ? host.uiColor("#E8EEFF", "auto") : on ? host.uiColor("#EEF1FF", "auto") : "transparent"
    Label { anchors.centerIn: parent; text: link.label; font.pixelSize: 11; font.bold: true; color: host.uiColor("#2954F9", "auto") }
    MouseArea { id: linkMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: link.clicked() }
    ToolTip.visible: linkMouse.containsMouse; ToolTip.delay: 400; ToolTip.text: hint
}
