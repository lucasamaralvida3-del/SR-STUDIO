import QtQuick
import QtQuick.Controls

// Caneta: clique põe um canto, clicar e arrastar faz uma curva. Também reabre os pontos de um desenho.
// Os pontos ficam em medidas da página; o Python guarda o desenho pronto.
Item {
    id: layer
    property var host
    property bool active: false
    property string nodeId: ""  // vazio: desenho novo
    property var points: []
    property bool closed: false
    property int picked: -1
    property var hover: null
    readonly property real k: host.zoom
    readonly property bool editing: nodeId !== ""
    visible: active

    function start() {
        nodeId = ""; points = []; closed = false; picked = -1; hover = null
        active = true
        keys.forceActiveFocus()
        sceneBridge.setStatusText("Caneta: clique para pôr pontos, arraste para curvar. Clique no primeiro ponto para fechar.")
    }
    function edit(node) {
        var found = JSON.parse(sceneBridge.penPoints(String(node.id)))
        if (found.problem) { sceneBridge.setStatusText(found.problem); return }
        nodeId = String(node.id); points = found.points; closed = found.closed; picked = -1; hover = null
        active = true
        keys.forceActiveFocus()
    }
    function cancel() { active = false; points = [] }
    function finish(shut) {
        var made = points, id = nodeId
        active = false
        points = []
        if (made.length < 2) return
        if (id) host.run({"name": "edit_drawing", "node_id": id, "points": made, "closed": closed})
        else { host.run({"name": "add_drawing", "points": made, "closed": !!shut}); host.showEffects = true }
    }
    function change(index, values) {
        var next = points.slice()
        next[index] = Object.assign({}, next[index], values)
        points = next
    }
    function near(at, p) { return Math.hypot(at.x - p[0] * k, at.y - p[1] * k) < 9 }
    function hit(at) {
        // Primeiro as alças do ponto escolhido, depois os pontos.
        if (picked >= 0 && points[picked]) {
            if (near(at, points[picked].b) && points[picked].b !== points[picked].p) return {"part": "b", "index": picked}
            if (near(at, points[picked].a) && points[picked].a !== points[picked].p) return {"part": "a", "index": picked}
        }
        for (var i = points.length - 1; i >= 0; --i) if (near(at, points[i].p)) return {"part": "p", "index": i}
        return null
    }
    function smooth(index) {
        // Canto vira curva (alças na direção dos vizinhos) e curva vira canto.
        var here = points[index], n = points.length
        if (String(here.a) !== String(here.p) || String(here.b) !== String(here.p)) { change(index, {"a": here.p, "b": here.p}); return }
        var before = points[(index - 1 + n) % n].p, after = points[(index + 1) % n].p
        var dx = (after[0] - before[0]) / 5, dy = (after[1] - before[1]) / 5
        change(index, {"a": [here.p[0] - dx, here.p[1] - dy], "b": [here.p[0] + dx, here.p[1] + dy]})
    }
    function split(at) {
        // Clique no traço põe um ponto novo no meio dele, sem mudar o desenho (De Casteljau).
        var best = null, count = closed ? points.length : points.length - 1
        for (var i = 0; i < count; ++i) {
            var a = points[i], b = points[(i + 1) % points.length]
            for (var s = 1; s < 24; ++s) {
                var t = s / 24, q = curveAt(a, b, t), d = Math.hypot(q[0] * k - at.x, q[1] * k - at.y)
                if (d < 8 && (!best || d < best.d)) best = {"d": d, "i": i, "t": t}
            }
        }
        if (!best) return false
        var first = points[best.i], last = points[(best.i + 1) % points.length], m = function(u, v) { return [u[0] + (v[0] - u[0]) * best.t, u[1] + (v[1] - u[1]) * best.t] }
        var p01 = m(first.p, first.b), p12 = m(first.b, last.a), p23 = m(last.a, last.p), p012 = m(p01, p12), p123 = m(p12, p23), mid = m(p012, p123)
        var straight = String(first.b) === String(first.p) && String(last.a) === String(last.p)
        var next = points.slice()
        if (!straight) {
            next[best.i] = Object.assign({}, first, {"b": p01})
            next[(best.i + 1) % points.length] = Object.assign({}, last, {"a": p23})
        }
        next.splice(best.i + 1, 0, straight ? {"p": mid, "a": mid, "b": mid} : {"p": mid, "a": p012, "b": p123})
        points = next
        picked = best.i + 1
        return true
    }
    function curveAt(a, b, t) {
        var u = 1 - t
        return [0, 1].map(function(i) { return u * u * u * a.p[i] + 3 * u * u * t * a.b[i] + 3 * u * t * t * b.a[i] + t * t * t * b.p[i] })
    }
    onPointsChanged: board.requestPaint()
    onPickedChanged: board.requestPaint()
    onHoverChanged: if (!editing) board.requestPaint()
    onKChanged: board.requestPaint()

    Item {
        id: keys
        focus: layer.active
        Keys.onPressed: function(event) {
            if (event.key === Qt.Key_Escape) { layer.editing ? layer.finish() : layer.cancel(); event.accepted = true }
            else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) { layer.finish(); event.accepted = true }
            else if (event.key === Qt.Key_Backspace || event.key === Qt.Key_Delete) {
                var next = layer.points.slice()
                if (layer.editing) { if (layer.picked >= 0 && next.length > 2) { next.splice(layer.picked, 1); layer.picked = -1 } }
                else next.pop()
                layer.points = next
                event.accepted = true
            }
        }
    }
    Canvas {
        id: board
        // Sobra em volta: o desenho pode passar da página.
        x: -60; y: -60
        width: layer.width + 120; height: layer.height + 120
        onPaint: {
            var c = getContext("2d")
            c.reset()
            if (!layer.active || !layer.points.length) return
            var k = layer.k, X = function(p) { return p[0] * k + 60 }, Y = function(p) { return p[1] * k + 60 }
            var list = layer.points, n = list.length
            c.beginPath()
            c.moveTo(X(list[0].p), Y(list[0].p))
            for (var i = 1; i < n + (layer.closed ? 1 : 0); ++i) {
                var a = list[i - 1], b = list[i % n]
                c.bezierCurveTo(X(a.b), Y(a.b), X(b.a), Y(b.a), X(b.p), Y(b.p))
            }
            if (!layer.editing && layer.hover && !pointer.pressed)
                c.bezierCurveTo(X(list[n - 1].b), Y(list[n - 1].b), X(layer.hover), Y(layer.hover), X(layer.hover), Y(layer.hover))
            c.strokeStyle = "#FFFFFF"; c.lineWidth = 4; c.stroke()
            c.strokeStyle = "#2C4BFA"; c.lineWidth = 2; c.stroke()
            list.forEach(function(point, index) {
                var chosen = index === layer.picked || (!layer.editing && index === n - 1)
                if (chosen) [point.a, point.b].forEach(function(handle) {
                    if (String(handle) === String(point.p)) return
                    c.beginPath(); c.moveTo(X(point.p), Y(point.p)); c.lineTo(X(handle), Y(handle)); c.strokeStyle = "#EA580C"; c.lineWidth = 1.5; c.stroke()
                    c.beginPath(); c.arc(X(handle), Y(handle), 5, 0, Math.PI * 2); c.fillStyle = "#EA580C"; c.fill()
                })
                c.beginPath(); c.rect(X(point.p) - 5, Y(point.p) - 5, 10, 10)
                c.fillStyle = chosen ? "#2C4BFA" : "#FFFFFF"; c.fill()
                c.strokeStyle = index === 0 && !layer.editing ? "#16A34A" : "#2C4BFA"; c.lineWidth = 2; c.stroke()
            })
        }
    }
    MouseArea {
        id: pointer
        objectName: "penPointer"
        property var held: null
        x: -60; y: -60
        width: layer.width + 120; height: layer.height + 120
        enabled: layer.active
        hoverEnabled: true
        preventStealing: true
        cursorShape: Qt.CrossCursor
        function local(mouse) { return {"x": mouse.x - 60, "y": mouse.y - 60} }
        function place(at) { return [at.x / layer.k, at.y / layer.k] }
        onPressed: function(mouse) {
            keys.forceActiveFocus()
            var at = local(mouse), p = place(at), found = layer.hit(at)
            if (layer.editing) {
                if (found) { layer.picked = found.index; held = found }
                else if (layer.split(at)) held = {"part": "p", "index": layer.picked}
                else layer.picked = -1
                return
            }
            if (found && found.part === "p" && found.index === 0 && layer.points.length > 2) { layer.finish(true); return }
            layer.points = layer.points.concat([{"p": p, "a": p, "b": p}])
            held = {"part": "new", "index": layer.points.length - 1}
        }
        onPositionChanged: function(mouse) {
            var p = place(local(mouse))
            layer.hover = p
            if (!pressed || !held) return
            var here = layer.points[held.index], mirror = function(q) { return [2 * here.p[0] - q[0], 2 * here.p[1] - q[1]] }
            if (held.part === "new") { if (Math.hypot(p[0] - here.p[0], p[1] - here.p[1]) * layer.k > 4) layer.change(held.index, {"b": p, "a": mirror(p)}) }
            else if (held.part === "p") {
                var dx = p[0] - here.p[0], dy = p[1] - here.p[1]
                layer.change(held.index, {"p": p, "a": [here.a[0] + dx, here.a[1] + dy], "b": [here.b[0] + dx, here.b[1] + dy]})
            } else {
                // Alt quebra a curva: cada alça anda sozinha.
                var values = {}
                values[held.part] = p
                if (!(mouse.modifiers & Qt.AltModifier)) values[held.part === "a" ? "b" : "a"] = mirror(p)
                layer.change(held.index, values)
            }
        }
        onReleased: held = null
        onCanceled: held = null
        onDoubleClicked: function(mouse) {
            var found = layer.hit(local(mouse))
            if (layer.editing) { if (found && found.part === "p") layer.smooth(found.index) }
            else { layer.points = layer.points.slice(0, Math.max(0, layer.points.length - 1)); layer.finish() }
        }
    }
    Rectangle {
        // Fica no alto da parte visível da página.
        readonly property var corner: layer.active ? layer.mapFromItem(layer.host.contentItem, layer.host.width / 2, 0) : {"x": 0, "y": 0}
        x: Math.max(0, (layer.width - width) / 2)
        y: 10
        width: tools.implicitWidth + 24; height: 40; radius: 10
        color: "#1E293B"
        Row {
            id: tools
            anchors.centerIn: parent
            spacing: 10
            Label { anchors.verticalCenter: parent.verticalCenter; color: "#FFFFFF"; font.pixelSize: 12
                    text: layer.editing ? "Arraste os pontos. Clique no traço põe um ponto; duplo clique curva; Delete tira." : "Clique: canto. Arrastar: curva. Clique no ponto verde: fecha." }
            Button { objectName: "penDone"; text: "Concluir"; highlighted: true; enabled: layer.points.length > 1; onClicked: layer.finish() }
            Button { text: "Cancelar"; onClicked: layer.cancel() }
        }
    }
}
