import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// The reading panel's contents (ReaderWindow.qml is its surface): the asks and whole answers, newest at the foot, and
// the turn that runs under them. It has no box to type in: the pill stays the one place (docs/design/conversation-brief.md).
Rectangle {
    id: panel
    required property var conv
    color: Kit.Theme.panel
    focus: true
    Keys.onEscapePressed: conv.close()

    // A right-click on words (a long press on a touchscreen): what can be copied, at a place on the panel. The bar
    // draws the menu (PointerMenu.qml), as it does for the desk (docs/architecture/copy-and-paste.md).
    signal menuAsked(var rows, real x, real y)
    function menuAt(x, y) {
        const rows = Kit.Pointed.rows(panel, x, y)
        if (rows.length > 0) menuAsked(rows, x, y)
    }

    function dayOf(t, now) {
        const then = new Date((t || 0) * 1000), today = new Date(now)
        const days = Math.round((new Date(today.getFullYear(), today.getMonth(), today.getDate())
                                 - new Date(then.getFullYear(), then.getMonth(), then.getDate())) / 86400000)
        return days === 0 ? "Today" : days === 1 ? "Yesterday" : Qt.formatDate(then, "ddd d MMM")
    }

    // The entries on screen, changed in place: an entry that did not change keeps its item, and with it what the
    // person selected and unfolded in it. `held` is id -> entry, changed without telling the bindings; `updated`
    // tells the items to look.
    ListModel { id: rows }
    property var held: ({})
    property var marks: ({})         // id -> the entry as text, to tell whether it changed
    signal updated()

    // Where the view is held while something is being laid out: a target entry at the top, an entry that is unfolding
    // where it was, or a distance from the foot.
    property string pending: ""
    property string anchored: ""
    property real anchorAt: 0
    property real fromFoot: -1
    readonly property bool holding: pending !== "" || anchored !== "" || fromFoot >= 0

    function sync() {
        const next = conv.entries
        const older = rows.count > 0 && next.length > 0 && rows.get(0).eid !== next[0].id
                      && next.findIndex(e => e.id === rows.get(0).eid) > 0
        if (older && !flick.stick) { fromFoot = flick.contentHeight - flick.contentY; settle.restart() }
        const want = {}
        for (const e of next) {
            want[e.id] = true
            const mark = JSON.stringify(e)
            if (marks[e.id] !== mark) { marks[e.id] = mark; held[e.id] = e }
        }
        for (let i = rows.count - 1; i >= 0; i--)
            if (!want[rows.get(i).eid]) rows.remove(i)
        for (let i = 0; i < next.length; i++) {
            const id = next[i].id
            if (i < rows.count && rows.get(i).eid === id) continue
            let at = -1
            for (let j = i + 1; j < rows.count; j++) if (rows.get(j).eid === id) { at = j; break }
            if (at >= 0) rows.move(at, i, 1)
            else rows.insert(i, { eid: id })
        }
        for (const id in held) if (!want[id]) { delete held[id]; delete marks[id] }
        updated()
        Qt.callLater(panel.hold)
    }

    // Put the view where it is held, once the column has laid itself out.
    function hold() {
        column.forceLayout()
        if (fromFoot >= 0) {
            flick.contentY = Math.max(0, flick.contentHeight - fromFoot)
            return
        }
        const item = itemOf(anchored !== "" ? anchored : pending)
        if (item === null) return
        const want = column.y + item.y - (anchored !== "" ? anchorAt : 10)
        flick.contentY = Math.max(0, Math.min(want, flick.contentHeight - flick.height))
    }

    function itemOf(id) {
        for (let i = 0; id !== "" && i < shown.count; i++) {
            const item = shown.itemAt(i)
            if (item && item.eid === id) return item
        }
        return null
    }

    // Keep an entry where it is while it grows or shrinks under the person's click.
    function keep(id) {
        const item = itemOf(id)
        if (item === null) return
        letGo()
        anchored = id
        anchorAt = column.y + item.y - flick.contentY
        flick.stick = false
        settle.restart()
    }

    function letGo() {
        // (Only once laid out is it known whether what is held is at the newest end.)
        if (pending !== "" || anchored !== "") flick.stick = flick.contentY >= flick.contentHeight - flick.height - 1
        pending = ""
        anchored = ""
        fromFoot = -1
    }

    // The nested text takes a few layouts to reach its size; after that the view is the person's again.
    Timer { id: settle; interval: 400; onTriggered: panel.letGo() }

    // The day an entry is under, when the one above is of another.
    readonly property var days: {
        const now = Date.now()
        const out = []
        let last = ""
        for (const e of conv.entries) {
            const day = dayOf(e.t, now)
            out.push(day === last ? "" : day)
            last = day
        }
        return out
    }

    Rectangle { width: 1; anchors { left: parent.left; top: parent.top; bottom: parent.bottom } color: Kit.Theme.borderStrong }

    ColumnLayout {
        anchors.fill: parent
        anchors.leftMargin: 1
        spacing: 0

        RowLayout {
            Layout.fillWidth: true
            Layout.leftMargin: 20
            Layout.rightMargin: 12
            Layout.topMargin: 10
            Layout.bottomMargin: 10
            Text {
                Layout.fillWidth: true
                text: "Conversation"
                color: Kit.Theme.fg
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.textSize
                font.weight: Font.DemiBold
                textFormat: Text.PlainText
            }
            LineButton {
                objectName: "closeReader"
                quiet: true
                label: "×"
                onClicked: panel.conv.close()
            }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Kit.Theme.border }

        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Flickable {
                id: flick
                objectName: "readerFlick"
                anchors.fill: parent
                clip: true
                boundsBehavior: Flickable.StopAtBounds
                flickableDirection: Flickable.VerticalFlick
                contentWidth: width
                contentHeight: Math.max(height, column.implicitHeight + 28)

                // Whether the view is at the newest end, and so stays there as things arrive.
                property bool stick: true
                function toFoot() { if (stick) contentY = Math.max(0, contentHeight - height) }     // (queued calls)
                onContentYChanged: if (moving || dragging) stick = atYEnd
                onMovementStarted: panel.letGo()
                onContentHeightChanged: {
                    if (stick) Qt.callLater(flick.toFoot)
                    else if (panel.holding) Qt.callLater(panel.hold)
                }
                onHeightChanged: if (stick) Qt.callLater(flick.toFoot)
                onMovementEnded: stick = atYEnd

                Column {
                    id: column
                    onPositioningComplete: if (panel.holding) Qt.callLater(panel.hold)
                    x: 20
                    y: flick.contentHeight - implicitHeight - 14
                    width: flick.width - 36
                    spacing: 14

                    LineButton {
                        objectName: "showEarlier"
                        visible: panel.conv.more
                        label: panel.conv.loading ? "Reading…" : "Show earlier"
                        onClicked: { flick.stick = false; panel.conv.older() }
                    }
                    Text {
                        objectName: "nothing"
                        visible: panel.conv.loaded && panel.conv.entries.length === 0
                        text: "Nothing asked yet."
                        color: Kit.Theme.muted
                        font.family: Kit.Theme.fontFamily
                        font.pixelSize: Kit.Theme.textSize
                        textFormat: Text.PlainText
                    }
                    Repeater {
                        id: shown
                        model: rows
                        ReaderEntry {
                            id: item
                            required property string eid
                            required property int index
                            width: column.width
                            conv: panel.conv
                            data_: panel.held[eid]
                            day: panel.days[index] || ""
                            Connections {
                                target: panel
                                // (the same object is not set again: that would draw the answer anew)
                                function onUpdated() {
                                    const now = panel.held[item.eid]
                                    if (now && now !== item.data_) item.data_ = now
                                }
                            }
                        }
                    }
                    Text {
                        objectName: "freshNow"
                        visible: panel.conv.freshNow && panel.conv.rows.length === 0
                        width: column.width
                        horizontalAlignment: Text.AlignHCenter
                        text: "Bombadil has started fresh since then"
                        color: Kit.Theme.faint
                        font.family: Kit.Theme.fontFamily
                        font.pixelSize: Kit.Theme.captionSize
                        textFormat: Text.PlainText
                    }
                }
            }
            ScrollThumb { flick: flick }
        }

        Column {
            Layout.fillWidth: true
            Layout.margins: visible ? 12 : 0
            visible: panel.conv.rows.length > 0
            spacing: 8
            Repeater {
                // By place, so that a card stays the same card while its line changes: a press on it is not lost.
                model: panel.conv.cards.length
                ReaderTask {
                    required property int index
                    width: parent.width
                    conv: panel.conv
                    data_: panel.conv.cards[index] || ({ turn: -1, ask: "", line: "", done: 0, total: 0 })
                }
            }
            Text {
                objectName: "moreWaiting"
                visible: panel.conv.moreWaiting > 0
                width: parent.width
                text: "and " + panel.conv.moreWaiting + " more waiting"
                color: Kit.Theme.faint
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.captionSize
                textFormat: Text.PlainText
            }
        }
    }

    // Left presses go on to the panel. (A handler inside the MouseArea would make Qt give it the left presses too:
    // it has an item of its own.)
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.RightButton
        onClicked: mouse => panel.menuAt(mouse.x, mouse.y)
    }
    Item {
        anchors.fill: parent
        TapHandler {
            acceptedDevices: PointerDevice.TouchScreen
            onLongPressed: panel.menuAt(point.position.x, point.position.y)
        }
    }

    // Put what was asked for in view: a turn's ask and answer at the top, or the foot.
    function place() {
        letGo()
        if (conv.target !== "") {
            pending = conv.target
            flick.stick = false     // (so that a queued move to the foot does not take the view back)
            settle.restart()
            hold()
            return
        }
        flick.stick = true
        flick.toFoot()
    }

    Connections {
        target: panel.conv
        function onShowsChanged() { Qt.callLater(panel.place) }
        function onEntriesChanged() { panel.sync() }
        function onAskedNow() { panel.letGo(); flick.stick = true; flick.toFoot() }
        function onUnfolding(id) { panel.keep(id) }
    }
    Component.onCompleted: { sync(); Qt.callLater(place) }
}
