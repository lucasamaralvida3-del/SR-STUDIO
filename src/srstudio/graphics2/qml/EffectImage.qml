import QtQuick

// Figura pronta de um item com efeitos, maior que o item: sobra espaço para a sombra e o contorno.
// Enquanto a nova é desenhada, a anterior continua na tela (senão o item pisca a cada ajuste).
Item {
    id: effect
    property var picture: null
    property real sideways: 1
    property real updown: 1
    property url shown: ""
    property var place: ({"l": 0, "t": 0, "r": 0, "b": 0})
    anchors.fill: parent

    component Layer: Image {
        property var room: effect.place
        x: -Number(room.l) * effect.sideways
        y: -Number(room.t) * effect.updown
        width: effect.width + (Number(room.l) + Number(room.r)) * effect.sideways
        height: effect.height + (Number(room.t) + Number(room.b)) * effect.updown
        fillMode: Image.Stretch
        asynchronous: true
        smooth: true
        mipmap: true
    }
    Layer { source: effect.shown; visible: next.status !== Image.Ready }
    Layer {
        id: next
        source: effect.picture ? effect.picture.url : ""
        room: effect.picture || effect.place
        onStatusChanged: if (status === Image.Ready) { effect.place = effect.picture; effect.shown = source }
    }
}
