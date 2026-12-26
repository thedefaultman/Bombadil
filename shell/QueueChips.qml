import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// The asks that are not on the line, as grey chips (docs/design/several-tasks.md): the others that run ("also", the x
// stops one), the ones that ended while others ran ("done", a press reads it), and the ones waiting their turn ("next",
// or when or after what they run; the x drops one, and "run now" starts one that only waits for a task).
// They wrap to a second row rather than run past the bar, where a click would reach the window behind.
Flow {
    id: chips
    required property var pill
    readonly property bool narrow: Layout.maximumWidth < 420      // beside a window the bar is about 360
    readonly property int textWidth: narrow ? 100 : pill.queue.length + pill.also.length + pill.done.length > 2 ? 150 : 260
    // As wide as the chips side by side, up to what the bar gives: a Flow says nothing of that by itself.
    readonly property real oneRow: {
        let width = 0, count = 0
        for (const c of chips.children) if (c.implicitWidth > 0) { width += c.implicitWidth; count++ }
        return Math.ceil(width) + Math.max(0, count - 1) * spacing
    }

    Layout.preferredWidth: oneRow
    visible: pill.queue.length > 0 || pill.also.length > 0 || pill.done.length > 0
    spacing: 6

    component Chip: Rectangle {
        id: chip
        property string label: ""
        property string words: ""
        property string action: ""       // a word to press between the words and the x
        signal pressed()                 // on the words
        signal acted()
        signal removed()
        implicitWidth: row.implicitWidth + 24
        implicitHeight: Kit.Theme.chipHeight
        radius: implicitHeight / 2
        color: Kit.Theme.glassChip
        border.width: 1
        border.color: Kit.Theme.border

        RowLayout {
            id: row
            anchors.centerIn: parent
            spacing: 8
            Text {
                font.family: Kit.Theme.fontFamily
                Layout.maximumWidth: chips.narrow ? 120 : 180
                text: chip.label
                textFormat: Text.PlainText
                elide: Text.ElideRight
                color: Kit.Theme.faint
                font.pixelSize: Kit.Theme.captionSize
            }
            Text {
                font.family: Kit.Theme.fontFamily
                Layout.maximumWidth: chips.textWidth
                text: chip.words
                color: Kit.Theme.muted
                font.pixelSize: Kit.Theme.smallSize
                textFormat: Text.PlainText
                elide: Text.ElideRight
                TapHandler { margin: 6; gesturePolicy: TapHandler.ReleaseWithinBounds; onTapped: chip.pressed() }
            }
            Repeater {
                model: chip.action !== "" ? 1 : 0
                Text {
                    objectName: "chipAction"
                    font.family: Kit.Theme.fontFamily
                    text: chip.action
                    color: run.hovered ? Kit.Theme.fg : Kit.Theme.accent
                    font.pixelSize: Kit.Theme.captionSize
                    HoverHandler { id: run; cursorShape: Qt.PointingHandCursor; margin: 6 }
                    TapHandler { margin: 6; gesturePolicy: TapHandler.ReleaseWithinBounds; onTapped: chip.acted() }
                }
            }
            Text {
                font.family: Kit.Theme.fontFamily
                text: "×"
                color: remove.hovered ? Kit.Theme.fg : Kit.Theme.muted
                font.pixelSize: 15
                HoverHandler { id: remove; cursorShape: Qt.PointingHandCursor; margin: 6 }
                TapHandler { margin: 6; gesturePolicy: TapHandler.ReleaseWithinBounds; onTapped: chip.removed() }
            }
        }
    }

    Repeater {
        model: chips.pill.also
        Chip {
            required property var modelData
            objectName: "alsoChip"
            label: "also"
            words: chips.pill.queueText(modelData.prompt)
            onRemoved: chips.pill.stopTask(modelData.turn)
        }
    }
    Repeater {
        model: chips.pill.done
        Chip {
            required property var modelData
            objectName: "doneChip"
            label: "done"
            words: chips.pill.queueText(modelData.prompt)
            onPressed: chips.pill.readDone(modelData.turn)
            onRemoved: chips.pill.dismissDone(modelData.turn)
        }
    }
    Repeater {
        model: chips.pill.queue
        Chip {
            required property var modelData
            objectName: "queuedChip"
            label: modelData.wait || "next"
            words: chips.pill.queueText(modelData.prompt)
            action: modelData.now === true ? "run now" : ""
            onActed: chips.pill.runNow(modelData.turn)
            onRemoved: chips.pill.unqueue(modelData.turn)
        }
    }
}
