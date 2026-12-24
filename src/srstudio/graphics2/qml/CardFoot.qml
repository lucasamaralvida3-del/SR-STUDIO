import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Os dois botões de uma janela, em português. Os do Qt saíam "OK" e "Cancel".
Item {
    id: foot
    required property var host
    required property var card
    required property string confirm
    property bool ready: true
    implicitHeight: 58
    RowLayout {
        anchors { right: parent.right; rightMargin: 20; verticalCenter: parent.verticalCenter; verticalCenterOffset: -2 }
        spacing: 9
        Push { objectName: "cardCancel"; text: "Cancelar"; implicitHeight: 32; onClicked: foot.card.reject() }
        LifeButton { host: foot.host; objectName: "cardConfirm"; label: foot.confirm; enabled: foot.ready; onClicked: foot.card.accept() }
    }
}
