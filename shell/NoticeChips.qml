import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// The parts of a notice's line that are not its words: the chips (the primary one is orange, a quiet
// one is plain), how many other notices wait behind this one, and the cross that puts it away. The
// line places two of these: the tail (count and cross) always at the end of the words, and the chips
// there too when the line is wide, or under the words when it is narrow (a window shares the stage).
//
// A chip sends its own notice's id with its own, and the cross the id of the notice that was on the
// line when the press began, so a newer notice that takes the line under the pointer is never handed
// a press meant for the one before. A notice agentd has already let go of keeps its line while it is
// read, but has no chips.
//
// The chips and the cross are reached with Tab; Enter and Space press, Esc puts the notice away. The line knows the
// order and the way back to the pill (StatusLine.noticeKey).
RowLayout {
    id: tail
    required property var line      // the StatusLine
    required property var pill
    required property var notice    // the notice on the line (null while none)
    property bool withChips: true
    property bool withTail: true
    property alias cross: dismiss

    spacing: 8

    // The chips are made anew only when they are others: a line that counts the minutes down leaves the one that is
    // being pressed, or has the keyboard, alone.
    property var _actions: []
    readonly property string _sig: JSON.stringify(withChips && notice ? notice.actions : [])
    on_SigChanged: _refresh()
    Component.onCompleted: _refresh()
    function _refresh() {
        const had = chips().find(c => c.focus), was = had ? had.modelData : null, from = line._fromField
        _actions = withChips && notice ? notice.actions : []
        if (was === null) return
        const again = chips().find(c => c.modelData.notice === was.notice && c.modelData.id === was.id)
        if (again) { again.forceActiveFocus(); line._fromField = from }
        else line.toField(Qt.OtherFocusReason)
    }
    function chips() {
        const out = []
        for (let i = 0; i < row.count; i++) out.push(row.itemAt(i))
        return out
    }
    readonly property int _id: notice ? notice.id : -1
    on_IdChanged: if (dismiss.focus) line.toField(Qt.OtherFocusReason)

    // Where the keyboard is: the same second, plain line outside the button as on a card (CardButton).
    component KeyRing: Rectangle {
        objectName: "keyRing"
        anchors.fill: parent
        anchors.margins: -Kit.Theme.focusRing - 1
        radius: height / 2
        color: "transparent"
        border.width: parent.activeFocus ? Kit.Theme.focusRing : 0
        border.color: Kit.Theme.borderActive
    }

    Repeater {
        id: row
        model: tail._actions
        Rectangle {
            id: chip
            required property var modelData
            readonly property bool primary: modelData.style === "primary"
            property bool copySkip: true     // (a button: its label is not words to copy)
            objectName: "noticeChip"
            implicitWidth: label.implicitWidth + 28
            implicitHeight: Kit.Theme.chipHeight
            radius: implicitHeight / 2
            color: tap.pressed ? Kit.Theme.borderStrong : hover.hovered ? Kit.Theme.overlay : (primary ? Kit.Theme.glassRaised : Kit.Theme.glassChip)
            border.width: 1
            border.color: primary ? (hover.hovered ? Kit.Theme.accentHover : Kit.Theme.accent) : Kit.Theme.border
            Behavior on border.color { ColorAnimation { duration: Kit.Theme.fast } }
            activeFocusOnTab: true
            onActiveFocusChanged: if (activeFocus) tail.pill.typing()     // (no pause: the bar keeps the keyboard)
            Accessible.role: Accessible.Button
            Accessible.name: modelData.label
            Keys.onPressed: event => tail.line.noticeKey(event, chip)
            function press() { tail.pill.noticeAction(modelData.notice, modelData.id) }

            KeyRing {}
            Text {
                id: label
                anchors.centerIn: parent
                text: chip.modelData.label
                color: chip.primary ? Kit.Theme.fg : Kit.Theme.muted
                font.pixelSize: Kit.Theme.smallSize
                font.family: Kit.Theme.fontFamily
                textFormat: Text.PlainText
            }
            HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
            TapHandler {
                id: tap
                gesturePolicy: TapHandler.ReleaseWithinBounds
                onTapped: chip.press()
            }
        }
    }

    Text {
        objectName: "noticeMore"
        visible: tail.withTail && tail.pill.notices.length > 1
        text: "+" + (tail.pill.notices.length - 1)
        color: Kit.Theme.muted
        font.family: Kit.Theme.fontFamily
        font.pixelSize: Kit.Theme.captionSize
        font.features: { "tnum": 1 }
    }

    Text {
        id: dismiss
        objectName: "noticeDismiss"
        visible: tail.withTail
        text: "×"
        color: away.hovered ? Kit.Theme.fg : Kit.Theme.muted
        font.family: Kit.Theme.fontFamily
        font.pixelSize: Kit.Theme.lineSize
        // (with the chips in the row under it, they are first. Qt cannot take one out of the order that has the keyboard)
        activeFocusOnTab: activeFocus || tail.withChips || !tail.notice || tail.notice.actions.length === 0
        onActiveFocusChanged: if (activeFocus) tail.pill.typing()
        Accessible.role: Accessible.Button
        Accessible.name: "Put this away"
        Keys.onPressed: event => tail.line.noticeKey(event, dismiss)
        function press() { tail.pill.dismissNotice(tail.notice.id) }
        KeyRing { anchors.leftMargin: -away.margin; anchors.rightMargin: -away.margin }
        HoverHandler { id: away; cursorShape: Qt.PointingHandCursor; margin: 6 }
        TapHandler {
            // The notice that was on the line when the press began is the one it puts away.
            property int target: -1
            margin: 6
            gesturePolicy: TapHandler.ReleaseWithinBounds
            onPressedChanged: if (pressed) target = tail.notice ? tail.notice.id : -1
            onTapped: if (tail.notice && tail.notice.id === target) tail.pill.dismissNotice(target)
        }
    }
}
