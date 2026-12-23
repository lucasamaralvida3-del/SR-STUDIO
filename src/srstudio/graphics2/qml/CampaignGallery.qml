import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Fundos: validade e campanha do encarte pronto. Os produtos, os preços e o layout ficam.
ColumnLayout {
    id: gallery
    objectName: "campaignGallery"
    required property var host
    property var campaigns: []
    property string search: ""
    property bool wholeFlyer: true
    readonly property var page: host.page
    readonly property bool assembled: (host.scene.pages || []).some(function(item) { return !!(item.metadata && item.metadata.reference_flyer) })
    readonly property string current: String(page && page.metadata && page.metadata.campaign_id || "")
    readonly property string until: String(page && page.metadata && page.metadata.campaign_date_display || "")
    spacing: 9

    function load() {
        if (!campaigns.length)
            try { campaigns = JSON.parse(sceneBridge.campaignGalleryJson()) } catch (error) { campaigns = [] }
    }
    function plain(text) { return String(text).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "") }
    function shown() {
        var words = plain(search).split(/\s+/).filter(function(word) { return word })
        return campaigns.filter(function(item) {
            var name = plain(item.label)
            return words.every(function(word) { return name.indexOf(word) >= 0 })
        })
    }
    function use(id) {
        return host.run({"name": "change_campaign", "campaign_id": id, "page_ids": wholeFlyer ? [] : [String(page.id)]})
    }
    function saveDate() {
        var value = dateField.text.trim()
        if (!value) return
        var result = assembled ? host.run({"name": "set_flyer_date", "value": value})
                               : host.run({"name": "set_campaign_date", "mode": "manual", "value": value})
        if (result.ok) dateField.text = ""
    }

    Label { text: "Validade da oferta"; font.bold: true; font.pixelSize: 13; color: gallery.host.uiColor("#152033", "auto") }
    RowLayout {
        Layout.fillWidth: true
        TextField {
            id: dateField
            objectName: "flyerDateField"
            Layout.fillWidth: true
            placeholderText: gallery.until ? "Agora: " + gallery.until : "Ex.: 28/12/2026"
            onAccepted: gallery.saveDate()
        }
        Button { objectName: "flyerDateSave"; text: "Mudar"; enabled: dateField.text.trim() !== ""; onClicked: gallery.saveDate() }
    }
    Label {
        visible: gallery.assembled
        Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 11
        color: gallery.host.uiColor("#64748B", "auto")
        text: "Muda a data em todas as páginas."
    }
    Rectangle { Layout.fillWidth: true; Layout.topMargin: 3; implicitHeight: 1; color: gallery.host.uiColor("#E5EAF4", "auto") }
    Label { text: "Trocar o visual do encarte"; font.bold: true; font.pixelSize: 13; color: gallery.host.uiColor("#152033", "auto") }
    Label {
        Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 11
        color: gallery.host.uiColor("#64748B", "auto")
        text: gallery.assembled ? "Clique em uma campanha. Fundo, selo e cores mudam; os produtos e os preços ficam."
                                : "Monte o encarte em Produtos para trocar a campanha aqui."
    }
    RowLayout {
        visible: gallery.assembled && (gallery.host.scene.pages || []).length > 1
        Layout.fillWidth: true
        RadioButton { text: "Todas as páginas"; checked: gallery.wholeFlyer; onClicked: gallery.wholeFlyer = true; font.pixelSize: 11 }
        RadioButton { text: "Só esta"; checked: !gallery.wholeFlyer; onClicked: gallery.wholeFlyer = false; font.pixelSize: 11 }
    }
    TextField { objectName: "campaignSearch"; Layout.fillWidth: true; placeholderText: "Buscar campanha"; onTextChanged: gallery.search = text }
    GridLayout {
        id: cards
        Layout.fillWidth: true
        columns: Math.max(2, Math.floor(gallery.width / 118))
        rowSpacing: 7; columnSpacing: 7
        enabled: gallery.assembled
        opacity: enabled ? 1 : .5
        Repeater {
            model: gallery.shown()
            delegate: Rectangle {
                id: card
                required property var modelData
                readonly property bool chosen: modelData.id === gallery.current
                objectName: "campaign_" + modelData.id
                Layout.fillWidth: true
                Layout.preferredWidth: 10
                implicitHeight: art.height + 40
                radius: 10
                color: cardMouse.containsMouse ? gallery.host.uiColor("#EFF3FF", "auto") : gallery.host.uiColor("#FFFFFF", "auto")
                border.width: chosen ? 2 : 1
                border.color: chosen || cardMouse.containsMouse ? "#16A34A" : gallery.host.uiColor("#CFD9EA", "border")
                Item {
                    id: art
                    x: 5; y: 5
                    width: card.width - 10; height: width * 1.25
                    clip: true
                    Image { anchors.fill: parent; source: card.modelData.preview; asynchronous: true; fillMode: Image.PreserveAspectCrop }
                    Image {
                        visible: card.modelData.seal !== ""
                        x: art.width * card.modelData.box[0]; y: art.height * card.modelData.box[1]
                        width: art.width * card.modelData.box[2]; height: art.height * card.modelData.box[3]
                        source: card.modelData.seal; asynchronous: true; fillMode: Image.PreserveAspectFit
                    }
                }
                Label {
                    anchors.top: art.bottom; anchors.topMargin: 3
                    x: 4; width: parent.width - 8; height: 28
                    text: card.modelData.label
                    wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                    font.pixelSize: 10; font.bold: card.chosen
                    color: gallery.host.uiColor("#243B64", "auto")
                }
                MouseArea { id: cardMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: gallery.use(card.modelData.id) }
            }
        }
    }
}
