import QtQuick
import Bombadil as Kit

// What a turn learned about the person, forgot, or holds until they press Keep: under the closing line. One fact shows
// its words and its button; more say how many, and See opens the card with all of them, except what was forgotten,
// which is one chip each since no card lists it. A fact read off a page wears amber, is shown whole, and nothing keeps
// it but their press.
Rectangle {
    id: chip
    objectName: "memoryChip_" + kind
    required property var pill       // a PillState
    required property string kind    // "learned", "forgot" or "held"
    property var only: null          // the one fact this chip is for, else every fact of its kind
    readonly property var items: only ? [only]
                               : kind === "learned" ? pill.learned : kind === "forgot" ? pill.forgot : pill.held
    readonly property var one: items.length === 1 ? items[0] : null
    readonly property var waiting: items.filter(f => !f.done)
    readonly property bool warn: kind === "held" && waiting.length > 0
    readonly property string answered: one && one.done ? one.done : ""
    // Keep is pressed on all of the words, so a held fact is not cut.
    readonly property bool whole: kind === "held" && one !== null

    function said() {
        const n = waiting.length
        if (one === null) {
            if (n === 0) return "Answered"
            if (kind === "held") return n + (n === 1 ? " thing waits for your Keep" : " things wait for your Keep")
            return (kind === "learned" ? "Learned " : "Forgot ") + n + (n === 1 ? " thing" : " things")
        }
        const head = answered !== "" ? answered
                   : kind === "learned" ? "Learned 1 thing"
                   : kind === "forgot" ? "Forgot 1 thing"
                   : one.from ? "From " + pill._plain(one.from, 60) : "Not your words"
        return head + " · " + pill._plain(one.text, whole ? 1000 : 120)
    }

    visible: items.length > 0
    implicitWidth: words.implicitWidth + (act.visible ? act.implicitWidth + 2 : 0) + 24
    implicitHeight: Math.max(Kit.Theme.chipHeight, whole ? words.implicitHeight + 12 : 0)
    radius: Kit.Theme.chipHeight / 2
    color: Kit.Theme.glassChip
    border.width: 1
    border.color: warn ? Kit.Theme.warn : Kit.Theme.border

    Text {
        id: words
        objectName: "memoryWords"
        anchors { left: parent.left; leftMargin: 12; right: act.visible ? act.left : parent.right
                  rightMargin: act.visible ? 8 : 12; verticalCenter: parent.verticalCenter }
        text: chip.items.length > 0 ? chip.said() : ""
        color: chip.warn ? Kit.Theme.warnInk : Kit.Theme.muted
        font.family: Kit.Theme.fontFamily
        font.pixelSize: Kit.Theme.smallSize
        textFormat: Text.PlainText
        wrapMode: chip.whole ? Text.Wrap : Text.NoWrap
        elide: chip.whole ? Text.ElideNone : Text.ElideRight
    }
    LineButton {
        id: act
        objectName: "memoryAct_" + chip.kind
        anchors { right: parent.right; rightMargin: 2; verticalCenter: parent.verticalCenter }
        visible: label !== ""
        label: chip.waiting.length === 0 ? ""
               : chip.one === null ? "See"
               : chip.kind === "learned" ? "Forget" : chip.kind === "forgot" ? "Put back" : "Keep"
        onClicked: {
            if (chip.one === null) chip.pill.seeMemory()
            else chip.pill.memoryPress(chip.kind === "learned" ? "forget" : chip.kind === "forgot" ? "put_back" : "keep",
                                       chip.one.id)
        }
    }
}
