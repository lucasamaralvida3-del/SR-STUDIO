import QtQuick
import QtQuick.Controls.Basic as Basic

// Campo de escrever. O do Windows encosta a letra na borda e ignora as cores do modo escuro.
Basic.TextField {
    id: field
    leftPadding: 9; rightPadding: 9; topPadding: 5; bottomPadding: 5
    implicitHeight: Math.max(28, contentHeight + topPadding + bottomPadding)
    verticalAlignment: TextInput.AlignVCenter
    selectByMouse: true
    color: palette.text
    placeholderTextColor: palette.placeholderText
    selectionColor: palette.highlight
    selectedTextColor: palette.highlightedText
    background: Rectangle {
        implicitWidth: 120
        radius: 7
        color: field.palette.base
        opacity: field.enabled ? 1 : .55
        border.width: field.activeFocus ? 2 : 1
        border.color: field.activeFocus ? "#2C4BFA" : field.palette.mid
    }
}
