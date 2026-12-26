import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic  // o desenho próprio do Windows ignora o fundo pedido: letra branca em caixa branca
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

// Faixa de baixo: as páginas do encarte.
// Peça do GraphicsEditor.qml: usa o que a janela oferece (window, scene, sceneBridge).
Rectangle {
    objectName: "pagesBar"
    // Usados pelo resto do Estúdio.
    property alias pageStrip: pageStrip
    Layout.fillWidth: true
    Layout.preferredHeight: 116
    visible: studioSection !== 9
    radius: 12
    color: window.uiColor("#FFFFFF", "auto")
    border.color: window.uiColor("#E4E9F4", "border")
    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 5; anchors.rightMargin: 13
        anchors.topMargin: 2; anchors.bottomMargin: 2
        spacing: 12
        Flickable {
            // Encarte com muitas páginas: a faixa rola em vez de empurrar os botões para fora.
            id: pageFlick
            objectName: "pageFlick"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.maximumWidth: contentWidth
            Layout.horizontalStretchFactor: 1000  // o vão ao lado do zoom só cresce depois que todas as páginas cabem
            contentWidth: pageRow.implicitWidth + 16
            contentHeight: height
            clip: true
            interactive: contentWidth > width + 1 && !productDragActive
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.horizontal: SlimBar {}
            WheelHandler {
                acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                onWheel: function(event) {
                    var step = event.angleDelta.y || event.angleDelta.x
                    pageFlick.contentX = Math.max(0, Math.min(pageFlick.contentWidth - pageFlick.width, pageFlick.contentX - step))
                }
            }
            function showActive() {
                var index = window.pageNumber(String(scene.active_page_id || "")) - 1
                var left = index * 88
                if (index < 0 || contentWidth <= width) contentX = 0
                else if (left < contentX) contentX = left
                else if (left + 100 > contentX + width) contentX = Math.min(contentWidth - width, left + 100 - width)
            }
            readonly property string activeId: String(scene.active_page_id || "")
            onActiveIdChanged: Qt.callLater(showActive)
            onContentWidthChanged: Qt.callLater(showActive)
            RowLayout {
                id: pageRow
                x: 8
                anchors.verticalCenter: parent.verticalCenter
                spacing: 12
                Repeater {
                    id: pageStrip
                    model: (scene.pages || []).length
                    delegate: Rectangle {
                        required property int index
                        readonly property var modelData: (scene.pages || [])[index] || ({})
                        Layout.preferredWidth: 76
                        Layout.preferredHeight: 92
                        radius: 8
                        readonly property bool receiving: window.dragHoverPage !== "" && window.dragHoverPage === modelData.id
                        z: receiving ? 5 : 0
                        scale: receiving ? 1.16 : hot ? 1.05 : 1
                        readonly property bool hot: pageMouse.containsMouse || pageLayoutMouse.containsMouse || pageDeleteMouse.containsMouse
                        Behavior on scale { NumberAnimation { duration: 120 } }
                        readonly property int problems: (window.flyerCheck.rows || []).filter(function(row) { return row.page_id === modelData.id && row.level === "error" }).length
                        color: window.uiColor("#FDFEFF", "auto")
                        border.color: receiving ? "#16A34A" : modelData.id === scene.active_page_id ? window.uiColor("#365CFF", "border") : window.uiColor("#E2E7F2", "border")
                        border.width: receiving ? 3 : modelData.id === scene.active_page_id ? 2 : 1
                        Rectangle {
                            visible: parent.receiving
                            z: 10
                            anchors.horizontalCenter: parent.horizontalCenter
                            anchors.top: parent.top; anchors.topMargin: 26
                            width: receivingLabel.implicitWidth + 14; height: 22; radius: 11
                            color: "#16A34A"
                            Text { id: receivingLabel; anchors.centerIn: parent; text: "+1 = " + (window.offerCount(modelData.id) + 1); color: "#FFFFFF"; font.pixelSize: 11; font.bold: true }
                        }
                        ColumnLayout {
                            anchors.fill: parent
                            anchors.margins: 4
                            spacing: 3
                            Item {
                                id: miniature
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                property string raw: window.thumbData[index] || ""
                                property var art: raw ? JSON.parse(raw) : ({"w": 1080, "h": 1350, "bg": "#FFFFFF", "n": []})
                                Rectangle {
                                    anchors.centerIn: parent
                                    readonly property real ratio: Math.min(miniature.width / miniature.art.w, miniature.height / miniature.art.h)
                                    width: Math.max(1, miniature.art.w * ratio)
                                    height: Math.max(1, miniature.art.h * ratio)
                                    color: miniature.art.bg
                                    border.color: window.uiColor("#DCE3EF", "border")
                                    clip: true
                                    // Miniatura fiel: o próprio encarte em escala reduzida.
                                    Item {
                                        width: miniature.art.w
                                        height: miniature.art.h
                                        scale: parent.ratio
                                        transformOrigin: Item.TopLeft
                                        Repeater {
                                            model: miniature.art.n
                                            delegate: Item {
                                                required property var modelData
                                                x: modelData.x; y: modelData.y
                                                width: modelData.w; height: modelData.h
                                                rotation: modelData.a
                                                Rectangle {
                                                    anchors.fill: parent
                                                    visible: modelData.k === "rect" || modelData.k === "ellipse"
                                                    color: modelData.c
                                                    radius: modelData.k === "ellipse" ? width / 2 : modelData.r
                                                }
                                                Image {
                                                    anchors.fill: parent
                                                    visible: modelData.s !== ""
                                                    source: modelData.s
                                                    asynchronous: true
                                                    fillMode: modelData.m
                                                    sourceSize.width: Math.max(1, Math.round(modelData.w * 0.2))
                                                    sourceSize.height: Math.max(1, Math.round(modelData.h * 0.2))
                                                }
                                                Text {
                                                    anchors.centerIn: parent
                                                    visible: modelData.k === "text"
                                                    text: modelData.t
                                                    color: modelData.c
                                                    font.family: modelData.f
                                                    font.pixelSize: modelData.p
                                                    horizontalAlignment: Text.AlignHCenter
                                                }
                                            }
                                        }
                                    }
                                }
                            }
                            Label {
                                text: modelData.name && modelData.name.indexOf("Montagem automática") === 0
                                    ? ((modelData.metadata && modelData.metadata.auto_promotion && modelData.metadata.auto_promotion.featured)
                                        ? ("★ Pág. " + (index + 1)) : ("Pág. " + (index + 1)))
                                    : (modelData.name || ("Página " + (index + 1)))
                                Layout.fillWidth: true
                                Layout.alignment: Qt.AlignHCenter
                                horizontalAlignment: Text.AlignHCenter
                                elide: Text.ElideRight
                                font.pixelSize: 9
                                color: modelData.id === scene.active_page_id ? window.uiColor("#2954F9", "auto") : window.uiColor("#79849D", "auto")
                            }
                        }
                        MouseArea {
                            id: pageMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            acceptedButtons: Qt.LeftButton | Qt.RightButton
                            onClicked: function(mouse) {
                                if (mouse.button === Qt.RightButton) {
                                    pageMenu.pageId = String(modelData.id)
                                    pageMenu.popup()
                                } else
                                    sceneBridge.dispatch(JSON.stringify({"name":"select_page","page_id":modelData.id}))
                            }
                        }
                        Rectangle {
                            visible: parent.problems > 0
                            anchors.right: parent.right; anchors.top: parent.top; anchors.margins: -5
                            width: 18; height: 18; radius: 9
                            color: "#DC2626"
                            border.width: 2; border.color: window.uiColor("#FFFFFF", "auto")
                            Text { anchors.centerIn: parent; text: parent.parent.problems; color: "#FFFFFF"; font.pixelSize: 10; font.bold: true }
                        }
                        Rectangle {
                            objectName: "pageDeleteButton-" + index
                            visible: (parent.hot || modelData.id === scene.active_page_id) && !window.flyerEmpty && !window.productDragActive
                            anchors.left: parent.left; anchors.top: parent.top; anchors.margins: -5
                            width: 22; height: 22; radius: 11
                            color: pageDeleteMouse.containsMouse ? "#DC2626" : window.uiColor("#FFFFFF", "auto")
                            border.width: 1.5; border.color: "#DC2626"
                            Text { anchors.centerIn: parent; anchors.verticalCenterOffset: -1; text: "×"; font.pixelSize: 17; font.bold: true; color: pageDeleteMouse.containsMouse ? "white" : "#DC2626" }
                            MouseArea {
                                id: pageDeleteMouse
                                anchors.fill: parent; anchors.margins: -2
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: window.removePage(modelData.id)
                            }
                            ToolTip.visible: pageDeleteMouse.containsMouse
                            ToolTip.text: "Excluir página " + (index + 1)
                        }
                        Rectangle {
                            objectName: "pageLayoutButton-" + index
                            visible: (parent.hot || modelData.id === scene.active_page_id)
                                     && Object.keys(modelData.slots || {}).length > 0
                            anchors.horizontalCenter: parent.horizontalCenter
                            anchors.bottom: parent.bottom
                            anchors.bottomMargin: 19
                            width: 70; height: 18; radius: 9
                            color: pageLayoutMouse.containsMouse ? "#1D3FD8" : "#365CFF"
                            Label { anchors.centerIn: parent; text: "Trocar layout"; font.pixelSize: 9; font.bold: true; color: "white" }
                            MouseArea {
                                id: pageLayoutMouse
                                anchors.fill: parent
                                hoverEnabled: true
                                cursorShape: Qt.PointingHandCursor
                                onClicked: window.openPageLayouts(modelData.id)
                            }
                        }
                    }
                }
            }
        }
        Rectangle {
            Layout.preferredWidth: 77
            Layout.preferredHeight: 92
            radius: 8
            color: window.uiColor("#FBFCFF", "auto")
            border.color: window.uiColor("#CBD7EB", "border")
            border.width: 1
            ColumnLayout {
                anchors.centerIn: parent
                Label { text: "+"; Layout.alignment: Qt.AlignHCenter; font.pixelSize: 25; color: window.uiColor("#425276", "auto") }
                Label { text: "Adicionar página"; Layout.alignment: Qt.AlignHCenter; font.pixelSize: 9; color: window.uiColor("#71809E", "auto") }
            }
            MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: sceneBridge.dispatch('{"name":"add_page"}') }
        }
        Rectangle {
            objectName: "deleteAllButton"
            visible: !window.flyerEmpty
            Layout.preferredWidth: 77
            Layout.preferredHeight: 92
            radius: 8
            color: deleteAllMouse.containsMouse ? window.uiColor("#FEECEC", "auto") : window.uiColor("#FBFCFF", "auto")
            border.color: deleteAllMouse.containsMouse ? "#DC2626" : window.uiColor("#CBD7EB", "border")
            ColumnLayout {
                anchors.centerIn: parent
                Label { text: "×"; Layout.alignment: Qt.AlignHCenter; font.pixelSize: 25; color: "#DC2626" }
                Label { text: "Excluir todas"; Layout.alignment: Qt.AlignHCenter; font.pixelSize: 9; color: window.uiColor("#71809E", "auto") }
            }
            MouseArea { id: deleteAllMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: deleteAllDialog.open() }
        }
        Item { Layout.fillWidth: true; Layout.horizontalStretchFactor: 1 }
        ToolButton { visible: window.advancedTools; text: "▦"; checkable: true; checked: showGrid; onClicked: showGrid = checked; ToolTip.text: "Grade"; ToolTip.visible: hovered }
        Label {
            visible: productDragActive
            text: window.dragHint()
            color: dragHoverSlotId || dragHoverPage || dragOverSheet ? window.uiColor("#16A34A", "auto") : window.uiColor("#2954F9", "auto")
            font.pixelSize: 10
            font.bold: true
        }
        ToolButton { visible: window.advancedTools; text: "◉"; checkable: true; checked: showRulers; onClicked: showRulers = checked; ToolTip.text: "Réguas"; ToolTip.visible: hovered }
        ToolButton { text: "−"; onClicked: window.zoomStep(-0.1) }
        Slider {
            from: 0.12
            to: 3.5
            value: window.zoom
            Layout.preferredWidth: 120
            onMoved: window.zoom = value
        }
        ToolButton { text: "+"; onClicked: window.zoomStep(0.1) }
        Label { text: Math.round(window.zoom * 100) + "%"; Layout.preferredWidth: 44; color: window.uiColor("#17213E", "auto"); font.bold: true; font.pixelSize: 12; horizontalAlignment: Text.AlignRight }
        ToolButton {
            text: "⛶"
            ToolTip.text: "Ajustar zoom à página"; ToolTip.visible: hovered
            onClicked: window.fitPage()
        }
    }
}
