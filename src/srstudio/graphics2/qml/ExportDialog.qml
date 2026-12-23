import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Exportar: formato, páginas e qualidade.
Dialog {
    id: exportDialog
    required property var host
    objectName: "exportDialog"
    modal: true
    anchors.centerIn: parent
    width: 600
    padding: 20
    background: Rectangle { radius: 14; color: host.uiColor("#FFFFFF", "auto"); border.color: host.uiColor("#CFD9EA", "border") }
    readonly property int pageCount: (host.scene.pages || []).length
    readonly property bool imagePages: host.exportFormat === "jpg" || host.exportFormat === "png"
    contentItem: ColumnLayout {
        spacing: 12
        RowLayout {
            Layout.fillWidth: true
            Label { Layout.fillWidth: true; text: "Exportar encarte"; font.pixelSize: 19; font.bold: true; color: host.uiColor("#152033", "auto") }
            ToolButton { text: "✕"; onClicked: exportDialog.close() }
        }
        Label { text: "Formato"; font.bold: true; font.pixelSize: 12; color: host.uiColor("#425072", "auto") }
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            ChoiceCard { host: exportDialog.host; host: host; objectName: "exportJpg"; title: "JPG"; detail: "Leve, para WhatsApp"; chosen: host.exportFormat === "jpg"; onClicked: host.exportFormat = "jpg" }
            ChoiceCard { host: exportDialog.host; host: host; objectName: "exportPngChoice"; title: "PNG"; detail: "Sem perda nenhuma"; chosen: host.exportFormat === "png"; onClicked: host.exportFormat = "png" }
            ChoiceCard { host: exportDialog.host; host: host; objectName: "exportPdfChoice"; title: "PDF"; detail: "Para imprimir"; chosen: host.exportFormat === "pdf"; onClicked: host.exportFormat = "pdf" }
            ChoiceCard { host: exportDialog.host; host: host; objectName: "exportTvChoice"; title: "TV"; detail: "Painel da loja"; chosen: host.exportFormat === "tv"; onClicked: host.exportFormat = "tv" }
            ChoiceCard { host: exportDialog.host; host: host; objectName: "exportVideoChoice"; title: "Vídeo"; detail: "Encarte animado"; tone: "#DB2777"; chosen: host.exportFormat === "video"; onClicked: host.exportFormat = "video" }
        }
        RowLayout {
            Layout.fillWidth: true
            visible: host.exportFormat === "video"
            spacing: 8
            ChoiceCard { host: exportDialog.host; host: host; objectName: "videoStatus"; title: "Status e Reels"; detail: "Em pé, tela cheia no celular"; tone: "#DB2777"; chosen: host.videoFormat === "status"; onClicked: host.videoFormat = "status" }
            ChoiceCard { host: exportDialog.host; host: host; objectName: "videoFeed"; title: "Feed e grupos"; detail: "No formato do encarte"; tone: "#DB2777"; chosen: host.videoFormat === "feed"; onClicked: host.videoFormat = "feed" }
        }
        RowLayout {
            Layout.fillWidth: true
            visible: host.exportFormat === "tv"
            spacing: 8
            ChoiceCard { host: exportDialog.host; host: host; objectName: "tvWall"; title: "Painel normal"; detail: "3 TVs, imagem parada"; chosen: host.tvMode === "painel"; onClicked: host.tvMode = "painel" }
            ChoiceCard { host: exportDialog.host; host: host; objectName: "tvWallVideo"; title: "Painel animado"; detail: "3 TVs, vídeo"; tone: "#DB2777"; chosen: host.tvMode === "animado"; onClicked: host.tvMode = "animado" }
            ChoiceCard { host: exportDialog.host; host: host; objectName: "tvSingle"; title: "Uma TV"; detail: "Telas que trocam sozinhas"; chosen: host.tvMode === "uma"; onClicked: host.tvMode = "uma" }
        }
        RowLayout {
            Layout.fillWidth: true
            visible: host.exportFormat === "tv" && host.tvMode !== "uma"
            spacing: 10
            Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                font.pixelSize: 13
                color: host.uiColor("#152033", "auto")
                text: !host.wallLayoutName ? "Layout, destaques e animação são escolhidos na aba TV."
                      : "Layout: " + host.wallLayoutName + (host.tvMode === "animado" ? ". Animação: " + host.wallStyleName : "")
            }
            LifeButton { host: exportDialog.host; host: host
                objectName: "openTvStudio"
                icon: "tv"; tone: "#DC2626"; toneEnd: "#F97316"
                label: host.tvMode === "animado" ? "Ver e trocar a animação" : "Montar na aba TV"
                onClicked: { exportDialog.close(); host.studioSection = 9 }
            }
        }
        Label { visible: exportDialog.imagePages; text: "Páginas"; font.bold: true; font.pixelSize: 12; color: host.uiColor("#425072", "auto") }
        RowLayout {
            Layout.fillWidth: true
            visible: exportDialog.imagePages
            spacing: 8
            ChoiceCard { host: exportDialog.host; host: host; objectName: "exportAllChoice"; title: exportDialog.pageCount === 1 ? "Todas (1 página)" : "Todas (" + exportDialog.pageCount + " páginas)"; detail: "Um arquivo por página, em uma pasta nova"; chosen: host.exportAll; onClicked: host.exportAll = true }
            ChoiceCard { host: exportDialog.host; host: host; objectName: "exportOneChoice"; title: "Só a página aberta"; detail: "Você escolhe o nome"; chosen: !host.exportAll; onClicked: host.exportAll = false }
        }
        Label { visible: exportDialog.imagePages; text: "Qualidade"; font.bold: true; font.pixelSize: 12; color: host.uiColor("#425072", "auto") }
        RowLayout {
            Layout.fillWidth: true
            visible: exportDialog.imagePages
            spacing: 8
            ChoiceCard { host: exportDialog.host; host: host; title: "Redes sociais"; detail: "Arquivo pequeno"; chosen: host.exportQuality === "social"; onClicked: host.exportQuality = "social" }
            ChoiceCard { host: exportDialog.host; host: host; title: "Alta"; detail: "Recomendada"; chosen: host.exportQuality === "alta"; onClicked: host.exportQuality = "alta" }
            ChoiceCard { host: exportDialog.host; host: host; objectName: "exportMaxChoice"; title: "Máxima"; detail: "Cartaz e impressão grande"; chosen: host.exportQuality === "maxima"; onClicked: host.exportQuality = "maxima" }
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            font.pixelSize: 12
            color: host.uiColor("#5B6E96", "auto")
            text: host.exportFormat === "pdf" ? "Todas as páginas em um arquivo só, em 600 dpi."
                  : host.exportFormat === "video" ? "Os produtos entram um a um, o preço bate na tela e o selo pulsa. Todas as páginas em um vídeo só, sem som."
                  : host.exportFormat === "tv" && host.tvMode === "painel" ? "Uma imagem PNG de 5760 × 1080 por tela, com até 11 produtos. A primeira TV leva a arte e o destaque."
                  : host.exportFormat === "tv" && host.tvMode === "animado" ? "Vídeo MP4 em 4K, sem som, que repete sem emenda. No computador ele aparece espremido; no painel das 3 TVs fica na proporção certa."
                  : host.exportFormat === "tv" ? "Cada tela leva até 5 produtos, com letra grande. Sai em imagens, para o pen drive, e em uma apresentação que troca sozinha."
                  : "Cada página sai com " + host.exportSize() + (host.exportQuality === "maxima" ? ". Demora mais para gerar." : ".")
        }
        LifeButton { host: exportDialog.host; host: host
            objectName: "exportGoButton"
            Layout.fillWidth: true
            implicitHeight: 40
            icon: "exportar"; tone: "#EA580C"; toneEnd: "#F59E0B"
            enabled: !sceneBridge.busy
            label: host.exportFormat === "tv" && host.tvMode === "animado" ? "Escolher onde salvar e gerar o vídeo" : host.exportFormat === "tv" ? "Escolher a pasta e gerar as telas" : host.exportFormat === "video" ? "Escolher onde salvar e gerar o vídeo" : host.exportFormat === "pdf" || !host.exportAll ? "Escolher onde salvar" : "Escolher a pasta e exportar"
            onClicked: {
                if (typeof sceneBridge.saveExportChoice === "function")
                    sceneBridge.saveExportChoice(JSON.stringify({"format": host.exportFormat, "all": host.exportAll, "quality": host.exportQuality, "tv": host.tvMode}))
                exportDialog.close()
                host.startExport(host.exportFormat)
            }
        }
        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: host.uiColor("#E2E8F5", "border") }
        LifeButton { host: exportDialog.host; host: host
            objectName: "shareAppButton"
            Layout.fillWidth: true
            implicitHeight: 40
            icon: "celular"; tone: "#2C4BFA"; toneEnd: "#7C3AED"
            enabled: !sceneBridge.busy
            label: (host.exportAll || !exportDialog.imagePages) && exportDialog.pageCount > 1
                   ? "Compartilhar com o app (" + exportDialog.pageCount + " páginas)" : "Compartilhar com o app"
            onClicked: {
                if (!exportDialog.imagePages)
                    host.exportAll = true
                exportDialog.close()
                host.startExport("app")
            }
        }
        Label {
            Layout.fillWidth: true
            horizontalAlignment: Text.AlignHCenter
            wrapMode: Text.WordWrap
            font.pixelSize: 11
            color: host.uiColor("#5B6E96", "auto")
            text: "Aparece no celular em Encartes, pronto para WhatsApp e redes."
        }
    }
}
