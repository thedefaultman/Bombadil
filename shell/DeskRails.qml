pragma ComponentBehavior: Bound
import Quickshell
import Quickshell.Wayland
import QtQuick
import Bombadil as Kit
import "DeskTheme.js" as T

// The two rails on one screen: a window each side on the Bottom layer, under every app window
// and over the wallpaper. They reserve nothing (the bar's zone is the only one), stop where the
// bar's zone starts, and take input only where a card is. On a screen the desk does not live on,
// or while a full-screen window has the stage, there is no window at all.
Scope {
    id: rails
    required property var desk      // a DeskState
    property var screen: null
    property bool active: true
    // A right-click on a card (a long press on a touchscreen): its rows, at a place on the screen.
    signal menuAsked(var rows, real x, real y)

    component Side: PanelWindow {
        id: win
        required property string side
        screen: rails.screen
        visible: rails.active && !rails.desk.capsule && rail.shown
        anchors { top: true; bottom: true; left: side === "left"; right: side === "right" }
        margins { top: T.railTop; left: T.railMargin; right: T.railMargin }
        implicitWidth: T.cardWidth
        exclusionMode: ExclusionMode.Normal
        exclusiveZone: 0
        color: "transparent"
        WlrLayershell.layer: WlrLayer.Bottom
        WlrLayershell.namespace: "bombadil-desk-" + side
        mask: Region { item: rail.hitArea }

        DeskRail {
            id: rail
            desk: rails.desk
            side: win.side
            width: T.cardWidth
            height: win.height
        }

        // Copying a card's words (the menu is drawn by the bar). Left presses go on to the cards.
        // (A handler inside the MouseArea would make Qt give it the left presses too: it has an item of its own.)
        MouseArea {
            anchors.fill: parent
            acceptedButtons: Qt.RightButton
            onClicked: mouse => win.menuAt(mouse.x, mouse.y)
        }
        Item {
            anchors.fill: parent
            TapHandler {
                acceptedDevices: PointerDevice.TouchScreen
                onLongPressed: win.menuAt(point.position.x, point.position.y)
            }
        }
        function menuAt(x, y) {
            const rows = Kit.Pointed.rows(win.contentItem, x, y)
            if (rows.length === 0 || !rails.screen) return
            const left = side === "left" ? T.railMargin : rails.screen.width - T.railMargin - T.cardWidth
            rails.menuAsked(rows, left + x, T.railTop + y)
        }
    }

    Side { side: "left" }
    Side { side: "right" }
}
