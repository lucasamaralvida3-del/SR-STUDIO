import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Textos e formas prontos.
ColumnLayout {
    id: readyTextsPanel
    required property var host
    required property var penLayer
    Layout.fillHeight: true; Layout.fillWidth: true
    visible: host.studioSection === 4 || host.studioSection === 5; spacing: 11
    GridLayout {
        objectName: "readyTexts"
        Layout.fillWidth: true
        columns: 2; rowSpacing: 7; columnSpacing: 7
        Repeater {
            model: host.readyTexts
            delegate: Rectangle {
                id: ready
                required property var modelData
                objectName: "readyText_" + modelData.id
                Layout.fillWidth: true; Layout.preferredWidth: 10
                implicitHeight: 50; radius: 9
                color: modelData.ground
                border.color: readyMouse.containsMouse ? "#2C4BFA" : host.uiColor("#CFD9EA", "border")
                border.width: readyMouse.containsMouse ? 2 : 1
                Text {
                    anchors.fill: parent; anchors.margins: 7
                    text: ready.modelData.text; color: ready.modelData.color
                    font.family: "SR Anton"; font.pixelSize: 19; fontSizeMode: Text.Fit; minimumPixelSize: 8
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                }
                MouseArea { id: readyMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: host.addReadyText(ready.modelData.id) }
                ToolTip.visible: readyMouse.containsMouse; ToolTip.delay: 500
                ToolTip.text: ready.modelData.label
            }
        }
    }
    Label {
        Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 11
        color: host.uiColor("#64748B", "auto")
        text: "Clique para pôr na página. Duplo clique no texto troca a frase; Efeitos muda sombra, contorno e volume 3D."
    }
    RowLayout {
        Layout.fillWidth: true
        Label { Layout.fillWidth: true; text: "Formas"; font.bold: true; font.pixelSize: 13; color: host.uiColor("#152033", "auto") }
        Button { objectName: "penButton"; highlighted: true; text: "Caneta"; onClicked: penLayer.start()
                 ToolTip.visible: hovered; ToolTip.text: "Desenhe a sua própria forma, ponto a ponto (P)" }
    }
    GridView {
        id: shapeGrid
        objectName: "shapeGrid"
        Layout.fillWidth: true; Layout.fillHeight: true
        clip: true
        cellWidth: Math.floor(width / 3); cellHeight: 92
        model: host.shapeLibrary
        ScrollBar.vertical: SlimBar {}
        delegate: Item {
            id: shapeCell
            required property var modelData
            objectName: "shape_" + modelData.id
            width: shapeGrid.cellWidth; height: shapeGrid.cellHeight
            Rectangle {
                anchors.fill: parent; anchors.margins: 3
                radius: 9
                color: shapeMouse.containsMouse ? host.uiColor("#E8EEFF", "auto") : host.uiColor("#F8FAFC", "auto")
                border.color: host.uiColor("#DDE5F0", "border")
                Canvas {
                    anchors.horizontalCenter: parent.horizontalCenter
                    y: 8 + (48 - height) / 2
                    width: 48 * Math.min(1, shapeCell.modelData.ratio); height: 48 / Math.max(1, shapeCell.modelData.ratio)
                    onPaint: {
                        var ctx = getContext("2d")
                        ctx.reset()
                        host.paintCommands(ctx, shapeCell.modelData.commands, width / 100, height / 100)
                        ctx.fillStyle = "#2C4BFA"
                        ctx.fill()
                    }
                }
                Label { anchors.bottom: parent.bottom; anchors.bottomMargin: 6; width: parent.width; horizontalAlignment: Text.AlignHCenter
                        text: shapeCell.modelData.label; elide: Text.ElideRight; font.pixelSize: 10; color: host.uiColor("#425072", "auto") }
                MouseArea { id: shapeMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: host.addShape(shapeCell.modelData.id) }
            }
        }
    }
}
