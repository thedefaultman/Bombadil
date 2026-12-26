import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// The body of a list card (the unread messages, "Connected here"): a row each, with a mark for how it is, a title
// and a line under it, when, and up to two buttons. A row that opens something opens it on a click or on Enter.
//
// The mark is in the kit's colours and is never the only sign (each has a shape): ok a tick in green, warn a triangle
// in amber, bad a cross in red, new a dot in orange (something that just appeared), gone a dash and a dim title (a
// service not connected yet is not struck out: it is there to be connected), active a ring in blue. A button asks agentd for its action on that row (`card_action`); a row that
// opens a card or a page asks to open it. Nothing here changes anything itself.
//
// With `layout: "day"` the rows are a schedule (today.py): the time stands first, in a column of its own, in place of
// the mark, and what a row is shows beside it as a shape and in its second line as words: due a red bar and "due", now
// a bright bar, a bright time and "now, until 10:50", a clash an amber triangle and "Clash: ...". What is over, and a
// stretch that is free, is only quieter. Orange is the one Join to press and nothing else.
//
// With `layout: "words"` the rows are what can be typed (commands.py): no mark, the words in a column of their own and
// what they do beside them, on one line. A row that cannot be pressed is what only a terminal does, in the terminal's
// type, or a word that something of the person's has taken, which is dim.
//
// Rows may be in groups (Autopilot's are): a row's `section` is said in small words above the first row of each.
//
// Tab in the pill's empty field comes in here (`focusFrom`). The row that has the keyboard is always in view, and a
// list that is drawn again keeps the keyboard and the place where the person was: a day changes while it is read, and
// a press changes a row of Autopilot (Pause becomes Resume).
FocusScope {
    id: face
    objectName: "listFace"

    required property var pill
    property var card: null
    property int maxHeight: 440
    readonly property bool day: !!card && card.layout === "day"
    readonly property bool words: !!card && card.layout === "words"
    readonly property string foot: card && card.foot ? String(card.foot) : ""

    // A list from JSON, or one a model handed on (a row's own `actions` arrive as a sequence, not an Array).
    function _list(v) {
        return v && typeof v !== "string" && v.length !== undefined ? Array.prototype.slice.call(v) : []
    }

    property var _rows: []
    readonly property string _sig: JSON.stringify(card ? _list(card.rows) : [])
    // The rows are all made anew when one of them changed (a meeting began, a calendar was read), so what a person had of
    // the same list is taken here and given back.
    function _refresh() {
        const again = _placed !== "" && _placed === _which()
        const had = _on !== null && _on.activeFocus, held = again && had
        const row = _row, action = _action, back = _back
        const index = _index, button = _button
        const y = scroll.flick.contentY
        _keep = again && (held || !day || Math.abs(y - _within(_put)) > 1) ? y : -1
        _rows = card ? _list(card.rows) : []
        if (held) {
            // (a meeting that is over has no Join: its row gets the keyboard then, and never another meeting's Join. In
            // the other lists the button that came in the place of the one pressed has it, and the next row once a row
            // is gone)
            const r = _itemOf(row), near = day ? null : rows.itemAt(Math.min(index, _rows.length - 1))
            const it = r ? r.part(action) || (day ? null : r.button(button)) || r.part("") || (day ? null : r.line)
                         : near ? near.line : null
            if (it) { it.forceActiveFocus(); _back = back }
        } else if (had) {
            // Another list came in its place, or the next day: a key meant for the one before must not press in this one.
            face.pill.handOff()
        }
        Qt.callLater(_place)
    }
    on_SigChanged: _refresh()
    Component.onCompleted: _refresh()

    function _tone(state) {
        switch (state) {
        case "warn": return Kit.Theme.warn
        case "bad": return Kit.Theme.bad
        case "new": return Kit.Theme.accent
        case "active": return Kit.Theme.info
        case "gone": return Kit.Theme.faint
        default: return Kit.Theme.good
        }
    }
    function _mark(state) {
        switch (state) {
        case "warn": return "alert-triangle"
        case "bad": return "x"
        case "gone": return "minus"
        case "active": return "circle"
        case "new": return ""
        default: return "check"
        }
    }
    // Where the rows start when there are more than fit: a day at what is on or next, with the end of what is over still
    // showing above it; any other list at its top. The same list drawn again is left where it was, a day once the
    // person has scrolled in it or is in it with the keyboard. One that was put away starts anew when it comes back.
    property string _placed: ""     // the list that has its places ("" = none that is up)
    property real _put: 0           // where this file started the rows
    property real _keep: -1         // where the person had them when they were drawn again (-1: start them)
    readonly property bool _up: !!face.pill.card
    on_UpChanged: {
        _placed = ""
        if (_up) Qt.callLater(_place)
    }
    // (every day is the card `list:today`: the title says which one)
    function _which() { return card ? card.id + "\n" + card.title : "" }
    function _within(y) { return Math.max(0, Math.min(y, scroll.flick.contentHeight - scroll.flick.height)) }
    function _place() {
        rows.parent.ensurePolished()    // the rows are new and have no places before this
        if (_keep < 0) {
            const timed = r => /^\d/.test(r.when || "")
            // (what was due this morning and may still be handed in is no reason to start at this morning)
            const over = _rows.reduce((last, r, i) => timed(r) && r.state === "gone" ? i : last, -1)
            const at = day ? _rows.findIndex((r, i) => timed(r) && r.state !== "gone" && (r.state !== "bad" || i > over)) : -1
            _put = at > 0 ? rows.itemAt(at).y - Kit.Theme.pad : 0
        }
        scroll.flick.contentY = _within(_keep < 0 ? _put : _keep)
        if (_keep < 0) _theirs = _scrolled = false
        _keep = -1
        _placed = _up ? _which() : ""
        if (_on !== null && _on.activeFocus) _show(_itemOf(_row))
    }

    // The scroll gets shorter or taller while the list is up (the recovery key card, or a notice under it: see
    // CardRoom.qml): the row with the keyboard stays in view, and a list the person has not been in starts where it
    // would in the new height.
    property bool _theirs: false    // the person has scrolled it, or been in it with the keyboard
    property bool _scrolled: false  // ...and has scrolled by hand since the keyboard last went to a row
    Connections {
        target: scroll.flick
        function onMovementStarted() { face._theirs = true; face._scrolled = true }
        function onHeightChanged() { if (face._placed !== "") Qt.callLater(face._fit) }
    }
    // A call left for later can outlive the face, which goes when a card of another kind comes.
    property bool _gone: false
    Component.onDestruction: _gone = true
    function _fit() {
        if (_gone || _keep >= 0) return     // (drawn again: _place is on its way)
        if (_on !== null && _on.activeFocus) { if (!_scrolled) _show(_itemOf(_row)) }
        else if (!_theirs) _place()
    }

    // The keyboard: what has it (a row, or a button in one), and where Shift+Tab goes back to while it is still where
    // Tab from the pill put it.
    property Item _on: null
    property string _row: ""        // the row's id
    property string _action: ""     // the button's, or "" for the row itself
    property int _index: 0          // the row's place in the list, and the button's in the row (-1 = the row itself)
    property int _button: -1
    property Item _back: null
    function _itemOf(id) { return rows.itemAt(_rows.findIndex(r => r.id === id)) }
    function _took(item, id, action, index, button) {
        _on = item; _row = id; _action = action; _back = null; _index = index; _button = button
        _theirs = true
        _scrolled = false
        _show(_itemOf(id))
        face.pill.typing()          // (moving about in a list is no pause: the bar keeps the keyboard)
    }
    function _show(row) {
        const flick = scroll.flick
        rows.parent.ensurePolished()
        if (row.y < flick.contentY) flick.contentY = row.y
        else if (row.y + row.height > flick.contentY + flick.height) flick.contentY = row.y + row.height - flick.height
    }
    // A day: to the one button to press (Join), else to the first row that opens something and is not over. Any other
    // list: to the first row that does something. `field` is where the person came from, and where Shift+Tab leads
    // back. False when there is nothing here to go to.
    function focusFrom(field) {
        const main = r => day ? _list(r.actions).find(a => a.style === "primary") : undefined
        const r = day ? _rows.find(main) || _rows.find(r => r.opens && r.state !== "gone") || _rows.find(r => r.opens)
                      : _rows.find(r => r.opens || _list(r.actions).length > 0)
        const group = r ? _itemOf(r.id) : null
        const it = group ? group.part(main(r) ? main(r).id : "") || group.button(0) : null
        if (!it) return false
        it.forceActiveFocus(Qt.TabFocusReason)
        _back = field
        return true
    }
    function _goBack(event) {
        event.accepted = _back !== null
        if (_back !== null) _back.forceActiveFocus(Qt.BacktabFocusReason)
    }
    // A page or a call opens in a window of its own, which must be able to take the keyboard.
    function _letGo() { if (face.activeFocus) face.pill.handOff() }

    // The time column, as wide as "all day" (the font has one width for every character), so the times line up.
    readonly property real _timeWidth: Math.ceil(digit.advanceWidth
                                                 * _rows.reduce((n, r) => Math.max(n, (r.when || "").length), 7))
    TextMetrics {
        id: digit
        font.family: Kit.Theme.monoFamily
        font.pixelSize: Kit.Theme.captionSize
        text: "0"
    }
    // What a click on the row does: a card is opened by agentd (it knows what the row stands for), and so is a coding
    // session, which is a window; a page or a file is opened as a box of a picture opens it.
    function open(row) {
        if (!row.opens) return
        if (row.opens.kind === "card" && String(row.opens.value).startsWith("dev:")) _letGo()
        if (row.opens.kind === "card") face.pill.cardAction(face.card.id, "open", row.id)
        else { _letGo(); face.pill.openThing(row.opens) }
    }

    implicitHeight: fixed + scroll.implicitHeight
    // What does not scroll, and all of it were there room: what a short screen goes by (CardHost.least).
    readonly property real fixed: scroll.y + (foot === "" ? 0 : below.height)
    readonly property real natural: fixed + scroll.flick.contentHeight
    Keys.onEscapePressed: {
        if (face.card.id === "holding") face.pill.closeAi()     // (the AI card came with it, from the same click)
        face.pill.dismissCard()
    }

    // The line under a day's title; the rows have one between them.
    Rectangle {
        objectName: "dayLine"
        visible: face.day
        anchors { left: parent.left; right: parent.right; top: parent.top
                  leftMargin: Kit.Theme.gap; rightMargin: Kit.Theme.gapSmall + 2 }
        height: 1
        color: Kit.Theme.border
    }

    CardScroll {
        id: scroll
        anchors { left: parent.left; right: parent.right; top: parent.top; topMargin: face.day ? 1 : 0 }
        maxHeight: face.maxHeight
        spacing: face.day || face.words ? 0 : 2

        Repeater {
            id: rows
            model: face._rows
            ColumnLayout {
                id: group
                required property var modelData
                required property int index
                readonly property Item line: row
                readonly property string section: modelData.section || ""
                readonly property var before: index > 0 ? face._rows[index - 1] : null
                // What takes the keyboard here: the row itself (""), or the button with this id; null when it cannot.
                function part(action) {
                    if (action === "") return row.openable ? row : null
                    return buttons.itemAt(face._list(modelData.actions).findIndex(a => a.id === action))
                }
                // The button in this place, or the last one; null for the row itself (-1) and a row without any.
                function button(i) { return i < 0 ? null : buttons.itemAt(Math.min(i, buttons.count - 1)) }
                Layout.fillWidth: true
                spacing: 2

                Text {
                    objectName: "rowSection"
                    visible: group.section !== "" && (!group.before || (group.before.section || "") !== group.section)
                    Layout.fillWidth: true
                    Layout.topMargin: group.index > 0 ? Kit.Theme.gapSmall : 0
                    Layout.leftMargin: Kit.Theme.gap
                    text: group.section
                    color: Kit.Theme.muted
                    font.family: Kit.Theme.fontFamily
                    font.pixelSize: Kit.Theme.captionSize
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    Accessible.role: Accessible.Heading
                    Accessible.name: text
                }
                Rectangle {
                    id: row
                    readonly property var modelData: group.modelData
                    readonly property bool openable: !!modelData.opens
                    readonly property string rowState: modelData.state || "ok"
                    readonly property bool terminal: face.words && !openable && rowState !== "gone"
                    readonly property bool clash: face.day && rowState === "warn"
                    // A row about what is remembered is read whole: Keep and Forget are pressed on all of its words.
                    readonly property bool whole: face.card.source === "holding" && face._list(modelData.actions)
                        .some(a => a.id === "keep" || a.id === "forget")
                    objectName: "listRow"
                    property string copyGroup: "Copy row"
                    Layout.fillWidth: true
                    // (a row of a day is as tall as its words, so a free stretch takes less of the card than a meeting)
                    implicitHeight: face.day ? Math.max(Kit.Theme.controlHeight, line.implicitHeight + Kit.Theme.pad)
                                  : face.words ? Math.max(Kit.Theme.chipHeight, line.implicitHeight + Kit.Theme.gapSmall)
                                  : Math.max(Kit.Theme.rowHeight, line.implicitHeight + 2 * Kit.Theme.gapSmall)
                    radius: Kit.Theme.radiusSmall
                    color: area.hovered && openable ? Kit.Theme.raised : "transparent"
                    border.width: activeFocus ? Kit.Theme.focusRing : 0
                    border.color: Kit.Theme.borderActive
                    activeFocusOnTab: openable || face.words
                    onActiveFocusChanged: if (activeFocus) face._took(row, modelData.id, "", group.index, -1)
                    Accessible.role: openable ? Accessible.Button : Accessible.StaticText
                    Accessible.name: (face.day && modelData.when ? modelData.when + ", " : "")
                                  + modelData.title + (modelData.sub ? ", " + modelData.sub : "")
                                  + (!face.day && modelData.when ? ", " + modelData.when : "")
                    opacity: rowState === "gone" && !face.day ? 0.7 : 1

                    HoverHandler { id: area; cursorShape: row.openable ? Qt.PointingHandCursor : Qt.ArrowCursor }
                    TapHandler {
                        enabled: row.openable
                        gesturePolicy: TapHandler.ReleaseWithinBounds
                        onTapped: face.open(row.modelData)
                    }
                    Keys.onReturnPressed: if (openable) face.open(modelData)
                    Keys.onEnterPressed: if (openable) face.open(modelData)
                    Keys.onSpacePressed: if (openable) face.open(modelData)
                    Keys.onBacktabPressed: event => face._goBack(event)

                    Rectangle {
                        visible: face.day && group.index > 0 && !row.activeFocus
                        anchors { left: line.left; right: line.right; top: parent.top }
                        height: 1
                        color: Kit.Theme.border
                    }
                    RowLayout {
                        id: line
                        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter
                                  leftMargin: Kit.Theme.gap; rightMargin: face.day ? Kit.Theme.gapSmall + 2 : Kit.Theme.gap }
                        spacing: Kit.Theme.gap

                        // A day's row: the time, on the title's own line, and the bar of what is due or on now. (A row that
                        // has no time says something about the whole day, and stands where the times do.)
                        Item {
                            visible: face.day && time.text !== ""
                            Layout.preferredWidth: face._timeWidth + Kit.Theme.gapSmall + 5
                            Layout.fillHeight: true
                            Layout.rightMargin: -Kit.Theme.gapSmall / 2
                            Text {
                                id: time
                                objectName: "rowTime"
                                y: words.y + title.y + title.baselineOffset - baselineOffset
                                text: row.modelData.when || ""
                                color: row.rowState === "active" ? Kit.Theme.fg : Kit.Theme.muted
                                font.family: Kit.Theme.monoFamily
                                font.pixelSize: Kit.Theme.captionSize
                                textFormat: Text.PlainText
                            }
                            Rectangle {
                                objectName: "rowBar"
                                visible: row.rowState === "bad" || row.rowState === "active"
                                anchors.right: parent.right
                                y: words.y
                                width: 3; height: words.height; radius: width / 2
                                color: row.rowState === "bad" ? Kit.Theme.bad : Kit.Theme.fg
                            }
                        }
                        // The mark: a shape and a colour.
                        Item {
                            visible: !face.day && !face.words
                            Layout.preferredWidth: Kit.Theme.textSize + 2
                            Layout.preferredHeight: Kit.Theme.textSize + 2
                            Layout.alignment: Qt.AlignVCenter
                            Rectangle {
                                objectName: "stateDot"
                                visible: row.rowState === "new"
                                anchors.centerIn: parent
                                width: Kit.Theme.gapSmall + 2; height: width; radius: width / 2
                                color: face._tone(row.rowState)
                            }
                            Kit.Icon {
                                objectName: "stateMark"
                                visible: row.rowState !== "new"
                                anchors.centerIn: parent
                                name: face._mark(row.rowState)
                                size: parent.width
                                color: face._tone(row.rowState)
                            }
                        }
                        ColumnLayout {
                            id: words
                            Layout.fillWidth: !face.words
                            Layout.preferredWidth: face.words ? Math.round(row.width * 0.4) : -1
                            Layout.maximumWidth: face.words ? Math.round(row.width * 0.4) : Number.POSITIVE_INFINITY
                            spacing: 1
                            Text {
                                id: title
                                objectName: "rowTitle"
                                Layout.fillWidth: true
                                text: row.modelData.title
                                color: row.rowState === "gone" ? Kit.Theme.muted : Kit.Theme.fg
                                font.family: row.terminal ? Kit.Theme.monoFamily : Kit.Theme.fontFamily
                                font.pixelSize: row.terminal ? Kit.Theme.smallSize : Kit.Theme.textSize
                                font.weight: row.rowState === "new" ? Font.DemiBold
                                           : row.rowState === "gone" && face.day ? Font.Normal : Font.Medium
                                textFormat: Text.PlainText
                                wrapMode: row.whole ? Text.Wrap : Text.NoWrap
                                maximumLineCount: row.whole ? 8 : 1
                                elide: Text.ElideRight
                            }
                            Text {
                                objectName: "rowSub"
                                visible: !face.words && (text !== "" || row.clash)
                                Layout.fillWidth: true
                                leftPadding: row.clash ? clashMark.size + Kit.Theme.gapSmall : 0
                                text: row.modelData.sub || ""
                                color: Kit.Theme.muted
                                font.family: Kit.Theme.fontFamily
                                font.pixelSize: Kit.Theme.smallSize
                                textFormat: Text.PlainText
                                wrapMode: Text.Wrap
                                // A held fact is never cut: Keep is pressed on all of its words.
                                maximumLineCount: row.whole ? 1000 : 2
                                elide: row.whole ? Text.ElideNone : Text.ElideRight
                                Kit.Icon {
                                    id: clashMark
                                    objectName: "clashMark"
                                    visible: row.clash
                                    y: Math.round((metrics.height - size) / 2)
                                    name: "alert-triangle"
                                    size: Kit.Theme.smallSize
                                    color: Kit.Theme.warn
                                    FontMetrics {
                                        id: metrics
                                        font.family: Kit.Theme.fontFamily
                                        font.pixelSize: Kit.Theme.smallSize
                                    }
                                }
                            }
                        }
                        Text {
                            objectName: "rowDoes"
                            visible: face.words
                            Layout.fillWidth: true
                            Layout.alignment: Qt.AlignVCenter
                            text: row.modelData.sub || ""
                            color: Kit.Theme.muted
                            font.family: Kit.Theme.fontFamily
                            font.pixelSize: Kit.Theme.smallSize
                            textFormat: Text.PlainText
                            wrapMode: Text.Wrap
                            maximumLineCount: 2
                            elide: Text.ElideRight
                        }
                        Text {
                            objectName: "rowWhen"
                            visible: text !== "" && !face.day
                            Layout.alignment: Qt.AlignVCenter
                            text: row.modelData.when || ""
                            color: Kit.Theme.muted
                            font.family: Kit.Theme.fontFamily
                            font.pixelSize: Kit.Theme.captionSize
                            textFormat: Text.PlainText
                        }
                        Repeater {
                            id: buttons
                            model: face._list(row.modelData.actions)
                            CardButton {
                                id: button
                                required property var modelData
                                required property int index
                                objectName: "rowAction"
                                Layout.alignment: Qt.AlignVCenter
                                compact: true
                                tone: modelData.style === "primary" ? "primary" : "quiet"
                                label: modelData.label
                                Accessible.name: face.day ? label + " " + row.modelData.title + ", " + row.modelData.when
                                                          : label
                                onActiveFocusChanged: if (activeFocus) face._took(button, row.modelData.id, modelData.id,
                                                                                  group.index, index)
                                Keys.onBacktabPressed: event => face._goBack(event)
                                onActivated: {
                                    if (face.day) face._letGo()
                                    face.pill.cardAction(face.card.id, modelData.id, row.modelData.id)
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    // One plain line under the rows (how tomorrow starts).
    Item {
        id: below
        visible: face.foot !== ""
        anchors { left: parent.left; right: parent.right; top: scroll.bottom }
        height: footText.implicitHeight + Kit.Theme.gapSmall + 4
        Rectangle {
            visible: face.day
            anchors { left: parent.left; right: parent.right; top: parent.top
                      leftMargin: Kit.Theme.gap; rightMargin: Kit.Theme.gapSmall + 2 }
            height: 1
            color: Kit.Theme.border
        }
        Text {
            id: footText
            objectName: "listFoot"
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom
                      leftMargin: Kit.Theme.gap; rightMargin: Kit.Theme.gap }
            text: face.foot
            color: Kit.Theme.muted
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.smallSize
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
        }
    }
}
