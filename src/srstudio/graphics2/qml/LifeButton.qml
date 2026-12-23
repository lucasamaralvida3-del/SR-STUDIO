import QtQuick
import QtQuick.Controls

// Cor viva, ícone e resposta ao passar e clicar.
Rectangle {
    // Botão principal: cor viva, ícone e resposta ao passar e clicar.
    id: life
    required property var host
    property string label: ""
    property string icon: ""
    property string hint: ""
    property color tone: "#2C4BFA"
    property color toneEnd: Qt.lighter(tone, 1.22)
    property int badge: 0
    property bool good: false
    signal clicked()
    implicitWidth: lifeRow.implicitWidth + 24
    implicitHeight: 32
    radius: 9
    opacity: enabled ? 1 : .45
    scale: lifeMouse.pressed ? .97 : 1
    Behavior on scale { NumberAnimation { duration: 90 } }
    gradient: Gradient {
        orientation: Gradient.Horizontal
        GradientStop { position: 0; color: lifeMouse.containsMouse ? Qt.darker(life.tone, 1.1) : life.tone }
        GradientStop { position: 1; color: lifeMouse.containsMouse ? life.tone : life.toneEnd }
    }
    Row {
        id: lifeRow
        anchors.centerIn: parent
        spacing: 7
        Image {
            visible: life.icon !== ""
            source: life.icon ? "icons/" + life.icon + "-claro.png" : ""
            width: 18; height: 18
            sourceSize.width: 54; sourceSize.height: 54
            smooth: true
            anchors.verticalCenter: parent.verticalCenter
        }
        Text {
            text: life.label
            color: "#FFFFFF"
            font.pixelSize: 12
            font.bold: true
            anchors.verticalCenter: parent.verticalCenter
        }
    }
    Rectangle {
        visible: life.badge > 0
        anchors.right: parent.right; anchors.top: parent.top
        anchors.rightMargin: -5; anchors.topMargin: -6
        width: Math.max(18, lifeBadge.implicitWidth + 9); height: 18; radius: 9
        color: "#DC2626"
        border.width: 2; border.color: host.uiColor("#FFFFFF", "auto")
        Text { id: lifeBadge; anchors.centerIn: parent; text: life.badge; color: "#FFFFFF"; font.pixelSize: 10; font.bold: true }
    }
    MouseArea {
        id: lifeMouse
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: life.clicked()
    }
    ToolTip.visible: hint !== "" && lifeMouse.containsMouse
    ToolTip.delay: 500
    ToolTip.text: hint
}
