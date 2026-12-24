import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Escolher o encarte: os tipos (Terça Verde, Limpeza...) ao lado e as miniaturas do tipo escolhido.
Item {
    id: picker
    objectName: "themePicker"
    required property var host
    property var themes: []
    property string current: ""
    property string title: ""
    property string group: ""
    readonly property string search: searchField.text
    readonly property var groups: {
        var found = []
        themes.forEach(function(item) {
            var last = found.length ? found[found.length - 1] : null
            if (last && last.name === item.group) last.count += 1
            else found.push({"name": item.group, "count": 1})
        })
        return found
    }
    readonly property var shown: {
        var words = plain(search).split(/\s+/).filter(function(word) { return word })
        return themes.filter(function(item) {
            if (!words.length) return item.group === picker.group
            var name = plain(item.group + " " + item.name + " " + item.tag)
            return words.every(function(word) { return name.indexOf(word) >= 0 })
        })
    }
    signal chosen(string id)
    signal back()

    function plain(text) { return String(text).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "") }
    function start(name, id) {
        title = name
        current = id
        searchField.text = ""
        var mine = themes.find(function(item) { return item.id === id })
        group = mine ? mine.group : groups.length ? groups[0].name : ""
        grid.positionViewAtBeginning()
    }
    function openGroup(name) {
        searchField.text = ""
        group = name
        grid.positionViewAtBeginning()
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 12
        RowLayout {
            Layout.fillWidth: true
            spacing: 12
            Push { objectName: "themeBack"; text: "Voltar"; implicitHeight: 34; font.bold: true; onClicked: picker.back() }
            Label {
                Layout.fillWidth: true
                text: picker.title
                elide: Text.ElideRight
                font.pixelSize: 18; font.bold: true
                color: picker.host.uiColor("#152033", "auto")
            }
            Field { id: searchField; objectName: "themeSearch"; Layout.preferredWidth: 240; implicitHeight: 34; placeholderText: "Buscar encarte" }
        }
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 16
            ListView {
                id: groupList
                objectName: "themeGroups"
                Layout.preferredWidth: 204
                Layout.fillHeight: true
                clip: true
                spacing: 3
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: SlimBar {}
                model: picker.groups
                delegate: Rectangle {
                    id: row
                    required property var modelData
                    readonly property bool chosen: modelData.name === picker.group && picker.search.trim() === ""
                    objectName: "themeGroup_" + modelData.name
                    width: groupList.width - 10
                    height: 40
                    radius: 9
                    color: chosen ? "#2C4BFA" : rowMouse.containsMouse ? picker.host.uiColor("#EFF3FF", "auto") : "transparent"
                    Label {
                        anchors { left: parent.left; right: total.left; leftMargin: 12; rightMargin: 6; verticalCenter: parent.verticalCenter }
                        text: row.modelData.name
                        elide: Text.ElideRight
                        font.pixelSize: 13; font.bold: true
                        color: row.chosen ? "#FFFFFF" : picker.host.uiColor("#152033", "auto")
                    }
                    Label {
                        id: total
                        anchors { right: parent.right; rightMargin: 12; verticalCenter: parent.verticalCenter }
                        text: row.modelData.count
                        font.pixelSize: 12
                        color: row.chosen ? "#FFFFFF" : picker.host.uiColor("#64748B", "auto")
                    }
                    MouseArea { id: rowMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: picker.openGroup(row.modelData.name) }
                }
            }
            Item {
                Layout.fillWidth: true
                Layout.fillHeight: true
                GridView {
                    id: grid
                    objectName: "themeGrid"
                    readonly property int columns: Math.max(2, Math.floor(width / 178))
                    anchors.fill: parent
                    clip: true
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: SlimBar {}
                    cellWidth: Math.floor((width - 10) / columns)
                    cellHeight: Math.round((cellWidth - 22) * 1.25) + 68
                    model: picker.shown
                    delegate: Item {
                        id: cell
                        required property var modelData
                        readonly property bool chosen: modelData.id === picker.current
                        width: grid.cellWidth
                        height: grid.cellHeight
                        Rectangle {
                            objectName: "theme_" + cell.modelData.id
                            anchors { fill: parent; rightMargin: 10; bottomMargin: 10 }
                            radius: 11
                            color: cellMouse.containsMouse ? picker.host.uiColor("#EFF3FF", "auto") : "transparent"
                            border.width: cell.chosen ? 2 : cellMouse.containsMouse ? 1 : 0
                            border.color: "#2C4BFA"
                            ThemePicture { id: art; x: 6; y: 6; width: parent.width - 12; height: width * 1.25; theme: cell.modelData }
                            Label {
                                id: name
                                anchors { top: art.bottom; topMargin: 5 }
                                x: 8; width: parent.width - 16
                                text: cell.modelData.name
                                elide: Text.ElideRight
                                font.pixelSize: 12; font.bold: true
                                color: picker.host.uiColor("#152033", "auto")
                            }
                            Label {
                                anchors { top: name.bottom; topMargin: 1 }
                                x: 8; width: parent.width - 16
                                text: (picker.search.trim() ? cell.modelData.group + " · " : "") + cell.modelData.tag + (cell.chosen ? " · em uso" : "")
                                elide: Text.ElideRight
                                font.pixelSize: 11
                                color: cell.chosen ? picker.host.uiColor("#284F8F", "auto") : picker.host.uiColor("#64748B", "auto")
                            }
                            MouseArea { id: cellMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: picker.chosen(cell.modelData.id) }
                            ToolTip.visible: cellMouse.containsMouse && name.truncated
                            ToolTip.delay: 500
                            ToolTip.text: cell.modelData.name
                        }
                    }
                }
                Label {
                    objectName: "themeEmpty"
                    visible: !picker.shown.length
                    width: parent.width
                    wrapMode: Text.WordWrap
                    text: "Nenhum encarte com esse nome. Tente outra palavra ou escolha um tipo ao lado."
                    color: picker.host.uiColor("#64748B", "auto")
                }
            }
        }
    }
}
