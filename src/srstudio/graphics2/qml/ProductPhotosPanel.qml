import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic  // o desenho próprio do Windows ignora o fundo pedido: letra branca em caixa branca
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

// Aba Produtos, conferência das fotos: qual produto está com qual imagem.
// Peça do GraphicsEditor.qml: usa o que a janela oferece (window, scene, sceneBridge).
ColumnLayout {
    // Usados pelo resto do Estúdio.
    property alias imageBankTargetCombo: imageBankTargetCombo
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
        Field {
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
    Choice {
        Layout.fillWidth: true
        model: ["Todos", "Aprovadas", "Pendentes", "Vinculadas"]
        onActivated: imageBankStatus = currentText
    }
    Label {
        Layout.fillWidth: true
        text: "Escolha um produto da planilha para revisar as fotos:"
        font.pixelSize: 10; color: window.uiColor("#64748B", "auto")
    }
    Choice {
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
    Push {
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
                    Push {
                        text: "Conferir e vincular"
                        Layout.fillWidth: true
                        font.pixelSize: 10
                        enabled: !!imageBankTargetProductId
                        onClicked: {
                            bankSelectedImage = modelData
                            bankReviewConfirm.open()
                        }
                    }
                    Push {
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
    Push {
        Layout.fillWidth: true
        text: bankDownloadStarted ? "Recuperando acervo..." : "Baixar acervo histórico verificado (36 MB)"
        enabled: !bankDownloadStarted
        onClicked: {
            bankDownloadStarted = true
            sceneBridge.downloadHistoricalReviewBank()
        }
    }
    Push {
        Layout.fillWidth: true
        text: "Importar ZIP histórico já baixado"
        onClicked: historicalReviewZipDialog.open()
    }
    RowLayout {
        Layout.fillWidth: true
        Push {
            Layout.fillWidth: true
            text: "Abrir pasta do Banco SR"
            onClicked: sceneBridge.openImageBankFolder()
        }
        Push {
            text: "Atualizar"
            onClicked: refreshImageBank()
        }
    }
}
