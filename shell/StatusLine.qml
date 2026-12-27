import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// The line above the pill: what the agent is doing right now, in plain words, and how the
// turn ended. One line while it works; at most four when it is done. A step that touches the
// system gets an amber edge with the exact command under it, one no restore point can undo a
// red one; neither pauses anything. Clicking a finished line shows every command and its output.
// When no turn or setup line has it, the newest notice (new mail, a draft that is ready) does, with
// its chips on the right (under the words when the line is narrow, a window shares the stage). A warning
// notice does not wait for a finished line or the setup line to go: only a turn that runs comes before it. Nor does
// what the person asked to be told wait for a line that stays (PillState.noticeShown). Tab in the pill's empty field
// goes to a notice's chips (focusNotice), on to its cross and back to the field.
// The line that says the AI rests (out of plan or paused) is a plain step line: it fades like a
// finished one, and never turns red.
// Resting on the line never changes its size. Why a step happens floats above it, so that nothing moves
// from under the pointer and the bar's window is not resized (BarHeight.qml).
// A key that changes a level (the sound, the screen's light) borrows the line for a second and a half: the level is drawn
// over whatever is there, which goes on underneath and is back as it was when the level goes.
Rectangle {
    id: bar
    required property var pill       // a PillState
    // A welcome shows on one screen only, the one that had the focus when it arrived.
    property bool here: true
    property Item field: null        // the pill's: the keyboard comes from it to a notice's chips, and goes back to it
    property var level: null         // a LevelState, where there is one
    property bool levelHere: true    // this is the screen that shows it
    property bool overApp: false     // an app's window is on this screen: the line may not grow down over it
    // What is said while the person talks instead of typing (TalkState.line), on the screen that hears them. It is
    // drawn over the line, whose own words go on underneath and are back when the take ends.
    property string talkLine: ""
    property bool talkQuiet: false     // the talk line is only news (the model is on its way): it covers nothing
    // What a right-click on the line can copy (Kit.Pointed): the whole answer, not only the lines that are
    // drawn, and the exact command of a marked step.
    readonly property var copyActions: {
        if (!said || levelTop || talkTop) return []
        if (over !== "") return [{ label: "Copy", text: over }]
        if (notice) return [{ label: "Copy", text: notice.line }]
        const out = [{ label: pill.mode === "closing" || pill.mode === "local" ? "Copy answer" : "Copy",
                       text: pill.line }]
        if (pill.mode === "working" && pill.command !== "") out.push({ label: "Copy command", text: pill.command })
        return out
    }

    readonly property var notice: pill.noticeShown ? pill.notice : null
    // The line has something to say of its own.
    readonly property bool said: (pill.mode !== "idle" && (pill.mode !== "welcome" || here)) || pill.flash !== ""
                                 || notice !== null
    readonly property bool levelOn: level !== null && level.on && levelHere
    readonly property bool shown: said || levelOn || talkLine !== ""
    // A step that cannot be undone is never covered: what is said of the take goes under its command instead.
    readonly property bool warns: pill.mode === "working" && pill.risk === "irreversible"
    readonly property bool talkTop: talkLine !== "" && !levelTop && !warns && !(talkQuiet && said)
    readonly property bool talkBeside: talkLine !== "" && !levelTop && warns && !talkQuiet
    // Nor is it covered by passing words (the answer to "why", what a take came to): they go under it too.
    readonly property string over: warns ? "" : pill.flash          // the passing words that stand in the line's place
    // The level is what is drawn: while it is up, and while the line fades after it when there is nothing under it.
    property bool levelTop: false
    // (a level that has ended stays drawn while the line fades, but never over what is being said)
    onLevelOnChanged: levelTop = levelOn || (levelTop && !said && talkLine === "")
    onTalkLineChanged: if (talkLine !== "" && !levelOn) levelTop = false
    onSaidChanged: if (said && !levelOn) levelTop = false
    readonly property color edge: pill.mode === "working" && pill.risk === "irreversible" ? Kit.Theme.bad
                                 : pill.mode === "working" && pill.risk === "system" ? Kit.Theme.warn
                                 : pill.source === "error" && pill.mode !== "working" ? Kit.Theme.bad
                                 : "transparent"
    // A notice's own look: a warning is red, news has no edge. (pill.source belongs to the turn line.)
    readonly property bool errored: notice ? notice.tone === "error" : pill.source === "error"
    readonly property color markEdge: notice ? (errored ? Kit.Theme.bad : "transparent") : edge
    property double now: Date.now()
    property bool _wasAway: true    // at the last tick the pointer was not on the line, its card or its chips
    // The seconds counter only counts while a turn works. Its text is bound to this, and a Text that changes
    // asks the window to be drawn again even when it is hidden, so a number that kept counting behind a
    // setup line made the bar redraw once a second for as long as the machine sat idle.
    readonly property int seconds: pill.mode === "working" ? Math.max(0, Math.floor((now - pill.startedAt) / 1000)) : 0
    readonly property bool hovered: hover.hovered
    readonly property bool narrow: width < 520
    // A finished answer with more to it than these lines, not yet read on the panel.
    readonly property bool readable: pill.readerHere && pill.onPanel && !pill.fullscreen && pill.mode === "closing"
                                     && pill.source === "agent" && !pill.opened && (pill.more || lineText.truncated)
    // The most a running turn's line stands, the reason over it included: the bar keeps this much room while a
    // turn runs, so that the window stays one height as steps come and go.
    readonly property real tallest: 20 + Math.ceil(lineMetrics.height) + 2 * Math.ceil(smallMetrics.lineSpacing)
                                    + 2 * Math.ceil(captionMetrics.height) + 3 * content.spacing
                                    // (and the two that go under a step that cannot be undone: passing, talkBeside)
                                    + (warns ? 4 * Math.ceil(captionMetrics.height) + 2 * content.spacing : 0)
    FontMetrics { id: smallMetrics; font.family: Kit.Theme.fontFamily; font.pixelSize: Kit.Theme.smallSize }
    FontMetrics { id: captionMetrics; font.family: Kit.Theme.monoFamily; font.pixelSize: Kit.Theme.captionSize }

    // The keyboard on a notice: over its chips from the left, then its cross, whichever of the two rows they are in,
    // and back to the field. When what has it goes, the field has it, and never the chip of the notice that comes next.
    readonly property bool keyed: _stops().indexOf(Window.activeFocusItem) >= 0
    onKeyedChanged: {
        pill.noticeKeys = keyed
        if (!keyed) _fromField = false
    }
    property bool _fromField: false     // (Shift+Tab on the first chip leads back to a card, for who came from there)
    function _stops() { return (narrow ? under : tail).chips().concat([tail.cross]) }
    // Tab in the pill's empty field, or Shift+Tab there (`last`: from the other end). False when there is no notice on
    // the line, or a card stands between it and the field (the one that asks for a name) and is next on the way back.
    function focusNotice(last) {
        if (notice === null) return false
        const stops = _stops()
        if (last && stops.indexOf(field.nextItemInFocusChain(false)) < 0) return false
        stops[last ? stops.length - 1 : 0].forceActiveFocus(last ? Qt.BacktabFocusReason : Qt.TabFocusReason)
        _fromField = !last
        return true
    }
    function toField(reason) {
        _fromField = false
        if (!field) return
        field.forceActiveFocus(reason)
        pill.typing()
    }
    function noticeKey(event, on) {
        const stops = _stops(), at = stops.indexOf(on)
        switch (event.key) {
        case Qt.Key_Return: case Qt.Key_Enter: case Qt.Key_Space:
            on.press()
            break
        case Qt.Key_Escape:
            pill.dismissNotice(notice.id)
            break
        case Qt.Key_Tab:
            if (at + 1 < stops.length) stops[at + 1].forceActiveFocus(Qt.TabFocusReason)
            else toField(Qt.TabFocusReason)
            break
        case Qt.Key_Backtab:
            if (at > 0) stops[at - 1].forceActiveFocus(Qt.BacktabFocusReason)
            else if (_fromField) toField(Qt.BacktabFocusReason)
            else return
            break
        default:
            return
        }
        event.accepted = true
    }

    // (a level over a tall line leaves it its height, so nothing jumps when the level goes)
    implicitHeight: !shown ? 0 : 20 + (talkTop ? talkText.implicitHeight
                                       : said ? Math.max(content.implicitHeight, levelOn ? levelRow.implicitHeight : 0)
                                              : levelRow.implicitHeight)
    radius: Kit.Theme.radiusLine
    color: Kit.Theme.glassLine
    border.width: 1
    border.color: Kit.Theme.border
    opacity: shown ? 1 : 0
    visible: opacity > 0
    clip: !why.visible       // (the reason stands above the line)
    Behavior on opacity { NumberAnimation { duration: Kit.Theme.normal } }
    Behavior on implicitHeight { NumberAnimation { duration: Kit.Theme.fast; easing.type: Easing.OutCubic } }

    // The marked edge: amber for system steps, red for ones that cannot be undone.
    Rectangle {
        // Inset, so it stays inside the rounded corners (clip does not follow the radius).
        anchors { left: parent.left; top: parent.top; bottom: parent.bottom; leftMargin: 7; topMargin: 9; bottomMargin: 9 }
        width: 3
        radius: 1.5
        color: bar.markEdge
        visible: bar.markEdge !== "transparent" && !bar.levelTop && !bar.talkTop
    }

    Timer {
        // The seconds counter, and fading a finished line nobody is looking at. A notice by itself has
        // nothing to count; one over a finished line leaves that line to fade under it. A finished line
        // kept by its picture has nothing for it to do, so it sleeps until the picture goes (and
        // then fades the line, whose time is long past, on its next tick), unless a line that was asked for waits
        // for its place.
        objectName: "lineTimer"
        interval: 250; repeat: true
        readonly property bool waits: bar.notice === null && !!bar.pill.notice && bar.pill.notice.keep && !bar.pill.lineRead
        // A warning is read once, and then a meeting's line may have its place (PillState.readNotice).
        readonly property bool unread: bar.notice !== null && bar.notice.tone === "error" && !bar.notice.read
        running: bar.said && (unread || ((bar.notice === null || bar.pill.mode !== "idle")
                 && !(bar.pill.pictureStays && bar.pill.mode !== "working" && bar.pill.flash === "" && !waits)))
        onTriggered: {
            bar.now = Date.now()
            if (bar.talkTop) { bar.pill.holdLine(bar.now); return }     // (covered by a take: nothing is read)
            if (unread) bar.pill.readNotice(bar.now)
            // What is being read stays while the mouse is on the line. But a flash covers the step under it: once a
            // step touches the system, the line and its command come back, pointer or not (one with an Undo still waits).
            if (bar.pill.flash && bar.now - bar.pill.flashAt > bar.pill.flashFor
                    && (bar.pill.hovers === 0 || (bar.pill.risk !== "" && bar.pill.flashUndo === null))) bar.pill.flash = ""
            // The line shows on every screen; hovering it on any of them keeps it. A line that stays until
            // the next prompt (a turn that changed something, with Undo) gives way when a notice waits:
            // that is the one place the news and the warnings can be seen, and typing "undo" still works.
            const done = bar.pill.mode === "closing" || bar.pill.mode === "local" || bar.pill.mode === "resting"
            // (An answer with more to read, and Read beside it, stays until it is read or the next ask.)
            // A line that waits for its answer ("Looking for updates") holds nothing back for longer than 15 s.
            const waiting = bar.pill.notices.length > 0
                          || (!bar.pill.ready && !bar.pill.resting && bar.pill.setupLine !== "")
            // Away for two ticks in a row: a hand crossing to the chips or the card beside the line takes nothing
            // with it.
            const away = bar.pill.hovers === 0
            const read = away && bar._wasAway
                       && bar.now - bar.pill.lineAt > (waiting ? Math.min(bar.pill.fadeAfter, 15000) : bar.pill.fadeAfter)
            bar._wasAway = away
            if (done && read && ((!bar.pill.sticky && !bar.readable) || bar.pill.notices.length > 0)) {
                if (bar.pill.pictureStays) bar.pill.lineRead = true
                else bar.pill.fade()
            }
            if (bar.pill.welcomeDone(bar.now)) bar.pill.dismissWelcome()
        }
    }

    // The agent's own words, while it works, show their newest end. Text.ElideLeft alone cuts the
    // first word in half ("…d of yours."), so the line is cut here instead: at a word, with a
    // "…" before it, as many words as fit.
    FontMetrics { id: lineMetrics; font: lineText.font }
    function newest(full, room) {
        // (The words only: the marks an answer is written with would take the room.)
        // (Bold only where both stars are there and neither touches a path: "src/**/*.ts" stays as it is.)
        const text = String(full).replace(/(^|[\s(\["'])\*\*(?![\s\/.])([^*\n]*?[^\s*\/~\\])\*\*/g, "$1$2")
                                 .replace(/`+|^#{1,6} +/gm, "").replace(/\s+/g, " ").trim()
        if (room <= 0 || lineMetrics.advanceWidth(text) <= room) return text
        const words = text.slice(-400).split(" ")
        let out = ""
        for (let i = words.length - 1; i > 0; i--) {     // words[0] may be cut by the slice
            const next = words[i] + (out ? " " + out : "")
            if (lineMetrics.advanceWidth("…" + next) > room) break
            out = next
        }
        return out ? "…" + out : text      // one long word fills the line: let the elide cut it
    }

    HoverHandler {
        id: hover
        onHoveredChanged: {
            bar.pill.hovers = Math.max(0, bar.pill.hovers + (hovered ? 1 : -1))
            if (hovered) bar.pill.touched()
        }
    }
    Component.onDestruction: {
        if (hover.hovered) bar.pill.hovers = Math.max(0, bar.pill.hovers - 1)
        if (keyed) bar.pill.noticeKeys = false
    }
    TapHandler {
        // A finished turn opens its details, or its answer when there is more of it; anything else stays.
        enabled: bar.pill.mode === "closing" && bar.notice === null && !bar.levelTop && !bar.talkTop
        onTapped: bar.readable ? bar.pill.read(false) : bar.pill.details()
    }

    // The level: its word, a bar and the percentage. The bar is grey while the sound is off.
    RowLayout {
        id: levelRow
        objectName: "levelRow"
        visible: bar.levelTop
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 18; rightMargin: 14 }
        spacing: 14

        Text {
            objectName: "levelWords"
            Layout.fillWidth: !levelMeter.visible
            Layout.minimumWidth: levelMeter.visible ? 80 : 0    // (the bar starts at one place for every word)
            text: bar.level ? bar.level.words : ""
            color: Kit.Theme.fg
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.lineSize
            textFormat: Text.PlainText
            elide: Text.ElideRight
        }
        Rectangle {
            id: levelMeter
            objectName: "levelMeter"
            readonly property color ink: bar.level && bar.level.muted ? Kit.Theme.muted : Kit.Theme.accent
            visible: bar.level !== null && bar.level.metered
            Layout.fillWidth: true      // (shorter where a window has made the pill narrow)
            Layout.preferredWidth: 200
            Layout.maximumWidth: 200
            Layout.alignment: Qt.AlignVCenter
            implicitHeight: 6
            radius: 3
            color: Kit.Theme.alpha(ink, 0.2)
            Rectangle {
                objectName: "levelFill"
                height: parent.height
                width: parent.width * (bar.level ? bar.level.value : 0) / 100
                radius: 3
                color: levelMeter.ink
                Behavior on width { enabled: bar.levelOn; NumberAnimation { duration: Kit.Theme.fast; easing.type: Easing.OutCubic } }
            }
        }
        Text {
            objectName: "levelPercent"
            visible: levelMeter.visible
            text: Kit.Fmt.percent((bar.level ? bar.level.value : 0) / 100)
            color: Kit.Theme.muted
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.smallSize
            font.features: { "tnum": 1 }
        }
        Item { visible: levelMeter.visible; Layout.fillWidth: true; Layout.preferredWidth: 0 }
    }

    // Talking: what to do with the keys, or what is being done with the words.
    Text {
        id: talkText
        objectName: "talkLine"
        visible: bar.talkTop
        anchors { left: parent.left; right: parent.right; verticalCenter: parent.verticalCenter; leftMargin: 18; rightMargin: 14 }
        text: bar.talkLine
        color: Kit.Theme.fg
        font.family: Kit.Theme.fontFamily
        font.pixelSize: Kit.Theme.lineSize
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        maximumLineCount: 2
        elide: Text.ElideRight
    }

    ColumnLayout {
        id: content
        // (under a level or a take: not to be seen or clicked, and still what it was, the keyboard on a chip with it)
        opacity: bar.levelTop || bar.talkTop ? 0 : 1
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 10; leftMargin: 18; rightMargin: 14 }
        spacing: 4

        RowLayout {
            Layout.fillWidth: true
            spacing: 10

            Text {
                id: lineText
                objectName: "line"
                // (while it works it draws only the newest end: what it says is all of it)
                property string copyText: bar.over === "" && !bar.notice ? bar.pill.line : text
                font.family: Kit.Theme.fontFamily
                Layout.fillWidth: true
                // Nothing until the row has placed it. Unplaced, an item is as wide as its own text, and the
                // agent's words below are cut to this width: a loop on itself. A bar (re)started while the
                // screen is off or locked gets no frames, so nothing is placed until it is drawn.
                width: 0
                text: bar.over !== "" ? bar.over
                    : bar.notice ? bar.notice.line
                    : bar.pill.mode === "working" && bar.pill.source === "agent" ? bar.newest(bar.pill.line, lineText.width)
                    : bar.pill.line
                color: bar.errored && bar.over === "" ? Kit.Theme.badInk : Kit.Theme.fg
                font.pixelSize: Kit.Theme.lineSize
                textFormat: Text.PlainText
                // Working: one line. The agent's own words show their newest end.
                wrapMode: bar.pill.mode === "working" && bar.over === "" ? Text.NoWrap : Text.Wrap
                // A flash (the answer to "why") may take two lines, one that asks for a press four; the working line is one.
                // Over an app, a finished answer keeps to two lines: an app ends where four lines of text do (placement.py
                // LINE_ROOM), and the buttons under them would reach into it. Read and Details have the rest.
                maximumLineCount: bar.over !== "" ? (bar.pill.flashUndo !== null ? 4 : 2)
                                  : bar.pill.mode === "working" ? 1 : bar.pill.isAccount ? 14
                                  : bar.overApp && !bar.notice && bar.pill.mode === "closing" && bar.pill.source === "agent"
                                    ? (bar.pill.shownNext.length > 0 ? 1 : 2) : 4
                elide: bar.pill.mode === "working" && bar.pill.source === "agent" ? Text.ElideLeft : Text.ElideRight
            }

            Text {
                objectName: "counter"
                property string copyText: ""
                font.family: Kit.Theme.fontFamily
                visible: bar.pill.mode === "working" && bar.seconds >= 1
                text: bar.seconds + "s"
                color: Kit.Theme.muted
                font.pixelSize: Kit.Theme.smallSize
                font.features: { "tnum": 1 }
            }

            NoticeChips {
                id: tail
                objectName: "noticeTail"
                visible: bar.notice !== null
                line: bar
                pill: bar.pill
                notice: bar.notice
                withChips: !bar.narrow
                Layout.alignment: Qt.AlignVCenter
            }
        }

        // The same chips under the words, when the line has no room beside them.
        NoticeChips {
            id: under
            objectName: "noticeRow"
            visible: bar.notice !== null && bar.narrow && bar.notice.actions.length > 0
            line: bar
            pill: bar.pill
            notice: bar.notice
            withChips: bar.narrow
            withTail: false
            Layout.alignment: Qt.AlignRight
        }

        // The exact command of a marked step, while it runs.
        Text {
            objectName: "command"
            Layout.fillWidth: true
            visible: bar.pill.mode === "working" && bar.pill.command !== "" && bar.over === ""
            text: bar.pill.command
            color: bar.pill.risk === "irreversible" ? Kit.Theme.badInk : Kit.Theme.warnInk
            font.family: Kit.Theme.monoFamily
            font.pixelSize: Kit.Theme.captionSize
            textFormat: Text.PlainText
            elide: Text.ElideRight
            maximumLineCount: 1
        }

        // Why this step happens: the agent's own sentence from just before it acted. A step that touches the
        // system always shows it, because that is the one you would want it for while Esc is still in reach;
        // the others show it above the line while the mouse rests there (below).
        Text {
            objectName: "because"
            Layout.fillWidth: true
            visible: bar.pill.mode === "working" && bar.over === "" && bar.pill.because !== ""
                     && bar.pill.risk !== ""
            text: bar.pill.because
            font.family: Kit.Theme.fontFamily
            color: Kit.Theme.muted
            font.pixelSize: Kit.Theme.smallSize
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
        }

        // Where the idea may have come from: the machine read something outside before this step.
        // Said by order, not guessed by cause.
        Text {
            objectName: "after"
            Layout.fillWidth: true
            visible: bar.pill.mode === "working" && bar.over === "" && bar.pill.after !== "" && bar.pill.risk !== ""
            text: bar.pill.after
            font.family: Kit.Theme.fontFamily
            color: Kit.Theme.warnInk
            opacity: 0.8
            font.pixelSize: Kit.Theme.captionSize
            textFormat: Text.PlainText
            elide: Text.ElideRight
            maximumLineCount: 1
        }

        // Passing words under a step that cannot be undone, above the Undo where they are a note's receipt.
        Text {
            objectName: "passing"
            Layout.fillWidth: true
            visible: bar.warns && bar.pill.flash !== ""
            text: bar.pill.flash
            color: Kit.Theme.fg
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.captionSize
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            maximumLineCount: bar.pill.flashUndo !== null ? 4 : 2
            elide: Text.ElideRight
        }

        // A turn that changed something: take it back, or see exactly what ran. A receipt that
        // carries its own Undo (a word the loop made) gets the button and nothing else. A turn that kept a
        // promise, a watcher or a routine shows it here for a moment, on its way into the dot.
        GridLayout {
            id: closingRow
            objectName: "closingRow"
            // The chips stand beside the buttons where they fit, else on a line of their own: a button never leaves
            // the pill for them.
            readonly property bool buttons: bar.pill.changed || bar.pill.irreversible
            readonly property real room: bar.width - 34 - (buttons ? acts.implicitWidth + columnSpacing : 0)
            readonly property bool apart: buttons && (keptChips.count > 1 || room < 190)
            Layout.fillWidth: true
            // Over a running turn, the Undo of the note that was just taken.
            readonly property bool flashed: bar.pill.mode === "working" && bar.pill.flashUndo !== null
            visible: bar.notice === null
                     && ((bar.pill.mode === "closing"
                          && (buttons || keptChips.count > 0 || bar.pill.offers.length > 0 || bar.readable))
                         || (bar.pill.mode === "local" && (bar.pill.undoMsg !== null || bar.pill.canRedo)) || flashed)
            columns: apart ? 1 : 2
            columnSpacing: 8
            rowSpacing: 6

            RowLayout {
                visible: keptChips.count > 0
                spacing: 8
                Repeater {
                    id: keptChips
                    model: bar.pill.mode === "closing" ? bar.pill.kept : []
                    KeptChip {
                        pill: bar.pill
                        held: bar.pill.hovers > 0 || bar.talkTop     // (nor leaving unseen under a take)
                        Layout.maximumWidth: ((closingRow.apart ? bar.width - 34 : closingRow.room)
                                              - 8 * (keptChips.count - 1)) / Math.max(1, keptChips.count)
                    }
                }
            }
            RowLayout {
                id: acts
                Layout.fillWidth: true
                spacing: 8
                Text {
                    font.family: Kit.Theme.fontFamily
                    visible: bar.pill.mode === "closing" && bar.pill.irreversible
                    text: "can’t be undone"
                    color: Kit.Theme.badInk
                    font.pixelSize: Kit.Theme.captionSize
                }
                Item { Layout.fillWidth: true }
                LineButton {
                    objectName: "readButton"
                    visible: bar.readable
                    label: "Read"
                    primary: bar.pill.offers.length === 0
                    onClicked: bar.pill.read(false)
                }
                Repeater {
                    model: bar.pill.mode === "closing" ? bar.pill.offers : []
                    LineButton {
                        required property var modelData
                        objectName: "offer_" + modelData.id
                        label: modelData.label
                        primary: modelData.primary === true
                        onClicked: bar.pill.offer(modelData.id)
                    }
                }
                LineButton {
                    objectName: "undoButton"
                    visible: closingRow.flashed
                             || (bar.pill.sticky && (bar.pill.mode === "local"
                                                     || (bar.pill.changed && (!bar.pill.stopped || bar.pill.together))))
                    // (a press that would do more than undo says so: "Restart and go back" again)
                    readonly property var sends: closingRow.flashed ? bar.pill.flashUndo
                                                 : bar.pill.mode === "local" ? bar.pill.undoMsg : null
                    label: sends && sends.label || "Undo"
                    onClicked: closingRow.flashed ? bar.pill.undoFlash() : bar.pill.undo()
                }
                LineButton {
                    objectName: "redoButton"
                    visible: bar.pill.canRedo
                    label: "Redo"
                    onClicked: bar.pill.redo()
                }
                LineButton {
                    objectName: "detailsButton"
                    // (a receipt has no turn to show)
                    visible: bar.pill.mode === "closing" && closingRow.buttons
                    label: "Details"
                    onClicked: bar.pill.details()
                }
            }
        }

        // What it can do next (offer_actions): a press sends the button's words as the person's next ask.
        Flow {
            id: nextRow
            objectName: "nextRow"
            Layout.fillWidth: true
            spacing: 8
            visible: bar.notice === null && bar.pill.shownNext.length > 0
            Repeater {
                model: bar.pill.shownNext
                LineButton {
                    required property var modelData
                    objectName: "offer_" + modelData.id
                    label: modelData.label
                    wraps: true
                    width: Math.min(implicitWidth, nextRow.width)
                    onClicked: bar.pill.pressNext(modelData.id)
                }
            }
        }

        // What the turn learned about the person, forgot, or holds until they press Keep. A turn that forgot many
        // facts gives each its own Put back, so past a height they scroll: the line stays on the screen.
        CardScroll {
            id: memoryScroll
            objectName: "memoryScroll"
            Layout.fillWidth: true
            maxHeight: 300
            visible: bar.notice === null && bar.pill.mode === "closing"
                     && bar.pill.learned.length + bar.pill.forgot.length + bar.pill.held.length > 0
            Flow {
                id: memoryRow
                objectName: "memoryRow"
                Layout.fillWidth: true
                spacing: 8
                MemoryChip {
                    pill: bar.pill
                    kind: "learned"
                    width: Math.min(implicitWidth, memoryRow.width)
                }
                MemoryChip {
                    pill: bar.pill
                    kind: "held"
                    width: Math.min(implicitWidth, memoryRow.width)
                }
                Repeater {
                    model: bar.pill.forgot
                    MemoryChip {
                        required property var modelData
                        pill: bar.pill
                        kind: "forgot"
                        only: modelData
                        width: Math.min(implicitWidth, memoryRow.width)
                    }
                }
            }
        }

        // What is said of a take, under a step that cannot be undone (which the take's own line never covers).
        Text {
            objectName: "talkBeside"
            Layout.fillWidth: true
            visible: bar.talkBeside
            text: bar.talkLine
            color: Kit.Theme.muted
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.captionSize
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
        }
    }

    // The quiet steps' reason, while the pointer rests on the line: above it, so that the line keeps its size.
    Rectangle {
        id: why
        objectName: "whyCard"
        visible: bar.hovered && bar.pill.mode === "working" && bar.pill.flash === "" && bar.pill.why !== ""
                 && bar.pill.risk === "" && !bar.levelTop && !bar.talkTop
        x: 8
        y: -height - 6
        width: Math.min(bar.width - 16, whyText.implicitWidth + 28)
        height: whyText.height + 14
        radius: Kit.Theme.radius
        color: Kit.Theme.glassCard
        border.width: 1
        border.color: Kit.Theme.border
        Text {
            id: whyText
            objectName: "whyText"
            x: 14
            y: 7
            width: parent.width - 28
            text: bar.pill.why
            font.family: Kit.Theme.fontFamily
            color: Kit.Theme.muted
            font.pixelSize: Kit.Theme.smallSize
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
        }
    }

    // No press goes through a level to what is under it. The line itself stays enabled, or a chip would lose the
    // keyboard to nobody and Enter on Join would do nothing.
    MouseArea {
        anchors.fill: parent
        visible: bar.levelTop || bar.talkTop
        hoverEnabled: true
    }
}
