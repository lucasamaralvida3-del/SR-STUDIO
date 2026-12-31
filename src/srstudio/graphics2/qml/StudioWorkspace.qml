import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic  // o desenho próprio do Windows ignora o fundo pedido: letra branca em caixa branca
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

// Área da página: réguas, folha, peças, seleção e escrita no lugar.
// Peça do GraphicsEditor.qml: usa o que a janela oferece (window, scene, sceneBridge).
Rectangle {
    // Usados pelo resto do Estúdio.
    property alias viewport: viewport
    property alias sheet: sheet
    property alias pen: pen
    property alias inlineText: inlineText
    id: workspace
    opacity: studioSection === 9 ? 0 : 1  // escondido atrás da aba TV: não gasta vídeo a cada quadro da prévia
    SplitView.fillWidth: true
    SplitView.fillHeight: true
    gradient: Gradient {
        GradientStop { position: 0; color: window.uiColor("#EAF0FF", "auto") }
        GradientStop { position: 1; color: window.uiColor("#F6F3FF", "auto") }
    }

    Rectangle {
        height: 49
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        color: window.uiColor("white", "auto")
        radius: 8
        border.color: window.uiColor("#E8EBF4", "border")
        z: 20000
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 10
            anchors.rightMargin: 10
            spacing: 3
            IconTool { host: window; glyph: "cursor"; highlighted: !smartSlotEditMode; ToolTip.text: "Seleção"; ToolTip.visible: hovered; onClicked: smartSlotEditMode = false }
            IconTool { host: window; visible: window.advancedTools || smartSlotEditMode; glyph: "ajustar"; highlighted: smartSlotEditMode; ToolTip.text: "Ajustar Smart Slot"; ToolTip.visible: hovered; onClicked: { smartSlotEditMode = !smartSlotEditMode; smartSlotInspectionMode = smartSlotEditMode } }

            IconTool { host: window
                glyph: "opcoes"
                visible: window.advancedTools
                ToolTip.text: "Opções do espaço"; ToolTip.visible: hovered
                onClicked: studioSlotMenu.popup()
                Menu {
                    id: studioSlotMenu
                    MenuItem { text: "Remover Fundo"; onTriggered: removeCurrentBackground() }
                    MenuItem { text: "Restaurar Auto"; enabled: selectedSlotId !== ""; onTriggered: sceneBridge.dispatch(JSON.stringify({"name":"restore_smart_slot_auto","slot_id":selectedSlotId})) }
                    MenuItem { text: "Duplicar espaço  ·  Ctrl+D"; enabled: selectedSlotId !== ""; onTriggered: duplicateSelectedSmartSlot() }
                    MenuItem { text: "Excluir Slot"; enabled: selectedSlotId !== ""; onTriggered: sceneBridge.dispatch(JSON.stringify({"name":"delete_smart_slot","slot_id":selectedSlotId})) }
                    MenuItem { text: "Não-produto"; enabled: selectedSlotId !== ""; onTriggered: sceneBridge.dispatch(JSON.stringify({"name":"mark_smart_slot_non_product","slot_id":selectedSlotId})) }
                    MenuItem { text: "Fundo automático"; checkable: true; checked: autoRemoveProductBackground; onTriggered: autoRemoveProductBackground = checked }
                }
            }
            StripSize { host: window }
            IconTool { host: window; glyph: "texto"; ToolTip.text: "Texto"; ToolTip.visible: hovered; onClicked: window.addTextHere() }
            IconTool { host: window; glyph: "fundos"; ToolTip.text: "Adicionar imagem do computador"; ToolTip.visible: hovered; onClicked: freeImageDialog.open() }
            ToolSeparator {}
            IconTool { host: window; glyph: "desfazer"; ToolTip.text: "Desfazer"; enabled: !!scene.editor && scene.editor.can_undo; onClicked: sceneBridge.undo() }
            IconTool { host: window; glyph: "refazer"; ToolTip.text: "Refazer"; enabled: !!scene.editor && scene.editor.can_redo; onClicked: sceneBridge.redo() }
            Item { Layout.fillWidth: true }
            LifeButton { host: window
                objectName: "talkButton"
                icon: "varinha"; tone: "#DB2777"; toneEnd: "#9333EA"
                label: workspace.width > 980 ? "Pedir" : ""
                hint: "Escreva ou fale o que quer mudar no encarte (Ctrl+K)"
                enabled: window.hasPlacedProducts()
                onClicked: window.openTalk()
            }
            Item { Layout.preferredWidth: 5 }
            LifeButton { host: window
                objectName: "updatePricesButton"
                icon: "precos"; tone: "#0F9D63"
                label: workspace.width > 760 ? "Planilha mudou" : "Planilha"
                hint: "Mostra o que mudou na planilha nova e atualiza o encarte pronto"
                enabled: window.hasPlacedProducts()
                onClicked: priceUpdateFile.open()
            }
            Item { Layout.preferredWidth: 5 }
            LifeButton { host: window
                objectName: "checkButton"
                icon: "conferir"; tone: "#2C4BFA"
                label: "Conferir"
                hint: "Compara o encarte com a planilha e mostra o que falta"
                badge: Number(window.flyerCheck.errors || 0) + Number(window.flyerCheck.note_errors || 0)
                enabled: Number(window.flyerCheck.placed || 0) > 0
                onClicked: window.showCheck ? window.showCheck = false : window.openCheck()
            }
            Item { Layout.preferredWidth: 5 }
            LifeButton { host: window
                objectName: "exportButton"
                icon: "exportar"; tone: "#EA580C"; toneEnd: "#F59E0B"
                label: "Exportar"
                enabled: !!page
                onClicked: window.openExport()
            }
            Item { Layout.preferredWidth: 10 }
            ToolButton {
                text: window.darkMode ? "☀" : "☾"
                ToolTip.text: window.darkMode ? "Desativar modo noturno" : "Ativar modo noturno"
                ToolTip.visible: hovered
                onClicked: sceneBridge.setUiTheme(window.darkMode ? "light" : "dark")
            }
        }
    }

    Flickable {
        id: viewport
        anchors.fill: parent
        anchors.topMargin: 52
        // Com a conferência aberta, a página continua inteira à vista ao lado dela.
        anchors.rightMargin: window.showCheck && workspace.width > 720 ? checkPanel.width + 12 : 0
        clip: true
        boundsBehavior: Flickable.StopAtBounds
        objectName: "pageViewport"
        contentWidth: Math.max(width, (page ? page.width : 1080) * zoom + sheet.leftRoom + 40)
        contentHeight: Math.max(height, (page ? page.height : 1350) * zoom + sheet.topRoom + 32)
        onWidthChanged: if (window.autoFitPage) Qt.callLater(window.fitPage)
        onHeightChanged: if (window.autoFitPage) Qt.callLater(window.fitPage)

        Item {
            id: world
            width: viewport.contentWidth
            height: viewport.contentHeight

            MouseArea {
                // Fora da página: termina o texto que estava sendo escrito e solta a seleção.
                anchors.fill: parent
                onPressed: { window.finishInlineText(true); sheet.forceActiveFocus() }
                onClicked: if (anchorNode && !smartSlotEditMode) window.run({"name": "clear_selection"})
            }

            Rectangle {
                id: topRuler
                visible: showRulers && page
                x: sheet.x
                y: sheet.y - 26
                width: sheet.width
                height: 24
                color: "#F8FAFC"
                border.color: "#C8D3E0"
                clip: true
                Repeater {
                    model: page ? Math.ceil(page.width / gridStep) + 1 : 0
                    delegate: Item {
                        x: index * gridStep * zoom
                        width: 1
                        height: topRuler.height
                        Rectangle { x: 0; y: parent.height - 8; width: 1; height: 8; color: "#64748B" }
                        Label { x: 3; y: 1; text: Math.round(index * gridStep); color: "#64748B"; font.pixelSize: 8 }
                    }
                }
            }

            Rectangle {
                id: leftRuler
                visible: showRulers && page
                x: sheet.x - 28
                y: sheet.y
                width: 26
                height: sheet.height
                color: "#F8FAFC"
                border.color: "#C8D3E0"
                clip: true
                Repeater {
                    model: page ? Math.ceil(page.height / gridStep) + 1 : 0
                    delegate: Item {
                        y: index * gridStep * zoom
                        width: leftRuler.width
                        height: 1
                        Rectangle { x: parent.width - 8; y: 0; width: 8; height: 1; color: "#64748B" }
                        Label { x: 2; y: 2; text: Math.round(index * gridStep); color: "#64748B"; font.pixelSize: 7; rotation: -90; transformOrigin: Item.TopLeft }
                    }
                }
            }

            Rectangle {
                id: sheetShadow
                x: sheet.x + 7
                y: sheet.y + 8
                width: sheet.width
                height: sheet.height
                color: "#2264748B"
                radius: 2
            }

            Rectangle {
                id: sheet
                objectName: "sheet"
                readonly property real leftRoom: showRulers ? 48 : 20
                readonly property real topRoom: showRulers ? 40 : 16
                x: Math.round(showRulers ? Math.max(leftRoom, (world.width - width) / 2) : (world.width - width) / 2)
                y: Math.round(Math.max(topRoom, (world.height - height + topRoom - 16) / 2))
                width: (page ? page.width : 1080) * zoom
                height: (page ? page.height : 1350) * zoom
                color: page ? page.background : "white"
                border.color: productDragActive && (dragHoverSlotId || dragOverSheet) ? "#16A34A" : "#BFCBDA"
                border.width: productDragActive && (dragHoverSlotId || dragOverSheet) ? 2 : 1
                clip: false

                Repeater {
                    model: showGrid && page ? Math.floor((page.width - 1) / gridStep) + 1 : 0
                    delegate: Rectangle { x: index * gridStep * zoom; y: 0; width: 1; height: sheet.height; color: "#8894A3B8" }
                }
                Repeater {
                    model: showGrid && page ? Math.floor((page.height - 1) / gridStep) + 1 : 0
                    delegate: Rectangle { x: 0; y: index * gridStep * zoom; width: sheet.width; height: 1; color: "#8894A3B8" }
                }

                MouseArea {
                    // Área vazia: clique limpa a seleção, arrastar seleciona o que estiver dentro.
                    id: marqueeArea
                    anchors.fill: parent
                    preventStealing: true
                    enabled: !smartSlotEditMode
                    property real startX: 0
                    property real startY: 0
                    property bool active: false
                    onPressed: function(mouse) {
                        window.finishPhotoScale()
                        window.finishInlineText(true)
                        sheet.forceActiveFocus()
                        startX = mouse.x; startY = mouse.y
                        active = false
                    }
                    onPositionChanged: function(mouse) {
                        if (!pressed) return
                        active = active || Math.hypot(mouse.x - startX, mouse.y - startY) > 4
                        marquee.x = Math.min(startX, mouse.x); marquee.y = Math.min(startY, mouse.y)
                        marquee.width = Math.abs(mouse.x - startX); marquee.height = Math.abs(mouse.y - startY)
                    }
                    onReleased: function(mouse) {
                        var additive = (mouse.modifiers & Qt.ShiftModifier) !== 0
                        if (active)
                            window.selectInside(marquee.x / zoom, marquee.y / zoom, (marquee.x + marquee.width) / zoom,
                                                (marquee.y + marquee.height) / zoom, additive)
                        else if (anchorNode && !additive)
                            window.run({"name": "clear_selection"})
                        active = false
                    }
                    onCanceled: active = false
                }

                Repeater {
                    model: window.pieceCount
                    delegate: SceneNodeItem { id: nodeItem }
                }

                PenLayer {
                    id: pen
                    objectName: "penLayer"
                    host: window
                    anchors.fill: parent
                    z: 200000
                }

                Repeater {
                    model: slots().filter(function(slot) {
                        return !slot.metadata || !slot.metadata.multi_parent_id ||
                               Number(slot.metadata.multi_index || 0) === 0
                    })
                    delegate: SlotOverlay { id: slotOverlay }
                }

                Rectangle {
                    id: marquee
                    visible: marqueeArea.active
                    z: 200002
                    color: "#220F5BD8"
                    border.color: "#0F5BD8"
                }
                Rectangle { visible: window.guideX >= 0; x: window.guideX * zoom; width: 1; height: sheet.height; z: 200003; color: "#E6007E" }
                Rectangle { visible: window.guideY >= 0; y: window.guideY * zoom; height: 1; width: sheet.width; z: 200003; color: "#E6007E" }
                Repeater {
                    // Contorno de cada item quando há mais de um selecionado.
                    model: smartSlotEditMode || selectedIds().length < 2 ? 0 : selectedIds().length
                    delegate: Rectangle {
                        required property int index
                        readonly property var node: (page && page.nodes[selectedIds()[index]]) || window.blankNode
                        x: (node.transform.x + window.liveOffset(node, "x")) * zoom
                        y: (node.transform.y + window.liveOffset(node, "y")) * zoom
                        width: node.transform.width * zoom
                        height: node.transform.height * zoom
                        rotation: Number(node.transform.rotation || 0)
                        z: 199999
                        color: "transparent"
                        border.color: "#7AA7F0"
                    }
                }
                Basic.TextArea {
                    id: inlineText
                    objectName: "inlineText"
                    readonly property var node: window.inlineTextId && page && page.nodes[window.inlineTextId]
                                                ? page.nodes[window.inlineTextId] : window.blankNode
                    readonly property real letter: Number(node.style.font_size || 20)
                        * (String(node.style.font_size_unit || "pt") === "pt" ? 1.333333 : 1) * zoom
                    visible: window.inlineTextId !== ""
                    width: Math.max(node.transform.width * zoom + 24, implicitWidth)
                    x: (node.transform.x + node.transform.width / 2) * zoom - width / 2
                    y: (node.transform.y + node.transform.height / 2) * zoom - height / 2
                    z: 200010
                    padding: 4
                    color: node.style.color || "#111827"
                    font.family: node.style.font_family || "Segoe UI"
                    font.pixelSize: Math.max(8, letter)
                    font.bold: Number(node.style.font_weight || 400) >= 700
                    font.italic: !!node.style.italic
                    horizontalAlignment: node.style.align === "left" ? TextEdit.AlignLeft
                                         : node.style.align === "right" ? TextEdit.AlignRight : TextEdit.AlignHCenter
                    wrapMode: TextEdit.NoWrap
                    background: Rectangle {
                        // Fundo que contrasta com a letra (branca some no branco).
                        readonly property color ink: inlineText.color
                        color: (ink.r + ink.g + ink.b) / 3 > 0.65 ? "#E61F2937" : "#F2FFFFFF"
                        border.width: 2
                        border.color: "#0F5BD8"
                        radius: 4
                    }
                    Keys.onEscapePressed: window.finishInlineText(false)
                    Keys.onPressed: function(event) {
                        if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && !(event.modifiers & Qt.ShiftModifier)) {
                            event.accepted = true
                            window.finishInlineText(true)
                        }
                    }
                    onActiveFocusChanged: if (!activeFocus) window.finishInlineText(true)
                }

                SelectionOverlay { id: selectionOverlay }
            }
        }

        WheelHandler {
            acceptedModifiers: Qt.ControlModifier
            onWheel: function(event) {
                var factor = event.angleDelta.y > 0 ? 1.10 : 0.90
                window.zoomAt(window.zoom * factor, point.position.x, point.position.y - viewport.y)
            }
        }
    }

    // Botão do meio do mouse arrasta a página, como a mão do Canva.
    MouseArea {
        anchors.fill: viewport
        acceptedButtons: Qt.MiddleButton
        property real lastX: 0
        property real lastY: 0
        cursorShape: pressed ? Qt.ClosedHandCursor : undefined
        onPressed: function(mouse) { lastX = mouse.x; lastY = mouse.y }
        onPositionChanged: function(mouse) {
            viewport.contentX = Math.max(0, Math.min(viewport.contentWidth - viewport.width, viewport.contentX - mouse.x + lastX))
            viewport.contentY = Math.max(0, Math.min(viewport.contentHeight - viewport.height, viewport.contentY - mouse.y + lastY))
            lastX = mouse.x; lastY = mouse.y
        }
    }

    DropArea {
        anchors.fill: viewport
        onEntered: function(drag) { drag.accepted = drag.hasUrls && !!page }
        onDropped: function(drop) {
            var x = (viewport.contentX + drop.x - sheet.x) / zoom
            var y = (viewport.contentY + drop.y - sheet.y) / zoom
            if (window.dropFiles(drop.urls, x, y) > 0)
                drop.accept()
        }
    }

    EffectsPanel {
        id: effectsPanel
        objectName: "effectsPanel"
        host: window
        node: anchorNode
        visible: window.showEffects && !!anchorNode && !window.showCheck && !pen.active
        anchors.right: parent.right
        anchors.top: parent.top; anchors.topMargin: 56
        anchors.bottom: parent.bottom; anchors.bottomMargin: 8
        anchors.rightMargin: 8
        width: Math.min(318, parent.width - 40)
        z: 18900
    }

    CheckPanel { id: checkPanel; host: window }

    Rectangle {
        // Avisos que ficavam na barra lateral: aparecem no rodapé e somem sozinhos.
        id: notice
        objectName: "notice"
        // Só o que interessa a quem monta o encarte; diagnóstico e seleção não viram aviso.
        property string message: /^(GPU:|Seleção |Página selecionada|Elementos? (movid|redimension)|Nada selecionado)|gate \d+\/100/.test(sceneBridge.status)
                                 ? "" : sceneBridge.status
        onMessageChanged: if (message) { opacity = 1; noticeTimer.restart() }
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom
        anchors.bottomMargin: 14
        // Exportou: o aviso fica mais tempo e leva direto à pasta.
        readonly property bool exported: /(exportad[oa]s? (em|·)|^P(DF|NG|SD) exportado|^JPG exportado|^(Vídeo|Painel animado) pronto|prontas? para (a TV|o painel))/.test(message) && !!sceneBridge.lastExportFolder
        readonly property bool undoable: /^(Página \d+ excluída|\d+ páginas excluídas|Página excluída)/.test(message) && !!scene.editor && scene.editor.can_undo
        readonly property real extra: exported ? openFolder.width + 10 : undoable ? noticeUndo.width + 10 : 0
        width: Math.min(noticeLabel.implicitWidth + 28 + extra, parent.width - 40)
        height: noticeLabel.implicitHeight + (exported || undoable ? 24 : 16)
        z: 60
        radius: 9
        visible: opacity > 0 && message !== ""
        color: "#F21F2937"
        Behavior on opacity { NumberAnimation { duration: 250 } }
        Timer { id: noticeTimer; interval: notice.exported ? 20000 : notice.undoable ? 10000 : notice.message.indexOf("ATENÇÃO") >= 0 ? 12000 : 5000; running: true; onTriggered: notice.opacity = 0 }
        Label {
            id: noticeLabel
            anchors.left: parent.left
            anchors.leftMargin: 14
            anchors.verticalCenter: parent.verticalCenter
            width: Math.min(implicitWidth, notice.parent.width - 68 - notice.extra)
            text: notice.message
            wrapMode: Text.WordWrap
            color: "white"
            font.pixelSize: 12
        }
        MouseArea { anchors.fill: parent; onClicked: notice.opacity = 0 }
        LifeButton { host: window
            id: noticeUndo
            objectName: "noticeUndo"
            visible: notice.undoable && !notice.exported
            anchors.right: parent.right
            anchors.rightMargin: 7
            anchors.verticalCenter: parent.verticalCenter
            implicitHeight: 28
            label: "Desfazer"
            onClicked: { sceneBridge.undo(); notice.opacity = 0 }
        }
        LifeButton { host: window
            id: openFolder
            objectName: "openFolderButton"
            visible: notice.exported
            anchors.right: parent.right
            anchors.rightMargin: 7
            anchors.verticalCenter: parent.verticalCenter
            implicitHeight: 28
            label: "Abrir pasta"
            tone: "#EA580C"; toneEnd: "#F59E0B"
            onClicked: sceneBridge.openLastExport()
        }
    }

    QuickBar { id: quickBar }
}
