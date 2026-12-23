import QtQuick
import QtQuick.Controls

// Botão de ícone das barras.
ToolButton {
    id: iconTool
    required property var host
    property string glyph: ""
    implicitWidth: 34
    implicitHeight: 32
    contentItem: Item {
        Image {
            anchors.centerIn: parent
            width: 19; height: 19
            source: "icons/" + parent.parent.glyph + ".png"
            sourceSize.width: 57; sourceSize.height: 57
            opacity: parent.parent.enabled ? 1 : .35
            scale: parent.parent.hovered ? 1.14 : 1
            Behavior on scale { NumberAnimation { duration: 110 } }
        }
    }
    background: Rectangle {
        radius: 8
        color: parent.highlighted ? host.uiColor("#E6ECFF", "auto") : parent.hovered ? host.uiColor("#EEF2FB", "auto") : "transparent"
        border.color: parent.highlighted ? "#2C4BFA" : "transparent"
    }
    ToolTip.visible: hovered && ToolTip.text !== ""
}
