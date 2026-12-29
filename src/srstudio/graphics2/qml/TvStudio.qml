import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Aba TV: monta o painel das 3 TVs. Em cima, a prévia tocando; embaixo, os estilos,
// as telas com as ofertas no lugar em que aparecem e os ajustes da animação.
Rectangle {
    id: studio
    objectName: "tvStudio"
    required property var host
    property var desk: ({"options": {}, "screens": [], "hidden": [], "styles": [], "choices": {}, "accents": [], "total": 0})
    property var info: ({"seconds": 0, "chapters": [], "screens": 0})
    property string mode: "animado"
    property int screen: 0
    property bool playing: false
    property real now: 0
    property int serial: 0
    property var thumbs: ({})
    property string shelf: "layouts"
    property bool showAll: false  // trocou o layout: a prévia vai para a hora em que todas as ofertas aparecem
    property var layouts: []
    property var styles: []  // não muda: a lista não pisca a cada escolha
    property var choices: ({})
    property var accents: []
    property var photos: []
    property var specials: []
    property var scenes: []
    property string wanted: ""  // trecho para onde a prévia vai quando um efeito é ligado
    readonly property int lit: specials.filter(function(s) { return !!studio.options[s.id] }).length + (studio.options.scene ? 1 : 0)
    function special(key, value, chapter) {
        wanted = value ? chapter : ""
        setOne(key, value)
        if (mode !== "animado") showMode("animado")
    }
    property string shownDesk: ""  // o último retrato recebido: igual não redesenha nada
    property bool waiting: false  // mudou no meio de um arrasto: atualiza quando soltar
    property int chapterNow: -1
    readonly property string chapterName: chapterNow >= 0 && chapterNow < (info.chapters || []).length ? info.chapters[chapterNow].label : ""
    readonly property bool minimized: host.visibility === Window.Minimized
    property string problem: ""
    property string picked: ""
    property string dragged: ""
    property point dragAt: Qt.point(0, 0)
    property bool seams: true
    property bool big: false
    property bool pieces: false
    readonly property var options: desk.options || ({})
    readonly property bool empty: !(desk.screens || []).length
    readonly property var style: styles.find(function(s) { return s.id === studio.options.style }) || ({})
    readonly property var pickedItem: findItem(picked)
    readonly property bool customized: ["transition", "entrance", "turns", "giant", "effect", "accent"].some(function(k) { return !!options[k] })
    readonly property color tone: "#DC2626"
    readonly property string frame: "image://tvpanel/frame/" + serial

    color: host.uiColor("#F1F4FB", "auto")
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onWheel: function(wheel) { wheel.accepted = true } }

    // ---- Dados -----------------------------------------------------------------
    function ink(value) { return host.uiColor(value, "auto") }
    function findItem(key) {
        var found = null
        ;(desk.screens || []).forEach(function(s, number) {
            s.items.forEach(function(item) { if (item.key === key) found = Object.assign({"screen": number}, item) })
        })
        return found
    }
    function reload() {
        // Arrastando: refazer a lista agora tiraria a oferta da mão da pessoa.
        if (dragged !== "") { waiting = true; return }
        waiting = false
        var raw = sceneBridge.tvDeskJson()
        if (raw !== shownDesk) {
            var next = null
            try { next = JSON.parse(raw) } catch (error) { return }
            shownDesk = raw
            if (!styles.length) { styles = next.styles; layouts = next.layouts; choices = next.choices; accents = next.accents; photos = next.photos; specials = next.specials; scenes = next.scenes }
            var place = wallView.contentY, same = next.screens.length === desk.screens.length
            desk = next
            if (!same) {
                wallView.forceLayout()
                wallView.contentY = Math.max(0, Math.min(place, wallView.contentHeight - wallView.height))
            }
            if (screen >= desk.screens.length) screen = Math.max(0, desk.screens.length - 1)
            if (picked !== "" && !findItem(picked)) picked = ""
        }
        if (empty) { if (playing) play(false) } else sceneBridge.tvLoad()
    }
    function enter() {
        sceneBridge.tvOpen()
        sceneBridge.tvShelf(shelf)
        reload()
        if (!empty && !desk.started) {
            // Encarte novo: começa com o estilo e o ritmo do painel anterior.
            var last = {}
            try { last = JSON.parse(sceneBridge.tvLastJson || "{}") } catch (error) { }
            if (last.style && last.style !== options.style) set(last)
        }
        sceneBridge.tvShow(mode, screen)
        play(mode === "animado")
    }
    function play(on) {
        playing = on && !sceneBridge.busy
        sceneBridge.tvPlay(playing)
    }
    function act(command) {
        var result = host.run(command)
        problem = result.ok ? "" : String(result.message || "")
        return result.ok
    }
    function set(values) {
        if (act({"name": "tv_set", "values": values})) remember.restart()
    }
    function setOne(key, value) { var values = {}; values[key] = value; set(values) }
    function showMode(value) {
        mode = value
        if (value === "normal") shelf = "layouts"
        sceneBridge.tvShow(mode, screen)
        play(value === "animado")
    }
    function showScreen(number) {
        screen = number
        if (mode === "normal") { sceneBridge.tvShow(mode, screen); return }
        var found = (info.chapters || []).find(function(c) { return c.screen === number && c.kind !== "abertura" })
        if (found) seek(found.start)
    }
    function seek(seconds) { moveTo(seconds); sceneBridge.tvSeek(seconds) }
    function moveTo(seconds) {
        now = seconds
        var list = info.chapters || [], at = chapterNow
        if (at >= 0 && at < list.length && seconds >= list[at].start && seconds < list[at].start + list[at].seconds) return
        chapterNow = list.findIndex(function(c) { return seconds >= c.start && seconds < c.start + c.seconds })
    }
    function clock(seconds) {
        var whole = Math.round(seconds)
        return Math.floor(whole / 60) + ":" + ("0" + whole % 60).slice(-2)
    }
    function exportNow() {
        play(false)
        host.exportFormat = "tv"
        host.tvMode = mode === "animado" ? "animado" : "painel"
        host.refreshCheck()
        if (host.checkRows.length) checks.open()
        else { host.pendingExport = "tv"; host.continueExport() }
    }
    function dropAt(x, y) {
        // Solta em cima de outra oferta: troca. Solta em um espaço de outra tela: vai para lá.
        var key = dragged
        dragged = ""
        if (waiting) later.restart()
        var view = wallView.mapFromItem(studio, x, y)
        var inside = view.x >= 0 && view.y >= 0 && view.x <= wallView.width && view.y <= wallView.height
        for (var n = 0; inside && n < desk.screens.length; ++n) {
            var wall = wallView.itemAtIndex(n)
            if (!wall) continue
            var at = wall.map.mapFromItem(studio, x, y)
            if (at.x < 0 || at.y < 0 || at.x > wall.map.width || at.y > wall.map.height) continue
            var px = at.x / wall.map.width, py = at.y / wall.map.height
            var other = desk.screens[n].items.find(function(i) { return px >= i.x && px <= i.x + i.w && py >= i.y && py <= i.y + i.h })
            if (other && other.key !== key) act({"name": "tv_swap", "key": key, "other": other.key})
            else if (!other) act({"name": "tv_move", "key": key, "screen": n})
            return
        }
        var bin = outside.mapFromItem(studio, x, y)
        if (bin.x >= 0 && bin.y >= 0 && bin.x <= outside.width && bin.y <= outside.height) act({"name": "tv_hide", "key": key})
    }

    property bool alive: false
    onVisibleChanged: {
        if (!alive)
            return
        if (visible) {
            enter()
        } else {
            playing = false
            sceneBridge.tvHide()
        }
    }
    Component.onCompleted: { alive = true; if (visible) enter() }
    onShelfChanged: if (alive) sceneBridge.tvShelf(shelf)
    onMinimizedChanged: sceneBridge.tvPlay(playing && !minimized)  // ninguém está vendo: não gasta o computador
    Timer { id: later; interval: 30; onTriggered: if (studio.visible) studio.reload() }
    Timer {
        id: remember
        interval: 400
        onTriggered: {
            var keep = {}
            ;["layout", "photo", "style", "pace", "who", "transition", "entrance", "turns", "giant", "effect", "accent", "scene", "leap", "alive", "duel", "cart", "brand", "brand_text"].forEach(function(k) { keep[k] = studio.options[k] })
            sceneBridge.saveTvOptions(JSON.stringify(keep))
        }
    }
    Connections {
        target: sceneBridge
        enabled: studio.visible
        function onTvChanged() { later.restart() }
        function onStatusChanged() { if (sceneBridge.busy && studio.playing) studio.play(false) }
        function onTvFrame(number, seconds) { studio.serial = number; if (!timeline.pressed) studio.moveTo(seconds) }
        function onTvReady(raw) {
            studio.info = JSON.parse(raw)
            studio.chapterNow = -1
            studio.moveTo(studio.now)
            studio.problem = (studio.info.missing || []).length ? "Sem a foto na prévia: " + studio.info.missing.join(", ") + ". O arquivo não foi encontrado; troque a foto no encarte antes de gerar." : ""
            if (studio.wanted !== "") {
                var chapter = studio.info.chapters.find(function(c) { return c.kind === studio.wanted })
                studio.wanted = ""
                studio.showAll = false
                if (chapter) { studio.seek(chapter.start); studio.play(true) }
                return
            }
            if (!studio.showAll) return
            studio.showAll = false
            var found = studio.info.chapters.find(function(c) { return c.kind === "leitura" && c.screen === Math.min(studio.screen, studio.info.screens - 1) })
            if (studio.mode === "animado" && found) studio.seek(found.start + .1)
        }
        function onTvThumb(name) { var next = Object.assign({}, studio.thumbs); next[name] = (next[name] || 0) + 1; studio.thumbs = next }
        function onTvProblem(message) { studio.playing = false; studio.problem = message }
    }
    Shortcut { sequence: "Space"; enabled: studio.visible && !studio.empty && studio.mode === "animado" && !host.fieldFocused; onActivated: studio.play(!studio.playing) }
    Shortcut { sequence: "Escape"; enabled: studio.visible && studio.big; onActivated: studio.big = false }

    // ---- Peças da tela -----------------------------------------------------------
    component Heading: Label { font.bold: true; font.pixelSize: 13; color: studio.ink("#152033") }
    component Note: Label { Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 11; color: studio.ink("#5B6E96") }
    component Tap: Rectangle {
        id: tap
        property string text: ""
        property string icon: ""
        property string hint: ""
        property bool chosen: false
        property color tone: "#2C4BFA"
        signal clicked()
        implicitWidth: tapRow.implicitWidth + 20
        implicitHeight: 30
        radius: 8
        opacity: enabled ? 1 : .42
        color: chosen ? tone : tapMouse.containsMouse ? studio.ink("#E9EEFB") : studio.ink("#FFFFFF")
        border.color: chosen ? tone : studio.host.uiColor("#CFD9EA", "border")
        Row {
            id: tapRow
            anchors.centerIn: parent
            spacing: 6
            Image {
                visible: tap.icon !== ""
                anchors.verticalCenter: parent.verticalCenter
                width: 16; height: 16
                source: tap.icon ? "icons/" + tap.icon + ".png" : ""
                sourceSize.width: 48; sourceSize.height: 48
            }
            Label { visible: text !== ""; anchors.verticalCenter: parent.verticalCenter; text: tap.text; font.pixelSize: 12; font.bold: tap.chosen; color: tap.chosen ? "#FFFFFF" : studio.ink("#152033") }
        }
        MouseArea { id: tapMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: tap.clicked() }
        ToolTip.visible: hint !== "" && tapMouse.containsMouse
        ToolTip.delay: 500
        ToolTip.text: hint
    }
    component Part: ColumnLayout {
        // Uma peça da animação: a do estilo ou outra.
        id: part
        property string key: ""
        property string title: ""
        property bool usable: true
        readonly property var list: studio.choices[key] || []
        readonly property string own: { var f = list.find(function(c) { return c.id === studio.style[part.key] }); return f ? f.label : "" }
        Layout.fillWidth: true
        spacing: 2
        enabled: usable
        opacity: usable ? 1 : .45
        Label { text: part.title; font.pixelSize: 11; color: studio.ink("#425072") }
        Choice {
            objectName: "tvPart_" + part.key
            Layout.fillWidth: true
            implicitHeight: 30
            font.pixelSize: 12
            model: ["Do estilo: " + part.own].concat(part.list.map(function(c) { return c.label }))
            currentIndex: studio.options[part.key] ? 1 + part.list.findIndex(function(c) { return c.id === studio.options[part.key] }) : 0
            onActivated: function(index) { studio.setOne(part.key, index ? part.list[index - 1].id : "") }
        }
    }
    component EffectCard: Rectangle {
        // Um efeito que liga e desliga; o que ele pede a mais aparece dentro do cartão.
        id: effectCard
        property string label: ""
        property string detail: ""
        property bool on: false
        signal switched(bool value)
        default property alias extras: effectBody.data
        Layout.fillWidth: true
        implicitHeight: effectBody.implicitHeight + 18
        radius: 10
        color: on ? studio.ink("#FDECEC") : studio.ink("#FFFFFF")
        border.width: on ? 2 : 1
        border.color: on ? studio.tone : studio.host.uiColor("#DCE4F2", "border")
        ColumnLayout {
            id: effectBody
            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
            anchors.margins: 9
            spacing: 5
            RowLayout {
                Layout.fillWidth: true
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 1
                    Label { Layout.fillWidth: true; text: effectCard.label; font.bold: true; font.pixelSize: 13; elide: Text.ElideRight; color: studio.ink("#152033") }
                    Note { text: effectCard.detail }
                }
                Switch { objectName: effectCard.objectName + "_switch"; checked: effectCard.on; onToggled: { var value = checked; checked = Qt.binding(function() { return effectCard.on }); effectCard.switched(value) } }
            }
        }
    }
    component Phrase: Field {
        property string key: ""
        Layout.fillWidth: true
        implicitHeight: 32
        maximumLength: 40
        font.pixelSize: 12
        id: phrase
        // Quem está digitando manda: uma atualização no meio não apaga o que já foi escrito.
        Binding on text { when: !phrase.activeFocus; value: studio.options[phrase.key] || ""; restoreMode: Binding.RestoreNone }
        onEditingFinished: if (text !== String(studio.options[key] || "")) studio.setOne(key, text)
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 0

        // ---- Barra de cima -------------------------------------------------------
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 50
            color: studio.ink("#FFFFFF")
            border.color: studio.host.uiColor("#E5EAF4", "border")
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16; anchors.rightMargin: 12
                spacing: 8
                Label { text: "Painel da TV"; font.pixelSize: 18; font.bold: true; color: studio.ink("#111B38") }
                Label {
                    Layout.leftMargin: 6
                    visible: !studio.empty
                    text: {
                        var shown = studio.desk.screens.reduce(function(sum, s) { return sum + s.items.length }, 0)
                        return studio.desk.screens.length + (studio.desk.screens.length === 1 ? " tela, " : " telas, ") + shown + (shown === 1 ? " oferta" : " ofertas")
                               + (studio.mode === "animado" && studio.info.seconds ? ", vídeo de " + studio.clock(studio.info.seconds) : "")
                    }
                    font.pixelSize: 12
                    color: studio.ink("#5B6E96")
                }
                Item { Layout.fillWidth: true }
                Tap { objectName: "tvModeStill"; text: "Normal"; hint: "Imagem parada, uma por tela"; chosen: studio.mode === "normal"; tone: studio.tone; onClicked: studio.showMode("normal") }
                Tap { objectName: "tvModeVideo"; text: "Animado"; hint: "Vídeo que repete sem emenda"; chosen: studio.mode === "animado"; tone: studio.tone; onClicked: studio.showMode("animado") }
                Item { Layout.preferredWidth: 8 }
                Tap { icon: "desfazer"; hint: "Desfazer"; enabled: !!studio.desk.can_undo; onClicked: sceneBridge.undo() }
                Tap { icon: "refazer"; hint: "Refazer"; enabled: !!studio.desk.can_redo; onClicked: sceneBridge.redo() }
                Tap { objectName: "tvAutomatic"; text: "Telas automáticas"; hint: "Desfaz as trocas, os destaques e as ofertas tiradas"; enabled: !!studio.desk.own_screens; onClicked: studio.act({"name": "tv_reset"}) }
                Item { Layout.preferredWidth: 8 }
                Rectangle {
                    id: go
                    objectName: "tvExport"
                    Layout.preferredWidth: goText.implicitWidth + 56
                    Layout.preferredHeight: 34
                    radius: 9
                    enabled: !studio.empty && !sceneBridge.busy
                    opacity: enabled ? 1 : .45
                    gradient: Gradient {
                        orientation: Gradient.Horizontal
                        GradientStop { position: 0; color: goMouse.containsMouse ? "#C2410C" : "#EA580C" }
                        GradientStop { position: 1; color: "#F59E0B" }
                    }
                    Image { x: 14; anchors.verticalCenter: parent.verticalCenter; width: 18; height: 18; source: "icons/exportar-claro.png"; sourceSize.width: 54; sourceSize.height: 54 }
                    Text { id: goText; x: 40; anchors.verticalCenter: parent.verticalCenter; text: studio.mode === "animado" ? "Gerar o vídeo" : "Gerar as imagens"; color: "#FFFFFF"; font.pixelSize: 13; font.bold: true }
                    MouseArea { id: goMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: studio.exportNow() }
                }
            }
        }

        // ---- Sem encarte ------------------------------------------------------------
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: studio.empty
            spacing: 12
            Item { Layout.fillHeight: true }
            Image { Layout.alignment: Qt.AlignHCenter; Layout.preferredWidth: 72; Layout.preferredHeight: 72; source: "icons/tv.png"; sourceSize.width: 144; sourceSize.height: 144 }
            Label { Layout.alignment: Qt.AlignHCenter; text: studio.desk.hidden.length ? "Todas as ofertas estão fora da TV" : "Monte o encarte primeiro"; font.pixelSize: 18; font.bold: true; color: studio.ink("#152033") }
            Label { Layout.alignment: Qt.AlignHCenter; text: "As ofertas do encarte aberto aparecem aqui, já divididas nas telas do painel."; font.pixelSize: 13; color: studio.ink("#5B6E96") }
            Tap { Layout.alignment: Qt.AlignHCenter; text: studio.desk.hidden.length ? "Telas automáticas" : "Ir para os produtos"; chosen: true
                  onClicked: studio.desk.hidden.length ? studio.act({"name": "tv_reset"}) : studio.host.studioSection = 0 }
            Item { Layout.fillHeight: true }
        }

        // ---- Prévia --------------------------------------------------------------------
        Rectangle {
            id: stage
            objectName: "tvStage"
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min((width - 40) * 3 / 16, studio.height * .40) + 20
            visible: !studio.empty
            color: "#0B0D12"
            Item {
                id: panel
                anchors.centerIn: parent
                height: Math.min(parent.height - 20, (parent.width - 40) * 3 / 16)
                width: height * 16 / 3
                Image {
                    id: screenImage
                    objectName: "tvPreview"
                    anchors.fill: parent
                    cache: false
                    smooth: true
                    source: studio.serial && !studio.big ? studio.frame : ""
                }
                Repeater {
                    model: studio.seams ? 2 : 0
                    delegate: Rectangle { required property int index; x: panel.width * (index + 1) / 3 - 2; width: 4; height: panel.height; color: "#0B0D12" }
                }
                MouseArea { anchors.fill: parent; enabled: studio.mode === "animado"; cursorShape: Qt.PointingHandCursor; onClicked: studio.play(!studio.playing) }
                Rectangle {
                    anchors.centerIn: parent
                    visible: studio.mode === "animado" && !studio.playing && studio.serial > 0 && !sceneBridge.busy
                    width: 62; height: 62; radius: 31
                    color: "#B3000000"
                    border.width: 2; border.color: "#FFFFFF"
                    Image { anchors.centerIn: parent; width: 44; height: 44; source: "icons/tocar-claro.png"; sourceSize.width: 88; sourceSize.height: 88 }
                }
            }
            Label { anchors.centerIn: parent; visible: studio.serial === 0 && studio.problem === ""; text: "Preparando a prévia…"; color: "#FFFFFF"; font.pixelSize: 14 }
        }

        // ---- Linha do tempo ---------------------------------------------------------------
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 46
            visible: !studio.empty
            color: "#14171F"
            RowLayout {
                anchors.fill: parent
                anchors.leftMargin: 16; anchors.rightMargin: 12
                spacing: 10
                Rectangle {
                    objectName: "tvPlayButton"
                    Layout.preferredWidth: 34; Layout.preferredHeight: 34
                    visible: studio.mode === "animado"
                    radius: 17
                    color: playMouse.containsMouse ? "#EF4444" : studio.tone
                    Image { anchors.centerIn: parent; width: 24; height: 24; source: studio.playing ? "icons/pausar-claro.png" : "icons/tocar-claro.png"; sourceSize.width: 72; sourceSize.height: 72 }
                    MouseArea { id: playMouse; anchors.fill: parent; hoverEnabled: true; cursorShape: Qt.PointingHandCursor; onClicked: studio.play(!studio.playing) }
                    ToolTip.visible: playMouse.containsMouse; ToolTip.delay: 500; ToolTip.text: "Tocar ou parar (barra de espaço)"
                }
                Label {
                    visible: studio.mode === "animado"
                    Layout.preferredWidth: 78
                    text: studio.clock(studio.now) + " / " + studio.clock(studio.info.seconds)
                    color: "#E8EFFA"; font.pixelSize: 12
                }
                Item {
                    id: timeline
                    objectName: "tvTimeline"
                    property bool pressed: timeMouse.pressed
                    readonly property real total: Math.max(.1, Number(studio.info.seconds) || .1)
                    visible: studio.mode === "animado"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 28
                    Repeater {
                        model: studio.info.chapters || []
                        delegate: Rectangle {
                            id: chapter
                            required property var modelData
                            required property int index
                            readonly property bool current: studio.chapterNow === index
                            x: timeline.width * modelData.start / timeline.total
                            width: Math.max(1, timeline.width * modelData.seconds / timeline.total - 2)
                            height: timeline.height
                            radius: 4
                            color: ({"abertura": "#7C3AED", "entrada": "#0369A1", "leitura": "#334155", "vez": "#0F766E", "gigante": "#B91C1C", "esteira": "#0369A1"})[modelData.kind] || "#334155"
                            opacity: current ? 1 : .62
                            Label {
                                anchors.fill: parent; anchors.leftMargin: 6; anchors.rightMargin: 4
                                verticalAlignment: Text.AlignVCenter
                                visible: parent.width > 46
                                text: chapter.modelData.label
                                elide: Text.ElideRight
                                color: "#FFFFFF"; font.pixelSize: 10
                            }
                        }
                    }
                    Rectangle { x: timeline.width * studio.now / timeline.total - 1; y: -3; width: 3; height: timeline.height + 6; radius: 1.5; color: "#FFFFFF" }
                    MouseArea {
                        id: timeMouse
                        anchors.fill: parent
                        cursorShape: Qt.PointingHandCursor
                        function seekTo(x) { studio.seek(Math.max(0, Math.min(timeline.total - .05, x / width * timeline.total))) }
                        onPressed: function(mouse) { seekTo(mouse.x) }
                        onPositionChanged: function(mouse) { if (pressed) seekTo(mouse.x) }
                    }
                }
                Repeater {
                    model: studio.mode === "normal" ? studio.desk.screens.length : 0
                    delegate: Tap { required property int index; text: "Tela " + (index + 1); chosen: studio.screen === index; tone: studio.tone; onClicked: studio.showScreen(index) }
                }
                Item { visible: studio.mode === "normal"; Layout.fillWidth: true }
                Tap { text: "Emendas"; hint: "Mostra onde uma TV termina e a outra começa"; chosen: studio.seams; tone: "#475569"; onClicked: studio.seams = !studio.seams }
                Tap { objectName: "tvBig"; text: "Ver grande"; onClicked: studio.big = true }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: problemText.implicitHeight + 14
            visible: studio.problem !== "" && !studio.empty
            color: studio.ink("#FFF1F0")
            Label { id: problemText; anchors.left: parent.left; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter; anchors.margins: 16; text: studio.problem; wrapMode: Text.WordWrap; font.pixelSize: 12; font.bold: true; color: studio.ink("#B42318") }
        }

        // ---- Estilos, telas e ajustes ------------------------------------------------------
        RowLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: !studio.empty
            spacing: 0

            // Estilos: a miniatura usa as ofertas do encarte e se mexe com o mouse em cima.
            ColumnLayout {
                Layout.fillHeight: true
                Layout.preferredWidth: 336
                Layout.maximumWidth: 336
                Layout.margins: 12
                Layout.rightMargin: 0
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 6
                    Tap { objectName: "tvShelfLayouts"; text: "Layout"; hint: "Como as ofertas ficam arrumadas na tela"; chosen: studio.shelf === "layouts"; tone: studio.tone; onClicked: studio.shelf = "layouts" }
                    Tap { objectName: "tvShelfStyles"; text: "Animação"; hint: "Como as ofertas entram, se destacam e saem"; chosen: studio.shelf === "estilos"; tone: studio.tone
                          enabled: studio.mode === "animado"; onClicked: studio.shelf = "estilos" }
                    Tap { objectName: "tvShelfEffects"; text: "Efeitos" + (studio.lit ? " · " + studio.lit : ""); hint: "Cenário vivo, 3D, duelo e outros. Ligue e desligue quando quiser."; chosen: studio.shelf === "efeitos"; tone: studio.tone
                          enabled: studio.mode === "animado"; onClicked: studio.shelf = "efeitos" }
                    Item { Layout.fillWidth: true }
                    Label { visible: studio.shelf !== "efeitos"; text: studio.shelf === "layouts" ? studio.layouts.length + " layouts" : studio.styles.length + " estilos"; font.pixelSize: 11; color: studio.ink("#5B6E96") }
                }
                ListView {
                    id: layoutList
                    objectName: "tvLayouts"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: studio.shelf === "layouts"
                    clip: true
                    spacing: 8
                    model: studio.layouts
                    cacheBuffer: 3000
                    ScrollBar.vertical: SlimBar {}
                    delegate: Rectangle {
                        id: layoutCard
                        required property var modelData
                        readonly property bool chosen: studio.options.layout === modelData.id
                        width: layoutList.width - 18
                        height: layoutColumn.implicitHeight + 14
                        radius: 10
                        color: chosen ? studio.ink("#FDECEC") : layoutMouse.containsMouse ? studio.ink("#F3F6FE") : studio.ink("#FFFFFF")
                        border.width: chosen ? 2 : 1
                        border.color: chosen ? studio.tone : studio.host.uiColor("#DCE4F2", "border")
                        ColumnLayout {
                            id: layoutColumn
                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                            anchors.margins: 7
                            spacing: 3
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: width * 3 / 16
                                color: "#0B0D12"
                                Image {
                                    readonly property string name: "layout-" + layoutCard.modelData.id
                                    readonly property int made: studio.thumbs[name] || 0
                                    anchors.fill: parent
                                    cache: false
                                    smooth: true
                                    source: made ? "image://tvpanel/thumb/" + name + "/" + made : ""
                                }
                            }
                            Label { Layout.fillWidth: true; text: layoutCard.modelData.label; font.bold: true; font.pixelSize: 13; elide: Text.ElideRight; color: studio.ink("#152033") }
                            Note { text: layoutCard.modelData.detail + ". Até " + layoutCard.modelData.most + " por tela." }
                        }
                        MouseArea {
                            id: layoutMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: if (!layoutCard.chosen) { studio.showAll = true; studio.set({"layout": layoutCard.modelData.id}) }
                        }
                    }
                }
                Flickable {
                    id: effectView
                    objectName: "tvEffects"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: studio.shelf === "efeitos"
                    clip: true
                    contentHeight: effectColumn.implicitHeight + 12
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: SlimBar {}
                    ColumnLayout {
                        id: effectColumn
                        width: effectView.width - 18
                        spacing: 8
                        EffectCard {
                            objectName: "tvSpecial_scene"
                            label: "Cenário vivo"
                            detail: "O fundo se mexe atrás das ofertas, sem cobrir nome, foto ou preço"
                            on: !!studio.options.scene
                            onSwitched: function(value) { studio.special("scene", value ? "auto" : "", "leitura") }
                            GridLayout {
                                Layout.fillWidth: true
                                visible: !!studio.options.scene
                                columns: 2
                                rowSpacing: 4; columnSpacing: 4
                                Repeater {
                                    model: studio.scenes
                                    delegate: Tap {
                                        required property var modelData
                                        objectName: "tvScene_" + modelData.id
                                        Layout.fillWidth: true
                                        Layout.columnSpan: modelData.id === "auto" ? 2 : 1
                                        text: modelData.label
                                        hint: modelData.detail
                                        chosen: studio.options.scene === modelData.id
                                        tone: studio.tone
                                        onClicked: studio.special("scene", modelData.id, "leitura")
                                    }
                                }
                            }
                        }
                        Repeater {
                            model: studio.specials
                            delegate: EffectCard {
                                id: specialCard
                                required property var modelData
                                objectName: "tvSpecial_" + modelData.id
                                label: modelData.label
                                detail: modelData.detail
                                on: !!studio.options[modelData.id]
                                onSwitched: function(value) { studio.special(modelData.id, value, ({"leap": "gigante", "alive": "leitura", "duel": "duelo", "cart": "carrinho", "brand": "assinatura"})[modelData.id]) }
                                Note { visible: specialCard.on && specialCard.modelData.id === "duel"; text: (studio.desk.duel || []).length === 2 ? studio.desk.duel.join("  x  ") + (studio.desk.duel_chosen ? "" : "\nEscolhidas sozinhas. Para trocar, clique em uma oferta e use \"Pôr no duelo\".") : "O duelo precisa de duas ofertas no painel." }
                                Phrase { visible: specialCard.on && specialCard.modelData.id === "brand"; key: "brand_text"; placeholderText: "Frase embaixo do logo (opcional)" }
                            }
                        }
                        Tap {
                            objectName: "tvEffectsOff"
                            Layout.fillWidth: true
                            text: "Desligar todos"
                            enabled: studio.lit > 0
                            onClicked: { studio.wanted = ""; studio.set({"scene": "", "leap": false, "alive": false, "duel": false, "cart": false, "brand": false}) }
                        }
                    }
                }
                ListView {
                    id: styleList
                    objectName: "tvStyles"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    visible: studio.shelf === "estilos"
                    clip: true
                    spacing: 8
                    model: studio.styles
                    cacheBuffer: 4000
                    ScrollBar.vertical: SlimBar {}
                    delegate: Rectangle {
                        id: styleCard
                        required property var modelData
                        readonly property bool chosen: studio.options.style === modelData.id
                        property int shot: modelData.face
                        width: styleList.width - 18
                        height: styleColumn.implicitHeight + 14
                        radius: 10
                        color: chosen ? studio.ink("#FDECEC") : styleMouse.containsMouse ? studio.ink("#F3F6FE") : studio.ink("#FFFFFF")
                        border.width: chosen ? 2 : 1
                        border.color: chosen ? studio.tone : studio.host.uiColor("#DCE4F2", "border")
                        ColumnLayout {
                            id: styleColumn
                            anchors.left: parent.left; anchors.right: parent.right; anchors.top: parent.top
                            anchors.margins: 7
                            spacing: 3
                            Rectangle {
                                Layout.fillWidth: true
                                Layout.preferredHeight: width * 3 / 16
                                color: "#0B0D12"
                                clip: true
                                Image {
                                    readonly property int made: studio.thumbs[styleCard.modelData.id] || 0
                                    width: parent.width * 8; height: parent.height
                                    x: -styleCard.shot * parent.width
                                    cache: false
                                    smooth: true
                                    source: made ? "image://tvpanel/thumb/" + styleCard.modelData.id + "/" + made : ""
                                }
                            }
                            Label { Layout.fillWidth: true; text: styleCard.modelData.label + (styleCard.chosen && studio.customized ? " (personalizado)" : ""); font.bold: true; font.pixelSize: 13; elide: Text.ElideRight; color: studio.ink("#152033") }
                            Note { text: styleCard.modelData.detail }
                        }
                        Timer { interval: 420; repeat: true; running: styleMouse.containsMouse; onRunningChanged: if (!running) styleCard.shot = styleCard.modelData.face; onTriggered: styleCard.shot = (styleCard.shot + 1) % 8 }
                        MouseArea {
                            id: styleMouse
                            anchors.fill: parent
                            hoverEnabled: true
                            cursorShape: Qt.PointingHandCursor
                            onClicked: {
                                studio.set({"style": styleCard.modelData.id})
                                studio.play(true)
                            }
                        }
                    }
                }
            }

            // Telas: cada oferta no lugar em que aparece no painel.
            ColumnLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                Layout.margins: 12
                spacing: 8
                RowLayout {
                    Layout.fillWidth: true
                    Heading { text: "Telas e destaques" }
                    Note { text: "Clique em uma oferta para escolher. Arraste para trocar de lugar." }
                }
                ListView {
                    // As telas e as ofertas ficam no lugar e só trocam o conteúdo: nada é recriado a cada escolha.
                    id: wallView
                    objectName: "tvWalls"
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    clip: true
                    spacing: 12
                    model: studio.desk.screens.length
                    // Arrastando, a lista inteira fica viva: rolar não pode apagar a oferta que está na mão.
                    cacheBuffer: studio.dragged !== "" ? 100000 : 300
                    interactive: studio.dragged === ""
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: SlimBar {}
                    Timer {
                        // Chegou perto da borda com uma oferta na mão: a lista anda sozinha.
                        interval: 16
                        repeat: true
                        running: studio.dragged !== ""
                        onTriggered: {
                            var y = wallView.mapFromItem(studio, studio.dragAt.x, studio.dragAt.y).y
                            var step = y < 34 ? -Math.min(14, (34 - y) / 3) : y > wallView.height - 34 && y < wallView.height + 8 ? Math.min(14, (y - wallView.height + 34) / 3) : 0
                            if (step) wallView.contentY = Math.max(wallView.originY, Math.min(wallView.contentY + step, wallView.originY + Math.max(0, wallView.contentHeight - wallView.height)))
                        }
                    }
                    delegate: Column {
                        id: wallItem
                        required property int index
                        readonly property var modelData: studio.desk.screens[index] || ({"items": [], "arts": [], "color": "#334155", "art_width": 0})
                        property alias map: wallMap
                        width: wallView.width - 18
                        spacing: 4
                        RowLayout {
                            width: parent.width
                            Label { text: "Tela " + (wallItem.index + 1); font.bold: true; font.pixelSize: 12; color: studio.ink("#152033") }
                            Label { Layout.fillWidth: true; text: wallItem.modelData.items.length + " de " + studio.desk.most + " ofertas"; font.pixelSize: 11; color: studio.ink("#5B6E96") }
                            Tap { implicitHeight: 24; text: "Ver na prévia"; onClicked: studio.showScreen(wallItem.index) }
                        }
                        Rectangle {
                            id: wallMap
                            width: parent.width
                            height: width * 3 / 16
                            radius: 6
                            color: Qt.darker(wallItem.modelData.color, 1.5)
                            Repeater {
                                model: wallItem.modelData.arts
                                delegate: Rectangle {
                                    required property real modelData
                                    x: modelData * wallMap.width; width: wallItem.modelData.art_width * wallMap.width; height: wallMap.height
                                    color: wallItem.modelData.color
                                    Label { anchors.horizontalCenter: parent.horizontalCenter; y: wallMap.height * .14; text: "ARTE"; color: "#CCFFFFFF"; font.pixelSize: 11; font.bold: true }
                                }
                            }
                            Repeater {
                                model: 2
                                delegate: Rectangle { required property int index; x: wallMap.width * (index + 1) / 3; width: 1; height: wallMap.height; color: "#66FFFFFF" }
                            }
                            Repeater {
                                model: wallItem.modelData.items.length
                                delegate: Rectangle {
                                    id: offer
                                    required property int index
                                    readonly property var modelData: wallItem.modelData.items[index] || ({"key": "", "name": "", "photo": "", "x": 0, "y": 0, "w": 0, "h": 0, "giant": 0, "lead": false})
                                    readonly property bool chosen: studio.picked === modelData.key
                                    objectName: "tvOffer"
                                    x: modelData.x * wallMap.width; y: modelData.y * wallMap.height
                                    width: modelData.w * wallMap.width; height: modelData.h * wallMap.height
                                    radius: 4
                                    clip: true
                                    color: "#FFFFFF"
                                    opacity: studio.dragged === modelData.key ? .35 : 1
                                    border.width: chosen ? 3 : offerMouse.containsMouse ? 2 : 0
                                    border.color: chosen ? "#2C4BFA" : "#93A4F9"
                                    Image {
                                        anchors.fill: parent; anchors.margins: 5; anchors.bottomMargin: 17
                                        source: offer.modelData.photo; asynchronous: true; fillMode: Image.PreserveAspectFit
                                        sourceSize.width: 160; sourceSize.height: 160
                                    }
                                    Label {
                                        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
                                        anchors.margins: 4; anchors.bottomMargin: 3
                                        horizontalAlignment: Text.AlignHCenter
                                        text: offer.modelData.name; elide: Text.ElideRight; font.pixelSize: 9; font.bold: true; color: "#152033"
                                    }
                                    Row {
                                        x: 4; y: 4
                                        spacing: 3
                                        Rectangle {
                                            visible: offer.modelData.lead
                                            width: 18; height: 18; radius: 9; color: "#F59E0B"
                                            Text { anchors.centerIn: parent; text: "★"; color: "#FFFFFF"; font.pixelSize: 11 }
                                        }
                                        Rectangle {
                                            visible: offer.modelData.giant > 0
                                            width: 34; height: 18; radius: 9; color: studio.tone
                                            Text { anchors.centerIn: parent; text: "3 TVs"; color: "#FFFFFF"; font.pixelSize: 9; font.bold: true }
                                        }
                                    }
                                    MouseArea {
                                        id: offerMouse
                                        property point from: Qt.point(0, 0)
                                        anchors.fill: parent
                                        hoverEnabled: true
                                        preventStealing: true
                                        cursorShape: studio.dragged !== "" ? Qt.ClosedHandCursor : Qt.PointingHandCursor
                                        onPressed: function(mouse) { from = Qt.point(mouse.x, mouse.y) }
                                        onPositionChanged: function(mouse) {
                                            if (!pressed) return
                                            if (studio.dragged === "" && Math.abs(mouse.x - from.x) + Math.abs(mouse.y - from.y) < 9) return
                                            studio.dragged = offer.modelData.key
                                            studio.dragAt = mapToItem(studio, mouse.x, mouse.y)
                                        }
                                        onReleased: function(mouse) {
                                            if (studio.dragged === "") { studio.picked = studio.picked === offer.modelData.key ? "" : offer.modelData.key; return }
                                            var at = mapToItem(studio, mouse.x, mouse.y)
                                            studio.dropAt(at.x, at.y)
                                        }
                                        onCanceled: { studio.dragged = ""; if (studio.waiting) later.restart() }
                                        onDoubleClicked: studio.act({"name": "tv_giant", "key": offer.modelData.key, "on": !offer.modelData.giant})
                                    }
                                }
                            }
                        }
                    }
                }
                Rectangle {
                    // O que fazer com a oferta escolhida. Em janela estreita os botões descem: ficavam por baixo da coluna da direita.
                    id: pickCard
                    readonly property bool narrow: width < 230 + picks.natural
                    Layout.fillWidth: true
                    Layout.preferredHeight: pickGrid.implicitHeight + 16
                    visible: !!studio.pickedItem
                    radius: 10
                    color: studio.ink("#FFFFFF")
                    border.color: "#2C4BFA"
                    GridLayout {
                        id: pickGrid
                        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
                        columns: pickCard.narrow ? 1 : 2
                        columnSpacing: 8; rowSpacing: 6
                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 8
                        Image { Layout.preferredWidth: 46; Layout.preferredHeight: 46; source: studio.pickedItem ? studio.pickedItem.photo : ""; asynchronous: true; fillMode: Image.PreserveAspectFit; sourceSize.width: 120; sourceSize.height: 120 }
                        ColumnLayout {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 60
                            spacing: 1
                            Label { Layout.fillWidth: true; text: studio.pickedItem ? studio.pickedItem.name : ""; elide: Text.ElideRight; font.bold: true; font.pixelSize: 12; color: studio.ink("#152033") }
                            Label { text: studio.pickedItem ? studio.pickedItem.price : ""; font.pixelSize: 12; color: studio.ink("#5B6E96") }
                        }
                        }
                        Flow {
                        id: picks
                        readonly property real natural: {
                            var total = 0
                            for (var i = 0; i < children.length; ++i) if (children[i].visible) total += children[i].width + spacing
                            return total
                        }
                        Layout.fillWidth: pickCard.narrow
                        Layout.preferredWidth: pickCard.narrow ? pickCard.width - 16 : natural
                        spacing: 8
                        Tap {
                            objectName: "tvLead"
                            text: "★ Destaque da tela"
                            hint: "Fica grande ao lado da arte"
                            enabled: !!studio.pickedItem && !studio.pickedItem.lead
                            onClicked: studio.act({"name": "tv_lead", "key": studio.picked})
                        }
                        Tap {
                            objectName: "tvGiant"
                            text: studio.pickedItem && studio.pickedItem.giant ? "Toma as 3 TVs ✓" : "Tomar as 3 TVs"
                            hint: "No vídeo, aparece sozinho e enorme no fim da tela. Dois cliques na oferta fazem o mesmo."
                            chosen: !!studio.pickedItem && studio.pickedItem.giant > 0
                            tone: studio.tone
                            onClicked: studio.act({"name": "tv_giant", "key": studio.picked, "on": !studio.pickedItem.giant})
                        }
                        Tap {
                            objectName: "tvDuel"
                            visible: !!studio.options.duel
                            text: studio.pickedItem && studio.pickedItem.duel ? "No duelo ✓" : "Pôr no duelo"
                            hint: "São sempre duas ofertas: a nova entra no lugar da mais antiga"
                            chosen: !!studio.pickedItem && !!studio.pickedItem.duel
                            tone: studio.tone
                            onClicked: { studio.wanted = "duelo"; studio.act({"name": "tv_duel", "key": studio.picked, "on": !studio.pickedItem.duel || !studio.desk.duel_chosen}) }
                        }
                        Tap {
                            objectName: "tvMove"
                            text: "Mudar de tela"
                            id: moveTap
                            onClicked: moveMenu.popup(moveTap, 0, -moveMenu.implicitHeight - 4)
                            Menu {
                                id: moveMenu
                                Repeater {
                                    model: studio.desk.screens.length + 1
                                    delegate: MenuItem {
                                        required property int index
                                        text: index < studio.desk.screens.length ? "Tela " + (index + 1) : "Tela nova"
                                        enabled: !studio.pickedItem || studio.pickedItem.screen !== index
                                        onTriggered: studio.act({"name": "tv_move", "key": studio.picked, "screen": index})
                                    }
                                }
                            }
                        }
                        Tap { objectName: "tvHideOffer"; text: "Tirar da TV"; hint: "Sai só do painel. No encarte continua."; onClicked: { var key = studio.picked; studio.picked = ""; studio.act({"name": "tv_hide", "key": key}) } }
                        }
                    }
                }
                Rectangle {
                    id: outside
                    objectName: "tvOutside"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 38
                    visible: studio.dragged !== "" || studio.desk.hidden.length > 0
                    radius: 8
                    color: studio.dragged !== "" ? studio.ink("#FFF1F0") : studio.ink("#E9EDF6")
                    border.width: studio.dragged !== "" ? 2 : 0
                    border.color: studio.tone
                    RowLayout {
                        anchors.fill: parent
                        anchors.leftMargin: 10; anchors.rightMargin: 6
                        spacing: 6
                        Label { text: studio.dragged !== "" ? "Solte aqui para tirar da TV" : "Fora da TV:"; font.pixelSize: 11; font.bold: true; color: studio.ink("#425072") }
                        ListView {
                            Layout.fillWidth: true
                            Layout.preferredHeight: 28
                            orientation: ListView.Horizontal
                            clip: true
                            spacing: 6
                            visible: studio.dragged === ""
                            model: studio.desk.hidden
                            delegate: Tap { required property var modelData; implicitHeight: 28; text: modelData.name + " (voltar)"; hint: "Voltar para o painel"; onClicked: studio.act({"name": "tv_show", "key": modelData.key}) }
                        }
                    }
                }
            }

            // Ajustes da animação.
            Flickable {
                id: side
                Layout.fillHeight: true
                Layout.preferredWidth: 290
                Layout.maximumWidth: 290
                Layout.margins: 12
                Layout.leftMargin: 0
                clip: true
                contentHeight: sideColumn.implicitHeight
                boundsBehavior: Flickable.StopAtBounds
                ScrollBar.vertical: SlimBar {}
                ColumnLayout {
                    id: sideColumn
                    width: side.width - 18
                    spacing: 8
                    Heading { text: "Ofertas por tela: até " + (perWall.pressed ? Math.round(perWall.value) : Math.min(studio.options.per_wall, studio.desk.most)) }
                    Slider {
                        id: perWall
                        objectName: "tvPerWall"
                        Layout.fillWidth: true
                        visible: studio.desk.most > studio.desk.fewest
                        from: studio.desk.fewest || 3; to: studio.desk.most || 11; stepSize: 1; snapMode: Slider.SnapAlways
                        value: Math.min(Number(studio.options.per_wall || 11), studio.desk.most || 11)
                        // No fim da régua vale o máximo de cada layout, e não só o deste.
                        onPressedChanged: {
                            var wanted = Math.round(value) >= studio.desk.most ? 11 : Math.round(value)
                            if (!pressed && wanted !== studio.options.per_wall) studio.setOne("per_wall", wanted)
                        }
                    }
                    Note { text: studio.desk.most <= studio.desk.fewest ? "Este layout mostra uma oferta por TV." : "Menos ofertas por tela deixa a letra e o preço maiores. Mudar aqui divide as telas de novo." }

                    ColumnLayout {
                        Layout.fillWidth: true
                        visible: studio.mode === "animado"
                        spacing: 8
                        Heading { Layout.topMargin: 6; text: "Ritmo" }
                        RowLayout {
                            spacing: 6
                            Repeater {
                                model: [{"id": "calma", "label": "Calmo"}, {"id": "normal", "label": "Normal"}, {"id": "rapida", "label": "Rápido"}]
                                delegate: Tap { required property var modelData; text: modelData.label; chosen: studio.options.pace === modelData.id; onClicked: studio.setOne("pace", modelData.id) }
                            }
                        }
                        Heading { Layout.topMargin: 6; text: "Quem tem a vez na tela" }
                        RowLayout {
                            spacing: 6
                            enabled: studio.style.kind === "cartoes"
                            opacity: enabled ? 1 : .45
                            Repeater {
                                model: [{"id": "todas", "label": "Todas"}, {"id": "destaques", "label": "Destaques"}, {"id": "nenhuma", "label": "Nenhuma"}]
                                delegate: Tap { required property var modelData; text: modelData.label; chosen: studio.options.who === modelData.id; onClicked: studio.setOne("who", modelData.id) }
                            }
                        }
                        Note { text: studio.options.who === "todas" ? "Todas as ofertas ganham um momento só delas."
                                     : studio.options.who === "destaques" ? "Só as marcadas com 3 TVs ganham um momento na tela cheia de ofertas." : "As ofertas entram e ficam paradas até o destaque." }
                        RowLayout {
                            Layout.topMargin: 6
                            Layout.fillWidth: true
                            Heading { Layout.fillWidth: true; text: "Abertura" }
                            Switch { objectName: "tvOpening"; checked: !!studio.options.opening; onToggled: { studio.setOne("opening", checked); if (checked) { studio.seek(0); studio.play(true) } } }
                        }
                        Note { text: "O selo da campanha no meio e uma frase em cada ponta, antes das ofertas." }
                        Phrase { visible: !!studio.options.opening; key: "open_left"; placeholderText: "Primeira TV: Vem economizar!" }
                        Phrase { visible: !!studio.options.opening; key: "open_right"; placeholderText: "Terceira TV: " + (studio.desk.total || "") + " ofertas" }
                        Heading { Layout.topMargin: 6; text: "Foto do destaque" }
                        RowLayout {
                            spacing: 6
                            Repeater {
                                model: studio.photos
                                delegate: Tap { required property var modelData; objectName: "tvPhoto_" + modelData.id; text: modelData.label; chosen: studio.options.photo === modelData.id; onClicked: studio.setOne("photo", modelData.id) }
                            }
                        }
                        Heading { Layout.topMargin: 6; text: "Frase embaixo do destaque" }
                        Phrase { key: "note"; placeholderText: studio.desk.screens.length && studio.desk.screens[0].date ? "Oferta válida " + studio.desk.screens[0].date : "Só hoje" }

                        RowLayout {
                            Layout.topMargin: 8
                            Layout.fillWidth: true
                            Heading { Layout.fillWidth: true; text: "Peças da animação" }
                            Tap { objectName: "tvPieces"; text: studio.pieces ? "Esconder" : "Trocar"; onClicked: studio.pieces = !studio.pieces }
                        }
                        Tap {
                            objectName: "tvSurprise"
                            Layout.fillWidth: true
                            icon: "varinha-claro"; chosen: true; tone: "#7C3AED"
                            text: "Sortear uma combinação"
                            hint: "Mistura passagem, entrada, destaque, efeito e cor"
                            onClicked: {
                                var values = JSON.parse(sceneBridge.tvSurpriseJson())
                                if (studio.style.kind !== "cartoes") values.style = "risco"
                                studio.pieces = true
                                studio.set(values)
                                studio.seek(0)
                                studio.play(true)
                            }
                        }
                        ColumnLayout {
                            Layout.fillWidth: true
                            visible: studio.pieces
                            spacing: 6
                            Part { key: "transition"; title: "Passagem entre telas" }
                            Part { key: "entrance"; title: "Entrada das ofertas"; usable: studio.style.kind === "cartoes" }
                            Part { key: "turns"; title: "Vez das ofertas"; usable: studio.style.kind === "cartoes" }
                            Part { key: "giant"; title: "Destaque nas 3 TVs"; usable: studio.style.kind !== "esteira" }
                            Part { key: "effect"; title: "Efeito no fundo" }
                            Label { text: "Cor dos detalhes"; font.pixelSize: 11; color: studio.ink("#425072") }
                            Flow {
                                Layout.fillWidth: true
                                spacing: 6
                                Repeater {
                                    model: studio.accents
                                    delegate: Rectangle {
                                        required property string modelData
                                        readonly property bool chosen: (studio.options.accent || studio.style.accent) === modelData
                                        width: 26; height: 26; radius: 13
                                        color: modelData
                                        border.width: chosen ? 3 : 1
                                        border.color: chosen ? "#2C4BFA" : "#94A3B8"
                                        MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor; onClicked: studio.setOne("accent", parent.modelData) }
                                    }
                                }
                            }
                            Tap { Layout.fillWidth: true; text: "Voltar ao estilo original"; onClicked: studio.set({"transition": "", "entrance": "", "turns": "", "giant": "", "effect": "", "accent": ""}) }
                        }
                    }
                    RowLayout {
                        Layout.fillWidth: true
                        Layout.topMargin: 8
                        visible: studio.mode === "animado"
                        Heading { Layout.fillWidth: true; text: "Gravar com a placa de vídeo" }
                        Switch { objectName: "tvGpu"; checked: sceneBridge.tvGpu; onToggled: sceneBridge.setTvGpu(checked) }
                    }
                    Note { visible: studio.mode === "animado"; text: "Mais rápido em placa compatível. O programa testa antes; se ela não servir, grava pelo processador." }
                    RowLayout {
                        Layout.fillWidth: true
                        visible: studio.mode === "animado"
                        Heading { Layout.fillWidth: true; text: "Detalhe para TV 4K" }
                        Switch { objectName: "tvDetail"; checked: sceneBridge.tvDetail; onToggled: sceneBridge.setTvDetail(checked) }
                    }
                    Note { visible: studio.mode === "animado"; text: "Só para TVs 4K: leva o dobro do tempo. Nas TVs comuns a imagem é a mesma." }
                    Item { Layout.preferredHeight: 8 }
                }
            }
        }
    }

    // Oferta sendo arrastada.
    Rectangle {
        visible: studio.dragged !== ""
        x: studio.dragAt.x - width / 2; y: studio.dragAt.y - height / 2
        z: 50
        width: 120; height: 66; radius: 6
        color: "#FFFFFF"; opacity: .92
        border.width: 2; border.color: "#2C4BFA"
        readonly property var item: studio.findItem(studio.dragged)
        Image { anchors.fill: parent; anchors.margins: 5; anchors.bottomMargin: 17; source: parent.item ? parent.item.photo : ""; fillMode: Image.PreserveAspectFit; sourceSize.width: 160; sourceSize.height: 160 }
        Label { anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom; anchors.margins: 4; horizontalAlignment: Text.AlignHCenter; text: parent.item ? parent.item.name : ""; elide: Text.ElideRight; font.pixelSize: 9; font.bold: true; color: "#152033" }
    }

    // O andamento da gravação e o aviso de pronto.
    Rectangle {
        id: progress
        objectName: "tvProgress"
        readonly property bool film: /^Painel animado pronto/.test(sceneBridge.status)
        readonly property bool sent: /^Vídeo nas TVs/.test(sceneBridge.status)
        readonly property bool refused: /^TVs: /.test(sceneBridge.status)
        readonly property bool done: !sceneBridge.busy && (film || sent || refused || /imagens? prontas? para o painel/.test(sceneBridge.status))
        property bool dismissed: false
        Connections { target: sceneBridge; function onStatusChanged() { if (sceneBridge.busy) progress.dismissed = false } }
        visible: (sceneBridge.busy || done) && !dismissed
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.bottom: parent.bottom; anchors.bottomMargin: 18
        z: 60
        width: Math.min(parent.width - 60, progressRow.implicitWidth + 32)
        height: 50
        radius: 10
        color: "#F21F2937"
        RowLayout {
            id: progressRow
            anchors.centerIn: parent
            spacing: 12
            BusyIndicator { visible: sceneBridge.busy; running: visible; Layout.preferredWidth: 28; Layout.preferredHeight: 28 }
            Label { text: sceneBridge.status; color: "#FFFFFF"; font.pixelSize: 13; Layout.maximumWidth: studio.width - 320; elide: Text.ElideRight }
            Tap { objectName: "tvCancel"; visible: sceneBridge.canCancel; text: "Cancelar"; hint: "Para a gravação. Nenhum arquivo é criado."; onClicked: sceneBridge.cancelFileJob() }
            Tap { objectName: "tvSendOpen"; visible: progress.done && (progress.film || progress.refused); text: progress.film ? "Mandar para as TVs" : "Tentar de novo"; chosen: true; tone: "#EA580C"; onClicked: sendTv.start() }
            Tap { visible: progress.done && !progress.sent && !progress.refused; text: "Abrir a pasta"; onClicked: sceneBridge.openLastExport() }
            Tap { visible: progress.done; text: "✕"; onClicked: progress.dismissed = true }
        }
    }

    Dialog {
        id: checks
        objectName: "tvChecks"
        modal: true
        anchors.centerIn: parent
        width: 520
        padding: 18
        background: Rectangle { radius: 14; color: studio.ink("#FFFFFF"); border.color: studio.host.uiColor("#CFD9EA", "border") }
        contentItem: ColumnLayout {
            spacing: 8
            Label { text: "Antes de gerar, confira"; font.pixelSize: 17; font.bold: true; color: studio.ink("#152033") }
            Repeater {
                model: studio.host.checkRows.slice(0, 5)
                delegate: Label { required property var modelData; Layout.fillWidth: true; text: "• " + modelData.title + (modelData.detail ? ": " + modelData.detail : ""); wrapMode: Text.WordWrap; font.pixelSize: 12; color: studio.ink(modelData.level === "error" ? "#B42318" : "#425072") }
            }
            Note { visible: studio.host.checkRows.length > 5; text: "E mais " + (studio.host.checkRows.length - 5) + "." }
            RowLayout {
                Layout.topMargin: 6
                spacing: 8
                Item { Layout.fillWidth: true }
                Tap { text: "Ver no encarte"; onClicked: { checks.close(); studio.host.studioSection = 0; studio.host.openCheck() } }
                Tap { objectName: "tvExportAnyway"; text: "Gerar assim mesmo"; chosen: true; tone: "#EA580C"; onClicked: { checks.close(); studio.host.pendingExport = "tv"; studio.host.continueExport() } }
            }
        }
    }

    // Mandar o vídeo para as três TVs do meio, com o dia de sair.
    Dialog {
        id: sendTv
        objectName: "tvSend"
        property var info: ({})
        property string trouble: ""
        function start() {
            info = JSON.parse(sceneBridge.tvSendJson())
            until.text = info.until
            trouble = info.video ? "" : "Gere o vídeo do painel primeiro."
            open()
        }
        modal: true
        anchors.centerIn: parent
        width: 460
        padding: 18
        background: Rectangle { radius: 14; color: studio.ink("#FFFFFF"); border.color: studio.host.uiColor("#CFD9EA", "border") }
        contentItem: ColumnLayout {
            spacing: 9
            Label { text: "Mandar para as TVs"; font.pixelSize: 17; font.bold: true; color: studio.ink("#152033") }
            Note { text: "Vai para as três TVs do meio. As pontas continuam com a tabela do açougue. " + (sendTv.info.video || "") }
            RowLayout {
                spacing: 8
                Label { text: "Fica até"; font.pixelSize: 13; color: studio.ink("#152033") }
                Field { id: until; objectName: "tvSendUntil"; Layout.preferredWidth: 130; onAccepted: sendNow.clicked() }
            }
            Label { objectName: "tvSendTrouble"; visible: text !== ""; text: sendTv.trouble; Layout.fillWidth: true; wrapMode: Text.WordWrap; font.pixelSize: 12; font.bold: true; color: "#B42318" }
            RowLayout {
                Layout.topMargin: 4
                spacing: 8
                Item { Layout.fillWidth: true }
                Tap { text: "Cancelar"; onClicked: sendTv.close() }
                Tap { id: sendNow; objectName: "tvSendNow"; text: "Mandar agora"; enabled: !!sendTv.info.video; chosen: true; tone: "#EA580C"
                      onClicked: { sendTv.trouble = sceneBridge.sendToTvs(until.text); if (sendTv.trouble === "") sendTv.close() } }
            }
        }
    }

    // Prévia ocupando a aba inteira.
    Rectangle {
        anchors.fill: parent
        visible: studio.big
        z: 100
        color: "#000000"
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons; onClicked: studio.big = false }
        Image {
            id: bigImage
            width: parent.width; height: width * 3 / 16
            anchors.centerIn: parent
            cache: false
            source: studio.big && studio.serial ? studio.frame : ""
            Repeater {
                model: studio.seams ? 2 : 0
                delegate: Rectangle { required property int index; x: bigImage.width * (index + 1) / 3 - 3; width: 6; height: bigImage.height; color: "#000000" }
            }
        }
        Label { anchors.horizontalCenter: parent.horizontalCenter; anchors.bottom: parent.bottom; anchors.bottomMargin: 24; text: "Clique para voltar"; color: "#94A3B8"; font.pixelSize: 13 }
    }
}
