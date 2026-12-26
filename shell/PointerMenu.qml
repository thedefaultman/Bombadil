import QtQuick
import Bombadil as Kit

// The menu of a right-click (a long press on a touchscreen): what was under the pointer, one row for each thing
// to do with it. Kit.Pointed reads what is there; shell.qml opens this on the screen's bar, for the bar's own
// parts and for the desk and the wallpaper.
//
// It is drawn in the bar's own window, not in a popup of its own: the bar holds the keyboard by a focus grab
// that names that one window, and a second window over it would end the grab. So the window grows to hold the
// menu (`reach`), and takes every press while it is up, so that a press anywhere else only puts it away.
// Up, Down, Tab and Enter work it from the keyboard, and Esc puts it away.
Item {
    id: menu
    required property var copier      // Copier.qml
    property var rows: []             // [{label, text, secret, edit, target, action}]; none: closed
    readonly property bool open: rows.length > 0
    // Where it was asked for: from the window's left, and up from its bottom (the window grows upward to hold
    // the menu, so a height counted from the top would move under it).
    property real atLeft: 0
    property real atBottom: 0
    property int current: -1          // the row the keys or the mouse are on
    property int done: -1             // the row that just copied: it says so before the menu goes
    readonly property int rowHeight: 32
    readonly property real boxWidth: 300
    readonly property real boxHeight: rows.length * rowHeight + 8
    // Below the pointer where there is room, else above it, as menus do.
    readonly property bool below: atBottom >= boxHeight + 10
    readonly property real boxBottom: below ? atBottom - boxHeight - 2 : atBottom + 2
    // How tall the window has to be to show all of it.
    readonly property real reach: open ? boxBottom + boxHeight + 10 : 0

    signal picked(var row)            // an action of the desktop's menu (Browser, Paste into the ask line)
    signal moved(real x, real y)      // a right-click elsewhere while it is up: a new menu there
    signal closed(string how)         // "": nothing done; "copy"; "edit" (a field has the keys)
    signal used()                     // the pointer or a key is on it: not left alone

    anchors.fill: parent
    visible: open

    function show(list, left, bottom) {
        done = -1
        current = -1
        atLeft = left
        atBottom = bottom
        rows = list
        later.stop()
        // (as a popup takes the keys: a field loses them without losing what is selected in it)
        forceActiveFocus(Qt.PopupFocusReason)
    }
    function close(how) {
        if (!open) return
        later.stop()
        done = -1
        rows = []
        closed(how || "")
    }
    function run(index) {
        if (done >= 0 || index < 0 || index >= rows.length) return
        const row = rows[index]
        // (the field went while the menu was up: what is left of a destroyed item is not an item)
        if (row.edit && !(row.target && typeof row.target.forceActiveFocus === "function")) {
            close()
            return
        }
        used()
        if (row.action) {
            close("edit")
            picked(row)
            return
        }
        if (row.edit === "paste" || row.edit === "selectAll") {
            row.target.forceActiveFocus()
            if (row.edit === "paste") row.target.paste()
            else row.target.selectAll()
            close("edit")
            return
        }
        copier.copy(row.text, row.secret === true)
        if (row.edit === "cut") {
            row.target.forceActiveFocus()     // the typing goes on there, not into a menu that is about to go
            row.target.remove(row.target.selectionStart, row.target.selectionEnd)
        }
        done = index
        current = index
        later.restart()
    }
    function _step(by) {
        if (rows.length === 0) return
        used()
        current = current < 0 ? (by > 0 ? 0 : rows.length - 1) : (current + by + rows.length) % rows.length
    }

    // "Copied" is read, then the menu goes.
    Timer { id: later; interval: 500; onTriggered: menu.close(menu.rows[menu.done] && menu.rows[menu.done].edit === "cut" ? "edit" : "copy") }

    Keys.onPressed: event => {
        if (event.key === Qt.Key_Escape) close()
        else if (event.key === Qt.Key_Up || event.key === Qt.Key_Backtab) _step(-1)
        else if (event.key === Qt.Key_Down || event.key === Qt.Key_Tab) _step(1)
        else if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter || event.key === Qt.Key_Space) run(current)
        else if (event.key === Qt.Key_Shift || event.key === Qt.Key_Control || event.key === Qt.Key_Alt
                 || event.key === Qt.Key_Meta) return
        else close()
        event.accepted = true
    }

    // Everything but the box: a press there only puts the menu away (a right-click opens one where it was).
    MouseArea {
        anchors.fill: parent
        acceptedButtons: Qt.AllButtons
        onPressed: mouse => {
            if (mouse.button === Qt.RightButton) menu.moved(mouse.x, mouse.y)
            else menu.close()
        }
        onWheel: menu.close()
    }

    Rectangle {
        id: box
        objectName: "pointerMenu"
        x: {
            const right = menu.atLeft + 2
            return Math.max(8, right + width <= menu.width - 8 ? right : menu.atLeft - width - 2)
        }
        y: menu.height - menu.boxBottom - height
        width: menu.boxWidth
        height: menu.boxHeight
        radius: Kit.Theme.radius
        color: Kit.Theme.overlay
        border.width: 1
        border.color: Kit.Theme.borderStrong
        // (a press between two rows is a press on the menu, not beside it)
        MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }

        Column {
            x: 4
            y: 4
            width: parent.width - 8
            Repeater {
                model: menu.rows
                Rectangle {
                    id: row
                    required property var modelData
                    required property int index
                    objectName: "menuRow"
                    width: parent.width
                    height: menu.rowHeight
                    radius: Kit.Theme.radiusSmall
                    color: Kit.Theme.alpha(Kit.Theme.fg, menu.current === index ? 0.08 : 0)
                    Accessible.role: Accessible.MenuItem
                    Accessible.name: modelData.label

                    Text {
                        id: label
                        objectName: "menuLabel"
                        x: 10
                        anchors.verticalCenter: parent.verticalCenter
                        text: menu.done === row.index ? (row.modelData.edit === "cut" ? "Cut" : "Copied") : row.modelData.label
                        color: menu.done === row.index ? Kit.Theme.good : Kit.Theme.fg
                        font.family: Kit.Theme.fontFamily
                        font.pixelSize: Kit.Theme.textSize
                        textFormat: Text.PlainText
                    }
                    // The first of the words it would copy, so there is no guessing which they are.
                    Text {
                        objectName: "menuPreview"
                        anchors { left: label.right; right: parent.right; leftMargin: 14; rightMargin: 10
                                  verticalCenter: parent.verticalCenter }
                        horizontalAlignment: Text.AlignRight
                        visible: !row.modelData.secret && menu.done !== row.index
                        text: Kit.Pointed.preview(row.modelData.text)
                        color: Kit.Theme.muted
                        font.family: Kit.Theme.fontFamily
                        font.pixelSize: Kit.Theme.captionSize
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                    }
                    MouseArea {
                        anchors.fill: parent
                        hoverEnabled: true
                        cursorShape: Qt.PointingHandCursor
                        onContainsMouseChanged: if (containsMouse) { menu.current = row.index; menu.used() }
                        onClicked: menu.run(row.index)
                    }
                }
            }
        }
    }
}
