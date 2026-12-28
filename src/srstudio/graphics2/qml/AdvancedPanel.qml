import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic  // o desenho próprio do Windows ignora o fundo pedido: letra branca em caixa branca
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

// Opções avançadas: medidas, textos e efeitos do item.
// Peça do GraphicsEditor.qml: usa o que a janela oferece (window, scene, sceneBridge).
Rectangle {
    // Usados pelo resto do Estúdio.
    property alias inspectorProductName: inspectorProductName
    property alias inspectorPrice: inspectorPrice
    property alias inspectorAppPrice: inspectorAppPrice
    property alias inspectorUnit: inspectorUnit
    property alias inspectorName: inspectorName
    property alias geometryX: geometryX
    property alias geometryY: geometryY
    property alias geometryWidth: geometryWidth
    property alias geometryHeight: geometryHeight
    property alias textEditor: textEditor
    // Opções avançadas: fechadas; a barra do próprio item cobre o dia a dia.
    objectName: "advancedPanel"
    opacity: studioSection === 9 ? 0 : 1
    visible: window.showAdvancedPanel
    SplitView.preferredWidth: 300
    SplitView.minimumWidth: 265
    color: window.uiColor("#FFFFFF", "auto")
    border.color: window.uiColor("#D9E2EF", "border")

    ScrollView {
        id: inspectorScroll
        anchors.fill: parent
        anchors.margins: 12
        clip: true
        contentWidth: availableWidth
        ColumnLayout {
            width: inspectorScroll.availableWidth
            spacing: 10

            RowLayout {
                Layout.fillWidth: true
                Label { text: "Propriedades"; font.bold: true; font.pixelSize: 14; color: window.uiColor("#16213C", "auto") }
                Item { Layout.fillWidth: true }
                Label { visible: !anchorNode; text: "Nenhum item"; font.pixelSize: 9; color: window.uiColor("#8995AC", "auto") }
                ToolButton { text: "✕"; ToolTip.text: "Fechar"; ToolTip.visible: hovered; onClicked: window.showAdvancedPanel = false }
            }
            Rectangle { Layout.fillWidth: true; height: 1; color: window.uiColor("#EDF0F5", "auto") }
            Basic.GroupBox {
                title: "Produto selecionado"
                topPadding: 32
                label: Label {
                    x: 12
                    y: 8
                    text: parent ? parent.title : ""
                    font.bold: true
                    font.pixelSize: 11
                    color: window.uiColor("#293957", "auto")
                }
                visible: !!window.propertyProduct()
                Layout.fillWidth: true
                background: Rectangle { color: window.uiColor("#F8FAFE", "auto"); radius: 12; border.color: window.uiColor("#DCE6F4", "auto") }
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 8
                    Label { text: "Nome do produto"; color: window.uiColor("#53617A", "auto"); font.pixelSize: 10 }
                    Field { id: inspectorProductName; Layout.fillWidth: true; placeholderText: "Nome completo"; font.pixelSize: 12 }
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 6
                        ColumnLayout {
                            Layout.fillWidth: true
                            Label { text: "Preço (R$)"; font.pixelSize: 10; color: window.uiColor("#53617A", "auto") }
                            Field { id: inspectorPrice; Layout.fillWidth: true; placeholderText: "0,00" }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Label { text: "Clube SR / App"; font.pixelSize: 10; color: window.uiColor("#53617A", "auto") }
                            Field { id: inspectorAppPrice; Layout.fillWidth: true; placeholderText: "0,00" }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: "Unidade"; color: window.uiColor("#53617A", "auto") }
                        Field { id: inspectorUnit; Layout.fillWidth: true; placeholderText: "CADA ou KG" }
                    }
                    Push {
                        text: "Salvar dados do produto"
                        Layout.fillWidth: true
                        highlighted: true
                        onClicked: window.saveProductProperties()
                    }
                }
            }
            Basic.GroupBox {
                title: "Letra e preço da oferta"
                topPadding: 32
                label: Label {
                    x: 12
                    y: 8
                    text: parent ? parent.title : ""
                    font.bold: true
                    font.pixelSize: 11
                    color: window.uiColor("#293957", "auto")
                }
                Layout.fillWidth: true
                visible: selectedSlotId !== ""
                background: Rectangle { color: window.uiColor("#F8FAFE", "auto"); radius: 12; border.color: window.uiColor("#DCE6F4", "auto") }
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 9
                    Push {
                        text: "Duplicar espaço  ·  Ctrl + D"
                        Layout.fillWidth: true
                        onClicked: window.duplicateSelectedSmartSlot()
                    }
                    Label { text: "Alinhamento do nome"; color: window.uiColor("#53617A", "auto"); font.pixelSize: 10 }
                    RowLayout {
                        Layout.fillWidth: true
                        Repeater {
                            model: [
                                {"label":"◧", "alignment":"left"},
                                {"label":"☷", "alignment":"center"},
                                {"label":"◨", "alignment":"right"}
                            ]
                            delegate: Push {
                                required property var modelData
                                Layout.fillWidth: true
                                text: modelData.label
                                onClicked: sceneBridge.dispatch(JSON.stringify({
                                    "name":"set_slot_typography",
                                    "slot_id":selectedSlotId,
                                    "role":"name", "align":modelData.alignment
                                }))
                            }
                        }
                    }
                    Label { text: "Tipografia"; color: window.uiColor("#12295A", "auto"); font.bold: true }
                    RowLayout {
                        Layout.fillWidth: true
                        Choice {
                            id: inspectorFont
                            Layout.fillWidth: true
                            model: ["Impact", "Arial", "Poppins", "Segoe UI", "Anton"]
                        }
                        SpinBox {
                            id: inspectorFontSize
                            from: 8; to: 90; value: 22
                            editable: true
                            Layout.preferredWidth: 83
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: "Cor"; color: window.uiColor("#53617A", "auto") }
                        Field {
                            id: inspectorFontColor
                            Layout.fillWidth: true
                            text: "#B32D18"
                            placeholderText: "#RRGGBB"
                        }
                    }
                    Push {
                        text: "Aplicar tipografia"
                        Layout.fillWidth: true
                        onClicked: sceneBridge.dispatch(JSON.stringify({
                            "name":"set_slot_typography",
                            "slot_id":selectedSlotId,
                            "role":"name",
                            "font_family":inspectorFont.currentText,
                            "font_size":inspectorFontSize.value,
                            "color":inspectorFontColor.text,
                            "font_weight":700
                        }))
                    }
                    Label { text: "Estilo do preço"; font.bold: true; color: window.uiColor("#12295A", "auto") }
                    Choice {
                        id: inspectorPriceStyle
                        Layout.fillWidth: true
                        model: ["Automático", "1 preço", "2 preços"]
                        onActivated: sceneBridge.dispatch(JSON.stringify({
                            "name":"set_item_price_mode",
                            "slot_id":selectedSlotId,
                            "mode":["auto","one","two"][currentIndex]
                        }))
                    }
                    Label { text: "Cores da campanha"; font.bold: true; color: window.uiColor("#12295A", "auto") }
                    Choice {
                        id: inspectorTheme
                        Layout.fillWidth: true
                        model: ["Azul SR", "Verde Terça", "Marrom Café", "Vinho Filé", "Vermelho Churrasco"]
                        onActivated: sceneBridge.dispatch(JSON.stringify({
                            "name":"set_slot_theme",
                            "slot_id":selectedSlotId,
                            "theme":["azul","terca-verde","quarta-cafe","quinta-file","churrasco"][currentIndex]
                        }))
                    }
                }
            }
            Label { text: "Nome do elemento"; color: window.uiColor("#606C84", "auto"); font.pixelSize: 10 }
            Label { id: inspectorName; text: "Nada selecionado"; color: window.uiColor("#293957", "auto"); font.bold: true; Layout.fillWidth: true; elide: Text.ElideRight; padding: 9; background: Rectangle { color: window.uiColor("#FAFBFE", "auto"); radius: 6; border.color: window.uiColor("#DDE4F0", "auto") } }
            Basic.GroupBox {
                title: "Posição e dimensões"
                topPadding: 32
                label: Label {
                    x: 12
                    y: 8
                    text: parent ? parent.title : ""
                    font.bold: true
                    font.pixelSize: 11
                    color: window.uiColor("#293957", "auto")
                }
                visible: !!geometryNode
                Layout.fillWidth: true
                background: Rectangle { color: window.uiColor("#F8FAFE", "auto"); radius: 12; border.color: window.uiColor("#DCE6F4", "auto") }
                ColumnLayout {
                    anchors.fill: parent
                    spacing: 7
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: "X"; color: window.uiColor("#53617A", "auto") }
                        Field { id: geometryX; Layout.fillWidth: true; inputMethodHints: Qt.ImhFormattedNumbersOnly }
                        Label { text: "Y"; color: window.uiColor("#53617A", "auto") }
                        Field { id: geometryY; Layout.fillWidth: true; inputMethodHints: Qt.ImhFormattedNumbersOnly }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { text: "L"; color: window.uiColor("#53617A", "auto") }
                        Field { id: geometryWidth; Layout.fillWidth: true; inputMethodHints: Qt.ImhFormattedNumbersOnly }
                        Label { text: "A"; color: window.uiColor("#53617A", "auto") }
                        Field { id: geometryHeight; Layout.fillWidth: true; inputMethodHints: Qt.ImhFormattedNumbersOnly }
                    }
                    Push { text: "Aplicar posição e tamanho"; Layout.fillWidth: true; onClicked: window.applyGeometry() }
                }
            }
            Rectangle {
                Layout.fillWidth: true
                height: 1
                color: window.uiColor("#E6EAF2", "auto")
            }
            Label { text: sceneBridge.status; color: window.uiColor("#64748B", "auto"); wrapMode: Text.WordWrap; Layout.fillWidth: true }
            Rectangle { Layout.fillWidth: true; height: 1; color: window.uiColor("#E6ECF4", "auto") }

            ColumnLayout {
                visible: anchorNode && (anchorNode.kind === "image" || anchorNode.kind === "background")
                Layout.fillWidth: true
                spacing: 7
                Label { text: "Imagem selecionada"; font.bold: true; color: window.uiColor("#334155", "auto") }
                Push { text: "Substituir imagem"; Layout.fillWidth: true; onClicked: replaceSelectedImageDialog.open() }
                Push { text: "Remover fundo"; Layout.fillWidth: true; onClicked: removeCurrentBackground() }
                RowLayout {
                    Label { text: "Ajuste"; color: window.uiColor("#475569", "auto") }
                    Choice {
                        Layout.fillWidth: true
                        model: ["contain","cover","fill"]
                        onActivated: if (anchorNode) sceneBridge.dispatch(JSON.stringify({"name":"crop","node_id":anchorNode.id,"fit":currentText}))
                    }
                }
            }
            ColumnLayout {
                visible: anchorNode && anchorNode.kind === "text"
                Layout.fillWidth: true
                Label { text: "Texto"; color: window.uiColor("#475569", "auto"); font.bold: true }
                TextArea { id: textEditor; Layout.fillWidth: true; Layout.preferredHeight: 90; wrapMode: TextEdit.Wrap }
                Push { text: "Aplicar texto"; Layout.fillWidth: true; onClicked: if (anchorNode) sceneBridge.editText(anchorNode.id, textEditor.text) }
            }

            Rectangle { Layout.fillWidth: true; height: 1; color: window.uiColor("#E6ECF4", "auto") }
        }
    }
}
