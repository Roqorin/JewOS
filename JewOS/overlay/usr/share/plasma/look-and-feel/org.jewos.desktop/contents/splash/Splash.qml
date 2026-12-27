/*
 * JewOS splash — Israel night sky, Star of David, JewOS wordmark and
 * five breathing diamonds mirroring the Plymouth boot theme.
 */
import QtQuick
import QtQuick.Layouts
import org.kde.kirigami as Kirigami

Rectangle {
    id: root
    color: "#040B1E"
    property int stage: 1

    Image {
        id: backdrop
        anchors.fill: parent
        source: "images/background.jpg"
        fillMode: Image.PreserveAspectCrop
        asynchronous: false
        opacity: 0
        Behavior on opacity { NumberAnimation { duration: 600; easing.type: Easing.OutCubic } }
        Component.onCompleted: opacity = 1
    }

    // subtle vignette so the wordmark always reads cleanly
    Rectangle {
        anchors.fill: parent
        gradient: Gradient {
            GradientStop { position: 0.0; color: Qt.rgba(0.016, 0.043, 0.118, 0.25) }
            GradientStop { position: 0.45; color: Qt.rgba(0.016, 0.043, 0.118, 0.05) }
            GradientStop { position: 1.0; color: Qt.rgba(0.008, 0.024, 0.071, 0.55) }
        }
    }

    Item {
        id: content
        anchors.fill: parent
        opacity: 0
        Component.onCompleted: introAnimation.start()

        Image {
            id: star
            source: "images/star.png"
            sourceSize.height: Math.round(root.height * 0.20)
            sourceSize.width: Math.round(root.height * 0.20)
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.round(root.height * 0.13)
            smooth: true
            transformOrigin: Item.Center
            SequentialAnimation on opacity {
                loops: Animation.Infinite
                NumberAnimation { from: 0.62; to: 1.0; duration: 1600; easing.type: Easing.InOutSine }
                NumberAnimation { from: 1.0; to: 0.62; duration: 1600; easing.type: Easing.InOutSine }
            }
            SequentialAnimation on rotation {
                loops: Animation.Infinite
                NumberAnimation { from: -2.5; to: 2.5; duration: 3200; easing.type: Easing.InOutSine }
                NumberAnimation { from: 2.5; to: -2.5; duration: 3200; easing.type: Easing.InOutSine }
            }
        }

        Image {
            id: wordmark
            source: "images/wordmark.png"
            sourceSize.width: Math.round(root.width * 0.36)
            fillMode: Image.PreserveAspectFit
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.round(root.height * 0.39)
            smooth: true
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.round(root.height * 0.565)
            text: "Загружается Израиль…"
            color: "#F5D77A"
            font.pixelSize: Math.max(14, Math.round(root.height * 0.020))
            font.weight: Font.Medium
            style: Text.Raised
            styleColor: Qt.rgba(0, 0, 0, 0.55)
        }

        Row {
            id: dots
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.round(root.height * 0.635)
            spacing: Math.round(root.height * 0.013)
            Repeater {
                model: 5
                Rectangle {
                    required property int index
                    width: Math.round(root.height * 0.022)
                    height: width
                    radius: 3
                    rotation: 45
                    color: "#F5D77A"
                    opacity: 0.25
                    SequentialAnimation on opacity {
                        loops: Animation.Infinite
                        PauseAnimation { duration: index * 180 }
                        NumberAnimation { from: 0.22; to: 1.0; duration: 420; easing.type: Easing.OutQuad }
                        NumberAnimation { from: 1.0; to: 0.22; duration: 620; easing.type: Easing.InQuad }
                        PauseAnimation { duration: 560 - index * 60 }
                    }
                    // brighten with real Plasma startup stages when available
                    scale: root.stage >= index + 1 ? 1.18 : 1.0
                    Behavior on scale { NumberAnimation { duration: 180 } }
                }
            }
        }

        Text {
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            anchors.bottomMargin: Math.round(root.height * 0.035)
            text: "JewOS 1.0 · Debian 13.8 Trixie · KDE Plasma 6"
            color: Qt.rgba(0.78, 0.85, 0.96, 0.72)
            font.pixelSize: Math.max(11, Math.round(root.height * 0.014))
        }
    }

    ParallelAnimation {
        id: introAnimation
        NumberAnimation { target: content; property: "opacity"; from: 0; to: 1; duration: 900; easing.type: Easing.OutCubic }
        NumberAnimation { target: content; property: "scale"; from: 0.97; to: 1; duration: 1100; easing.type: Easing.OutCubic }
    }
}
