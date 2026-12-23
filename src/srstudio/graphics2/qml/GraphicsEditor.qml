import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

ApplicationWindow {
    id: window
    width: 1760
    height: 1020
    minimumWidth: 1430
    minimumHeight: 760
    visible: true
    title: "SR Graphics Engine 2.0"
    property bool darkMode: sceneBridge.uiTheme === "dark"
    function uiColor(value, role) {
        // Reading darkMode keeps every chrome color bound to the shared setting.
        var currentMode = darkMode
        return currentMode ? sceneBridge.themeColor(value, role || "auto") : value
    }
    palette.window: darkMode ? "#111A28" : "#FFFFFF"
    palette.windowText: darkMode ? "#E8EFFA" : "#152033"
    palette.base: darkMode ? "#172235" : "#FFFFFF"
    palette.text: darkMode ? "#E8EFFA" : "#152033"
    palette.button: darkMode ? "#26364D" : "#F8FAFD"
    palette.buttonText: darkMode ? "#E8EFFA" : "#152033"
    palette.highlight: "#3478D4"
    palette.highlightedText: "#FFFFFF"
    palette.placeholderText: darkMode ? "#9EADC3" : "#8C98AA"

    property var scene: JSON.parse(sceneBridge.sceneJson)
    property var page: activePage()
    property real zoom: 0.72
    // Encarte inteiro e centralizado até o usuário escolher outro zoom.
    property bool autoFitPage: true
    property bool fittingPage: false
    onZoomChanged: if (!fittingPage) autoFitPage = false
    onPageChanged: if (autoFitPage) Qt.callLater(fitPage)
    onShowRulersChanged: if (autoFitPage) Qt.callLater(fitPage)
    property real productSidebarWidth: sceneBridge.productSidebarWidth
    property string imageMatchReport: ""
    // Beta 42: studio navigation mirrors the supplied SR Studio 5.0 reference.
    property int studioSection: 0
    property int studioNavigation: 2
    property int autoLayoutVariation: 0
    property string productQuery: ""
    property string productFilter: "Todos os produtos"
    property var autoProposal: null
    property string autoCampaign: ""
    property string autoCity: ""
    property string autoModel: "original"
    property bool autoHighlight: true
    property bool autoByCategory: false
    property string lastInspectorNodeId: ""
    property var geometryNode: selectedSmartSlot() && page && page.nodes
        ? (page.nodes[String(selectedSmartSlot().metadata.multi_parent_id ||
                              selectedSmartSlot().metadata.root_node_id || "")] || anchorNode)
        : anchorNode

    function refreshGeometryFields() {
        var node = geometryNode
        if (!node || !node.transform)
            return
        geometryX.text = String(Math.round(Number(node.transform.x)))
        geometryY.text = String(Math.round(Number(node.transform.y)))
        geometryWidth.text = String(Math.round(Number(node.transform.width)))
        geometryHeight.text = String(Math.round(Number(node.transform.height)))
    }

    function applyGeometry() {
        if (!geometryNode)
            return
        var values = [Number(geometryX.text), Number(geometryY.text),
                      Number(geometryWidth.text), Number(geometryHeight.text)]
        if (values.some(function(v) { return !isFinite(v) }) || values[2] <= 0 || values[3] <= 0)
            return
        sceneBridge.dispatch(JSON.stringify({"name":"resize", "node_id":geometryNode.id,
            "x":values[0], "y":values[1], "width":values[2], "height":values[3]}))
    }

    function previewAutoPromotion() {
        var result = JSON.parse(sceneBridge.dispatch(JSON.stringify({"name":"preview_reference_promotion"})))
        if (result.ok) {
            autoProposal = result.payload
            autoCampaign = String(result.payload.campaign_id || "")
            autoCity = String(result.payload.city || "")
            autoModel = String(result.payload.model || "original")
            autoHighlight = true
            autoSuggested = autoCampaign
            sectionChoices = ({})
            categoryInsideSections = false
            autoBySection = !!(result.payload.sections && result.payload.sections.length > 1)
            autoPromotionDialog.open()
        }
    }
    function chooseByCategory(value) {
        autoByCategory = value
        sceneBridge.saveAutoByCategory(value)
    }
    // Planilha com vários enunciados: cada um com as suas páginas e o seu fundo.
    property bool autoBySection: false
    property string autoSuggested: ""
    // Com enunciados, a categoria só divide por dentro de cada um, e só se for pedida aqui.
    property bool categoryInsideSections: false
    readonly property bool splitByCategory: autoSections.length ? categoryInsideSections : autoByCategory
    property var sectionChoices: ({})
    readonly property var autoSections: autoBySection && autoProposal && autoProposal.sections ? autoProposal.sections : []
    function sectionCampaign(section) {
        return String(sectionChoices[section.key] || section.campaign_id || "")
    }
    function chooseSectionCampaign(key, campaign) {
        var next = Object.assign({}, sectionChoices)
        next[key] = campaign
        sectionChoices = next
    }
    function campaignPicture(campaign) {
        return autoProposal && autoProposal.previews ? (autoProposal.previews[campaign] || "") : ""
    }
    function confirmAutoPromotion() {
        var command = {
            "name":"apply_reference_promotion", "campaign_id":window.autoCampaign,
            "city":window.autoCity, "date":autoDateField.text.trim(),
            "model":window.autoModel, "auto_highlight":window.autoHighlight,
            "by_category":window.splitByCategory, "replace_pages":replacePagesChoice.visible && replacePagesChoice.checked}
        if (autoSections.length) {
            command.by_section = true
            command.sections = autoSections.map(function(section) {
                return {"key": section.key, "campaign_id": window.sectionCampaign(section),
                        "remember": !!sectionChoices[section.key]}
            })
        } else {
            command.remember_campaign = autoCampaign !== autoSuggested
        }
        sceneBridge.dispatch(JSON.stringify(command))
    }

    function autoPages() {
        if (!autoSections.length)
            return pagesOf(autoProposal, autoCampaign)
        var result = []
        autoSections.forEach(function(section) {
            var campaign = sectionCampaign(section)
            pagesOf(section, campaign).forEach(function(item) {
                result.push(Object.assign({}, item, {
                    "label": section.label + (item.label ? " · " + item.label : ""),
                    "preview": item.preview || campaignPicture(campaign)}))
            })
        })
        return result
    }
    function pagesOf(autoProposal, autoCampaign) {
        if (!autoProposal)
            return []
        // Mesma estrutura, só que cada página com uma categoria.
        var source = splitByCategory && autoProposal.categories ? autoProposal.categories : autoProposal
        var learned = source.learned_pages ? source.learned_pages[autoCampaign] : null
        if (learned)
            return learned
        // Campanha com personagem: a página dele abre o encarte.
        var cover = autoProposal.cover_pages ? autoProposal.cover_pages[autoCampaign] : null
        if (cover)
            return (splitByCategory && autoProposal.categories ? cover.categories : cover.all)[
                autoModel !== "grade" ? "original" : autoHighlight ? "highlight" : "plain"]
        if (autoModel === "grade" && source.grid_pages)
            return autoHighlight ? source.grid_pages.highlight : source.grid_pages.plain
        return source.pages
    }
    function autoCampaignLearned() {
        return !!(autoProposal && autoProposal.learned_pages && autoProposal.learned_pages[autoCampaign])
    }
    function optionIndex(options, id) {
        var list = options || []
        for (var i = 0; i < list.length; ++i)
            if (String(list[i].id) === String(id))
                return i
        return 0
    }

    function moneyText(value) {
        // "45.9" vira "45,90"; texto que não é número fica como veio.
        var raw = String(value === undefined || value === null ? "" : value)
        return /^\d+(\.\d+)?$/.test(raw) ? Number(raw).toFixed(2).replace(".", ",") : raw.replace(".", ",")
    }
    function productIdentity(p) {
        return String(p.code || p.ean || p.id || p.product_id || "")
    }
    function inactiveProduct(p) {
        return inactiveCodes.indexOf(productIdentity(p)) >= 0
    }
    function individualSlotForImage(nodeId) {
        var entries = slots()
        for (var i = 0; i < entries.length; i++) {
            var slot = entries[i]
            if (!slot.metadata || slot.metadata.preset_id !== "individual-beta44")
                continue
            if (String(slot.node_by_role.image || "") === String(nodeId) ||
                String(slot.metadata.image_repeat_node_id || "") === String(nodeId))
                return slot
        }
        return null
    }
    function highlightedProduct(product) {
        var code = String(product.code || product.ean || product.id || product.product_id || "")
        return highlightedIds.indexOf(code) >= 0
    }

    function campaignPreview(assetId) {
        var assets = campaignAssets
        for (var i = 0; i < assets.length; ++i)
            if (assets[i].id === assetId)
                return assets[i].preview_url || ""
        return ""
    }

    function layoutPreviewKey(mode, count) {
        var standard = {"individual":1, "six":6, "seven":7,
                        "nine":9, "eleven":11, "custom":10}
        var suffix = (mode === "auto" || standard[mode] !== count) ? ("-" + count) : ""
        return "layout-" + mode + suffix
    }

    Dialog {
        id: autoPromotionDialog
        objectName: "autoPromotionDialog"
        title: "Prévia · Montar automaticamente"
        modal: true
        anchors.centerIn: parent
        width: 560
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted: window.confirmAutoPromotion()
        ColumnLayout {
            width: parent.width
            spacing: 10
            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: autoProposal ? (autoProposal.total + " produtos ativos · " + window.autoPages().length
                      + " página(s) em retrato · mesmo padrão dos encartes originais") : ""
                color: window.uiColor("#243B64", "auto")
            }
            CheckBox {
                objectName: "autoSectionChoice"
                visible: !!(autoProposal && autoProposal.sections && autoProposal.sections.length > 1)
                text: visible ? ("Um fundo para cada enunciado da planilha (" + autoProposal.sections.length + " encontrados)") : ""
                checked: window.autoBySection
                onToggled: window.autoBySection = checked
            }
            Label {
                visible: !!(autoProposal && !(autoProposal.sections && autoProposal.sections.length > 1))
                text: "Nenhum enunciado separado nesta planilha: todas as páginas usam o mesmo fundo."
                color: window.uiColor("#64748B", "auto")
                font.pixelSize: 11
            }
            Label {
                Layout.fillWidth: true
                visible: !!(autoProposal && autoProposal.left_out && autoProposal.left_out.length)
                wrapMode: Text.WordWrap
                text: visible ? ("ATENÇÃO: " + autoProposal.left_out.length + " produto(s) da planilha ficaram de fora, porque a tela de Cartazes "
                                 + "não traz item com a PROMOÇÃO em branco (" + autoProposal.left_out.slice(0, 3).join(", ")
                                 + (autoProposal.left_out.length > 3 ? "..." : "") + "). Para incluir todos com o preço de VENDA, "
                                 + "importe a planilha em Projeto › Importar PPTX / Planilha.") : ""
                color: window.uiColor("#A52C19", "auto")
                font.bold: true
                font.pixelSize: 12
            }
            Repeater {
                model: window.autoSections
                delegate: RowLayout {
                    required property var modelData
                    readonly property string campaign: window.sectionCampaign(modelData)
                    Layout.fillWidth: true
                    spacing: 8
                    Image {
                        Layout.preferredWidth: 32; Layout.preferredHeight: 40
                        source: window.campaignPicture(parent.campaign)
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                    }
                    Label {
                        Layout.preferredWidth: 190
                        text: modelData.label + " (" + modelData.count + ")"
                        elide: Text.ElideRight
                        font.bold: true
                        color: window.uiColor("#243B64", "auto")
                    }
                    ComboBox {
                        Layout.fillWidth: true
                        textRole: "label"
                        model: autoProposal ? autoProposal.campaigns : []
                        currentIndex: autoProposal ? window.optionIndex(autoProposal.campaigns, parent.campaign) : 0
                        onActivated: function(index) {
                            window.chooseSectionCampaign(modelData.key, String(autoProposal.campaigns[index].id))
                        }
                    }
                }
            }
            GridLayout {
                Layout.fillWidth: true
                columns: 2
                columnSpacing: 10
                rowSpacing: 6
                Label { text: "Campanha"; visible: !window.autoSections.length; color: window.uiColor("#243B64", "auto") }
                ComboBox {
                    visible: !window.autoSections.length
                    Layout.fillWidth: true
                    textRole: "label"
                    model: autoProposal ? autoProposal.campaigns : []
                    currentIndex: autoProposal ? window.optionIndex(autoProposal.campaigns, window.autoCampaign) : 0
                    onActivated: function(index) { window.autoCampaign = String(autoProposal.campaigns[index].id) }
                }
                Label {
                    text: "Modelo"; color: window.uiColor("#243B64", "auto")
                    visible: !window.autoCampaignLearned()
                }
                ComboBox {
                    objectName: "autoModelChoice"
                    Layout.fillWidth: true
                    visible: !window.autoCampaignLearned()
                    textRole: "label"
                    model: autoProposal && autoProposal.models ? autoProposal.models : []
                    currentIndex: autoProposal ? window.optionIndex(autoProposal.models, window.autoModel) : 0
                    onActivated: function(index) { window.autoModel = String(autoProposal.models[index].id) }
                }
                Label { text: "Oferta válida para"; color: window.uiColor("#243B64", "auto") }
                ComboBox {
                    Layout.fillWidth: true
                    textRole: "label"
                    model: autoProposal ? autoProposal.cities : []
                    currentIndex: autoProposal ? window.optionIndex(autoProposal.cities, window.autoCity) : 0
                    onActivated: function(index) { window.autoCity = String(autoProposal.cities[index].id) }
                }
                Label { text: "Data"; color: window.uiColor("#243B64", "auto") }
                TextField {
                    id: autoDateField
                    Layout.fillWidth: true
                    placeholderText: autoProposal && autoProposal.date ? autoProposal.date : "Ex.: 16/12/2026 ou 16 A 18/12/2026"
                }
            }
            CheckBox {
                objectName: "autoCategoryDialogChoice"
                text: window.autoSections.length ? "Dentro de cada enunciado, separar também por categoria"
                                                 : "Separar por categoria: cada página com um setor"
                checked: window.splitByCategory
                onToggled: {
                    if (window.autoSections.length) window.categoryInsideSections = checked
                    else window.chooseByCategory(checked)
                    checked = Qt.binding(function() { return window.splitByCategory })
                }
            }
            CheckBox {
                id: replacePagesChoice
                objectName: "replacePagesChoice"
                visible: !window.flyerEmpty
                text: (scene.pages || []).length > 1 ? "Apagar as " + (scene.pages || []).length + " páginas que já existem" : "Apagar a página que já existe"
                ToolTip.visible: hovered
                ToolTip.text: "Sem marcar, as páginas novas entram depois das que já estão no encarte"
            }
            Button {
                objectName: "autoCopyStyle"
                text: "Criar estilo a partir de uma foto"
                onClicked: window.copyStyle(true)
            }
            Label {
                Layout.fillWidth: true
                visible: window.autoByCategory && !window.autoSections.length && !!(autoProposal && autoProposal.categories)
                wrapMode: Text.WordWrap
                text: visible ? autoProposal.categories.groups.map(function(g) { return g.label + " (" + g.count + ")" }).join("  ›  ") : ""
                color: window.uiColor("#243B64", "auto")
                font.pixelSize: 11
            }
            CheckBox {
                visible: !window.autoCampaignLearned() && window.autoModel === "grade"
                         && !!(autoProposal && autoProposal.auto_highlights)
                text: autoProposal ? ("Página própria para as " + autoProposal.auto_highlights + " melhores ofertas") : ""
                checked: window.autoHighlight
                onToggled: window.autoHighlight = checked
            }
            Label {
                Layout.fillWidth: true
                visible: !!(autoProposal && autoProposal.missing_price && autoProposal.missing_price.length)
                wrapMode: Text.WordWrap
                text: visible ? ("SEM PREÇO: " + autoProposal.missing_price.slice(0, 5).join(", ")
                                 + (autoProposal.missing_price.length > 5 ? " e mais " + (autoProposal.missing_price.length - 5) : "")
                                 + ". A exportação fica bloqueada até corrigir.") : ""
                color: window.uiColor("#A52C19", "auto")
                font.bold: true
                font.pixelSize: 12
            }
            Label {
                Layout.fillWidth: true
                visible: !!(autoProposal && autoProposal.promo_missing && autoProposal.promo_missing.length)
                wrapMode: Text.WordWrap
                text: visible ? ("ATENÇÃO: " + autoProposal.promo_missing.length + " produto(s) com a coluna PROMOÇÃO em branco. "
                                 + "Vão sair com o preço de VENDA: " + autoProposal.promo_missing.slice(0, 4).join(", ")
                                 + (autoProposal.promo_missing.length > 4 ? "..." : ".")) : ""
                color: window.uiColor("#A52C19", "auto")
                font.bold: true
                font.pixelSize: 12
            }
            Label {
                Layout.fillWidth: true
                visible: !!autoProposal
                wrapMode: Text.WordWrap
                text: {
                    var active = window.products().filter(function(p) { return !window.inactiveProduct(p) })
                    var missing = active.filter(function(p) { return window.productImageState(p) !== "linked" })
                    return missing.length
                        ? ("ATENÇÃO: " + missing.length + " produto(s) sem foto confirmada. " +
                           "A montagem deixará espaços vazios nesses Smart Slots. " +
                           "Use Banco SR ou adicione fotos antes de confirmar.")
                        : "Todas as fotos dos produtos ativos estão vinculadas."
                }
                color: text.indexOf("ATENÇÃO") === 0 ? window.uiColor("#A52C19", "auto") : window.uiColor("#12805C", "auto")
                font.bold: true
                font.pixelSize: 12
            }
            RowLayout {
                Layout.fillWidth: true
                visible: !!(autoProposal && autoProposal.background_id) && !window.autoSections.length
                Image {
                    Layout.preferredWidth: 45
                    Layout.preferredHeight: 58
                    source: autoProposal && autoProposal.previews ? (autoProposal.previews[window.autoCampaign] || "") : ""
                    fillMode: Image.PreserveAspectFit
                }
                Label { text: "Fundo, selo e cores originais da campanha"; color: window.uiColor("#475569", "auto") }
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(window.autoSections.length ? 240 : 450, window.autoPages().length * 112)
                clip: true
                ColumnLayout {
                    width: 515
                    Repeater {
                        model: window.autoPages()
                        delegate: RowLayout {
                            required property var modelData
                            required property int index
                            Layout.fillWidth: true
                            Layout.preferredHeight: 106
                            Image {
                                Layout.preferredWidth: 68
                                Layout.preferredHeight: 100
                                source: modelData.preview || (autoProposal && autoProposal.previews ? (autoProposal.previews[window.autoCampaign] || "") : "")
                                fillMode: Image.PreserveAspectFit
                            }
                            Label {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                text: "Página " + (index + 1) + " · " + (modelData.label ? modelData.label + " · " : "")
                                      + (modelData.featured ? "Destaque exclusivo" : "Layout coletivo")
                                      + " · " + modelData.count + " produto" + (modelData.count === 1 ? "" : "s")
                                color: window.uiColor("#475569", "auto")
                            }
                        }
                    }
                }
            }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: "A confirmação cria páginas novas editáveis. O encarte atual é preservado e a ação pode ser desfeita."
                color: window.uiColor("#64748B", "auto")
            }
        }
    }
    // ListView virtualizes delegates, so all spreadsheet products remain scrollable.
    property var imageBankInventory: ({"images":[],"counts":{}})
    property var imageReviewStates: ({})
    property int reviewProductCount: 0
    property var imageBankSuggestions: []
    property var imageBankScores: ({})
    property string imageBankQuery: ""
    property string imageBankStatus: "Todos"
    property string imageBankTargetProductId: ""
    property string imageBankTargetProductName: ""
    property bool showProductImageReview: false
    property bool imageBankShowAll: false
    property var bankSelectedImage: null
    property var bankReviewQueue: []
    property bool bankDownloadStarted: false

    function openImageReviewFor(product) {
        studioSection = 0
        var p = product || ({})
        imageBankTargetProductId = String(p.id || p.product_id || "")
        imageBankTargetProductName = String(p.name || p.display_name || p.original_name || "")
        imageBankQuery = ""
        imageBankShowAll = false
        showProductImageReview = true
        refreshImageBank()
        Qt.callLater(function() {
            var choices = imageBankTargetCombo.model || []
            for (var i = 0; i < choices.length; ++i) {
                if (String(choices[i].id || "") === imageBankTargetProductId) {
                    imageBankTargetCombo.currentIndex = i
                    break
                }
            }
        })
    }

    function plainBankName(value) {
        return String(value || "").toUpperCase()
            .replace(/[ÁÀÂÃÄ]/g, "A").replace(/[ÉÈÊË]/g, "E")
            .replace(/[ÍÌÎÏ]/g, "I").replace(/[ÓÒÔÕÖ]/g, "O")
            .replace(/[ÚÙÛÜ]/g, "U").replace(/Ç/g, "C")
    }

    function bankSuggestionScore(entry) {
        return Number(imageBankScores[String(entry.id || "")] || 0)
    }

    // The bank is internal; only linked spreadsheet products are shown in Produtos.

    function refreshImageBank() {
        try {
            imageBankInventory = JSON.parse(sceneBridge.imageBankJson())
            imageReviewStates = JSON.parse(sceneBridge.imageReviewStatesJson())
            reviewProductCount = products().length
            refreshImageSuggestions()
        } catch (error) {
            imageBankInventory = {"images":[], "counts":{}, "error":String(error)}
        }
    }

    function refreshImageSuggestions() {
        imageBankSuggestions = imageBankTargetProductId ?
            JSON.parse(sceneBridge.imageSuggestionsJson(imageBankTargetProductId)) : []
        var scores = ({})
        for (var i = 0; i < imageBankSuggestions.length; ++i)
            scores[String(imageBankSuggestions[i].id || "")] = imageBankSuggestions[i].score
        imageBankScores = scores
    }

    function filteredBankImages() {
        var text = imageBankQuery.toLocaleLowerCase().trim()
        var entries = imageBankShowAll ? (imageBankInventory.images || []) : imageBankSuggestions
        if (!imageBankTargetProductId)
            return []
        return entries.filter(function(entry) {
            var matches = !text || (String(entry.name || "") + " " + String(entry.product_id || "")
                        + " " + String(entry.source || "")).toLocaleLowerCase().indexOf(text) >= 0
            var filter = imageBankStatus === "Todos" ||
                (imageBankStatus === "Aprovadas" && entry.status === "approved") ||
                (imageBankStatus === "Pendentes" && entry.status === "pending") ||
                (imageBankStatus === "Vinculadas" && entry.status === "manual")
            var allowedKind = entry.kind === "product" || entry.kind === "unknown"
            return matches && filter && allowedKind &&
                (imageBankShowAll || bankSuggestionScore(entry) > 0)
        }).sort(function(a, b) { return bankSuggestionScore(b) - bankSuggestionScore(a) })
    }

    property bool showProductionGate: false
    property bool showAdvancedSlotActions: false

    function productImageState(p) {
        if (p.image_path || p.image)
            return "linked"  // foto colada ou escolhida agora já conta, sem esperar a próxima conferência do banco
        return imageReviewStates[String(p.id || p.product_id || "")] || "missing"
    }

    // Produtos que estão em algum slot deste projeto.
    property var placedProducts: {
        // produto -> número da página; se estiver em mais de uma, a que está aberta.
        var found = ({})
        ;(scene && scene.pages ? scene.pages : []).forEach(function(item, index) {
            Object.values(item.slots || {}).forEach(function(slot) {
                if (slot.product_id && (!found[slot.product_id] || item.id === scene.active_page_id))
                    found[slot.product_id] = index + 1
            })
        })
        return found
    }
    function isPlaced(p) {
        return !!placedProducts[String(p.id || p.product_id || "")]
    }

    function filteredProducts() {
        var query = productQuery.toLocaleLowerCase().trim()
        return products().filter(function(p) {
            var searchable = (productLabel(p) + " " + String(p.id || p.product_id || "")).toLocaleLowerCase()
            var state = productImageState(p)
            return (!query || searchable.indexOf(query) !== -1)
                && (productFilter === "Todos os produtos"
                    || (productFilter === "Fora do encarte" && !isPlaced(p) && !inactiveProduct(p))
                    || (productFilter === "Em outra página" && isPlaced(p)
                        && placedProducts[String(p.id || p.product_id || "")] !== pageNumber(scene.active_page_id))
                    || (productFilter === "Com imagem" && state === "linked")
                    || (productFilter === "Aguardando confirmação" && state === "pending")
                    || (productFilter === "Sem imagem disponível" && state === "missing"))
        })
    }

    function createBlueSlot(dropX, dropY) {
        var result = JSON.parse(sceneBridge.dispatch(JSON.stringify({
            "name": "add_item_slot", "preset_id": "limpeza-blue-v1",
            "x": dropX === undefined ? null : dropX,
            "y": dropY === undefined ? null : dropY
        })))
        if (result.ok && result.payload) {
            selectedSlotId = String(result.payload.slot_id || "")
            smartSlotEditMode = true
            smartSlotInspectionMode = true
        }
    }

    function createIndividualSlot(dropX, dropY) {
        var result = JSON.parse(sceneBridge.dispatch(JSON.stringify({
            "name": "add_item_slot", "preset_id": "individual-beta44",
            "x": dropX === undefined ? null : dropX,
            "y": dropY === undefined ? null : dropY
        })))
        if (result.ok && result.payload) {
            selectedSlotId = String(result.payload.slot_id || "")
            smartSlotEditMode = true
            smartSlotInspectionMode = true
        }
    }

    function createMultiSlot(count, dropX, dropY) {
        var modes = ["auto", "one", "two"]
        var mode = modes[slotPriceMode.currentIndex] || "auto"
        var result = JSON.parse(sceneBridge.dispatch(JSON.stringify({
            "name": "add_multi_item_slot", "count": count, "price_mode": mode,
            "x": dropX === undefined ? null : dropX,
            "y": dropY === undefined ? null : dropY
        })))
        if (result.ok && result.payload) {
            var created = result.payload.slot_ids || []
            selectedSlotId = created.length ? String(created[0]) : ""
            smartSlotEditMode = true
            smartSlotInspectionMode = true
        }
    }

    property var libraryCatalog: {
        try { return JSON.parse(sceneBridge.libraryCatalogJson || "{}") } catch (error) { return ({}) }
    }

    function libraryGroups(items) {
        var found = []
        ;(items || []).forEach(function(item) { if (found.indexOf(item.group) < 0) found.push(item.group) })
        return found
    }

    function filteredLayouts(group, amount) {
        var range = [[1, 999], [1, 1], [2, 4], [5, 7], [8, 10], [11, 999]][Math.max(0, amount)]
        return (libraryCatalog.layouts || []).filter(function(item) {
            return (!group || item.group === group) && item.count >= range[0] && item.count <= range[1]
        })
    }

    // ---- Conferência com a planilha ----------------------------------------
    property var flyerCheck: ({"rows": [], "errors": 0, "warnings": 0, "fixable": 0, "placed": 0})
    property bool showCheck: false
    property string pendingExport: ""
    // O que vai sair: formato, todas as páginas ou só a aberta, e a qualidade das imagens.
    property string exportFormat: "png"
    property bool exportAll: true
    property string exportQuality: "alta"
    readonly property bool exportsAll: pendingExport === "pdf" || exportAll
    // Preços que não batem com a planilha primeiro; depois a conferência comercial e a validade (Beta 1.14).
    readonly property var checkRows: (flyerCheck.rows || []).concat(flyerCheck.notes || []).filter(function(row) {
        return pendingExport === "" || exportsAll || !row.page_id || row.page_id === scene.active_page_id
    })
    readonly property int checkErrors: checkRows.filter(function(row) { return row.level === "error" }).length
    function refreshCheck() {
        if (typeof sceneBridge.flyerCheckJson !== "function")
            return
        try { flyerCheck = JSON.parse(sceneBridge.flyerCheckJson()) } catch (error) { }
    }
    function openCheck() {
        pendingExport = ""
        refreshCheck()
        showCheck = true
    }
    function openExport() {
        try {
            var saved = JSON.parse(sceneBridge.exportChoiceJson || "{}")
            if (["png", "jpg", "pdf", "tv", "video"].indexOf(saved.format) >= 0) exportFormat = saved.format
            if (saved.all !== undefined) exportAll = !!saved.all
            if (["social", "alta", "maxima"].indexOf(saved.quality) >= 0) exportQuality = saved.quality
            if (["painel", "animado", "uma"].indexOf(saved.tv) >= 0) tvMode = saved.tv
        } catch (error) { }
        wallStyleName = ""
        wallLayoutName = ""
        try {
            var desk = JSON.parse(sceneBridge.tvDeskJson())
            wallStyleName = desk.styles.find(function(style) { return style.id === desk.options.style }).label
            wallLayoutName = desk.layouts.find(function(layout) { return layout.id === desk.options.layout }).label
        } catch (error) { }
        exportDialog.open()
    }
    function exportSize() {
        var scale = exportQuality === "maxima" ? 6.25 : exportQuality === "social" ? 2 : 3.125
        return page ? Math.round(page.width * scale) + " × " + Math.round(page.height * scale) + " px" : ""
    }
    function startExport(kind) {
        // Com algo para conferir, mostra a lista antes; sem nada, vai direto para salvar.
        refreshCheck()
        pendingExport = kind
        if (checkRows.length)
            showCheck = true
        else
            continueExport()
    }
    function continueExport() {
        var kind = pendingExport
        pendingExport = ""
        showCheck = false
        if (kind === "app") {
            sceneBridge.shareWithApp(exportAll)
            return
        }
        if (kind === "pdf") {
            exportPdfDialog.open()
            return
        }
        if (kind === "tv" && tvMode === "animado") {
            exportWallVideoDialog.currentFile = exportWallVideoDialog.currentFolder + "/" + encodeURIComponent(sceneBridge.wallVideoName("") || "Painel.mp4")
            exportWallVideoDialog.open()
            return
        }
        if (kind === "tv") {
            exportTvDialog.open()
            return
        }
        if (kind === "video") {
            exportVideoDialog.currentFile = exportVideoDialog.currentFolder + "/" + encodeURIComponent(sceneBridge.videoName || "Encarte.mp4")
            exportVideoDialog.open()
            return
        }
        if (typeof sceneBridge.setExportQuality === "function")
            sceneBridge.setExportQuality(exportQuality)
        if (exportAll) exportFolderDialog.open()
        else if (kind === "png" || kind === "jpg") exportPngDialog.open()
    }
    function goToCheck(row) {
        if (!row.page_id)
            return
        sceneBridge.dispatch(JSON.stringify({"name": "select_page", "page_id": row.page_id}))
        if (row.node_id)
            sceneBridge.selectNodeAdvanced(row.node_id, false, false)
    }
    function fixCheck(row) {
        var command = {"name": "fix_from_sheet"}
        if (row) {
            command.page_id = row.page_id
            command.slot_id = row.slot_id
            command.kinds = [row.kind]
        }
        run(command)
        refreshCheck()
    }

    // ---- Planilha nova em cima do encarte pronto ---------------------------
    property var priceUpdate: null
    property string priceUpdateError: ""
    property bool updateAddNew: true
    property bool updateRemoveGone: true
    function previewPriceUpdate(path) {
        var result = run({"name": "preview_sheet_update", "path": path || ""})
        priceUpdateError = result.ok ? "" : (result.message || "Não foi possível ler a planilha.")
        priceUpdate = result.ok ? result.payload : null
        updateAddNew = true
        updateRemoveGone = !priceUpdate || priceUpdate.suggest_removal
        priceUpdateDialog.open()
    }
    function confirmPriceUpdate() {
        var result = run({"name": "apply_sheet_update", "path": priceUpdate.source, "add_new": updateAddNew, "remove_gone": updateRemoveGone})
        if (result.ok) {
            priceUpdateDialog.close()
            refreshImageBank()
            refreshCheck()
        } else {
            priceUpdateError = result.message || "Não foi possível atualizar."
        }
    }
    function keepFlyerAsIs() {
        run({"name": "keep_flyer_as_is"})
        priceUpdateDialog.close()
        refreshImageBank()
        refreshCheck()
    }
    // Excel importado com o encarte já montado: se for a mesma promoção, mostra o que mudou.
    function importSheetOrCompare(path) {
        if (/\.xls[xm]$/i.test(path) && hasPlacedProducts()) {
            var found = run({"name": "preview_sheet_update", "path": path})
            if (found.ok && found.payload.placed && found.payload.matched / found.payload.placed >= .5) {
                previewPriceUpdate(path)
                return
            }
        }
        sceneBridge.importSource(path)
        refreshImageBank()
    }
    readonly property var updateRows: {
        var found = priceUpdate
        if (!found) return []
        var gray = "#64748B", rows = []
        found.changes.forEach(function(c) {
            rows.push({"kind": "Preço", "tone": "#0F9D63", "name": c.name, "old": c.old === c.new ? "" : c.old, "value": c.old === c.new ? "" : c.new, "warn": c.missing || c.locked,
                       "detail": "Página " + c.page + (c.missing ? ". Sem preço na planilha: fica como está" : c.locked ? ". Bloqueado no encarte: fica como está" : c.note ? ". " + c.note : "")})
        })
        found.names.forEach(function(c) {
            rows.push({"kind": "Nome", "tone": "#2C4BFA", "name": c.new, "old": "", "value": "", "warn": c.locked, "detail": "Página " + c.page + ". Antes: " + c.old})
        })
        found.new.forEach(function(c) {
            var swap = c.replaces !== "" && updateRemoveGone
            rows.push({"kind": "Novo", "tone": "#7C3AED", "name": c.name, "old": "", "value": c.price, "warn": !c.page, "off": !updateAddNew,
                       "detail": !updateAddNew ? "Fica só na lista de produtos" : !c.page ? c.why : swap ? "Página " + c.page + ", no lugar de " + c.replaces : "Página " + c.page + ". A página se ajusta para caber"})
        })
        found.gone.forEach(function(c) {
            rows.push({"kind": "Saiu", "tone": "#C2410C", "name": c.name, "old": "", "value": "", "warn": c.locked, "off": !updateRemoveGone,
                       "detail": "Página " + c.page + (c.locked ? ". Bloqueado: fica no encarte" : !updateRemoveGone ? ". Continua no encarte" : c.replaced_by && updateAddNew ? ". Entra " + c.replaced_by : ". Sai do encarte")})
        })
        return rows
    }
    // ---- Pedidos escritos ou falados ---------------------------------------
    property var talkLines: []
    property var talkChoices: []
    property var talkPicked: ({})
    function openTalk() {
        finishPhotoScale()
        talkPopup.open()
        talkField.forceActiveFocus()
    }
    function sendTalk(text, picked) {
        var asked = String(text || "").trim()
        if (asked === "")
            return
        talkPicked = picked || {}
        var result = run({"name": "talk", "text": asked, "picked": talkPicked})
        var found = result.payload || {}
        var fresh = result.ok ? (found.lines || []) : [{"ok": false, "request": asked, "text": result.message}]
        talkLines = fresh.concat(talkLines).slice(0, 8)
        talkChoices = found.choices || []
        if (!talkChoices.length)
            talkField.text = ""
        talkField.forceActiveFocus()
        if (studioSection === 2)
            refreshLayoutOptions()
        refreshCheck()
        var action = String(found.action || "")
        if (action === "")
            return
        talkPopup.close()
        if (action === "check")
            openCheck()
        else if (action === "export:app") {
            exportAll = true
            startExport("app")
        } else {
            openExport()
            exportFormat = action.substring(7)
        }
    }
    function hasPlacedProducts() {
        return Object.keys(placedProducts).length > 0
    }

    // Cor de cada área: a mesma no ícone, no título e nos destaques.
    readonly property var sectionColors: ["#2C4BFA", "#7C3AED", "#0D9488", "", "#EA6A0C", "#DB2777", "#16A34A", "#0284C7", "#D08700", "#DC2626"]
    readonly property color sectionColor: sectionColors[studioSection] || "#2C4BFA"

    component LifeButton: Rectangle {
        // Botão principal: cor viva, ícone e resposta ao passar e clicar.
        id: life
        property string label: ""
        property string icon: ""
        property string hint: ""
        property color tone: "#2C4BFA"
        property color toneEnd: Qt.lighter(tone, 1.22)
        property int badge: 0
        property bool good: false
        signal clicked()
        implicitWidth: lifeRow.implicitWidth + 24
        implicitHeight: 32
        radius: 9
        opacity: enabled ? 1 : .45
        scale: lifeMouse.pressed ? .97 : 1
        Behavior on scale { NumberAnimation { duration: 90 } }
        gradient: Gradient {
            orientation: Gradient.Horizontal
            GradientStop { position: 0; color: lifeMouse.containsMouse ? Qt.darker(life.tone, 1.1) : life.tone }
            GradientStop { position: 1; color: lifeMouse.containsMouse ? life.tone : life.toneEnd }
        }
        Row {
            id: lifeRow
            anchors.centerIn: parent
            spacing: 7
            Image {
                visible: life.icon !== ""
                source: life.icon ? "icons/" + life.icon + "-claro.png" : ""
                width: 18; height: 18
                sourceSize.width: 54; sourceSize.height: 54
                smooth: true
                anchors.verticalCenter: parent.verticalCenter
            }
            Text {
                text: life.label
                color: "#FFFFFF"
                font.pixelSize: 12
                font.bold: true
                anchors.verticalCenter: parent.verticalCenter
            }
        }
        Rectangle {
            visible: life.badge > 0
            anchors.right: parent.right; anchors.top: parent.top
            anchors.rightMargin: -5; anchors.topMargin: -6
            width: Math.max(18, lifeBadge.implicitWidth + 9); height: 18; radius: 9
            color: "#DC2626"
            border.width: 2; border.color: window.uiColor("#FFFFFF", "auto")
            Text { id: lifeBadge; anchors.centerIn: parent; text: life.badge; color: "#FFFFFF"; font.pixelSize: 10; font.bold: true }
        }
        MouseArea {
            id: lifeMouse
            anchors.fill: parent
            hoverEnabled: true
            cursorShape: Qt.PointingHandCursor
            onClicked: life.clicked()
        }
        ToolTip.visible: hint !== "" && lifeMouse.containsMouse
        ToolTip.delay: 500
        ToolTip.text: hint
    }
    component RailLink: Rectangle {
        id: link
        property string label: ""
        property string hint: ""
        property bool on: false
        signal clicked()
        Layout.alignment: Qt.AlignHCenter
        Layout.preferredWidth: 59; Layout.preferredHeight: 30
        radius: 8
        color: linkMouse.containsMouse ? window.uiColor("#E8EEFF", "auto") : on ? window.uiColor("#EEF1FF", "auto") : "transparent"
        Label { anchors.centerIn: parent; text: link.label; font.pixelSize: 11; font.bold: true; color: window.uiColor("#2954F9", "auto") }
        MouseArea { id: linkMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: link.clicked() }
        ToolTip.visible: linkMouse.containsMouse; ToolTip.delay: 400; ToolTip.text: hint
    }
    component IconTool: ToolButton {
        property string glyph: ""
        implicitWidth: 34
        implicitHeight: 32
        contentItem: Item {
            Image {
                anchors.centerIn: parent
                width: 19; height: 19
                source: "icons/" + parent.parent.glyph + ".png"
                sourceSize.width: 57; sourceSize.height: 57
                opacity: parent.parent.enabled ? 1 : .35
                scale: parent.parent.hovered ? 1.14 : 1
                Behavior on scale { NumberAnimation { duration: 110 } }
            }
        }
        background: Rectangle {
            radius: 8
            color: parent.highlighted ? window.uiColor("#E6ECFF", "auto") : parent.hovered ? window.uiColor("#EEF2FB", "auto") : "transparent"
            border.color: parent.highlighted ? "#2C4BFA" : "transparent"
        }
        ToolTip.visible: hovered && ToolTip.text !== ""
    }

    // ---- Trocar o layout da página mantendo fundo, logo, produtos e fotos ----
    property bool keepPageArt: true
    property var layoutOptions: ({"count": 0, "layouts": []})
    readonly property bool swapMode: studioSection === 2 && keepPageArt && layoutOptions.count > 0
    function refreshLayoutOptions() {
        if (studioSection !== 2 || typeof sceneBridge.layoutOptionsJson !== "function")
            return
        try { layoutOptions = JSON.parse(sceneBridge.layoutOptionsJson()) } catch (error) { layoutOptions = {"count": 0, "layouts": []} }
    }
    onStudioSectionChanged: refreshLayoutOptions()
    // Arte da página (fundo, logo, data) para desenhar as miniaturas.
    readonly property var layoutArt: {
        var ids = layoutOptions.art || []
        var index = (scene.pages || []).findIndex(function(item) { return item.id === scene.active_page_id })
        var raw = swapMode && index >= 0 ? thumbData[index] : ""
        return raw ? JSON.parse(raw).n.filter(function(n) { return ids.indexOf(n.i) >= 0 && n.k !== "text" }) : []
    }
    function openPageLayouts(pageId) {
        sceneBridge.dispatch(JSON.stringify({"name": "select_page", "page_id": pageId}))
        keepPageArt = true
        studioSection = 2
        refreshLayoutOptions()
    }
    function setPageLead(slotId) {
        finishPhotoScale()
        var result = run({"name": "set_page_lead", "slot_id": String(slotId)})
        if (studioSection === 2)
            refreshLayoutOptions()
        return result
    }
    function swapPageLayout(id) {
        finishPhotoScale()
        smartSlotEditMode = false
        smartSlotInspectionMode = false
        selectedSlotId = ""
        return run({"name": "swap_page_layout", "layout_id": id, "page_id": String(scene.active_page_id || "")})
    }

    function applyLibraryLayout(id, fill) {
        finishPhotoScale()
        smartSlotEditMode = false
        smartSlotInspectionMode = false
        selectedSlotId = ""
        sceneBridge.dispatch(JSON.stringify({"name": "apply_library_layout", "layout_id": id, "fill": fill}))
    }

    function addLibrarySlot(id, centerX, centerY) {
        var result = JSON.parse(sceneBridge.dispatch(JSON.stringify({
            "name": "add_library_slot", "library_id": id,
            "x": centerX === undefined ? null : centerX, "y": centerY === undefined ? null : centerY
        })))
        if (result.ok && result.payload) {
            selectedSlotId = String((result.payload.slot_ids || [""])[0])
            smartSlotEditMode = true
            smartSlotInspectionMode = true
        }
    }

    function placeSlotAt(kind, sourceItem, mouseX, mouseY) {
        if (!page || !sheet)
            return
        var point = sourceItem.mapToItem(sheet, mouseX, mouseY)
        var docX = point.x / zoom
        var docY = point.y / zoom
        if (docX < 0 || docY < 0 || docX > page.width || docY > page.height)
            return
        if (kind.indexOf(":") > 0) {
            addLibrarySlot(kind, docX, docY)
            return
        }
        var w = kind === "blue" ? 418 : (kind === "individual" ? 460 : page.width * .94)
        var h = kind === "blue" ? 320 : (kind === "individual" ? 490 :
                     Math.min(page.height * .31, 315, w / 4.75))
        var px = Math.max(0, Math.min(page.width - w, docX - w / 2))
        var py = Math.max(0, Math.min(page.height - h, docY - h / 2))
        if (kind === "blue")
            createBlueSlot(px, py)
        else if (kind === "individual")
            createIndividualSlot(px, py)
        else
            createMultiSlot(kind === "multi5" ? 5 : 6, px, py)
    }

    function duplicateSelectedSmartSlot() {
        if (!selectedSlotId)
            return
        var result = JSON.parse(sceneBridge.dispatch(JSON.stringify({
            "name":"duplicate_slot", "slot_id":selectedSlotId
        })))
        if (result.ok && result.payload && result.payload.slot_ids.length)
            selectedSlotId = String(result.payload.slot_ids[0])
    }

    function selectedPicture() {
        var selected = selectedNode()
        return selected && selected.kind === "image" ? selected : null
    }

    function removeCurrentBackground() {
        // Product photo takes precedence over the Smart Slot selection.
        // Otherwise the command silently changes the slot backplate
        // instead of the white background inside the imported photo.
        if (selectedPicture())
            sceneBridge.removeBackground(selectedPicture().id)
        else if (selectedSlotId !== "")
            sceneBridge.removeSlotBackground(selectedSlotId)
    }

    FileDialog {
        id: replaceSelectedImageDialog
        title: "Substituir imagem selecionada"
        nameFilters: ["Imagens (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff)"]
        onAccepted: {
            if (anchorNode && anchorNode.kind === "image")
                sceneBridge.dispatch(JSON.stringify({"name":"replace_image","node_id":anchorNode.id,"source":selectedFile.toString()}))
        }
    }
    Dialog {
        id: productEditor
        objectName: "productEditor"
        property string slotId: ""
        title: "Produto e preço"
        modal: true
        anchors.centerIn: parent
        width: 380
        onOpened: { editMessage.text = ""; editPrice.forceActiveFocus(); editPrice.selectAll() }
        ColumnLayout {
            width: parent.width
            spacing: 8
            Label { text: "Nome" }
            TextField { id: editName; Layout.fillWidth: true; onAccepted: window.saveProductEditor() }
            GridLayout {
                columns: 2
                Layout.fillWidth: true
                Label { text: "Preço (R$)" }
                Label { text: "Clube SR / App" }
                TextField { id: editPrice; objectName: "editPrice"; Layout.fillWidth: true; onAccepted: window.saveProductEditor() }
                TextField { id: editClub; Layout.fillWidth: true; onAccepted: window.saveProductEditor() }
                Label { text: "Unidade" }
                Label { text: "Limite por CPF" }
                TextField { id: editUnit; Layout.fillWidth: true; onAccepted: window.saveProductEditor() }
                TextField { id: editLimit; Layout.fillWidth: true; onAccepted: window.saveProductEditor() }
            }
            Label { id: editMessage; visible: text !== ""; color: "#A52C19"; wrapMode: Text.WordWrap; Layout.fillWidth: true }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                Button { text: "Cancelar"; onClicked: productEditor.close() }
                Button { text: "Salvar"; highlighted: true; onClicked: window.saveProductEditor() }
            }
        }
    }
    FileDialog {
        id: freeImageDialog
        title: "Adicionar imagem à página"
        nameFilters: ["Imagens (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff)"]
        onAccepted: window.run({"name": "add_image", "source": selectedFile.toString(),
                                "x": window.viewCenter("x"), "y": window.viewCenter("y")})
    }
    ColorDialog {
        id: textColorDialog
        title: "Cor do texto"
        onAccepted: window.run({"name": "text_style", "color": String(selectedColor)})
    }
    FileDialog {
        id: sourceImportDialog
        title: "Excel mantém o encarte · PPTX substitui o layout"
        nameFilters: ["Excel/Canva (*.xlsx *.xlsm *.pptx)", "Produtos Excel (*.xlsx *.xlsm)", "Modelos PPTX (*.pptx)"]
        onAccepted: {
            window.importSheetOrCompare(selectedFile.toString())
        }
    }
    StyleCopyDialog { id: styleCopyDialog; host: window }
    property bool styleFromAuto: false
    function copyStyle(fromAuto) {
        styleFromAuto = fromAuto
        if (fromAuto)
            autoPromotionDialog.close()
        styleCopyDialog.start()
    }
    function styleSaved(id) {
        // Veio da montagem automática: volta para ela com o estilo novo escolhido.
        refreshLayoutOptions()
        if (!styleFromAuto || id === "")
            return
        previewAutoPromotion()
        autoBySection = false
        autoCampaign = id
    }
    FileDialog {
        id: priceUpdateFile
        title: "Planilha nova desta promoção"
        nameFilters: ["Planilha Excel (*.xlsx *.xlsm)"]
        onAccepted: window.previewPriceUpdate(selectedFile.toString())
    }
    Dialog {
        id: priceUpdateDialog
        objectName: "priceUpdateDialog"
        title: "O que mudou na planilha"
        modal: true
        closePolicy: waiting ? Popup.NoAutoClose : Popup.CloseOnEscape
        anchors.centerIn: parent
        width: 640
        padding: 18
        // A lista veio do SR Studio: a pessoa escolhe entre atualizar e deixar como está.
        readonly property bool waiting: !!window.priceUpdate && !window.priceUpdate.source
        readonly property var found: window.priceUpdate || ({"changes": [], "names": [], "new": [], "gone": [], "added": [], "matched": 0, "same": 0, "file": ""})
        readonly property bool other: !!window.priceUpdate && !found.matched
        function some(number, one, many) { return number ? number + " " + (number === 1 ? one : many) : "" }
        ColumnLayout {
            width: parent.width
            spacing: 9
            Label {
                Layout.fillWidth: true
                visible: text !== ""
                text: window.priceUpdateError
                color: window.uiColor("#B91C1C", "auto"); font.bold: true; wrapMode: Text.WordWrap
            }
            Label {
                objectName: "updateSummary"
                Layout.fillWidth: true
                visible: !!window.priceUpdate
                wrapMode: Text.WordWrap
                font.bold: true; font.pixelSize: 15
                color: window.uiColor("#152033", "auto")
                text: priceUpdateDialog.other ? "Nenhum produto do encarte está nesta planilha."
                      : !window.updateRows.length ? "O encarte já está igual a esta planilha."
                      : [priceUpdateDialog.some(priceUpdateDialog.found.changes.length, "preço ou limite", "preços ou limites"),
                         priceUpdateDialog.some(priceUpdateDialog.found.names.length, "nome", "nomes"),
                         priceUpdateDialog.some(priceUpdateDialog.found.new.length, "produto novo", "produtos novos"),
                         priceUpdateDialog.some(priceUpdateDialog.found.gone.length, "saiu", "saíram")].filter(function(t) { return t !== "" }).join(", ")
            }
            Label {
                Layout.fillWidth: true
                visible: !!window.priceUpdate && !priceUpdateDialog.other && window.updateRows.length > 0
                wrapMode: Text.WordWrap; font.pixelSize: 12
                color: window.uiColor("#64748B", "auto")
                text: priceUpdateDialog.found.file + ". Fundo, fotos e ajustes feitos à mão continuam. Só se rearruma a página que ganhar ou perder produto."
            }
            ListView {
                id: priceChanges
                objectName: "priceChanges"
                Layout.fillWidth: true
                Layout.preferredHeight: Math.min(340, count * 46)
                clip: true
                model: window.updateRows
                ScrollBar.vertical: SlimBar {}
                delegate: Rectangle {
                    required property var modelData
                    required property int index
                    width: priceChanges.width - 10
                    height: 46
                    color: index % 2 ? "transparent" : window.uiColor("#F3F7FD", "auto")
                    radius: 7
                    opacity: modelData.off ? .55 : 1
                    RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
                        spacing: 10
                        Rectangle {
                            Layout.preferredWidth: 48; Layout.preferredHeight: 20
                            radius: 10
                            color: modelData.tone
                            Label { anchors.centerIn: parent; text: modelData.kind; font.pixelSize: 10; font.bold: true; color: "#FFFFFF" }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            spacing: 1
                            Label { Layout.fillWidth: true; text: modelData.name; elide: Text.ElideRight; font.bold: true; font.pixelSize: 12; color: window.uiColor("#152033", "auto") }
                            Label {
                                Layout.fillWidth: true; elide: Text.ElideRight; font.pixelSize: 10
                                color: modelData.warn ? window.uiColor("#B91C1C", "auto") : window.uiColor("#64748B", "auto")
                                text: modelData.detail
                            }
                        }
                        Label { visible: text !== ""; text: modelData.old; font.pixelSize: 12; font.strikeout: !modelData.warn; color: window.uiColor("#64748B", "auto") }
                        Label { visible: text !== ""; text: modelData.value; font.pixelSize: 13; font.bold: true; color: window.uiColor("#0F7A4D", "auto") }
                    }
                }
            }
            CheckBox {
                objectName: "updateAddNew"
                visible: !priceUpdateDialog.other && priceUpdateDialog.found.new.length > 0
                text: "Colocar os produtos novos no encarte"
                checked: window.updateAddNew
                onToggled: window.updateAddNew = checked
            }
            CheckBox {
                objectName: "updateRemoveGone"
                visible: !priceUpdateDialog.other && priceUpdateDialog.found.gone.length > 0
                text: "Tirar do encarte os que saíram da planilha"
                checked: window.updateRemoveGone
                onToggled: window.updateRemoveGone = checked
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 8
                Button {
                    objectName: "keepFlyer"
                    text: priceUpdateDialog.waiting ? "Deixar como está" : "Cancelar"
                    onClicked: priceUpdateDialog.waiting ? window.keepFlyerAsIs() : priceUpdateDialog.close()
                }
                LifeButton {
                    objectName: "confirmPriceUpdate"
                    visible: priceUpdateDialog.found.matched > 0
                    icon: "precos"; tone: "#0F9D63"
                    label: window.updateRows.length ? "Atualizar encarte" : "Usar esta planilha"
                    onClicked: window.confirmPriceUpdate()
                }
            }
        }
    }
    function moveActivePage(step) {
        var pages = scene.pages || []
        var pos = pages.findIndex(function(p) { return p.id === scene.active_page_id })
        var target = pos + step
        if (pos >= 0 && target >= 0 && target < pages.length)
            sceneBridge.dispatch(JSON.stringify({"name":"reorder_page","page_id":pages[pos].id,"target_index":target}))
    }
    FileDialog {
        id: saveProjectDialog
        title: "Salvar projeto SR Studio"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Cena SR Studio (*.srscene)"]
        onAccepted: sceneBridge.saveSceneAs(selectedFile.toString())
    }
    FileDialog {
        id: exportPdfDialog
        title: "Exportar encarte em PDF"
        fileMode: FileDialog.SaveFile
        nameFilters: ["PDF (*.pdf)"]
        onAccepted: sceneBridge.exportPdf(selectedFile.toString())
    }
    FileDialog {
        id: exportPngDialog
        title: "Exportar esta página em " + window.exportFormat.toUpperCase()
        fileMode: FileDialog.SaveFile
        nameFilters: window.exportFormat === "jpg" ? ["JPG (*.jpg)"] : ["PNG (*.png)"]
        defaultSuffix: window.exportFormat === "jpg" ? "jpg" : "png"
        onAccepted: sceneBridge.exportPng(selectedFile.toString())
    }
    FolderDialog {
        id: exportFolderDialog
        title: "Escolha onde criar a pasta do encarte"
        onAccepted: sceneBridge.exportAllImages(selectedFolder.toString(), window.exportFormat, window.exportQuality)
    }
    Popup {
        id: talkPopup
        objectName: "talkPopup"
        width: Math.min(640, window.width - 60)
        x: (window.width - width) / 2
        y: window.height - height - 150
        padding: 16
        closePolicy: Popup.CloseOnEscape
        background: Rectangle { radius: 16; color: window.uiColor("#FFFFFF", "auto"); border.width: 1; border.color: window.uiColor("#E3C6E8", "border") }
        contentItem: ColumnLayout {
            spacing: 10
            RowLayout {
                Layout.fillWidth: true
                Label { Layout.fillWidth: true; text: "O que você quer mudar?"; font.pixelSize: 16; font.bold: true; color: window.uiColor("#152033", "auto") }
                ToolButton { text: "✕"; onClicked: talkPopup.close() }
            }
            Repeater {
                model: window.talkLines
                delegate: RowLayout {
                    required property var modelData
                    required property int index
                    Layout.fillWidth: true
                    spacing: 8
                    opacity: index < 3 ? 1 : .55
                    Rectangle { Layout.preferredWidth: 8; Layout.preferredHeight: 8; radius: 4; color: modelData.ok ? "#0F9D63" : "#D97706" }
                    Label { Layout.fillWidth: true; text: modelData.text; wrapMode: Text.WordWrap; font.pixelSize: 13; color: window.uiColor("#152033", "auto") }
                }
            }
            Flow {
                Layout.fillWidth: true
                visible: window.talkChoices.length > 0
                spacing: 6
                Repeater {
                    model: window.talkChoices
                    delegate: Button {
                        required property var modelData
                        text: modelData.label
                        onClicked: {
                            var picked = Object.assign({}, window.talkPicked)
                            picked[modelData.key] = modelData.id
                            window.sendTalk(modelData.request, picked)
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                TextField {
                    id: talkField
                    objectName: "talkField"
                    Layout.fillWidth: true
                    implicitHeight: 40
                    font.pixelSize: 14
                    placeholderText: "Destaca a picanha e muda o fundo para churrasco"
                    onAccepted: window.sendTalk(text, {})
                }
                Button {
                    visible: sceneBridge.canDictate === true
                    implicitHeight: 40
                    text: "Falar"
                    ToolTip.visible: hovered; ToolTip.text: "Abre o ditado do Windows"
                    onClicked: { talkField.forceActiveFocus(); sceneBridge.startDictation() }
                }
                LifeButton { implicitHeight: 40; label: "Fazer"; tone: "#DB2777"; toneEnd: "#9333EA"; onClicked: window.sendTalk(talkField.text, {}) }
            }
            Flow {
                Layout.fillWidth: true
                visible: !window.talkLines.length
                spacing: 6
                Repeater {
                    model: ["tira o fígado", "picanha a 49,90", "troca a costela pela maminha", "muda o fundo para natal", "desfazer"]
                    delegate: Rectangle {
                        required property string modelData
                        width: exampleText.implicitWidth + 20; height: 26; radius: 13
                        color: window.uiColor("#FBEFF8", "auto")
                        Label { id: exampleText; anchors.centerIn: parent; text: parent.modelData; font.pixelSize: 11; color: window.uiColor("#86198F", "auto") }
                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { talkField.text = parent.modelData; talkField.forceActiveFocus() } }
                    }
                }
            }
        }
    }
    property string videoFormat: "status"
    FileDialog {
        id: exportVideoDialog
        title: "Salvar o vídeo do encarte"
        fileMode: FileDialog.SaveFile
        defaultSuffix: "mp4"
        nameFilters: ["Vídeo MP4 (*.mp4)"]
        onAccepted: sceneBridge.exportVideo(selectedFile.toString(), window.videoFormat)
    }
    FolderDialog {
        id: exportTvDialog
        title: "Escolha onde criar a pasta da TV"
        onAccepted: window.tvMode === "uma" ? sceneBridge.exportTv(selectedFolder.toString()) : sceneBridge.exportWall(selectedFolder.toString())
    }
    // Painel de 3 TVs (parado ou animado) ou uma TV só.
    property string tvMode: "painel"
    property string wallStyleName: ""
    property string wallLayoutName: ""
    FileDialog {
        id: exportWallVideoDialog
        title: "Salvar o vídeo do painel"
        fileMode: FileDialog.SaveFile
        defaultSuffix: "mp4"
        nameFilters: ["Vídeo MP4 (*.mp4)"]
        onAccepted: sceneBridge.exportWallVideo(selectedFile.toString(), "")
    }
    component ChoiceCard: Rectangle {
        // Uma opção de uma escolha: a marcada fica com a cor cheia na borda.
        id: choice
        property string title: ""
        property string detail: ""
        property bool chosen: false
        property color tone: "#EA580C"
        signal clicked()
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.preferredWidth: 10
        implicitHeight: choiceText.implicitHeight + 20
        radius: 10
        color: chosen ? Qt.rgba(tone.r, tone.g, tone.b, window.darkMode ? .22 : .09)
                      : choiceMouse.containsMouse ? window.uiColor("#F1F4FF", "auto") : window.uiColor("#FFFFFF", "auto")
        border.width: chosen ? 2 : 1
        border.color: chosen ? tone : window.uiColor("#CFD9EA", "border")
        Behavior on color { ColorAnimation { duration: 120 } }
        ColumnLayout {
            id: choiceText
            anchors.left: parent.left; anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            anchors.margins: 10
            spacing: 2
            Label { Layout.fillWidth: true; text: choice.title; font.bold: true; font.pixelSize: 13; elide: Text.ElideRight
                    color: choice.chosen && !window.darkMode ? Qt.darker(choice.tone, 1.15) : window.uiColor("#152033", "auto") }
            Label { Layout.fillWidth: true; visible: text !== ""; text: choice.detail; font.pixelSize: 11; wrapMode: Text.WordWrap
                    color: window.uiColor("#5B6E96", "auto") }
        }
        MouseArea { id: choiceMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: choice.clicked() }
    }
    Dialog {
        id: exportDialog
        objectName: "exportDialog"
        modal: true
        anchors.centerIn: parent
        width: 600
        padding: 20
        background: Rectangle { radius: 14; color: window.uiColor("#FFFFFF", "auto"); border.color: window.uiColor("#CFD9EA", "border") }
        readonly property int pageCount: (window.scene.pages || []).length
        readonly property bool imagePages: window.exportFormat === "jpg" || window.exportFormat === "png"
        contentItem: ColumnLayout {
            spacing: 12
            RowLayout {
                Layout.fillWidth: true
                Label { Layout.fillWidth: true; text: "Exportar encarte"; font.pixelSize: 19; font.bold: true; color: window.uiColor("#152033", "auto") }
                ToolButton { text: "✕"; onClicked: exportDialog.close() }
            }
            Label { text: "Formato"; font.bold: true; font.pixelSize: 12; color: window.uiColor("#425072", "auto") }
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                ChoiceCard { objectName: "exportJpg"; title: "JPG"; detail: "Leve, para WhatsApp"; chosen: window.exportFormat === "jpg"; onClicked: window.exportFormat = "jpg" }
                ChoiceCard { objectName: "exportPngChoice"; title: "PNG"; detail: "Sem perda nenhuma"; chosen: window.exportFormat === "png"; onClicked: window.exportFormat = "png" }
                ChoiceCard { objectName: "exportPdfChoice"; title: "PDF"; detail: "Para imprimir"; chosen: window.exportFormat === "pdf"; onClicked: window.exportFormat = "pdf" }
                ChoiceCard { objectName: "exportTvChoice"; title: "TV"; detail: "Painel da loja"; chosen: window.exportFormat === "tv"; onClicked: window.exportFormat = "tv" }
                ChoiceCard { objectName: "exportVideoChoice"; title: "Vídeo"; detail: "Encarte animado"; tone: "#DB2777"; chosen: window.exportFormat === "video"; onClicked: window.exportFormat = "video" }
            }
            RowLayout {
                Layout.fillWidth: true
                visible: window.exportFormat === "video"
                spacing: 8
                ChoiceCard { objectName: "videoStatus"; title: "Status e Reels"; detail: "Em pé, tela cheia no celular"; tone: "#DB2777"; chosen: window.videoFormat === "status"; onClicked: window.videoFormat = "status" }
                ChoiceCard { objectName: "videoFeed"; title: "Feed e grupos"; detail: "No formato do encarte"; tone: "#DB2777"; chosen: window.videoFormat === "feed"; onClicked: window.videoFormat = "feed" }
            }
            RowLayout {
                Layout.fillWidth: true
                visible: window.exportFormat === "tv"
                spacing: 8
                ChoiceCard { objectName: "tvWall"; title: "Painel normal"; detail: "3 TVs, imagem parada"; chosen: window.tvMode === "painel"; onClicked: window.tvMode = "painel" }
                ChoiceCard { objectName: "tvWallVideo"; title: "Painel animado"; detail: "3 TVs, vídeo"; tone: "#DB2777"; chosen: window.tvMode === "animado"; onClicked: window.tvMode = "animado" }
                ChoiceCard { objectName: "tvSingle"; title: "Uma TV"; detail: "Telas que trocam sozinhas"; chosen: window.tvMode === "uma"; onClicked: window.tvMode = "uma" }
            }
            RowLayout {
                Layout.fillWidth: true
                visible: window.exportFormat === "tv" && window.tvMode !== "uma"
                spacing: 10
                Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    font.pixelSize: 13
                    color: window.uiColor("#152033", "auto")
                    text: !window.wallLayoutName ? "Layout, destaques e animação são escolhidos na aba TV."
                          : "Layout: " + window.wallLayoutName + (window.tvMode === "animado" ? ". Animação: " + window.wallStyleName : "")
                }
                LifeButton {
                    objectName: "openTvStudio"
                    icon: "tv"; tone: "#DC2626"; toneEnd: "#F97316"
                    label: window.tvMode === "animado" ? "Ver e trocar a animação" : "Montar na aba TV"
                    onClicked: { exportDialog.close(); window.studioSection = 9 }
                }
            }
            Label { visible: exportDialog.imagePages; text: "Páginas"; font.bold: true; font.pixelSize: 12; color: window.uiColor("#425072", "auto") }
            RowLayout {
                Layout.fillWidth: true
                visible: exportDialog.imagePages
                spacing: 8
                ChoiceCard { objectName: "exportAllChoice"; title: exportDialog.pageCount === 1 ? "Todas (1 página)" : "Todas (" + exportDialog.pageCount + " páginas)"; detail: "Um arquivo por página, em uma pasta nova"; chosen: window.exportAll; onClicked: window.exportAll = true }
                ChoiceCard { objectName: "exportOneChoice"; title: "Só a página aberta"; detail: "Você escolhe o nome"; chosen: !window.exportAll; onClicked: window.exportAll = false }
            }
            Label { visible: exportDialog.imagePages; text: "Qualidade"; font.bold: true; font.pixelSize: 12; color: window.uiColor("#425072", "auto") }
            RowLayout {
                Layout.fillWidth: true
                visible: exportDialog.imagePages
                spacing: 8
                ChoiceCard { title: "Redes sociais"; detail: "Arquivo pequeno"; chosen: window.exportQuality === "social"; onClicked: window.exportQuality = "social" }
                ChoiceCard { title: "Alta"; detail: "Recomendada"; chosen: window.exportQuality === "alta"; onClicked: window.exportQuality = "alta" }
                ChoiceCard { objectName: "exportMaxChoice"; title: "Máxima"; detail: "Cartaz e impressão grande"; chosen: window.exportQuality === "maxima"; onClicked: window.exportQuality = "maxima" }
            }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                font.pixelSize: 12
                color: window.uiColor("#5B6E96", "auto")
                text: window.exportFormat === "pdf" ? "Todas as páginas em um arquivo só, em 600 dpi."
                      : window.exportFormat === "video" ? "Os produtos entram um a um, o preço bate na tela e o selo pulsa. Todas as páginas em um vídeo só, sem som."
                      : window.exportFormat === "tv" && window.tvMode === "painel" ? "Uma imagem PNG de 5760 × 1080 por tela, com até 11 produtos. A primeira TV leva a arte e o destaque."
                      : window.exportFormat === "tv" && window.tvMode === "animado" ? "Vídeo MP4 em 4K, sem som, que repete sem emenda. No computador ele aparece espremido; no painel das 3 TVs fica na proporção certa."
                      : window.exportFormat === "tv" ? "Cada tela leva até 5 produtos, com letra grande. Sai em imagens, para o pen drive, e em uma apresentação que troca sozinha."
                      : "Cada página sai com " + window.exportSize() + (window.exportQuality === "maxima" ? ". Demora mais para gerar." : ".")
            }
            LifeButton {
                objectName: "exportGoButton"
                Layout.fillWidth: true
                implicitHeight: 40
                icon: "exportar"; tone: "#EA580C"; toneEnd: "#F59E0B"
                enabled: !sceneBridge.busy
                label: window.exportFormat === "tv" && window.tvMode === "animado" ? "Escolher onde salvar e gerar o vídeo" : window.exportFormat === "tv" ? "Escolher a pasta e gerar as telas" : window.exportFormat === "video" ? "Escolher onde salvar e gerar o vídeo" : window.exportFormat === "pdf" || !window.exportAll ? "Escolher onde salvar" : "Escolher a pasta e exportar"
                onClicked: {
                    if (typeof sceneBridge.saveExportChoice === "function")
                        sceneBridge.saveExportChoice(JSON.stringify({"format": window.exportFormat, "all": window.exportAll, "quality": window.exportQuality, "tv": window.tvMode}))
                    exportDialog.close()
                    window.startExport(window.exportFormat)
                }
            }
            Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: window.uiColor("#E2E8F5", "border") }
            LifeButton {
                objectName: "shareAppButton"
                Layout.fillWidth: true
                implicitHeight: 40
                icon: "celular"; tone: "#2C4BFA"; toneEnd: "#7C3AED"
                enabled: !sceneBridge.busy
                label: (window.exportAll || !exportDialog.imagePages) && exportDialog.pageCount > 1
                       ? "Compartilhar com o app (" + exportDialog.pageCount + " páginas)" : "Compartilhar com o app"
                onClicked: {
                    if (!exportDialog.imagePages)
                        window.exportAll = true
                    exportDialog.close()
                    window.startExport("app")
                }
            }
            Label {
                Layout.fillWidth: true
                horizontalAlignment: Text.AlignHCenter
                wrapMode: Text.WordWrap
                font.pixelSize: 11
                color: window.uiColor("#5B6E96", "auto")
                text: "Aparece no celular em Encartes, pronto para WhatsApp e redes."
            }
        }
    }
    property bool showGrid: false
    // Modo simples: Slots, Camadas, réguas, grade e ajuste de vagas só aparecem para quem ligar.
    property bool advancedTools: sceneBridge.advancedTools === true
    property bool showRulers: advancedTools
    function setAdvancedTools(value) {
        advancedTools = value
        showRulers = value
        if (!value) {
            showGrid = false; showAdvancedPanel = false
            smartSlotEditMode = false; smartSlotInspectionMode = false
            if (studioSection === 1 || studioSection === 7) studioSection = 0
        }
        sceneBridge.saveAdvancedTools(value)
    }

    // ---- Excluir página ou o encarte inteiro (sempre com desfazer) ----------
    function pageIsEmpty(item) {
        return !item || (!Object.keys(item.nodes || {}).length && !Object.keys(item.slots || {}).length)
    }
    readonly property bool flyerEmpty: (scene.pages || []).length <= 1 && pageIsEmpty((scene.pages || [])[0])
    function removePage(pageId) {
        finishPhotoScale()
        selectedSlotId = ""
        return run({"name": "delete_page", "page_id": String(pageId), "blank": true})
    }
    function removeAllPages() {
        finishPhotoScale()
        selectedSlotId = ""
        return run({"name": "delete_all_pages"})
    }
    function duplicatePage(pageId) {
        run({"name": "select_page", "page_id": String(pageId)})
        run({"name": "duplicate_page"})
    }
    function movePage(pageId, step) {
        run({"name": "select_page", "page_id": String(pageId)})
        moveActivePage(step)
    }
    Menu {
        id: pageMenu
        objectName: "pageMenu"
        property string pageId: ""
        readonly property int number: window.pageNumber(pageId)
        readonly property int total: (scene.pages || []).length
        MenuItem { text: "Trocar layout"; enabled: window.offerCount(pageMenu.pageId) > 0; onTriggered: window.openPageLayouts(pageMenu.pageId) }
        MenuItem { text: "Duplicar página"; onTriggered: window.duplicatePage(pageMenu.pageId) }
        MenuItem { text: "Mover para a esquerda"; enabled: pageMenu.number > 1; onTriggered: window.movePage(pageMenu.pageId, -1) }
        MenuItem { text: "Mover para a direita"; enabled: pageMenu.number < pageMenu.total; onTriggered: window.movePage(pageMenu.pageId, 1) }
        MenuSeparator {}
        MenuItem { text: "Excluir página " + pageMenu.number; enabled: !window.flyerEmpty; onTriggered: window.removePage(pageMenu.pageId) }
        MenuItem { text: "Excluir todas as páginas"; enabled: !window.flyerEmpty; onTriggered: deleteAllDialog.open() }
    }
    Dialog {
        id: deleteAllDialog
        objectName: "deleteAllDialog"
        modal: true
        anchors.centerIn: parent
        width: 420
        padding: 20
        background: Rectangle { radius: 14; color: window.uiColor("#FFFFFF", "auto"); border.color: window.uiColor("#CFD9EA", "border") }
        contentItem: ColumnLayout {
            spacing: 12
            Label {
                Layout.fillWidth: true; wrapMode: Text.WordWrap
                font.pixelSize: 18; font.bold: true; color: window.uiColor("#152033", "auto")
                text: (scene.pages || []).length > 1 ? "Excluir as " + (scene.pages || []).length + " páginas?" : "Excluir esta página?"
            }
            Label {
                Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 13
                color: window.uiColor("#425072", "auto")
                text: "O encarte volta a ficar em branco. Os produtos da planilha continuam na lista, e dá para desfazer."
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 9
                Button { text: "Cancelar"; onClicked: deleteAllDialog.close() }
                LifeButton {
                    objectName: "deleteAllConfirm"
                    label: "Excluir tudo"
                    tone: "#DC2626"
                    onClicked: { deleteAllDialog.close(); window.removeAllPages() }
                }
            }
        }
    }
    StudioHelp {
        id: studioHelp
        host: window
        onChosen: function(step) {
            if (step === "sheet") sourceImportDialog.open()
            else if (step === "build") window.previewAutoPromotion()
            else if (step === "adjust") window.openPageLayouts(String(scene.active_page_id || ""))
            else if (step === "check") window.openCheck()
            else if (step === "export") window.openExport()
        }
    }
    component MiniChip: Rectangle {
        // Botão pequeno com palavra: quem abre pela primeira vez sabe o que ele faz.
        id: chip
        property string label: ""
        property string hint: ""
        property bool on: false
        property color tone: "#2C4BFA"
        signal clicked()
        implicitWidth: chipText.implicitWidth + 16
        implicitHeight: 25
        radius: 7
        opacity: enabled ? 1 : .45
        color: on ? tone : chipMouse.containsMouse ? Qt.rgba(tone.r, tone.g, tone.b, .20) : Qt.rgba(tone.r, tone.g, tone.b, .10)
        Label { id: chipText; anchors.centerIn: parent; text: chip.label; font.pixelSize: 11; font.bold: true
                color: chip.on ? "white" : window.darkMode ? Qt.lighter(chip.tone, 1.5) : chip.tone }
        MouseArea { id: chipMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: chip.clicked() }
        ToolTip.visible: hint !== "" && chipMouse.containsMouse
        ToolTip.delay: 500
        ToolTip.text: hint
    }
    property real gridStep: 50
    property string selectedSlotId: ""
    property var campaignIds: ["terca-verde", "quarta-cafe", "quinta-file", "churrasco"]
    function campaignArtworkList(kind) {
        var items = campaignAssets
        var campaign = window.campaignIds[campaignCampaignChoice.currentIndex]
        return items.filter(function(entry) {
            return entry.kind === kind && entry.campaign_id === campaign
                   && entry.source === "builtin"
        })
    }
    function flyerGalleryItems(kind) {
        var items = galleryArt
        return items.filter(function(entry) { return entry.kind === kind })
    }
    function applyInstalledCampaignArt(kind, index) {
        var items = campaignArtworkList(kind)
        if (index < 0 || index >= items.length)
            return
        sceneBridge.dispatch(JSON.stringify(kind === "background"
            ? {"name":"apply_campaign_preset", "background_id":items[index].id}
            : {"name":"apply_campaign_seal", "seal_id":items[index].id}))
    }
    property var inspectorProduct: null
    property bool slotDragActive: false
    property string slotDragKey: ""
    property string slotDragLabel: ""
    property real slotDragX: 0
    property real slotDragY: 0
    property string inspectorStatus: ""
    property string pendingImageProductId: ""
    property string pendingImageProductName: ""
    FileDialog {
        id: productImageDialog
        title: "Adicionar imagem ao produto"
        nameFilters: ["Imagens (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.tif *.tiff)"]
        onAccepted: sceneBridge.attachProductImage(window.pendingImageProductId, window.pendingImageProductName, selectedFile.toString())
    }
    FileDialog {
        id: campaignPackDialog
        title: "Importar pacote de campanhas do SR Studio"
        nameFilters: ["Pacote ZIP de campanhas (*.zip)"]
        onAccepted: sceneBridge.dispatch(JSON.stringify({
            "name":"import_campaign_pack", "path":selectedFile.toString()
        }))
    }
    FileDialog {
        id: campaignBackgroundDialog
        title: "Selecionar fundo da campanha (sem preços nem datas fixos)"
        nameFilters: ["Imagens (*.jpg *.jpeg *.png *.webp)"]
        onAccepted: sceneBridge.dispatch(JSON.stringify({
            "name":"set_campaign_art", "kind":"background", "path":selectedFile.toString(),
            "campaign_id":window.campaignIds[campaignCampaignChoice.currentIndex]
        }))
    }
    FileDialog {
        id: campaignSealDialog
        title: "Selecionar logo ou selo da campanha"
        nameFilters: ["Selos (*.png *.webp *.jpg *.jpeg)"]
        onAccepted: sceneBridge.dispatch(JSON.stringify({
            "name":"set_campaign_art", "kind":"seal", "path":selectedFile.toString(),
            "campaign_id":window.campaignIds[campaignCampaignChoice.currentIndex]
        }))
    }
    FileDialog {
        id: historicalReviewZipDialog
        title: "Importar acervo histórico para revisão"
        nameFilters: ["Banco histórico ZIP (*.zip)"]
        onAccepted: sceneBridge.importHistoricalReviewZip(selectedFile.toString())
    }
    Dialog {
        id: bankReviewConfirm
        modal: true
        title: "Confirmar imagem da embalagem"
        width: 440
        height: 360
        x: Math.max(0, (window.width - width) / 2)
        y: Math.max(0, (window.height - height) / 2)
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted: {
            if (!imageBankTargetProductId || !bankSelectedImage)
                return
            sceneBridge.attachProductImage(
                imageBankTargetProductId, imageBankTargetProductName,
                localSource(bankSelectedImage.image_path))
        }
        ColumnLayout {
            anchors.fill: parent
            spacing: 8
            Label {
                Layout.fillWidth: true
                text: "Produto: " + imageBankTargetProductName
                wrapMode: Text.WordWrap
                font.bold: true
                color: window.uiColor("#142D5B", "auto")
            }
            Image {
                Layout.fillWidth: true
                Layout.fillHeight: true
                fillMode: Image.PreserveAspectFit
                asynchronous: true
                source: localSource(bankSelectedImage ? bankSelectedImage.image_path : "")
            }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                font.pixelSize: 11
                text: "Confira marca, sabor e tamanho. Ao confirmar, esta foto será salva para este código de produto e reutilizada nas próximas planilhas. Nenhuma outra foto será aprovada."
                color: window.uiColor("#7A4D0A", "auto")
            }
        }
    }
    Dialog {
        id: bankBatchConfirm
        modal: true
        title: "Revisar e confirmar imagens em lote"
        width: 530
        height: 510
        x: Math.max(0, (window.width - width) / 2)
        y: Math.max(0, (window.height - height) / 2)
        standardButtons: Dialog.Ok | Dialog.Cancel
        onAccepted: {
            sceneBridge.attachProductImagesBatch(JSON.stringify(bankReviewQueue))
            bankReviewQueue = []
        }
        ColumnLayout {
            anchors.fill: parent
            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: "Confira visualmente cada embalagem, variação e código antes de confirmar."
            }
            ScrollView {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Column {
                    width: 480
                    spacing: 5
                    Repeater {
                        model: bankReviewQueue
                        delegate: Row {
                            required property var modelData
                            spacing: 8
                            Image {
                                width: 65; height: 70
                                source: localSource(modelData.image_path)
                                fillMode: Image.PreserveAspectFit
                                asynchronous: true
                            }
                            Label {
                                width: 390
                                wrapMode: Text.WordWrap
                                text: String(modelData.name) + "\nCódigo: " + String(modelData.product_id)
                            }
                        }
                    }
                }
            }
        }
    }
    Connections {
        target: sceneBridge
        function onHistoricalImageBankDone(ok, detail) {
            bankDownloadStarted = false
            if (studioSection === 0 && showProductImageReview)
                refreshImageBank()
        }
        function onProductImageDone(ok, productId, payload, error) {
            if (studioSection === 0 && showProductImageReview)
                refreshImageBank()
        }
        function onProductImagesBatchDone(ok, payload, error) {
            if (studioSection === 0)
                refreshImageBank()
        }
    }
    property string hoveredSlotId: ""
    property bool smartSlotInspectionMode: false
    property bool smartSlotEditMode: false
    property bool smartSlotSnap: true
    property bool autoRemoveProductBackground: true
    property real smartSlotLastCommitMs: 0
    property int smartSlotPreviewEvents: 0
    property int smartSlotPreviewUpdates: 0
    property string smartSlotInteractionKind: ""
    // One temporary GPU-side transform for the active slot: no Python command,
    // undo snapshot, full-scene JSON or image rebinding on mouse move.
    property var activeSlotPreview: null
    property var activeSlotPreviewMembers: ({})
    property var activeSlotBaseBounds: null

    function previewMemberIds(slot) {
        var ids = ({})
        if (!slot || !page)
            return ids
        var roots = []
        var rootId = slot.metadata ? String(slot.metadata.multi_parent_id || slot.metadata.root_node_id || "") : ""
        if (rootId && page.nodes[rootId])
            roots.push(rootId)
        var roleMap = slot.node_by_role || {}
        for (var role in roleMap) {
            var nodeId = String(roleMap[role] || "")
            if (nodeId && page.nodes[nodeId])
                roots.push(nodeId)
        }
        var meta = slot.metadata || ({})
        var others = [].concat(meta.decorative_nodes || [], meta.limpeza_blue_nodes || [], meta.source_node_ids || [])
        var areas = meta.role_area_nodes || ({})
        for (var area in areas)
            others.push(String(areas[area]))
        for (var oi = 0; oi < others.length; ++oi)
            roots.push(String(others[oi]))
        var extras = meta.extra_bindings || ({})
        for (var key in extras)
            for (var ei = 0; ei < extras[key].length; ++ei)
                roots.push(String(extras[key][ei]))
        // Traverse children only once on press, never for each mouse event.
        var pending = roots.slice()
        while (pending.length) {
            var id = pending.pop()
            if (ids[id] || !page.nodes[id])
                continue
            ids[id] = true
            var children = page.nodes[id].children || []
            for (var ci = 0; ci < children.length; ++ci)
                pending.push(String(children[ci]))
        }
        // For highly detailed imported cards, transforming every vector path
        // and rerasterizing it on each pointer event is prohibitively slow.
        // Use an outline-only transient preview; artwork moves on mouse release.
        if ((slot.metadata && slot.metadata.limpeza_blue_profile) || Object.keys(ids).length > 24)
            return ({})
        return ids
    }

    function liveSlotNodeRect(node) {
        // Fast bailout BEFORE reading activeSlotPreview: ordinary artwork must
        // not acquire a dependency on each mouse movement, or the entire scene
        // rerenders continuously (especially imported PPTX with many nodes).
        if (!activeSlotPreviewMembers[node.id])
            return node.transform
        var preview = activeSlotPreview
        var base = activeSlotBaseBounds
        if (!preview || !base)
            return node.transform
        var t = node.transform
        var sx = preview.width / Math.max(1, base.width)
        var sy = preview.height / Math.max(1, base.height)
        return {
            "x": preview.x + (Number(t.x) - base.x) * sx,
            "y": preview.y + (Number(t.y) - base.y) * sy,
            "width": Math.max(1, Number(t.width) * sx),
            "height": Math.max(1, Number(t.height) * sy)
        }
    }


    // Arrastar, redimensionar e aumentar com o scroll são desenhados na hora,
    // sem passar pelo documento; só o resultado final vira um comando (um desfazer).
    property var liveNodeIds: ({})
    property real liveDx: 0
    property real liveDy: 0
    property string liveRectId: ""
    property var liveRect: null
    readonly property var blankNode: ({"id": "", "kind": "", "visible": false, "locked": true, "parent_id": "",
        "z_index": 0, "text": "", "style": ({}), "metadata": ({}),
        "transform": ({"x": 0, "y": 0, "width": 1, "height": 1, "rotation": 0})})
    // Os itens da tela são reaproveitados entre atualizações. Antes, qualquer
    // atualização (até o salvamento automático) recriava tudo e soltava a foto.
    property var paintNodes: page ? nodes().filter(function(n) { return effectiveVisible(n) }).sort(function(a, b) { return a.z_index - b.z_index }) : []

    // Trocar de página reaproveita as peças já montadas; as que sobram ficam escondidas (blankNode).
    property int pieceCount: 0
    onPaintNodesChanged: if (paintNodes.length > pieceCount || pieceCount > paintNodes.length + 400) pieceCount = paintNodes.length

    property bool showAdvancedPanel: false

    // ---- Edição direta -------------------------------------------------
    property bool snapEnabled: true
    property var snapLines: ({"xs": [], "ys": []})
    property var dragBounds: null
    property real guideX: -1
    property real guideY: -1
    property string liveRotationId: ""
    property real liveRotation: 0
    property string liveCropId: ""
    property bool liveScalesText: false
    property string inlineTextId: ""
    readonly property bool manipulating: liveRectId !== "" || liveRotationId !== "" || Object.keys(liveNodeIds).length > 0
    readonly property bool fieldFocused: !!(activeFocusItem && activeFocusItem.cursorPosition !== undefined)
    // Na aba TV as teclas do encarte ficam desligadas: ninguém apaga uma oferta sem ver.
    readonly property bool typing: inlineTextId !== "" || fieldFocused || studioSection === 9 || photoOpen || pen.active
    readonly property bool canvasKeys: !typing && !!anchorNode && !smartSlotEditMode

    function run(command) {
        return JSON.parse(sceneBridge.dispatch(JSON.stringify(command)) || "{}")
    }

    function slotOfNode(id) {
        return Object.values(page && page.slots ? page.slots : {}).find(function(slot) {
            return Object.values(slot.node_by_role || {}).indexOf(id) >= 0
        }) || null
    }

    function slotProduct(slot) {
        var p = slot && slot.metadata ? slot.metadata.product_snapshot : null
        return slot && slot.product_id && p && Object.keys(p).length ? p : null
    }

    function productOfNode(node) {
        return node ? slotProduct(slotOfNode(String(node.id))) : null
    }

    function isPriceText(node) {
        var slot = slotOfNode(String(node.id))
        if (!slotProduct(slot))
            return false
        return ["price_reais", "price_cents", "currency", "unit"].some(function(role) {
            return String(slot.node_by_role[role] || "") === String(node.id)
        })
    }

    function editProductOf(node) {
        // O preço muda no produto, e não só no desenho: continua certo se a página for refeita.
        var slot = slotOfNode(String(node.id))
        var p = slotProduct(slot)
        if (!p)
            return
        productEditor.slotId = String(slot.id)
        editName.text = p.display_name || p.name || p.original_name || ""
        editPrice.text = moneyText(p.price)
        editClub.text = moneyText(p.app_price || p.club_price)
        editUnit.text = String(p.unit || "UN")
        editLimit.text = String(p.cpf_limit || p.limit || "")
        productEditor.open()
    }

    function saveProductEditor() {
        var changes = {
            "display_name": editName.text.trim(), "price": editPrice.text.trim(), "app_price": editClub.text.trim(),
            "unit": editUnit.text.trim(), "cpf_limit": editLimit.text.trim()}
        var slot = page && page.slots ? page.slots[productEditor.slotId] : null
        var result = run(slot && slot.product_id
            ? {"name": "update_product_data", "product_id": String(slot.product_id), "changes": changes, "cascade": true}
            : {"name": "update_product_fields", "slot_id": productEditor.slotId, "changes": changes})
        if (result.ok)
            productEditor.close()
        else
            editMessage.text = result.message || "Confira os valores."
    }

    function prepareSnap(ids) {
        // Página, ofertas inteiras, itens soltos e os elementos da mesma oferta.
        var xs = [0, page.width / 2, page.width]
        var ys = [0, page.height / 2, page.height]
        var first = Object.keys(ids)[0]
        var own = slotOfNode(first)
        var bounds = null
        function add(r) {
            xs.push(r.x, r.x + r.width / 2, r.x + r.width)
            ys.push(r.y, r.y + r.height / 2, r.y + r.height)
        }
        paintNodes.forEach(function(n) {
            var t = n.transform
            if (ids[n.id]) {
                if (n.kind === "group" && Object.keys(ids).length > 1)
                    return
                bounds = bounds ? {"x0": Math.min(bounds.x0, t.x), "y0": Math.min(bounds.y0, t.y),
                                   "x1": Math.max(bounds.x1, t.x + t.width), "y1": Math.max(bounds.y1, t.y + t.height)}
                                : {"x0": t.x, "y0": t.y, "x1": t.x + t.width, "y1": t.y + t.height}
                return
            }
            var slotChild = n.metadata && n.metadata.manual_item_slot_child
            if (n.kind !== "group" && !slotChild && !effectiveLocked(n))
                add(t)
        })
        slots().forEach(function(slot) {
            if (own && slot.id === own.id) {
                Object.values(slot.node_by_role || {}).forEach(function(id) {
                    var n = page.nodes[id]
                    if (n && !ids[id] && effectiveVisible(n) && n.kind !== "group")
                        add(n.transform)
                })
                return
            }
            add(slotBounds(slot))
        })
        dragBounds = bounds
        snapLines = {"xs": xs, "ys": ys}
    }

    function nearest(points, lines) {
        var best = null
        var reach = 5 / zoom
        for (var i = 0; i < points.length; ++i)
            for (var j = 0; j < lines.length; ++j) {
                var gap = lines[j] - points[i]
                if (Math.abs(gap) <= reach && (!best || Math.abs(gap) < Math.abs(best.gap)))
                    best = {"gap": gap, "line": lines[j]}
            }
        return best
    }

    function dragTo(dx, dy, free, straight) {
        if (straight) {  // Shift: anda reto
            if (Math.abs(dx) >= Math.abs(dy)) dy = 0
            else dx = 0
        }
        guideX = -1
        guideY = -1
        if (snapEnabled && !free && dragBounds) {
            var b = dragBounds
            var px = [b.x0 + dx, (b.x0 + b.x1) / 2 + dx, b.x1 + dx]
            var py = [b.y0 + dy, (b.y0 + b.y1) / 2 + dy, b.y1 + dy]
            // O meio da página ganha de qualquer outra guia próxima.
            var hx = nearest([px[1]], [page.width / 2]) || nearest(px, snapLines.xs)
            var hy = nearest([py[1]], [page.height / 2]) || nearest(py, snapLines.ys)
            if (hx) { dx += hx.gap; guideX = hx.line }
            if (hy) { dy += hy.gap; guideY = hy.line }
        }
        liveDx = dx
        liveDy = dy
    }

    function nudge(dx, dy) {
        if (canvasKeys)
            run({"name": "move", "dx": dx, "dy": dy, "snap": false})
    }

    function startInlineText(node) {
        if (!node || node.kind !== "text" || effectiveLocked(node))
            return
        inlineText.text = String(node.text || "")
        inlineTextId = String(node.id)
        inlineText.forceActiveFocus()
        inlineText.selectAll()
    }

    function finishInlineText(keep) {
        var id = inlineTextId
        if (!id)
            return
        inlineTextId = ""
        var node = page ? page.nodes[id] : null
        if (keep && node && String(node.text || "") !== inlineText.text)
            sceneBridge.editText(id, inlineText.text)
        sheet.forceActiveFocus()
    }

    function viewCenter(axis) {
        // Centro do que está visível, para o item novo aparecer na frente do usuário.
        if (!page)
            return 0
        var value = axis === "x" ? (viewport.contentX + viewport.width / 2 - sheet.x) / zoom
                                 : (viewport.contentY + viewport.height / 2 - sheet.y) / zoom
        var limit = axis === "x" ? page.width : page.height
        return Math.max(limit * .1, Math.min(limit * .9, value))
    }

    readonly property var readyTexts: typeof sceneBridge.readyTextsJson === "function" ? JSON.parse(sceneBridge.readyTextsJson() || "[]") : []
    function addReadyText(id) {
        return run({"name": "add_ready_text", "text_id": id, "x": viewCenter("x"), "y": viewCenter("y")})
    }
    function addTextHere() {
        var result = run({"name": "add_text", "text": "Seu texto", "x": viewCenter("x") - 170, "y": viewCenter("y") - 40,
                          "width": 340, "height": 80})
        if (result.ok && anchorNode)
            startInlineText(anchorNode)
    }

    function dropFiles(urls, docX, docY) {
        var count = 0
        for (var i = 0; i < urls.length; ++i) {
            var url = String(urls[i])
            if (!/\.(png|jpe?g|webp|bmp|gif|tiff?)$/i.test(url))
                continue
            var photo = null
            if (urls.length === 1)
                paintNodes.forEach(function(n) {
                    var t = n.transform
                    if (isProductPhoto(n) && docX >= t.x && docX <= t.x + t.width && docY >= t.y && docY <= t.y + t.height)
                        photo = n
                })
            if (photo) run({"name": "replace_image", "node_id": photo.id, "source": url})
            else run({"name": "add_image", "source": url, "x": docX + count * 24, "y": docY + count * 24})
            count += 1
        }
        return count
    }

    function selectInside(x0, y0, x1, y1, additive) {
        var ids = []
        paintNodes.forEach(function(n) {
            var t = n.transform
            if (n.kind !== "group" && !effectiveLocked(n) && t.x >= x0 && t.y >= y0 && t.x + t.width <= x1 && t.y + t.height <= y1)
                ids.push(n.id)
        })
        if (ids.length || !additive)
            run({"name": ids.length ? "select_many" : "clear_selection", "node_ids": ids, "additive": additive})
    }

    function isProductPhoto(node) {
        return !!(node && node.kind === "image" && node.metadata && node.metadata.manual_item_slot_child)
    }

    function beginNodeDrag(node, additive, toggle) {
        finishPhotoScale()
        if (!isSelected(node) || additive || toggle)
            sceneBridge.selectNodeAdvanced(String(node.id), additive, toggle)
        collectSelection()
    }

    function collectSelection() {
        var ids = ({})
        function add(id, guard) {
            var item = page ? page.nodes[id] : null
            if (!item || ids[id] || guard > 64)
                return
            ids[id] = true
            var children = item.children || []
            for (var i = 0; i < children.length; ++i)
                add(String(children[i]), guard + 1)
        }
        var chosen = selectedIds()
        for (var i = 0; i < chosen.length; ++i)
            if (page.nodes[chosen[i]] && !effectiveLocked(page.nodes[chosen[i]]))
                add(String(chosen[i]), 0)
        liveDx = 0
        liveDy = 0
        liveNodeIds = ids
        prepareSnap(ids)
    }

    function commitNodeDrag(node) {
        var dx = liveDx
        var dy = liveDy
        // O encaixe já foi mostrado durante o arraste: aqui nada pode pular.
        if (dx === 0 && dy === 0) {
            cancelNodeDrag()
            return
        }
        if (isProductPhoto(node) || snapEnabled)
            sceneBridge.dispatch(JSON.stringify({"name": "move", "dx": dx, "dy": dy, "snap": false}))
        else
            sceneBridge.moveSelectionAtZoom(dx, dy, zoom)
        cancelNodeDrag()
    }

    function commitNodeCopy() {
        var dx = liveDx
        var dy = liveDy
        cancelNodeDrag()
        run({"name": "duplicate", "dx": dx, "dy": dy})
    }

    function trackOfferOverStrip(item, x, y, node) {
        dragHoverPage = productOfNode(node) ? pageAt(item, x, y) : ""
        if (page && dragHoverPage === page.id)
            dragHoverPage = ""
    }
    function dropOfferOnStrip(node) {
        var target = dragHoverPage
        dragHoverPage = ""
        if (!target)
            return false
        var slot = slotOfNode(String(node.id))
        cancelNodeDrag()
        sendToPage(target, "", slot.id)
        return true
    }

    function cancelNodeDrag() {
        liveNodeIds = ({})
        liveDx = 0
        liveDy = 0
        guideX = -1
        guideY = -1
    }

    function liveOffset(node, axis) {
        if (!node || !liveNodeIds[node.id])
            return 0
        return axis === "x" ? liveDx : liveDy
    }

    function photoFullRect(node) {
        // Foto ampliada dentro da caixa (versões antigas): devolve a caixa inteira dela.
        var t = node.transform
        var z = Number(node.style.zoom || 1)
        var full = {"x": Number(t.x), "y": Number(t.y), "width": Number(t.width), "height": Number(t.height)}
        if (!isProductPhoto(node) || Math.abs(z - 1) < 0.0001 || node.style.fit === "cover" || node.style.fit === "fill")
            return full
        var fx = Number(node.style.focus_x === undefined ? 0.5 : node.style.focus_x)
        var fy = Number(node.style.focus_y === undefined ? 0.5 : node.style.focus_y)
        if (node.style.flip_x) fx = 1 - fx
        if (node.style.flip_y) fy = 1 - fy
        return {"x": full.x + full.width * (1 - z) * fx, "y": full.y + full.height * (1 - z) * fy,
                "width": full.width * z, "height": full.height * z}
    }

    function scalePhoto(node, factor) {
        if (liveRectId !== String(node.id)) {
            finishPhotoScale()
            liveRect = photoFullRect(node)
            liveRectId = String(node.id)
        }
        var now = liveRect
        var side = Math.max(now.width, now.height)
        var limit = page ? Math.max(Number(page.width), Number(page.height)) * 1.5 : 2000
        var f = Math.max(24, Math.min(limit, side * factor)) / side
        liveRect = {"x": now.x + now.width * (1 - f) / 2, "y": now.y + now.height * (1 - f) / 2,
                    "width": now.width * f, "height": now.height * f}
        photoScaleTimer.restart()
    }

    function finishPhotoScale() {
        if (!photoScaleTimer.running)
            return
        photoScaleTimer.stop()
        commitPhotoRect()
    }

    function commitPhotoRect() {
        var id = liveRectId
        var rect = liveRect
        if (id && rect)
            sceneBridge.dispatch(JSON.stringify({"name": "scale_product_photo", "node_id": id, "x": rect.x, "y": rect.y,
                                                 "width": rect.width, "height": rect.height}))
        clearLiveRect()
    }

    function clearLiveRect() {
        liveRectId = ""
        liveRect = null
        liveCropId = ""
    }

    function fitPage() {
        if (!page || viewport.width < 80 || viewport.height < 80)
            return
        fittingPage = true
        zoom = Math.max(0.12, Math.min(3.5, Math.min((viewport.width - sheet.leftRoom - 40) / page.width,
                                                     (viewport.height - sheet.topRoom - 32) / page.height)))
        fittingPage = false
        autoFitPage = true
        viewport.contentX = 0
        viewport.contentY = 0
    }

    function zoomAt(value, viewX, viewY) {
        // O ponto sob o cursor continua no lugar.
        var px = (viewport.contentX + viewX - sheet.x) / zoom
        var py = (viewport.contentY + viewY - sheet.y) / zoom
        zoom = Math.max(0.12, Math.min(3.5, value))
        viewport.contentX = Math.max(0, Math.min(viewport.contentWidth - viewport.width, sheet.x + px * zoom - viewX))
        viewport.contentY = Math.max(0, Math.min(viewport.contentHeight - viewport.height, sheet.y + py * zoom - viewY))
    }

    function zoomStep(step) {
        zoomAt(zoom + step, viewport.width / 2, viewport.height / 2)
    }

    // Miniaturas: só a página que mudou é redesenhada, e depois que o usuário para de mexer.
    property var thumbData: []
    function refreshThumbs() {
        thumbData = (scene.pages || []).map(function(item) {
            var list = Object.values(item.nodes || {})
                .filter(function(n) { return n && n.visible !== false && n.transform && n.kind !== "group" && n.kind !== "path" })
                .sort(function(a, b) { return a.z_index - b.z_index })
                .slice(0, 260)
                .map(function(n) {
                    var st = n.style || {}
                    var w = Number(n.transform.width), h = Number(n.transform.height)
                    return {"i": n.id, "k": n.kind, "x": n.transform.x, "y": n.transform.y, "w": w, "h": h, "a": Number(n.transform.rotation || 0),
                            "c": n.kind === "text" ? (st.color || "#111827") : (st.fill || "transparent"),
                            "r": Number(st.radius || 0) > 0 ? Number(st.radius) : Number(st.radius_ratio || 0) * Math.min(w, h),
                            "t": n.kind === "text" ? String(n.text || "") : "", "f": String(st.font_family || "Segoe UI"),
                            "p": Math.max(4, Number(st.font_size || 20) * (String(st.font_size_unit || "pt") === "pt" ? 1.333333 : 1)),
                            "s": n.kind === "image" || n.kind === "background" ? String(imageSource(n)) : "",
                            "m": st.fit === "fill" ? Image.Stretch : st.fit === "cover" ? Image.PreserveAspectCrop : Image.PreserveAspectFit}
                })
            return JSON.stringify({"w": Number(item.width || 1080), "h": Number(item.height || 1350), "bg": item.background || "#FFFFFF", "n": list})
        })
    }
    Timer { id: thumbTimer; interval: 450; running: true; onTriggered: { window.refreshThumbs(); window.refreshLayoutOptions(); window.refreshCheck() } }

    function handleRect(base, dir, dx, dy, keepRatio) {
        // Mesma conta do comando resize_handle, para a prévia bater com o resultado.
        var x = base.x, y = base.y, right = base.x + base.width, bottom = base.y + base.height
        var nx = x, ny = y, nr = right, nb = bottom, least = 4
        var w = dir.indexOf("w") >= 0, e = dir.indexOf("e") >= 0, n = dir.indexOf("n") >= 0, south = dir.indexOf("s") >= 0
        if (w) nx = Math.min(right - least, x + dx)
        if (e) nr = Math.max(x + least, right + dx)
        if (n) ny = Math.min(bottom - least, y + dy)
        if (south) nb = Math.max(y + least, bottom + dy)
        var nw = nr - nx, nh = nb - ny
        if (keepRatio && base.width > 0 && base.height > 0) {
            var ratio = base.width / base.height
            if ((e || w) && !(n || south)) nh = nw / ratio
            else if ((n || south) && !(e || w)) nw = nh * ratio
            else {
                if (Math.abs(nw - base.width) / Math.max(base.width, 1) >= Math.abs(nh - base.height) / Math.max(base.height, 1)) nh = nw / ratio
                else nw = nh * ratio
                if (w) nx = right - nw
                if (n) ny = bottom - nh
            }
        }
        return {"x": nx, "y": ny, "width": Math.max(least, nw), "height": Math.max(least, nh)}
    }

    Timer {
        id: photoScaleTimer
        interval: 220
        onTriggered: window.commitPhotoRect()
    }

    function clearSlotPreview() {
        activeSlotPreview = null
        activeSlotBaseBounds = null
        activeSlotPreviewMembers = ({})
    }
    property var anchorNode: selectedNode()
    property var draggedProduct: null
    property bool productDragActive: false
    property real productDragX: 0
    property real productDragY: 0
    property string dragHoverSlotId: ""

    function activePage() {
        if (!scene.pages || !scene.pages.length)
            return null
        for (var i = 0; i < scene.pages.length; ++i)
            if (scene.pages[i].id === scene.active_page_id)
                return scene.pages[i]
        return scene.pages[0]
    }

    function nodes() {
        return page ? Object.values(page.nodes || {}) : []
    }

    function slots() {
        // Beta 44: the Blue slot is unchanged; include only the two
        // explicit new manual presets, never revive retired legacy presets.
        return page ? Object.values(page.slots || {}).filter(function(slot) {
            var meta = slot.metadata || {}
            return meta.limpeza_blue_profile === "limpeza-blue-v1"
                || meta.preset_id === "individual-beta44"
                || meta.preset_id === "multi-cell-beta44"
        }) : []
    }

    function products() {
        return catalogProducts
    }

    function selectedIds() {
        return selectionState.selection || []
    }

    function selectedNode() {
        if (!page)
            return null
        var id = selectionState.anchor_id || ""
        if (id && page.nodes[id])
            return page.nodes[id]
        var selected = selectedIds()
        return selected.length && page.nodes[selected[0]] ? page.nodes[selected[0]] : null
    }

    function isSelected(node) {
        return selectedIds().indexOf(node.id) >= 0
    }

    function effectiveVisible(node) {
        if (!node || node.visible === false)
            return false
        var parentId = node.parent_id || ""
        var guard = 0
        while (parentId && page && page.nodes[parentId] && guard++ < 128) {
            if (page.nodes[parentId].visible === false)
                return false
            parentId = page.nodes[parentId].parent_id || ""
        }
        return true
    }

    function effectiveLocked(node) {
        if (!node)
            return true
        if (node.locked)
            return true
        var parentId = node.parent_id || ""
        var guard = 0
        while (parentId && page && page.nodes[parentId] && guard++ < 128) {
            if (page.nodes[parentId].locked)
                return true
            parentId = page.nodes[parentId].parent_id || ""
        }
        return false
    }

    function effectiveOpacity(node) {
        if (!node)
            return 0
        var value = Number(node.opacity === undefined ? 1 : node.opacity)
        var parentId = node.parent_id || ""
        var guard = 0
        while (parentId && page && page.nodes[parentId] && guard++ < 128) {
            value *= Number(page.nodes[parentId].opacity === undefined ? 1 : page.nodes[parentId].opacity)
            parentId = page.nodes[parentId].parent_id || ""
        }
        return Math.max(0, Math.min(1, value))
    }

    function localSource(value) {
        var text = String(value || "")
        if (!text)
            return ""
        if (/^[A-Za-z]:[\\/]/.test(text))
            return "file:///" + text.replace(/\\/g, "/")
        return text
    }

    function imageSource(node) {
        if (!node)
            return ""
        var metadata = node.metadata || {}
        var assetSource = ""
        if (node.asset_id && sceneAssets[node.asset_id])
            assetSource = sceneAssets[node.asset_id].source || ""
        return localSource(metadata.bound_image_source || metadata.source_url || assetSource)
    }

    function textInset(style, key) {
        var insets = style && style.text_insets ? style.text_insets : {}
        return Math.max(0, Number(insets[key] || 0)) * zoom
    }

    function textLineHeightMode(style) {
        if (style && Number(style.line_spacing_px || 0) > 0)
            return Text.FixedHeight
        return Text.ProportionalHeight
    }

    function textLineHeight(style) {
        if (!style)
            return 1.0
        var fixed = Number(style.line_spacing_px || 0)
        if (fixed > 0)
            return Math.max(1, fixed * zoom)
        var proportional = Number(style.line_spacing_percent || 0)
        if (proportional > 10)
            proportional = proportional / 100.0
        return proportional > 0 ? proportional : 1.0
    }

    function hasCustomPath(node) {
        return !!(node && node.metadata && node.metadata.custom_path && node.metadata.custom_path.paths && node.metadata.custom_path.paths.length)
    }

    function slotBounds(slot) {
        if (!page || !slot)
            return {"x": 0, "y": 0, "width": 0, "height": 0}
        // The previous bounding box came from old role metadata and could be
        // hundreds of pixels away from the visible card after move/resize.
        // Always anchor manual Azul slots to the ACTUAL scene root.
        var rootId = slot.metadata ? String(slot.metadata.multi_parent_id || slot.metadata.root_node_id || "") : ""
        var root = rootId && page.nodes ? page.nodes[rootId] : null
        if (root && root.transform) {
            var t = root.transform
            return {"x": Number(t.x), "y": Number(t.y),
                    "width": Number(t.width), "height": Number(t.height)}
        }
        var effective = slot.metadata ? slot.metadata.effective_bounds : null
        if (effective) {
            var ew = Math.max(0, Number(effective.width || 0))
            var eh = Math.max(0, Number(effective.height || 0))
            if (ew > 0 && eh > 0)
                return {"x": Number(effective.x || 0), "y": Number(effective.y || 0), "width": ew, "height": eh}
        }
        var cardId = slot.metadata ? String(slot.metadata.semantic_product_card_id || "") : ""
        var blocks = page.metadata && page.metadata.semantic_blocks ? page.metadata.semantic_blocks : {}
        if (cardId && blocks[cardId] && blocks[cardId].bounds) {
            var semantic = blocks[cardId].bounds
            var sw = Math.max(0, Number(semantic.width || 0))
            var sh = Math.max(0, Number(semantic.height || 0))
            if (sw > 0 && sh > 0)
                return {"x": Number(semantic.x || 0), "y": Number(semantic.y || 0), "width": sw, "height": sh}
        }
        var ids = Object.values(slot.node_by_role || {})
        var minX = 1e18, minY = 1e18, maxX = -1e18, maxY = -1e18
        for (var i = 0; i < ids.length; ++i) {
            var node = page.nodes[ids[i]]
            if (!node)
                continue
            var t = node.transform
            minX = Math.min(minX, Number(t.x))
            minY = Math.min(minY, Number(t.y))
            maxX = Math.max(maxX, Number(t.x) + Number(t.width))
            maxY = Math.max(maxY, Number(t.y) + Number(t.height))
        }
        if (minX === 1e18)
            return {"x": 0, "y": 0, "width": 0, "height": 0}
        return {"x": minX, "y": minY, "width": Math.max(1, maxX - minX), "height": Math.max(1, maxY - minY)}
    }

    function productLabel(product) {
        if (!product)
            return "Produto"
        return String(product.display_name || product.name || product.original_name || "Produto")
    }

    function slotAtDocumentPoint(x, y) {
        var available = Object.values(page && page.slots ? page.slots : {})
        var winner = null
        var winnerArea = 1e30
        for (var i = 0; i < available.length; ++i) {
            var bounds = slotBounds(available[i])
            if (x < bounds.x || y < bounds.y || x > bounds.x + bounds.width || y > bounds.y + bounds.height)
                continue
            var area = Math.max(1, bounds.width * bounds.height)
            if (area < winnerArea) {
                winner = available[i]
                winnerArea = area
            }
        }
        return winner
    }

    // ---- Produto de uma página para outra ----------------------------------
    property string dragHoverPage: ""
    property bool dragOverSheet: false
    readonly property int pageOfferCount: Object.values(page && page.slots ? page.slots : {}).filter(function(slot) { return !!slot.product_id }).length
    function pageNumber(pageId) {
        return (scene.pages || []).findIndex(function(item) { return item.id === pageId }) + 1
    }
    function pageAt(item, x, y) {
        // Miniatura que está debaixo do cursor.
        for (var i = 0; i < pageStrip.count; ++i) {
            var card = pageStrip.itemAt(i)
            if (!card) continue
            var point = item.mapToItem(card, x, y)
            if (point.x >= 0 && point.y >= 0 && point.x <= card.width && point.y <= card.height)
                return String(card.modelData.id || "")
        }
        return ""
    }
    function offerCount(pageId) {
        var found = (scene.pages || [])[pageNumber(pageId) - 1]
        return Object.values(found && found.slots ? found.slots : {}).filter(function(slot) { return !!slot.product_id }).length
    }
    function sendToPage(pageId, productId, slotId) {
        finishPhotoScale()
        smartSlotEditMode = false
        smartSlotInspectionMode = false
        selectedSlotId = ""
        return run({"name": "send_to_page", "page_id": String(pageId), "product_id": String(productId || ""), "slot_id": String(slotId || "")})
    }
    function addProductHere(product) {
        // Com uma vaga vazia escolhida, entra nela; senão a página ganha mais um espaço.
        var slot = selectedSlotId && page && page.slots ? page.slots[selectedSlotId] : null
        if (slot && !slot.product_id)
            bindProduct(product)
        else if (page)
            sendToPage(page.id, product.id || product.product_id, "")
    }
    function dragHint() {
        if (dragHoverPage)
            return "Solte na página " + pageNumber(dragHoverPage) + " (fica com " + (offerCount(dragHoverPage) + 1) + ")"
        if (dragHoverSlotId)
            return page.slots[dragHoverSlotId] && page.slots[dragHoverSlotId].product_id ? "Solte para trocar o produto" : "Solte para aplicar o produto"
        if (dragOverSheet)
            return "Solte para adicionar (fica com " + (pageOfferCount + 1) + ")"
        return "Leve até a página ou uma miniatura"
    }

    function beginProductDrag(sourceItem, mouseX, mouseY, product) {
        draggedProduct = product
        productDragActive = true
        updateProductDrag(sourceItem, mouseX, mouseY, product)
    }

    function updateProductDrag(sourceItem, mouseX, mouseY, product) {
        if (!sourceItem || !product)
            return
        draggedProduct = product
        var globalPoint = sourceItem.mapToItem(window.contentItem, mouseX, mouseY)
        productDragX = globalPoint.x
        productDragY = globalPoint.y
        dragHoverPage = pageAt(sourceItem, mouseX, mouseY)
        dragOverSheet = false
        if (dragHoverPage || !page || !sheet) {
            dragHoverSlotId = ""
            return
        }
        var sheetPoint = sourceItem.mapToItem(sheet, mouseX, mouseY)
        if (sheetPoint.x < 0 || sheetPoint.y < 0 || sheetPoint.x > sheet.width || sheetPoint.y > sheet.height) {
            dragHoverSlotId = ""
            return
        }
        var target = slotAtDocumentPoint(sheetPoint.x / zoom, sheetPoint.y / zoom)
        dragHoverSlotId = target ? target.id : ""
        dragOverSheet = true
    }

    function finishProductDrag(sourceItem, mouseX, mouseY, product) {
        if (!sourceItem || !product || !page || !sheet) {
            cancelProductDrag()
            return
        }
        var overPage = pageAt(sourceItem, mouseX, mouseY)
        if (overPage) {
            sendToPage(overPage, product.id || product.product_id, "")
            cancelProductDrag()
            return
        }
        var point = sourceItem.mapToItem(sheet, mouseX, mouseY)
        if (point.x >= 0 && point.y >= 0 && point.x <= sheet.width && point.y <= sheet.height) {
            var productId = String(product.id || product.product_id || "")
            if (productId) {
                var resultRaw = sceneBridge.dispatch(JSON.stringify({
                    "name": "drop_product",
                    "product_id": productId,
                    "x": point.x / zoom,
                    "y": point.y / zoom,
                    "magnet_distance": 4 / Math.max(zoom, 0.01),
                    "adapt": true
                }))
                try {
                    var result = JSON.parse(resultRaw)
                    if (result.ok && result.payload && result.payload.drop_target) {
                        selectedSlotId = String(result.payload.drop_target.slot_id || selectedSlotId)
                        if (autoRemoveProductBackground && selectedSlotId)
                            sceneBridge.removeSlotBackground(selectedSlotId)
                    }
                } catch (error) {
                    console.warn("SR drag-and-drop: resposta inválida", error)
                }
            }
        }
        cancelProductDrag()
    }

    function cancelProductDrag() {
        dragHoverPage = ""
        dragOverSheet = false
        productDragActive = false
        draggedProduct = null
        dragHoverSlotId = ""
    }

    function bindProduct(product) {
        if (!selectedSlotId) {
            sceneBridge.dispatch(JSON.stringify({"name": "clear_selection"}))
            return
        }
        var chosenSlot = selectedSlotId
        var result = JSON.parse(sceneBridge.dispatch(JSON.stringify({"name": "move_product", "slot_id": chosenSlot, "product_id": product.id})))
        if (result.ok && autoRemoveProductBackground)
            sceneBridge.removeSlotBackground(chosenSlot)
    }

    function selectedSmartSlot() {
        for (var i = 0; i < slots().length; ++i)
            if (slots()[i].id === selectedSlotId)
                return slots()[i]
        return null
    }

    function nodeBelongsToSelectedSlot(node) {
        var slot = selectedSmartSlot()
        if (!node || !slot || !page || !page.nodes)
            return false
        var rootId = String(slot.metadata.root_node_id || "")
        var current = node
        for (var depth = 0; current && depth < 30; ++depth) {
            if (String(current.id) === rootId)
                return true
            current = page.nodes[String(current.parent_id || "")]
        }
        return false
    }

    function propertyProduct() {
        if (anchorNode && !selectedSlotId)
            return null
        if (inspectorProduct)
            return inspectorProduct
        var slot = selectedSmartSlot()
        if (!slot)
            return null
        var p = slot.metadata ? slot.metadata.product_snapshot : null
        return p && Object.keys(p).length ? p : null
    }

    function refreshPropertyFields() {
        var product = propertyProduct()
        if (product) {
            inspectorProductName.text = product.display_name || product.name || product.original_name || ""
            inspectorPrice.text = String(product.price || "")
            inspectorAppPrice.text = String(product.app_price || product.club_price || "")
            inspectorUnit.text = String(product.unit || "UN")
        } else {
            inspectorProductName.text = ""
            inspectorPrice.text = ""
            inspectorAppPrice.text = ""
            inspectorUnit.text = "UN"
        }
    }

    function saveProductProperties() {
        var product = propertyProduct()
        if (!product)
            return
        var changes = {
            "display_name": inspectorProductName.text,
            "price": inspectorPrice.text,
            "app_price": inspectorAppPrice.text,
            "unit": inspectorUnit.text
        }
        var command
        if (inspectorProduct && String(product.id || product.product_id || "")) {
            command = {"name":"update_product_data",
                       "product_id":String(product.id || product.product_id),
                       "changes":changes, "cascade":true}
        } else {
            command = {"name":"update_product_fields",
                       "slot_id":selectedSlotId, "changes":changes}
        }
        var result = JSON.parse(sceneBridge.dispatch(JSON.stringify(command)))
        inspectorStatus = result.message || ""
    }

    onInspectorProductChanged: Qt.callLater(refreshPropertyFields)
    onSelectedSlotIdChanged: {
        inspectorProduct = null
        Qt.callLater(refreshPropertyFields)
    }
    onGeometryNodeChanged: Qt.callLater(refreshGeometryFields)

    function syncInspector() {
        var node = selectedNode()
        anchorNode = node
        var nodeId = node ? String(node.id) : ""
        if (nodeId !== lastInspectorNodeId) {
            inspectorProduct = null
            if (nodeId && !nodeBelongsToSelectedSlot(node))
                selectedSlotId = ""
            lastInspectorNodeId = nodeId
        }
        if (!node) {
            inspectorName.text = "Nada selecionado"
            textEditor.text = ""
            return
        }
        inspectorName.text = node.name || node.kind || "Elemento"
        textEditor.text = node.kind === "text" ? (node.text || "") : ""
    }

    // A seleção fica à parte da cena: trocar o item escolhido não refaz as peças da página.
    property var selectionState: ({"selection": scene.editor && scene.editor.selection || [], "anchor_id": scene.editor && scene.editor.anchor_id || ""})

    // Partes da cena que várias telas usam: só avisam quem depende delas quando mudam de verdade.
    property var catalogProducts: scene.editor && scene.editor.products || []
    property var campaignAssets: scene.editor && scene.editor.campaign_assets || []
    property var galleryArt: scene.editor && scene.editor.flyer_gallery || []
    property var inactiveCodes: scene.editor && scene.editor.inactive_product_codes || []
    property var highlightedIds: scene.editor && scene.editor.highlighted_product_ids || []
    property var sceneAssets: scene.assets || ({})
    property bool sceneShared: false

    function without(source, changes, dropped) {
        var result = Object.assign({}, source, changes)
        ;(dropped || []).forEach(function(key) { delete result[key] })
        return result
    }

    // Junta o que mudou com o que já está na tela (ver scene_update.py). O que é igual continua o mesmo objeto.
    function applySceneUpdate(update) {
        if (update.full)
            return update.full
        var next = without(scene, update.set, update.drop)
        next.editor = without(scene.editor, update.editor, update.editor_drop)
        var known = {}
        scene.pages.forEach(function(item) { known[item.id] = item })
        next.pages = update.pages.map(function(item) {
            if (item.full)
                return item.full
            var old = known[item.id]
            if (!item.set)
                return old
            return Object.assign({}, old, item.set, {"nodes": without(old.nodes, item.nodes, item.gone)})
        })
        return next
    }

    function readScene() {
        if (sceneBridge.sceneUpdateJson === undefined)
            return JSON.parse(sceneBridge.sceneJson)
        return applySceneUpdate(JSON.parse(sceneBridge.sceneUpdateJson))
    }

    function shareScene() {
        // Na primeira vez grava sempre: solta a ligação inicial, que avisaria a cada troca de cena.
        var first = !sceneShared
        var editor = scene.editor || {}
        sceneShared = true
        if (first || catalogProducts !== editor.products) catalogProducts = editor.products || []
        if (first || campaignAssets !== editor.campaign_assets) campaignAssets = editor.campaign_assets || []
        if (first || galleryArt !== editor.flyer_gallery) galleryArt = editor.flyer_gallery || []
        if (first || inactiveCodes !== editor.inactive_product_codes) inactiveCodes = editor.inactive_product_codes || []
        if (first || highlightedIds !== editor.highlighted_product_ids) highlightedIds = editor.highlighted_product_ids || []
        if (first || sceneAssets !== scene.assets) sceneAssets = scene.assets || ({})
        selectionState = {"selection": editor.selection || [], "anchor_id": editor.anchor_id || ""}
        var next = activePage()
        if (first || next !== page) page = next
    }

    function refreshScene() {
        scene = readScene()
        shareScene()
        afterSelection()
    }

    function refreshSelection(raw) {
        var next = JSON.parse(raw)
        if (scene.editor) {
            scene.editor.selection = next.selection
            scene.editor.anchor_id = next.anchor_id
        }
        selectionState = next
        afterSelection()
    }

    function afterSelection() {
        var availableSlots = slots()
        var stillExists = false
        for (var i = 0; i < availableSlots.length; ++i)
            if (availableSlots[i].id === selectedSlotId)
                stillExists = true
        if (!stillExists)
            selectedSlotId = ""
        hoveredSlotId = ""
        dragHoverSlotId = ""
        Qt.callLater(syncInspector)
        Qt.callLater(refreshPropertyFields)
    }

    Connections {
        target: sceneBridge
        function onSceneChanged() {
            window.refreshScene()
            thumbTimer.restart()
            if (window.products().length !== reviewProductCount)
                Qt.callLater(window.refreshImageBank)
        }
    }

    Connections {
        target: sceneBridge
        ignoreUnknownSignals: true
        function onSelectionOnly(raw) { window.refreshSelection(raw) }
    }

    Component.onCompleted: {
        refreshScene()
        // O projeto aberto manda; projeto novo segue a última escolha do usuário.
        var saved = scene.metadata ? scene.metadata.reference_by_category : undefined
        autoByCategory = saved === undefined ? sceneBridge.autoByCategory : !!saved
        syncInspector()
        Qt.callLater(refreshImageBank)
        // O SR Studio trouxe uma planilha diferente da usada neste encarte.
        if (scene.editor && scene.editor.sheet_waiting)
            Qt.callLater(function() { window.previewPriceUpdate("") })
    }

    Shortcut { sequence: StandardKey.Undo; enabled: !photoOpen; onActivated: sceneBridge.undo() }
    Shortcut { sequence: StandardKey.Redo; enabled: !photoOpen; onActivated: sceneBridge.redo() }
    Shortcut { sequence: StandardKey.Delete; enabled: studioSection !== 9 && !photoOpen; onActivated: sceneBridge.dispatch('{"name":"delete"}') }
    Timer {
        id: saveProductSidebarWidth
        interval: 650
        repeat: false
        onTriggered: sceneBridge.saveProductSidebarWidth(Math.round(window.productSidebarWidth))
    }

    Shortcut { sequence: "Ctrl+K"; enabled: studioSection !== 9 && !photoOpen && window.hasPlacedProducts(); onActivated: window.openTalk() }
    Shortcut { sequence: "Ctrl+D"; enabled: studioSection !== 9 && !photoOpen; onActivated: selectedSlotId ? duplicateSelectedSmartSlot() : sceneBridge.dispatch('{"name":"duplicate"}') }
    Shortcut { sequence: "Ctrl+G"; enabled: studioSection !== 9 && !photoOpen; onActivated: sceneBridge.dispatch('{"name":"group"}') }
    Shortcut { sequence: "Ctrl+Shift+G"; enabled: studioSection !== 9 && !photoOpen; onActivated: sceneBridge.dispatch('{"name":"ungroup"}') }
    Shortcut { sequence: "G"; enabled: !window.typing; onActivated: showGrid = !showGrid }
    Shortcut { sequence: "T"; enabled: !window.typing && !!page; onActivated: window.addTextHere() }
    Shortcut { sequence: "P"; enabled: !window.typing && !!page; onActivated: pen.start() }
    Shortcut { sequence: "E"; enabled: !window.typing && !!anchorNode; onActivated: window.showEffects = !window.showEffects }
    Shortcut { sequence: "Left"; enabled: window.canvasKeys; onActivated: window.nudge(-1, 0) }
    Shortcut { sequence: "Right"; enabled: window.canvasKeys; onActivated: window.nudge(1, 0) }
    Shortcut { sequence: "Up"; enabled: window.canvasKeys; onActivated: window.nudge(0, -1) }
    Shortcut { sequence: "Down"; enabled: window.canvasKeys; onActivated: window.nudge(0, 1) }
    Shortcut { sequence: "Shift+Left"; enabled: window.canvasKeys; onActivated: window.nudge(-10, 0) }
    Shortcut { sequence: "Shift+Right"; enabled: window.canvasKeys; onActivated: window.nudge(10, 0) }
    Shortcut { sequence: "Shift+Up"; enabled: window.canvasKeys; onActivated: window.nudge(0, -10) }
    Shortcut { sequence: "Shift+Down"; enabled: window.canvasKeys; onActivated: window.nudge(0, 10) }
    Shortcut { sequence: "Ctrl+A"; enabled: !window.typing && !!page; onActivated: window.selectInside(-99999, -99999, 99999, 99999, false) }
    Shortcut {
        sequence: StandardKey.Cut
        enabled: window.canvasKeys
        onActivated: { window.run({"name": "copy"}); window.run({"name": "delete"}) }
    }
    Shortcut { sequence: "Ctrl+]"; enabled: window.canvasKeys; onActivated: window.run({"name": "layer", "mode": "above"}) }
    Shortcut { sequence: "Ctrl+["; enabled: window.canvasKeys; onActivated: window.run({"name": "layer", "mode": "below"}) }
    Shortcut { sequence: "Backspace"; enabled: window.canvasKeys; onActivated: window.run({"name": "delete"}) }
    Shortcut {
        sequence: "Escape"
        enabled: !window.typing && (!!anchorNode || smartSlotEditMode)
        onActivated: { smartSlotEditMode = false; smartSlotInspectionMode = false; window.run({"name": "clear_selection"}) }
    }



    // Shortcuts once owned by ProjectActions.qml. Preserve them after
    // eliminating the floating legacy project toolbar.
    Shortcut { sequence: StandardKey.Save; onActivated: saveProjectDialog.open() }
    Shortcut { sequence: StandardKey.Copy; enabled: studioSection !== 9 && !photoOpen; onActivated: sceneBridge.dispatch('{"name":"copy"}') }
    Shortcut { sequence: StandardKey.Paste; enabled: studioSection !== 9 && !photoOpen; onActivated: sceneBridge.dispatch('{"name":"paste"}') }
    header: null

    property bool photoOpen: false
    property bool showEffects: false
    readonly property var shapeLibrary: JSON.parse(sceneBridge.shapesJson || "[]")
    function addShape(id) {
        run({"name": "add_shape", "shape": id, "x": viewCenter("x"), "y": viewCenter("y"), "size": (page ? page.width : 1080) / 4})
        showEffects = true
    }
    function paintCommands(ctx, steps, sx, sy) {
        // Mesmos comandos do custom_path: usado nas miniaturas das formas.
        ctx.beginPath()
        steps.forEach(function(step) {
            var p = (step.points || []).map(function(q) { return [q[0] * sx, q[1] * sy] })
            if (step.op === "M") ctx.moveTo(p[0][0], p[0][1])
            else if (step.op === "L") ctx.lineTo(p[0][0], p[0][1])
            else if (step.op === "C") ctx.bezierCurveTo(p[0][0], p[0][1], p[1][0], p[1][1], p[2][0], p[2][1])
            else if (step.op === "Q") ctx.quadraticCurveTo(p[0][0], p[0][1], p[1][0], p[1][1])
            else ctx.closePath()
        })
    }
    FileDialog {
        id: psdDialog
        title: "Abrir PSD do Photoshop em uma página nova"
        nameFilters: ["Photoshop (*.psd *.psb)"]
        onAccepted: sceneBridge.openPsd(selectedFile.toString())
    }
    FileDialog {
        id: psdSaveDialog
        title: "Salvar esta página com camadas"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Photoshop (*.psd)"]
        defaultSuffix: "psd"
        onAccepted: sceneBridge.exportPsd(selectedFile.toString())
    }
    property string photoName: ""
    function openPhoto(node) {
        if (!node) return
        var product = productOfNode(node)
        photoName = product ? String(product.display_name || product.name || "") : ""
        var problem = photoBridge.open(String(node.id))
        if (problem) { sceneBridge.setStatusText(problem); return }
        photoOpen = true
    }
    function photoDone(message) { photoOpen = false; if (message) sceneBridge.setStatusText(message) }
    Loader {
        // Editar foto: fica na frente de tudo enquanto está aberta.
        objectName: "photoLoader"
        anchors.fill: parent
        z: 40000
        active: photoOpen
        sourceComponent: PhotoStudio { host: window; name: photoName }
    }

    Loader {
        // Aba TV: ocupa tudo à direita dos ícones. Só carrega quando é aberta.
        id: tvLoader
        objectName: "tvLoader"
        property bool wanted: false
        anchors.fill: parent
        anchors.leftMargin: 67
        z: 30000
        active: wanted
        visible: studioSection === 9
        sourceComponent: TvStudio { host: window; visible: studioSection === 9 }
        Connections { target: window; function onStudioSectionChanged() { if (studioSection === 9) tvLoader.wanted = true } }
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        SplitView {
            Layout.fillWidth: true
            Layout.fillHeight: true
            orientation: Qt.Horizontal
            Rectangle {
                id: catalogSidebar
                objectName: "catalogSidebar"
                SplitView.preferredWidth: studioSection === 0 ? window.productSidebarWidth : 332
                SplitView.minimumWidth: 340
                SplitView.maximumWidth: 565
                onWidthChanged: {
                    if (studioSection === 0 && width >= 340 && width <= 565
                            && Math.abs(width - window.productSidebarWidth) >= 2) {
                        window.productSidebarWidth = width
                        saveProductSidebarWidth.restart()
                    }
                }
                color: window.uiColor("#FFFFFF", "auto")
                border.color: window.uiColor("#E5EAF4", "border")
                RowLayout {
                    anchors.fill: parent
                    spacing: 0
                    Rectangle {
                        Layout.preferredWidth: 67
                        Layout.fillHeight: true
                        color: window.uiColor("#FBFCFF", "auto")
                        border.color: window.uiColor("#EEF1F8", "border")
                        ColumnLayout {
                            id: rail
                            anchors.fill: parent
                            anchors.topMargin: 11
                            anchors.bottomMargin: 6
                            spacing: 5
                            // Janela baixa: os ícones encolhem e a TV nunca fica cortada.
                            readonly property real cell: Math.max(50, Math.min(70, (height - 104) / railItems.count - spacing))
                            Repeater {
                                id: railItems
                                // Formas ficou junto de Texto; Slots e Camadas são de quem ajusta modelos.
                                model: [
                                    { icon:"produtos", title:"Produtos", section:0 },
                                    { icon:"layouts", title:"Layouts", section:2 },
                                    { icon:"fundos", title:"Fundos", section:6 },
                                    { icon:"texto", title:"Texto", section:4 },
                                    { icon:"projeto", title:"Projeto", section:8 }, { icon:"tv", title:"TV", section:9 },
                                    { icon:"slots", title:"Slots", section:1, extra:true }, { icon:"camadas", title:"Camadas", section:7, extra:true }
                                ].filter(function(item) { return window.advancedTools || !item.extra })
                                delegate: Item {
                                    id: railItem
                                    required property var modelData
                                    readonly property bool current: studioSection === modelData.section || (modelData.section === 4 && studioSection === 5)
                                    readonly property color tone: window.sectionColors[modelData.section]
                                    Layout.fillWidth: true
                                    Layout.preferredHeight: rail.cell
                                    objectName: "rail_" + modelData.section
                                    ColumnLayout {
                                        anchors.centerIn: parent
                                        spacing: 4
                                        Rectangle {
                                            Layout.alignment: Qt.AlignHCenter
                                            Layout.preferredWidth: Math.min(42, rail.cell - 18); Layout.preferredHeight: Math.min(42, rail.cell - 18)
                                            radius: 12
                                            color: railItem.current ? railItem.tone : Qt.rgba(railItem.tone.r, railItem.tone.g, railItem.tone.b,
                                                                                              railMouse.containsMouse ? .20 : window.darkMode ? .16 : .09)
                                            scale: railMouse.pressed ? .94 : railMouse.containsMouse ? 1.06 : 1
                                            Behavior on color { ColorAnimation { duration: 140 } }
                                            Behavior on scale { NumberAnimation { duration: 120; easing.type: Easing.OutBack } }
                                            Image {
                                                anchors.centerIn: parent
                                                width: 25; height: 25
                                                source: "icons/" + railItem.modelData.icon + (railItem.current ? "-claro" : "") + ".png"
                                                sourceSize.width: 75; sourceSize.height: 75
                                            }
                                        }
                                        Label {
                                            text: railItem.modelData.title
                                            Layout.alignment: Qt.AlignHCenter
                                            color: railItem.current ? railItem.tone : window.uiColor("#425072", "auto")
                                            font.pixelSize: 10; font.bold: railItem.current
                                        }
                                    }
                                    MouseArea {
                                        id: railMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onClicked: studioSection = railItem.modelData.section
                                    }
                                }
                            }
                            Item { Layout.fillHeight: true }
                            RailLink { objectName: "helpButton"; label: "Ajuda"; hint: "Como fazer um encarte, passo a passo"; onClicked: studioHelp.open() }
                            RailLink { objectName: "advancedToggle"; label: window.advancedTools ? "Simples" : "Avançado"; on: window.advancedTools
                                       hint: window.advancedTools ? "Esconder Slots, Camadas, réguas e grade" : "Mostrar Slots, Camadas, réguas e grade"
                                       onClicked: window.setAdvancedTools(!window.advancedTools) }
                        }
                    }
                    ColumnLayout {
                        Layout.fillHeight: true
                        Layout.fillWidth: true
                        Layout.margins: 13
                        spacing: 11
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                            Rectangle { Layout.preferredWidth: 5; Layout.preferredHeight: 20; radius: 2.5; color: window.sectionColor }
                            Label {
                                text: (studioSection === 0 && showProductImageReview) ? "Banco SR · Produtos" :
                                      ["Produtos","Slots","Layouts de Promoção","","Texto e Formas","Texto e Formas","Fundos e validade","Camadas","Projeto","TV"][studioSection]
                                color: window.uiColor("#111B38", "auto"); font.pixelSize: 17; font.bold: true
                            }
                            Item { Layout.fillWidth: true }
                            ToolButton {
                                visible: studioSection === 0 && showProductImageReview
                                text: "← Produtos"
                                onClicked: showProductImageReview = false
                            }
                        }
                        ColumnLayout {
                            Layout.fillHeight: true
                            Layout.fillWidth: true
                            visible: studioSection === 0 && !showProductImageReview
                            spacing: 11
                            GridLayout {
                                // Lado a lado quando o painel tem largura; senão, logo abaixo do botão.
                                Layout.fillWidth: true
                                columns: width >= 340 ? 2 : 1
                                columnSpacing: 8
                                rowSpacing: 2
                                LifeButton {
                                    objectName: "autoAssembleButton"
                                    Layout.fillWidth: true
                                    implicitHeight: 40
                                    icon: "varinha"
                                    label: "Montar automaticamente"
                                    tone: "#2C4BFA"
                                    toneEnd: "#7C3AED"
                                    enabled: window.products().length > 0
                                    onClicked: window.previewAutoPromotion()
                                }
                                CheckBox {
                                    objectName: "autoCategoryChoice"
                                    text: "Separar por categoria"
                                    font.pixelSize: 11
                                    checked: window.autoByCategory
                                    onToggled: window.chooseByCategory(checked)
                                    ToolTip.text: "Cesta básica, higiene, limpeza, bebidas e os demais setores, cada um nas suas páginas"
                                    ToolTip.visible: hovered
                                }
                            }
                            Label {
                                Layout.fillWidth: true
                                text: {
                                    var all = window.products()
                                    var inactive = all.filter(function(p) { return window.inactiveProduct(p) }).length
                                    var stars = all.filter(function(p) { return !window.inactiveProduct(p) && window.highlightedProduct(p) }).length
                                    return (all.length - inactive) + " ativos · " + inactive + " inativos · ★ " + stars + " exclusivos"
                                }
                                color: window.uiColor("#556783", "auto")
                                font.pixelSize: 10
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                TextField { Layout.fillWidth: true; placeholderText: "⌕  Buscar produtos..."; text: productQuery; onTextChanged: productQuery = text; font.pixelSize: 11 }
                            }
                            ComboBox {
                                Layout.fillWidth: true
                                model: ["Todos os produtos","Fora do encarte","Em outra página","Com imagem","Aguardando confirmação","Sem imagem disponível"]
                                onActivated: productFilter = currentText
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Label {
                                    Layout.fillWidth: true
                                    text: {
                                        var all = products()
                                        var count = all.filter(function(p) { return productImageState(p) === "linked" }).length
                                        return "Fotos encontradas: " + count + " / " + all.length
                                    }
                                    Layout.minimumWidth: 0; elide: Text.ElideRight; maximumLineCount: 1
                                    color: window.uiColor("#536783", "auto"); font.pixelSize: 11
                                }
                                ToolButton {
                                    text: "↻ Fotos"
                                    ToolTip.text: "Reconsultar o banco de imagens aprovado"
                                    ToolTip.visible: hovered
                                    onClicked: sceneBridge.refreshProductImages()
                                }
                                ToolButton {
                                    text: "Banco SR"
                                    ToolTip.text: "Buscar, recuperar e confirmar fotos apenas para produtos desta planilha"
                                    ToolTip.visible: hovered
                                    onClicked: window.openImageReviewFor(window.inspectorProduct)
                                }
                            }
                            Label { visible: window.advancedTools; text: "Destino do produto"; font.pixelSize: 10; color: window.uiColor("#79849A", "auto") }
                            ComboBox {
                                id: slotCombo
                                visible: window.advancedTools
                                Layout.fillWidth: true
                                model: slots()
                                textRole: "name"
                                valueRole: "id"
                                onActivated: selectedSlotId = currentValue
                            }
                                                        ListView {
                                id: productList
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true
                                spacing: 8
                                model: filteredProducts()
                                ScrollBar.vertical: SlimBar {}
                                delegate: Rectangle {
                                    id: productCard
                                    required property var modelData
                                    width: productList.width - 4
                                    height: Math.max(184, productInformation.implicitHeight + 80)
                                    radius: 11
                                    property bool inactive: window.inactiveProduct(productData)
                                    readonly property bool placed: window.isPlaced(modelData)
                                    readonly property color stateColor: inactive ? "#94A3B8" : placed ? "#16A34A" : "#F59E0B"
                                    color: inactive ? window.uiColor("#F1F3F7", "auto") : (productMouse.containsMouse ? window.uiColor("#F1F6FF", "auto") : window.uiColor("#FFFFFF", "auto"))
                                    border.color: productMouse.dragging || productMouse.containsMouse ? "#2C4BFA" : window.uiColor("#DCE5F1", "border")
                                    border.width: productMouse.dragging ? 2 : 1
                                    Behavior on color { ColorAnimation { duration: 120 } }
                                    Behavior on border.color { ColorAnimation { duration: 120 } }
                                    Rectangle {
                                        // Faixa colorida: verde no encarte, laranja fora dele.
                                        x: 1; y: 12; width: 4; height: parent.height - 24; radius: 2
                                        color: productCard.stateColor
                                    }
                                    property var productData: modelData
                                    ColumnLayout {
                                        z: 1 // Keep +, − and ★ clickable above the row drag target.
                                        anchors.fill: parent
                                        anchors.margins: 8
                                        anchors.leftMargin: 12
                                        spacing: 5
                                        RowLayout {
                                            Layout.fillWidth: true
                                            Layout.fillHeight: true
                                            spacing: 9
                                            Rectangle {
                                                Layout.preferredWidth: productCard.width < 285 ? 60 : 76
                                                Layout.preferredHeight: 92
                                                Layout.alignment: Qt.AlignVCenter
                                                radius: 8
                                                color: window.uiColor("#F8FAFE", "auto")
                                                border.color: window.uiColor("#E8EEF6", "border")
                                                Image {
                                                    anchors.centerIn: parent
                                                    width: 28; height: 28
                                                    visible: !(modelData.image_path || modelData.image)
                                                    source: "icons/foto.png"
                                                    sourceSize.width: 84; sourceSize.height: 84
                                                    opacity: .75
                                                }
                                                Image {
                                                    scale: productMouse.containsMouse ? 1.06 : 1
                                                    Behavior on scale { NumberAnimation { duration: 140 } }
                                                    anchors.fill: parent
                                                    anchors.margins: 3
                                                    source: localSource(modelData.image_path || modelData.image || "")
                                                    fillMode: Image.PreserveAspectFit
                                                    asynchronous: true
                                                    cache: true
                                                    smooth: true
                                                }
                                            }
                                            ColumnLayout {
                                                id: productInformation
                                                Layout.fillWidth: true
                                                Layout.alignment: Qt.AlignVCenter
                                                opacity: productCard.inactive ? 0.53 : 1.0
                                                spacing: 3
                                                Label {
                                                    Layout.fillWidth: true
                                                    text: modelData.display_name || modelData.name || modelData.original_name || "Produto"
                                                    color: window.uiColor("#152033", "auto")
                                                    font.bold: true
                                                    font.pixelSize: 12
                                                    wrapMode: Text.WordWrap
                                                    maximumLineCount: 3
                                                    elide: Text.ElideRight
                                                }
                                                Label {
                                                    text: String(modelData.unit || "UN").toUpperCase()
                                                    color: window.uiColor("#7886A0", "auto"); font.pixelSize: 10
                                                }
                                                Label {
                                                    Layout.fillWidth: true
                                                    text: productImageState(modelData) === "linked" ? "Com imagem" :
                                                          productImageState(modelData) === "pending" ? "Aguardando confirmação" :
                                                          "Sem imagem disponível"
                                                    elide: Text.ElideRight
                                                    color: productImageState(modelData) === "linked" ? window.uiColor("#12805C", "auto") :
                                                           productImageState(modelData) === "pending" ? window.uiColor("#9A6700", "auto") : window.uiColor("#64748B", "auto")
                                                    font.pixelSize: 10
                                                }
                                                // Sem foto: pesquisar no Google Imagens e colar a foto copiada, sem sair do produto.
                                                Flow {
                                                    objectName: "productPhotoSearch"
                                                    Layout.fillWidth: true
                                                    visible: productImageState(modelData) !== "linked" && !productCard.inactive
                                                    spacing: 10
                                                    Label {
                                                        objectName: "searchProductImage"
                                                        text: "Pesquisar no Google"
                                                        color: searchImageMouse.containsMouse ? "#1E3FD8" : "#2C4BFA"
                                                        font.pixelSize: 11; font.bold: true; font.underline: searchImageMouse.containsMouse
                                                        MouseArea {
                                                            id: searchImageMouse
                                                            anchors.fill: parent; anchors.margins: -4
                                                            hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                                            onClicked: sceneBridge.searchProductImage(productLabel(productCard.productData))
                                                        }
                                                    }
                                                    Label {
                                                        objectName: "pasteProductImage"
                                                        text: "Colar imagem copiada"
                                                        color: pasteImageMouse.containsMouse ? "#1E3FD8" : "#2C4BFA"
                                                        font.pixelSize: 11; font.bold: true; font.underline: pasteImageMouse.containsMouse
                                                        MouseArea {
                                                            id: pasteImageMouse
                                                            anchors.fill: parent; anchors.margins: -4
                                                            hoverEnabled: true; cursorShape: Qt.PointingHandCursor
                                                            onClicked: {
                                                                var p = productCard.productData
                                                                sceneBridge.pasteProductImage(String(p.id || p.product_id || ""), productLabel(p))
                                                            }
                                                        }
                                                    }
                                                }
                                                Label {
                                                    Layout.fillWidth: true
                                                    text: modelData.price ? ("Oferta R$ " + window.moneyText(modelData.price)) : "Sem preço"
                                                    elide: Text.ElideRight
                                                    color: window.uiColor("#1154D8", "auto"); font.bold: true; font.pixelSize: 15
                                                }
                                                Label {
                                                    Layout.fillWidth: true
                                                    visible: !!(modelData.app_price || modelData.club_price ||
                                                                modelData.wholesale_price || modelData.retail_price)
                                                    text: {
                                                        var extra = modelData.app_price || modelData.club_price ||
                                                                    modelData.wholesale_price || modelData.retail_price
                                                        var label = (modelData.app_price || modelData.club_price) ? "Clube SR " :
                                                                    (modelData.wholesale_price ? "Atacado " : "Varejo ")
                                                        return label + "R$ " + window.moneyText(extra)
                                                    }
                                                    elide: Text.ElideRight
                                                    color: window.uiColor("#C81E1E", "auto"); font.bold: true; font.pixelSize: 13
                                                }
                                            }
                                        }
                                        RowLayout {
                                            Layout.fillWidth: true
                                            spacing: 6
                                            Rectangle {
                                                Layout.preferredWidth: placedLabel.implicitWidth + 18
                                                Layout.preferredHeight: 21
                                                radius: 10.5
                                                color: Qt.rgba(productCard.stateColor.r, productCard.stateColor.g, productCard.stateColor.b, .15)
                                                Label {
                                                    id: placedLabel
                                                    anchors.centerIn: parent
                                                    text: productCard.inactive ? "Inativo neste encarte" : productCard.placed ? "Página " + window.placedProducts[String(productCard.modelData.id || productCard.modelData.product_id || "")] : productCard.width < 300 ? "Fora" : "Fora do encarte"
                                                    color: productCard.inactive ? window.uiColor("#64748B", "auto")
                                                           : productCard.placed ? window.uiColor("#0F7A4D", "auto") : window.uiColor("#A15C00", "auto")
                                                    font.pixelSize: 10
                                                    font.bold: true
                                                }
                                            }
                                            Item { Layout.fillWidth: true }
                                            MiniChip {
                                                visible: productCard.inactive || !productCard.placed || productCard.width > 330
                                                label: productCard.inactive ? "Usar" : "Pôr"
                                                tone: "#0F9D63"
                                                hint: productCard.inactive ? "Reativar produto" : "Adicionar a esta página (o layout se ajusta)"
                                                onClicked: {
                                                    window.inspectorProduct = productCard.productData
                                                    if (productCard.inactive)
                                                        sceneBridge.dispatch(JSON.stringify({"name":"set_product_active", "active":true,
                                                            "product_id":String(productCard.productData.id || productCard.productData.product_id || "")}))
                                                    else
                                                        window.addProductHere(productCard.productData)
                                                }
                                            }
                                            MiniChip {
                                                enabled: !productCard.inactive
                                                label: "Não usar"
                                                tone: "#64748B"
                                                hint: "Inativar para esta montagem, inclusive automática"
                                                onClicked: sceneBridge.dispatch(JSON.stringify({"name":"set_product_active", "active":false,
                                                    "product_id":String(productCard.productData.id || productCard.productData.product_id || "")}))
                                            }
                                            MiniChip {
                                                visible: !productCard.inactive
                                                label: on ? "★ Só dele" : "☆ Só dele"
                                                on: window.highlightedProduct(productCard.productData)
                                                tone: window.highlightedProduct(productCard.productData) ? "#E6A500" : "#C77700"
                                                ToolTip.text: "Criar um encarte exclusivo com este produto"
                                                hint: ToolTip.text
                                                onClicked: sceneBridge.dispatch(JSON.stringify({
                                                    "name":"toggle_product_highlight",
                                                    "product_id":String(productCard.productData.id || productCard.productData.product_id || "")
                                                }))
                                            }
                                        }
                                    }
                                    MouseArea {
                                        id: productMouse
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        acceptedButtons: Qt.LeftButton | Qt.RightButton
                                        preventStealing: dragging
                                        property real pressX: 0
                                        property real pressY: 0
                                        property bool dragging: false
                                        onPressed: {
                                            window.inspectorProduct = productCard.productData
                                            if (mouse.button === Qt.RightButton) {
                                                productActions.popup()
                                                return
                                            }
                                            pressX = mouse.x
                                            pressY = mouse.y
                                            dragging = false
                                        }
                                        onPositionChanged: {
                                            if (!pressed || productCard.inactive)
                                                return
                                            var dx = mouse.x - pressX
                                            var dy = mouse.y - pressY
                                            if (!dragging && Math.sqrt(dx * dx + dy * dy) >= 8) {
                                                dragging = true
                                                beginProductDrag(productMouse, mouse.x, mouse.y, productCard.productData)
                                            }
                                            if (dragging)
                                                updateProductDrag(productMouse, mouse.x, mouse.y, productCard.productData)
                                        }
                                        onReleased: {
                                            if (dragging)
                                                finishProductDrag(productMouse, mouse.x, mouse.y, productCard.productData)
                                            else {
                                                cancelProductDrag()
                                                if (window.selectedNode() && !window.selectedSlotId) {
                                                    var inspectedProduct = productCard.productData
                                                    sceneBridge.dispatch(JSON.stringify({"name":"clear_selection"}))
                                                    Qt.callLater(function() { window.inspectorProduct = inspectedProduct })
                                                }
                                            }
                                            dragging = false
                                        }
                                        onCanceled: {
                                            dragging = false
                                            cancelProductDrag()
                                        }
                                        onDoubleClicked: if (selectedSlotId && !productCard.inactive) bindProduct(productCard.productData)
                                        Menu {
                                            id: productActions
                                            MenuItem {
                                                text: "Buscar foto no Banco SR"
                                                onTriggered: window.openImageReviewFor(productCard.productData)
                                            }
                                            MenuItem {
                                                text: "Pesquisar no Google Imagens"
                                                onTriggered: sceneBridge.searchProductImage(productLabel(productCard.productData))
                                            }
                                            MenuItem {
                                                text: "Colar imagem copiada"
                                                onTriggered: {
                                                    var p = productCard.productData
                                                    sceneBridge.pasteProductImage(String(p.id || p.product_id || ""), productLabel(p))
                                                }
                                            }
                                            MenuItem {
                                                text: "Adicionar ou substituir imagem"
                                                onTriggered: {
                                                    var p = productCard.productData
                                                    window.pendingImageProductId = String(p.id || p.product_id || "")
                                                    window.pendingImageProductName = productLabel(p)
                                                    productImageDialog.open()
                                                }
                                            }
                                        }
                                    }
                                }
                                Column {
                                    // Lista vazia: diz o que fazer e já leva até lá.
                                    objectName: "emptyProducts"
                                    anchors.centerIn: parent
                                    visible: window.products().length === 0
                                    spacing: 12
                                    Label { width: productList.width - 30; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
                                            text: "Comece pela planilha"; font.pixelSize: 16; font.bold: true; color: window.uiColor("#152033", "auto") }
                                    Label { width: productList.width - 30; wrapMode: Text.WordWrap; horizontalAlignment: Text.AlignHCenter
                                            text: "Os produtos aparecem aqui, já com preço e foto. Depois é só montar."; font.pixelSize: 12; color: window.uiColor("#5B6E96", "auto") }
                                    LifeButton { anchors.horizontalCenter: parent.horizontalCenter; objectName: "emptyImport"; label: "Escolher planilha"; onClicked: sourceImportDialog.open() }
                                    MiniChip { anchors.horizontalCenter: parent.horizontalCenter; label: "Ver o passo a passo"; onClicked: studioHelp.open() }
                                }
                                Label {
                                    anchors.centerIn: parent
                                    visible: productList.count === 0 && window.products().length > 0
                                    text: "Nenhum produto com este filtro."
                                    width: productList.width - 30
                                    wrapMode: Text.WordWrap
                                    horizontalAlignment: Text.AlignHCenter
                                    color: window.uiColor("#94A3B8", "auto")
                                }
                            }
                        }
                        ColumnLayout {
                            Layout.fillHeight: true
                            Layout.fillWidth: true
                            visible: studioSection === 0 && showProductImageReview
                            spacing: 8
                            Label {
                                Layout.fillWidth: true
                                text: "Banco de Imagens SR"
                                color: window.uiColor("#173D72", "auto"); font.bold: true; font.pixelSize: 14
                            }
                            Label {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                color: window.uiColor("#64748B", "auto"); font.pixelSize: 10
                                text: "Aprovadas: " + Number(imageBankInventory.counts.approved || 0)
                                    + "  ·  Pendentes: " + Number(imageBankInventory.counts.pending || 0)
                                    + "  ·  Vinculadas: " + Number(imageBankInventory.counts.manual || 0)
                            }
                            Label {
                                visible: !!imageBankInventory.error
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                color: window.uiColor("#B91C1C", "auto"); font.pixelSize: 10
                                text: String(imageBankInventory.error || "")
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                TextField {
                                    Layout.fillWidth: true
                                    placeholderText: "Buscar imagens ou códigos..."
                                    text: imageBankQuery
                                    onTextChanged: imageBankQuery = text
                                    font.pixelSize: 11
                                }
                                ToolButton {
                                    text: "⟳"
                                    ToolTip.text: "Atualizar banco local"
                                    ToolTip.visible: hovered
                                    onClicked: refreshImageBank()
                                }
                            }
                            ComboBox {
                                Layout.fillWidth: true
                                model: ["Todos", "Aprovadas", "Pendentes", "Vinculadas"]
                                onActivated: imageBankStatus = currentText
                            }
                            Label {
                                Layout.fillWidth: true
                                text: "Escolha um produto da planilha para revisar as fotos:"
                                font.pixelSize: 10; color: window.uiColor("#64748B", "auto")
                            }
                            ComboBox {
                                id: imageBankTargetCombo
                                Layout.fillWidth: true
                                model: [{"label":"Selecione um produto...", "id":"", "name":""}]
                                    .concat(products().map(function(p) {
                                        return {"label":productLabel(p),
                                                "id":String(p.id || p.product_id || ""),
                                                "name":String(p.name || p.display_name || p.original_name || "")}
                                    }))
                                textRole: "label"; valueRole: "id"
                                onActivated: {
                                    var data = model[currentIndex] || {}
                                    imageBankTargetProductId = String(data.id || "")
                                    imageBankTargetProductName = String(data.name || data.label || "")
                                    refreshImageSuggestions()
                                }
                            }
                            Label {
                                Layout.fillWidth: true
                                wrapMode: Text.WordWrap
                                color: window.uiColor("#64748B", "auto"); font.pixelSize: 10
                                text: "Somente fotos do produto selecionado são sugeridas. As pendentes exigem sua confirmação após conferir a embalagem."
                            }
                            Button {
                                Layout.fillWidth: true
                                text: "Revisar lote (" + bankReviewQueue.length + ")"
                                enabled: bankReviewQueue.length > 0
                                onClicked: bankBatchConfirm.open()
                            }
                            CheckBox {
                                Layout.fillWidth: true
                                enabled: !!imageBankTargetProductId
                                text: "Procurar também entre outras fotos do banco"
                                checked: imageBankShowAll
                                onToggled: imageBankShowAll = checked
                            }
                            ListView {
                                id: imageBankList
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true
                                spacing: 7
                                model: filteredBankImages()
                                ScrollBar.vertical: SlimBar {}
                                delegate: Rectangle {
                                    required property var modelData
                                    width: imageBankList.width - 4
                                    height: 158
                                    radius: 8
                                    color: window.uiColor("#FFFFFF", "auto")
                                    border.color: window.uiColor("#D9E4F2", "border")
                                    RowLayout {
                                        anchors.fill: parent
                                        anchors.margins: 7
                                        spacing: 7
                                        Rectangle {
                                            Layout.preferredWidth: 73
                                            Layout.preferredHeight: 135
                                            radius: 5; color: window.uiColor("#F8FAFC", "auto")
                                            border.color: window.uiColor("#E5EAF1", "border")
                                            Image {
                                                anchors.fill: parent
                                                anchors.margins: 3
                                                source: localSource(modelData.image_path)
                                                fillMode: Image.PreserveAspectFit
                                                asynchronous: true
                                            }
                                        }
                                        ColumnLayout {
                                            Layout.fillWidth: true
                                            spacing: 3
                                            Label {
                                                Layout.fillWidth: true
                                                text: String(modelData.name || "Imagem")
                                                font.pixelSize: 11; font.bold: true
                                                elide: Text.ElideRight
                                                color: window.uiColor("#17213E", "auto")
                                            }
                                            Label {
                                                text: modelData.status === "pending" ? "PENDENTE · Confirmar embalagem" :
                                                      modelData.status === "approved" ? "APROVADA" : "VINCULADA"
                                                color: modelData.status === "pending" ? window.uiColor("#9A6700", "auto") : window.uiColor("#12805C", "auto")
                                                font.pixelSize: 9
                                            }
                                            Label {
                                                text: String(modelData.source || "")
                                                color: window.uiColor("#64748B", "auto"); font.pixelSize: 9
                                            }
                                            Label {
                                                visible: !!modelData.reason
                                                text: String(modelData.reason || "")
                                                color: window.uiColor("#284F8F", "auto"); font.pixelSize: 9
                                            }
                                            Button {
                                                text: "Conferir e vincular"
                                                Layout.fillWidth: true
                                                font.pixelSize: 10
                                                enabled: !!imageBankTargetProductId
                                                onClicked: {
                                                    bankSelectedImage = modelData
                                                    bankReviewConfirm.open()
                                                }
                                            }
                                            Button {
                                                text: "Adicionar ao lote"
                                                Layout.fillWidth: true
                                                font.pixelSize: 10
                                                enabled: !!imageBankTargetProductId
                                                onClicked: {
                                                    var next = bankReviewQueue.filter(function(item) {
                                                        return item.product_id !== imageBankTargetProductId
                                                    })
                                                    next.push({"product_id":imageBankTargetProductId,
                                                               "name":imageBankTargetProductName,
                                                               "image_path":modelData.image_path})
                                                    bankReviewQueue = next
                                                }
                                            }
                                        }
                                    }
                                }
                                Label {
                                    anchors.centerIn: parent
                                    visible: imageBankList.count === 0
                                    width: imageBankList.width - 20
                                    horizontalAlignment: Text.AlignHCenter
                                    wrapMode: Text.WordWrap
                                    font.pixelSize: 11; color: window.uiColor("#64748B", "auto")
                                    text: !imageBankTargetProductId ?
                                          "Selecione um produto da planilha acima." :
                                          !imageBankShowAll ?
                                          "Nenhuma correspondência sugerida. Marque 'Procurar também entre outras fotos' para examinar o acervo e conferir manualmente a embalagem." :
                                          "Nenhuma foto disponível neste filtro. Use Baixar acervo histórico ou importe seu ZIP."
                                }
                            }
                            Button {
                                Layout.fillWidth: true
                                text: bankDownloadStarted ? "Recuperando acervo..." : "Baixar acervo histórico verificado (36 MB)"
                                enabled: !bankDownloadStarted
                                onClicked: {
                                    bankDownloadStarted = true
                                    sceneBridge.downloadHistoricalReviewBank()
                                }
                            }
                            Button {
                                Layout.fillWidth: true
                                text: "Importar ZIP histórico já baixado"
                                onClicked: historicalReviewZipDialog.open()
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Button {
                                    Layout.fillWidth: true
                                    text: "Abrir pasta do Banco SR"
                                    onClicked: sceneBridge.openImageBankFolder()
                                }
                                Button {
                                    text: "Atualizar"
                                    onClicked: refreshImageBank()
                                }
                            }
                        }
                        ColumnLayout {
                            Layout.fillHeight: true
                            Layout.fillWidth: true
                            visible: studioSection === 7
                            spacing: 7
                                                    ColumnLayout {
                            spacing: 6
                            RowLayout {
                                Layout.fillWidth: true
                                Label { text: "Camadas"; font.bold: true; color: window.uiColor("#334155", "auto") }
                                Item { Layout.fillWidth: true }
                                Label { text: nodes().length; color: window.uiColor("#64748B", "auto") }
                            }
                            ListView {
                                id: layerList
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true
                                model: nodes().sort(function(a, b) { return b.z_index - a.z_index })
                                ScrollBar.vertical: SlimBar {}
                                delegate: ItemDelegate {
                                    required property var modelData
                                    width: layerList.width
                                    highlighted: isSelected(modelData)
                                    text: (modelData.visible === false ? "◌  " : "◉  ") + (modelData.locked ? "🔒  " : "") + (modelData.kind === "group" ? "▣  " : "") + (modelData.name || modelData.kind)
                                    onClicked: sceneBridge.selectNodeAdvanced(modelData.id, false, (Qt.application.keyboardModifiers & Qt.ControlModifier) !== 0)
                                }
                            }
                        }

                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            visible: studioSection === 2
                            spacing: 8
                            LifeButton {
                                objectName: "copyStyleButton"
                                Layout.fillWidth: true
                                label: "Copiar estilo de uma foto"
                                tone: "#0F766E"; toneEnd: "#0EA5A4"
                                hint: "Tire as cores e os lugares de qualquer encarte e use com os seus produtos"
                                onClicked: window.copyStyle(false)
                            }
                            CheckBox {
                                id: keepArtChoice
                                objectName: "keepArtChoice"
                                visible: window.layoutOptions.count > 0
                                text: "Manter fundo, logo e produtos"
                                checked: window.keepPageArt
                                onToggled: window.keepPageArt = checked
                            }
                            Label {
                                visible: window.swapMode
                                text: "Página com " + window.layoutOptions.count + (window.layoutOptions.count === 1 ? " produto" : " produtos")
                                      + ". Clique em um layout para mudar só a posição. Ctrl+Z volta."
                                color: window.uiColor("#64748B", "auto"); font.pixelSize: 11
                                wrapMode: Text.WordWrap; Layout.fillWidth: true
                            }
                            Rectangle {
                                // A pessoa escolhe o destaque; o maior desconto é só a sugestão.
                                objectName: "pageLeadBox"
                                readonly property var lead: window.layoutOptions.lead || ({"products": [], "suggestion": null})
                                id: leadBox
                                visible: window.swapMode && lead.products.length > 1
                                Layout.fillWidth: true
                                implicitHeight: leadColumn.implicitHeight + 18
                                radius: 10
                                color: window.uiColor("#FFF8E6", "auto")
                                border.color: window.uiColor("#F2D38A", "border")
                                ColumnLayout {
                                    id: leadColumn
                                    anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                                    anchors.margins: 9
                                    spacing: 6
                                    Label { text: "Destaque da página"; font.bold: true; font.pixelSize: 12; color: window.uiColor("#152033", "auto") }
                                    ComboBox {
                                        id: leadChoice
                                        objectName: "leadChoice"
                                        Layout.fillWidth: true
                                        model: leadBox.lead.products.map(function(p) { return p.name + (p.off >= 5 ? "  (" + p.off + "% off)" : "") })
                                        currentIndex: leadBox.lead.products.findIndex(function(p) { return p.lead })
                                        displayText: currentIndex >= 0 ? currentText : "Escolha o produto"
                                        onActivated: function(index) { window.setPageLead(leadBox.lead.products[index].slot_id) }
                                    }
                                    Label {
                                        visible: !!leadBox.lead.suggestion
                                        Layout.fillWidth: true
                                        wrapMode: Text.WordWrap; font.pixelSize: 11
                                        color: window.uiColor("#7A5A10", "auto")
                                        text: visible ? "Maior desconto: " + leadBox.lead.suggestion.name + ", " + leadBox.lead.suggestion.off + "% abaixo da venda." : ""
                                    }
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Button {
                                            objectName: "useLeadSuggestion"
                                            visible: !!leadBox.lead.suggestion
                                            text: "Usar este"
                                            onClicked: window.setPageLead(leadBox.lead.suggestion.slot_id)
                                        }
                                        Button {
                                            visible: (scene.pages || []).length > 1
                                            text: "Sugerir em todas"
                                            ToolTip.visible: hovered; ToolTip.text: "Não mexe nas páginas em que você já escolheu"
                                            onClicked: { window.run({"name": "suggest_page_leads"}); window.refreshLayoutOptions() }
                                        }
                                    }
                                }
                            }
                            GridView {
                                id: swapGrid
                                objectName: "swapGrid"
                                visible: window.swapMode
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true
                                cellWidth: Math.floor((width - 18) / 2)
                                cellHeight: Math.round(cellWidth * 1.25) + 34
                                model: window.swapMode ? window.layoutOptions.layouts : []
                                ScrollBar.vertical: SlimBar {}
                                delegate: Item {
                                    id: swapCard
                                    required property var modelData
                                    readonly property bool current: modelData.id === window.layoutOptions.current
                                    width: swapGrid.cellWidth
                                    height: swapGrid.cellHeight
                                    Rectangle {
                                        anchors.fill: parent
                                        anchors.margins: 4
                                        radius: 9
                                        color: swapMouse.containsMouse ? window.uiColor("#EFF3FF", "auto") : window.uiColor("#FFFFFF", "auto")
                                        border.width: swapCard.current ? 2 : 1
                                        border.color: swapMouse.containsMouse || swapCard.current ? "#365CFF" : window.uiColor("#CFD9EA", "border")
                                        Item {
                                            id: swapSheet
                                            readonly property real ratio: Math.min((parent.width - 10) / 1080, (parent.height - 38) / 1350)
                                            width: 1080 * ratio; height: 1350 * ratio
                                            anchors.horizontalCenter: parent.horizontalCenter
                                            y: 5
                                            clip: true
                                            Item {
                                                width: 1080; height: 1350
                                                scale: swapSheet.ratio
                                                transformOrigin: Item.TopLeft
                                                Rectangle { anchors.fill: parent; color: page ? (page.background || "#FFFFFF") : "#FFFFFF" }
                                                Repeater {
                                                    model: window.layoutArt
                                                    delegate: Item {
                                                        required property var modelData
                                                        x: modelData.x; y: modelData.y; width: modelData.w; height: modelData.h
                                                        Rectangle { anchors.fill: parent; visible: modelData.k === "rect"; color: modelData.c; radius: modelData.r }
                                                        Image {
                                                            anchors.fill: parent
                                                            visible: modelData.s !== ""
                                                            source: modelData.s
                                                            asynchronous: true
                                                            fillMode: modelData.m
                                                            sourceSize.width: Math.max(1, Math.round(modelData.w * 0.2))
                                                            sourceSize.height: Math.max(1, Math.round(modelData.h * 0.2))
                                                        }
                                                    }
                                                }
                                                Repeater {
                                                    model: swapCard.modelData.cells
                                                    delegate: Item {
                                                        required property var modelData
                                                        x: modelData.x; y: modelData.y; width: modelData.w; height: modelData.h
                                                        Rectangle {
                                                            visible: modelData.k !== "strip"
                                                            width: parent.width * (modelData.k === "card" ? .75 : .96)
                                                            height: parent.height * .97
                                                            radius: 30
                                                            color: modelData.k === "card" ? "#FFFFFF" : "#B3FFFFFF"
                                                            border.width: modelData.k === "card" ? 14 : 8
                                                            border.color: window.layoutOptions.color
                                                        }
                                                        Rectangle {
                                                            visible: modelData.k !== "strip"
                                                            anchors.right: parent.right; anchors.bottom: parent.bottom
                                                            width: modelData.k === "card" ? parent.width * .54 : Math.min(320, parent.width * .55)
                                                            height: width * .6
                                                            radius: 34
                                                            color: window.layoutOptions.color
                                                        }
                                                        Rectangle {
                                                            visible: modelData.k === "strip"
                                                            x: 10; width: parent.width - 20; height: parent.height - 76
                                                            radius: 20
                                                            color: "#D9FFFFFF"
                                                            border.width: 6; border.color: window.layoutOptions.color
                                                        }
                                                        Rectangle {
                                                            visible: modelData.k === "strip"
                                                            y: parent.height - 66; width: parent.width; height: 66
                                                            color: window.layoutOptions.color
                                                        }
                                                    }
                                                }
                                            }
                                        }
                                        Label {
                                            x: 5; width: parent.width - 10
                                            anchors.bottom: parent.bottom; anchors.bottomMargin: 5
                                            text: swapCard.modelData.label
                                            wrapMode: Text.WordWrap; maximumLineCount: 2; elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                                            font.pixelSize: 10; font.bold: true; color: window.uiColor("#284F8F", "auto")
                                        }
                                        MouseArea {
                                            id: swapMouse
                                            anchors.fill: parent
                                            hoverEnabled: true
                                            cursorShape: Qt.PointingHandCursor
                                            onClicked: window.swapPageLayout(swapCard.modelData.id)
                                        }
                                    }
                                }
                            }
                            Label {
                                visible: !window.swapMode
                                text: "Clique para montar a página com o layout. Os produtos que já estão nela são mantidos, mas o fundo muda."
                                color: window.uiColor("#64748B", "auto"); font.pixelSize: 11
                                wrapMode: Text.WordWrap; Layout.fillWidth: true
                            }
                            ComboBox {
                                id: layoutGroupChoice
                                visible: !window.swapMode
                                Layout.fillWidth: true
                                model: ["Todos os encartes"].concat(window.libraryGroups(window.libraryCatalog.layouts))
                            }
                            ComboBox {
                                id: layoutCountChoice
                                visible: !window.swapMode
                                Layout.fillWidth: true
                                model: ["Qualquer quantidade", "1 produto", "2 a 4 produtos", "5 a 7 produtos", "8 a 10 produtos", "11 ou mais"]
                            }
                            CheckBox {
                                id: layoutFillChoice
                                visible: !window.swapMode
                                checked: true
                                text: "Completar com a planilha"
                                ToolTip.visible: hovered
                                ToolTip.text: "As vagas que sobrarem recebem os próximos produtos que ainda não estão em nenhuma página."
                            }
                            GridView {
                                id: layoutLibraryGrid
                                objectName: "layoutLibraryGrid"
                                visible: !window.swapMode
                                Layout.fillWidth: true
                                Layout.fillHeight: true
                                clip: true
                                cellWidth: Math.floor((width - 18) / 2)
                                cellHeight: Math.round(cellWidth * 1.25) + 34
                                model: window.filteredLayouts(layoutGroupChoice.currentIndex > 0 ? layoutGroupChoice.currentText : "",
                                                              layoutCountChoice.currentIndex)
                                ScrollBar.vertical: SlimBar {}
                                delegate: Item {
                                    required property var modelData
                                    width: layoutLibraryGrid.cellWidth
                                    height: layoutLibraryGrid.cellHeight
                                    Rectangle {
                                        anchors.fill: parent
                                        anchors.margins: 4
                                        radius: 9
                                        color: layoutCardMouse.containsMouse ? window.uiColor("#EFF3FF", "auto") : window.uiColor("#FFFFFF", "auto")
                                        border.color: layoutCardMouse.containsMouse ? "#365CFF" : window.uiColor("#CFD9EA", "border")
                                        Image {
                                            x: 5; y: 5
                                            width: parent.width - 10; height: parent.height - 38
                                            source: modelData.preview_url || ""
                                            fillMode: Image.PreserveAspectFit
                                            asynchronous: true
                                            smooth: true
                                        }
                                        Label {
                                            x: 5; width: parent.width - 10
                                            anchors.bottom: parent.bottom; anchors.bottomMargin: 17
                                            text: modelData.group
                                            elide: Text.ElideRight; horizontalAlignment: Text.AlignHCenter
                                            font.pixelSize: 10; font.bold: true; color: window.uiColor("#284F8F", "auto")
                                        }
                                        Label {
                                            x: 5; width: parent.width - 10
                                            anchors.bottom: parent.bottom; anchors.bottomMargin: 4
                                            text: modelData.count + (modelData.count === 1 ? " produto" : " produtos")
                                            horizontalAlignment: Text.AlignHCenter
                                            font.pixelSize: 9; color: window.uiColor("#64748B", "auto")
                                        }
                                        MouseArea {
                                            id: layoutCardMouse
                                            anchors.fill: parent
                                            hoverEnabled: true
                                            cursorShape: Qt.PointingHandCursor
                                            onClicked: window.applyLibraryLayout(modelData.id, layoutFillChoice.checked)
                                        }
                                    }
                                }
                            }
                        }
                        ScrollView {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            visible: studioSection === 8
                            clip: true
                            ColumnLayout {
                                width: Math.max(235, parent ? parent.width - 14 : 235)
                                spacing: 7
                                Label { text: "Arquivo"; font.bold: true; color: window.uiColor("#263D71", "auto") }
                                Button {
                                    text: "Importar PPTX / Planilha"
                                    Layout.fillWidth: true
                                    onClicked: sourceImportDialog.open()
                                    ToolTip.visible: hovered
                                    ToolTip.text: "XLSX/XLSM adiciona produtos sem apagar o encarte; PPTX troca o layout."
                                }
                                Button { text: "Salvar"; Layout.fillWidth: true; onClicked: saveProjectDialog.open(); ToolTip.visible: hovered; ToolTip.text: "Guarda o encarte para continuar depois (Ctrl+S)" }
                                Button { text: "Recuperar"; Layout.fillWidth: true; onClicked: sceneBridge.recoverLatest(); ToolTip.visible: hovered; ToolTip.text: "Volta o último salvamento automático" }
                                Label { Layout.topMargin: 8; text: "Página aberta"; font.bold: true; color: window.uiColor("#263D71", "auto") }
                                Button { text: "Duplicar página"; Layout.fillWidth: true; onClicked: sceneBridge.dispatch('{"name":"duplicate_page"}') }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Button { text: "← Mover"; Layout.fillWidth: true; onClicked: window.moveActivePage(-1); ToolTip.visible: hovered; ToolTip.text: "Mover página para esquerda" }
                                    Button { text: "Mover →"; Layout.fillWidth: true; onClicked: window.moveActivePage(1); ToolTip.visible: hovered; ToolTip.text: "Mover página para direita" }
                                }
                                Button { objectName: "projectDeletePage"; text: "Excluir esta página"; Layout.fillWidth: true; enabled: !window.flyerEmpty; onClicked: window.removePage(String(scene.active_page_id || "")) }
                                Button { objectName: "projectDeleteAll"; text: "Excluir todas as páginas"; Layout.fillWidth: true; enabled: !window.flyerEmpty; onClicked: deleteAllDialog.open() }
                                Label { Layout.topMargin: 8; text: "Photoshop"; font.bold: true; color: window.uiColor("#263D71", "auto") }
                                Button { text: "Abrir PSD (Photoshop)"; Layout.fillWidth: true; onClicked: psdDialog.open(); ToolTip.visible: hovered; ToolTip.text: "Entra em uma página nova, com as camadas separadas" }
                                Button { text: "Salvar página em PSD"; Layout.fillWidth: true; onClicked: psdSaveDialog.open(); ToolTip.visible: hovered; ToolTip.text: "Para abrir no Photoshop, com cada item em uma camada" }
                                ColumnLayout {
                                    visible: window.advancedTools
                                    Layout.fillWidth: true
                                    spacing: 7
                                    Label { Layout.topMargin: 8; text: "Avançado"; font.bold: true; color: window.uiColor("#263D71", "auto") }
                                    Button { text: "+ Slot Único"; Layout.fillWidth: true; onClicked: createBlueSlot() }
                                    Button { text: "Ajustar Smart Slots"; Layout.fillWidth: true; checkable: true; checked: smartSlotEditMode; onClicked: { smartSlotEditMode = checked; smartSlotInspectionMode = checked } }
                                    Button { text: "Copiar"; Layout.fillWidth: true; onClicked: sceneBridge.dispatch('{"name":"copy"}') }
                                    Button { text: "Colar"; Layout.fillWidth: true; onClicked: sceneBridge.dispatch('{"name":"paste"}') }
                                    Button { text: "PDF"; Layout.fillWidth: true; onClicked: window.startExport("pdf") }
                                    Button { text: "PNG"; Layout.fillWidth: true; onClicked: { window.exportFormat = "png"; window.startExport("png") } }
                                }
                            }
                        }
                        ColumnLayout {
                            Layout.fillHeight: true
                            Layout.fillWidth: true
                            visible: studioSection === 1
                            spacing: 8
                            Label {
                                text: "Arraste para a página ou clique para inserir. Depois arraste um produto para dentro do slot."
                                color: window.uiColor("#64748B", "auto"); font.pixelSize: 11
                                wrapMode: Text.WordWrap; Layout.fillWidth: true
                            }
                            ComboBox {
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
                            Button {
                                Layout.fillWidth: true
                                checkable: true
                                checked: smartSlotEditMode
                                text: smartSlotEditMode ? "Concluir: voltar a mexer nas fotos" : "Mover e redimensionar slots"
                                onClicked: { smartSlotEditMode = checked; smartSlotInspectionMode = checked }
                            }
                            // Só aparece com um slot selecionado.
                            ComboBox {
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
                        ColumnLayout {
                            Layout.fillHeight: true; Layout.fillWidth: true
                            visible: studioSection === 4 || studioSection === 5; spacing: 11
                            GridLayout {
                                objectName: "readyTexts"
                                Layout.fillWidth: true
                                columns: 2; rowSpacing: 7; columnSpacing: 7
                                Repeater {
                                    model: window.readyTexts
                                    delegate: Rectangle {
                                        id: ready
                                        required property var modelData
                                        objectName: "readyText_" + modelData.id
                                        Layout.fillWidth: true; Layout.preferredWidth: 10
                                        implicitHeight: 50; radius: 9
                                        color: modelData.ground
                                        border.color: readyMouse.containsMouse ? "#2C4BFA" : window.uiColor("#CFD9EA", "border")
                                        border.width: readyMouse.containsMouse ? 2 : 1
                                        Text {
                                            anchors.fill: parent; anchors.margins: 7
                                            text: ready.modelData.text; color: ready.modelData.color
                                            font.family: "SR Anton"; font.pixelSize: 19; fontSizeMode: Text.Fit; minimumPixelSize: 8
                                            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
                                        }
                                        MouseArea { id: readyMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: window.addReadyText(ready.modelData.id) }
                                        ToolTip.visible: readyMouse.containsMouse; ToolTip.delay: 500
                                        ToolTip.text: ready.modelData.label
                                    }
                                }
                            }
                            Label {
                                Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 11
                                color: window.uiColor("#64748B", "auto")
                                text: "Clique para pôr na página. Duplo clique no texto troca a frase; Efeitos muda sombra, contorno e volume 3D."
                            }
                            RowLayout {
                                Layout.fillWidth: true
                                Label { Layout.fillWidth: true; text: "Formas"; font.bold: true; font.pixelSize: 13; color: window.uiColor("#152033", "auto") }
                                Button { objectName: "penButton"; highlighted: true; text: "Caneta"; onClicked: pen.start()
                                         ToolTip.visible: hovered; ToolTip.text: "Desenhe a sua própria forma, ponto a ponto (P)" }
                            }
                            GridView {
                                id: shapeGrid
                                objectName: "shapeGrid"
                                Layout.fillWidth: true; Layout.fillHeight: true
                                clip: true
                                cellWidth: Math.floor(width / 3); cellHeight: 92
                                model: window.shapeLibrary
                                ScrollBar.vertical: SlimBar {}
                                delegate: Item {
                                    id: shapeCell
                                    required property var modelData
                                    objectName: "shape_" + modelData.id
                                    width: shapeGrid.cellWidth; height: shapeGrid.cellHeight
                                    Rectangle {
                                        anchors.fill: parent; anchors.margins: 3
                                        radius: 9
                                        color: shapeMouse.containsMouse ? window.uiColor("#E8EEFF", "auto") : window.uiColor("#F8FAFC", "auto")
                                        border.color: window.uiColor("#DDE5F0", "border")
                                        Canvas {
                                            anchors.horizontalCenter: parent.horizontalCenter
                                            y: 8 + (48 - height) / 2
                                            width: 48 * Math.min(1, shapeCell.modelData.ratio); height: 48 / Math.max(1, shapeCell.modelData.ratio)
                                            onPaint: {
                                                var ctx = getContext("2d")
                                                ctx.reset()
                                                window.paintCommands(ctx, shapeCell.modelData.commands, width / 100, height / 100)
                                                ctx.fillStyle = "#2C4BFA"
                                                ctx.fill()
                                            }
                                        }
                                        Label { anchors.bottom: parent.bottom; anchors.bottomMargin: 6; width: parent.width; horizontalAlignment: Text.AlignHCenter
                                                text: shapeCell.modelData.label; elide: Text.ElideRight; font.pixelSize: 10; color: window.uiColor("#425072", "auto") }
                                        MouseArea { id: shapeMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: window.addShape(shapeCell.modelData.id) }
                                    }
                                }
                            }
                        }
                        ScrollView {
                            Layout.fillHeight: true; Layout.fillWidth: true
                            id: groundScroll
                            visible: studioSection === 6; clip: true
                            contentWidth: availableWidth
                            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
                            ScrollBar.vertical: SlimBar { parent: groundScroll; anchors.right: parent.right; height: groundScroll.height }
                            ColumnLayout {
                                width: Math.max(235, groundScroll.availableWidth - 12); spacing: 12
                                CampaignGallery {
                                    id: campaignGallery
                                    host: window
                                    Layout.fillWidth: true
                                    Connections { target: window; function onStudioSectionChanged() { if (studioSection === 6) campaignGallery.load() } }
                                }
                                Rectangle { Layout.fillWidth: true; height: 1; color: window.uiColor("#E5EAF4", "auto") }
                                ColumnLayout {
                                    // Acervo antigo por campanha: só no modo avançado.
                                    visible: window.advancedTools
                                    Layout.fillWidth: true
                                    spacing: 12
                                    Label { text: "Campanha"; color: window.uiColor("#284F8F", "auto"); font.bold: true }
                                    ComboBox {
                                        id: campaignCampaignChoice
                                        Layout.fillWidth: true
                                        model: ["Terça Verde", "Quarta Café com Pão", "Quinta Filé", "Churrasco / Açougue"]
                                    }
                                    Label {
                                        Layout.fillWidth: true; wrapMode: Text.WordWrap
                                        color: window.uiColor("#64748B", "auto")
                                        text: "Escolha uma miniatura. O fundo ocupa toda a página e o selo correspondente é colocado automaticamente. Sem importar arquivos."
                                    }
                                    Label { text: "Fundos Promocionais"; color: window.uiColor("#284F8F", "auto"); font.bold: true }
                                    GridLayout {
                                        Layout.fillWidth: true
                                        columns: 2
                                        rowSpacing: 8; columnSpacing: 7
                                        Repeater {
                                            model: window.campaignArtworkList("background")
                                            delegate: Rectangle {
                                                required property var modelData
                                                required property int index
                                                Layout.preferredWidth: 109
                                                Layout.preferredHeight: 158
                                                color: window.uiColor("#F8FAFC", "auto")
                                                radius: 7; border.width: 1
                                                border.color: page && page.metadata && page.metadata.campaign_background_asset === modelData.id
                                                    ? window.uiColor("#1673C5", "auto") : window.uiColor("#DDE5F0", "auto")
                                                Image {
                                                    anchors.left: parent.left; anchors.right: parent.right
                                                    anchors.top: parent.top; anchors.margins: 5
                                                    height: 125; asynchronous: true
                                                    source: modelData.preview_url || ""
                                                    fillMode: Image.PreserveAspectFit
                                                    sourceSize.width: 148
                                                }
                                                Label {
                                                    anchors.bottom: parent.bottom
                                                    anchors.left: parent.left; anchors.right: parent.right
                                                    height: 20; horizontalAlignment: Text.AlignHCenter
                                                    font.pixelSize: 10; elide: Text.ElideRight
                                                    text: modelData.name || "Fundo"
                                                }
                                                MouseArea {
                                                    anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                                    onClicked: window.applyInstalledCampaignArt("background", index)
                                                }
                                            }
                                        }
                                    }
                                    Label { text: "Logos e Selos Promocionais"; color: window.uiColor("#284F8F", "auto"); font.bold: true }
                                    Label {
                                        Layout.fillWidth: true; wrapMode: Text.WordWrap
                                        color: window.uiColor("#64748B", "auto")
                                        text: "O logo padrão acompanha o fundo; toque em outra miniatura para trocar somente o logo."
                                    }
                                    GridLayout {
                                        Layout.fillWidth: true
                                        columns: 2
                                        rowSpacing: 8; columnSpacing: 7
                                        Repeater {
                                            model: window.campaignArtworkList("seal")
                                            delegate: Rectangle {
                                                required property var modelData
                                                required property int index
                                                Layout.preferredWidth: 109
                                                Layout.preferredHeight: 112
                                                color: window.uiColor("#F8FAFC", "auto"); radius: 7; border.width: 1
                                                border.color: page && page.metadata && page.metadata.campaign_seal_asset === modelData.id
                                                    ? window.uiColor("#1673C5", "auto") : window.uiColor("#DDE5F0", "auto")
                                                Image {
                                                    anchors.left: parent.left; anchors.right: parent.right
                                                    anchors.top: parent.top; anchors.margins: 4
                                                    height: 85; asynchronous: true
                                                    source: modelData.preview_url || ""
                                                    fillMode: Image.PreserveAspectFit
                                                    sourceSize.width: 148
                                                }
                                                Label {
                                                    anchors.bottom: parent.bottom
                                                    anchors.left: parent.left; anchors.right: parent.right
                                                    height: 20; horizontalAlignment: Text.AlignHCenter
                                                    font.pixelSize: 10; elide: Text.ElideRight
                                                    text: modelData.name || "Selo"
                                                }
                                                MouseArea {
                                                    anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                                    onClicked: window.applyInstalledCampaignArt("seal", index)
                                                }
                                            }
                                        }
                                    }
                                }
                                Label { text: "Logos, personagens e enfeites"; color: window.uiColor("#284F8F", "auto"); font.bold: true }
                                ComboBox {
                                    id: flyerGalleryKind
                                    Layout.fillWidth: true
                                    model: ["Fundos", "Logos de promoção", "Personagens e enfeites"]
                                    currentIndex: 2
                                }
                                Label {
                                    Layout.fillWidth: true; wrapMode: Text.WordWrap
                                    color: window.uiColor("#64748B", "auto")
                                    text: "Fundo troca o fundo da página. Logo e personagem entram soltos: arraste e redimensione."
                                }
                                GridLayout {
                                    Layout.fillWidth: true
                                    columns: 2
                                    rowSpacing: 8; columnSpacing: 7
                                    Repeater {
                                        model: window.flyerGalleryItems(["background", "logo", "figure"][flyerGalleryKind.currentIndex])
                                        delegate: Rectangle {
                                            required property var modelData
                                            Layout.preferredWidth: 109
                                            Layout.preferredHeight: 112
                                            color: window.uiColor("#F8FAFC", "auto"); radius: 7; border.width: 1
                                            border.color: window.uiColor("#DDE5F0", "auto")
                                            Image {
                                                anchors.left: parent.left; anchors.right: parent.right
                                                anchors.top: parent.top; anchors.margins: 4
                                                height: 85; asynchronous: true
                                                source: modelData.preview_url || ""
                                                fillMode: Image.PreserveAspectFit
                                                sourceSize.width: 148
                                            }
                                            Label {
                                                anchors.bottom: parent.bottom
                                                anchors.left: parent.left; anchors.right: parent.right
                                                height: 20; horizontalAlignment: Text.AlignHCenter
                                                font.pixelSize: 10; elide: Text.ElideRight
                                                text: modelData.name || ""
                                            }
                                            MouseArea {
                                                anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                                                onClicked: sceneBridge.dispatch(JSON.stringify({
                                                    "name":"insert_gallery_art", "art_id":modelData.id}))
                                            }
                                        }
                                    }
                                }
                                ColumnLayout {
                                    visible: window.advancedTools
                                    Layout.fillWidth: true
                                    spacing: 12
                                    Rectangle { Layout.fillWidth: true; height: 1; color: window.uiColor("#E5EAF4", "auto") }
                                    Label { text: "Data da Promoção"; color: window.uiColor("#284F8F", "auto"); font.bold: true }
                                    ComboBox {
                                        id: campaignDateMode
                                        Layout.fillWidth: true
                                        model: ["Automática · planilha", "Manual"]
                                    }
                                    Label {
                                        text: "Uma data única e válida na planilha é necessária para preenchimento automático."
                                        Layout.fillWidth: true; wrapMode: Text.WordWrap; color: window.uiColor("#64748B", "auto")
                                    }
                                    TextField {
                                        id: campaignManualDate
                                        Layout.fillWidth: true; placeholderText: "DD/MM/AAAA"
                                        visible: campaignDateMode.currentIndex === 1
                                        inputMask: "99/99/9999"
                                    }
                                    Button {
                                        Layout.fillWidth: true; text: "Aplicar data"
                                        onClicked: sceneBridge.dispatch(JSON.stringify({
                                            "name":"set_campaign_date",
                                            "mode":campaignDateMode.currentIndex === 0 ? "auto" : "manual",
                                            "value":campaignDateMode.currentIndex === 0 ? null : campaignManualDate.text
                                        }))
                                    }
                                    Label {
                                        text: "Exibida: " + String((page && page.metadata && page.metadata.campaign_date_display) || "não definida")
                                        Layout.fillWidth: true; wrapMode: Text.WordWrap; color: window.uiColor("#425072", "auto")
                                    }
                                    CheckBox { text: "Mostrar grade"; checked: showGrid; onToggled: showGrid = checked }
                                    CheckBox { text: "Mostrar réguas"; checked: showRulers; onToggled: showRulers = checked }
                                }
                            }
                        }
                    }
                }
            }

            Rectangle {
                id: workspace
                opacity: studioSection === 9 ? 0 : 1  // escondido atrás da aba TV: não gasta vídeo a cada quadro da prévia
                SplitView.fillWidth: true
                SplitView.fillHeight: true
                gradient: Gradient {
                    GradientStop { position: 0; color: window.uiColor("#EAF0FF", "auto") }
                    GradientStop { position: 1; color: window.uiColor("#F6F3FF", "auto") }
                }

                Rectangle {
                    height: 49
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    color: window.uiColor("white", "auto")
                    radius: 8
                    border.color: window.uiColor("#E8EBF4", "border")
                    z: 20000
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10
                        anchors.rightMargin: 10
                        spacing: 3
                        IconTool { glyph: "cursor"; highlighted: !smartSlotEditMode; ToolTip.text: "Seleção"; ToolTip.visible: hovered; onClicked: smartSlotEditMode = false }
                        IconTool { visible: window.advancedTools || smartSlotEditMode; glyph: "ajustar"; highlighted: smartSlotEditMode; ToolTip.text: "Ajustar Smart Slot"; ToolTip.visible: hovered; onClicked: { smartSlotEditMode = !smartSlotEditMode; smartSlotInspectionMode = smartSlotEditMode } }

                        IconTool {
                            glyph: "opcoes"
                            visible: window.advancedTools
                            ToolTip.text: "Opções do Smart Slot"; ToolTip.visible: hovered
                            onClicked: studioSlotMenu.popup()
                            Menu {
                                id: studioSlotMenu
                                MenuItem { text: "Remover Fundo"; onTriggered: removeCurrentBackground() }
                                MenuItem { text: "Restaurar Auto"; enabled: selectedSlotId !== ""; onTriggered: sceneBridge.dispatch(JSON.stringify({"name":"restore_smart_slot_auto","slot_id":selectedSlotId})) }
                                MenuItem { text: "Duplicar Smart Slot  ·  Ctrl+D"; enabled: selectedSlotId !== ""; onTriggered: duplicateSelectedSmartSlot() }
                                MenuItem { text: "Excluir Slot"; enabled: selectedSlotId !== ""; onTriggered: sceneBridge.dispatch(JSON.stringify({"name":"delete_smart_slot","slot_id":selectedSlotId})) }
                                MenuItem { text: "Não-produto"; enabled: selectedSlotId !== ""; onTriggered: sceneBridge.dispatch(JSON.stringify({"name":"mark_smart_slot_non_product","slot_id":selectedSlotId})) }
                                MenuItem { text: "Fundo automático"; checkable: true; checked: autoRemoveProductBackground; onTriggered: autoRemoveProductBackground = checked }
                            }
                        }
                        StripSize { host: window }
                        IconTool { glyph: "texto"; ToolTip.text: "Texto"; ToolTip.visible: hovered; onClicked: window.addTextHere() }
                        IconTool { glyph: "fundos"; ToolTip.text: "Adicionar imagem do computador"; ToolTip.visible: hovered; onClicked: freeImageDialog.open() }
                        ToolSeparator {}
                        IconTool { glyph: "desfazer"; ToolTip.text: "Desfazer"; enabled: !!scene.editor && scene.editor.can_undo; onClicked: sceneBridge.undo() }
                        IconTool { glyph: "refazer"; ToolTip.text: "Refazer"; enabled: !!scene.editor && scene.editor.can_redo; onClicked: sceneBridge.redo() }
                        Item { Layout.fillWidth: true }
                        LifeButton {
                            objectName: "talkButton"
                            icon: "varinha"; tone: "#DB2777"; toneEnd: "#9333EA"
                            label: workspace.width > 980 ? "Pedir" : ""
                            hint: "Escreva ou fale o que quer mudar no encarte (Ctrl+K)"
                            enabled: window.hasPlacedProducts()
                            onClicked: window.openTalk()
                        }
                        Item { Layout.preferredWidth: 5 }
                        LifeButton {
                            objectName: "updatePricesButton"
                            icon: "precos"; tone: "#0F9D63"
                            label: workspace.width > 760 ? "Planilha mudou" : "Planilha"
                            hint: "Mostra o que mudou na planilha nova e atualiza o encarte pronto"
                            enabled: window.hasPlacedProducts()
                            onClicked: priceUpdateFile.open()
                        }
                        Item { Layout.preferredWidth: 5 }
                        LifeButton {
                            objectName: "checkButton"
                            icon: "conferir"; tone: "#2C4BFA"
                            label: "Conferir"
                            hint: "Compara o encarte com a planilha e mostra o que falta"
                            badge: Number(window.flyerCheck.errors || 0) + Number(window.flyerCheck.note_errors || 0)
                            enabled: Number(window.flyerCheck.placed || 0) > 0
                            onClicked: window.showCheck ? window.showCheck = false : window.openCheck()
                        }
                        Item { Layout.preferredWidth: 5 }
                        LifeButton {
                            objectName: "exportButton"
                            icon: "exportar"; tone: "#EA580C"; toneEnd: "#F59E0B"
                            label: "Exportar"
                            enabled: !!page
                            onClicked: window.openExport()
                        }
                        Item { Layout.preferredWidth: 10 }
                        ToolButton {
                            text: window.darkMode ? "☀" : "☾"
                            ToolTip.text: window.darkMode ? "Desativar modo noturno" : "Ativar modo noturno"
                            ToolTip.visible: hovered
                            onClicked: sceneBridge.setUiTheme(window.darkMode ? "light" : "dark")
                        }
                    }
                }

                Flickable {
                    id: viewport
                    anchors.fill: parent
                    anchors.topMargin: 52
                    // Com a conferência aberta, a página continua inteira à vista ao lado dela.
                    anchors.rightMargin: window.showCheck && workspace.width > 720 ? checkPanel.width + 12 : 0
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    objectName: "pageViewport"
                    contentWidth: Math.max(width, (page ? page.width : 1080) * zoom + sheet.leftRoom + 40)
                    contentHeight: Math.max(height, (page ? page.height : 1350) * zoom + sheet.topRoom + 32)
                    onWidthChanged: if (window.autoFitPage) Qt.callLater(window.fitPage)
                    onHeightChanged: if (window.autoFitPage) Qt.callLater(window.fitPage)

                    Item {
                        id: world
                        width: viewport.contentWidth
                        height: viewport.contentHeight

                        Rectangle {
                            id: topRuler
                            visible: showRulers && page
                            x: sheet.x
                            y: sheet.y - 26
                            width: sheet.width
                            height: 24
                            color: "#F8FAFC"
                            border.color: "#C8D3E0"
                            clip: true
                            Repeater {
                                model: page ? Math.ceil(page.width / gridStep) + 1 : 0
                                delegate: Item {
                                    x: index * gridStep * zoom
                                    width: 1
                                    height: topRuler.height
                                    Rectangle { x: 0; y: parent.height - 8; width: 1; height: 8; color: "#64748B" }
                                    Label { x: 3; y: 1; text: Math.round(index * gridStep); color: "#64748B"; font.pixelSize: 8 }
                                }
                            }
                        }

                        Rectangle {
                            id: leftRuler
                            visible: showRulers && page
                            x: sheet.x - 28
                            y: sheet.y
                            width: 26
                            height: sheet.height
                            color: "#F8FAFC"
                            border.color: "#C8D3E0"
                            clip: true
                            Repeater {
                                model: page ? Math.ceil(page.height / gridStep) + 1 : 0
                                delegate: Item {
                                    y: index * gridStep * zoom
                                    width: leftRuler.width
                                    height: 1
                                    Rectangle { x: parent.width - 8; y: 0; width: 8; height: 1; color: "#64748B" }
                                    Label { x: 2; y: 2; text: Math.round(index * gridStep); color: "#64748B"; font.pixelSize: 7; rotation: -90; transformOrigin: Item.TopLeft }
                                }
                            }
                        }

                        Rectangle {
                            id: sheetShadow
                            x: sheet.x + 7
                            y: sheet.y + 8
                            width: sheet.width
                            height: sheet.height
                            color: "#2264748B"
                            radius: 2
                        }

                        Rectangle {
                            id: sheet
                            objectName: "sheet"
                            readonly property real leftRoom: showRulers ? 48 : 20
                            readonly property real topRoom: showRulers ? 40 : 16
                            x: Math.round(showRulers ? Math.max(leftRoom, (world.width - width) / 2) : (world.width - width) / 2)
                            y: Math.round(Math.max(topRoom, (world.height - height + topRoom - 16) / 2))
                            width: (page ? page.width : 1080) * zoom
                            height: (page ? page.height : 1350) * zoom
                            color: page ? page.background : "white"
                            border.color: productDragActive && (dragHoverSlotId || dragOverSheet) ? "#16A34A" : "#BFCBDA"
                            border.width: productDragActive && (dragHoverSlotId || dragOverSheet) ? 2 : 1
                            clip: false

                            Repeater {
                                model: showGrid && page ? Math.floor((page.width - 1) / gridStep) + 1 : 0
                                delegate: Rectangle { x: index * gridStep * zoom; y: 0; width: 1; height: sheet.height; color: "#8894A3B8" }
                            }
                            Repeater {
                                model: showGrid && page ? Math.floor((page.height - 1) / gridStep) + 1 : 0
                                delegate: Rectangle { x: 0; y: index * gridStep * zoom; width: sheet.width; height: 1; color: "#8894A3B8" }
                            }

                            MouseArea {
                                // Área vazia: clique limpa a seleção, arrastar seleciona o que estiver dentro.
                                id: marqueeArea
                                anchors.fill: parent
                                preventStealing: true
                                enabled: !smartSlotEditMode
                                property real startX: 0
                                property real startY: 0
                                property bool active: false
                                onPressed: function(mouse) {
                                    window.finishPhotoScale()
                                    window.finishInlineText(true)
                                    sheet.forceActiveFocus()
                                    startX = mouse.x; startY = mouse.y
                                    active = false
                                }
                                onPositionChanged: function(mouse) {
                                    if (!pressed) return
                                    active = active || Math.hypot(mouse.x - startX, mouse.y - startY) > 4
                                    marquee.x = Math.min(startX, mouse.x); marquee.y = Math.min(startY, mouse.y)
                                    marquee.width = Math.abs(mouse.x - startX); marquee.height = Math.abs(mouse.y - startY)
                                }
                                onReleased: function(mouse) {
                                    var additive = (mouse.modifiers & Qt.ShiftModifier) !== 0
                                    if (active)
                                        window.selectInside(marquee.x / zoom, marquee.y / zoom, (marquee.x + marquee.width) / zoom,
                                                            (marquee.y + marquee.height) / zoom, additive)
                                    else if (anchorNode && !additive)
                                        window.run({"name": "clear_selection"})
                                    active = false
                                }
                                onCanceled: active = false
                            }

                            Repeater {
                                model: window.pieceCount
                                delegate: Item {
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
                                                text: "Remover fundo branco da foto (withoutBG)"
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
                            }

                            PenLayer {
                                id: pen
                                objectName: "penLayer"
                                host: window
                                anchors.fill: parent
                                z: 200000
                            }

                            Repeater {
                                model: slots().filter(function(slot) {
                                    return !slot.metadata || !slot.metadata.multi_parent_id ||
                                           Number(slot.metadata.multi_index || 0) === 0
                                })
                                delegate: Item {
                                    id: slotOverlay
                                    objectName: "smartSlotOverlay-" + String(modelData.id || "")
                                    required property var modelData
                                    property var bounds: slotBounds(modelData)
                                    property var preview_bounds: ({"x": bounds.x, "y": bounds.y, "width": bounds.width, "height": bounds.height})
                                    property var pendingPreviewBounds: ({"x": bounds.x, "y": bounds.y, "width": bounds.width, "height": bounds.height})
                                    property bool previewActive: false
                                    property real lastPreviewAppliedMs: 0
                                    property int previewEventCount: 0
                                    property int previewUpdateCount: 0
                                    property real previewIntervalMs: 16
                                    property var displayBounds: previewActive ? preview_bounds : bounds
                                    property bool isDropTarget: productDragActive && dragHoverSlotId === modelData.id
                                    property bool isSelectedSlot: selectedSlotId === modelData.id
                                    property bool isHoveredSlot: hoveredSlotId === modelData.id
                                    property bool showSlotOverlay: smartSlotEditMode || smartSlotInspectionMode || productDragActive || isSelectedSlot || isHoveredSlot
                                    x: displayBounds.x * zoom
                                    y: displayBounds.y * zoom
                                    width: displayBounds.width * zoom
                                    height: displayBounds.height * zoom
                                    visible: showSlotOverlay && width > 2 && height > 2
                                    z: 100000

                                    function clampPreview(raw) {
                                        var pageW = page ? Number(page.width || 1) : 1
                                        var pageH = page ? Number(page.height || 1) : 1
                                        var widthValue = Math.max(1, Math.min(Number(raw.width || 1), pageW))
                                        var heightValue = Math.max(1, Math.min(Number(raw.height || 1), pageH))
                                        var xValue = Math.max(0, Math.min(Number(raw.x || 0), Math.max(0, pageW - widthValue)))
                                        var yValue = Math.max(0, Math.min(Number(raw.y || 0), Math.max(0, pageH - heightValue)))
                                        return {"x": xValue, "y": yValue, "width": widthValue, "height": heightValue}
                                    }

                                    function snapPreview(raw) {
                                        var value = clampPreview(raw)
                                        if (!smartSlotSnap || !scene.editor || !scene.editor.snap)
                                            return value
                                        var step = Math.max(0, Number(scene.editor.snap.grid_spacing || 0))
                                        if (step <= 0)
                                            return value
                                        var left = Math.round(value.x / step) * step
                                        var top = Math.round(value.y / step) * step
                                        var right = Math.round((value.x + value.width) / step) * step
                                        var bottom = Math.round((value.y + value.height) / step) * step
                                        return clampPreview({
                                            "x": left,
                                            "y": top,
                                            "width": Math.max(1, right - left),
                                            "height": Math.max(1, bottom - top)
                                        })
                                    }

                                    function beginPreview(raw, kind) {
                                        // Start at the original bounds, avoid an immediate
                                        // snap/jump as soon as the user presses the mouse.
                                        var value = clampPreview(raw)
                                        window.activeSlotBaseBounds = value
                                        window.activeSlotPreviewMembers = window.previewMemberIds(slotOverlay.modelData)
                                        window.activeSlotPreview = value
                                        previewActive = true
                                        pendingPreviewBounds = value
                                        preview_bounds = value
                                        lastPreviewAppliedMs = Date.now()
                                        previewEventCount = 0
                                        previewUpdateCount = 0
                                        window.smartSlotInteractionKind = String(kind || "")
                                    }

                                    function queuePreview(raw, force) {
                                        if (!previewActive)
                                            return
                                        // Keep 1:1 mouse movement fluid. Snap only once at release.
                                        pendingPreviewBounds = force ? snapPreview(raw) : clampPreview(raw)
                                        previewEventCount += 1
                                        window.smartSlotPreviewEvents += 1
                                        var now = Date.now()
                                        if (force || lastPreviewAppliedMs <= 0 || now - lastPreviewAppliedMs >= previewIntervalMs) {
                                            applyPendingPreview()
                                        } else if (!previewTimer.running) {
                                            previewTimer.start()
                                        }
                                    }

                                    function applyPendingPreview() {
                                        if (!previewActive)
                                            return
                                        preview_bounds = pendingPreviewBounds
                                        // Only the affected nodes have reactive fastBounds.
                                        window.activeSlotPreview = pendingPreviewBounds
                                        lastPreviewAppliedMs = Date.now()
                                        previewUpdateCount += 1
                                        window.smartSlotPreviewUpdates += 1
                                    }

                                    function commitPreview(raw, kind) {
                                        if (!previewActive)
                                            return
                                        queuePreview(raw, true)
                                        var finalBounds = preview_bounds
                                        var started = Date.now()
                                        // The source-of-truth commit remains ONE operation
                                        // at release; drop the transient transform first.
                                        window.clearSlotPreview()
                                        sceneBridge.dispatch(JSON.stringify({
                                            "name":"adjust_smart_slot",
                                            "slot_id":slotOverlay.modelData.id,
                                            "x":finalBounds.x,
                                            "y":finalBounds.y,
                                            "width":finalBounds.width,
                                            "height":finalBounds.height,
                                            "snap":smartSlotSnap
                                        }))
                                        window.smartSlotLastCommitMs = Math.max(0, Date.now() - started)
                                        window.smartSlotInteractionKind = String(kind || "")
                                        previewActive = false
                                        previewTimer.stop()
                                    }

                                    Timer {
                                        id: previewTimer
                                        interval: 16
                                        repeat: false
                                        onTriggered: slotOverlay.applyPendingPreview()
                                    }

                                    Rectangle {
                                        anchors.fill: parent
                                        color: isDropTarget ? "#16A34A2A" : (isSelectedSlot ? "#0F5BD811" : (productDragActive ? "#0F5BD808" : "transparent"))
                                        border.width: isDropTarget ? 3 : (isSelectedSlot ? 2 : 1)
                                        border.color: isDropTarget ? "#16A34A" : (isSelectedSlot ? "#0F5BD8" : "#0F5BD855")
                                        radius: 4
                                    }
                                    Label {
                                        anchors.centerIn: parent
                                        visible: slotOverlay.previewActive && Object.keys(window.activeSlotPreviewMembers).length === 0
                                        text: "PRÉVIA LEVE · SOLTE PARA APLICAR"
                                        color: "#0F5BD8"
                                        font.bold: true
                                        font.pixelSize: 12
                                        padding: 7
                                        background: Rectangle { color: "#FFFFFFD9"; radius: 5 }
                                        z: 12
                                    }
                                    Label {
                                        x: 4; y: 4
                                        // Continuous per-cell badges obscured source names
                                        // on every Multi when edit mode was enabled.
                                        visible: isSelectedSlot || isHoveredSlot || isDropTarget
                                        text: isDropTarget ? "SOLTAR PRODUTO AQUI" : ((modelData.metadata && modelData.metadata.display_label) ? modelData.metadata.display_label : (modelData.name || "Smart Slot"))
                                        color: "white"
                                        font.bold: true
                                        font.pixelSize: 9
                                        padding: 3
                                        background: Rectangle { color: isDropTarget ? "#16A34A" : (isSelectedSlot ? "#0F5BD8" : "#64748BAA"); radius: 3 }
                                    }
                                    MouseArea {
                                        id: slotMoveArea
                                        objectName: "smartSlotMoveArea-" + String(slotOverlay.modelData.id || "")
                                        anchors.fill: parent
                                        acceptedButtons: Qt.LeftButton
                                        enabled: smartSlotEditMode || productDragActive
                                        hoverEnabled: smartSlotEditMode || productDragActive
                                        preventStealing: smartSlotEditMode
                                        property real startGlobalX: 0
                                        property real startGlobalY: 0
                                        property var startBounds: ({"x":0,"y":0,"width":1,"height":1})
                                        onEntered: hoveredSlotId = slotOverlay.modelData.id
                                        onExited: if (hoveredSlotId === slotOverlay.modelData.id) hoveredSlotId = ""
                                        onPressed: {
                                            selectedSlotId = slotOverlay.modelData.id
                                            window.inspectorProduct = null
                                            Qt.callLater(window.refreshPropertyFields)
                                            if (!smartSlotEditMode)
                                                return
                                            var point = mapToItem(sheet, mouse.x, mouse.y)
                                            startGlobalX = point.x / zoom
                                            startGlobalY = point.y / zoom
                                            startBounds = {"x":slotOverlay.bounds.x,"y":slotOverlay.bounds.y,"width":slotOverlay.bounds.width,"height":slotOverlay.bounds.height}
                                            slotOverlay.beginPreview(startBounds, "move")
                                        }
                                        onClicked: {
                                            selectedSlotId = slotOverlay.modelData.id
                                            window.inspectorProduct = null
                                            Qt.callLater(window.refreshPropertyFields)
                                        }
                                        onPositionChanged: {
                                            if (!pressed || !smartSlotEditMode || !slotOverlay.previewActive)
                                                return
                                            var point = mapToItem(sheet, mouse.x, mouse.y)
                                            var dx = point.x / zoom - startGlobalX
                                            var dy = point.y / zoom - startGlobalY
                                            slotOverlay.queuePreview({
                                                "x":startBounds.x + dx,
                                                "y":startBounds.y + dy,
                                                "width":startBounds.width,
                                                "height":startBounds.height
                                            }, false)
                                        }
                                        onReleased: {
                                            if (!smartSlotEditMode || !slotOverlay.previewActive)
                                                return
                                            var point = mapToItem(sheet, mouse.x, mouse.y)
                                            var dx = point.x / zoom - startGlobalX
                                            var dy = point.y / zoom - startGlobalY
                                            slotOverlay.commitPreview({
                                                "x":startBounds.x + dx,
                                                "y":startBounds.y + dy,
                                                "width":startBounds.width,
                                                "height":startBounds.height
                                            }, "move")
                                        }
                                        onCanceled: {
                                            slotOverlay.previewActive = false
                                            window.clearSlotPreview()
                                            previewTimer.stop()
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
                                            objectName: "smartSlotHandle-" + String(modelData.dir) + "-" + String(slotOverlay.modelData.id || "")
                                            visible: smartSlotEditMode && slotOverlay.isSelectedSlot
                                            width: 11; height: 11; radius: 2
                                            x: modelData.fx * slotOverlay.width - width / 2
                                            y: modelData.fy * slotOverlay.height - height / 2
                                            color: "white"
                                            border.width: 2
                                            border.color: "#0F5BD8"
                                            z: 10
                                            MouseArea {
                                                id: slotResizeArea
                                                objectName: "smartSlotResizeArea-" + String(modelData.dir) + "-" + String(slotOverlay.modelData.id || "")
                                                anchors.fill: parent
                                                cursorShape: modelData.cursor
                                                preventStealing: true
                                                property real startGlobalX: 0
                                                property real startGlobalY: 0
                                                property real startX: 0
                                                property real startY: 0
                                                property real startW: 0
                                                property real startH: 0
                                                function resizedBounds(px, py) {
                                                    var dx = px / zoom - startGlobalX
                                                    var dy = py / zoom - startGlobalY
                                                    var nx = startX
                                                    var ny = startY
                                                    var nw = startW
                                                    var nh = startH
                                                    if (modelData.dir.indexOf("w") >= 0) { nx += dx; nw -= dx }
                                                    if (modelData.dir.indexOf("e") >= 0) nw += dx
                                                    if (modelData.dir.indexOf("n") >= 0) { ny += dy; nh -= dy }
                                                    if (modelData.dir.indexOf("s") >= 0) nh += dy
                                                    if (nw < 1) { if (modelData.dir.indexOf("w") >= 0) nx -= (1 - nw); nw = 1 }
                                                    if (nh < 1) { if (modelData.dir.indexOf("n") >= 0) ny -= (1 - nh); nh = 1 }
                                                    return {"x":nx,"y":ny,"width":nw,"height":nh}
                                                }
                                                onPressed: {
                                                    var point = mapToItem(sheet, mouse.x, mouse.y)
                                                    startGlobalX = point.x / zoom
                                                    startGlobalY = point.y / zoom
                                                    startX = slotOverlay.displayBounds.x
                                                    startY = slotOverlay.displayBounds.y
                                                    startW = slotOverlay.displayBounds.width
                                                    startH = slotOverlay.displayBounds.height
                                                    slotOverlay.beginPreview({"x":startX,"y":startY,"width":startW,"height":startH}, "resize")
                                                }
                                                onPositionChanged: {
                                                    if (!pressed || !slotOverlay.previewActive)
                                                        return
                                                    var point = mapToItem(sheet, mouse.x, mouse.y)
                                                    slotOverlay.queuePreview(resizedBounds(point.x, point.y), false)
                                                }
                                                onReleased: {
                                                    if (!slotOverlay.previewActive)
                                                        return
                                                    var point = mapToItem(sheet, mouse.x, mouse.y)
                                                    slotOverlay.commitPreview(resizedBounds(point.x, point.y), "resize")
                                                }
                                                onCanceled: {
                                                    slotOverlay.previewActive = false
                                                    window.clearSlotPreview()
                                                    previewTimer.stop()
                                                }
                                            }
                                        }
                                    }
                                }
                            }

                            Rectangle {
                                id: marquee
                                visible: marqueeArea.active
                                z: 200002
                                color: "#220F5BD8"
                                border.color: "#0F5BD8"
                            }
                            Rectangle { visible: window.guideX >= 0; x: window.guideX * zoom; width: 1; height: sheet.height; z: 200003; color: "#E6007E" }
                            Rectangle { visible: window.guideY >= 0; y: window.guideY * zoom; height: 1; width: sheet.width; z: 200003; color: "#E6007E" }
                            Repeater {
                                // Contorno de cada item quando há mais de um selecionado.
                                model: smartSlotEditMode || selectedIds().length < 2 ? 0 : selectedIds().length
                                delegate: Rectangle {
                                    required property int index
                                    readonly property var node: (page && page.nodes[selectedIds()[index]]) || window.blankNode
                                    x: (node.transform.x + window.liveOffset(node, "x")) * zoom
                                    y: (node.transform.y + window.liveOffset(node, "y")) * zoom
                                    width: node.transform.width * zoom
                                    height: node.transform.height * zoom
                                    rotation: Number(node.transform.rotation || 0)
                                    z: 199999
                                    color: "transparent"
                                    border.color: "#7AA7F0"
                                }
                            }
                            TextArea {
                                id: inlineText
                                objectName: "inlineText"
                                readonly property var node: window.inlineTextId && page && page.nodes[window.inlineTextId]
                                                            ? page.nodes[window.inlineTextId] : window.blankNode
                                readonly property real letter: Number(node.style.font_size || 20)
                                    * (String(node.style.font_size_unit || "pt") === "pt" ? 1.333333 : 1) * zoom
                                visible: window.inlineTextId !== ""
                                width: Math.max(node.transform.width * zoom + 24, implicitWidth)
                                x: (node.transform.x + node.transform.width / 2) * zoom - width / 2
                                y: (node.transform.y + node.transform.height / 2) * zoom - height / 2
                                z: 200010
                                padding: 4
                                color: node.style.color || "#111827"
                                font.family: node.style.font_family || "Segoe UI"
                                font.pixelSize: Math.max(8, letter)
                                font.bold: Number(node.style.font_weight || 400) >= 700
                                font.italic: !!node.style.italic
                                horizontalAlignment: node.style.align === "left" ? TextEdit.AlignLeft
                                                     : node.style.align === "right" ? TextEdit.AlignRight : TextEdit.AlignHCenter
                                wrapMode: TextEdit.NoWrap
                                background: Rectangle {
                                    // Fundo que contrasta com a letra (branca some no branco).
                                    readonly property color ink: inlineText.color
                                    color: (ink.r + ink.g + ink.b) / 3 > 0.65 ? "#E61F2937" : "#F2FFFFFF"
                                    border.width: 2
                                    border.color: "#0F5BD8"
                                    radius: 4
                                }
                                Keys.onEscapePressed: window.finishInlineText(false)
                                Keys.onPressed: function(event) {
                                    if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter) && !(event.modifiers & Qt.ShiftModifier)) {
                                        event.accepted = true
                                        window.finishInlineText(true)
                                    }
                                }
                                onActiveFocusChanged: if (!activeFocus) window.finishInlineText(true)
                            }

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
                        }
                    }

                    WheelHandler {
                        acceptedModifiers: Qt.ControlModifier
                        onWheel: function(event) {
                            var factor = event.angleDelta.y > 0 ? 1.10 : 0.90
                            window.zoomAt(window.zoom * factor, point.position.x, point.position.y - viewport.y)
                        }
                    }
                }

                // Botão do meio do mouse arrasta a página, como a mão do Canva.
                MouseArea {
                    anchors.fill: viewport
                    acceptedButtons: Qt.MiddleButton
                    property real lastX: 0
                    property real lastY: 0
                    cursorShape: pressed ? Qt.ClosedHandCursor : undefined
                    onPressed: function(mouse) { lastX = mouse.x; lastY = mouse.y }
                    onPositionChanged: function(mouse) {
                        viewport.contentX = Math.max(0, Math.min(viewport.contentWidth - viewport.width, viewport.contentX - mouse.x + lastX))
                        viewport.contentY = Math.max(0, Math.min(viewport.contentHeight - viewport.height, viewport.contentY - mouse.y + lastY))
                        lastX = mouse.x; lastY = mouse.y
                    }
                }

                DropArea {
                    anchors.fill: viewport
                    onEntered: function(drag) { drag.accepted = drag.hasUrls && !!page }
                    onDropped: function(drop) {
                        var x = (viewport.contentX + drop.x - sheet.x) / zoom
                        var y = (viewport.contentY + drop.y - sheet.y) / zoom
                        if (window.dropFiles(drop.urls, x, y) > 0)
                            drop.accept()
                    }
                }

                EffectsPanel {
                    id: effectsPanel
                    objectName: "effectsPanel"
                    host: window
                    node: anchorNode
                    visible: window.showEffects && !!anchorNode && !window.showCheck && !pen.active
                    anchors.right: parent.right
                    anchors.top: parent.top; anchors.topMargin: 56
                    anchors.bottom: parent.bottom; anchors.bottomMargin: 8
                    anchors.rightMargin: 8
                    width: Math.min(318, parent.width - 40)
                    z: 18900
                }

                Rectangle {
                    id: checkPanel
                    objectName: "checkPanel"
                    visible: window.showCheck
                    anchors.right: parent.right
                    anchors.top: parent.top; anchors.topMargin: 56
                    anchors.bottom: parent.bottom; anchors.bottomMargin: 8
                    anchors.rightMargin: 8
                    width: Math.min(372, parent.width - 40)
                    z: 19000
                    radius: 12
                    color: window.uiColor("#FFFFFF", "auto")
                    border.color: window.uiColor("#CFD9EA", "border")
                    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: function(wheel) { wheel.accepted = true } }
                    ColumnLayout {
                        anchors.fill: parent
                        anchors.margins: 14
                        spacing: 9
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 9
                            Image {
                                Layout.preferredWidth: 26; Layout.preferredHeight: 26
                                source: window.checkErrors ? "icons/aviso.png" : "icons/certo.png"
                                sourceSize.width: 78; sourceSize.height: 78
                            }
                            Label { Layout.fillWidth: true; text: "Conferência"; font.pixelSize: 17; font.bold: true; color: window.uiColor("#152033", "auto") }
                            ToolButton { text: "✕"; onClicked: { window.showCheck = false; window.pendingExport = "" } }
                        }
                        Label {
                            Layout.fillWidth: true
                            wrapMode: Text.WordWrap
                            font.pixelSize: 12
                            color: window.uiColor("#425072", "auto")
                            text: !window.flyerCheck.has_sheet ? "Abra a planilha para comparar os preços."
                                  : window.flyerCheck.prices_ok + " de " + window.flyerCheck.prices_total + " preços iguais à planilha."
                                    + (window.checkRows.length ? "" : " Nada para corrigir.")
                        }
                        Rectangle {
                            Layout.fillWidth: true; Layout.preferredHeight: 7
                            radius: 3.5
                            visible: Number(window.flyerCheck.prices_total || 0) > 0
                            color: window.uiColor("#E7ECF5", "auto")
                            Rectangle {
                                height: parent.height; radius: 3.5
                                width: parent.width * Number(window.flyerCheck.prices_ok || 0) / Math.max(1, Number(window.flyerCheck.prices_total || 1))
                                color: window.flyerCheck.prices_ok === window.flyerCheck.prices_total ? "#16A34A" : "#F59E0B"
                                Behavior on width { NumberAnimation { duration: 260 } }
                            }
                        }
                        ListView {
                            id: checkList
                            objectName: "checkList"
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            spacing: 6
                            model: window.checkRows
                            ScrollBar.vertical: SlimBar {}
                            delegate: Rectangle {
                                id: checkRow
                                required property var modelData
                                readonly property bool bad: modelData.level === "error"
                                width: checkList.width - 10
                                height: checkText.implicitHeight + 18
                                radius: 9
                                color: checkMouse.containsMouse ? window.uiColor("#EEF3FF", "auto") : bad ? window.uiColor("#FFF1F0", "auto") : window.uiColor("#FFF9EC", "auto")
                                MouseArea {
                                    id: checkMouse
                                    anchors.fill: parent
                                    hoverEnabled: true
                                    cursorShape: modelData.page_id ? Qt.PointingHandCursor : Qt.ArrowCursor
                                    onClicked: window.goToCheck(checkRow.modelData)
                                }
                                Image {
                                    x: 9; y: 10; width: 20; height: 20
                                    source: checkRow.bad ? "icons/aviso.png" : checkRow.modelData.kind === "no_photo" ? "icons/foto.png" : "icons/projeto.png"
                                    sourceSize.width: 60; sourceSize.height: 60
                                }
                                ColumnLayout {
                                    id: checkText
                                    x: 37; y: 9
                                    width: parent.width - 47
                                    spacing: 2
                                    RowLayout {
                                        Layout.fillWidth: true
                                        Label { Layout.fillWidth: true; text: checkRow.modelData.title; wrapMode: Text.WordWrap; font.bold: true; font.pixelSize: 12; color: window.uiColor("#152033", "auto") }
                                        Label { visible: checkRow.modelData.page > 0; text: "Pág. " + checkRow.modelData.page; font.pixelSize: 10; color: window.uiColor("#64748B", "auto"); Layout.alignment: Qt.AlignTop }
                                    }
                                    Label { Layout.fillWidth: true; text: checkRow.modelData.detail; wrapMode: Text.WordWrap; font.pixelSize: 11; color: window.uiColor("#425072", "auto") }
                                    QuickButton {
                                        visible: checkRow.modelData.fix
                                        label: "Usar o da planilha"
                                        strong: true
                                        onClicked: window.fixCheck(checkRow.modelData)
                                    }
                                }
                            }
                        }
                        LifeButton {
                            objectName: "fixAllButton"
                            Layout.fillWidth: true
                            implicitHeight: 36
                            visible: window.pendingExport === "" && Number(window.flyerCheck.fixable || 0) > 1
                            icon: "conferir"; tone: "#0F9D63"
                            label: "Corrigir os " + Number(window.flyerCheck.fixable || 0) + " pela planilha"
                            onClicked: window.fixCheck(null)
                        }
                        LifeButton {
                            objectName: "exportAnywayButton"
                            Layout.fillWidth: true
                            implicitHeight: 36
                            visible: window.pendingExport !== ""
                            icon: "exportar"; tone: "#EA580C"; toneEnd: "#F59E0B"
                            label: window.pendingExport === "app" ? (window.checkRows.length ? "Compartilhar assim mesmo" : "Compartilhar com o app")
                                   : window.checkRows.length ? "Exportar " + window.pendingExport.toUpperCase() + " assim mesmo" : "Exportar " + window.pendingExport.toUpperCase()
                            onClicked: window.continueExport()
                        }
                    }
                }

                Rectangle {
                    // Avisos que ficavam na barra lateral: aparecem no rodapé e somem sozinhos.
                    id: notice
                    objectName: "notice"
                    // Só o que interessa a quem monta o encarte; diagnóstico e seleção não viram aviso.
                    property string message: /^(GPU:|Seleção |Página selecionada|Elementos? (movid|redimension)|Nada selecionado)|gate \d+\/100/.test(sceneBridge.status)
                                             ? "" : sceneBridge.status
                    onMessageChanged: if (message) { opacity = 1; noticeTimer.restart() }
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.bottom
                    anchors.bottomMargin: 14
                    // Exportou: o aviso fica mais tempo e leva direto à pasta.
                    readonly property bool exported: /(exportad[oa]s? (em|·)|^P(DF|NG) exportado|^JPG exportado|^(Vídeo|Painel animado) pronto|prontas? para (a TV|o painel))/.test(message) && !!sceneBridge.lastExportFolder
                    readonly property bool undoable: /^(Página \d+ excluída|\d+ páginas excluídas|Página excluída)/.test(message) && !!scene.editor && scene.editor.can_undo
                    readonly property real extra: exported ? openFolder.width + 10 : undoable ? noticeUndo.width + 10 : 0
                    width: Math.min(noticeLabel.implicitWidth + 28 + extra, parent.width - 40)
                    height: noticeLabel.implicitHeight + (exported || undoable ? 24 : 16)
                    z: 60
                    radius: 9
                    visible: opacity > 0 && message !== ""
                    color: "#F21F2937"
                    Behavior on opacity { NumberAnimation { duration: 250 } }
                    Timer { id: noticeTimer; interval: notice.exported ? 20000 : notice.undoable ? 10000 : notice.message.indexOf("ATENÇÃO") >= 0 ? 12000 : 5000; running: true; onTriggered: notice.opacity = 0 }
                    Label {
                        id: noticeLabel
                        anchors.left: parent.left
                        anchors.leftMargin: 14
                        anchors.verticalCenter: parent.verticalCenter
                        width: Math.min(implicitWidth, notice.parent.width - 68 - notice.extra)
                        text: notice.message
                        wrapMode: Text.WordWrap
                        color: "white"
                        font.pixelSize: 12
                    }
                    MouseArea { anchors.fill: parent; onClicked: notice.opacity = 0 }
                    LifeButton {
                        id: noticeUndo
                        objectName: "noticeUndo"
                        visible: notice.undoable && !notice.exported
                        anchors.right: parent.right
                        anchors.rightMargin: 7
                        anchors.verticalCenter: parent.verticalCenter
                        implicitHeight: 28
                        label: "Desfazer"
                        onClicked: { sceneBridge.undo(); notice.opacity = 0 }
                    }
                    LifeButton {
                        id: openFolder
                        objectName: "openFolderButton"
                        visible: notice.exported
                        anchors.right: parent.right
                        anchors.rightMargin: 7
                        anchors.verticalCenter: parent.verticalCenter
                        implicitHeight: 28
                        label: "Abrir pasta"
                        tone: "#EA580C"; toneEnd: "#F59E0B"
                        onClicked: sceneBridge.openLastExport()
                    }
                }

                component QuickButton: Rectangle {
                    id: quick
                    property string label: ""
                    property string hint: ""
                    property bool strong: false
                    signal clicked()
                    implicitWidth: quickLabel.implicitWidth + 16
                    implicitHeight: 28
                    radius: 6
                    color: quickMouse.containsMouse ? window.uiColor("#E8EEFF", "auto") : "transparent"
                    Label {
                        id: quickLabel
                        anchors.centerIn: parent
                        text: quick.label
                        font.pixelSize: 12
                        font.bold: quick.strong
                        color: window.uiColor("#1C2B4D", "auto")
                    }
                    MouseArea {
                        id: quickMouse
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onClicked: quick.clicked()
                    }
                    ToolTip.visible: hint !== "" && quickMouse.containsMouse
                    ToolTip.delay: 500
                    ToolTip.text: hint
                }

                Rectangle {
                    // Barra do item selecionado: aparece junto dele e some enquanto ele é movido.
                    id: quickBar
                    objectName: "quickBar"
                    readonly property bool isText: !!anchorNode && anchorNode.kind === "text"
                    readonly property bool isPhoto: !!anchorNode && anchorNode.kind === "image"
                    readonly property bool isLocked: !!anchorNode && effectiveLocked(anchorNode)
                    // O dia a dia primeiro; camada, espelhar, duplicar e medidas ficam em "Mais…".
                    property bool opened: false
                    readonly property bool more: opened || window.advancedTools
                    readonly property string itemId: anchorNode ? String(anchorNode.id) : ""
                    onItemIdChanged: opened = false
                    visible: selectionOverlay.visible && !window.manipulating && !productDragActive && !pen.active
                    z: 50
                    width: quickRow.implicitWidth + 12
                    height: 36
                    radius: 9
                    color: window.uiColor("#FFFFFF", "auto")
                    border.color: window.uiColor("#CFD9EA", "border")
                    x: Math.round(Math.max(6, Math.min(workspace.width - width - (effectsPanel.visible ? effectsPanel.width + 14 : 6),
                        viewport.x - viewport.contentX + sheet.x + selectionOverlay.x + selectionOverlay.width / 2 - width / 2)))
                    readonly property real above: viewport.y - viewport.contentY + sheet.y + selectionOverlay.y - 88
                    readonly property real below: above + 88 + selectionOverlay.height + 14
                    y: Math.round(above >= viewport.y + 4 ? above : Math.min(below, workspace.height - height - 8))
                    Row {
                        id: quickRow
                        anchors.centerIn: parent
                        spacing: 1
                        QuickButton { visible: !!window.productOfNode(anchorNode); label: "Produto e preço"; strong: true; hint: "Nome, preço, clube e unidade"; onClicked: window.editProductOf(anchorNode) }
                        QuickButton { visible: quickBar.isText; label: "Editar"; hint: "Duplo clique também edita. Enter confirma, Shift+Enter quebra a linha."; onClicked: window.startInlineText(anchorNode) }
                        QuickButton { visible: quickBar.isText; label: "A−"; strong: true; hint: "Diminuir letra"; onClicked: window.run({"name": "text_style", "font_factor": 1 / 1.08}) }
                        QuickButton { visible: quickBar.isText; label: "A+"; strong: true; hint: "Aumentar letra"; onClicked: window.run({"name": "text_style", "font_factor": 1.08}) }
                        Repeater {
                            model: quickBar.isText ? ["#FFFFFF", "#111827", "#D71920", "#FFD21F", "#0B4EA2"] : []
                            delegate: Item {
                                required property string modelData
                                width: 22; height: 28
                                Rectangle {
                                    anchors.centerIn: parent
                                    width: 16; height: 16; radius: 8
                                    color: parent.modelData
                                    border.color: "#94A3B8"
                                }
                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: window.run({"name": "text_style", "color": parent.modelData})
                                }
                            }
                        }
                        QuickButton { visible: quickBar.isText; label: "Cor…"; onClicked: textColorDialog.open() }
                        QuickButton { objectName: "editPhotoButton"; visible: quickBar.isPhoto; label: "Editar foto"; strong: true; hint: "Apagar defeitos, recortar e ajustar a cor. Duplo clique na foto também abre."; onClicked: window.openPhoto(anchorNode) }
                        QuickButton { visible: quickBar.isPhoto; label: "Trocar"; hint: "Trocar a imagem (ou solte um arquivo em cima dela)"; onClicked: replaceSelectedImageDialog.open() }
                        QuickButton { visible: quickBar.isPhoto; label: "Tirar fundo branco"; onClicked: window.run({"name": "remove_white_background", "node_id": anchorNode.id}) }
                        QuickButton { visible: quickBar.isPhoto && quickBar.more; label: "Espelhar"; onClicked: window.run({"name": "crop", "node_id": anchorNode.id, "flip_x": !anchorNode.style.flip_x}) }
                        QuickButton { visible: window.isProductPhoto(anchorNode); label: "Autoajustar"; hint: "Volta ao tamanho e à posição automáticos"; onClicked: window.run({"name": "auto_fit_product_image", "node_id": anchorNode.id}) }
                        Rectangle { width: 1; height: 20; anchors.verticalCenter: parent.verticalCenter; color: "#D5DDEA"; visible: quickBar.isText || quickBar.isPhoto }
                        QuickButton { objectName: "effectsButton"; visible: !!anchorNode; label: "Efeitos"; strong: true; hint: "Sombra, contorno, brilho, volume 3D, relevo, degradê e curva (E)"; onClicked: window.showEffects = !window.showEffects }
                        QuickButton { objectName: "pointsButton"; visible: !!anchorNode && !!anchorNode.metadata && !!anchorNode.metadata.custom_path && anchorNode.kind === "path"; label: "Pontos"; hint: "Mexer nos pontos do desenho"; onClicked: pen.edit(anchorNode) }
                        QuickButton { visible: !!anchorNode && !!anchorNode.metadata && !!anchorNode.metadata.psd_text; label: "Virar texto"; hint: "Troca a imagem desta camada do Photoshop por texto de verdade"; onClicked: window.run({"name": "psd_text", "node_id": anchorNode.id}) }
                        QuickButton { visible: quickBar.more; label: "Frente"; hint: "Passa para cima do próximo elemento (Ctrl + ])"; onClicked: window.run({"name": "layer", "mode": "above"}) }
                        QuickButton { visible: quickBar.more; label: "Trás"; hint: "Enviar para trás (Ctrl + [)"; onClicked: window.run({"name": "layer", "mode": "below"}) }
                        QuickButton { visible: quickBar.more; label: "Duplicar"; hint: "Ctrl + D, ou Alt + arrastar"; onClicked: window.run({"name": "duplicate"}) }
                        QuickButton { label: "Excluir"; hint: "Delete"; onClicked: window.run({"name": "delete"}) }
                        QuickButton {
                            objectName: "leadButton"
                            visible: !!window.productOfNode(anchorNode) && window.offerCount(String(scene.active_page_id || "")) > 1
                            label: "Destacar"
                            hint: "Este produto vai para o lugar grande da página; quem estava lá troca com ele"
                            onClicked: window.setPageLead(window.slotOfNode(String(anchorNode.id)).id)
                        }
                        QuickButton {
                            objectName: "movePageButton"
                            visible: !!window.productOfNode(anchorNode)
                            label: "Mudar de página"
                            hint: "Leva este produto para outra página; as duas se ajustam. Também dá para arrastar até a miniatura."
                            onClicked: movePageMenu.popup()
                            Menu {
                                id: movePageMenu
                                Instantiator {
                                    model: (scene.pages || []).filter(function(item) { return page && item.id !== page.id })
                                    delegate: MenuItem {
                                        required property var modelData
                                        text: "Página " + window.pageNumber(modelData.id) + ": " + (modelData.name || "") + " (" + window.offerCount(modelData.id) + " produtos)"
                                        onTriggered: window.sendToPage(modelData.id, "", window.slotOfNode(String(anchorNode.id)).id)
                                    }
                                    onObjectAdded: function(index, object) { movePageMenu.insertItem(index, object) }
                                    onObjectRemoved: function(index, object) { movePageMenu.removeItem(object) }
                                }
                                MenuItem { enabled: false; visible: (scene.pages || []).length < 2; height: visible ? implicitHeight : 0; text: "Este encarte só tem uma página" }
                            }
                        }
                        QuickButton {
                            objectName: "removeOfferButton"
                            visible: !!window.productOfNode(anchorNode)
                            label: "Tirar da página"
                            hint: "O produto volta para a lista e o layout fecha o espaço dele"
                            onClicked: window.run({"name": "remove_from_page", "slot_id": window.slotOfNode(String(anchorNode.id)).id})
                        }
                        QuickButton { objectName: "quickMore"; visible: !quickBar.more; label: "Mais…"; hint: "Frente, trás, duplicar, espelhar e medidas"; onClicked: quickBar.opened = true }
                        QuickButton { visible: quickBar.more; label: "Medidas"; hint: "Posição exata, tipografia e cores do slot"; onClicked: window.showAdvancedPanel = !window.showAdvancedPanel }
                    }
                }
            }

            Rectangle {
                // Opções avançadas: fechadas; a barra do próprio item cobre o dia a dia.
                objectName: "advancedPanel"
                opacity: studioSection === 9 ? 0 : 1
                visible: window.showAdvancedPanel
                SplitView.preferredWidth: 300
                SplitView.minimumWidth: 265
                color: window.uiColor("#FFFFFF", "auto")
                border.color: window.uiColor("#D9E2EF", "border")

                ScrollView {
                    id: inspectorScroll
                    anchors.fill: parent
                    anchors.margins: 12
                    clip: true
                    contentWidth: availableWidth
                    ColumnLayout {
                        width: inspectorScroll.availableWidth
                        spacing: 10

                        RowLayout {
                            Layout.fillWidth: true
                            Label { text: "Propriedades"; font.bold: true; font.pixelSize: 14; color: window.uiColor("#16213C", "auto") }
                            Item { Layout.fillWidth: true }
                            Label { visible: !anchorNode; text: "Nenhum item"; font.pixelSize: 9; color: window.uiColor("#8995AC", "auto") }
                            ToolButton { text: "✕"; ToolTip.text: "Fechar"; ToolTip.visible: hovered; onClicked: window.showAdvancedPanel = false }
                        }
                        Rectangle { Layout.fillWidth: true; height: 1; color: window.uiColor("#EDF0F5", "auto") }
                        GroupBox {
                            title: "Produto selecionado"
                            topPadding: 32
                            label: Label {
                                x: 12
                                y: 8
                                text: parent ? parent.title : ""
                                font.bold: true
                                font.pixelSize: 11
                                color: window.uiColor("#293957", "auto")
                            }
                            visible: !!window.propertyProduct()
                            Layout.fillWidth: true
                            background: Rectangle { color: window.uiColor("#F8FAFE", "auto"); radius: 12; border.color: window.uiColor("#DCE6F4", "auto") }
                            ColumnLayout {
                                anchors.fill: parent
                                spacing: 8
                                Label { text: "Nome do produto"; color: window.uiColor("#53617A", "auto"); font.pixelSize: 10 }
                                TextField { id: inspectorProductName; Layout.fillWidth: true; placeholderText: "Nome completo"; font.pixelSize: 12 }
                                RowLayout {
                                    Layout.fillWidth: true
                                    spacing: 6
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        Label { text: "Preço (R$)"; font.pixelSize: 10; color: window.uiColor("#53617A", "auto") }
                                        TextField { id: inspectorPrice; Layout.fillWidth: true; placeholderText: "0,00" }
                                    }
                                    ColumnLayout {
                                        Layout.fillWidth: true
                                        Label { text: "Clube SR / App"; font.pixelSize: 10; color: window.uiColor("#53617A", "auto") }
                                        TextField { id: inspectorAppPrice; Layout.fillWidth: true; placeholderText: "0,00" }
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Label { text: "Unidade"; color: window.uiColor("#53617A", "auto") }
                                    TextField { id: inspectorUnit; Layout.fillWidth: true; placeholderText: "UN ou KG" }
                                }
                                Button {
                                    text: "Salvar dados do produto"
                                    Layout.fillWidth: true
                                    highlighted: true
                                    onClicked: window.saveProductProperties()
                                }
                            }
                        }
                        GroupBox {
                            title: "Letra e preço da oferta"
                            topPadding: 32
                            label: Label {
                                x: 12
                                y: 8
                                text: parent ? parent.title : ""
                                font.bold: true
                                font.pixelSize: 11
                                color: window.uiColor("#293957", "auto")
                            }
                            Layout.fillWidth: true
                            visible: selectedSlotId !== ""
                            background: Rectangle { color: window.uiColor("#F8FAFE", "auto"); radius: 12; border.color: window.uiColor("#DCE6F4", "auto") }
                            ColumnLayout {
                                anchors.fill: parent
                                spacing: 9
                                Button {
                                    text: "Duplicar Smart Slot  ·  Ctrl + D"
                                    Layout.fillWidth: true
                                    onClicked: window.duplicateSelectedSmartSlot()
                                }
                                Label { text: "Alinhamento do nome"; color: window.uiColor("#53617A", "auto"); font.pixelSize: 10 }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Repeater {
                                        model: [
                                            {"label":"◧", "alignment":"left"},
                                            {"label":"☷", "alignment":"center"},
                                            {"label":"◨", "alignment":"right"}
                                        ]
                                        delegate: Button {
                                            required property var modelData
                                            Layout.fillWidth: true
                                            text: modelData.label
                                            onClicked: sceneBridge.dispatch(JSON.stringify({
                                                "name":"set_slot_typography",
                                                "slot_id":selectedSlotId,
                                                "role":"name", "align":modelData.alignment
                                            }))
                                        }
                                    }
                                }
                                Label { text: "Tipografia"; color: window.uiColor("#12295A", "auto"); font.bold: true }
                                RowLayout {
                                    Layout.fillWidth: true
                                    ComboBox {
                                        id: inspectorFont
                                        Layout.fillWidth: true
                                        model: ["Impact", "Arial", "Poppins", "Segoe UI", "Anton"]
                                    }
                                    SpinBox {
                                        id: inspectorFontSize
                                        from: 8; to: 90; value: 22
                                        editable: true
                                        Layout.preferredWidth: 83
                                    }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Label { text: "Cor"; color: window.uiColor("#53617A", "auto") }
                                    TextField {
                                        id: inspectorFontColor
                                        Layout.fillWidth: true
                                        text: "#B32D18"
                                        placeholderText: "#RRGGBB"
                                    }
                                }
                                Button {
                                    text: "Aplicar tipografia"
                                    Layout.fillWidth: true
                                    onClicked: sceneBridge.dispatch(JSON.stringify({
                                        "name":"set_slot_typography",
                                        "slot_id":selectedSlotId,
                                        "role":"name",
                                        "font_family":inspectorFont.currentText,
                                        "font_size":inspectorFontSize.value,
                                        "color":inspectorFontColor.text,
                                        "font_weight":700
                                    }))
                                }
                                Label { text: "Estilo do preço"; font.bold: true; color: window.uiColor("#12295A", "auto") }
                                ComboBox {
                                    id: inspectorPriceStyle
                                    Layout.fillWidth: true
                                    model: ["Automático", "1 preço", "2 preços"]
                                    onActivated: sceneBridge.dispatch(JSON.stringify({
                                        "name":"set_item_price_mode",
                                        "slot_id":selectedSlotId,
                                        "mode":["auto","one","two"][currentIndex]
                                    }))
                                }
                                Label { text: "Cores da campanha"; font.bold: true; color: window.uiColor("#12295A", "auto") }
                                ComboBox {
                                    id: inspectorTheme
                                    Layout.fillWidth: true
                                    model: ["Azul SR", "Verde Terça", "Marrom Café", "Vinho Filé", "Vermelho Churrasco"]
                                    onActivated: sceneBridge.dispatch(JSON.stringify({
                                        "name":"set_slot_theme",
                                        "slot_id":selectedSlotId,
                                        "theme":["azul","terca-verde","quarta-cafe","quinta-file","churrasco"][currentIndex]
                                    }))
                                }
                            }
                        }
                        Label { text: "Nome do elemento"; color: window.uiColor("#606C84", "auto"); font.pixelSize: 10 }
                        Label { id: inspectorName; text: "Nada selecionado"; color: window.uiColor("#293957", "auto"); font.bold: true; Layout.fillWidth: true; elide: Text.ElideRight; padding: 9; background: Rectangle { color: window.uiColor("#FAFBFE", "auto"); radius: 6; border.color: window.uiColor("#DDE4F0", "auto") } }
                        GroupBox {
                            title: "Posição e dimensões"
                            topPadding: 32
                            label: Label {
                                x: 12
                                y: 8
                                text: parent ? parent.title : ""
                                font.bold: true
                                font.pixelSize: 11
                                color: window.uiColor("#293957", "auto")
                            }
                            visible: !!geometryNode
                            Layout.fillWidth: true
                            background: Rectangle { color: window.uiColor("#F8FAFE", "auto"); radius: 12; border.color: window.uiColor("#DCE6F4", "auto") }
                            ColumnLayout {
                                anchors.fill: parent
                                spacing: 7
                                RowLayout {
                                    Layout.fillWidth: true
                                    Label { text: "X"; color: window.uiColor("#53617A", "auto") }
                                    TextField { id: geometryX; Layout.fillWidth: true; inputMethodHints: Qt.ImhFormattedNumbersOnly }
                                    Label { text: "Y"; color: window.uiColor("#53617A", "auto") }
                                    TextField { id: geometryY; Layout.fillWidth: true; inputMethodHints: Qt.ImhFormattedNumbersOnly }
                                }
                                RowLayout {
                                    Layout.fillWidth: true
                                    Label { text: "L"; color: window.uiColor("#53617A", "auto") }
                                    TextField { id: geometryWidth; Layout.fillWidth: true; inputMethodHints: Qt.ImhFormattedNumbersOnly }
                                    Label { text: "A"; color: window.uiColor("#53617A", "auto") }
                                    TextField { id: geometryHeight; Layout.fillWidth: true; inputMethodHints: Qt.ImhFormattedNumbersOnly }
                                }
                                Button { text: "Aplicar posição e tamanho"; Layout.fillWidth: true; onClicked: window.applyGeometry() }
                            }
                        }
                        Rectangle {
                            Layout.fillWidth: true
                            height: 1
                            color: window.uiColor("#E6EAF2", "auto")
                        }
                        Label { text: sceneBridge.status; color: window.uiColor("#64748B", "auto"); wrapMode: Text.WordWrap; Layout.fillWidth: true }
                        Rectangle { Layout.fillWidth: true; height: 1; color: window.uiColor("#E6ECF4", "auto") }

                        ColumnLayout {
                            visible: anchorNode && (anchorNode.kind === "image" || anchorNode.kind === "background")
                            Layout.fillWidth: true
                            spacing: 7
                            Label { text: "Imagem selecionada"; font.bold: true; color: window.uiColor("#334155", "auto") }
                            Button { text: "Substituir imagem"; Layout.fillWidth: true; onClicked: replaceSelectedImageDialog.open() }
                            Button { text: "Remover fundo"; Layout.fillWidth: true; onClicked: removeCurrentBackground() }
                            RowLayout {
                                Label { text: "Ajuste"; color: window.uiColor("#475569", "auto") }
                                ComboBox {
                                    Layout.fillWidth: true
                                    model: ["contain","cover","fill"]
                                    onActivated: if (anchorNode) sceneBridge.dispatch(JSON.stringify({"name":"crop","node_id":anchorNode.id,"fit":currentText}))
                                }
                            }
                        }
                        ColumnLayout {
                            visible: anchorNode && anchorNode.kind === "text"
                            Layout.fillWidth: true
                            Label { text: "Texto"; color: window.uiColor("#475569", "auto"); font.bold: true }
                            TextArea { id: textEditor; Layout.fillWidth: true; Layout.preferredHeight: 90; wrapMode: TextEdit.Wrap }
                            Button { text: "Aplicar texto"; Layout.fillWidth: true; onClicked: if (anchorNode) sceneBridge.editText(anchorNode.id, textEditor.text) }
                        }

                        Rectangle { Layout.fillWidth: true; height: 1; color: window.uiColor("#E6ECF4", "auto") }
                    }
                }
            }
        }

        Rectangle {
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
                Item { Layout.fillWidth: true }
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
    }

    Rectangle {
        id: slotDragGhost
        visible: window.slotDragActive
        x: window.slotDragX + 12
        y: window.slotDragY + 12
        width: 192
        height: 46
        z: 1000020
        radius: 9
        color: window.uiColor("#F8FAFF", "auto")
        border.width: 2
        border.color: window.uiColor("#2166EF", "border")
        opacity: .96
        Label {
            anchors.centerIn: parent
            text: "Soltar · " + window.slotDragLabel
            color: window.uiColor("#164FAF", "auto")
            font.bold: true
        }
    }

    Rectangle {
        id: productDragGhost
        visible: productDragActive && !!draggedProduct
        x: productDragX - width / 2
        y: productDragY - height / 2
        width: 250
        height: 74
        z: 1000000
        radius: 8
        color: window.uiColor("#FFFFFFF4", "auto")
        border.width: 2
        border.color: dragHoverSlotId || dragHoverPage || dragOverSheet ? window.uiColor("#16A34A", "border") : window.uiColor("#0F5BD8", "border")
        opacity: 0.94

        RowLayout {
            anchors.fill: parent
            anchors.margins: 8
            spacing: 9
            Rectangle {
                Layout.preferredWidth: 54
                Layout.preferredHeight: 54
                radius: 5
                color: window.uiColor("#F8FAFC", "auto")
                border.color: window.uiColor("#E5EAF1", "border")
                clip: true
                Image {
                    anchors.fill: parent
                    anchors.margins: 3
                    source: localSource(draggedProduct ? (draggedProduct.image_path || draggedProduct.image || "") : "")
                    fillMode: Image.PreserveAspectFit
                    asynchronous: true
                }
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                Label { Layout.fillWidth: true; text: productLabel(draggedProduct); color: window.uiColor("#111827", "auto"); font.bold: true; font.pixelSize: 11; elide: Text.ElideRight }
                Label { text: window.dragHint(); color: dragHoverSlotId || dragHoverPage || dragOverSheet ? window.uiColor("#16A34A", "auto") : window.uiColor("#0F5BD8", "auto"); font.bold: true; font.pixelSize: 10 }
            }
        }
    }
}
