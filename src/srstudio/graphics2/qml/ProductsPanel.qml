import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic  // o desenho próprio do Windows ignora o fundo pedido: letra branca em caixa branca
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

// Aba Produtos: a lista da planilha, com foto, preço e arrastar para a página.
// Peça do GraphicsEditor.qml: usa o que a janela oferece (window, scene, sceneBridge).
ColumnLayout {
    Layout.fillHeight: true
    Layout.fillWidth: true
    visible: studioSection === 0 && !showProductImageReview
    spacing: 11
    GridLayout {
        // Lado a lado quando o painel tem largura; senão, logo abaixo do botão.
        Layout.fillWidth: true
        columns: width >= 340 ? 2 : 1
        columnSpacing: 8
        rowSpacing: 2
        LifeButton { host: window
            objectName: "autoAssembleButton"
            Layout.fillWidth: true
            implicitHeight: 40
            icon: "varinha"
            label: "Montar automaticamente"
            tone: "#2C4BFA"
            toneEnd: "#7C3AED"
            enabled: window.products().length > 0
            onClicked: window.previewAutoPromotion()
        }
        CheckBox {
            objectName: "autoCategoryChoice"
            text: "Separar por categoria"
            font.pixelSize: 11
            checked: window.autoByCategory
            onToggled: window.chooseByCategory(checked)
            ToolTip.text: "Cesta básica, higiene, limpeza, bebidas e os demais setores, cada um nas suas páginas"
            ToolTip.visible: hovered
        }
    }
    Label {
        Layout.fillWidth: true
        text: {
            var all = window.products()
            var inactive = all.filter(function(p) { return window.inactiveProduct(p) }).length
            var stars = all.filter(function(p) { return !window.inactiveProduct(p) && window.highlightedProduct(p) }).length
            return (all.length - inactive) + " ativos · " + inactive + " inativos · ★ " + stars + " exclusivos"
        }
        color: window.uiColor("#556783", "auto")
        font.pixelSize: 10
    }
    RowLayout {
        Layout.fillWidth: true
        Field { Layout.fillWidth: true; placeholderText: "⌕  Buscar produtos..."; text: productQuery; onTextChanged: productQuery = text; font.pixelSize: 11 }
    }
    Choice {
        Layout.fillWidth: true
        model: ["Todos os produtos","Fora do encarte","Em outra página","Com imagem","Aguardando confirmação","Sem imagem disponível"]
        onActivated: productFilter = currentText
    }
    RowLayout {
        Layout.fillWidth: true
        Label {
            Layout.fillWidth: true
            text: {
                var all = products()
                var count = all.filter(function(p) { return productImageState(p) === "linked" }).length
                return "Fotos encontradas: " + count + " / " + all.length
            }
            Layout.minimumWidth: 0; elide: Text.ElideRight; maximumLineCount: 1
            color: window.uiColor("#536783", "auto"); font.pixelSize: 11
        }
        ToolButton {
            text: "↻ Fotos"
            ToolTip.text: "Reconsultar o banco de imagens aprovado"
            ToolTip.visible: hovered
            onClicked: sceneBridge.refreshProductImages()
        }
        ToolButton {
            text: "Banco SR"
            ToolTip.text: "Buscar, recuperar e confirmar fotos apenas para produtos desta planilha"
            ToolTip.visible: hovered
            onClicked: window.openImageReviewFor(window.inspectorProduct)
        }
    }
    Label { visible: window.advancedTools; text: "Destino do produto"; font.pixelSize: 10; color: window.uiColor("#79849A", "auto") }
    Choice {
        id: slotCombo
        visible: window.advancedTools
        Layout.fillWidth: true
        model: slots()
        textRole: "name"
        valueRole: "id"
        onActivated: selectedSlotId = currentValue
    }
                                ListView {
        id: productList
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        spacing: 8
        model: filteredProducts()
        ScrollBar.vertical: SlimBar {}
        delegate: Rectangle {
            id: productCard
            required property var modelData
            width: productList.width - 4
            height: Math.max(184, productInformation.implicitHeight + 80)
            radius: 11
            property bool inactive: window.inactiveProduct(productData)
            readonly property bool placed: window.isPlaced(modelData)
            readonly property color stateColor: inactive ? "#94A3B8" : placed ? "#16A34A" : "#F59E0B"
            color: inactive ? window.uiColor("#F1F3F7", "auto") : (productMouse.containsMouse ? window.uiColor("#F1F6FF", "auto") : window.uiColor("#FFFFFF", "auto"))
            border.color: productMouse.dragging || productMouse.containsMouse ? "#2C4BFA" : window.uiColor("#DCE5F1", "border")
            border.width: productMouse.dragging ? 2 : 1
            Behavior on color { ColorAnimation { duration: 120 } }
            Behavior on border.color { ColorAnimation { duration: 120 } }
            Rectangle {
                // Faixa colorida: verde no encarte, laranja fora dele.
                x: 1; y: 12; width: 4; height: parent.height - 24; radius: 2
                color: productCard.stateColor
            }
            property var productData: modelData
            ColumnLayout {
                z: 1 // Keep +, − and ★ clickable above the row drag target.
                anchors.fill: parent
                anchors.margins: 8
                anchors.leftMargin: 12
                spacing: 5
                RowLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 9
                    Rectangle {
                        Layout.preferredWidth: productCard.width < 285 ? 60 : 76
                        Layout.preferredHeight: 92
                        Layout.alignment: Qt.AlignVCenter
                        radius: 8
                        color: window.uiColor("#F8FAFE", "auto")
                        border.color: window.uiColor("#E8EEF6", "border")
                        Image {
                            anchors.centerIn: parent
                            width: 28; height: 28
                            visible: !(modelData.image_path || modelData.image)
                            source: "icons/foto.png"
                            sourceSize.width: 84; sourceSize.height: 84
                            opacity: .75
                        }
                        Image {
                            scale: productMouse.containsMouse ? 1.06 : 1
                            Behavior on scale { NumberAnimation { duration: 140 } }
                            anchors.fill: parent
                            anchors.margins: 3
                            source: localSource(modelData.image_path || modelData.image || "")
                            fillMode: Image.PreserveAspectFit
                            asynchronous: true
                            cache: true
                            smooth: true
                        }
                    }
                    ColumnLayout {
                        id: productInformation
                        Layout.fillWidth: true
                        Layout.alignment: Qt.AlignVCenter
                        opacity: productCard.inactive ? 0.53 : 1.0
                        spacing: 3
                        Label {
                            Layout.fillWidth: true
                            text: modelData.display_name || modelData.name || modelData.original_name || "Produto"
                            color: window.uiColor("#152033", "auto")
                            font.bold: true
                            font.pixelSize: 12
                            wrapMode: Text.WordWrap
                            maximumLineCount: 3
                            elide: Text.ElideRight
                        }
                        Label {
                            text: String(modelData.unit || "UN").toUpperCase().replace(/^UN$/, "CADA")
                            color: window.uiColor("#7886A0", "auto"); font.pixelSize: 10
                        }
                        Label {
                            Layout.fillWidth: true
                            text: productImageState(modelData) === "linked" ? "Com imagem" :
                                  productImageState(modelData) === "pending" ? "Aguardando confirmação" :
                                  "Sem imagem disponível"
                            elide: Text.ElideRight
                            color: productImageState(modelData) === "linked" ? window.uiColor("#12805C", "auto") :
                                   productImageState(modelData) === "pending" ? window.uiColor("#9A6700", "auto") : window.uiColor("#64748B", "auto")
                            font.pixelSize: 10
                        }
                        // Sem foto: pesquisar no Google Imagens e colar a foto copiada, sem sair do produto.
                        Flow {
                            objectName: "productPhotoSearch"
                            Layout.fillWidth: true
                            visible: productImageState(modelData) !== "linked" && !productCard.inactive
                            spacing: 10
                            Label {
                                objectName: "searchProductImage"
                                text: "Pesquisar no Google"
                                color: searchImageMouse.containsMouse ? "#1E3FD8" : "#2C4BFA"
                                font.pixelSize: 11; font.bold: true; font.underline: searchImageMouse.containsMouse
                                MouseArea {
                                    id: searchImageMouse
                                    anchors.fill: parent; anchors.margins: -4
                                    hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: sceneBridge.searchProductImage(productLabel(productCard.productData))
                                }
                            }
                            Label {
                                objectName: "pasteProductImage"
                                text: "Colar imagem copiada"
                                color: pasteImageMouse.containsMouse ? "#1E3FD8" : "#2C4BFA"
                                font.pixelSize: 11; font.bold: true; font.underline: pasteImageMouse.containsMouse
                                MouseArea {
                                    id: pasteImageMouse
                                    anchors.fill: parent; anchors.margins: -4
                                    hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                    onClicked: {
                                        var p = productCard.productData
                                        sceneBridge.pasteProductImage(String(p.id || p.product_id || ""), productLabel(p))
                                    }
                                }
                            }
                        }
                        Label {
                            Layout.fillWidth: true
                            text: modelData.price ? ("Oferta R$ " + window.moneyText(modelData.price)) : "Sem preço"
                            elide: Text.ElideRight
                            color: window.uiColor("#1154D8", "auto"); font.bold: true; font.pixelSize: 15
                        }
                        Label {
                            Layout.fillWidth: true
                            visible: !!(modelData.app_price || modelData.club_price ||
                                        modelData.wholesale_price || modelData.retail_price)
                            text: {
                                var extra = modelData.app_price || modelData.club_price ||
                                            modelData.wholesale_price || modelData.retail_price
                                var label = (modelData.app_price || modelData.club_price) ? "Clube SR " :
                                            (modelData.wholesale_price ? "Atacado " : "Varejo ")
                                return label + "R$ " + window.moneyText(extra)
                            }
                            elide: Text.ElideRight
                            color: window.uiColor("#C81E1E", "auto"); font.bold: true; font.pixelSize: 13
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    Rectangle {
                        Layout.preferredWidth: placedLabel.implicitWidth + 18
                        Layout.preferredHeight: 21
                        radius: 10.5
                        color: Qt.rgba(productCard.stateColor.r, productCard.stateColor.g, productCard.stateColor.b, .15)
                        Label {
                            id: placedLabel
                            anchors.centerIn: parent
                            text: productCard.inactive ? "Inativo neste encarte" : productCard.placed ? "Página " + window.placedProducts[String(productCard.modelData.id || productCard.modelData.product_id || "")] : productCard.width < 300 ? "Fora" : "Fora do encarte"
                            color: productCard.inactive ? window.uiColor("#64748B", "auto")
                                   : productCard.placed ? window.uiColor("#0F7A4D", "auto") : window.uiColor("#A15C00", "auto")
                            font.pixelSize: 10
                            font.bold: true
                        }
                    }
                    Item { Layout.fillWidth: true }
                    MiniChip { host: window
                        visible: productCard.inactive || !productCard.placed || productCard.width > 330
                        label: productCard.inactive ? "Usar" : "Pôr"
                        tone: "#0F9D63"
                        hint: productCard.inactive ? "Reativar produto" : "Adicionar a esta página (o layout se ajusta)"
                        onClicked: {
                            window.inspectorProduct = productCard.productData
                            if (productCard.inactive)
                                sceneBridge.dispatch(JSON.stringify({"name":"set_product_active", "active":true,
                                    "product_id":String(productCard.productData.id || productCard.productData.product_id || "")}))
                            else
                                window.addProductHere(productCard.productData)
                        }
                    }
                    MiniChip { host: window
                        enabled: !productCard.inactive
                        label: "Não usar"
                        tone: "#64748B"
                        hint: "Inativar para esta montagem, inclusive automática"
                        onClicked: sceneBridge.dispatch(JSON.stringify({"name":"set_product_active", "active":false,
                            "product_id":String(productCard.productData.id || productCard.productData.product_id || "")}))
                    }
                    MiniChip { host: window
                        visible: !productCard.inactive
                        label: on ? "★ Só dele" : "☆ Só dele"
                        on: window.highlightedProduct(productCard.productData)
                        tone: window.highlightedProduct(productCard.productData) ? "#E6A500" : "#C77700"
                        ToolTip.text: "Criar um encarte exclusivo com este produto"
                        hint: ToolTip.text
                        onClicked: sceneBridge.dispatch(JSON.stringify({
                            "name":"toggle_product_highlight",
                            "product_id":String(productCard.productData.id || productCard.productData.product_id || "")
                        }))
                    }
                }
            }
            MouseArea {
                id: productMouse
                anchors.fill: parent
                hoverEnabled: true
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                preventStealing: dragging
                property real pressX: 0
                property real pressY: 0
                property bool dragging: false
                onPressed: {
                    window.inspectorProduct = productCard.productData
                    if (mouse.button === Qt.RightButton) {
                        productActions.popup()
                        return
                    }
                    pressX = mouse.x
                    pressY = mouse.y
                    dragging = false
                }
                onPositionChanged: {
                    if (!pressed || productCard.inactive)
                        return
                    var dx = mouse.x - pressX
                    var dy = mouse.y - pressY
                    if (!dragging && Math.sqrt(dx * dx + dy * dy) >= 8) {
                        dragging = true
                        beginProductDrag(productMouse, mouse.x, mouse.y, productCard.productData)
                    }
                    if (dragging)
                        updateProductDrag(productMouse, mouse.x, mouse.y, productCard.productData)
                }
                onReleased: {
                    if (dragging)
                        finishProductDrag(productMouse, mouse.x, mouse.y, productCard.productData)
                    else {
                        cancelProductDrag()
                        if (window.selectedNode() && !window.selectedSlotId) {
                            var inspectedProduct = productCard.productData
                            sceneBridge.dispatch(JSON.stringify({"name":"clear_selection"}))
                            Qt.callLater(function() { window.inspectorProduct = inspectedProduct })
                        }
                    }
                    dragging = false
                }
                onCanceled: {
                    dragging = false
                    cancelProductDrag()
                }
                onDoubleClicked: if (selectedSlotId && !productCard.inactive) bindProduct(productCard.productData)
                Menu {
                    id: productActions
                    MenuItem {
                        text: "Buscar foto no Banco SR"
                        onTriggered: window.openImageReviewFor(productCard.productData)
                    }
                    MenuItem {
                        text: "Pesquisar no Google Imagens"
                        onTriggered: sceneBridge.searchProductImage(productLabel(productCard.productData))
                    }
                    MenuItem {
                        text: "Colar imagem copiada"
                        onTriggered: {
                            var p = productCard.productData
                            sceneBridge.pasteProductImage(String(p.id || p.product_id || ""), productLabel(p))
                        }
                    }
                    MenuItem {
                        text: "Adicionar ou substituir imagem"
                        onTriggered: {
                            var p = productCard.productData
                            window.pendingImageProductId = String(p.id || p.product_id || "")
                            window.pendingImageProductName = productLabel(p)
                            productImageDialog.open()
                        }
                    }
                }
            }
        }
        Column {
            // Lista vazia: diz o que fazer e já leva até lá.
            objectName: "emptyProducts"
            anchors.centerIn: parent
            visible: window.products().length === 0
            spacing: 12
            Label { width: productList.width - 30; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
                    text: "Comece pela planilha"; font.pixelSize: 16; font.bold: true; color: window.uiColor("#152033", "auto") }
            Label { width: productList.width - 30; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
                    text: "Os produtos aparecem aqui, já com preço e foto. Depois é só montar."; font.pixelSize: 12; color: window.uiColor("#5B6E96", "auto") }
            LifeButton { host: window; anchors.horizontalCenter: parent.horizontalCenter; objectName: "emptyImport"; label: "Escolher planilha"; onClicked: sourceImportDialog.open() }
            MiniChip { host: window; anchors.horizontalCenter: parent.horizontalCenter; label: "Ver o passo a passo"; onClicked: studioHelp.open() }
        }
        Label {
            anchors.centerIn: parent
            visible: productList.count === 0 && window.products().length > 0
            text: "Nenhum produto com este filtro."
            width: productList.width - 30
            wrapMode: Text.WordWrap
            horizontalAlignment: Text.AlignHCenter
            color: window.uiColor("#94A3B8", "auto")
        }
    }
}
