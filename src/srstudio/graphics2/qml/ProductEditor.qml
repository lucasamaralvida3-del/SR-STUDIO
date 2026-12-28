import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Nome, preço, clube, unidade e limite do produto que está na página.
Dialog {
    id: editor
    required property var host
    property string slotId: ""
    property bool withFlavors: false  // só o banner individual que tem o lugar dos sabores
    modal: true
    anchors.centerIn: parent
    width: 400
    padding: 20
    onOpened: { editMessage.text = ""; editPrice.forceActiveFocus(); editPrice.selectAll() }
    background: Rectangle { radius: 14; color: editor.host.uiColor("#FFFFFF", "auto"); border.color: editor.host.uiColor("#CFD9EA", "border") }

    function edit(slot, product) {
        slotId = String(slot.id)
        // O nome e a unidade escritos na página valem aqui também: salvar o preço não traz os da planilha de volta.
        var typed = (slot.metadata || {}).typed || {}
        editName.text = typed.name ? String(typed.name).split(/\s+/).join(" ") : product.display_name || product.name || product.original_name || ""
        editPrice.text = host.moneyText(product.price)
        editClub.text = host.moneyText(product.app_price || product.club_price)
        editUnit.text = String(typed.unit || product.unit || "UN").replace(/^UN$/i, "CADA")
        editLimit.text = String(product.cpf_limit || product.limit || "")
        withFlavors = !!(slot.metadata || {}).flavor_nodes
        editFlavors.text = Array.isArray(product.flavors) ? product.flavors.join(", ") : String(product.flavors || "")
        open()
    }

    function save() {
        var changes = {
            "display_name": editName.text.trim(), "price": editPrice.text.trim(), "app_price": editClub.text.trim(),
            "unit": editUnit.text.trim(), "cpf_limit": editLimit.text.trim()}
        if (withFlavors)
            changes.flavors = editFlavors.text.trim()
        var page = host.page
        var slot = page && page.slots ? page.slots[slotId] : null
        var result = host.run(slot && slot.product_id
            ? {"name": "update_product_data", "product_id": String(slot.product_id), "changes": changes, "cascade": true}
            : {"name": "update_product_fields", "slot_id": slotId, "changes": changes})
        if (result.ok)
            close()
        else
            editMessage.text = result.message || "Confira os valores."
    }

    component Caption: Label { font.pixelSize: 12; color: editor.host.uiColor("#556783", "auto") }

    contentItem: ColumnLayout {
        spacing: 6
        Label { text: "Produto e preço"; font.pixelSize: 18; font.bold: true; color: editor.host.uiColor("#152033", "auto"); Layout.bottomMargin: 6 }
        Caption { text: "Nome" }
        Field { id: editName; objectName: "editName"; Layout.fillWidth: true; font.pixelSize: 14; onAccepted: editor.save() }
        GridLayout {
            columns: 2
            columnSpacing: 12; rowSpacing: 6
            Layout.fillWidth: true
            Layout.topMargin: 4
            uniformCellWidths: true
            Caption { text: "Preço (R$)" }
            Caption { text: "Clube SR / App" }
            Field { id: editPrice; objectName: "editPrice"; Layout.fillWidth: true; font.pixelSize: 18; font.bold: true; placeholderText: "0,00"; onAccepted: editor.save() }
            Field { id: editClub; objectName: "editClub"; Layout.fillWidth: true; font.pixelSize: 18; font.bold: true; placeholderText: "sem"; onAccepted: editor.save() }
            Caption { text: "Unidade"; Layout.topMargin: 4 }
            Caption { text: "Limite por CPF"; Layout.topMargin: 4 }
            Field { id: editUnit; objectName: "editUnit"; Layout.fillWidth: true; font.pixelSize: 14; onAccepted: editor.save() }
            Field { id: editLimit; objectName: "editLimit"; Layout.fillWidth: true; font.pixelSize: 14; placeholderText: "sem limite"; onAccepted: editor.save() }
        }
        Caption { visible: editor.withFlavors; text: "Sabores (separe por vírgula)"; Layout.topMargin: 4 }
        Field { id: editFlavors; objectName: "editFlavors"; visible: editor.withFlavors; Layout.fillWidth: true; font.pixelSize: 14; placeholderText: "Ex.: Chocolate, Morango"; onAccepted: editor.save() }
        Label { id: editMessage; objectName: "editMessage"; visible: text !== ""; color: editor.host.uiColor("#A52C19", "auto"); font.pixelSize: 13; wrapMode: Text.WordWrap; Layout.fillWidth: true; Layout.topMargin: 4 }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            Layout.topMargin: 8
            spacing: 9
            Push { text: "Cancelar"; onClicked: editor.close() }
            LifeButton { host: editor.host; objectName: "editSave"; label: "Salvar"; onClicked: editor.save() }
        }
    }
}
