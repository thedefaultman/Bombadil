import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// The card a click on the stone opens when no turn runs: one row per AI ("Claude · ready") with a
// switch. On lets the AI answer; off rests it by hand, and the stone goes hollow. A switch that
// cannot be flipped (not signed in, not installed) is dimmed. Under Claude's rows, which model
// answers and how hard it thinks; the chip beside the clock and the word "model" open the card for
// that, also while a turn runs. The rows and the choices are agentd's: a switch or a choice follows
// what agentd says, not the tap. Esc, a second click or typing puts it away (PillState.aiOpen).
Rectangle {
    id: card
    required property var pill       // a PillState

    readonly property bool shown: pill.aiOpen && pill.aiRows.length > 0
    readonly property var info: pill.modelInfo
    readonly property bool choosing: info.provider === "claude" && info.chosen === true

    implicitWidth: 360
    implicitHeight: shown ? rows.implicitHeight + 24 : 0
    radius: Kit.Theme.radiusLine
    color: Kit.Theme.glassLine
    border.width: 1
    border.color: Kit.Theme.border
    opacity: shown ? 1 : 0
    visible: opacity > 0
    clip: true
    Behavior on opacity { NumberAnimation { duration: Kit.Theme.normal } }
    Behavior on implicitHeight { NumberAnimation { duration: Kit.Theme.fast; easing.type: Easing.OutCubic } }

    // One choice out of a few, as the Widgets card draws it: a hairline pill, the chosen part raised.
    component Choice: Rectangle {
        id: choice
        required property string key            // "model" or "effort", what the card sends
        required property var options           // [{id, title, hint}]
        readonly property string current: String(card.info[key] || "")
        property string pointed: ""             // the hint of the part the pointer is on
        implicitWidth: parts.implicitWidth + 2
        implicitHeight: 24
        radius: height / 2
        color: "transparent"
        border.width: 1
        border.color: Kit.Theme.border
        Row {
            id: parts
            x: 1
            y: 1
            Repeater {
                model: choice.options
                Rectangle {
                    id: part
                    required property var modelData
                    objectName: choice.key + "Part-" + modelData.id
                    readonly property bool current: choice.current === modelData.id
                    width: label.implicitWidth + 18
                    height: 22
                    radius: height / 2
                    color: current ? Kit.Theme.raised : "transparent"
                    Text {
                        id: label
                        anchors.centerIn: parent
                        font.family: Kit.Theme.fontFamily
                        text: part.modelData.title
                        color: part.current || partHover.hovered ? Kit.Theme.fg : Kit.Theme.muted
                        font.pixelSize: Kit.Theme.captionSize
                        textFormat: Text.PlainText
                    }
                    HoverHandler {
                        id: partHover
                        cursorShape: part.current ? Qt.ArrowCursor : Qt.PointingHandCursor
                        onHoveredChanged: if (hovered) choice.pointed = part.modelData.hint
                                          else if (choice.pointed === part.modelData.hint) choice.pointed = ""
                    }
                    TapHandler {
                        gesturePolicy: TapHandler.ReleaseWithinBounds
                        onTapped: card.pill.choose(choice.key, part.modelData.id)
                    }
                }
            }
        }
    }

    ColumnLayout {
        id: rows
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 12; leftMargin: 18; rightMargin: 12 }
        spacing: 4

        // By position, so a row that agentd sends again is the same row and its switch slides.
        Repeater {
            model: card.pill.aiRows.length
            RowLayout {
                id: row
                required property int index
                readonly property var ai: card.pill.aiRows[index] || ({})
                objectName: "aiRow"
                Layout.fillWidth: true
                spacing: 8

                Text {
                    objectName: "aiTitle"
                    font.family: Kit.Theme.fontFamily
                    text: row.ai.title
                    color: Kit.Theme.fg
                    font.pixelSize: Kit.Theme.smallSize
                    textFormat: Text.PlainText
                }
                Text {
                    objectName: "aiText"
                    font.family: Kit.Theme.fontFamily
                    Layout.fillWidth: true
                    text: "· " + (row.ai.text || "")
                    color: Kit.Theme.muted
                    font.pixelSize: Kit.Theme.smallSize
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                }

                // The switch, as the kit's own (36 by 20, the knob 14): orange when on.
                Rectangle {
                    id: toggle
                    property bool copySkip: true     // (a button: its label is not words to copy)
                    objectName: "aiSwitch"
                    readonly property bool on: row.ai.on === true
                    readonly property bool usable: row.ai.enabled === true
                    implicitWidth: 36
                    implicitHeight: 20
                    Layout.topMargin: 6
                    Layout.bottomMargin: 6
                    radius: height / 2
                    opacity: usable ? 1 : 0.4
                    color: on ? (tap.pressed ? Kit.Theme.accentPressed : hover.hovered ? Kit.Theme.accentHover : Kit.Theme.accent)
                              : (hover.hovered ? Qt.lighter(Kit.Theme.borderStrong, 1.2) : Kit.Theme.borderStrong)
                    Behavior on color { ColorAnimation { duration: Kit.Theme.fast } }

                    Rectangle {
                        x: toggle.on ? parent.width - width - 3 : 3
                        y: 3
                        width: 14; height: 14; radius: 7
                        color: toggle.on ? Kit.Theme.accentFg : Kit.Theme.fg
                        Behavior on x { NumberAnimation { duration: Kit.Theme.fast; easing.type: Easing.OutCubic } }
                    }
                    HoverHandler { id: hover; enabled: toggle.usable; cursorShape: Qt.PointingHandCursor; margin: 6 }
                    TapHandler {
                        id: tap
                        enabled: toggle.usable
                        margin: 6
                        gesturePolicy: TapHandler.ReleaseWithinBounds
                        onTapped: card.pill.setAi(row.ai.name, !toggle.on)
                    }
                }
            }
        }

        // Claude's model and effort. Codex has none to choose here.
        ColumnLayout {
            id: choices
            objectName: "modelChoices"
            visible: card.choosing
            Layout.fillWidth: true
            Layout.topMargin: 4
            spacing: 6

            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: Kit.Theme.border }
            Text {
                font.family: Kit.Theme.fontFamily
                text: "Model"
                color: Kit.Theme.muted
                font.pixelSize: Kit.Theme.captionSize
            }
            Choice { id: models; key: "model"; options: card.info.models || [] }
            Text {
                font.family: Kit.Theme.fontFamily
                text: "Effort"
                color: Kit.Theme.muted
                font.pixelSize: Kit.Theme.captionSize
            }
            Choice { id: efforts; key: "effort"; options: card.info.efforts || [] }
            // What the part under the pointer is for, else the chosen model. One line that is always there, so
            // nothing on the card moves under the pointer.
            Text {
                objectName: "modelHint"
                font.family: Kit.Theme.fontFamily
                Layout.fillWidth: true
                Layout.preferredHeight: Kit.Theme.captionSize + 6
                text: models.pointed || efforts.pointed
                      || ((models.options.find(o => o.id === models.current) || {}).hint || "")
                color: Kit.Theme.muted
                font.pixelSize: Kit.Theme.captionSize
                textFormat: Text.PlainText
                elide: Text.ElideRight
            }
            Text {
                objectName: "modelNote"
                font.family: Kit.Theme.fontFamily
                Layout.fillWidth: true
                Layout.preferredHeight: Kit.Theme.captionSize + 6
                text: card.pill.stoppable ? "The task running now keeps what it started with."
                      : card.info.answered ? "The last answer came from " + card.info.answered + "."
                      : "You can also type \"use opus\" or \"effort high\"."
                color: Kit.Theme.faint
                font.pixelSize: Kit.Theme.captionSize
                textFormat: Text.PlainText
                elide: Text.ElideRight
            }
        }
    }
}
