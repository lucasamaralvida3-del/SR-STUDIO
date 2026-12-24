import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic  // o desenho próprio do Windows ignora o fundo pedido: letra branca em caixa branca
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

// Aba Slots: modelos de cartão e modo de preço.
// Peça do GraphicsEditor.qml: usa o que a janela oferece (window, scene, sceneBridge).
ColumnLayout {
    // Usados pelo resto do Estúdio.
    property alias slotPriceMode: slotPriceMode
    Layout.fillHeight: true
    Layout.fillWidth: true
    visible: studioSection === 1
    spacing: 8
    Label {
        text: "Arraste para a página ou clique para inserir. Depois arraste um produto para dentro do espaço."
        color: window.uiColor("#64748B", "auto"); font.pixelSize: 11
        wrapMode: Text.WordWrap; Layout.fillWidth: true
    }
    Choice {
        id: slotGroupChoice
        Layout.fillWidth: true
        model: ["Todos os modelos"].concat(window.libraryGroups(window.libraryCatalog.slots))
    }
    GridView {
        id: slotLibraryGrid
        objectName: "slotLibraryGrid"
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true
        cellWidth: Math.floor((width - 18) / 2)
        cellHeight: cellWidth + 12
        model: (window.libraryCatalog.slots || []).filter(function(item) {
            return slotGroupChoice.currentIndex <= 0 || item.group === slotGroupChoice.currentText
        })
        ScrollBar.vertical: SlimBar {}
        delegate: Item {
            id: slotCard
            required property var modelData
            width: slotLibraryGrid.cellWidth
            height: slotLibraryGrid.cellHeight
            Rectangle {
                anchors.fill: parent
                anchors.margins: 4
                radius: 9
                color: slotPaletteMouse.containsMouse ? window.uiColor("#EFF3FF", "auto") : window.uiColor("#FFFFFF", "auto")
                border.color: slotPaletteMouse.containsMouse ? "#365CFF" : window.uiColor("#CFD9EA", "border")
                Image {
                    x: 5; y: 5
                    width: parent.width - 10; height: parent.height - 27
                    source: slotCard.modelData.preview_url || ""
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                    smooth: true
                }
                Label {
                    x: 5; width: parent.width - 10
                    anchors.bottom: parent.bottom; anchors.bottomMargin: 5
                    text: slotCard.modelData.label
                    elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                    font.pixelSize: 10; font.bold: true; color: window.uiColor("#284F8F", "auto")
                }
                MouseArea {
                    id: slotPaletteMouse
                    anchors.fill: parent
                    hoverEnabled: true
                    cursorShape: Qt.OpenHandCursor
                    preventStealing: true
                    property real originX: 0
                    property real originY: 0
                    property bool dragging: false
                    onPressed: function(mouse) {
                        originX = mouse.x; originY = mouse.y
                        dragging = false
                    }
                    onPositionChanged: function(mouse) {
                        if (!pressed) return
                        if (!dragging && Math.hypot(mouse.x - originX, mouse.y - originY) >= 7)
                            dragging = true
                        if (dragging) {
                            window.slotDragActive = true
                            window.slotDragKey = slotCard.modelData.id
                            window.slotDragLabel = slotCard.modelData.label
                            var point = mapToItem(window.contentItem, mouse.x, mouse.y)
                            window.slotDragX = point.x
                            window.slotDragY = point.y
                        }
                    }
                    onReleased: function(mouse) {
                        if (dragging)
                            window.placeSlotAt(slotCard.modelData.id, slotPaletteMouse, mouse.x, mouse.y)
                        else
                            window.addLibrarySlot(slotCard.modelData.id)
                        dragging = false
                        window.slotDragActive = false
                    }
                    onCanceled: {
                        dragging = false
                        window.slotDragActive = false
                    }
                }
            }
        }
    }
    Push {
        Layout.fillWidth: true
        checkable: true
        checked: smartSlotEditMode
        text: smartSlotEditMode ? "Concluir: voltar a mexer nas fotos" : "Mover e redimensionar espaços"
        onClicked: { smartSlotEditMode = checked; smartSlotInspectionMode = checked }
    }
    // Só aparece com um slot selecionado.
    Choice {
        id: slotPriceMode
        visible: selectedSlotId !== ""
        Layout.fillWidth: true
        model: ["Preço automático", "1 preço", "2 preços"]
        onActivated: sceneBridge.dispatch(JSON.stringify({
            "name":"set_item_price_mode", "slot_id":selectedSlotId,
            "mode":["auto", "one", "two"][currentIndex]
        }))
    }
}
