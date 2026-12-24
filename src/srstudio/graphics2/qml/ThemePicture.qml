import QtQuick

// Miniatura de um encarte: o fundo e, por cima, o selo do tema.
Item {
    id: picture
    property var theme: null
    clip: true
    Image {
        anchors.fill: parent
        source: picture.theme ? picture.theme.picture : ""
        asynchronous: true
        smooth: true; mipmap: true
        fillMode: Image.PreserveAspectCrop
    }
    Image {
        readonly property var box: picture.theme && picture.theme.box ? picture.theme.box : [0, 0, 0, 0]
        visible: !!(picture.theme && picture.theme.seal)
        x: picture.width * box[0]; y: picture.height * box[1]
        width: picture.width * box[2]; height: picture.height * box[3]
        source: visible ? picture.theme.seal : ""
        asynchronous: true
        smooth: true; mipmap: true
        fillMode: Image.PreserveAspectFit
    }
}
