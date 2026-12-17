import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Dialogs

// Copiar o estilo de um encarte: a foto fica à esquerda, com as ofertas marcadas
// por cima; à direita, a página do SR já com as cores e os lugares da foto.
Dialog {
    id: dialog
    objectName: "styleCopyDialog"
    required property var host
    property string photo: ""
    property var proposal: null
    property var preview: ({"offers": [], "photos": []})
    property string problem: ""
    property var styles: []
    property var seals: []
    property string colorKey: "background"
    readonly property bool assembled: ((host.scene || {}).pages || []).some(function(p) { return p.metadata && p.metadata.reference_flyer })
    readonly property var colorNames: ({"background": "Fundo", "background2": "Apoio", "price": "Etiqueta", "price_text": "Número", "card": "Cartão"})

    title: proposal ? "Copiar estilo · confira as áreas e as cores" : "Copiar o estilo de um encarte"
    modal: true
    anchors.centerIn: parent
    width: Math.min(proposal ? 1360 : 900, host.width - 60)
    height: proposal ? Math.min(860, host.height - 60) : 500
    padding: 18
    closePolicy: Popup.CloseOnEscape

    function start() {
        photo = ""; proposal = null; problem = ""
        reload()
        open()
    }
    function plain(message) { return String(message || "").replace(/^Erro: /, "") }
    function reload() {
        try {
            var found = JSON.parse(sceneBridge.styleListJson())
            styles = found.styles || []; seals = found.seals || []
        } catch (error) { styles = []; seals = [] }
    }
    function read(path) {
        problem = ""
        var found = {}
        try { found = JSON.parse(sceneBridge.readStyleJson(String(path))) } catch (error) { found = {"error": "Não consegui abrir esta imagem."} }
        if (found.error) { problem = found.error; return }
        found.name = ""; found.title = ""; found.seal = ""; found.name_place = "top"
        proposal = found
        photo = found.photo
        colorKey = "background"
        refresh()
    }
    function change(key, value) {
        var next = Object.assign({}, proposal)
        next[key] = value
        proposal = next
        later.restart()
    }
    function changeIn(group, key, value) {
        var inside = Object.assign({}, proposal[group])
        inside[key] = value
        change(group, inside)
    }
    function refresh() {
        if (!proposal) return
        var found = {}
        try { found = JSON.parse(sceneBridge.stylePreviewJson(JSON.stringify(proposal))) } catch (error) { return }
        if (found.error) { problem = found.error; return }
        problem = ""
        preview = found
    }
    function save(use) {
        var result = host.run({"name": "save_style", "style": proposal, "use": use})
        if (!result.ok) { problem = plain(result.message); return }
        host.styleSaved(String((result.payload || {}).id || ""))
        close()
    }
    Timer { id: later; interval: 140; onTriggered: dialog.refresh() }
    Shortcut { sequence: "Ctrl+V"; enabled: dialog.opened && !dialog.proposal; onActivated: dialog.read("clipboard:") }
    FileDialog {
        id: photoFile
        title: "Foto ou print do encarte"
        nameFilters: ["Imagens (*.jpg *.jpeg *.png *.webp *.bmp)"]
        onAccepted: dialog.read(selectedFile.toString())
    }
    header: RowLayout {
        Label { Layout.fillWidth: true; Layout.margins: 18; Layout.bottomMargin: 0; text: dialog.title; font.pixelSize: 17; font.bold: true; color: dialog.host.uiColor("#152033", "auto") }
        ToolButton { Layout.rightMargin: 10; Layout.topMargin: 10; text: "✕"; onClicked: dialog.close() }
    }
    background: Rectangle { radius: 14; color: dialog.host.uiColor("#FFFFFF", "auto"); border.width: 1; border.color: dialog.host.uiColor("#CFD9EA", "border") }

    component Note: Label {
        Layout.fillWidth: true
        wrapMode: Text.WordWrap
        font.pixelSize: 12
        color: dialog.host.uiColor("#5B6E96", "auto")
    }
    component Word: Text {
        property var spec: ({"cx": 0, "cy": 0, "px": 10, "color": "#000000"})
        x: spec.cx - width / 2; y: spec.cy - height / 2
        color: spec.color
        font.family: "SR Anton"; font.pixelSize: Math.max(4, spec.px)
    }
    component Heading: Label {
        font.bold: true
        font.pixelSize: 13
        color: dialog.host.uiColor("#152033", "auto")
    }
    component Pick: Rectangle {
        id: pick
        property string text: ""
        property bool chosen: false
        signal clicked()
        implicitWidth: pickText.implicitWidth + 20
        implicitHeight: 30
        radius: 8
        color: chosen ? "#2C4BFA" : pickMouse.containsMouse ? dialog.host.uiColor("#EEF2FB", "auto") : dialog.host.uiColor("#F8FAFD", "auto")
        border.color: chosen ? "#2C4BFA" : dialog.host.uiColor("#CFD9EA", "border")
        Label { id: pickText; anchors.centerIn: parent; text: pick.text; font.pixelSize: 12; color: pick.chosen ? "#FFFFFF" : dialog.host.uiColor("#152033", "auto") }
        MouseArea { id: pickMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: pick.clicked() }
    }

    // ---- Início: escolher a foto, ou usar um estilo já salvo ------------------
    ColumnLayout {
        anchors.fill: parent
        visible: !dialog.proposal
        spacing: 12
        Note {
            font.pixelSize: 13
            text: "Use a foto ou o print de qualquer encarte. O programa aproveita as cores, o lugar das ofertas e o formato do preço. "
                  + "O fundo é feito aqui, com o logo do SR: desenhos e marcas da foto não são copiados."
        }
        RowLayout {
            spacing: 10
            Button { objectName: "stylePhotoButton"; implicitHeight: 42; text: "Escolher foto"; highlighted: true; onClicked: photoFile.open() }
            Button { implicitHeight: 42; text: "Colar imagem (Ctrl+V)"; onClicked: dialog.read("clipboard:") }
        }
        Label { Layout.fillWidth: true; visible: dialog.problem !== ""; text: dialog.problem; wrapMode: Text.WordWrap; font.pixelSize: 13; font.bold: true; color: dialog.host.uiColor("#B42318", "auto") }
        Heading { Layout.topMargin: 6; text: dialog.styles.length ? "Seus estilos" : "Os estilos que você criar ficam aqui" }
        ListView {
            objectName: "styleList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            orientation: ListView.Horizontal
            spacing: 12
            clip: true
            model: dialog.styles
            ScrollBar.horizontal: ScrollBar {}
            delegate: ColumnLayout {
                id: styleCard
                required property var modelData
                property bool asking: false
                width: 136
                spacing: 4
                Image { Layout.preferredWidth: 128; Layout.preferredHeight: 160; source: styleCard.modelData.preview_url; asynchronous: true; fillMode: Image.PreserveAspectFit }
                Label { Layout.fillWidth: true; text: styleCard.modelData.label; elide: Text.ElideRight; font.bold: true; font.pixelSize: 12; color: dialog.host.uiColor("#152033", "auto") }
                RowLayout {
                    spacing: 4
                    Pick {
                        visible: dialog.assembled && !styleCard.asking
                        text: "Usar"
                        onClicked: {
                            var result = dialog.host.run({"name": "change_campaign", "campaign_id": styleCard.modelData.id})
                            if (result.ok) dialog.close(); else dialog.problem = dialog.plain(result.message)
                        }
                    }
                    Pick {
                        text: styleCard.asking ? "Apagar mesmo" : "Apagar"
                        onClicked: {
                            if (!styleCard.asking) { styleCard.asking = true; return }
                            var result = dialog.host.run({"name": "delete_style", "id": styleCard.modelData.id})
                            if (!result.ok) dialog.problem = dialog.plain(result.message)
                            dialog.host.styleSaved("")
                            dialog.reload()
                        }
                    }
                    Pick { visible: styleCard.asking; text: "Não"; onClicked: styleCard.asking = false }
                }
            }
        }
    }

    // ---- Conferência -----------------------------------------------------------
    RowLayout {
        anchors.fill: parent
        visible: !!dialog.proposal
        spacing: 18

        ColumnLayout {
            Layout.fillHeight: true
            Layout.fillWidth: false
            Layout.preferredWidth: 400
            Layout.maximumWidth: 400
            spacing: 6
            Heading { text: dialog.proposal ? "Ofertas na foto: " + dialog.proposal.cells.length : "" }
            Note {
                text: !dialog.proposal ? "" : dialog.proposal.found
                      ? "Arraste uma área para mudar de lugar, ou o canto para mudar o tamanho. Clique duas vezes na foto para marcar outra oferta."
                      : "Não achei os preços nesta foto. Arraste as áreas até as ofertas."
                color: dialog.proposal && !dialog.proposal.found ? dialog.host.uiColor("#B45309", "auto") : dialog.host.uiColor("#5B6E96", "auto")
            }
            Item {
                id: photoSpace
                Layout.fillWidth: true
                Layout.fillHeight: true
                Image {
                    id: photoImage
                    objectName: "stylePhoto"
                    readonly property real ratio: dialog.proposal ? dialog.proposal.ratio : 1.25
                    width: Math.min(photoSpace.width, photoSpace.height / ratio)
                    height: width * ratio
                    anchors.horizontalCenter: parent.horizontalCenter
                    source: dialog.photo
                    autoTransform: true
                    asynchronous: true
                    sourceSize.width: 900
                    MouseArea {
                        anchors.fill: parent
                        onDoubleClicked: function(mouse) {
                            if (dialog.proposal.cells.length >= 17) return
                            var like = dialog.proposal.cells[0] || [0, 0, .3, .2]
                            var cell = [Math.max(0, Math.min(1 - like[2], mouse.x / width - like[2] / 2)), Math.max(0, Math.min(1 - like[3], mouse.y / height - like[3] / 2)), like[2], like[3]]
                            dialog.change("cells", dialog.proposal.cells.concat([cell]))
                        }
                    }
                    Repeater {
                        model: dialog.proposal ? dialog.proposal.cells.length : 0
                        delegate: Rectangle {
                            id: area
                            required property int index
                            readonly property var cell: dialog.proposal && dialog.proposal.cells[index] ? dialog.proposal.cells[index] : [0, 0, .1, .1]
                            x: cell[0] * photoImage.width; y: cell[1] * photoImage.height
                            width: cell[2] * photoImage.width; height: cell[3] * photoImage.height
                            color: areaMouse.containsMouse || areaMouse.pressed ? "#402C4BFA" : "#1A2C4BFA"
                            border.width: 2; border.color: "#2C4BFA"
                            radius: 4
                            function commit() {
                                var cells = dialog.proposal.cells.slice()
                                cells[index] = [x / photoImage.width, y / photoImage.height, width / photoImage.width, height / photoImage.height]
                                dialog.change("cells", cells)
                            }
                            MouseArea {
                                id: areaMouse
                                property real fromX: 0
                                property real fromY: 0
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.SizeAllCursor
                                onPressed: function(mouse) { fromX = mouse.x; fromY = mouse.y }
                                onPositionChanged: function(mouse) {
                                    if (!pressed) return
                                    area.x = Math.max(0, Math.min(photoImage.width - area.width, area.x + mouse.x - fromX))
                                    area.y = Math.max(0, Math.min(photoImage.height - area.height, area.y + mouse.y - fromY))
                                }
                                onReleased: area.commit()
                            }
                            Rectangle {
                                width: 22; height: 22; radius: 11
                                anchors.horizontalCenter: parent.right; anchors.verticalCenter: parent.top
                                anchors.horizontalCenterOffset: -11; anchors.verticalCenterOffset: 11
                                visible: dialog.proposal && dialog.proposal.cells.length > 1
                                color: "#B42318"
                                Label { anchors.centerIn: parent; text: "✕"; color: "#FFFFFF"; font.pixelSize: 11; font.bold: true }
                                MouseArea {
                                    anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                    onClicked: dialog.change("cells", dialog.proposal.cells.filter(function(_cell, at) { return at !== area.index }))
                                }
                            }
                            Rectangle {
                                width: 18; height: 18; radius: 4
                                anchors.right: parent.right; anchors.bottom: parent.bottom
                                color: "#2C4BFA"; border.width: 2; border.color: "#FFFFFF"
                                MouseArea {
                                    anchors.fill: parent; anchors.margins: -5
                                    cursorShape: Qt.SizeFDiagCursor
                                    onPositionChanged: function(mouse) {
                                        var at = mapToItem(photoImage, mouse.x, mouse.y)
                                        area.width = Math.max(30, Math.min(photoImage.width - area.x, at.x - area.x))
                                        area.height = Math.max(30, Math.min(photoImage.height - area.y, at.y - area.y))
                                    }
                                    onReleased: area.commit()
                                }
                            }
                        }
                    }
                }
            }
        }

        ColumnLayout {
            Layout.fillHeight: true
            Layout.fillWidth: false
            Layout.preferredWidth: 330
            Layout.maximumWidth: 330
            spacing: 8
            Heading { text: "Nome do estilo" }
            TextField {
                id: styleName
                objectName: "styleName"
                Layout.fillWidth: true
                maximumLength: 40
                placeholderText: "Super Sexta"
                text: dialog.proposal ? dialog.proposal.name : ""
                onTextEdited: dialog.change("name", text)
            }
            Heading { text: "Topo do encarte" }
            ComboBox {
                objectName: "styleSeal"
                Layout.fillWidth: true
                model: ["Título escrito"].concat(dialog.seals.map(function(s) { return s.name }))
                currentIndex: !dialog.proposal || !dialog.proposal.seal ? 0 : 1 + dialog.seals.findIndex(function(s) { return s.id === dialog.proposal.seal })
                onActivated: function(index) { dialog.change("seal", index ? dialog.seals[index - 1].id : "") }
            }
            TextField {
                Layout.fillWidth: true
                maximumLength: 40
                visible: !!dialog.proposal && (dialog.proposal.seal === "" || dialog.proposal.seal === "sr:logo:103" || dialog.proposal.seal === "sr:logo:123")
                placeholderText: styleName.text || "Título que aparece no encarte"
                text: dialog.proposal ? dialog.proposal.title : ""
                onTextEdited: dialog.change("title", text)
            }
            Heading { text: "Cores" }
            RowLayout {
                Layout.fillWidth: true
                spacing: 6
                Repeater {
                    model: ["background", "background2", "price", "price_text", "card"]
                    delegate: ColumnLayout {
                        id: swatch
                        required property string modelData
                        readonly property string value: dialog.proposal ? String(dialog.proposal.colors[modelData] || "") : ""
                        Layout.fillWidth: true
                        Layout.preferredWidth: 10
                        spacing: 2
                        Rectangle {
                            Layout.fillWidth: true
                            implicitHeight: 34
                            radius: 8
                            color: swatch.value || "transparent"
                            border.width: dialog.colorKey === swatch.modelData ? 3 : 1
                            border.color: dialog.colorKey === swatch.modelData ? "#2C4BFA" : dialog.host.uiColor("#CFD9EA", "border")
                            Label { anchors.centerIn: parent; visible: swatch.value === ""; text: "Sem"; font.pixelSize: 11; color: dialog.host.uiColor("#5B6E96", "auto") }
                            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: dialog.colorKey = swatch.modelData }
                        }
                        Label { Layout.fillWidth: true; horizontalAlignment: Text.AlignHCenter; text: dialog.colorNames[swatch.modelData]; font.pixelSize: 11; color: dialog.host.uiColor("#5B6E96", "auto") }
                    }
                }
            }
            Flow {
                Layout.fillWidth: true
                spacing: 5
                Repeater {
                    model: dialog.proposal ? dialog.proposal.palette.concat(["#FFFFFF", "#111111"]) : []
                    delegate: Rectangle {
                        id: tone
                        required property string modelData
                        width: 24; height: 24; radius: 12
                        color: modelData
                        border.width: 1; border.color: dialog.host.uiColor("#94A3B8", "border")
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: dialog.changeIn("colors", dialog.colorKey, tone.modelData) }
                    }
                }
                TextField {
                    width: 92; height: 26
                    font.pixelSize: 11
                    placeholderText: "#RRGGBB"
                    text: dialog.proposal ? String(dialog.proposal.colors[dialog.colorKey] || "") : ""
                    validator: RegularExpressionValidator { regularExpression: /#[0-9A-Fa-f]{6}/ }
                    onAccepted: dialog.changeIn("colors", dialog.colorKey, text.toUpperCase())
                }
                Pick { visible: dialog.colorKey === "card"; implicitHeight: 26; text: "Sem cartão"; onClicked: dialog.changeIn("colors", "card", "") }
            }
            Heading { text: "Etiqueta do preço" }
            Flow {
                Layout.fillWidth: true
                spacing: 5
                Repeater {
                    model: [["round", "Arredondada"], ["box", "Reta"], ["pill", "Pílula"], ["circle", "Círculo"], ["none", "Sem etiqueta"]]
                    delegate: Pick {
                        required property var modelData
                        text: modelData[1]
                        chosen: !!dialog.proposal && dialog.proposal.price.shape === modelData[0]
                        onClicked: dialog.changeIn("price", "shape", modelData[0])
                    }
                }
            }
            Flow {
                Layout.fillWidth: true
                spacing: 5
                Repeater {
                    model: [["left", "Esquerda"], ["center", "Centro"], ["right", "Direita"]]
                    delegate: Pick {
                        required property var modelData
                        text: modelData[1]
                        chosen: !!dialog.proposal && dialog.proposal.price.spot === modelData[0]
                        onClicked: dialog.changeIn("price", "spot", modelData[0])
                    }
                }
            }
            Heading { text: "Nome do produto" }
            Flow {
                Layout.fillWidth: true
                spacing: 5
                Repeater {
                    model: [["top", "Em cima"], ["bottom", "Embaixo do preço"]]
                    delegate: Pick {
                        required property var modelData
                        text: modelData[1]
                        chosen: !!dialog.proposal && dialog.proposal.name_place === modelData[0]
                        onClicked: dialog.change("name_place", modelData[0])
                    }
                }
            }
            Item { Layout.fillHeight: true }
            Label { Layout.fillWidth: true; visible: dialog.problem !== ""; text: dialog.problem; wrapMode: Text.WordWrap; font.pixelSize: 12; font.bold: true; color: dialog.host.uiColor("#B42318", "auto") }
            RowLayout {
                Layout.fillWidth: true
                Button { text: "Outra foto"; onClicked: { dialog.proposal = null; dialog.problem = "" } }
                Item { Layout.fillWidth: true }
                Button { objectName: "saveStyle"; text: "Salvar"; highlighted: !dialog.assembled; enabled: !!dialog.proposal && dialog.proposal.name.trim() !== ""; onClicked: dialog.save(false) }
                Button {
                    objectName: "saveAndUseStyle"
                    visible: dialog.assembled
                    highlighted: true
                    enabled: !!dialog.proposal && dialog.proposal.name.trim() !== ""
                    text: "Salvar e usar"
                    ToolTip.visible: hovered; ToolTip.text: "Troca o estilo das páginas já montadas. Ctrl+Z volta."
                    onClicked: dialog.save(true)
                }
            }
        }

        Item {
            id: sheetSpace
            Layout.fillHeight: true
            Layout.fillWidth: true
            Item {
                id: sheet
                objectName: "stylePreview"
                readonly property real ratio: Math.min(sheetSpace.width / 1080, sheetSpace.height / 1350)
                width: 1080 * ratio; height: 1350 * ratio
                anchors.centerIn: parent
                clip: true
                Item {
                    width: 1080; height: 1350
                    scale: sheet.ratio
                    transformOrigin: Item.TopLeft
                    Image { anchors.fill: parent; source: dialog.preview.background || ""; asynchronous: false; cache: false }
                    Repeater {
                        model: dialog.preview.offers
                        delegate: Item {
                            id: offer
                            required property var modelData
                            required property int index
                            Repeater {
                                model: offer.modelData.plates
                                delegate: Rectangle {
                                    required property var modelData
                                    x: modelData.rect[0]; y: modelData.rect[1]; width: modelData.rect[2]; height: modelData.rect[3]
                                    z: modelData.z
                                    radius: modelData.radius_ratio * Math.min(width, height)
                                    color: modelData.fill; opacity: modelData.opacity === undefined ? 1 : modelData.opacity
                                }
                            }
                            Image {
                                x: offer.modelData.image[0]; y: offer.modelData.image[1]; z: 20
                                width: offer.modelData.image[2]; height: offer.modelData.image[3]
                                source: (dialog.preview.photos || []).length ? dialog.preview.photos[offer.index % dialog.preview.photos.length] : ""
                                fillMode: Image.PreserveAspectFit
                                asynchronous: true
                                sourceSize.width: 400; sourceSize.height: 400
                            }
                            Word { z: 60; spec: offer.modelData.name; text: "PRODUTO" }
                            Word { z: 60; spec: offer.modelData.currency; text: "R$" }
                            Word { z: 60; spec: offer.modelData.integer; text: "19" }
                            Word { z: 60; spec: offer.modelData.cents; text: ",90" }
                            Word { z: 60; spec: offer.modelData.unit; text: "KG" }
                        }
                    }
                }
            }
        }
    }
}
