import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Aprovar várias fotos do banco.
Dialog {
    id: bankBatchConfirm
    required property var host
    modal: true
    title: "Revisar e confirmar imagens em lote"
    width: 530
    height: Math.min(560, host.height - 24)
    x: Math.max(0, (host.width - width) / 2)
    y: Math.max(0, (host.height - height) / 2)
    leftPadding: 20; rightPadding: 20
    background: CardBack { host: bankBatchConfirm.host }
    header: CardHead { host: bankBatchConfirm.host; text: bankBatchConfirm.title }
    footer: CardFoot { host: bankBatchConfirm.host; card: bankBatchConfirm; confirm: "Usar estas fotos" }
    onAccepted: {
        sceneBridge.attachProductImagesBatch(JSON.stringify(host.bankReviewQueue))
        host.bankReviewQueue = []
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
                    model: host.bankReviewQueue
                    delegate: Row {
                        required property var modelData
                        spacing: 8
                        Image {
                            width: 65; height: 70
                            source: host.localSource(modelData.image_path)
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
