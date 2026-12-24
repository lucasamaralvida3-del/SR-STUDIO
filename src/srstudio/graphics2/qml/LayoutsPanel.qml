import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic  // o desenho próprio do Windows ignora o fundo pedido: letra branca em caixa branca
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

// Aba Layouts: trocar a arrumação da página.
// Peça do GraphicsEditor.qml: usa o que a janela oferece (window, scene, sceneBridge).
ColumnLayout {
    Layout.fillWidth: true
    Layout.fillHeight: true
    visible: studioSection === 2
    spacing: 8
    LifeButton { host: window
        objectName: "copyStyleButton"
        Layout.fillWidth: true
        label: "Copiar estilo de uma foto"
        tone: "#0F766E"; toneEnd: "#0EA5A4"
        hint: "Tire as cores e os lugares de qualquer encarte e use com os seus produtos"
        onClicked: window.copyStyle(false)
    }
    CheckBox {
        id: keepArtChoice
        objectName: "keepArtChoice"
        visible: window.layoutOptions.count > 0
        text: "Manter fundo, logo e produtos"
        checked: window.keepPageArt
        onToggled: window.keepPageArt = checked
    }
    Label {
        visible: window.swapMode
        text: "Página com " + window.layoutOptions.count + (window.layoutOptions.count === 1 ? " produto" : " produtos")
              + ". Clique em um layout para mudar só a posição. Ctrl+Z volta."
        color: window.uiColor("#64748B", "auto"); font.pixelSize: 11
        wrapMode: Text.WordWrap; Layout.fillWidth: true
    }
    Rectangle {
        // A pessoa escolhe o destaque; o maior desconto é só a sugestão.
        objectName: "pageLeadBox"
        readonly property var lead: window.layoutOptions.lead || ({"products": [], "suggestion": null})
        id: leadBox
        visible: window.swapMode && lead.products.length > 1
        Layout.fillWidth: true
        implicitHeight: leadColumn.implicitHeight + 18
        radius: 10
        color: window.uiColor("#FFF8E6", "auto")
        border.color: window.uiColor("#F2D38A", "border")
        ColumnLayout {
            id: leadColumn
            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
            anchors.margins: 9
            spacing: 6
            Label { text: "Destaque da página"; font.bold: true; font.pixelSize: 12; color: window.uiColor("#152033", "auto") }
            Choice {
                id: leadChoice
                objectName: "leadChoice"
                Layout.fillWidth: true
                model: leadBox.lead.products.map(function(p) { return p.name + (p.off >= 5 ? "  (" + p.off + "% off)" : "") })
                currentIndex: leadBox.lead.products.findIndex(function(p) { return p.lead })
                displayText: currentIndex >= 0 ? currentText : "Escolha o produto"
                onActivated: function(index) { window.setPageLead(leadBox.lead.products[index].slot_id) }
            }
            Label {
                visible: !!leadBox.lead.suggestion
                Layout.fillWidth: true
                wrapMode: Text.WordWrap; font.pixelSize: 11
                color: window.uiColor("#7A5A10", "auto")
                text: visible ? "Maior desconto: " + leadBox.lead.suggestion.name + ", " + leadBox.lead.suggestion.off + "% abaixo da venda." : ""
            }
            RowLayout {
                Layout.fillWidth: true
                Push {
                    objectName: "useLeadSuggestion"
                    visible: !!leadBox.lead.suggestion
                    text: "Usar este"
                    onClicked: window.setPageLead(leadBox.lead.suggestion.slot_id)
                }
                Push {
                    visible: (scene.pages || []).length > 1
                    text: "Sugerir em todas"
                    ToolTip.visible: hovered; ToolTip.text: "Não mexe nas páginas em que você já escolheu"
                    onClicked: { window.run({"name": "suggest_page_leads"}); window.refreshLayoutOptions() }
                }
            }
        }
    }
    GridView {
        id: swapGrid
        objectName: "swapGrid"
        visible: window.swapMode
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        cellWidth: Math.floor((width - 18) / 2)
        cellHeight: Math.round(cellWidth * 1.25) + 34
        model: window.swapMode ? window.layoutOptions.layouts : []
        ScrollBar.vertical: SlimBar {}
        delegate: Item {
            id: swapCard
            required property var modelData
            readonly property bool current: modelData.id === window.layoutOptions.current
            width: swapGrid.cellWidth
            height: swapGrid.cellHeight
            Rectangle {
                anchors.fill: parent
                anchors.margins: 4
                radius: 9
                color: swapMouse.containsMouse ? window.uiColor("#EFF3FF", "auto") : window.uiColor("#FFFFFF", "auto")
                border.width: swapCard.current ? 2 : 1
                border.color: swapMouse.containsMouse || swapCard.current ? "#365CFF" : window.uiColor("#CFD9EA", "border")
                Item {
                    id: swapSheet
                    readonly property real ratio: Math.min((parent.width - 10) / 1080, (parent.height - 38) / 1350)
                    width: 1080 * ratio; height: 1350 * ratio
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 5
                    clip: true
                    Item {
                        width: 1080; height: 1350
                        scale: swapSheet.ratio
                        transformOrigin: Item.TopLeft
                        Rectangle { anchors.fill: parent; color: page ? (page.background || "#FFFFFF") : "#FFFFFF" }
                        Repeater {
                            model: window.layoutArt
                            delegate: Item {
                                required property var modelData
                                x: modelData.x; y: modelData.y; width: modelData.w; height: modelData.h
                                Rectangle { anchors.fill: parent; visible: modelData.k === "rect"; color: modelData.c; radius: modelData.r }
                                Image {
                                    anchors.fill: parent
                                    visible: modelData.s !== ""
                                    source: modelData.s
                                    asynchronous: true
                                    fillMode: modelData.m
                                    sourceSize.width: Math.max(1, Math.round(modelData.w * 0.2))
                                    sourceSize.height: Math.max(1, Math.round(modelData.h * 0.2))
                                }
                            }
                        }
                        Repeater {
                            model: swapCard.modelData.cells
                            delegate: Item {
                                required property var modelData
                                x: modelData.x; y: modelData.y; width: modelData.w; height: modelData.h
                                Rectangle {
                                    visible: modelData.k !== "strip"
                                    width: parent.width * (modelData.k === "card" ? .75 : .96)
                                    height: parent.height * .97
                                    radius: 30
                                    color: modelData.k === "card" ? "#FFFFFF" : "#B3FFFFFF"
                                    border.width: modelData.k === "card" ? 14 : 8
                                    border.color: window.layoutOptions.color
                                }
                                Rectangle {
                                    visible: modelData.k !== "strip"
                                    anchors.right: parent.right; anchors.bottom: parent.bottom
                                    width: modelData.k === "card" ? parent.width * .54 : Math.min(320, parent.width * .55)
                                    height: width * .6
                                    radius: 34
                                    color: window.layoutOptions.color
                                }
                                Rectangle {
                                    visible: modelData.k === "strip"
                                    x: 10; width: parent.width - 20; height: parent.height - 76
                                    radius: 20
                                    color: "#D9FFFFFF"
                                    border.width: 6; border.color: window.layoutOptions.color
                                }
                                Rectangle {
                                    visible: modelData.k === "strip"
                                    y: parent.height - 66; width: parent.width; height: 66
                                    color: window.layoutOptions.color
                                }
                            }
                        }
                    }
                }
                Label {
                    x: 5; width: parent.width - 10
                    anchors.bottom: parent.bottom; anchors.bottomMargin: 5
                    text: swapCard.modelData.label
                    wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                    font.pixelSize: 10; font.bold: true; color: window.uiColor("#284F8F", "auto")
                }
                MouseArea {
                    id: swapMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: window.swapPageLayout(swapCard.modelData.id)
                }
            }
        }
    }
    Label {
        visible: !window.swapMode
        text: "Clique para montar a página com o layout. Os produtos que já estão nela são mantidos, mas o fundo muda."
        color: window.uiColor("#64748B", "auto"); font.pixelSize: 11
        wrapMode: Text.WordWrap; Layout.fillWidth: true
    }
    Choice {
        id: layoutGroupChoice
        visible: !window.swapMode
        Layout.fillWidth: true
        model: ["Todos os encartes"].concat(window.libraryGroups(window.libraryCatalog.layouts))
    }
    Choice {
        id: layoutCountChoice
        visible: !window.swapMode
        Layout.fillWidth: true
        model: ["Qualquer quantidade", "1 produto", "2 a 4 produtos", "5 a 7 produtos", "8 a 10 produtos", "11 ou mais"]
    }
    CheckBox {
        id: layoutFillChoice
        visible: !window.swapMode
        checked: true
        text: "Completar com a planilha"
        ToolTip.visible: hovered
        ToolTip.text: "As vagas que sobrarem recebem os próximos produtos que ainda não estão em nenhuma página."
    }
    GridView {
        id: layoutLibraryGrid
        objectName: "layoutLibraryGrid"
        visible: !window.swapMode
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        cellWidth: Math.floor((width - 18) / 2)
        cellHeight: Math.round(cellWidth * 1.25) + 34
        model: window.filteredLayouts(layoutGroupChoice.currentIndex > 0 ? layoutGroupChoice.currentText : "",
                                      layoutCountChoice.currentIndex)
        ScrollBar.vertical: SlimBar {}
        delegate: Item {
            required property var modelData
            width: layoutLibraryGrid.cellWidth
            height: layoutLibraryGrid.cellHeight
            Rectangle {
                anchors.fill: parent
                anchors.margins: 4
                radius: 9
                color: layoutCardMouse.containsMouse ? window.uiColor("#EFF3FF", "auto") : window.uiColor("#FFFFFF", "auto")
                border.color: layoutCardMouse.containsMouse ? "#365CFF" : window.uiColor("#CFD9EA", "border")
                Image {
                    x: 5; y: 5
                    width: parent.width - 10; height: parent.height - 38
                    source: modelData.preview_url || ""
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    smooth: true
                }
                Label {
                    x: 5; width: parent.width - 10
                    anchors.bottom: parent.bottom; anchors.bottomMargin: 17
                    text: modelData.group
                    elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                    font.pixelSize: 10; font.bold: true; color: window.uiColor("#284F8F", "auto")
                }
                Label {
                    x: 5; width: parent.width - 10
                    anchors.bottom: parent.bottom; anchors.bottomMargin: 4
                    text: modelData.count + (modelData.count === 1 ? " produto" : " produtos")
                    horizontalAlignment: Text.AlignHCenter
                    font.pixelSize: 9; color: window.uiColor("#64748B", "auto")
                }
                MouseArea {
                    id: layoutCardMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.PointingHandCursor
                    onClicked: window.applyLibraryLayout(modelData.id, layoutFillChoice.checked)
                }
            }
        }
    }
}
