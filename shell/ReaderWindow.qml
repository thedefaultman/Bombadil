import QtQuick
import Quickshell
import Quickshell.Wayland
import Bombadil as Kit

// The reading panel's surface: down the right edge of the screen the person was on when they opened it. It reserves its
// width, so windows make room; on a narrow screen it covers them instead. In the Top layer, so a full-screen window
// stays over it. It takes the keyboard only while the pointer is over it (to select and Ctrl+C), and gives it back
// when the pointer leaves.
PanelWindow {
    id: reader
    required property var conv

    readonly property var on: {
        for (const s of Quickshell.screens) if (s.name === conv.screen) return s
        return Quickshell.screens.length > 0 ? Quickshell.screens[0] : null
    }
    screen: on
    readonly property int across: conv.widthFor(on ? on.width : 1280)
    readonly property bool narrow: conv.narrow(on ? on.width : 1280)

    anchors { top: true; right: true; bottom: true }
    margins { bottom: reader.conv.footRoom }
    implicitWidth: across
    color: "transparent"
    WlrLayershell.layer: WlrLayer.Top
    WlrLayershell.namespace: "bombadil-reader"
    WlrLayershell.keyboardFocus: over.hovered ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
    exclusiveZone: narrow ? 0 : across
    signal menuAsked(var rows, real x, real y)     // for the bar's menu, at a place on the screen

    ReadingPanel {
        conv: reader.conv
        onMenuAsked: (rows, x, y) => reader.menuAsked(rows, (reader.on ? reader.on.width : 1280) - reader.across + x, y)
        width: parent.width
        height: parent.height
        // It slides in from the edge (at once under reduced motion).
        property bool here: false
        x: here ? 0 : width
        Behavior on x { NumberAnimation { duration: Kit.Theme.normal; easing.type: Easing.OutCubic } }
        Component.onCompleted: here = true
        HoverHandler { id: over }
    }
}
