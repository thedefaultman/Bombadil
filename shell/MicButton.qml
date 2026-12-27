import QtQuick
import Bombadil as Kit

// The mic in the pill (TalkState.qml). Press and hold to talk and let go to send, or press once, talk, and press
// again. It turns white while it listens, the person's colour, with a ring as wide as their voice.
Item {
    id: mic
    required property var talk
    property bool copySkip: true       // (a button, not words to copy)
    readonly property bool live: talk.listening
    implicitWidth: 28
    implicitHeight: 28

    // How loud the voice is, as a ring around the button (a still ring under reduced motion).
    Rectangle {
        objectName: "micRing"
        visible: mic.live
        anchors.centerIn: parent
        readonly property real grown: Kit.Theme.reducedMotion ? 0.5 : mic.talk.level
        width: 30 + Math.round(10 * grown)
        height: width
        radius: width / 2
        color: Kit.Theme.alpha(Kit.Theme.fg, 0.18)
        Behavior on width { NumberAnimation { duration: Kit.Theme.fast } }
    }
    Rectangle {
        anchors.fill: parent
        radius: height / 2
        color: mic.live ? Kit.Theme.fg : (area.containsMouse ? Kit.Theme.raised : "transparent")
    }
    Kit.Icon {
        anchors.centerIn: parent
        name: "mic"
        size: 16
        color: mic.live ? Kit.Theme.bg : (mic.talk.busy || area.containsMouse ? Kit.Theme.fg : Kit.Theme.muted)
    }
    MouseArea {
        id: area
        objectName: "micArea"
        anchors.fill: parent
        anchors.margins: -4
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onPressed: mic.talk.press()
        onReleased: mic.talk.release()
        onCanceled: mic.talk.release()
    }
    Accessible.role: Accessible.Button
    Accessible.name: "Talk"
    Accessible.onPressAction: { mic.talk.press(); mic.talk.release() }
}
