import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Atualizar preços pela planilha nova.
Dialog {
    id: priceUpdateDialog
    required property var host
    objectName: "priceUpdateDialog"
    title: "O que mudou na planilha"
    modal: true
    closePolicy: waiting ? Popup.NoAutoClose : Popup.CloseOnEscape
    anchors.centerIn: parent
    width: 640
    padding: 20; topPadding: 6
    background: CardBack { host: priceUpdateDialog.host }
    header: CardHead { host: priceUpdateDialog.host; text: priceUpdateDialog.title }
    // A lista veio do SR Studio: a pessoa escolhe entre atualizar e deixar como está.
    readonly property bool waiting: !!host.priceUpdate && !host.priceUpdate.source
    readonly property var found: host.priceUpdate || ({"changes": [], "names": [], "new": [], "gone": [], "added": [], "matched": 0, "same": 0, "file": ""})
    readonly property bool other: !!host.priceUpdate && !found.matched
    function some(number, one, many) { return number ? number + " " + (number === 1 ? one : many) : "" }
    ColumnLayout {
        width: parent.width
        spacing: 9
        Label {
            Layout.fillWidth: true
            visible: text !== ""
            text: host.priceUpdateError
            color: host.uiColor("#B91C1C", "auto"); font.bold: true; wrapMode: Text.WordWrap
        }
        Label {
            objectName: "updateSummary"
            Layout.fillWidth: true
            visible: !!host.priceUpdate
            wrapMode: Text.WordWrap
            font.bold: true; font.pixelSize: 15
            color: host.uiColor("#152033", "auto")
            text: priceUpdateDialog.other ? "Nenhum produto do encarte está nesta planilha."
                  : !host.updateRows.length ? "O encarte já está igual a esta planilha."
                  : [priceUpdateDialog.some(priceUpdateDialog.found.changes.length, "preço ou limite", "preços ou limites"),
                     priceUpdateDialog.some(priceUpdateDialog.found.names.length, "nome", "nomes"),
                     priceUpdateDialog.some(priceUpdateDialog.found.new.length, "produto novo", "produtos novos"),
                     priceUpdateDialog.some(priceUpdateDialog.found.gone.length, "saiu", "saíram")].filter(function(t) { return t !== "" }).join(", ")
        }
        Label {
            Layout.fillWidth: true
            visible: !!host.priceUpdate && !priceUpdateDialog.other && host.updateRows.length > 0
            wrapMode: Text.WordWrap; font.pixelSize: 12
            color: host.uiColor("#64748B", "auto")
            text: priceUpdateDialog.found.file + ". Fundo, fotos e ajustes feitos à mão continuam. Só se rearruma a página que ganhar ou perder produto."
        }
        ListView {
            id: priceChanges
            objectName: "priceChanges"
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(340, count * 46)
            clip: true
            model: host.updateRows
            ScrollBar.vertical: SlimBar {}
            delegate: Rectangle {
                required property var modelData
                required property int index
                width: priceChanges.width - 10
                height: 46
                color: index % 2 ? "transparent" : host.uiColor("#F3F7FD", "auto")
                radius: 7
                opacity: modelData.off ? .55 : 1
                RowLayout {
                    anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
                    spacing: 10
                    Rectangle {
                        Layout.preferredWidth: 48; Layout.preferredHeight: 20
                        radius: 10
                        color: modelData.tone
                        Label { anchors.centerIn: parent; text: modelData.kind; font.pixelSize: 10; font.bold: true; color: "#FFFFFF" }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 1
                        Label { Layout.fillWidth: true; text: modelData.name; elide: Text.ElideRight; font.bold: true; font.pixelSize: 12; color: host.uiColor("#152033", "auto") }
                        Label {
                            Layout.fillWidth: true; elide: Text.ElideRight; font.pixelSize: 10
                            color: modelData.warn ? host.uiColor("#B91C1C", "auto") : host.uiColor("#64748B", "auto")
                            text: modelData.detail
                        }
                    }
                    Label { visible: text !== ""; text: modelData.old; font.pixelSize: 12; font.strikeout: !modelData.warn; color: host.uiColor("#64748B", "auto") }
                    Label { visible: text !== ""; text: modelData.value; font.pixelSize: 13; font.bold: true; color: host.uiColor("#0F7A4D", "auto") }
                }
            }
        }
        CheckBox {
            objectName: "updateAddNew"
            visible: !priceUpdateDialog.other && priceUpdateDialog.found.new.length > 0
            text: "Colocar os produtos novos no encarte"
            checked: host.updateAddNew
            onToggled: host.updateAddNew = checked
        }
        CheckBox {
            objectName: "updateRemoveGone"
            visible: !priceUpdateDialog.other && priceUpdateDialog.found.gone.length > 0
            text: "Tirar do encarte os que saíram da planilha"
            checked: host.updateRemoveGone
            onToggled: host.updateRemoveGone = checked
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            spacing: 8
            Push {
                objectName: "keepFlyer"
                text: priceUpdateDialog.waiting ? "Deixar como está" : "Cancelar"
                onClicked: priceUpdateDialog.waiting ? host.keepFlyerAsIs() : priceUpdateDialog.close()
            }
            LifeButton { host: priceUpdateDialog.host
                objectName: "confirmPriceUpdate"
                visible: priceUpdateDialog.found.matched > 0
                icon: "precos"; tone: "#0F9D63"
                label: host.updateRows.length ? "Atualizar encarte" : "Usar esta planilha"
                onClicked: host.confirmPriceUpdate()
            }
        }
    }
}
