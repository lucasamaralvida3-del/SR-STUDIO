import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

// Painel "Efeitos": vale para texto, foto, forma e desenho. Cada efeito liga e desliga sozinho.
Rectangle {
    id: panel
    property var host
    property var node: null
    readonly property var catalog: JSON.parse(sceneBridge.effectsJson || '{"presets": [], "ranges": {}}')
    readonly property var look: visible && node && (host ? host.scene : sceneBridge.sceneJson) ? JSON.parse(sceneBridge.lookJson(String(node.id))) : ({})
    readonly property var effects: look.effects || ({})
    readonly property bool isText: !!node && node.kind === "text"
    readonly property bool isPhoto: !!node && node.kind === "image"
    readonly property bool isShape: !!node && ["rect", "ellipse", "path"].indexOf(node.kind) >= 0
    property string scope: "item"
    property string opened: ""
    property var copied: null
    property var waiting: null
    property string grip: ""  // marca os passos de um mesmo arrasto, para o Ctrl+Z voltar tudo de uma vez
    readonly property var kinds: [["shadow", "Sombra"], ["outline", "Contorno"], ["outline2", "Segundo contorno"], ["glow", "Brilho"], ["volume", "Volume 3D"], ["relief", "Relevo"]]
    readonly property var words: ({"opacity": "Força", "distance": "Distância", "angle": "Direção", "blur": "Maciez", "width": "Largura", "size": "Tamanho", "depth": "Altura", "strength": "Força"})
    radius: 12
    color: ink("#FFFFFF")
    border.color: host.uiColor("#CFD9EA", "border")
    onNodeChanged: if (!look.repeats) scope = "item"

    function ink(value) { return host.uiColor(value, "auto") }
    function send(values) {
        waiting = null
        host.run(Object.assign({"name": "set_effects", "scope": scope}, values))
    }
    function slide(command) {
        // Enquanto o controle é arrastado, manda no máximo uma mudança a cada 90 ms.
        waiting = Object.assign({"name": "set_effects", "scope": scope, "drag": grip}, command)
        if (!pace.running) pace.start()
    }
    function flush() { if (waiting) { var next = waiting; waiting = null; host.run(next) } }
    function effect(kind, values) { var patch = {}; patch[kind] = values; return {"effects": patch} }
    Timer { id: pace; interval: 90; onTriggered: panel.flush() }

    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: function(wheel) { wheel.accepted = true } }
    ColorDialog {
        id: colorDialog
        property var use: null
        onAccepted: if (use) use(String(selectedColor).toUpperCase().slice(0, 7))
        function pick(now, then) { use = then; selectedColor = now; open() }
    }

    component Note: Label { color: panel.ink("#5B6E96"); font.pixelSize: 11; wrapMode: Text.WordWrap }
    component Chip: Rectangle {
        id: chip
        property string text: ""
        property bool on: false
        property string hint: ""
        signal clicked()
        implicitWidth: chipLabel.implicitWidth + 18; implicitHeight: 28; radius: 7
        opacity: enabled ? 1 : .4
        color: on ? "#2C4BFA" : chipMouse.containsMouse ? panel.ink("#E8EEFF") : panel.ink("#F6F8FC")
        border.color: on ? "#2C4BFA" : panel.host.uiColor("#D5DDEA", "border")
        Label { id: chipLabel; anchors.centerIn: parent; text: chip.text; font.pixelSize: 11; font.bold: chip.on; color: chip.on ? "#FFFFFF" : panel.ink("#1C2B4D") }
        MouseArea { id: chipMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: chip.clicked() }
        ToolTip.visible: hint !== "" && chipMouse.containsMouse
        ToolTip.delay: 450
        ToolTip.text: hint
    }
    component Swatch: Rectangle {
        id: swatch
        property string shade: "#FFFFFF"
        signal chosen(string shade)
        implicitWidth: 30; implicitHeight: 22; radius: 6
        color: shade
        border.color: "#94A3B8"
        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: colorDialog.pick(swatch.shade, function(value) { swatch.chosen(value) }) }
    }
    component Measure: RowLayout {
        id: measure
        property string text: ""
        property real from: 0
        property real to: 100
        property real value: 0
        property real shown: 100  // multiplica só o número da tela
        signal moved(real value)
        Layout.fillWidth: true
        spacing: 6
        Note { Layout.preferredWidth: 66; text: measure.text; elide: Text.ElideRight; wrapMode: Text.NoWrap }
        Slider {
            id: measureSlider
            objectName: measure.objectName ? measure.objectName + "_slider" : ""
            Layout.fillWidth: true
            implicitHeight: 24
            from: measure.from; to: measure.to
            value: measure.value
            onPressedChanged: { if (pressed) panel.grip = "fx" + Date.now(); else panel.flush() }
            onMoved: measure.moved(value)
        }
        Note { Layout.preferredWidth: 30; horizontalAlignment: Text.AlignRight; wrapMode: Text.NoWrap; text: Math.round(measureSlider.value * measure.shown) }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: 12
        spacing: 8
        RowLayout {
            Layout.fillWidth: true
            Label { Layout.fillWidth: true; text: "Efeitos"; font.pixelSize: 17; font.bold: true; color: panel.ink("#152033") }
            ToolButton { text: "✕"; onClicked: panel.host.showEffects = false }
        }
        RowLayout {
            visible: !!panel.look.repeats
            Layout.fillWidth: true
            spacing: 4
            Repeater {
                model: [["item", "Só este", "Muda só o item escolhido"], ["page", "Iguais na página", "Todos os preços, nomes ou fotos desta página"], ["all", "Encarte todo", "Todas as páginas, e também as que forem montadas depois"]]
                delegate: Chip { required property var modelData; objectName: "fxScope_" + modelData[0]; Layout.fillWidth: true; text: modelData[1]; hint: modelData[2]; on: panel.scope === modelData[0]; onClicked: panel.scope = modelData[0] }
            }
        }
        Flickable {
            id: flick
            objectName: "effectsList"
            Layout.fillWidth: true; Layout.fillHeight: true
            clip: true
            contentHeight: body.implicitHeight + 8
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: SlimBar {}
            ColumnLayout {
                id: body
                width: flick.width - 10
                spacing: 8

                GridLayout {
                    Layout.fillWidth: true
                    columns: 2
                    columnSpacing: 6; rowSpacing: 6
                    Repeater {
                        model: panel.catalog.presets
                        delegate: Rectangle {
                            id: ready
                            required property var modelData
                            objectName: "fxPreset_" + modelData.id
                            Layout.fillWidth: true
                            Layout.preferredHeight: 92
                            radius: 9
                            color: readyMouse.containsMouse ? "#3B7A57" : "#2F6B4A"
                            border.color: readyMouse.containsMouse ? "#2C4BFA" : "transparent"; border.width: 2
                            Image { anchors.horizontalCenter: parent.horizontalCenter; y: 2; width: 128; height: 67; source: "image://srscene/amostra~" + ready.modelData.id; asynchronous: true; smooth: true; mipmap: true }
                            Label { anchors.bottom: parent.bottom; anchors.bottomMargin: 6; anchors.horizontalCenter: parent.horizontalCenter; text: ready.modelData.label; color: "#FFFFFF"; font.pixelSize: 11; font.bold: true }
                            MouseArea { id: readyMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: panel.send({"preset": ready.modelData.id}) }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 4
                    Chip { objectName: "fxCopy"; Layout.fillWidth: true; text: "Copiar"; hint: "Copia os efeitos deste item"; onClicked: panel.copied = {"effects": panel.look.effects, "curve": panel.look.curve, "gradient": panel.look.gradient, "size": panel.look.size} }
                    Chip { objectName: "fxPaste"; Layout.fillWidth: true; text: "Colar"; enabled: !!panel.copied; hint: "Põe neste item os efeitos copiados"; onClicked: panel.send({"look": panel.copied}) }
                    Chip { objectName: "fxClear"; Layout.fillWidth: true; text: "Tirar tudo"; onClicked: panel.send({"clear": true}) }
                }

                Repeater {
                    model: panel.kinds
                    delegate: ColumnLayout {
                        id: row
                        required property var modelData
                        readonly property string kind: modelData[0]
                        readonly property var values: panel.effects[kind] || null
                        Layout.fillWidth: true
                        spacing: 2
                        RowLayout {
                            Layout.fillWidth: true
                            Switch { objectName: "fxSwitch_" + row.kind; checked: !!row.values; onToggled: panel.send(panel.effect(row.kind, checked)) }
                            Label { Layout.fillWidth: true; text: row.modelData[1]; font.bold: !!row.values; font.pixelSize: 13; color: panel.ink("#152033") }
                            Swatch { visible: !!row.values && !!row.values.color; shade: row.values && row.values.color ? row.values.color : "#FFFFFF"; onChosen: function(shade) { panel.send(panel.effect(row.kind, {"color": shade})) } }
                        }
                        Repeater {
                            model: row.values ? Object.keys(panel.catalog.ranges[row.kind]) : []
                            delegate: Measure {
                                required property string modelData
                                readonly property var range: panel.catalog.ranges[row.kind][modelData]
                                objectName: "fx_" + row.kind + "_" + modelData
                                Layout.leftMargin: 8
                                text: panel.words[modelData]
                                from: modelData === "angle" ? 0 : range[0]; to: range[1]
                                shown: range[1] === 1 ? 100 : 1
                                value: row.values ? (modelData === "angle" ? (Number(row.values[modelData]) + 360) % 360 : Number(row.values[modelData])) : 0
                                onMoved: function(value) { var patch = {}; patch[modelData] = modelData === "depth" || modelData === "width" ? Math.max(.1, value) : value; panel.slide(panel.effect(row.kind, patch)) }
                            }
                        }
                    }
                }

                ColumnLayout {
                    visible: panel.isText
                    Layout.fillWidth: true
                    spacing: 2
                    Label { Layout.topMargin: 4; text: "Curvar o texto"; font.bold: true; font.pixelSize: 13; color: panel.ink("#152033") }
                    Measure { objectName: "fxCurve"; Layout.leftMargin: 8; text: "Curva"; from: -100; to: 100; shown: 1; value: Number(panel.look.curve || 0); onMoved: function(value) { panel.slide({"curve": Math.abs(value) < 4 ? 0 : value}) } }
                }
                ColumnLayout {
                    visible: !panel.isPhoto
                    Layout.fillWidth: true
                    spacing: 4
                    readonly property var stops: panel.look.gradient ? panel.look.gradient.stops : null
                    id: fade
                    function set(first, second, angle) { return {"gradient": {"colors": [first, second], "angle": angle}} }
                    RowLayout {
                        Layout.fillWidth: true
                        Switch { objectName: "fxGradient"; checked: !!fade.stops; onToggled: panel.send(checked ? fade.set("#FFE45C", "#F97316", 90) : {"gradient": null}) }
                        Label { Layout.fillWidth: true; text: "Degradê"; font.bold: !!fade.stops; font.pixelSize: 13; color: panel.ink("#152033") }
                        Swatch { visible: !!fade.stops; shade: fade.stops ? fade.stops[0].color : "#FFFFFF"; onChosen: function(value) { panel.send(fade.set(value, fade.stops[1].color, panel.look.gradient.angle)) } }
                        Swatch { visible: !!fade.stops; shade: fade.stops ? fade.stops[1].color : "#FFFFFF"; onChosen: function(value) { panel.send(fade.set(fade.stops[0].color, value, panel.look.gradient.angle)) } }
                    }
                    Measure { visible: !!fade.stops; Layout.leftMargin: 8; text: "Direção"; from: 0; to: 360; shown: 1; value: panel.look.gradient ? Number(panel.look.gradient.angle) : 0
                              onMoved: function(value) { panel.slide(fade.set(fade.stops[0].color, fade.stops[1].color, value)) } }
                }
                ColumnLayout {
                    visible: panel.isShape
                    Layout.fillWidth: true
                    spacing: 4
                    RowLayout {
                        Layout.fillWidth: true
                        Label { Layout.fillWidth: true; text: "Cor da forma"; font.pixelSize: 13; color: panel.ink("#152033") }
                        Repeater {
                            model: ["#E11D2E", "#FFD21F", "#0B4EA2", "#16803C", "#FFFFFF", "#111827"]
                            delegate: Swatch { required property string modelData; implicitWidth: 20; implicitHeight: 20; shade: modelData; MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: panel.host.run({"name": "shape_style", "fill": parent.modelData}) } }
                        }
                        Swatch { shade: panel.node && panel.node.style && /^#/.test(String(panel.node.style.fill)) ? String(panel.node.style.fill) : "#FFFFFF"; onChosen: function(value) { panel.host.run({"name": "shape_style", "fill": value}) } }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Label { Layout.fillWidth: true; text: "Linha"; font.pixelSize: 13; color: panel.ink("#152033") }
                        Swatch { shade: panel.node && panel.node.style && /^#/.test(String(panel.node.style.stroke)) ? String(panel.node.style.stroke) : "#FFFFFF"; onChosen: function(value) { panel.host.run({"name": "shape_style", "stroke": value, "stroke_width": Math.max(3, Number(panel.node.style.stroke_width || 0))}) } }
                    }
                    Measure { Layout.leftMargin: 8; text: "Largura"; from: 0; to: 40; shown: 1; value: panel.node && panel.node.style ? Number(panel.node.style.stroke_width || 0) : 0
                              onMoved: function(value) { panel.waiting = {"name": "shape_style", "stroke_width": value, "drag": panel.grip}; if (!pace.running) pace.start() } }
                }
                Measure {
                    Layout.topMargin: 4
                    text: "Opacidade"; from: 0.05; to: 1; value: Number(panel.look.opacity === undefined ? 1 : panel.look.opacity)
                    onMoved: function(value) { panel.waiting = {"name": "set_opacity", "opacity": value, "drag": panel.grip}; if (!pace.running) pace.start() }
                }
            }
        }
    }
}
