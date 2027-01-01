import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

// Fundo: cores das ofertas, da barra da cidade e da barra da data, e a logo da promoção. A arte, os produtos e os preços ficam.
ColumnLayout {
    id: look
    objectName: "flyerLook"
    required property var host
    property var parts: ["slots", "city", "date"]
    property bool wholeFlyer: true
    property bool showLogos: false
    property var logos: []
    readonly property var page: host.page
    readonly property var chosen: page && page.metadata && page.metadata.flyer_colors || ({})
    readonly property var shades: ["#0F5594", "#0B2545", "#00838F", "#0A6003", "#5B8C00", "#FFBE00", "#F57C00", "#D32F2F",
                                   "#7A0019", "#460000", "#704A33", "#C57D49", "#6A1B9A", "#D81B60", "#111111", "#6B7280"]
    visible: !!(page && page.metadata && page.metadata.reference_flyer)
    spacing: 8

    function pages() { return wholeFlyer ? [] : [String(page.id)] }
    function paint(color) {
        return host.run({"name": "set_flyer_colors", "parts": parts, "color": String(color), "page_ids": pages()})
    }
    function useLogo(command) {
        command.name = "set_flyer_logo"
        command.page_ids = pages()
        return host.run(command)
    }
    function openLogos() {
        if (!logos.length)
            try { logos = JSON.parse(sceneBridge.flyerLogosJson()) } catch (error) { logos = [] }
        showLogos = !showLogos
    }

    ColorDialog {
        id: otherColor
        title: "Cor do encarte"
        onAccepted: look.paint(selectedColor)
    }
    FileDialog {
        id: logoFile
        title: "Escolher a logo da promoção"
        nameFilters: ["Imagens (*.png *.webp *.jpg *.jpeg)"]
        onAccepted: look.useLogo({"path": selectedFile.toString()})
    }

    Label { text: "Cores e logo"; font.bold: true; font.pixelSize: 13; color: look.host.uiColor("#152033", "auto") }
    Label {
        Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 11
        color: look.host.uiColor("#64748B", "auto")
        text: "Escolha o que vai mudar e clique na cor."
    }
    Flow {
        Layout.fillWidth: true
        spacing: 6
        Repeater {
            model: [{"id": "all", "name": "Tudo"}, {"id": "slots", "name": "Ofertas"}, {"id": "city", "name": "Barra da cidade"}, {"id": "date", "name": "Barra da data"}]
            delegate: Rectangle {
                id: chip
                required property var modelData
                readonly property bool on: modelData.id === "all" ? look.parts.length === 3 : look.parts.length === 1 && look.parts[0] === modelData.id
                readonly property string shade: modelData.id === "all" ? "" : String(look.chosen[modelData.id] || "")
                objectName: "lookPart_" + modelData.id
                width: chipRow.width + 18; height: 28; radius: 14
                color: on ? "#1D4ED8" : look.host.uiColor("#F1F5FB", "auto")
                border.width: 1; border.color: on ? "#1D4ED8" : look.host.uiColor("#CFD9EA", "border")
                Row {
                    id: chipRow
                    anchors.centerIn: parent
                    spacing: 5
                    Rectangle { visible: chip.shade !== ""; width: 12; height: 12; radius: 6; anchors.verticalCenter: parent.verticalCenter; color: chip.shade || "transparent"; border.width: 1; border.color: "#FFFFFF" }
                    Label { text: chip.modelData.name; font.pixelSize: 11; font.bold: chip.on; color: chip.on ? "#FFFFFF" : look.host.uiColor("#243B64", "auto") }
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: look.parts = chip.modelData.id === "all" ? ["slots", "city", "date"] : [chip.modelData.id] }
            }
        }
    }
    Grid {
        Layout.fillWidth: true
        columns: 8
        spacing: 5
        Repeater {
            model: look.shades
            delegate: Rectangle {
                required property string modelData
                readonly property bool on: look.parts.every(function(part) { return String(look.chosen[part] || "") === modelData })
                objectName: "lookShade_" + modelData.slice(1)
                width: Math.min(30, (look.width - 35) / 8); height: width; radius: 7
                color: modelData
                border.width: on ? 3 : 1; border.color: on ? "#16A34A" : look.host.uiColor("#CFD9EA", "border")
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: look.paint(modelData) }
            }
        }
    }
    RowLayout {
        Layout.fillWidth: true
        Push { objectName: "lookOther"; Layout.fillWidth: true; text: "Outra cor…"; onClicked: otherColor.open() }
        Push { objectName: "lookReset"; Layout.fillWidth: true; text: "Cor original"; enabled: look.parts.some(function(part) { return !!look.chosen[part] }); onClicked: look.paint("") }
    }
    RowLayout {
        visible: (look.host.scene.pages || []).length > 1
        Layout.fillWidth: true
        RadioButton { text: "Todas as páginas"; checked: look.wholeFlyer; onClicked: look.wholeFlyer = true; font.pixelSize: 11 }
        RadioButton { objectName: "lookOnlyThis"; text: "Só esta"; checked: !look.wholeFlyer; onClicked: look.wholeFlyer = false; font.pixelSize: 11 }
    }
    RowLayout {
        Layout.fillWidth: true
        Push { objectName: "lookLogos"; Layout.fillWidth: true; text: look.showLogos ? "Fechar logos" : "Trocar a logo"; onClicked: look.openLogos() }
        Push { objectName: "lookLogoFile"; Layout.fillWidth: true; text: "Do computador…"; onClicked: logoFile.open() }
    }
    GridLayout {
        visible: look.showLogos
        Layout.fillWidth: true
        columns: Math.max(2, Math.floor(look.width / 118))
        rowSpacing: 7; columnSpacing: 7
        Repeater {
            model: look.showLogos ? look.logos : []
            delegate: Rectangle {
                id: logoCard
                required property var modelData
                readonly property bool on: !!(look.page && look.page.metadata && look.page.metadata.campaign_seal_asset === modelData.id)
                objectName: "lookLogo_" + modelData.id
                Layout.fillWidth: true
                Layout.preferredWidth: 10
                implicitHeight: 112
                radius: 9
                color: "#5B6785"  // logo branca também aparece
                border.width: on ? 3 : 1; border.color: on ? "#16A34A" : look.host.uiColor("#CFD9EA", "border")
                Image {
                    x: 5; y: 5; width: parent.width - 10; height: 78
                    source: logoCard.modelData.preview_url; asynchronous: true; fillMode: Image.PreserveAspectFit; sourceSize.width: 200
                }
                Label {
                    x: 4; width: parent.width - 8; anchors.bottom: parent.bottom; anchors.bottomMargin: 4; height: 24
                    text: logoCard.modelData.name; font.pixelSize: 9; color: "#FFFFFF"
                    wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                    horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: look.useLogo({"logo_id": logoCard.modelData.id}) }
            }
        }
    }
}
