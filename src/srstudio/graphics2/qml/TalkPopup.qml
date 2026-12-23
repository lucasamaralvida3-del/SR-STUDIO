import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Pedir por escrito.
Popup {
    id: talkPopup
    required property var host
    property alias talkField: talkField
    objectName: "talkPopup"
    width: Math.min(640, host.width - 60)
    x: (host.width - width) / 2
    y: host.height - height - 150
    padding: 16
    closePolicy: Popup.CloseOnEscape
    background: Rectangle { radius: 16; color: host.uiColor("#FFFFFF", "auto"); border.width: 1; border.color: host.uiColor("#E3C6E8", "border") }
    contentItem: ColumnLayout {
        spacing: 10
        RowLayout {
            Layout.fillWidth: true
            Label { Layout.fillWidth: true; text: "O que você quer mudar?"; font.pixelSize: 16; font.bold: true; color: host.uiColor("#152033", "auto") }
            ToolButton { text: "✕"; onClicked: talkPopup.close() }
        }
        Repeater {
            model: host.talkLines
            delegate: RowLayout {
                required property var modelData
                required property int index
                Layout.fillWidth: true
                spacing: 8
                opacity: index < 3 ? 1 : .55
                Rectangle { Layout.preferredWidth: 8; Layout.preferredHeight: 8; radius: 4; color: modelData.ok ? "#0F9D63" : "#D97706" }
                Label { Layout.fillWidth: true; text: modelData.text; wrapMode: Text.WordWrap; font.pixelSize: 13; color: host.uiColor("#152033", "auto") }
            }
        }
        Flow {
            Layout.fillWidth: true
            visible: host.talkChoices.length > 0
            spacing: 6
            Repeater {
                model: host.talkChoices
                delegate: Button {
                    required property var modelData
                    text: modelData.label
                    onClicked: {
                        var picked = Object.assign({}, host.talkPicked)
                        picked[modelData.key] = modelData.id
                        host.sendTalk(modelData.request, picked)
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
                onAccepted: host.sendTalk(text, {})
            }
            Button {
                visible: sceneBridge.canDictate === true
                implicitHeight: 40
                text: "Falar"
                ToolTip.visible: hovered; ToolTip.text: "Abre o ditado do Windows"
                onClicked: { talkField.forceActiveFocus(); sceneBridge.startDictation() }
            }
            LifeButton { host: talkPopup.host; host: host; implicitHeight: 40; label: "Fazer"; tone: "#DB2777"; toneEnd: "#9333EA"; onClicked: host.sendTalk(talkField.text, {}) }
        }
        Flow {
            Layout.fillWidth: true
            visible: !host.talkLines.length
            spacing: 6
            Repeater {
                model: ["tira o fígado", "picanha a 49,90", "troca a costela pela maminha", "muda o fundo para natal", "desfazer"]
                delegate: Rectangle {
                    required property string modelData
                    width: exampleText.implicitWidth + 20; height: 26; radius: 13
                    color: host.uiColor("#FBEFF8", "auto")
                    Label { id: exampleText; anchors.centerIn: parent; text: parent.modelData; font.pixelSize: 11; color: host.uiColor("#86198F", "auto") }
                    MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: { talkField.text = parent.modelData; talkField.forceActiveFocus() } }
                }
            }
        }
    }
}
