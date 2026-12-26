import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// Resting on a session's chip or dot: its name, what it is doing and its last few plain lines, built
// from its hooks by agentd, never by a model. It opens nothing.
//
// It floats over its chip and takes no place in the bar's column: showing it moves nothing, and the bar
// (shell.qml) keeps room for `tallest` above the chips so that its window is never resized under the pointer.
Rectangle {
    id: peek
    required property var dev
    readonly property var s: dev.peekSession

    // Where it floats: the chips it belongs to, the row they stand in and the column that row is in. It sits in
    // the column's parent, over the column.
    property var chips: null
    property Item row: null
    property Item stack: null
    readonly property Item over: chips && s ? chips.chipOf(dev.peeked) : null
    // The most it ever stands: its name's row and five lines (their height is fixed, so that a script drawn taller
    // than Inter does not stand out of the room the bar keeps).
    readonly property real lineStep: Math.ceil(textMetrics.lineSpacing)
    readonly property real tallest: Math.ceil(nameMetrics.height) + 4 + 5 * lineStep + 22
    // While it is read it gets no smaller: a shorter report would draw its edge out from under the pointer.
    property real _wide: 0
    property real _tall: 0
    function _hold() {
        _wide = onIt.hovered && visible ? Math.max(_wide, implicitWidth) : 0
        _tall = onIt.hovered && visible ? Math.max(_tall, implicitHeight) : 0
    }
    onImplicitWidthChanged: _hold()
    onImplicitHeightChanged: _hold()
    onVisibleChanged: _hold()

    FontMetrics { id: nameMetrics; font.family: Kit.Theme.fontFamily; font.pixelSize: Kit.Theme.smallSize; font.weight: Font.Medium }
    FontMetrics { id: textMetrics; font.family: Kit.Theme.fontFamily; font.pixelSize: Kit.Theme.captionSize }

    objectName: "sessionPeek"
    visible: s !== null
    implicitWidth: Math.min(420, Math.max(220, body.implicitWidth + 28))
    implicitHeight: body.implicitHeight + 20
    width: Math.max(implicitWidth, _wide)
    height: Math.max(implicitHeight, _tall)
    // Its left edge on the chip's, held inside the column, its bottom just over the chips. (A folded chip
    // names no project: its left end then.)
    x: stack && row && chips ? Math.max(stack.x, Math.min(stack.x + row.x + chips.x + (over ? over.x : 0),
                                                          stack.x + stack.width - width)) : 0
    y: stack && row ? stack.y + row.y - height - stack.spacing : 0
    radius: Kit.Theme.radius
    color: Kit.Theme.glassCard
    border.width: 1
    border.color: Kit.Theme.border

    // The pointer may move up onto it: it stays while it is being read.
    HoverHandler { id: onIt; onHoveredChanged: { peek._hold(); peek.dev.overPeek(hovered) } }
    // It lies over the bar's rows: a press on it stops here and never reaches a button hidden under it.
    MouseArea { anchors.fill: parent; acceptedButtons: Qt.AllButtons }

    ColumnLayout {
        id: body
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12; topMargin: 10 }
        spacing: 4
        RowLayout {
            spacing: 8
            Rectangle { width: 8; height: 8; radius: 4; color: peek.dev.color(peek.s) }
            Text {
                objectName: "peekTitle"
                text: peek.s ? peek.s.title : ""
                color: Kit.Theme.fg
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.smallSize
                font.weight: Font.Medium
                textFormat: Text.PlainText
            }
            Text {
                objectName: "peekState"
                text: peek.dev.stateWords(peek.s)
                color: Kit.Theme.muted
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.captionSize
                textFormat: Text.PlainText
            }
        }
        Text {
            objectName: "peekLines"
            Layout.fillWidth: true
            Layout.maximumWidth: 392
            visible: text !== ""
            text: peek.dev.peekLines(peek.s)
            color: Kit.Theme.muted
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.captionSize
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
            lineHeightMode: Text.FixedHeight
            lineHeight: peek.lineStep
            maximumLineCount: 5
            elide: Text.ElideRight
        }
    }
}
