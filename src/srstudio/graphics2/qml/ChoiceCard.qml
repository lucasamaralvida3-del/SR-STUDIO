import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Cartão de escolha da janela Exportar.
Rectangle {
    // Uma opção de uma escolha: a marcada fica com a cor cheia na borda.
    id: choice
    required property var host
    property string title: ""
    property string detail: ""
    property bool chosen: false
    property color tone: "#EA580C"
    signal clicked()
    Layout.fillWidth: true
    Layout.fillHeight: true
    Layout.preferredWidth: 10
    implicitHeight: choiceText.implicitHeight + 20
    radius: 10
    color: chosen ? Qt.rgba(tone.r, tone.g, tone.b, host.darkMode ? .22 : .09)
                  : choiceMouse.containsMouse ? host.uiColor("#F1F4FF", "auto") : host.uiColor("#FFFFFF", "auto")
    border.width: chosen ? 2 : 1
    border.color: chosen ? tone : host.uiColor("#CFD9EA", "border")
    Behavior on color { ColorAnimation { duration: 120 } }
    ColumnLayout {
        id: choiceText
        anchors.left: parent.left; anchors.right: parent.right
        anchors.verticalCenter: parent.verticalCenter
        anchors.margins: 10
        spacing: 2
        Label { Layout.fillWidth: true; text: choice.title; font.bold: true; font.pixelSize: 13; elide: Text.ElideRight
                color: choice.chosen && !host.darkMode ? Qt.darker(choice.tone, 1.15) : host.uiColor("#152033", "auto") }
        Label { Layout.fillWidth: true; visible: text !== ""; text: choice.detail; font.pixelSize: 11; wrapMode: Text.WordWrap
                color: host.uiColor("#5B6E96", "auto") }
    }
    MouseArea { id: choiceMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: choice.clicked() }
}
