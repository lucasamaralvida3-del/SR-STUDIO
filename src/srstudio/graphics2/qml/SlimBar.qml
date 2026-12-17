import QtQuick
import QtQuick.Templates as T

// Barra de rolagem fina: a do Windows tem 17 px e cobria a borda direita dos cartões.
T.ScrollBar {
    id: bar
    implicitWidth: 9
    implicitHeight: 9
    padding: 2
    minimumSize: 0.08
    visible: policy !== T.ScrollBar.AlwaysOff && size < 1
    contentItem: Rectangle {
        implicitWidth: 5
        implicitHeight: 5
        radius: 2.5
        color: bar.pressed ? "#64748B" : bar.hovered ? "#94A3B8" : "#CBD5E1"
    }
}
