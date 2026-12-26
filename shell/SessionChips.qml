import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// Beside the pill: one chip per project with a dot for each coding session. A dot moves while
// its session works, is lit when it is your turn, red when it failed and dim when it sleeps.
// Rest on a chip or a dot to peek (SessionPeek.qml), click a dot to bring that session to the
// front. More than three projects fold into one chip ("4 projects · 1 waiting") that opens on a click.
//
// One handler here, not one per dot, finds what the pointer is on: agentd sends the sessions
// afresh on every change, and a handler that lived in a dot would be made again each time and
// could leave the details up with no dot to take them down.
RowLayout {
    id: chips
    required property var dev

    visible: dev.sessions.length > 0
    spacing: 6

    // The chip over the project `key` belongs to, or null: what the details float over. (Both reads are of
    // properties, so a binding that calls this follows the chips as they move.)
    function chipOf(key) {
        const kids = children
        for (let i = 0; i < kids.length; i++) {
            const c = kids[i]
            if (c.objectName === "projectChip" && c.modelData.sessions.some(s => s.key === key)) return c
        }
        return null
    }

    // What the pointer is on: a dot's own session, else (the chip's name, the space around its dots) the session
    // already up if it is one of the chip's, else the one that most wants a look.
    function _pointed(x, y) {
        const chip = childAt(x, y)
        if (!chip || chip.objectName !== "projectChip") return ""
        const dot = chip.dotAt(mapToItem(chip, x, y))
        if (dot !== "") return dot
        const list = chip.modelData.sessions
        if (list.some(s => s.key === dev.peeked)) return dev.peeked
        const first = list.find(s => dev.attention.indexOf(s.key) >= 0) || list.find(s => dev.look(s) === "working")
        return first ? first.key : (list.length > 0 ? list[0].key : "")
    }

    HoverHandler {
        id: over
        onHoveredChanged: hovered ? chips.dev.overChips(chips._pointed(point.position.x, point.position.y)) : chips.dev.leftChips()
        onPointChanged: if (hovered) chips.dev.overChips(chips._pointed(point.position.x, point.position.y))
    }

    // The folded chip.
    Rectangle {
        objectName: "foldChip"
        visible: chips.dev.folded
        implicitWidth: foldText.implicitWidth + 24
        implicitHeight: Kit.Theme.chipHeight
        radius: Kit.Theme.radiusLine
        color: Kit.Theme.glassChip
        border.width: 1
        border.color: chips.dev.waiting > 0 ? Kit.Theme.borderStrong : Kit.Theme.border
        Text {
            id: foldText
            anchors.centerIn: parent
            text: chips.dev.foldText
            color: Kit.Theme.muted
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.captionSize
        }
        HoverHandler { cursorShape: Qt.PointingHandCursor }
        TapHandler { onTapped: chips.dev.expanded = true }
    }

    // Numbered models: a chip and its dots stay the same items while the sessions change under them, so a
    // working dot goes on pulsing and nothing is taken from under the pointer.
    Repeater {
        model: chips.dev.folded ? 0 : chips.dev.projects.length
        Rectangle {
            id: chip
            required property int index
            readonly property var modelData: chips.dev.projects[index] || ({ project: "", title: "", sessions: [], waiting: 0 })
            objectName: "projectChip"
            implicitWidth: row.implicitWidth + 20
            implicitHeight: Kit.Theme.chipHeight
            radius: Kit.Theme.radiusLine
            color: Kit.Theme.glassChip
            border.width: 1
            border.color: chip.modelData.waiting > 0 ? Kit.Theme.borderStrong : Kit.Theme.border
            Behavior on border.color { ColorAnimation { duration: Kit.Theme.slow } }

            // The session of the dot at `p` (in the chip), "" when none is there. A dot is 10 px: 5 px around it
            // count as well, which is half the space between two, so no point answers for both.
            function dotAt(p) {
                const inDots = chip.mapToItem(dots, p.x, p.y)
                for (let i = 0; i < dots.children.length; i++) {
                    const d = dots.children[i]
                    if (d.objectName === "sessionDot" && inDots.x >= d.x - 2.5 && inDots.x < d.x + d.width + 2.5
                            && inDots.y >= d.y - 5 && inDots.y < d.y + d.height + 5) return d.key
                }
                return ""
            }

            RowLayout {
                id: row
                anchors.centerIn: parent
                spacing: 7
                Text {
                    text: chip.modelData.title
                    color: Kit.Theme.muted
                    font.family: Kit.Theme.fontFamily
                    font.pixelSize: Kit.Theme.captionSize
                    textFormat: Text.PlainText
                    Layout.maximumWidth: 120
                    elide: Text.ElideRight
                }
                Row {
                    id: dots
                    spacing: 5
                    Repeater {
                        model: chip.modelData.sessions.length
                        Item {
                            id: dot
                            required property int index
                            readonly property var modelData: chip.modelData.sessions[index] || ({ key: "" })
                            objectName: "sessionDot"
                            property string key: dot.modelData.key
                            property string look: chips.dev.look(dot.modelData)
                            width: 10; height: 10

                            // Lit: a soft halo says it is your turn.
                            Rectangle {
                                anchors.centerIn: parent
                                width: 16; height: 16; radius: 8
                                color: "transparent"
                                border.width: 2
                                border.color: Qt.rgba(Kit.Theme.accentInk.r, Kit.Theme.accentInk.g, Kit.Theme.accentInk.b, 0.33)
                                visible: dot.look === "turn"
                            }
                            Rectangle {
                                id: disc
                                objectName: "sessionDisc"
                                anchors.fill: parent
                                radius: 5
                                // A session you started by hand is a ring: seen, not managed.
                                color: dot.modelData.yours ? "transparent" : chips.dev.color(dot.modelData)
                                border.width: dot.modelData.yours ? 2 : 0
                                border.color: chips.dev.color(dot.modelData)
                                opacity: dot.look === "asleep" ? 0.7 : 1
                                Behavior on color { ColorAnimation { duration: Kit.Theme.normal } }
                                SequentialAnimation on opacity {
                                    running: dot.look === "working"; loops: Animation.Infinite
                                    NumberAnimation { to: Kit.Theme.pulseLow; duration: 600; easing.type: Easing.InOutSine }
                                    NumberAnimation { to: 1; duration: 600; easing.type: Easing.InOutSine }
                                    // (Bound again, not set: the same dot goes on to other states.)
                                    onRunningChanged: if (!running) disc.opacity = Qt.binding(() => dot.look === "asleep" ? 0.7 : 1)
                                }
                            }
                            HoverHandler { margin: 4; cursorShape: Qt.PointingHandCursor }
                            TapHandler { margin: 4; onTapped: chips.dev.open(dot.key) }
                        }
                    }
                }
            }
        }
    }
}
