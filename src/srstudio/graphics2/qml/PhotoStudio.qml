import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Editar foto: seleção inteligente, apagar e completar, recorte e cor. A foto original nunca é alterada.
// Posições vão para o Python em pontos da foto, qualquer que seja o zoom.
Rectangle {
    id: desk
    objectName: "photoStudio"
    property var host
    property string name: ""
    property var info: ({"open": false, "busy": "", "tone": {}, "width": 1, "height": 1})
    property string message: ""
    property string tool: photoBridge.smart ? "pincel" : "borracha"
    property string mode: "nova"  // nova, somar ou tirar
    property real brush: 60
    property real soft: 30
    property real zoom: 1
    property bool fitted: true
    property bool before: false  // segurando "Ver original"
    property bool shape: false  // a ferramenta marca um retângulo
    property var stroke: []
    property var source: null  // ponto de onde o carimbo copia
    property var offset: null
    property var tone: ({})  // o que os controles mostram enquanto são arrastados
    property bool bank: false
    readonly property bool busy: String(info.busy || "") !== ""
    readonly property bool smart: photoBridge.smart
    readonly property color tint: "#2C4BFA"
    readonly property var tools: [
        {"group": "Selecionar", "id": "pincel", "label": "Pincel inteligente", "smart": true, "hint": "Passe em cima do objeto: a seleção cresce até a borda dele. Alt tira, Shift soma."},
        {"group": "Selecionar", "id": "caixa", "label": "Caixa", "smart": true, "hint": "Arraste um quadro em volta do objeto e ele é recortado sozinho."},
        {"group": "Selecionar", "id": "laco", "label": "Laço", "smart": false, "hint": "Contorne à mão a parte que você quer."},
        {"group": "Corrigir", "id": "sujeira", "label": "Apagar sujeira", "smart": true, "hint": "Passe em cima de etiqueta, reflexo ou mancha. O lugar é completado com o que há em volta."},
        {"group": "Corrigir", "id": "carimbo", "label": "Carimbo", "smart": false, "hint": "Alt + clique escolhe de onde copiar. Depois pinte por cima do defeito."},
        {"group": "Recortar", "id": "borracha", "label": "Borracha", "smart": false, "hint": "Deixa transparente por onde passa."},
        {"group": "Recortar", "id": "restaurar", "label": "Restaurar", "smart": false, "hint": "Traz a foto original de volta por onde passa."},
        {"group": "Recortar", "id": "cortar", "label": "Cortar", "smart": false, "hint": "Arraste um quadro. O que ficar de fora sai da foto."},
        {"group": "Ver", "id": "mao", "label": "Mover", "smart": false, "hint": "Arrasta a foto na tela. A barra de espaço faz o mesmo em qualquer ferramenta."}]
    readonly property var current: tools.find(function(t) { return t.id === desk.tool })
    readonly property bool brushing: ["pincel", "sujeira", "carimbo", "borracha", "restaurar"].indexOf(tool) >= 0
    readonly property var controls: [["light", "Luz"], ["contrast", "Contraste"], ["shadows", "Clarear sombras"], ["highlights", "Partes claras"], ["warmth", "Quente ou frio"],
                                     ["color", "Cor"], ["red", "Vermelho da carne"], ["clarity", "Definição"], ["sharp", "Nitidez"]]
    color: ink("#E9EEF7")

    function ink(value) { return host.uiColor(value, "auto") }
    function act(action, values) {
        if (busy) return
        message = ""
        photoBridge.act(action, JSON.stringify(values || {}))
    }
    function fit() {
        fitted = true
        zoom = Math.min((stage.width - 60) / Math.max(1, info.width), (stage.height - 60) / Math.max(1, info.height), 6)
        photo.x = (stage.width - info.width * zoom) / 2
        photo.y = (stage.height - info.height * zoom) / 2
    }
    function zoomAt(factor, x, y) {
        var next = Math.max(.05, Math.min(16, zoom * factor))
        photo.x = x - (x - photo.x) * next / zoom
        photo.y = y - (y - photo.y) * next / zoom
        zoom = next
        fitted = false
    }
    function point(mouse) { return [(mouse.x - photo.x) / zoom, (mouse.y - photo.y) / zoom] }
    function leave() {
        if (info.changed && !leaving.visible) { leaving.open(); return }
        photoBridge.close()
    }

    Connections {
        target: photoBridge
        function onStateChanged(raw) {
            var next = JSON.parse(raw), was = desk.info
            desk.info = Object.assign({}, was, next)
            if (next.message !== undefined) desk.message = next.message
            if (next.tone && !sliding.running) desk.tone = next.tone
            if (next.open && !was.open) desk.brush = Math.max(6, Math.max(next.width, next.height) / 14)
            if (next.width && (next.width !== was.width || next.height !== was.height || desk.fitted)) desk.fit()
        }
    }
    Connections { target: photoBridge; function onClosed(message) { desk.host.photoDone(message) } }
    Timer { id: sliding; interval: 400 }  // enquanto corre, a pessoa ainda está com o controle na mão
    onWidthChanged: if (fitted && info.open) Qt.callLater(fit)
    onHeightChanged: if (fitted && info.open) Qt.callLater(fit)

    Shortcut { sequences: [StandardKey.Undo]; enabled: desk.visible; onActivated: desk.act("undo") }
    Shortcut { sequences: [StandardKey.Redo]; enabled: desk.visible; onActivated: desk.act("redo") }
    Shortcut { sequence: "Escape"; enabled: desk.visible && !leaving.visible; onActivated: desk.info.selected ? desk.act("select_none") : desk.leave() }
    Shortcut { sequence: "Delete"; enabled: desk.visible && !!desk.info.selected; onActivated: desk.act("cut") }
    Shortcut { sequence: "["; enabled: desk.visible; onActivated: desk.brush = Math.max(4, desk.brush / 1.2) }
    Shortcut { sequence: "]"; enabled: desk.visible; onActivated: desk.brush = Math.min(600, desk.brush * 1.2) }
    Shortcut { sequence: "Ctrl+0"; enabled: desk.visible; onActivated: desk.fit() }

    component Heading: Label { font.bold: true; font.pixelSize: 13; color: desk.ink("#152033") }
    component Note: Label { Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 11; color: desk.ink("#5B6E96") }
    component Tap: Rectangle {
        id: tap
        property string text: ""
        property string hint: ""
        property bool chosen: false
        property bool strong: false
        property color tone: desk.tint
        signal clicked()
        implicitWidth: label.implicitWidth + 22
        implicitHeight: 32
        radius: 8
        opacity: enabled ? 1 : .42
        color: chosen || strong ? tone : mouse.containsMouse ? desk.ink("#E9EEFB") : desk.ink("#FFFFFF")
        border.color: chosen || strong ? tone : desk.host.uiColor("#CFD9EA", "border")
        Label { id: label; anchors.centerIn: parent; text: tap.text; font.pixelSize: 12; font.bold: tap.chosen || tap.strong; color: tap.chosen || tap.strong ? "#FFFFFF" : desk.ink("#152033") }
        MouseArea { id: mouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: tap.clicked() }
        ToolTip.visible: hint !== "" && mouse.containsMouse
        ToolTip.delay: 450
        ToolTip.text: hint
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // ---- Barra de cima -------------------------------------------------------
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 54
            color: desk.ink("#FFFFFF")
            border.color: desk.host.uiColor("#E5EAF4", "border")
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16; anchors.rightMargin: 14
                spacing: 8
                Label { text: "Editar foto"; font.pixelSize: 18; font.bold: true; color: desk.ink("#111B38") }
                Label { Layout.fillWidth: true; text: desk.name; elide: Text.ElideRight; font.pixelSize: 12; color: desk.ink("#5B6E96") }
                Tap { objectName: "photoUndo"; text: "Desfazer"; hint: desk.info.undo ? "Desfazer: " + desk.info.undo : ""; enabled: !!desk.info.can_undo && !desk.busy; onClicked: desk.act("undo") }
                Tap { objectName: "photoRedo"; text: "Refazer"; enabled: !!desk.info.can_redo && !desk.busy; onClicked: desk.act("redo") }
                Rectangle {
                    implicitWidth: compare.implicitWidth + 22; implicitHeight: 32; radius: 8
                    color: desk.before ? desk.tint : desk.ink("#FFFFFF")
                    border.color: desk.host.uiColor("#CFD9EA", "border")
                    Label { id: compare; anchors.centerIn: parent; text: "Segure para ver a original"; font.pixelSize: 12; color: desk.before ? "#FFFFFF" : desk.ink("#152033") }
                    MouseArea { objectName: "photoCompare"; anchors.fill: parent; onPressed: desk.before = true; onReleased: desk.before = false; onCanceled: desk.before = false }
                }
                Tap { objectName: "photoCancel"; text: "Cancelar"; onClicked: desk.leave() }
                Tap { objectName: "photoUse"; text: "Usar no encarte"; strong: true; tone: "#EA580C"; enabled: !!desk.info.open && !desk.busy; onClicked: photoBridge.use(desk.bank) }
            }
        }

        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 0

            // ---- Ferramentas -------------------------------------------------------
            Rectangle {
                Layout.fillHeight: true
                Layout.preferredWidth: 168
                color: desk.ink("#F7F9FD")
                ColumnLayout {
                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                    anchors.margins: 12
                    spacing: 5
                    Repeater {
                        model: desk.tools
                        delegate: ColumnLayout {
                            id: toolRow
                            required property var modelData
                            required property int index
                            Layout.fillWidth: true
                            spacing: 5
                            Note { visible: toolRow.index === 0 || desk.tools[toolRow.index - 1].group !== toolRow.modelData.group; Layout.topMargin: toolRow.index ? 6 : 0; text: toolRow.modelData.group }
                            Tap {
                                objectName: "photoTool_" + toolRow.modelData.id
                                Layout.fillWidth: true
                                text: toolRow.modelData.label
                                hint: toolRow.modelData.hint
                                chosen: desk.tool === toolRow.modelData.id
                                enabled: desk.smart || !toolRow.modelData.smart
                                onClicked: desk.tool = toolRow.modelData.id
                            }
                        }
                    }
                    Note { visible: !desk.smart; Layout.topMargin: 8; text: "As ferramentas inteligentes não vieram nesta instalação. Atualize o SR Studio." }
                }
            }

            // ---- A foto ----------------------------------------------------------------
            Item {
                id: stage
                objectName: "photoStage"
                Layout.fillWidth: true
                Layout.fillHeight: true
                clip: true
                Rectangle { anchors.fill: parent; color: desk.ink("#DDE4F0") }
                Item {
                    id: photo
                    width: desk.info.width * desk.zoom
                    height: desk.info.height * desk.zoom
                    visible: !!desk.info.open
                    Image { anchors.fill: parent; source: "icons/xadrez.png"; fillMode: Image.Tile; smooth: false }
                    Image {
                        objectName: "photoView"
                        anchors.fill: parent
                        cache: false
                        smooth: true
                        mipmap: true
                        source: desk.info.serial ? (desk.before ? "image://photodesk/original/" : "image://photodesk/view/") + desk.info.serial : ""
                        fillMode: desk.before ? Image.PreserveAspectFit : Image.Stretch
                    }
                    Image {
                        anchors.fill: parent
                        cache: false
                        visible: !!desk.info.selected && !desk.before
                        source: desk.info.selected ? "image://photodesk/marks/" + desk.info.serial : ""
                    }
                    Rectangle { anchors.fill: parent; color: "transparent"; border.color: "#94A3B8" }
                }
                Canvas {
                    // O traço que está sendo feito, antes de a ferramenta agir.
                    id: trail
                    anchors.fill: parent
                    visible: desk.stroke.length > 0
                    onPaint: {
                        var pen = getContext("2d")
                        pen.reset()
                        var path = desk.stroke
                        if (!path.length) return
                        var px = function(p) { return photo.x + p[0] * desk.zoom }, py = function(p) { return photo.y + p[1] * desk.zoom }
                        if (desk.shape) {
                            var a = path[0], b = path[path.length - 1]
                            pen.strokeStyle = "#2C4BFA"; pen.lineWidth = 2
                            pen.fillStyle = "rgba(44,75,250,.12)"
                            pen.fillRect(px(a), py(a), px(b) - px(a), py(b) - py(a))
                            pen.strokeRect(px(a), py(a), px(b) - px(a), py(b) - py(a))
                            return
                        }
                        pen.strokeStyle = desk.tool === "laco" ? "#2C4BFA" : desk.tool === "sujeira" ? "rgba(220,38,38,.45)" : "rgba(44,75,250,.40)"
                        pen.lineWidth = desk.tool === "laco" ? 2 : Math.max(2, desk.brush * desk.zoom)
                        pen.lineCap = "round"; pen.lineJoin = "round"
                        pen.beginPath()
                        pen.moveTo(px(path[0]), py(path[0]))
                        for (var i = 1; i < path.length; ++i) pen.lineTo(px(path[i]), py(path[i]))
                        if (path.length === 1) pen.lineTo(px(path[0]) + .1, py(path[0]))
                        pen.stroke()
                    }
                }
                Rectangle {
                    // Tamanho do pincel, ou a ponta que copia no carimbo.
                    visible: desk.brushing && pointer.containsMouse && !desk.busy && !pointer.panning
                    width: desk.brush * desk.zoom; height: width; radius: width / 2
                    x: pointer.mouseX - width / 2; y: pointer.mouseY - height / 2
                    color: "transparent"; border.color: "#FFFFFF"; border.width: 2
                    Rectangle { anchors.fill: parent; anchors.margins: -1; radius: width / 2; color: "transparent"; border.color: "#1E293B" }
                }
                Rectangle {
                    readonly property var at: desk.source === null ? [0, 0] : desk.offset && desk.stroke.length ? [desk.stroke[desk.stroke.length - 1][0] + desk.offset[0], desk.stroke[desk.stroke.length - 1][1] + desk.offset[1]] : desk.source
                    visible: desk.tool === "carimbo" && desk.source !== null
                    width: 18; height: 18; radius: 9
                    x: photo.x + at[0] * desk.zoom - 9; y: photo.y + at[1] * desk.zoom - 9
                    color: "#55FFFFFF"; border.color: "#EA580C"; border.width: 2
                }
                MouseArea {
                    id: pointer
                    objectName: "photoPointer"
                    property bool panning: false
                    property real lastX: 0
                    property real lastY: 0
                    anchors.fill: parent
                    hoverEnabled: true
                    focus: true
                    acceptedButtons: Qt.LeftButton | Qt.MiddleButton
                    cursorShape: desk.busy ? Qt.BusyCursor : panning || desk.tool === "mao" || space.held ? Qt.OpenHandCursor : desk.brushing ? Qt.BlankCursor : Qt.CrossCursor
                    onPressed: function(mouse) {
                        lastX = mouse.x; lastY = mouse.y
                        panning = mouse.button === Qt.MiddleButton || desk.tool === "mao" || space.held
                        if (panning || desk.busy || !desk.info.open) return
                        var p = desk.point(mouse)
                        if (desk.tool === "carimbo") {
                            if (mouse.modifiers & Qt.AltModifier || desk.source === null) {
                                desk.source = p; desk.offset = null
                                desk.message = "Ponto marcado. Agora pinte por cima do defeito."
                                return
                            }
                            if (desk.offset === null) desk.offset = [desk.source[0] - p[0], desk.source[1] - p[1]]
                        }
                        desk.mode = mouse.modifiers & Qt.AltModifier ? "tirar" : mouse.modifiers & Qt.ShiftModifier ? "somar" : desk.joining
                        desk.shape = desk.tool === "caixa" || desk.tool === "cortar"
                        desk.stroke = [p]
                        trail.requestPaint()
                    }
                    onPositionChanged: function(mouse) {
                        if (panning) {
                            photo.x += mouse.x - lastX; photo.y += mouse.y - lastY
                            lastX = mouse.x; lastY = mouse.y
                            desk.fitted = false
                            return
                        }
                        if (!pressed || !desk.stroke.length) return
                        var p = desk.point(mouse), last = desk.stroke[desk.stroke.length - 1]
                        if (!desk.shape && Math.hypot(p[0] - last[0], p[1] - last[1]) * desk.zoom < 2) return
                        desk.stroke = desk.shape ? [desk.stroke[0], p] : desk.stroke.concat([p])
                        trail.requestPaint()
                    }
                    onReleased: {
                        if (panning) { panning = false; return }
                        var path = desk.stroke
                        desk.stroke = []
                        if (!path.length) return
                        var a = path[0], b = path[path.length - 1]
                        if (desk.shape && (Math.abs(a[0] - b[0]) < 3 || Math.abs(a[1] - b[1]) < 3)) { desk.message = "Arraste para marcar uma área."; return }
                        switch (desk.tool) {
                        case "pincel": desk.act("select_brush", {"points": path, "size": desk.brush, "mode": desk.mode}); break
                        case "caixa": desk.act("select_box", {"x0": a[0], "y0": a[1], "x1": b[0], "y1": b[1], "mode": desk.mode}); break
                        case "laco": desk.act("select_lasso", {"points": path, "mode": desk.mode}); break
                        case "sujeira": desk.act("heal", {"points": path, "size": desk.brush}); break
                        case "carimbo": desk.act("stamp", {"points": path, "size": desk.brush, "dx": desk.offset[0], "dy": desk.offset[1], "soft": desk.soft}); break
                        case "borracha": desk.act("erase", {"points": path, "size": desk.brush, "soft": desk.soft}); break
                        case "restaurar": desk.act("restore", {"points": path, "size": desk.brush, "soft": desk.soft}); break
                        case "cortar": desk.act("crop", {"x0": a[0], "y0": a[1], "x1": b[0], "y1": b[1]}); break
                        }
                    }
                    onCanceled: { panning = false; desk.stroke = [] }
                    onWheel: function(wheel) {
                        if (wheel.modifiers & Qt.ControlModifier && desk.brushing) desk.brush = Math.max(4, Math.min(600, desk.brush * Math.pow(1.1, wheel.angleDelta.y / 120)))
                        else desk.zoomAt(Math.pow(1.15, wheel.angleDelta.y / 120), wheel.x, wheel.y)
                    }
                    Item {
                        id: space
                        property bool held: false
                        focus: true
                        Keys.onPressed: function(event) { if (event.key === Qt.Key_Space) { held = true; event.accepted = true } }
                        Keys.onReleased: function(event) { if (event.key === Qt.Key_Space && !event.isAutoRepeat) { held = false; event.accepted = true } }
                    }
                }
                Rectangle {
                    // Dica da ferramenta, ou o que aconteceu.
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.bottom; anchors.bottomMargin: 14
                    width: Math.min(parent.width - 30, tip.implicitWidth + 28); height: tip.height + 14; radius: 9
                    color: desk.message ? "#1E293B" : "#CC1E293B"
                    Label { id: tip; anchors.centerIn: parent; width: Math.min(implicitWidth, stage.width - 60); wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
                            text: desk.message || (desk.current ? desk.current.hint : ""); color: "#FFFFFF"; font.pixelSize: 12 }
                }
                Row {
                    anchors.right: parent.right; anchors.top: parent.top; anchors.margins: 10
                    spacing: 5
                    Tap { text: "−"; onClicked: desk.zoomAt(1 / 1.25, stage.width / 2, stage.height / 2) }
                    Tap { objectName: "photoFit"; text: Math.round(desk.zoom * 100) + "%"; hint: "Ajustar à tela (Ctrl + 0)"; onClicked: desk.fit() }
                    Tap { text: "+"; onClicked: desk.zoomAt(1.25, stage.width / 2, stage.height / 2) }
                }
                Rectangle {
                    visible: desk.busy && slow.late
                    anchors.centerIn: parent
                    width: 300; height: 104; radius: 12
                    color: desk.ink("#FFFFFF"); border.color: desk.host.uiColor("#CFD9EA", "border")
                    Timer { id: slow; property bool late: false; interval: 350; running: desk.busy; onTriggered: late = true; onRunningChanged: if (!running) late = false }
                    Column {
                        anchors.centerIn: parent
                        spacing: 9
                        Label { anchors.horizontalCenter: parent.horizontalCenter; text: String(desk.info.busy || ""); font.pixelSize: 13; font.bold: true; color: desk.ink("#152033") }
                        ProgressBar { width: 250; value: desk.info.share || 0; indeterminate: !(desk.info.share > 0) }
                        Tap { anchors.horizontalCenter: parent.horizontalCenter; text: "Parar"; implicitHeight: 26; onClicked: photoBridge.cancel() }
                    }
                }
            }

            // ---- O que fazer ---------------------------------------------------------------
            Rectangle {
                Layout.fillHeight: true
                Layout.preferredWidth: 292
                color: desk.ink("#F7F9FD")
                Flickable {
                    id: side
                    objectName: "photoSide"
                    anchors.fill: parent
                    anchors.margins: 14
                    clip: true
                    contentHeight: sideColumn.implicitHeight + 10
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: SlimBar {}
                    ColumnLayout {
                        id: sideColumn
                        width: side.width - 10
                        spacing: 7

                        RowLayout {
                            visible: desk.brushing
                            Layout.fillWidth: true
                            Heading { Layout.fillWidth: true; text: "Tamanho do pincel" }
                            Note { Layout.fillWidth: false; text: Math.round(desk.brush) }
                        }
                        Slider { objectName: "photoBrush"; visible: desk.brushing; Layout.fillWidth: true; from: 4; to: Math.max(80, Math.max(desk.info.width, desk.info.height) / 3); value: desk.brush; onMoved: desk.brush = value }
                        Note { visible: desk.brushing && desk.tool !== "pincel" && desk.tool !== "sujeira"; text: "Borda macia" }
                        Slider { visible: desk.brushing && desk.tool !== "pincel" && desk.tool !== "sujeira"; Layout.fillWidth: true; from: 0; to: 100; value: desk.soft; onMoved: desk.soft = value }

                        Heading { text: "Seleção" }
                        Tap { objectName: "photoSubject"; Layout.fillWidth: true; text: "Selecionar o produto"; hint: "Acha o objeto principal da foto"; enabled: desk.smart && !desk.busy; onClicked: desk.act("select_subject") }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 5
                            Repeater {
                                model: [["nova", "Nova"], ["somar", "Somar"], ["tirar", "Tirar"]]
                                delegate: Tap { required property var modelData; Layout.fillWidth: true; text: modelData[1]; chosen: desk.joining === modelData[0]; onClicked: desk.joining = modelData[0] }
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            visible: !!desk.info.selected
                            spacing: 6
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 5
                                Tap { Layout.fillWidth: true; text: "Inverter"; onClicked: desk.act("select_invert") }
                                Tap { Layout.fillWidth: true; text: "Limpar"; onClicked: desk.act("select_none") }
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                spacing: 5
                                Tap { Layout.fillWidth: true; text: "Aumentar"; onClicked: desk.act("select_edge", {"grow": 3}) }
                                Tap { Layout.fillWidth: true; text: "Diminuir"; onClicked: desk.act("select_edge", {"grow": -3}) }
                                Tap { Layout.fillWidth: true; text: "Amaciar"; hint: "Borda mais macia"; onClicked: desk.act("select_edge", {"smooth": 12}) }
                            }
                            Tap { objectName: "photoFill"; Layout.fillWidth: true; strong: true; tone: "#DC2626"; text: "Apagar e completar o fundo"; enabled: desk.smart && !desk.busy; onClicked: desk.act("fill") }
                            Tap { objectName: "photoKeep"; Layout.fillWidth: true; text: "Deixar só a seleção"; hint: "Tira o fundo: o resto fica transparente"; onClicked: desk.act("keep") }
                            Tap { objectName: "photoCut"; Layout.fillWidth: true; text: "Deixar a seleção transparente"; onClicked: desk.act("cut") }
                            Tap { Layout.fillWidth: true; text: "Passar os ajustes só aqui"; hint: "Os ajustes de cor abaixo valem só para a seleção"; enabled: Object.keys(desk.tone).some(function(k) { return desk.tone[k] }); onClicked: desk.act("tone_here") }
                        }

                        Heading { Layout.topMargin: 8; text: "Ajustes prontos" }
                        Flow {
                            Layout.fillWidth: true
                            spacing: 5
                            Repeater {
                                model: JSON.parse(photoBridge.presetsJson)
                                delegate: Tap { required property var modelData; objectName: "photoPreset_" + modelData.id; text: modelData.label; enabled: !desk.busy; onClicked: desk.act("preset", {"name": modelData.id}) }
                            }
                        }
                        Heading { Layout.topMargin: 8; text: "Cor e luz" }
                        Repeater {
                            model: desk.controls
                            delegate: ColumnLayout {
                                id: control
                                required property var modelData
                                readonly property string key: modelData[0]
                                Layout.fillWidth: true
                                spacing: 0
                                RowLayout {
                                    Layout.fillWidth: true
                                    Note { text: control.modelData[1] }
                                    Note { Layout.fillWidth: false; text: String(desk.tone[control.key] || 0) }
                                }
                                Slider {
                                    objectName: "photoTone_" + control.key
                                    Layout.fillWidth: true
                                    implicitHeight: 24
                                    from: control.key === "red" ? 0 : -100; to: 100; stepSize: 1
                                    value: desk.tone[control.key] || 0
                                    onPressedChanged: { if (pressed) photoBridge.act("tone_start", "{}"); else { sliding.stop(); photoBridge.act("tone_done", JSON.stringify(desk.tone)) } }
                                    onMoved: {
                                        sliding.restart()
                                        var next = Object.assign({}, desk.tone)
                                        next[control.key] = Math.abs(value) < 3 ? 0 : Math.round(value)
                                        desk.tone = next
                                        photoBridge.act("tone_live", JSON.stringify(next))
                                    }
                                }
                            }
                        }
                        Tap { Layout.fillWidth: true; text: "Zerar os ajustes"; onClicked: desk.act("tone", {"light": 0, "contrast": 0, "shadows": 0, "highlights": 0, "warmth": 0, "color": 0, "red": 0, "clarity": 0, "sharp": 0}) }

                        Heading { Layout.topMargin: 8; text: "Girar" }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 5
                            Tap { Layout.fillWidth: true; text: "Esquerda"; onClicked: desk.act("turn", {"right": false}) }
                            Tap { objectName: "photoTurn"; Layout.fillWidth: true; text: "Direita"; onClicked: desk.act("turn", {"right": true}) }
                            Tap { Layout.fillWidth: true; text: "Espelhar"; onClicked: desk.act("flip") }
                        }
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 5
                            Note { text: "Endireitar" }
                            Tap { text: "−1°"; onClicked: desk.act("straighten", {"degrees": -1}) }
                            Tap { text: "+1°"; onClicked: desk.act("straighten", {"degrees": 1}) }
                        }
                        Tap { objectName: "photoReset"; Layout.fillWidth: true; Layout.topMargin: 8; text: "Voltar à foto original"; onClicked: desk.act("back_to_start") }
                        CheckBox {
                            objectName: "photoBank"
                            Layout.fillWidth: true
                            visible: desk.name !== ""
                            checked: desk.bank
                            text: "Usar esta foto sempre que o produto aparecer"
                            onToggled: desk.bank = checked
                            contentItem: Label { leftPadding: parent.indicator.width + 8; text: parent.text; wrapMode: Text.WordWrap; font.pixelSize: 12; color: desk.ink("#152033"); verticalAlignment: Text.AlignVCenter }
                        }
                    }
                }
            }
        }
    }
    property string joining: "nova"

    Dialog {
        id: leaving
        anchors.centerIn: parent
        modal: true
        width: 380
        title: "Sair sem usar as mudanças?"
        padding: 20; topPadding: 4
        background: CardBack { host: desk.host }
        header: CardHead { host: desk.host; text: leaving.title }
        contentItem: ColumnLayout {
            spacing: 14
            Label { Layout.fillWidth: true; wrapMode: Text.WordWrap; text: "A foto do encarte continua como estava."; font.pixelSize: 13; color: desk.ink("#425072") }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 9
                Push { objectName: "photoLeave"; text: "Sair"; implicitHeight: 32; onClicked: leaving.accept() }
                LifeButton { host: desk.host; objectName: "photoStay"; label: "Continuar editando"; onClicked: leaving.reject() }
            }
        }
        onAccepted: photoBridge.close()
    }
    Component.onCompleted: space.forceActiveFocus()
}
