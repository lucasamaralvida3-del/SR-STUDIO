import QtQuick
import QtQuick.Controls

// Título de uma janela do Estúdio.
Item {
    required property var host
    required property string text
    implicitHeight: 52
    Label {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; leftMargin: 20; rightMargin: 20; bottomMargin: 8 }
        text: parent.text
        elide: Text.ElideRight
        font.pixelSize: 18
        font.bold: true
        color: parent.host.uiColor("#152033", "auto")
    }
}
