import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// Above the pill while the browser is the person's: "You have the browser" after they took it or the machine
// handed it over, or "Yours: Send" while a button there waits for their own press. Continue says "continue"
// for them, and Done is for when nothing is to go on.
//
// Why it is shaped this way:
// - It is a row of its own and not words on the line. The line belongs to the turn, its ending and the news,
//   and this has to stay true through all of them, for as long as agentd says so (PillState.wheel).
// - The words stand on glass, as the line's do, because whatever window is behind the bar shows between
//   chips. They are plain ink with no mark: white is the person, and the only orange is the chip that gives
//   the browser back.
// - The words are what gives way in a narrow bar. A button on somebody's page can have a long name, and
//   neither chip may be pushed out by it.
// - A press on the words shows the browser. Details, or another panel, can stand in front of it while the row
//   still speaks of a button there. It only shows, so nothing happens when the browser is on screen already.
// - It is as wide as the pill beside a window (360) at the least, so that its chips stay where they are when
//   the words change or Continue goes, and a second click does not land on another chip.
Rectangle {
    id: row
    objectName: "wheelRow"
    required property var pill       // a PillState

    visible: pill.wheel.on
    implicitWidth: Math.max(360, content.implicitWidth + content.anchors.leftMargin + inset)
    implicitHeight: Kit.Theme.chipHeight + 2 * inset
    readonly property int inset: 5   // between the edge of the row and its chips, on every side they touch
    radius: implicitHeight / 2       // so the last chip's round end follows the row's
    color: Kit.Theme.glassLine
    border.width: 1
    border.color: Kit.Theme.border

    // The two chips look as a notice's do. `primary` is the orange one.
    component Chip: Rectangle {
        property bool copySkip: true     // (a button: its label is not words to copy)
        id: chip
        property string label: ""
        property bool primary: false
        signal pressed()

        implicitWidth: words.implicitWidth + 28
        implicitHeight: Kit.Theme.chipHeight
        radius: implicitHeight / 2
        color: tap.pressed ? Kit.Theme.borderStrong : hover.hovered ? Kit.Theme.overlay
             : (primary ? Kit.Theme.glassRaised : Kit.Theme.glassChip)
        border.width: 1
        border.color: !primary ? Kit.Theme.border : hover.hovered ? Kit.Theme.accentHover : Kit.Theme.accent
        Behavior on border.color { ColorAnimation { duration: Kit.Theme.fast } }
        Accessible.role: Accessible.Button
        Accessible.name: label

        Text {
            id: words
            anchors.centerIn: parent
            text: chip.label
            color: chip.primary ? Kit.Theme.fg : Kit.Theme.muted
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.smallSize
            textFormat: Text.PlainText
        }
        HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
        TapHandler {
            id: tap
            gesturePolicy: TapHandler.ReleaseWithinBounds
            onTapped: chip.pressed()
        }
    }

    RowLayout {
        id: content
        anchors { fill: parent; margins: row.inset; leftMargin: 18 }   // (the words start where the line's do)
        spacing: 8

        Text {
            objectName: "wheelLine"
            Layout.fillWidth: true
            Layout.rightMargin: 6
            // Said by agentd, but the button's name in it is the page's: plain text, never markup.
            text: row.pill.wheel.line
            color: Kit.Theme.fg
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.lineSize
            textFormat: Text.PlainText
            elide: Text.ElideRight
            maximumLineCount: 1
            Accessible.role: Accessible.Button
            Accessible.name: text
            TapHandler { onTapped: row.pill.wheelShow() }
        }
        Chip {
            objectName: "wheelContinue"
            visible: !row.pill.continuing   // one "continue" at a time; it comes back if that one is dropped
            label: "Continue"
            primary: true
            onPressed: row.pill.continueTurn()
        }
        Chip {
            objectName: "wheelDone"
            label: "Done"
            onPressed: row.pill.wheelDone()
        }
    }
}
