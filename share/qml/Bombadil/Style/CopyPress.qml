import QtQuick
import Bombadil

// A popup stands above the window's own handlers, so it says itself where it was right-clicked or long-pressed
// (Pointed.qml). Popup, Dialog and Drawer hold one, over their own item `surface`.
Item {
    id: root

    property Item surface: null

    // On top of the popup, or a list or a scroll pane under a finger keeps the press to itself.
    parent: surface
    anchors.fill: parent
    z: 100

    // On the popup's item, so that an item of the app's that takes a right-click of its own keeps it.
    PointHandler {
        property point from
        property point at
        parent: root.surface
        acceptedButtons: Qt.RightButton
        acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
        onActiveChanged: {
            if (active) {
                Pointed.popupPressed()
                from = at = point.position
            } else if (Math.abs(at.x - from.x) < 10 && Math.abs(at.y - from.y) < 10) {
                Pointed.popupAsked(parent, at.x, at.y)
            }
        }
        onPointChanged: if (active) at = point.position
    }
    TapHandler {
        acceptedDevices: PointerDevice.TouchScreen
        onPressedChanged: if (pressed) Pointed.popupPressed()
        onLongPressed: if (!Pointed.onButton(root.surface, point.position.x, point.position.y))
                           Pointed.popupAsked(root.surface, point.position.x, point.position.y)
    }
}
