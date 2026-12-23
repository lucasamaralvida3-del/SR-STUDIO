import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Quantos produtos cabem na faixa escolhida (de 2 a 8), direto na barra de cima. Beta 1.23.
RowLayout {
    id: strip
    required property var host
    readonly property var slot: host.selectedSmartSlot()
    readonly property var node: host.anchorNode
    // Vale com um produto da faixa escolhido ou com a faixa inteira.
    readonly property string root: slot && slot.metadata && slot.metadata.multi_parent_id ? String(slot.metadata.multi_parent_id)
                                 : node && node.metadata && node.metadata.multi_slot_beta44 ? String(node.id) : ""
    readonly property int count: root === "" ? 0 : host.slots().filter(function(item) {
        return item.metadata && String(item.metadata.multi_parent_id || "") === strip.root
    }).length

    objectName: "stripSize"
    visible: root !== "" && count >= 2
    spacing: 2

    function resize(wanted) {
        host.run({"name": "set_multi_item_count", "root_node_id": root, "count": wanted})
    }

    ToolSeparator {}
    ToolButton {
        objectName: "stripLess"
        text: "−"
        enabled: strip.count > 2
        ToolTip.text: "Um produto a menos na faixa"; ToolTip.visible: hovered
        onClicked: strip.resize(strip.count - 1)
    }
    Label {
        text: strip.count + " na faixa"
        font.pixelSize: 12; font.bold: true
        color: strip.host.uiColor("#152033", "auto")
    }
    ToolButton {
        objectName: "stripMore"
        text: "+"
        enabled: strip.count < 8
        ToolTip.text: "Mais um produto na faixa"; ToolTip.visible: hovered
        onClicked: strip.resize(strip.count + 1)
    }
}
