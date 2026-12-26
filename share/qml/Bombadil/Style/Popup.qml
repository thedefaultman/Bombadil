import QtQuick
import QtQuick.Templates as T
import Bombadil

// Generic floating surface: overlay color, 12 px radius, soft shadow, fades in.
T.Popup {
    id: control

    implicitWidth: Math.max(implicitBackgroundWidth + leftInset + rightInset,
                            implicitContentWidth + leftPadding + rightPadding)
    implicitHeight: Math.max(implicitBackgroundHeight + topInset + bottomInset,
                             implicitContentHeight + topPadding + bottomPadding)

    padding: Theme.gap

    background: Rectangle {
        radius: Theme.radius
        color: Theme.overlay
        border.color: Theme.borderStrong

        Shadow { radius: Theme.radius }
    }

    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: Theme.fast }
    }
    exit: Transition {
        NumberAnimation { property: "opacity"; from: 1; to: 0; duration: Theme.fast }
    }

    // The window's menu does not see a press on a popup: this one says where it was (Pointed.qml).
    PointHandler {
        property point from
        property point at
        parent: control.contentItem ? control.contentItem.parent : null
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
        parent: control.contentItem ? control.contentItem.parent : null
        acceptedDevices: PointerDevice.TouchScreen
        onPressedChanged: if (pressed) Pointed.popupPressed()
        onLongPressed: Pointed.popupAsked(parent, point.position.x, point.position.y)
    }

    T.Overlay.modal: Rectangle {
        color: Theme.alpha(Theme.sunken, 0.6)
        Behavior on opacity { NumberAnimation { duration: Theme.normal } }
    }
    T.Overlay.modeless: Rectangle {
        color: Theme.alpha(Theme.sunken, 0.25)
        Behavior on opacity { NumberAnimation { duration: Theme.normal } }
    }
}
