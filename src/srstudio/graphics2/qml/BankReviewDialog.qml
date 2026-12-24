import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Aprovar uma foto do banco.
Dialog {
    id: bankReviewConfirm
    required property var host
    modal: true
    title: "Confirmar imagem da embalagem"
    width: 440
    height: 410
    x: Math.max(0, (host.width - width) / 2)
    y: Math.max(0, (host.height - height) / 2)
    leftPadding: 20; rightPadding: 20
    background: CardBack { host: bankReviewConfirm.host }
    header: CardHead { host: bankReviewConfirm.host; text: bankReviewConfirm.title }
    footer: CardFoot { host: bankReviewConfirm.host; card: bankReviewConfirm; confirm: "Usar esta foto" }
    onAccepted: {
        if (!host.imageBankTargetProductId || !host.bankSelectedImage)
            return
        sceneBridge.attachProductImage(
            host.imageBankTargetProductId, host.imageBankTargetProductName,
            host.localSource(host.bankSelectedImage.image_path))
    }
    ColumnLayout {
        anchors.fill: parent
        spacing: 8
        Label {
            Layout.fillWidth: true
            text: "Produto: " + host.imageBankTargetProductName
            wrapMode: Text.WordWrap
            font.bold: true
            color: host.uiColor("#142D5B", "auto")
        }
        Image {
            Layout.fillWidth: true
            Layout.fillHeight: true
            fillMode: Image.PreserveAspectFit
            asynchronous: true
            source: host.localSource(host.bankSelectedImage ? host.bankSelectedImage.image_path : "")
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.WordWrap
            font.pixelSize: 11
            text: "Confira marca, sabor e tamanho. Ao confirmar, esta foto será salva para este código de produto e reutilizada nas próximas planilhas. Nenhuma outra foto será aprovada."
            color: host.uiColor("#7A4D0A", "auto")
        }
    }
}
