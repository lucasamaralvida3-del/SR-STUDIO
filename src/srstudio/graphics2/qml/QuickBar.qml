import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic  // o desenho próprio do Windows ignora o fundo pedido: letra branca em caixa branca
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

// Barra que aparece junto do item selecionado.
// Peça do GraphicsEditor.qml: usa o que a janela oferece (window, scene, sceneBridge).
Rectangle {
    // Barra do item selecionado: aparece junto dele e some enquanto ele é movido.
    id: quickBar
    objectName: "quickBar"
    readonly property bool isText: !!anchorNode && anchorNode.kind === "text"
    readonly property bool isPhoto: !!anchorNode && anchorNode.kind === "image"
    // O fundo saiu aqui no SR Studio e a foto original está guardada.
    readonly property bool wasCut: isPhoto && !!anchorNode.asset_id && typeof sceneBridge.photoHasBackgroundCopy === "function"
        && sceneBridge.photoHasBackgroundCopy(String(anchorNode.id))
    readonly property bool isLocked: !!anchorNode && effectiveLocked(anchorNode)
    // O dia a dia primeiro; camada, espelhar, duplicar e medidas ficam em "Mais…".
    property bool opened: false
    readonly property bool more: opened || window.advancedTools
    readonly property string itemId: anchorNode ? String(anchorNode.id) : ""
    onItemIdChanged: opened = false
    visible: selectionOverlay.visible && !window.manipulating && !productDragActive && !pen.active
    z: 50
    // Em janela estreita os botões descem para outra linha: os últimos ficavam fora da tela.
    readonly property real room: workspace.width - (effectsPanel.visible ? effectsPanel.width + 14 : 6) - 6
    readonly property real natural: {
        var total = 0
        for (var i = 0; i < quickRow.children.length; ++i)
            if (quickRow.children[i].visible) total += quickRow.children[i].width + quickRow.spacing
        return total
    }
    width: Math.min(natural, room - 12) + 12
    height: quickRow.height + 8
    radius: 9
    color: window.uiColor("#FFFFFF", "auto")
    border.color: window.uiColor("#CFD9EA", "border")
    x: Math.round(Math.max(6, Math.min(workspace.width - width - (effectsPanel.visible ? effectsPanel.width + 14 : 6),
        viewport.x - viewport.contentX + sheet.x + selectionOverlay.x + selectionOverlay.width / 2 - width / 2)))
    readonly property real above: viewport.y - viewport.contentY + sheet.y + selectionOverlay.y - 52 - height
    readonly property real below: above + 52 + height + selectionOverlay.height + 14
    y: Math.round(above >= viewport.y + 4 ? above : Math.min(below, workspace.height - height - 8))
    Flow {
        id: quickRow
        anchors.centerIn: parent
        width: quickBar.width - 12
        spacing: 1
        QuickButton { host: window; visible: !!window.productOfNode(anchorNode); label: "Produto e preço"; strong: true; hint: "Nome, preço, clube e unidade"; onClicked: window.editProductOf(anchorNode) }
        QuickButton { host: window; visible: quickBar.isText; label: "Editar"; hint: "Duplo clique também edita. Enter confirma, Shift+Enter quebra a linha."; onClicked: window.startInlineText(anchorNode) }
        QuickButton { host: window; visible: quickBar.isText; label: "A−"; strong: true; hint: "Diminuir letra"; onClicked: window.run({"name": "text_style", "font_factor": 1 / 1.08}) }
        QuickButton { host: window; visible: quickBar.isText; label: "A+"; strong: true; hint: "Aumentar letra"; onClicked: window.run({"name": "text_style", "font_factor": 1.08}) }
        Repeater {
            model: quickBar.isText ? ["#FFFFFF", "#111827", "#D71920", "#FFD21F", "#0B4EA2"] : []
            delegate: Item {
                required property string modelData
                width: 22; height: 28
                Rectangle {
                    anchors.centerIn: parent
                    width: 16; height: 16; radius: 8
                    color: parent.modelData
                    border.color: "#94A3B8"
                }
                MouseArea {
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    onClicked: window.run({"name": "text_style", "color": parent.modelData})
                }
            }
        }
        QuickButton { host: window; visible: quickBar.isText; label: "Cor…"; onClicked: textColorDialog.open() }
        QuickButton { host: window; objectName: "editPhotoButton"; visible: quickBar.isPhoto; label: "Editar foto"; strong: true; hint: "Apagar defeitos, recortar e ajustar a cor. Duplo clique na foto também abre."; onClicked: window.openPhoto(anchorNode) }
        QuickButton { host: window; visible: quickBar.isPhoto; label: "Trocar"; hint: "Trocar a imagem (ou solte um arquivo em cima dela)"; onClicked: replaceSelectedImageDialog.open() }
        QuickButton { host: window; objectName: "removeBackgroundButton"; visible: quickBar.isPhoto && !quickBar.wasCut; label: "Tirar fundo"; hint: "Reconhece o produto e tira o que está atrás dele"; onClicked: sceneBridge.removeBackground(anchorNode.id) }
        QuickButton { host: window; objectName: "restoreBackgroundButton"; visible: quickBar.wasCut; label: "Devolver fundo"; hint: "Volta a foto como ela veio. Ela não é mais recortada sozinha."; onClicked: sceneBridge.restoreBackground(anchorNode.id) }
        QuickButton { host: window; visible: quickBar.isPhoto && quickBar.more; label: "Espelhar"; onClicked: window.run({"name": "crop", "node_id": anchorNode.id, "flip_x": !anchorNode.style.flip_x}) }
        QuickButton { host: window; visible: window.isProductPhoto(anchorNode); label: "Autoajustar"; hint: "Volta ao tamanho e à posição automáticos"; onClicked: window.run({"name": "auto_fit_product_image", "node_id": anchorNode.id}) }
        Item { width: 1; height: 28; visible: quickBar.isText || quickBar.isPhoto; Rectangle { width: 1; height: 20; y: 4; color: "#D5DDEA" } }
        QuickButton { host: window; objectName: "effectsButton"; visible: !!anchorNode; label: "Efeitos"; strong: true; hint: "Sombra, contorno, brilho, volume 3D, relevo, degradê e curva (E)"; onClicked: window.showEffects = !window.showEffects }
        QuickButton { host: window; objectName: "pointsButton"; visible: !!anchorNode && !!anchorNode.metadata && !!anchorNode.metadata.custom_path && anchorNode.kind === "path"; label: "Pontos"; hint: "Mexer nos pontos do desenho"; onClicked: pen.edit(anchorNode) }
        QuickButton { host: window; visible: !!anchorNode && !!anchorNode.metadata && !!anchorNode.metadata.psd_text; label: "Virar texto"; hint: "Troca a imagem desta camada do Photoshop por texto de verdade"; onClicked: window.run({"name": "psd_text", "node_id": anchorNode.id}) }
        QuickButton { host: window; visible: quickBar.more; label: "Frente"; hint: "Passa para cima do próximo elemento (Ctrl + ])"; onClicked: window.run({"name": "layer", "mode": "above"}) }
        QuickButton { host: window; visible: quickBar.more; label: "Trás"; hint: "Enviar para trás (Ctrl + [)"; onClicked: window.run({"name": "layer", "mode": "below"}) }
        QuickButton { host: window; visible: quickBar.more; label: "Duplicar"; hint: "Ctrl + D, ou Alt + arrastar"; onClicked: window.run({"name": "duplicate"}) }
        QuickButton { host: window; label: "Excluir"; hint: "Delete"; onClicked: window.run({"name": "delete"}) }
        QuickButton { host: window
            objectName: "leadButton"
            visible: !!window.productOfNode(anchorNode) && window.offerCount(String(scene.active_page_id || "")) > 1
            label: "Destacar"
            hint: "Este produto vai para o lugar grande da página; quem estava lá troca com ele"
            onClicked: window.setPageLead(window.slotOfNode(String(anchorNode.id)).id)
        }
        QuickButton { host: window
            objectName: "movePageButton"
            visible: !!window.productOfNode(anchorNode)
            label: "Mudar de página"
            hint: "Leva este produto para outra página; as duas se ajustam. Também dá para arrastar até a miniatura."
            onClicked: movePageMenu.popup()
            Menu {
                id: movePageMenu
                Instantiator {
                    model: (scene.pages || []).filter(function(item) { return page && item.id !== page.id })
                    delegate: MenuItem {
                        required property var modelData
                        text: "Página " + window.pageNumber(modelData.id) + ": " + (modelData.name || "") + " (" + window.offerCount(modelData.id) + " produtos)"
                        onTriggered: window.sendToPage(modelData.id, "", window.slotOfNode(String(anchorNode.id)).id)
                    }
                    onObjectAdded: function(index, object) { movePageMenu.insertItem(index, object) }
                    onObjectRemoved: function(index, object) { movePageMenu.removeItem(object) }
                }
                MenuItem { enabled: false; visible: (scene.pages || []).length < 2; height: visible ? implicitHeight : 0; text: "Este encarte só tem uma página" }
            }
        }
        QuickButton { host: window
            objectName: "removeOfferButton"
            visible: !!window.productOfNode(anchorNode)
            label: "Tirar da página"
            hint: "O produto volta para a lista e o layout fecha o espaço dele"
            onClicked: window.run({"name": "remove_from_page", "slot_id": window.slotOfNode(String(anchorNode.id)).id})
        }
        QuickButton { host: window; objectName: "quickMore"; visible: !quickBar.more; label: "Mais…"; hint: "Frente, trás, duplicar, espelhar e medidas"; onClicked: quickBar.opened = true }
        QuickButton { host: window; visible: quickBar.more; label: "Medidas"; hint: "Posição exata, tipografia e cores do slot"; onClicked: window.showAdvancedPanel = !window.showAdvancedPanel }
    }
}
