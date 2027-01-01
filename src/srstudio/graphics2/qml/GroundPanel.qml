import QtQuick
import QtQuick.Controls
import QtQuick.Controls.Basic as Basic  // o desenho próprio do Windows ignora o fundo pedido: letra branca em caixa branca
import QtQuick.Layouts
import QtQuick.Window
import QtQuick.Dialogs

// Aba Fundo: encarte, cidade, data e fundo da página.
// Peça do GraphicsEditor.qml: usa o que a janela oferece (window, scene, sceneBridge).
ScrollView {
    // Usados pelo resto do Estúdio.
    property alias campaignCampaignChoice: campaignCampaignChoice
    Layout.fillHeight: true; Layout.fillWidth: true
    id: groundScroll
    visible: studioSection === 6; clip: true
    contentWidth: availableWidth
    ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
    ScrollBar.vertical: SlimBar { parent: groundScroll; anchors.right: parent.right; height: groundScroll.height }
    ColumnLayout {
        width: Math.max(235, groundScroll.availableWidth - 12); spacing: 12
        FlyerLook { id: flyerLook; host: window; Layout.fillWidth: true }
        Rectangle { visible: flyerLook.visible; Layout.fillWidth: true; height: 1; color: window.uiColor("#E5EAF4", "auto") }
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
            Choice {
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
        Choice {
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
            Choice {
                id: campaignDateMode
                Layout.fillWidth: true
                model: ["Automática · planilha", "Manual"]
            }
            Label {
                text: "Uma data única e válida na planilha é necessária para preenchimento automático."
                Layout.fillWidth: true; wrapMode: Text.WordWrap; color: window.uiColor("#64748B", "auto")
            }
            Field {
                id: campaignManualDate
                Layout.fillWidth: true; placeholderText: "DD/MM/AAAA"
                visible: campaignDateMode.currentIndex === 1
                inputMask: "99/99/9999"
            }
            Push {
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
