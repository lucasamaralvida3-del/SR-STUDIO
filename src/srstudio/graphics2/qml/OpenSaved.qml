import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

// Continua um encarte guardado com Salvar. Com outro na tela, pergunta antes de trocar.
Item {
    id: root
    required property var host
    signal saveFirst()

    function ask() {
        if (host.flyerEmpty) host.openFolder(openSceneDialog)
        else openSavedConfirm.open()
    }

    FileDialog {
        id: openSceneDialog
        title: "Abrir um encarte salvo"
        nameFilters: ["Encarte do SR Studio (*.srscene)"]
        onAccepted: sceneBridge.openScene(selectedFile.toString())
    }
    Dialog {
        id: openSavedConfirm
        objectName: "openSavedConfirm"
        modal: true
        anchors.centerIn: Overlay.overlay
        width: 420
        padding: 20
        background: Rectangle { radius: 14; color: root.host.uiColor("#FFFFFF", "auto"); border.color: root.host.uiColor("#CFD9EA", "border") }
        contentItem: ColumnLayout {
            spacing: 12
            Label {
                Layout.fillWidth: true; wrapMode: Text.WordWrap
                font.pixelSize: 18; font.bold: true; color: root.host.uiColor("#152033", "auto")
                text: "Trocar o encarte da tela?"
            }
            Label {
                Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 13
                color: root.host.uiColor("#425072", "auto")
                text: "O encarte salvo entra no lugar do que está aberto. Se ainda vai usar este, salve antes."
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 9
                Button { text: "Cancelar"; onClicked: openSavedConfirm.close() }
                Button { text: "Salvar este"; onClicked: { openSavedConfirm.close(); root.saveFirst() } }
                LifeButton { host: root.host
                    objectName: "openSavedChoose"
                    label: "Escolher o encarte"
                    onClicked: { openSavedConfirm.close(); root.host.openFolder(openSceneDialog) }
                }
            }
        }
    }
}
