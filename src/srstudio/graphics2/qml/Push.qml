import QtQuick
import QtQuick.Controls.Basic as Basic

// Botão comum. O do Windows espreme o texto e ignora as cores do modo escuro.
Basic.Button {
    id: push
    leftPadding: 11; rightPadding: 11; topPadding: 5; bottomPadding: 5
    implicitHeight: Math.max(28, implicitContentHeight + topPadding + bottomPadding)
    opacity: enabled ? 1 : .5
    contentItem: Text {
        text: push.text
        font: push.font
        color: push.highlighted ? "#FFFFFF" : push.palette.buttonText
        horizontalAlignment: Text.AlignHCenter
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }
    background: Rectangle {
        implicitWidth: 40
        radius: 8
        color: push.highlighted ? (push.hovered || push.down ? "#1D39D6" : "#2C4BFA")
             : push.checked || push.down ? push.palette.midlight
             : push.hovered ? Qt.tint(push.palette.button, "#142C4BFA") : push.palette.button
        border.width: push.visualFocus ? 2 : 1
        border.color: push.visualFocus ? "#2C4BFA" : push.highlighted ? "transparent" : push.palette.midlight
    }
}
