import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic  // o desenho próprio do Windows ignora o fundo pedido: letra branca em caixa branca
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

ApplicationWindow {
    id: window
    // Peças da tela que ficam em outros arquivos e que as funções daqui usam pelo nome.
    property alias imageBankTargetCombo: catalogSidebar.imageBankTargetCombo
    property alias slotPriceMode: catalogSidebar.slotPriceMode
    property alias campaignCampaignChoice: catalogSidebar.campaignCampaignChoice
    property alias viewport: workspace.viewport
    property alias sheet: workspace.sheet
    property alias pen: workspace.pen
    property alias inlineText: workspace.inlineText
    property alias inspectorProductName: advancedPanelPart.inspectorProductName
    property alias inspectorPrice: advancedPanelPart.inspectorPrice
    property alias inspectorAppPrice: advancedPanelPart.inspectorAppPrice
    property alias inspectorUnit: advancedPanelPart.inspectorUnit
    property alias inspectorName: advancedPanelPart.inspectorName
    property alias geometryX: advancedPanelPart.geometryX
    property alias geometryY: advancedPanelPart.geometryY
    property alias geometryWidth: advancedPanelPart.geometryWidth
    property alias geometryHeight: advancedPanelPart.geometryHeight
    property alias textEditor: advancedPanelPart.textEditor
    property alias pageStrip: pagesBar.pageStrip
    width: 1760
    height: 1020
    minimumWidth: 1430
    minimumHeight: 760
    visible: true
    title: "Estúdio de Encartes · SR Studio"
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
    palette.mid: darkMode ? "#2B3B54" : "#A0A0A0"
    palette.midlight: darkMode ? "#3A4E6C" : "#E3E3E3"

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
    function confirmAutoPromotion() {
        var command = {
            "name":"apply_reference_promotion", "campaign_id":window.autoCampaign,
            "city":window.autoCity, "date":autoPromotionDialog.dateText.trim(),
            "model":window.autoModel, "auto_highlight":window.autoHighlight,
            "by_category":window.splitByCategory, "replace_pages":!flyerEmpty && autoPromotionDialog.replacePagesChoice.checked}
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

    function someOf(names, limit, rest) {
        return names.slice(0, limit).join(", ") + (names.length > limit ? rest : "")
    }
    function leftOutWarning() {
        var names = autoProposal && autoProposal.left_out ? autoProposal.left_out : []
        return names.length ? "ATENÇÃO: " + names.length + " produto(s) da planilha ficaram de fora, porque a tela de Cartazes "
            + "não traz item com a PROMOÇÃO em branco (" + someOf(names, 3, "...") + "). Para incluir todos com o preço de VENDA, "
            + "importe a planilha em Projeto › Importar PPTX / Planilha." : ""
    }
    function missingPriceWarning() {
        var names = autoProposal && autoProposal.missing_price ? autoProposal.missing_price : []
        return names.length ? "SEM PREÇO: " + someOf(names, 5, " e mais " + (names.length - 5)) + ". A exportação fica bloqueada até corrigir." : ""
    }
    function promoMissingWarning() {
        var names = autoProposal && autoProposal.promo_missing ? autoProposal.promo_missing : []
        return names.length ? "ATENÇÃO: " + names.length + " produto(s) com a coluna PROMOÇÃO em branco. "
            + "Vão sair com o preço de VENDA: " + someOf(names, 4, "..") + "." : ""
    }
    function missingPhotoWarning() {
        var active = products().filter(function(p) { return !window.inactiveProduct(p) })
        var missing = active.filter(function(p) { return window.productImageState(p) !== "linked" })
        return missing.length ? "ATENÇÃO: " + missing.length + " produto(s) sem foto confirmada. " +
            "Essas ofertas saem com o lugar da foto vazio. " +
            "Use Banco SR ou adicione fotos antes de confirmar." : ""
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
                    "campaign": campaign}))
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
        return /^\d+(\.\d+)?$/.test(raw) ? (Math.round(Number(raw) * 100 + 1e-7) / 100).toFixed(2).replace(".", ",") : raw.replace(".", ",")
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

    AutoAssembly { id: autoPromotionDialog; host: window }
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
            window.named(exportPdfDialog, "pdf"); exportPdfDialog.open()
            return
        }
        if (kind === "tv" && tvMode === "animado") {
            window.named(exportWallVideoDialog, "wall"); exportWallVideoDialog.open()
            return
        }
        if (kind === "tv") {
            window.pickFolder(exportTvDialog)
            return
        }
        if (kind === "video") {
            window.named(exportVideoDialog, "video"); exportVideoDialog.open()
            return
        }
        if (typeof sceneBridge.setExportQuality === "function")
            sceneBridge.setExportQuality(exportQuality)
        if (exportAll) window.pickFolder(exportFolderDialog)
        else if (kind === "png" || kind === "jpg") { window.named(exportPngDialog, kind); exportPngDialog.open() }
    }
    // A janela de salvar já abre com o nome do encarte, na última pasta usada.
    function named(dialog, kind) {
        var file = typeof sceneBridge.suggestedFile === "function" ? sceneBridge.suggestedFile(kind) : ""
        var folder = typeof sceneBridge.suggestedFolder === "function" ? sceneBridge.suggestedFolder() : ""
        if (folder) dialog.currentFolder = folder
        if (file) dialog.currentFile = file
    }
    function pickFolder(dialog) {
        var folder = typeof sceneBridge.suggestedFolder === "function" ? sceneBridge.suggestedFolder() : ""
        if (folder) dialog.currentFolder = folder
        dialog.open()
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
        talkPopup.talkField.forceActiveFocus()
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
            talkPopup.talkField.text = ""
        talkPopup.talkField.forceActiveFocus()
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
            sceneBridge.removeBackground(String(((page.slots[selectedSlotId] || {}).node_by_role || {}).image || ""))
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
    ProductEditor { id: productEditor; objectName: "productEditor"; host: window }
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
    PriceUpdateDialog { id: priceUpdateDialog; host: window }
    function moveActivePage(step) {
        var pages = scene.pages || []
        var pos = pages.findIndex(function(p) { return p.id === scene.active_page_id })
        var target = pos + step
        if (pos >= 0 && target >= 0 && target < pages.length)
            sceneBridge.dispatch(JSON.stringify({"name":"reorder_page","page_id":pages[pos].id,"target_index":target}))
    }
    OpenSaved { id: openSaved; host: window; onSaveFirst: { window.named(saveProjectDialog, "srscene"); saveProjectDialog.open() } }
    FileDialog {
        id: saveProjectDialog
        title: "Salvar projeto SR Studio"
        fileMode: FileDialog.SaveFile
        nameFilters: ["Encarte do SR Studio (*.srscene)"]
        defaultSuffix: "srscene"
        onAccepted: sceneBridge.saveSceneAs(selectedFile.toString())
    }
    FileDialog {
        id: exportPdfDialog
        title: "Exportar encarte em PDF"
        fileMode: FileDialog.SaveFile
        nameFilters: ["PDF (*.pdf)"]
        defaultSuffix: "pdf"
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
    TalkPopup { id: talkPopup; host: window }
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
    ExportDialog { id: exportDialog; host: window }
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
    // Fechar não pode perder trabalho calado: sem conseguir guardar, ou com um arquivo sendo gravado, a pessoa decide.
    property bool leaving: false
    onClosing: function(close) {
        if (leaving) return
        if (typeof sceneBridge.flushAutosave === "function") sceneBridge.flushAutosave()
        var status = String(sceneBridge.status || ""), failure = "Falha ao guardar o encarte: "
        if (status.indexOf(failure) === 0) {
            leaveDialog.title = "O encarte não foi guardado"
            leaveDialog.reason = status.slice(failure.length) + " Se sair agora, o que você fez por último se perde."
        } else if (sceneBridge.busy === true) {
            leaveDialog.title = "Ainda estou gravando um arquivo"
            leaveDialog.reason = "Se sair agora, ele não fica pronto. O encarte já está guardado."
        } else return
        close.accepted = false
        leaveDialog.open()
    }
    Dialog {
        id: leaveDialog
        objectName: "leaveDialog"
        property string reason: ""
        modal: true
        anchors.centerIn: parent
        width: 440
        padding: 20
        header: null
        background: Rectangle { radius: 14; color: window.uiColor("#FFFFFF", "auto"); border.color: window.uiColor("#CFD9EA", "border") }
        contentItem: ColumnLayout {
            spacing: 12
            Label {
                Layout.fillWidth: true; wrapMode: Text.WordWrap
                font.pixelSize: 18; font.bold: true; color: window.uiColor("#152033", "auto")
                text: leaveDialog.title
            }
            Label {
                Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 13
                color: window.uiColor("#425072", "auto")
                text: leaveDialog.reason
            }
            RowLayout {
                Layout.alignment: Qt.AlignRight
                spacing: 9
                Push { text: "Sair assim mesmo"; objectName: "leaveAnyway"; onClicked: { window.leaving = true; leaveDialog.close(); window.close() } }
                LifeButton { host: window
                    objectName: "leaveStay"
                    label: "Continuar aqui"
                    onClicked: leaveDialog.close()
                }
            }
        }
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
                Push { text: "Cancelar"; onClicked: deleteAllDialog.close() }
                LifeButton { host: window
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
        onTutorialAsked: studioTutorial.start(true)
    }
    StudioTutorial {
        id: studioTutorial
        host: window
        onFinished: if (typeof sceneBridge.tutorialSeen === "function") sceneBridge.tutorialSeen()
    }
    Timer {
        // Primeira vez da pessoa neste PC: espera a tela assentar e qualquer aviso fechar.
        interval: 900
        repeat: true
        running: sceneBridge.tutorialPending === true && !studioTutorial.visible
        onTriggered: if (window.active && !photoOpen && !sceneBridge.busy && window.Overlay.overlay.visibleChildren.length === 0) studioTutorial.start()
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
    BankReviewDialog { id: bankReviewConfirm; host: window }
    BankBatchDialog { id: bankBatchConfirm; host: window }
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
    // Encarte montado sozinho não tem espaço avulso: neste modo a página inteira parava de responder ao clique.
    onSmartSlotEditModeChanged: if (smartSlotEditMode && !slots().length) {
        leaveEmptySlotMode()
        sceneBridge.setStatusText("Esta página não tem espaços avulsos para ajustar. Clique direto na foto, no texto ou no preço.")
    }
    function leaveEmptySlotMode() { smartSlotEditMode = false; smartSlotInspectionMode = false }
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
        if (p)
            productEditor.edit(slot, p)
    }

    function saveProductEditor() {
        productEditor.save()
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
        var made = result.ok && page ? page.nodes[(result.payload || {}).node_id || ""] : null
        if (made)
            startInlineText(made)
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
        if (productDragActive)
            sheet.forceActiveFocus()  // a busca ficava com o teclado: Ctrl+Z apagava a palavra, e não a oferta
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
            var chosen = inspectorProduct ? null : selectedSmartSlot()
            var typed = chosen && chosen.metadata && chosen.metadata.typed || {}
            inspectorProductName.text = typed.name ? String(typed.name).split(/\s+/).join(" ") : product.display_name || product.name || product.original_name || ""
            inspectorPrice.text = moneyText(product.price)
            inspectorAppPrice.text = moneyText(product.app_price || product.club_price)
            inspectorUnit.text = String(typed.unit || product.unit || "UN").replace(/^UN$/i, "CADA")
        } else {
            inspectorProductName.text = ""
            inspectorPrice.text = ""
            inspectorAppPrice.text = ""
            inspectorUnit.text = "CADA"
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
        if (smartSlotEditMode && !availableSlots.length)
            leaveEmptySlotMode()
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

    Shortcut { sequences: [StandardKey.Undo]; enabled: !photoOpen; onActivated: sceneBridge.undo() }
    Shortcut { sequences: [StandardKey.Redo]; enabled: !photoOpen; onActivated: sceneBridge.redo() }
    Shortcut { sequence: StandardKey.Delete; enabled: studioSection !== 9 && !photoOpen; onActivated: sceneBridge.dispatch('{"name":"delete"}') }
    Timer {
        id: saveProductSidebarWidth
        interval: 650
        repeat: false
        onTriggered: sceneBridge.saveProductSidebarWidth(Math.round(window.productSidebarWidth))
    }

    Shortcut { sequence: "Ctrl+K"; enabled: studioSection !== 9 && !photoOpen && window.hasPlacedProducts(); onActivated: window.openTalk() }
    Shortcut { sequence: "Ctrl+D"; enabled: studioSection !== 9 && !photoOpen && !window.typing; onActivated: selectedSlotId ? duplicateSelectedSmartSlot() : sceneBridge.dispatch('{"name":"duplicate"}') }
    Shortcut { sequence: "Ctrl+G"; enabled: studioSection !== 9 && !photoOpen && !window.typing; onActivated: sceneBridge.dispatch('{"name":"group"}') }
    Shortcut { sequence: "Ctrl+Shift+G"; enabled: studioSection !== 9 && !photoOpen && !window.typing; onActivated: sceneBridge.dispatch('{"name":"ungroup"}') }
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
        sequences: [StandardKey.Cut]
        enabled: window.canvasKeys
        onActivated: { window.run({"name": "copy"}); window.run({"name": "delete"}) }
    }
    Shortcut { sequence: "Ctrl+]"; enabled: window.canvasKeys; onActivated: window.run({"name": "layer", "mode": "above"}) }
    Shortcut { sequence: "Ctrl+["; enabled: window.canvasKeys; onActivated: window.run({"name": "layer", "mode": "below"}) }
    Shortcut { sequence: "Backspace"; enabled: window.canvasKeys; onActivated: window.run({"name": "delete"}) }
    Shortcut {
        sequence: "Escape"
        enabled: !window.typing && (window.showCheck || !!anchorNode || smartSlotEditMode)
        onActivated: if (window.showCheck) { window.showCheck = false; window.pendingExport = "" } else { smartSlotEditMode = false; smartSlotInspectionMode = false; window.run({"name": "clear_selection"}) }
    }



    // Shortcuts once owned by ProjectActions.qml. Preserve them after
    // eliminating the floating legacy project toolbar.
    Shortcut { sequence: StandardKey.Save; onActivated: { window.named(saveProjectDialog, "srscene"); saveProjectDialog.open() } }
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
            StudioSidebar { id: catalogSidebar }

            StudioWorkspace { id: workspace }

            AdvancedPanel { id: advancedPanelPart }
        }

        PagesBar { id: pagesBar }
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
