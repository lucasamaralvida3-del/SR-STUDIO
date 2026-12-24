import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic  // o desenho próprio do Windows ignora o fundo pedido: letra branca em caixa branca
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

// Contorno e alças do que está selecionado.
// Peça do GraphicsEditor.qml: usa o que a janela oferece (window, scene, sceneBridge).
Item {
    id: selectionOverlay
    objectName: "selectionOverlay"
    visible: !smartSlotEditMode && anchorNode && page && effectiveVisible(anchorNode) && window.inlineTextId === "" && !pen.active
    readonly property var frame: anchorNode && window.liveRectId === String(anchorNode.id) && window.liveRect
        ? window.liveRect : (anchorNode ? anchorNode.transform : window.blankNode.transform)
    x: visible ? (Number(frame.x) + window.liveOffset(anchorNode, "x")) * zoom : 0
    y: visible ? (Number(frame.y) + window.liveOffset(anchorNode, "y")) * zoom : 0
    width: visible ? Math.max(1, Number(frame.width) * zoom) : 1
    height: visible ? Math.max(1, Number(frame.height) * zoom) : 1
    rotation: visible ? (window.liveRotationId === String(anchorNode.id) ? window.liveRotation
                                                             : Number(anchorNode.transform.rotation || 0)) : 0
    z: 200000

    Rectangle { anchors.fill: parent; color: "transparent"; border.width: 2; border.color: "#0F5BD8" }
    Rectangle { x: parent.width / 2; y: -30; width: 1; height: 30; color: "#0F5BD8" }
    Rectangle {
        id: rotateHandle
        width: 13
        height: 13
        radius: 7
        x: parent.width / 2 - 6.5
        y: -42
        color: "white"
        border.width: 2
        border.color: "#0F5BD8"
        MouseArea {
            anchors.fill: parent
            cursorShape: Qt.CrossCursor
            enabled: !!anchorNode && !effectiveLocked(anchorNode)
            preventStealing: true
            property real pressAngle: 0
            property real startRotation: 0
            function angleAt(px, py) {
                // Medido na página: a moldura gira junto e não serve de referência.
                var point = mapToItem(sheet, px, py)
                var dx = point.x - (selectionOverlay.x + selectionOverlay.width / 2)
                var dy = point.y - (selectionOverlay.y + selectionOverlay.height / 2)
                return Math.atan2(dy, dx) * 180 / Math.PI + 90
            }
            function turned(mouse) {
                var delta = angleAt(mouse.x, mouse.y) - pressAngle
                while (delta > 180) delta -= 360
                while (delta < -180) delta += 360
                var target = startRotation + delta
                if ((mouse.modifiers & Qt.ShiftModifier) !== 0)
                    return Math.round(target / 15) * 15
                var straight = Math.round(target / 45) * 45
                return Math.abs(target - straight) < 3 ? straight : target
            }
            onPositionChanged: function(mouse) {
                if (!pressed || !anchorNode) return
                window.liveRotation = turned(mouse)
                window.liveRotationId = String(anchorNode.id)
            }
            onCanceled: window.liveRotationId = ""
            onPressed: function(mouse) {
                pressAngle = angleAt(mouse.x, mouse.y)
                startRotation = anchorNode ? Number(anchorNode.transform.rotation || 0) : 0
            }
            onReleased: function(mouse) {
                if (anchorNode && window.liveRotationId !== "")
                    sceneBridge.dispatch(JSON.stringify({"name":"rotate","angle":turned(mouse),"snap":null}))
                window.liveRotationId = ""
            }
        }
    }

    Repeater {
        model: [
            {"dir":"nw","fx":0,"fy":0,"cursor":Qt.SizeFDiagCursor},
            {"dir":"n","fx":0.5,"fy":0,"cursor":Qt.SizeVerCursor},
            {"dir":"ne","fx":1,"fy":0,"cursor":Qt.SizeBDiagCursor},
            {"dir":"e","fx":1,"fy":0.5,"cursor":Qt.SizeHorCursor},
            {"dir":"se","fx":1,"fy":1,"cursor":Qt.SizeFDiagCursor},
            {"dir":"s","fx":0.5,"fy":1,"cursor":Qt.SizeVerCursor},
            {"dir":"sw","fx":0,"fy":1,"cursor":Qt.SizeBDiagCursor},
            {"dir":"w","fx":0,"fy":0.5,"cursor":Qt.SizeHorCursor}
        ]
        delegate: Rectangle {
            required property var modelData
            width: 11; height: 11; radius: 2
            x: modelData.fx * selectionOverlay.width - width / 2
            y: modelData.fy * selectionOverlay.height - height / 2
            color: "white"
            border.width: 2
            border.color: "#0F5BD8"
            MouseArea {
                anchors.fill: parent
                cursorShape: modelData.cursor
                preventStealing: true
                property real pressX: 0
                property real pressY: 0
                property var startRect: null
                property var target: null
                function boundsAt(mouse) {
                    var point = mapToItem(sheet, mouse.x, mouse.y)
                    var shift = (mouse.modifiers & Qt.ShiftModifier) !== 0
                    // Cantos mantêm a proporção; Shift solta. Lados da foto cortam.
                    var corner = modelData.dir.length === 2 && target.kind !== "rect" && target.kind !== "ellipse"
                    return window.handleRect(startRect, modelData.dir, (point.x - pressX) / zoom,
                                             (point.y - pressY) / zoom, corner ? !shift : shift)
                }
                onPressed: function(mouse) {
                    window.finishPhotoScale()
                    var point = mapToItem(sheet, mouse.x, mouse.y)
                    pressX = point.x
                    pressY = point.y
                    target = anchorNode && !effectiveLocked(anchorNode) ? anchorNode : null
                    startRect = target ? window.photoFullRect(target) : null
                }
                onPositionChanged: function(mouse) {
                    if (!pressed || !target || !startRect)
                        return
                    window.liveScalesText = modelData.dir.length === 2
                    if (window.isProductPhoto(target) && modelData.dir.length === 1
                            && Math.abs(Number(target.style.zoom || 1) - 1) < 0.0001)
                        window.liveCropId = String(target.id)
                    window.liveRect = boundsAt(mouse)
                    window.liveRectId = String(target.id)
                }
                onReleased: function(mouse) {
                    if (!target || !startRect || window.liveRectId !== String(target.id)) {
                        window.clearLiveRect()
                        return
                    }
                    var shown = window.liveRect
                    if (window.liveCropId !== "") {
                        window.run({"name": "crop_photo", "node_id": target.id, "x": shown.x, "y": shown.y,
                                    "width": shown.width, "height": shown.height})
                        window.clearLiveRect()
                    } else if (window.isProductPhoto(target)) {
                        window.commitPhotoRect()
                    } else if (modelData.dir.length === 2 && target.kind !== "rect" && target.kind !== "ellipse") {
                        window.run({"name": "scale_element", "node_id": target.id, "x": shown.x, "y": shown.y,
                                    "width": shown.width, "height": shown.height})
                        window.clearLiveRect()
                    } else {
                        var point = mapToItem(sheet, mouse.x, mouse.y)
                        sceneBridge.dispatch(JSON.stringify({
                            "name": "resize_handle",
                            "node_id": target.id,
                            "handle": modelData.dir,
                            "dx": (point.x - pressX) / zoom,
                            "dy": (point.y - pressY) / zoom,
                            "keep_ratio": (mouse.modifiers & Qt.ShiftModifier) !== 0
                        }))
                        window.clearLiveRect()
                    }
                    target = null
                }
                onCanceled: window.clearLiveRect()
            }
        }
    }
}
