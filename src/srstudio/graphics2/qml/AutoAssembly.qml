import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Montar encarte: um cartão por enunciado, a prévia das páginas e, ao trocar, a escolha pela miniatura.
Dialog {
    id: card
    objectName: "autoPromotionDialog"
    required property var host
    readonly property var proposal: host.autoProposal
    readonly property var pages: host.autoPages()
    readonly property var themes: proposal && proposal.themes ? proposal.themes : []
    property bool moreOptions: false
    property bool picking: false
    property string pickingKey: ""  // enunciado que está trocando de encarte; vazio é o encarte inteiro
    property alias replacePagesChoice: replaceChoice
    property alias dateText: dateField.text
    readonly property var cards: host.autoSections.length
        ? host.autoSections.map(function(section) {
            return {"key": section.key, "label": section.label, "count": section.count, "campaign": host.sectionCampaign(section)} })
        : proposal ? [{"key": "", "label": "Todos os produtos", "count": proposal.total, "campaign": host.autoCampaign}] : []

    function theme(id) { return themes.find(function(item) { return item.id === id }) || null }
    function plural(count, one, many) { return count + " " + (count === 1 ? one : many) }
    function startPicking(item) {
        pickingKey = item.key
        picker.start(item.key ? "Encarte para " + item.label : "Escolher o encarte", item.campaign)
        picking = true
    }
    function use(id) {
        if (pickingKey) host.chooseSectionCampaign(pickingKey, id)
        else host.autoCampaign = id
        picking = false
    }

    title: "Montar encarte"
    modal: true
    anchors.centerIn: parent
    width: Math.min(1000, host.width - 32)
    height: picking ? Math.min(720, host.height - 24) : Math.min(implicitHeight, host.height - 24)  // com muitos enunciados os botões saíam da tela
    padding: 20; topPadding: picking ? 18 : 4; bottomPadding: picking ? 14 : 4
    closePolicy: picking ? Popup.NoAutoClose : Popup.CloseOnEscape | Popup.CloseOnPressOutside
    background: CardBack { host: card.host }
    header: CardHead { host: card.host; text: card.title; visible: !card.picking }
    footer: CardFoot { host: card.host; card: card; confirm: "Montar encarte"; visible: !card.picking }
    onAboutToShow: { picking = false; moreOptions = false }
    onAccepted: host.confirmAutoPromotion()

    component Warning: Rectangle {
        property string text: ""
        visible: text !== ""
        Layout.fillWidth: true
        implicitHeight: warningText.implicitHeight + 16
        radius: 9
        color: card.host.darkMode ? "#33A52C19" : "#FDF0ED"
        Label {
            id: warningText
            anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 12; rightMargin: 12 }
            wrapMode: Text.WordWrap
            text: parent.text
            font.pixelSize: 12; font.bold: true
            color: card.host.uiColor("#A52C19", "auto")
        }
    }
    component Caption: Label { font.pixelSize: 12; font.bold: true; color: card.host.uiColor("#243B64", "auto") }

    contentItem: Item {
        implicitHeight: column.implicitHeight
        Shortcut { sequence: "Esc"; enabled: card.visible && card.picking; onActivated: card.picking = false }
        ThemePicker {
            id: picker
            anchors.fill: parent
            visible: card.picking
            host: card.host
            themes: card.themes
            onBack: card.picking = false
            onChosen: function(id) { card.use(id) }
        }
        Flickable {
            id: body
            anchors.fill: parent
            visible: !card.picking
            contentHeight: column.implicitHeight
            clip: true
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: SlimBar {}
            ColumnLayout {
                id: column
                width: body.width - (body.contentHeight > body.height + 1 ? 14 : 0)
                spacing: 14
                Label {
                    objectName: "autoSummary"
                    text: card.proposal ? card.plural(card.proposal.total, "produto", "produtos") + " · " + card.plural(card.pages.length, "página", "páginas") : ""
                    color: card.host.uiColor("#64748B", "auto")
                }
                GridLayout {
                    Layout.fillWidth: true
                    columns: Math.max(1, Math.min(card.cards.length, Math.floor(column.width / 290)))
                    columnSpacing: 12; rowSpacing: 12
                    Repeater {
                        model: card.cards
                        delegate: Rectangle {
                            id: sectionCard
                            required property var modelData
                            readonly property var theme: card.theme(modelData.campaign)
                            Layout.fillWidth: true
                            Layout.preferredWidth: 10
                            implicitHeight: 149
                            radius: 12
                            color: card.host.uiColor("#FFFFFF", "auto")
                            border.color: card.host.uiColor("#CFD9EA", "border")
                            ThemePicture { id: sectionArt; x: 12; y: 12; width: 100; height: 125; theme: sectionCard.theme }
                            ColumnLayout {
                                anchors { left: sectionArt.right; right: parent.right; top: parent.top; bottom: parent.bottom; margins: 12; leftMargin: 14 }
                                spacing: 2
                                Label {
                                    Layout.fillWidth: true
                                    text: sectionCard.modelData.label
                                    elide: Text.ElideRight
                                    font.pixelSize: 16; font.bold: true
                                    color: card.host.uiColor("#152033", "auto")
                                }
                                Label { text: card.plural(sectionCard.modelData.count, "produto", "produtos"); font.pixelSize: 12; color: card.host.uiColor("#64748B", "auto") }
                                Label {
                                    Layout.fillWidth: true
                                    Layout.topMargin: 4
                                    text: sectionCard.theme ? sectionCard.theme.name + " · " + sectionCard.theme.tag : ""
                                    wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                                    font.pixelSize: 12
                                    color: card.host.uiColor("#243B64", "auto")
                                }
                                Item { Layout.fillHeight: true }
                                Push {
                                    objectName: "changeTheme_" + sectionCard.modelData.key
                                    Layout.fillWidth: true
                                    Layout.maximumWidth: 220
                                    implicitHeight: 32
                                    text: "Trocar encarte"
                                    font.bold: true
                                    onClicked: card.startPicking(sectionCard.modelData)
                                }
                            }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 12
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 10
                        spacing: 5
                        Caption { text: "Oferta válida para" }
                        Choice {
                            Layout.fillWidth: true
                            implicitHeight: 34
                            textRole: "label"
                            model: card.proposal ? card.proposal.cities : []
                            currentIndex: card.proposal ? card.host.optionIndex(card.proposal.cities, card.host.autoCity) : 0
                            onActivated: function(index) { card.host.autoCity = String(card.proposal.cities[index].id) }
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 10
                        spacing: 5
                        Caption { text: "Data" }
                        Field {
                            id: dateField
                            Layout.fillWidth: true
                            implicitHeight: 34
                            placeholderText: card.proposal && card.proposal.date ? card.proposal.date : "Ex.: 16/12/2026 ou 16 A 18/12/2026"
                        }
                    }
                    ColumnLayout {
                        Layout.fillWidth: true; Layout.preferredWidth: 10
                        spacing: 5
                        visible: !card.host.autoCampaignLearned()
                        Caption { text: "Modelo" }
                        Choice {
                            objectName: "autoModelChoice"
                            Layout.fillWidth: true
                            implicitHeight: 34
                            textRole: "label"
                            model: card.proposal && card.proposal.models ? card.proposal.models : []
                            currentIndex: card.proposal ? card.host.optionIndex(card.proposal.models, card.host.autoModel) : 0
                            onActivated: function(index) { card.host.autoModel = String(card.proposal.models[index].id) }
                        }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true
                    Caption { text: "Como vai ficar"; font.pixelSize: 13 }
                    Item { Layout.fillWidth: true }
                    CheckBox {
                        objectName: "autoCategoryDialogChoice"
                        text: card.host.autoSections.length ? "Organizar por categoria dentro de cada enunciado" : "Organizar por categoria: cada página com um setor"
                        checked: card.host.splitByCategory
                        onToggled: {
                            if (card.host.autoSections.length) card.host.categoryInsideSections = checked
                            else card.host.chooseByCategory(checked)
                            checked = Qt.binding(function() { return card.host.splitByCategory })
                        }
                    }
                }
                Flow {
                    Layout.fillWidth: true
                    spacing: 12
                    Repeater {
                        model: card.pages
                        delegate: Column {
                            required property var modelData
                            required property int index
                            objectName: "autoPage_" + index
                            width: 84
                            spacing: 3
                            Item {
                                width: 84; height: 105
                                // Sem miniatura própria, a página mostra o fundo com o selo do tema.
                                ThemePicture { anchors.fill: parent; visible: !modelData.preview; theme: visible ? card.theme(modelData.campaign || card.host.autoCampaign) : null }
                                Image {
                                    anchors.fill: parent
                                    visible: !!modelData.preview
                                    source: modelData.preview || ""
                                    fillMode: Image.PreserveAspectCrop
                                    asynchronous: true
                                    smooth: true; mipmap: true
                                }
                            }
                            Label { width: parent.width; text: "Página " + (index + 1); font.pixelSize: 11; font.bold: true; color: card.host.uiColor("#152033", "auto") }
                            Label {
                                width: parent.width
                                visible: !!modelData.label
                                text: modelData.label || ""
                                wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight
                                font.pixelSize: 11
                                color: card.host.uiColor("#475569", "auto")
                            }
                            Label {
                                width: parent.width
                                text: modelData.featured ? "Destaque" : card.plural(modelData.count, "produto", "produtos")
                                font.pixelSize: 11
                                color: card.host.uiColor("#64748B", "auto")
                            }
                        }
                    }
                }
                Warning { text: card.visible ? card.host.leftOutWarning() : "" }
                Warning { text: card.visible ? card.host.missingPriceWarning() : "" }
                Warning { text: card.visible ? card.host.promoMissingWarning() : "" }
                Warning { objectName: "autoPhotoWarning"; text: card.visible ? card.host.missingPhotoWarning() : "" }
                CheckBox {
                    id: replaceChoice
                    objectName: "replacePagesChoice"
                    visible: !card.host.flyerEmpty
                    text: (card.host.scene.pages || []).length > 1 ? "Apagar as " + (card.host.scene.pages || []).length + " páginas que já existem" : "Apagar a página que já existe"
                    ToolTip.visible: hovered
                    ToolTip.text: "Sem marcar, as páginas novas entram depois das que já estão no encarte"
                }
                Push {
                    objectName: "autoMoreOptions"
                    text: card.moreOptions ? "Esconder opções" : "Mais opções"
                    onClicked: card.moreOptions = !card.moreOptions
                }
                ColumnLayout {
                    Layout.fillWidth: true
                    visible: card.moreOptions
                    spacing: 8
                    CheckBox {
                        objectName: "autoSectionChoice"
                        visible: !!(card.proposal && card.proposal.sections && card.proposal.sections.length > 1)
                        text: visible ? "Um encarte para cada enunciado da planilha (" + card.proposal.sections.length + " encontrados)" : ""
                        checked: card.host.autoBySection
                        onToggled: card.host.autoBySection = checked
                    }
                    CheckBox {
                        objectName: "autoHighlightChoice"
                        visible: !card.host.autoCampaignLearned() && card.host.autoModel === "grade" && !!(card.proposal && card.proposal.auto_highlights)
                        text: card.proposal ? "Página própria para as " + card.proposal.auto_highlights + " melhores ofertas" : ""
                        checked: card.host.autoHighlight
                        onToggled: card.host.autoHighlight = checked
                    }
                    Push { objectName: "autoCopyStyle"; text: "Criar estilo a partir de uma foto"; onClicked: card.host.copyStyle(true) }
                    Label {
                        Layout.fillWidth: true
                        wrapMode: Text.WordWrap
                        text: "Montar cria páginas novas, que dá para editar e desfazer. O encarte atual fica como está."
                        font.pixelSize: 11
                        color: card.host.uiColor("#64748B", "auto")
                    }
                }
            }
        }
    }
}
