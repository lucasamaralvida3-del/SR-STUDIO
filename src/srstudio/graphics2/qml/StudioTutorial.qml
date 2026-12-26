import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Tutorial do Estúdio: escurece a tela, acende uma parte por vez e explica no cartão ao lado.
Popup {
    id: tour
    objectName: "studioTutorial"
    required property var host
    property int index: 0
    property bool forced: false  // aberto pela Ajuda
    property int sectionBefore: 0
    property bool reviewBefore: false
    property rect spot: Qt.rect(0, 0, 0, 0)
    signal finished()

    // Primeiro o caminho do encarte, do começo ao fim; depois as ferramentas de cada aba.
    readonly property var steps: [
        {"id": "ola", "art": "boas-vindas", "tone": "#2C4BFA", "title": "Este é o Estúdio de Encartes", "text": "Aqui a planilha vira encarte pronto para divulgar.",
         "tips": ["Clique em Próximo ou use as setas do teclado", "Pode pular agora e ver depois, em Ajuda"]},
        {"id": "planilha", "art": "planilha", "tone": "#2C4BFA", "target": "catalogSidebar", "section": 0, "title": "1. Traga a planilha", "text": "Os produtos aparecem nesta lista, com preço e foto.",
         "tips": ["A planilha aberta no SR Studio já vem junto", "Para trazer outra, abra a aba Projeto e clique em Importar", "Verde está no encarte; laranja ainda não está"]},
        {"id": "gerar", "art": "gerar", "tone": "#7C3AED", "target": "autoAssembleButton", "section": 0, "title": "2. Gere o encarte", "text": "Clique em Montar automaticamente. As páginas saem prontas.",
         "tips": ["Em Trocar encarte, escolha o tipo e depois a miniatura", "Confira a cidade e a data", "Clique em Montar encarte"]},
        {"id": "categoria", "art": "categoria", "tone": "#0D9488", "target": "autoCategoryChoice", "section": 0, "title": "3. Separe por categoria", "text": "Cada setor fica nas suas próprias páginas.",
         "tips": ["Marque esta caixinha antes de montar", "Cesta básica, higiene, limpeza e bebidas não se misturam", "Planilha com vários enunciados: marque na janela Montar encarte"]},
        {"id": "ajustar", "art": "ajustar", "tone": "#0EA5A4", "target": "pageViewport", "title": "4. Ajuste na página", "text": "Clique em um produto para mudar a foto, o nome ou o preço.",
         "tips": ["Arraste para trocar de lugar", "Clique duas vezes na foto para recortar ou corrigir", "Traga produtos da lista arrastando até a página", "Errou? Ctrl+Z desfaz"]},
        {"id": "paginas", "art": "paginas", "tone": "#4F46E5", "target": "pagesBar", "title": "5. Veja as páginas", "text": "Todas as páginas do encarte ficam aqui embaixo.",
         "tips": ["Clique em uma para abrir", "Use o + para criar outra página", "O zoom fica no canto direito"]},
        {"id": "conferir", "art": "conferir", "tone": "#16A34A", "target": "checkButton", "title": "6. Confira", "text": "Compara o encarte com a planilha antes de divulgar.",
         "tips": ["Mostra preço diferente e produto sem foto", "O número vermelho diz quantos erros faltam"]},
        {"id": "exportar", "art": "exportar", "tone": "#EA580C", "target": "exportButton", "title": "7. Exporte", "text": "Clique em Exportar e siga a ordem da janela.",
         "tips": ["Formato: JPG para WhatsApp, PDF para imprimir", "Páginas: todas ou só a que está aberta", "Clique no botão laranja e escolha a pasta", "Compartilhar com o app manda direto para o celular"]},
        {"id": "mudou", "art": "mudou", "tone": "#0F9D63", "target": "updatePricesButton", "title": "Planilha mudou", "text": "Atualiza os preços de um encarte que já está pronto.",
         "tips": ["Escolha a planilha nova", "Veja o que mudou e confirme"]},
        {"id": "pedir", "art": "pedir", "tone": "#DB2777", "target": "talkButton", "title": "Pedir", "text": "Escreva ou fale o que quer mudar no encarte.",
         "tips": ["O atalho é Ctrl+K", "Se não gostar, Ctrl+Z desfaz"]},
        {"id": "layouts", "art": "layouts", "tone": "#0D9488", "target": "catalogSidebar", "section": 2, "title": "Layouts", "text": "Troca a arrumação da página sem perder os produtos.",
         "tips": ["Escolha pela miniatura", "Os produtos e o fundo continuam os mesmos"]},
        {"id": "fundos", "art": "fundos", "tone": "#16A34A", "target": "catalogSidebar", "section": 6, "title": "Fundos", "text": "Muda o visual do encarte e a validade da oferta.",
         "tips": ["Escreva a data nova para mudar em todas as páginas", "Clique em uma campanha para trocar o visual"]},
        {"id": "texto", "art": "texto", "tone": "#EA6A0C", "target": "catalogSidebar", "section": 4, "title": "Texto", "text": "Frases prontas, letras e formas para chamar atenção.",
         "tips": ["Clique em uma frase para colocar na página", "Clique duas vezes no texto para escrever"]},
        {"id": "projeto", "art": "projeto", "tone": "#D08700", "target": "catalogSidebar", "section": 8, "title": "Projeto", "text": "Salve o encarte e continue outro dia.",
         "tips": ["Salvar guarda tudo em um arquivo (Ctrl+S)", "Abrir encarte salvo continua de onde parou", "Também importa outra planilha"]},
        {"id": "tv", "art": "tv", "tone": "#DC2626", "target": "rail_9", "section": 0, "title": "TV", "text": "Transforma o encarte em telas para as TVs da loja.",
         "tips": ["Painel das 3 TVs ou uma TV só", "Imagem parada ou vídeo animado"]},
        {"id": "ajuda", "art": "ajuda", "tone": "#2C4BFA", "target": "helpButton", "section": 0, "title": "Precisou de ajuda?", "text": "Clique em Ajuda para ver o passo a passo ou este tutorial de novo.",
         "tips": ["Cada botão conta o que faz: é só parar o mouse em cima"]}
    ]
    readonly property var step: steps[index]
    readonly property bool lit: spot.width > 0
    readonly property color tone: step.tone

    parent: Overlay.overlay
    x: 0; y: 0
    width: parent ? parent.width : 0
    height: parent ? parent.height : 0
    padding: 0; margins: 0
    modal: true
    focus: true
    closePolicy: Popup.NoAutoClose
    background: null
    Overlay.modal: Item {}

    function start(byHand) {
        if (opened) return
        forced = byHand === true
        sectionBefore = host.studioSection
        reviewBefore = host.showProductImageReview
        host.showProductImageReview = false
        index = 0
        open()
        show()
    }
    function next() { if (index + 1 < steps.length) { index += 1; show() } else close() }
    function back() { if (index > 0) { index -= 1; show() } }
    function show() {
        if (step.section !== undefined) host.studioSection = step.section
        Qt.callLater(place)
    }
    function locate(item, name) {
        if (!item || !item.visible) return null
        if (item.objectName === name) return item
        for (var i = 0; i < item.children.length; ++i) {
            var found = locate(item.children[i], name)
            if (found) return found
        }
        return null
    }
    function place() {
        if (!visible) return
        var item = step.target ? locate(host.contentItem, step.target) : null
        if (!item || item.width < 1) { spot = Qt.rect(0, 0, 0, 0); return }
        var corner = item.mapToItem(contentItem, 0, 0), edge = item.width > 330 ? 0 : 6
        var left = Math.max(3, corner.x - edge), top = Math.max(3, corner.y - edge)
        spot = Qt.rect(left, top, Math.min(width - 3, corner.x + item.width + edge) - left, Math.min(height - 3, corner.y + item.height + edge) - top)
    }
    onWidthChanged: Qt.callLater(place)
    onHeightChanged: Qt.callLater(place)
    onClosed: { host.studioSection = sectionBefore; host.showProductImageReview = reviewBefore; finished() }
    // As abas mudam de largura com animação própria: o destaque acompanha.
    Timer { interval: 120; repeat: true; running: tour.visible; onTriggered: tour.place() }

    contentItem: Item {
        id: stage
        clip: true
        focus: true
        Keys.onPressed: function(event) {
            if (event.key === Qt.Key_Escape) tour.close()
            else if ([Qt.Key_Right, Qt.Key_Down, Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space].indexOf(event.key) >= 0) tour.next()
            else if ([Qt.Key_Left, Qt.Key_Up, Qt.Key_Backspace].indexOf(event.key) >= 0) tour.back()
            event.accepted = true
        }
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; hoverEnabled: true; onPressed: stage.forceActiveFocus(); onWheel: function(wheel) { wheel.accepted = true } }
        Rectangle { anchors.fill: parent; visible: !tour.lit; color: "#A808122C" }
        Rectangle {
            // Uma borda enorme em volta da parte acesa: o meio fica livre, com os cantos redondos.
            readonly property real reach: 4000
            visible: tour.lit
            x: tour.spot.x - reach; y: tour.spot.y - reach
            width: tour.spot.width + reach * 2; height: tour.spot.height + reach * 2
            radius: reach + 12
            color: "transparent"
            border.width: reach; border.color: "#A808122C"
        }
        Rectangle {
            visible: tour.lit
            x: tour.spot.x - 3; y: tour.spot.y - 3
            width: tour.spot.width + 6; height: tour.spot.height + 6
            radius: 14
            color: "transparent"
            border.width: 3; border.color: Qt.tint(tour.tone, "#4DFFFFFF")
        }
        Rectangle {
            // Setinha do cartão até a parte acesa.
            visible: tour.lit && !card.inside
            width: 22; height: 22; rotation: 45
            color: card.above ? card.color : tour.tone
            x: card.beside ? card.x - 9 : Math.max(card.x + 24, Math.min(card.x + card.width - 46, tour.spot.x + tour.spot.width / 2 - 11))
            y: card.beside ? Math.max(card.y + 24, Math.min(card.y + 110, tour.spot.y + tour.spot.height / 2 - 11)) : card.above ? card.y + card.height - 13 : card.y - 9
        }
        Rectangle {
            id: card
            objectName: "studioTutorialCard"
            readonly property bool beside: tour.lit && tour.spot.x + tour.spot.width + 26 + width <= stage.width - 8
            readonly property bool above: tour.lit && !beside && tour.spot.y - 26 - height >= 8
            readonly property bool below: tour.lit && !beside && !above && tour.spot.y + tour.spot.height + 26 + height <= stage.height - 8
            readonly property bool inside: !beside && !above && !below  // parte grande demais: o cartão fica no canto
            width: 440
            height: body.implicitHeight + 140
            radius: 18
            color: tour.host.uiColor("#FFFFFF", "auto")
            x: Math.round(!tour.lit || inside ? (!tour.lit || tour.spot.x < 200 ? (stage.width - width) / 2 : 12) : beside ? tour.spot.x + tour.spot.width + 26
                          : Math.max(12, Math.min(stage.width - width - 12, tour.spot.x + tour.spot.width / 2 - width / 2)))
            y: Math.round(!tour.lit || inside ? (stage.height - height) / 2 : beside ? Math.max(12, Math.min(stage.height - height - 12, tour.spot.y + Math.min(tour.spot.height / 2, 200) - 80))
                          : above ? tour.spot.y - 26 - height : tour.spot.y + tour.spot.height + 26)
            Image {
                id: art
                objectName: "studioTutorialArt"
                width: parent.width; height: 140
                source: "tutorial/" + tour.step.art + ".webp"
                fillMode: Image.PreserveAspectCrop
                smooth: true; mipmap: true
            }
            ColumnLayout {
                id: body
                anchors { left: parent.left; right: parent.right; top: art.bottom; leftMargin: 24; rightMargin: 24 }
                spacing: 7
                Label {
                    Layout.fillWidth: true; Layout.topMargin: 16
                    text: tour.step.title; wrapMode: Text.WordWrap
                    font.pixelSize: 23; font.bold: true
                    color: tour.host.uiColor("#152033", "auto")
                }
                Label {
                    Layout.fillWidth: true; Layout.bottomMargin: 4
                    text: tour.step.text; wrapMode: Text.WordWrap
                    font.pixelSize: 15
                    color: tour.host.uiColor("#152033", "auto")
                }
                Repeater {
                    model: tour.step.tips
                    delegate: RowLayout {
                        required property string modelData
                        Layout.fillWidth: true
                        spacing: 10
                        Rectangle { Layout.alignment: Qt.AlignTop; Layout.topMargin: 6; Layout.preferredWidth: 8; Layout.preferredHeight: 8; radius: 4; color: tour.tone }
                        Label { Layout.fillWidth: true; text: parent.modelData; wrapMode: Text.WordWrap; font.pixelSize: 14; color: tour.host.uiColor("#425072", "auto") }
                    }
                }
                RowLayout {
                    Layout.fillWidth: true; Layout.topMargin: 12; Layout.bottomMargin: 20
                    spacing: 8
                    Push { objectName: "studioTutorialSkip"; visible: tour.index + 1 < tour.steps.length; text: "Pular"; focusPolicy: Qt.NoFocus; implicitHeight: 36; onClicked: tour.close() }
                    Label { Layout.fillWidth: true; Layout.leftMargin: 4; text: (tour.index + 1) + " de " + tour.steps.length; font.pixelSize: 12; color: tour.host.uiColor("#5B6E96", "auto") }
                    Push { objectName: "studioTutorialBack"; visible: tour.index > 0; text: "Voltar"; focusPolicy: Qt.NoFocus; implicitHeight: 36; onClicked: tour.back() }
                    Push {
                        objectName: "studioTutorialNext"; highlighted: true; font.bold: true; focusPolicy: Qt.NoFocus
                        implicitHeight: 36; implicitWidth: Math.max(96, implicitContentWidth + 30)
                        text: tour.index + 1 < tour.steps.length ? "Próximo" : "Começar a usar"
                        onClicked: tour.next()
                    }
                }
            }
        }
    }
}
