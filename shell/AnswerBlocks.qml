import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// One answer as the reader of marks (blocks.py) read it. Every run is escaped before it is drawn, so nothing an answer
// quotes can be HTML, an image or a link to press: a link's address is written beside its words. Text is selectable.
Column {
    id: answer
    property var blocks: []
    property var conv: null
    property string entryId: ""
    spacing: 8

    function esc(s) {
        return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;")
    }

    function rich(runs) {
        let out = ""
        for (const r of runs || []) {
            let t = esc(r.t).replace(/\n/g, "<br>")
            if (r.c)
                t = "<span style=\"font-family:'" + Kit.Theme.monoFamily + "'; font-size:" + Kit.Theme.smallSize
                    + "px; background-color:" + Kit.Theme.sunken + ";\">" + t + "</span>"
            if (r.b) t = "<b>" + t + "</b>"
            if (r.i) t = "<i>" + t + "</i>"
            if (r.u) t += " <span style=\"color:" + Kit.Theme.muted + ";\">(" + esc(r.u) + ")</span>"
            out += t
        }
        return "<span style=\"white-space:pre-wrap;\">" + out + "</span>"
    }

    // Read-only, selectable words.
    component Words: TextEdit {
        readOnly: true
        selectByMouse: true
        wrapMode: TextEdit.Wrap
        textFormat: TextEdit.RichText
        color: Kit.Theme.fg
        selectionColor: Kit.Theme.borderActive
        selectedTextColor: Kit.Theme.fg
        font.family: Kit.Theme.fontFamily
        font.pixelSize: Kit.Theme.lineSize
    }

    Repeater {
        model: answer.blocks
        delegate: Loader {
            id: slot
            required property var modelData
            required property int index
            readonly property var block: modelData
            width: answer.width
            sourceComponent: block.kind === "code" ? codeBlock
                           : block.kind === "table" ? tableBlock
                           : block.kind === "rule" ? ruleBlock
                           : block.kind === "li" ? itemBlock
                           : wordsBlock
        }
    }

    Component {
        id: wordsBlock
        Item {
            readonly property var block: parent ? parent.block : ({})
            readonly property bool quoted: block.kind === "quote"
            implicitHeight: words.implicitHeight + (block.kind === "h" ? 4 : 0)
            Rectangle {
                visible: parent.quoted
                width: 3
                height: parent.height
                radius: 1.5
                color: Kit.Theme.borderStrong
            }
            Words {
                id: words
                objectName: "words"
                anchors.bottom: parent.bottom
                x: parent.quoted ? 14 : 0
                width: parent.width - x
                text: answer.rich(parent.block.runs)
                color: parent.quoted ? Kit.Theme.muted : Kit.Theme.fg
                font.pixelSize: parent.block.kind !== "h" ? Kit.Theme.lineSize
                                : parent.block.level === 1 ? Kit.Theme.headingSize : Kit.Theme.lineSize
                font.weight: parent.block.kind === "h" ? Font.DemiBold : Font.Normal
            }
        }
    }

    Component {
        id: itemBlock
        Item {
            readonly property var block: parent ? parent.block : ({})
            implicitHeight: item.implicitHeight
            Text {
                id: mark
                x: (parent.block.depth || 0) * 18
                width: 22
                text: parent.block.mark || ""
                color: Kit.Theme.muted
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.lineSize
                textFormat: Text.PlainText
            }
            Words {
                id: item
                objectName: "item"
                x: mark.x + mark.width
                width: parent.width - x
                text: answer.rich(parent.block.runs)
            }
        }
    }

    Component {
        id: ruleBlock
        Item {
            implicitHeight: 9
            Rectangle { anchors.verticalCenter: parent.verticalCenter; width: parent.width; height: 1; color: Kit.Theme.border }
        }
    }

    Component {
        id: codeBlock
        Rectangle {
            id: box
            objectName: "codeBox"
            readonly property var block: parent ? parent.block : ({})
            readonly property int blockIndex: parent ? parent.index : -1
            readonly property string key: answer.conv ? answer.conv.copyKey(answer.entryId, blockIndex, null) : ""
            implicitHeight: codeColumn.implicitHeight + 16
            radius: Kit.Theme.radiusSmall
            color: Kit.Theme.sunken
            border.width: 1
            border.color: Kit.Theme.border
            ColumnLayout {
                id: codeColumn
                anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8; leftMargin: 12 }
                spacing: 4
                RowLayout {
                    Layout.fillWidth: true
                    Text {
                        Layout.fillWidth: true
                        text: box.block.lang || ""
                        color: Kit.Theme.faint
                        font.family: Kit.Theme.fontFamily
                        font.pixelSize: Kit.Theme.captionSize
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                    }
                    LineButton {
                        objectName: "copyCode"
                        label: !answer.conv || answer.conv.copied[box.key] === undefined ? "Copy"
                             : answer.conv.copied[box.key] ? "Copied" : "Could not copy"
                        onClicked: answer.conv.copy(answer.entryId, box.blockIndex, null)
                    }
                }
                Words {
                    objectName: "code"
                    Layout.fillWidth: true
                    textFormat: TextEdit.PlainText
                    wrapMode: TextEdit.WrapAtWordBoundaryOrAnywhere
                    text: box.block.text || ""
                    font.family: Kit.Theme.monoFamily
                    font.pixelSize: Kit.Theme.smallSize
                }
            }
        }
    }

    Component {
        id: tableBlock
        GridLayout {
            id: grid
            objectName: "table"
            readonly property var block: parent ? parent.block : ({ rows: [] })
            readonly property var rows: block.rows || []
            readonly property int wide: rows.length > 0 ? rows[0].length : 1
            // Columns share the width by how much is in them.
            readonly property var weights: {
                const out = []
                for (let c = 0; c < wide; c++) {
                    let most = 4
                    for (const r of rows)
                        most = Math.max(most, Math.min(40, (r[c] || []).reduce((n, run) => n + run.t.length, 0)))
                    out.push(most)
                }
                return out
            }
            readonly property var cells: {
                const out = []
                for (let r = 0; r < rows.length; r++)
                    for (let c = 0; c < wide; c++) out.push({ runs: rows[r][c] || [], head: r === 0, column: c })
                return out
            }
            columns: wide
            columnSpacing: 12
            rowSpacing: 6
            Repeater {
                model: grid.cells
                Words {
                    required property var modelData
                    Layout.fillWidth: true
                    Layout.preferredWidth: (grid.weights[modelData.column] || 4) * 8
                    Layout.alignment: Qt.AlignTop
                    text: answer.rich(modelData.runs)
                    font.pixelSize: Kit.Theme.smallSize
                    font.weight: modelData.head ? Font.DemiBold : Font.Normal
                    color: modelData.head ? Kit.Theme.fg : Kit.Theme.muted
                }
            }
        }
    }
}
