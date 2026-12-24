import QtQuick
import QtQuick.Controls.Basic as Basic

// Lista de escolher, no mesmo desenho dos campos.
Basic.ComboBox {
    id: choice
    implicitHeight: 28
    leftPadding: 9; rightPadding: 9
    spacing: 4
    contentItem: Text {
        text: choice.displayText
        font: choice.font
        color: choice.palette.text
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
        rightPadding: 16
    }
    indicator: Text {
        x: choice.width - width - 9
        y: (choice.height - height) / 2 - 2
        text: "⌄"
        font.pixelSize: 15
        color: choice.palette.placeholderText
    }
    background: Rectangle {
        implicitWidth: 100
        radius: 7
        color: choice.palette.base
        opacity: choice.enabled ? 1 : .55
        border.width: choice.visualFocus ? 2 : 1
        border.color: choice.visualFocus || choice.down ? "#2C4BFA" : choice.palette.mid
    }
}
