import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic  // o desenho próprio do Windows ignora o fundo pedido: letra branca em caixa branca
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

// Uma peça da página (texto, foto, forma) com o clique e o arrasto dela.
// Peça do GraphicsEditor.qml: usa o que a janela oferece (window, scene, sceneBridge).
Item {
    id: nodeItem
    objectName: "sceneNode-" + String(modelData.id || "")
    required property int index
    // A peça só é refeita quando ela mesma mudou. Uma ligação direta com a lista
    // refazia todas as peças da página a cada movimento de uma só.
    property var modelData: window.blankNode
    function take() {
        var next = window.paintNodes[index] || window.blankNode
        if (next !== modelData)
            modelData = next
    }
    Component.onCompleted: take()
    onIndexChanged: take()
    Connections {
        target: window
        function onPaintNodesChanged() { nodeItem.take() }
    }
    readonly property bool liveSized: window.liveRectId !== "" && window.liveRectId === String(modelData.id)
    // During drag move/re-size the *actual slot artwork*,
    // including its imported product image, at GPU speed.
    readonly property var fastBounds: liveSized && window.liveRect ? window.liveRect : window.liveSlotNodeRect(modelData)
    x: (Number(fastBounds.x) + window.liveOffset(modelData, "x")) * zoom
    y: (Number(fastBounds.y) + window.liveOffset(modelData, "y")) * zoom
    width: Math.max(1, Number(fastBounds.width) * zoom)
    height: Math.max(1, Number(fastBounds.height) * zoom)
    // Canto arrastado: a letra acompanha a caixa já durante o movimento.
    readonly property real letterScale: liveSized && window.liveRect && window.liveScalesText
        ? Math.min(window.liveRect.width / Math.max(1, modelData.transform.width),
                   window.liveRect.height / Math.max(1, modelData.transform.height)) : 1
    readonly property bool liveCropped: window.liveCropId !== "" && window.liveCropId === String(modelData.id)
    // Efeitos, curva e degradê vêm prontos do mesmo desenho da exportação.
    readonly property var fx: modelData.metadata && modelData.metadata.fx && !liveCropped ? modelData.metadata.fx : null
    rotation: window.liveRotationId !== "" && window.liveRotationId === String(modelData.id)
              ? window.liveRotation : Number(modelData.transform.rotation || 0)
    opacity: effectiveOpacity(modelData)
    clip: liveCropped
    visible: !!modelData.id && (modelData.kind !== "group" || isSelected(modelData))

    Rectangle {
        anchors.fill: parent
        visible: !nodeItem.fx && ((modelData.kind === "rect" && !hasCustomPath(modelData)) || modelData.kind === "group")
        color: modelData.kind === "group" ? "transparent" : (modelData.style.fill || "transparent")
        border.width: modelData.kind === "group" ? 1 : Number(modelData.style.stroke_width || 0) * zoom
        border.color: modelData.kind === "group" ? "#0F5BD866" : (modelData.style.stroke || "transparent")
        radius: modelData.kind === "group" ? 0 : (Number(modelData.style.radius || 0) > 0 ? Number(modelData.style.radius) * zoom : Number(modelData.style.radius_ratio || 0) * Math.min(width, height))
    }
    Canvas {
        id: customPathCanvas
        anchors.fill: parent
        visible: !nodeItem.fx && (modelData.kind === "rect" || modelData.kind === "path") && hasCustomPath(modelData)
        renderTarget: Canvas.FramebufferObject
        renderStrategy: Canvas.Threaded
        onWidthChanged: requestPaint()
        onHeightChanged: requestPaint()
        onVisibleChanged: if (visible) requestPaint()
        property var paintedNode: modelData
        onPaintedNodeChanged: if (visible) requestPaint()
        Component.onCompleted: requestPaint()
        onPaint: {
            var ctx = getContext("2d")
            ctx.reset()
            ctx.clearRect(0, 0, width, height)
            var spec = modelData.metadata.custom_path || {}
            var paths = spec.paths || []
            for (var p = 0; p < paths.length; ++p) {
                var path = paths[p]
                var sourceW = Math.max(0.0001, Number(path.width || spec.width || 1))
                var sourceH = Math.max(0.0001, Number(path.height || spec.height || 1))
                var sx = width / sourceW
                var sy = height / sourceH
                ctx.beginPath()
                var commands = path.commands || []
                for (var c = 0; c < commands.length; ++c) {
                    var command = commands[c]
                    var pts = command.points || []
                    if (command.op === "M" && pts.length)
                        ctx.moveTo(Number(pts[0][0]) * sx, Number(pts[0][1]) * sy)
                    else if (command.op === "L" && pts.length)
                        ctx.lineTo(Number(pts[0][0]) * sx, Number(pts[0][1]) * sy)
                    else if (command.op === "C" && pts.length >= 3)
                        ctx.bezierCurveTo(Number(pts[0][0]) * sx, Number(pts[0][1]) * sy, Number(pts[1][0]) * sx, Number(pts[1][1]) * sy, Number(pts[2][0]) * sx, Number(pts[2][1]) * sy)
                    else if (command.op === "Q" && pts.length >= 2)
                        ctx.quadraticCurveTo(Number(pts[0][0]) * sx, Number(pts[0][1]) * sy, Number(pts[1][0]) * sx, Number(pts[1][1]) * sy)
                    else if (command.op === "Z")
                        ctx.closePath()
                }
                var fill = String(modelData.style.fill || "transparent")
                if (fill !== "transparent" && fill !== "none" && fill !== "") {
                    ctx.fillStyle = fill
                    ctx.fill()
                }
                var strokeWidth = Number(modelData.style.stroke_width || 0) * zoom
                var stroke = String(modelData.style.stroke || "transparent")
                if (strokeWidth > 0 && stroke !== "transparent" && stroke !== "none" && stroke !== "") {
                    ctx.lineWidth = strokeWidth
                    ctx.strokeStyle = stroke
                    ctx.stroke()
                }
            }
        }
    }
    Rectangle {
        anchors.fill: parent
        visible: !nodeItem.fx && modelData.kind === "ellipse"
        radius: width / 2
        color: modelData.style.fill || "transparent"
        border.width: Number(modelData.style.stroke_width || 0) * zoom
        border.color: modelData.style.stroke || "transparent"
    }
    Text {
        property bool fitTextInside: !!modelData.style.fit_inside_box || String(modelData.style.semantic_fit_policy || "").toLowerCase() === "overflow_only"
        anchors.fill: parent
        anchors.leftMargin: textInset(modelData.style, "left")
        anchors.topMargin: textInset(modelData.style, "top")
        anchors.rightMargin: textInset(modelData.style, "right")
        anchors.bottomMargin: textInset(modelData.style, "bottom")
        visible: !nodeItem.fx && modelData.kind === "text" && window.inlineTextId !== String(modelData.id)
        clip: true
        text: modelData.style.single_line
              ? String(modelData.text || "").replace(/\\s+/g, " ").trim()
              : (modelData.text || "")
        color: modelData.style.color || "#111827"
        font.family: modelData.style.font_family || "Segoe UI"
        font.pixelSize: Math.max(4, Number(modelData.style.font_size || 20) * (String(modelData.style.font_size_unit || "pt") === "pt" ? 1.333333 : 1) * zoom * nodeItem.letterScale)
        font.bold: Number(modelData.style.font_weight || 400) >= 700
        font.italic: !!modelData.style.italic
        font.letterSpacing: Number(modelData.style.letter_spacing || 0) * zoom
        horizontalAlignment: modelData.style.align === "left" ? Text.AlignLeft : modelData.style.align === "right" ? Text.AlignRight : Text.AlignHCenter
        verticalAlignment: modelData.style.v_align === "top" ? Text.AlignTop : modelData.style.v_align === "bottom" ? Text.AlignBottom : Text.AlignVCenter
        wrapMode: (modelData.style.single_line || modelData.style.nowrap) ? Text.NoWrap : Text.WordWrap
        maximumLineCount: modelData.style.single_line ? 1 : 2147483647
        // HorizontalFit shrinks text horizontally, never stacks words.
        fontSizeMode: modelData.style.single_line ? Text.HorizontalFit : (fitTextInside ? Text.Fit : Text.FixedSize)
        // Respect the existing slot typography contract at every zoom.
        // The PNG/PDF renderer already uses min_font_size.
        minimumPixelSize: Math.max(1, Number(modelData.style.min_font_size || 4) * zoom)
        elide: fitTextInside ? Text.ElideNone : (modelData.style.nowrap ? Text.ElideNone : Text.ElideRight)
        lineHeightMode: textLineHeightMode(modelData.style)
        lineHeight: textLineHeight(modelData.style)
    }
    Image {
        id: nodeImage
        anchors.fill: parent
        visible: !nodeItem.fx && (modelData.kind === "image" || modelData.kind === "background") && !(modelData.kind === "image" && modelData.metadata && modelData.metadata.manual_item_slot_child)
        source: imageSource(modelData)
        fillMode: modelData.style.fit === "cover" ? Image.PreserveAspectCrop : modelData.style.fit === "fill" ? Image.Stretch : Image.PreserveAspectFit
        horizontalAlignment: Image.AlignHCenter
        verticalAlignment: Image.AlignVCenter
        mirror: !!modelData.style.flip_x
        mirrorVertically: !!modelData.style.flip_y
        clip: fillMode === Image.PreserveAspectCrop
        asynchronous: true
        cache: true
        mipmap: !(modelData.metadata && modelData.metadata.campaign_art)
        sourceSize.width: modelData.metadata && modelData.metadata.campaign_art
            ? Math.min(4096, Math.max(1200, Number(modelData.transform.width || 1080) * 1.5)) : -1
        sourceSize.height: modelData.metadata && modelData.metadata.campaign_art
            ? Math.min(4096, Math.max(1400, Number(modelData.transform.height || 1350) * 1.5)) : -1
        smooth: true
    }
    EffectImage {
        visible: !!nodeItem.fx && window.inlineTextId !== String(modelData.id)
        picture: nodeItem.fx
        // Esticado ao vivo, o espaço do efeito acompanha o tamanho do item.
        sideways: nodeItem.width / Math.max(1, modelData.transform.width)
        updown: nodeItem.height / Math.max(1, modelData.transform.height)
    }
    SceneImage {
        // No corte ao vivo a foto fica parada e só a janela dela muda.
        x: nodeItem.liveCropped ? (modelData.transform.x - nodeItem.fastBounds.x) * zoom : 0
        y: nodeItem.liveCropped ? (modelData.transform.y - nodeItem.fastBounds.y) * zoom : 0
        width: nodeItem.liveCropped ? modelData.transform.width * zoom : parent.width
        height: nodeItem.liveCropped ? modelData.transform.height * zoom : parent.height
        visible: !nodeItem.fx && modelData.kind === "image" && !!(modelData.metadata && modelData.metadata.manual_item_slot_child)
        sourceUrl: imageSource(modelData)
        fit: String(modelData.style.fit || "contain")
        imageZoom: nodeItem.liveSized ? 1 : Number(modelData.style.zoom || 1)
        zoomFromContain: true
        focusX: Number(modelData.style.focus_x === undefined ? 0.5 : modelData.style.focus_x)
        focusY: Number(modelData.style.focus_y === undefined ? 0.5 : modelData.style.focus_y)
        cropLeft: Number((modelData.style.crop || {}).l || 0)
        cropTop: Number((modelData.style.crop || {}).t || 0)
        cropRight: Number((modelData.style.crop || {}).r || 0)
        cropBottom: Number((modelData.style.crop || {}).b || 0)
        flipX: !!modelData.style.flip_x
        flipY: !!modelData.style.flip_y
    }
    MouseArea {
        id: nodeMouse
        anchors.fill: parent
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        // Selecting on press emitted sceneChanged and rebuilt the
        // delegate mid-drag; selection now happens when the drag starts.
        // Deslocamento manual: começa depois de 3 px e a foto acompanha
        // o cursor desde o ponto clicado, sem salto.
        property real pressX: 0
        property real pressY: 0
        property bool dragging: false
        property bool copying: false
        // The selection rectangle owns pointer gestures
        // only in slot edit mode. In normal mode images
        // and text remain independently selectable.
        enabled: !smartSlotEditMode && !effectiveLocked(modelData)
        preventStealing: true
        Menu {
            id: imageContext
            MenuItem {
                text: "Editar foto"
                onTriggered: window.openPhoto(modelData)
            }
            MenuItem {
                property var imageSlot: window.individualSlotForImage(modelData.id)
                visible: !!imageSlot
                text: imageSlot && Number(imageSlot.metadata.image_count || 1) === 2 ? "Uma imagem" : "Duas imagens"
                onTriggered: {
                    if (imageSlot)
                        sceneBridge.dispatch(JSON.stringify({
                            "name":"set_product_image_count", "slot_id":imageSlot.id,
                            "count":Number(imageSlot.metadata.image_count || 1) === 2 ? 1 : 2}))
                }
            }
            MenuItem {
                text: "Autoajustar imagem"
                onTriggered: sceneBridge.dispatch(JSON.stringify({"name":"auto_fit_product_image", "node_id":modelData.id}))
            }
            MenuItem {
                text: "Tirar o fundo da foto"
                onTriggered: sceneBridge.removeBackground(modelData.id)
            }
            MenuItem {
                text: "Restaurar zoom interno"
                visible: Math.abs(Number(modelData.style.zoom || 1) - 1) > 0.0001
                height: visible ? implicitHeight : 0
                onTriggered: sceneBridge.dispatch(JSON.stringify({"name":"crop", "node_id":modelData.id,
                    "fit":"contain", "zoom":1.0, "focus_x":0.5, "focus_y":0.5}))
            }
        }
        onPressed: function(mouse) {
            dragging = false
            if (mouse.button === Qt.RightButton) {
                if (window.isProductPhoto(modelData))
                    imageContext.popup()
                return
            }
            window.finishPhotoScale()
            window.finishInlineText(true)
            sheet.forceActiveFocus()
            copying = (mouse.modifiers & Qt.AltModifier) !== 0
            var point = mapToItem(sheet, mouse.x, mouse.y)
            pressX = point.x
            pressY = point.y
        }
        onPositionChanged: function(mouse) {
            if (!(mouse.buttons & Qt.LeftButton))
                return
            var point = mapToItem(sheet, mouse.x, mouse.y)
            var dx = point.x - pressX
            var dy = point.y - pressY
            if (!dragging) {
                if (dx * dx + dy * dy < 9)
                    return
                dragging = true
                window.beginNodeDrag(modelData, false, false)
            }
            // Antes de mover: depois, o próprio item já mudou de lugar.
            window.trackOfferOverStrip(nodeMouse, mouse.x, mouse.y, modelData)
            window.dragTo(dx / zoom, dy / zoom, (mouse.modifiers & Qt.ControlModifier) !== 0,
                          (mouse.modifiers & Qt.ShiftModifier) !== 0)
        }
        onCanceled: {
            dragging = false
            window.dragHoverPage = ""
            window.cancelNodeDrag()
        }
        onWheel: function(wheel) {
            if (!window.isProductPhoto(modelData) || !anchorNode || anchorNode.id !== modelData.id ||
                    (wheel.modifiers & Qt.ControlModifier) !== 0 || wheel.angleDelta.y === 0) {
                wheel.accepted = false
                return
            }
            // Aumenta ou diminui a foto inteira, a partir do centro.
            window.scalePhoto(modelData, Math.pow(1.08, wheel.angleDelta.y / 120))
            wheel.accepted = true
        }
        onReleased: function(mouse) {
            if (mouse.button === Qt.RightButton)
                return
            if (dragging) {
                dragging = false
                if (window.dropOfferOnStrip(modelData))
                    return
                // Alt + arrastar: solta uma cópia e o original volta ao lugar.
                if (copying || (mouse.modifiers & Qt.AltModifier) !== 0)
                    window.commitNodeCopy()
                else
                    window.commitNodeDrag(modelData)
                return
            }
            var shift = (mouse.modifiers & Qt.ShiftModifier) !== 0
            var ctrl = (mouse.modifiers & Qt.ControlModifier) !== 0
            sceneBridge.selectNodeAdvanced(String(modelData.id), shift, ctrl)
        }
        onDoubleClicked: {
            sceneBridge.selectNodeAdvanced(modelData.id, false, false)
            if (modelData.kind === "text" && window.isPriceText(modelData))
                window.editProductOf(modelData)
            else if (modelData.kind === "text")
                window.startInlineText(modelData)
            else if (modelData.kind === "image" && !effectiveLocked(modelData))
                window.openPhoto(modelData)
        }
    }
}
