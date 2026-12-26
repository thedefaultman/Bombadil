import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// One ask and its answer on the reading panel. No bubbles, no names, no time on every line: the ask in bold, the
// answer under it, then Copy, Reply and What it did.
Column {
    id: entry
    required property var conv
    property var data_: ({ id: "", ask: "", app: "", blocks: [], note: "", failed: false, model: "", fresh: false,
                           seconds: null, steps: false })
    property string day: ""          // "" when the entry above is of the same day
    readonly property bool open: conv.openSteps[data_.id] === true
    readonly property string key: conv.copyKey(data_.id, null, null)
    readonly property bool said: data_.blocks.length > 0
    spacing: 8

    Text {
        objectName: "day"
        visible: entry.day !== ""
        text: entry.day
        color: Kit.Theme.faint
        font.family: Kit.Theme.fontFamily
        font.pixelSize: Kit.Theme.captionSize
        topPadding: 6
        textFormat: Text.PlainText
    }

    // The AI's own conversation started again here: what is above is not in its memory.
    Text {
        objectName: "fresh"
        visible: entry.data_.fresh === true
        width: parent.width
        horizontalAlignment: Text.AlignHCenter
        text: "Bombadil started fresh here"
        color: Kit.Theme.faint
        font.family: Kit.Theme.fontFamily
        font.pixelSize: Kit.Theme.captionSize
        textFormat: Text.PlainText
    }

    TextEdit {
        objectName: "ask"
        width: parent.width
        readOnly: true
        selectByMouse: true
        textFormat: TextEdit.PlainText
        wrapMode: TextEdit.Wrap
        text: entry.data_.ask
        color: Kit.Theme.fg
        selectionColor: Kit.Theme.borderActive
        selectedTextColor: Kit.Theme.fg
        font.family: Kit.Theme.fontFamily
        font.pixelSize: Kit.Theme.lineSize
        font.weight: Font.DemiBold
        topPadding: 6
    }

    AnswerBlocks {
        width: parent.width
        blocks: entry.data_.blocks
        conv: entry.conv
        entryId: entry.data_.id
    }

    Text {
        objectName: "note"
        visible: entry.data_.note !== ""
        width: parent.width
        text: entry.data_.note
        color: entry.data_.failed ? Kit.Theme.badInk : Kit.Theme.muted
        wrapMode: Text.Wrap
        font.family: Kit.Theme.fontFamily
        font.pixelSize: Kit.Theme.smallSize
        textFormat: Text.PlainText
    }

    RowLayout {
        width: parent.width
        spacing: 8
        LineButton {
            objectName: "copyAnswer"
            visible: entry.said
            label: entry.conv.copied[entry.key] === undefined ? "Copy"
                 : entry.conv.copied[entry.key] ? "Copied" : "Could not copy"
            onClicked: entry.conv.copy(entry.data_.id, null, null)
        }
        LineButton {
            objectName: "replyEntry"
            label: "Reply"
            onClicked: entry.conv.replyToEntry(entry.data_)
        }
        LineButton {
            objectName: "whatItDid"
            visible: entry.data_.steps === true
            quiet: true
            label: entry.open ? "What it did ▾" : "What it did ▸"
            onClicked: { entry.conv.unfolding(entry.data_.id); entry.conv.toggleSteps(entry.data_.id) }
        }
        Item { Layout.fillWidth: true }
        Text {
            objectName: "meta"
            text: [entry.data_.app ? "from " + entry.data_.app : "", entry.data_.model,
                   entry.data_.seconds !== null && entry.data_.seconds !== undefined ? entry.data_.seconds + " s" : ""]
                  .filter(s => s !== "").join(" · ")
            color: Kit.Theme.faint
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.captionSize
            textFormat: Text.PlainText
        }
    }

    Loader {
        width: parent.width
        active: entry.open
        visible: active
        sourceComponent: ReaderSteps { conv: entry.conv; entryId: entry.data_.id; width: entry.width }
    }
}
