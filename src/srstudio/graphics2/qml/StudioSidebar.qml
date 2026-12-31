import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic  // o desenho próprio do Windows ignora o fundo pedido: letra branca em caixa branca
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

// Coluna da esquerda: o menu das abas e o painel de cada uma.
// Peça do GraphicsEditor.qml: usa o que a janela oferece (window, scene, sceneBridge).
Rectangle {
    // Usados pelo resto do Estúdio.
    property alias imageBankTargetCombo: productPhotosPanel.imageBankTargetCombo
    property alias slotPriceMode: slotsPanel.slotPriceMode
    property alias campaignCampaignChoice: groundScroll.campaignCampaignChoice
    id: catalogSidebar
    objectName: "catalogSidebar"
    SplitView.preferredWidth: studioSection === 0 ? window.productSidebarWidth : 332
    SplitView.minimumWidth: 340
    SplitView.maximumWidth: 565
    onWidthChanged: {
        if (studioSection === 0 && width >= 340 && width <= 565
                && Math.abs(width - window.productSidebarWidth) >= 2) {
            window.productSidebarWidth = width
            saveProductSidebarWidth.restart()
        }
    }
    color: window.uiColor("#FFFFFF", "auto")
    border.color: window.uiColor("#E5EAF4", "border")
    RowLayout {
        anchors.fill: parent
        spacing: 0
        Rectangle {
            Layout.preferredWidth: 67
            Layout.fillHeight: true
            color: window.uiColor("#FBFCFF", "auto")
            border.color: window.uiColor("#EEF1F8", "border")
            ColumnLayout {
                id: rail
                anchors.fill: parent
                anchors.topMargin: 11
                anchors.bottomMargin: 6
                spacing: 5
                // Janela baixa: os ícones encolhem e a TV nunca fica cortada.
                readonly property real cell: Math.max(50, Math.min(70, (height - 104) / railItems.count - spacing))
                Repeater {
                    id: railItems
                    // Formas ficou junto de Texto; Slots e Camadas são de quem ajusta modelos.
                    model: [
                        { icon:"produtos", title:"Produtos", section:0 },
                        { icon:"layouts", title:"Layouts", section:2 },
                        { icon:"fundos", title:"Fundos", section:6 },
                        { icon:"texto", title:"Texto", section:4 },
                        { icon:"projeto", title:"Projeto", section:8 }, { icon:"tv", title:"TV", section:9 },
                        { icon:"slots", title:"Slots", section:1, extra:true }, { icon:"camadas", title:"Camadas", section:7, extra:true }
                    ].filter(function(item) { return window.advancedTools || !item.extra })
                    delegate: Item {
                        id: railItem
                        required property var modelData
                        readonly property bool current: studioSection === modelData.section || (modelData.section === 4 && studioSection === 5)
                        readonly property color tone: window.sectionColors[modelData.section]
                        Layout.fillWidth: true
                        Layout.preferredHeight: rail.cell
                        objectName: "rail_" + modelData.section
                        ColumnLayout {
                            anchors.centerIn: parent
                            spacing: 4
                            Rectangle {
                                Layout.alignment: Qt.AlignHCenter
                                Layout.preferredWidth: Math.min(42, rail.cell - 18); Layout.preferredHeight: Math.min(42, rail.cell - 18)
                                radius: 12
                                color: railItem.current ? railItem.tone : Qt.rgba(railItem.tone.r, railItem.tone.g, railItem.tone.b,
                                                                                  railMouse.containsMouse ? .20 : window.darkMode ? .16 : .09)
                                scale: railMouse.pressed ? .94 : railMouse.containsMouse ? 1.06 : 1
                                Behavior on color { ColorAnimation { duration: 140 } }
                                Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutBack } }
                                Image {
                                    anchors.centerIn: parent
                                    width: 25; height: 25
                                    source: "icons/" + railItem.modelData.icon + (railItem.current ? "-claro" : "") + ".png"
                                    sourceSize.width: 75; sourceSize.height: 75
                                }
                            }
                            Label {
                                text: railItem.modelData.title
                                Layout.alignment: Qt.AlignHCenter
                                color: railItem.current ? railItem.tone : window.uiColor("#425072", "auto")
                                font.pixelSize: 10; font.bold: railItem.current
                            }
                        }
                        MouseArea {
                            id: railMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: studioSection = railItem.modelData.section
                        }
                    }
                }
                Item { Layout.fillHeight: true }
                RailLink { host: window; objectName: "helpButton"; label: "Ajuda"; hint: "Como fazer um encarte, passo a passo"; onClicked: studioHelp.open() }
                RailLink { host: window; objectName: "advancedToggle"; label: window.advancedTools ? "Simples" : "Avançado"; on: window.advancedTools
                           hint: window.advancedTools ? "Esconder Slots, Camadas, réguas e grade" : "Mostrar Slots, Camadas, réguas e grade"
                           onClicked: window.setAdvancedTools(!window.advancedTools) }
            }
        }
        ColumnLayout {
            Layout.fillHeight: true
            Layout.fillWidth: true
            Layout.margins: 13
            spacing: 11
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                Rectangle { Layout.preferredWidth: 5; Layout.preferredHeight: 20; radius: 2.5; color: window.sectionColor }
                Label {
                    text: (studioSection === 0 && showProductImageReview) ? "Banco SR · Produtos" :
                          ["Produtos","Slots","Layouts de Promoção","","Texto e Formas","Texto e Formas","Fundos e validade","Camadas","Projeto","TV"][studioSection]
                    color: window.uiColor("#111B38", "auto"); font.pixelSize: 17; font.bold: true
                }
                Item { Layout.fillWidth: true }
                ToolButton {
                    visible: studioSection === 0 && showProductImageReview
                    text: "← Produtos"
                    onClicked: showProductImageReview = false
                }
            }
            ProductsPanel {}
            ProductPhotosPanel { id: productPhotosPanel }
            ColumnLayout {
                Layout.fillHeight: true
                Layout.fillWidth: true
                visible: studioSection === 7
                spacing: 7
                                        ColumnLayout {
                spacing: 6
                RowLayout {
                    Layout.fillWidth: true
                    Label { text: "Camadas"; font.bold: true; color: window.uiColor("#334155", "auto") }
                    Item { Layout.fillWidth: true }
                    Label { text: nodes().length; color: window.uiColor("#64748B", "auto") }
                }
                RowLayout {
                    // O aviso de foto bloqueada e o do PSD mandam vir aqui desbloquear e mostrar.
                    Layout.fillWidth: true
                    Push {
                        objectName: "layerLock"; Layout.fillWidth: true; enabled: !!anchorNode
                        text: anchorNode && anchorNode.locked ? "Desbloquear" : "Bloquear"
                        onClicked: window.run({"name": "lock", "value": !anchorNode.locked})
                    }
                    Push {
                        objectName: "layerHide"; Layout.fillWidth: true; enabled: !!anchorNode
                        text: anchorNode && anchorNode.visible === false ? "Mostrar" : "Esconder"
                        onClicked: window.run({"name": "hide", "value": anchorNode.visible !== false})
                    }
                }
                ListView {
                    id: layerList
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    model: nodes().sort(function(a, b) { return b.z_index - a.z_index })
                    ScrollBar.vertical: SlimBar {}
                    delegate: ItemDelegate {
                        required property var modelData
                        width: layerList.width
                        highlighted: isSelected(modelData)
                        text: (modelData.visible === false ? "◌  " : "◉  ") + (modelData.locked ? "🔒  " : "") + (modelData.kind === "group" ? "▣  " : "") + (modelData.name || modelData.kind)
                        onClicked: sceneBridge.selectNodeAdvanced(modelData.id, false, (Qt.application.keyboardModifiers & Qt.ControlModifier) !== 0)
                    }
                }
            }

            }
            LayoutsPanel {}
            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: studioSection === 8
                clip: true
                ColumnLayout {
                    width: Math.max(235, parent ? parent.width - 14 : 235)
                    spacing: 7
                    Label { text: "Arquivo"; font.bold: true; color: window.uiColor("#263D71", "auto") }
                    Push {
                        text: "Importar PPTX / Planilha"
                        Layout.fillWidth: true
                        onClicked: sourceImportDialog.open()
                        ToolTip.visible: hovered
                        ToolTip.text: "XLSX/XLSM adiciona produtos sem apagar o encarte; PPTX troca o layout."
                    }
                    Push { text: "Salvar"; Layout.fillWidth: true; onClicked: { window.named(saveProjectDialog, "srscene"); saveProjectDialog.open() } ToolTip.visible: hovered; ToolTip.text: "Guarda o encarte para continuar depois (Ctrl+S)" }
                    Push { objectName: "projectOpenSaved"; text: "Abrir encarte salvo"; Layout.fillWidth: true; onClicked: openSaved.ask(); ToolTip.visible: hovered; ToolTip.text: "Continua um encarte guardado com Salvar" }
                    Push { objectName: "projectPrevious"; text: "Voltar ao encarte anterior"; visible: !!sceneBridge.hasPreviousFlyer; Layout.fillWidth: true; onClicked: sceneBridge.openPreviousFlyer(); ToolTip.visible: hovered; ToolTip.text: "O que estava aqui antes de a lista virar outra promoção. Este fica guardado no lugar dele" }
                    Push { text: "Recuperar"; Layout.fillWidth: true; onClicked: sceneBridge.recoverLatest(); ToolTip.visible: hovered; ToolTip.text: "Volta o último salvamento automático" }
                    Label { Layout.topMargin: 8; text: "Página aberta"; font.bold: true; color: window.uiColor("#263D71", "auto") }
                    Push { text: "Duplicar página"; Layout.fillWidth: true; onClicked: sceneBridge.dispatch('{"name":"duplicate_page"}') }
                    RowLayout {
                        Layout.fillWidth: true
                        Push { text: "← Mover"; Layout.fillWidth: true; onClicked: window.moveActivePage(-1); ToolTip.visible: hovered; ToolTip.text: "Mover página para esquerda" }
                        Push { text: "Mover →"; Layout.fillWidth: true; onClicked: window.moveActivePage(1); ToolTip.visible: hovered; ToolTip.text: "Mover página para direita" }
                    }
                    Push { objectName: "projectDeletePage"; text: "Excluir esta página"; Layout.fillWidth: true; enabled: !window.flyerEmpty; onClicked: window.removePage(String(scene.active_page_id || "")) }
                    Push { objectName: "projectDeleteAll"; text: "Excluir todas as páginas"; Layout.fillWidth: true; enabled: !window.flyerEmpty; onClicked: deleteAllDialog.open() }
                    Label { Layout.topMargin: 8; text: "Photoshop"; font.bold: true; color: window.uiColor("#263D71", "auto") }
                    Push { text: "Abrir PSD (Photoshop)"; Layout.fillWidth: true; onClicked: psdDialog.open(); ToolTip.visible: hovered; ToolTip.text: "Entra em uma página nova, com as camadas separadas" }
                    Push { text: "Salvar página em PSD"; Layout.fillWidth: true; onClicked: { window.named(psdSaveDialog, "psd"); psdSaveDialog.open() } ToolTip.visible: hovered; ToolTip.text: "Para abrir no Photoshop, com cada item em uma camada" }
                    ColumnLayout {
                        visible: window.advancedTools
                        Layout.fillWidth: true
                        spacing: 7
                        Label { Layout.topMargin: 8; text: "Avançado"; font.bold: true; color: window.uiColor("#263D71", "auto") }
                        Push { text: "+ Espaço único"; Layout.fillWidth: true; onClicked: createBlueSlot() }
                        Push { text: "Ajustar espaços"; Layout.fillWidth: true; checkable: true; checked: smartSlotEditMode; onClicked: { smartSlotEditMode = checked; smartSlotInspectionMode = checked } }
                        Push { text: "Copiar"; Layout.fillWidth: true; onClicked: sceneBridge.dispatch('{"name":"copy"}') }
                        Push { text: "Colar"; Layout.fillWidth: true; onClicked: sceneBridge.dispatch('{"name":"paste"}') }
                        Push { text: "PDF"; Layout.fillWidth: true; onClicked: window.startExport("pdf") }
                        Push { text: "PNG"; Layout.fillWidth: true; onClicked: { window.exportFormat = "png"; window.startExport("png") } }
                    }
                }
            }
            SlotsPanel { id: slotsPanel }
            ReadyTextsPanel { host: window; penLayer: pen }
            GroundPanel { id: groundScroll }
        }
    }
}
