import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// What one turn ran: each step in plain words with the exact command under it, its output folded, as `bombadil watch`
// draws it in a terminal. The command can be copied; the output can be opened and selected.
Column {
    id: all
    property var conv: null
    property string entryId: ""
    readonly property var found: conv && conv.steps[entryId] ? conv.steps[entryId] : null
    spacing: 8

    Text {
        visible: all.found === null || all.found.missing || all.found.steps.length === 0
        text: all.found === null ? "Reading what it did…"
            : all.found.missing ? "The record of this turn is gone." : "It ran nothing."
        color: Kit.Theme.muted
        font.family: Kit.Theme.fontFamily
        font.pixelSize: Kit.Theme.smallSize
        textFormat: Text.PlainText
    }

    Repeater {
        model: all.found ? all.found.steps : []
        delegate: ColumnLayout {
            id: step
            required property var modelData
            required property int index
            readonly property bool shown: all.conv.shownOutput[key] === true
            readonly property string key: all.conv.copyKey(all.entryId, null, index)
            width: all.width
            spacing: 4

            Text {
                objectName: "stepWords"
                Layout.fillWidth: true
                text: step.modelData.words
                      + (step.modelData.risk === "irreversible" ? "  (cannot be undone)"
                         : step.modelData.risk === "system" ? "  (system)" : "")
                color: step.modelData.risk === "irreversible" ? Kit.Theme.badInk
                     : step.modelData.risk === "system" ? Kit.Theme.warnInk : Kit.Theme.fg
                wrapMode: Text.Wrap
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.smallSize
                textFormat: Text.PlainText
            }
            Rectangle {
                visible: step.modelData.command !== ""
                Layout.fillWidth: true
                implicitHeight: run.implicitHeight + 12
                radius: Kit.Theme.radiusSmall
                color: Kit.Theme.sunken
                RowLayout {
                    id: run
                    anchors { left: parent.left; right: parent.right; top: parent.top; margins: 6; leftMargin: 10 }
                    TextEdit {
                        objectName: "stepCommand"
                        Layout.fillWidth: true
                        readOnly: true
                        selectByMouse: true
                        textFormat: TextEdit.PlainText
                        wrapMode: TextEdit.WrapAtWordBoundaryOrAnywhere
                        text: step.modelData.command
                        color: Kit.Theme.muted
                        selectionColor: Kit.Theme.borderActive
                        selectedTextColor: Kit.Theme.fg
                        font.family: Kit.Theme.monoFamily
                        font.pixelSize: Kit.Theme.captionSize
                    }
                    LineButton {
                        objectName: "copyCommand"
                        Layout.alignment: Qt.AlignTop
                        label: all.conv.copied[step.key] === undefined ? "Copy"
                             : all.conv.copied[step.key] ? "Copied" : "Could not copy"
                        onClicked: all.conv.copy(all.entryId, null, step.index)
                    }
                }
            }
            Text {
                visible: step.modelData.why !== "" || step.modelData.after !== ""
                Layout.fillWidth: true
                text: [step.modelData.why, step.modelData.after].filter(s => s !== "").join("\n")
                color: step.modelData.after !== "" ? Kit.Theme.warnInk : Kit.Theme.muted
                wrapMode: Text.Wrap
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.captionSize
                textFormat: Text.PlainText
            }
            RowLayout {
                visible: step.modelData.outcome !== "" || step.modelData.output !== ""
                Layout.fillWidth: true
                Text {
                    text: step.modelData.outcome
                    color: step.modelData.outcome.startsWith("failed") ? Kit.Theme.badInk : Kit.Theme.muted
                    font.family: Kit.Theme.fontFamily
                    font.pixelSize: Kit.Theme.captionSize
                    textFormat: Text.PlainText
                }
                Item { Layout.fillWidth: true }
                LineButton {
                    objectName: "showOutput"
                    visible: step.modelData.output !== ""
                    quiet: true
                    label: step.shown ? "Hide output" : "Show output"
                    onClicked: { all.conv.unfolding(all.entryId); all.conv.toggleOutput(step.key) }
                }
            }
            TextEdit {
                objectName: "stepOutput"
                visible: step.shown
                Layout.fillWidth: true
                readOnly: true
                selectByMouse: true
                textFormat: TextEdit.PlainText
                wrapMode: TextEdit.WrapAtWordBoundaryOrAnywhere
                text: step.modelData.output
                color: Kit.Theme.faint
                selectionColor: Kit.Theme.borderActive
                selectedTextColor: Kit.Theme.fg
                font.family: Kit.Theme.monoFamily
                font.pixelSize: Kit.Theme.captionSize
            }
        }
    }

    // Everything the turn read, yours told apart from what came from outside.
    Text {
        width: all.width
        visible: all.found !== null && all.found.read.length > 0
        text: all.found ? ["Yours", "From outside"].map((head, i) => {
                  const names = all.found.read.filter(r => r.outside === (i === 1))
                                     .map(r => r.label + (r.origin ? " (from " + r.origin + ")" : ""))
                  return names.length > 0 ? head + ": " + names.join(", ") : ""
              }).filter(s => s !== "").join("\n") : ""
        color: Kit.Theme.muted
        wrapMode: Text.Wrap
        font.family: Kit.Theme.fontFamily
        font.pixelSize: Kit.Theme.captionSize
        textFormat: Text.PlainText
    }
}
