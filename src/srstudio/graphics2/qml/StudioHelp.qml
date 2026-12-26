import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Primeiros passos: o caminho da planilha até o encarte pronto, com um botão em cada parada.
Popup {
    id: help
    objectName: "studioHelp"
    required property var host
    modal: true
    anchors.centerIn: Overlay.overlay
    width: 560
    padding: 22
    background: Rectangle { radius: 16; color: help.host.uiColor("#FFFFFF", "auto"); border.color: help.host.uiColor("#CFD9EA", "border") }
    readonly property bool hasSheet: host.products().length > 0
    readonly property bool hasFlyer: (host.scene.pages || []).some(function(item) { return Object.keys(item.slots || {}).length > 0 })
    readonly property var steps: [
        {"id": "sheet", "tone": "#2C4BFA", "title": "Traga a planilha", "text": "Os produtos e os preços aparecem na lista da esquerda.", "button": "Escolher planilha", "ready": true, "done": hasSheet},
        {"id": "build", "tone": "#7C3AED", "title": "Monte o encarte", "text": "Escolha a campanha e a data. As páginas saem prontas.", "button": "Montar", "ready": hasSheet, "done": hasFlyer},
        {"id": "adjust", "tone": "#0D9488", "title": "Ajuste o que quiser", "text": "Clique em um produto da página para mudar foto, nome ou preço. Arraste para trocar de lugar.", "button": "Trocar layout", "ready": hasFlyer, "done": false},
        {"id": "check", "tone": "#0F9D63", "title": "Confira com a planilha", "text": "Mostra preço diferente, produto sem foto e o que ficou de fora.", "button": "Conferir", "ready": hasFlyer, "done": false},
        {"id": "export", "tone": "#EA580C", "title": "Exporte", "text": "JPG para o WhatsApp, PDF para imprimir ou vídeo para a TV.", "button": "Exportar", "ready": hasFlyer, "done": false}]
    signal chosen(string step)
    signal tutorialAsked()
    contentItem: ColumnLayout {
        spacing: 12
        RowLayout {
            Layout.fillWidth: true
            Label { Layout.fillWidth: true; text: "Como fazer um encarte"; font.pixelSize: 20; font.bold: true; color: help.host.uiColor("#152033", "auto") }
            Push { objectName: "helpTutorial"; text: "Ver o tutorial"; onClicked: { help.close(); help.tutorialAsked() } }
            ToolButton { text: "✕"; onClicked: help.close() }
        }
        Repeater {
            model: help.steps
            delegate: RowLayout {
                id: stepRow
                required property var modelData
                required property int index
                Layout.fillWidth: true
                spacing: 13
                opacity: modelData.ready ? 1 : .55
                Rectangle {
                    Layout.preferredWidth: 34; Layout.preferredHeight: 34; radius: 17
                    color: stepRow.modelData.done ? "#16A34A" : stepRow.modelData.tone
                    Label { anchors.centerIn: parent; text: stepRow.modelData.done ? "✓" : String(stepRow.index + 1); color: "white"; font.bold: true; font.pixelSize: 15 }
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    Label { text: stepRow.modelData.title; font.bold: true; font.pixelSize: 14; color: help.host.uiColor("#152033", "auto") }
                    Label { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: stepRow.modelData.text; font.pixelSize: 12; color: help.host.uiColor("#5B6E96", "auto") }
                }
                Push {
                    objectName: "helpStep_" + stepRow.modelData.id
                    Layout.preferredWidth: 140
                    text: stepRow.modelData.button
                    enabled: stepRow.modelData.ready
                    onClicked: { help.close(); help.chosen(stepRow.modelData.id) }
                }
            }
        }
        Label {
            Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 12
            color: help.host.uiColor("#5B6E96", "auto")
            text: "Errou? Ctrl+Z desfaz qualquer coisa, até uma página excluída."
        }
    }
}
