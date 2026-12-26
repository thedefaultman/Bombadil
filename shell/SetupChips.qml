import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// The chips under the setup line: which AI runs the machine (two big chips on first boot),
// Sign in, Show sign-in, Wi-Fi, and Resume or Raise the limit under the resting line. A click sends
// the chip's id to agentd.
RowLayout {
    id: chips
    required property var pill

    visible: pill.setupActions.length > 0 && (pill.mode === "setup" || pill.mode === "resting") && !pill.noticeShown   // a warning over the line hides its chips
    spacing: 8

    // The pointer on the chips holds the line above them, and so themselves: they do not leave from under a hand
    // that has come to press one. Counted once, and let go the moment they hide (a hidden item gets no hover-out).
    property bool held: false
    function hold(on) {
        if (on === held) return
        held = on
        pill.hovers = Math.max(0, pill.hovers + (on ? 1 : -1))
    }
    onVisibleChanged: if (!visible) hold(false)
    Component.onDestruction: hold(false)
    HoverHandler { onHoveredChanged: chips.hold(hovered) }

    Repeater {
        model: chips.pill.setupActions
        Rectangle {
            id: chip
            required property var modelData
            readonly property bool big: modelData.style === "big"
            readonly property bool primary: modelData.style === "primary"
            property bool copySkip: true     // (a button: its label is not words to copy)
            objectName: "setupChip"
            implicitWidth: Math.max(big ? 132 : 0, label.implicitWidth + (big ? 48 : 28))
            implicitHeight: big ? 46 : 30
            radius: implicitHeight / 2
            color: tap.pressed ? Kit.Theme.borderStrong : hover.hovered ? Kit.Theme.border : (big || primary ? Kit.Theme.glassRaised : Kit.Theme.glassChip)
            border.width: 1
            border.color: big || primary ? (hover.hovered ? Kit.Theme.accentHover : Kit.Theme.accent) : Kit.Theme.border
            Behavior on border.color { ColorAnimation { duration: Kit.Theme.normal } }

            Text {
                id: label
                font.family: Kit.Theme.fontFamily
                anchors.centerIn: parent
                text: chip.modelData.label
                color: chip.big || chip.primary ? Kit.Theme.fg : Kit.Theme.muted
                font.pixelSize: chip.big ? 17 : 13
                font.weight: chip.big ? Font.DemiBold : Font.Normal
                textFormat: Text.PlainText
            }
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler {
                id: tap
                gesturePolicy: TapHandler.ReleaseWithinBounds
                onTapped: chips.pill.setupAction(chip.modelData.id)
            }
        }
    }
}
