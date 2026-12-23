import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Conferir: o que falta antes de exportar.
Rectangle {
    id: checkPanel
    required property var host
    objectName: "checkPanel"
    visible: host.showCheck
    anchors.right: parent.right
    anchors.top: parent.top; anchors.topMargin: 56
    anchors.bottom: parent.bottom; anchors.bottomMargin: 8
    anchors.rightMargin: 8
    width: Math.min(372, parent.width - 40)
    z: 19000
    radius: 12
    color: host.uiColor("#FFFFFF", "auto")
    border.color: host.uiColor("#CFD9EA", "border")
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: function(wheel) { wheel.accepted = true } }
    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 14
        spacing: 9
        RowLayout {
            Layout.fillWidth: true
            spacing: 9
            Image {
                Layout.preferredWidth: 26; Layout.preferredHeight: 26
                source: host.checkErrors ? "icons/aviso.png" : "icons/certo.png"
                sourceSize.width: 78; sourceSize.height: 78
            }
            Label { Layout.fillWidth: true; text: "Conferência"; font.pixelSize: 17; font.bold: true; color: host.uiColor("#152033", "auto") }
            ToolButton { text: "✕"; onClicked: { host.showCheck = false; host.pendingExport = "" } }
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            font.pixelSize: 12
            color: host.uiColor("#425072", "auto")
            text: !host.flyerCheck.has_sheet ? "Abra a planilha para comparar os preços."
                  : host.flyerCheck.prices_ok + " de " + host.flyerCheck.prices_total + " preços iguais à planilha."
                    + (host.checkRows.length ? "" : " Nada para corrigir.")
        }
        Rectangle {
            Layout.fillWidth: true; Layout.preferredHeight: 7
            radius: 3.5
            visible: Number(host.flyerCheck.prices_total || 0) > 0
            color: host.uiColor("#E7ECF5", "auto")
            Rectangle {
                height: parent.height; radius: 3.5
                width: parent.width * Number(host.flyerCheck.prices_ok || 0) / Math.max(1, Number(host.flyerCheck.prices_total || 1))
                color: host.flyerCheck.prices_ok === host.flyerCheck.prices_total ? "#16A34A" : "#F59E0B"
                Behavior on width { NumberAnimation { duration: 260 } }
            }
        }
        ListView {
            id: checkList
            objectName: "checkList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            spacing: 6
            model: host.checkRows
            ScrollBar.vertical: SlimBar {}
            delegate: Rectangle {
                id: checkRow
                required property var modelData
                readonly property bool bad: modelData.level === "error"
                width: checkList.width - 10
                height: checkText.implicitHeight + 18
                radius: 9
                color: checkMouse.containsMouse ? host.uiColor("#EEF3FF", "auto") : bad ? host.uiColor("#FFF1F0", "auto") : host.uiColor("#FFF9EC", "auto")
                MouseArea {
                    id: checkMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: modelData.page_id ? Qt.PointingHandCursor : Qt.ArrowCursor
                    onClicked: host.goToCheck(checkRow.modelData)
                }
                Image {
                    x: 9; y: 10; width: 20; height: 20
                    source: checkRow.bad ? "icons/aviso.png" : checkRow.modelData.kind === "no_photo" ? "icons/foto.png" : "icons/projeto.png"
                    sourceSize.width: 60; sourceSize.height: 60
                }
                ColumnLayout {
                    id: checkText
                    x: 37; y: 9
                    width: parent.width - 47
                    spacing: 2
                    RowLayout {
                        Layout.fillWidth: true
                        Label { Layout.fillWidth: true; text: checkRow.modelData.title; wrapMode: Text.WordWrap; font.bold: true; font.pixelSize: 12; color: host.uiColor("#152033", "auto") }
                        Label { visible: checkRow.modelData.page > 0; text: "Pág. " + checkRow.modelData.page; font.pixelSize: 10; color: host.uiColor("#64748B", "auto"); Layout.alignment: Qt.AlignTop }
                    }
                    Label { Layout.fillWidth: true; text: checkRow.modelData.detail; wrapMode: Text.WordWrap; font.pixelSize: 11; color: host.uiColor("#425072", "auto") }
                    QuickButton { host: checkPanel.host; host: host
                        visible: checkRow.modelData.fix
                        label: "Usar o da planilha"
                        strong: true
                        onClicked: host.fixCheck(checkRow.modelData)
                    }
                }
            }
        }
        LifeButton { host: checkPanel.host; host: host
            objectName: "fixAllButton"
            Layout.fillWidth: true
            implicitHeight: 36
            visible: host.pendingExport === "" && Number(host.flyerCheck.fixable || 0) > 1
            icon: "conferir"; tone: "#0F9D63"
            label: "Corrigir os " + Number(host.flyerCheck.fixable || 0) + " pela planilha"
            onClicked: host.fixCheck(null)
        }
        LifeButton { host: checkPanel.host; host: host
            objectName: "exportAnywayButton"
            Layout.fillWidth: true
            implicitHeight: 36
            visible: host.pendingExport !== ""
            icon: "exportar"; tone: "#EA580C"; toneEnd: "#F59E0B"
            label: host.pendingExport === "app" ? (host.checkRows.length ? "Compartilhar assim mesmo" : "Compartilhar com o app")
                   : host.checkRows.length ? "Exportar " + host.pendingExport.toUpperCase() + " assim mesmo" : "Exportar " + host.pendingExport.toUpperCase()
            onClicked: host.continueExport()
        }
    }
}
