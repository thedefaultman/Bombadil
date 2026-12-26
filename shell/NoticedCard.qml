import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// What the loop has noticed, as a card that rises above the chip: 300 px wide, titled "Noticed"
// with one line of why, at most three rows, then the quiet lines. A row is the offer: their own
// words, how often, one line of what would happen, and one button. Pressing it IS the ask: there
// is no yes/no question after it. "Other ways" shows the other forms as small choices; Not now
// and Never are bare text. Plain Qt Quick: it draws what a LoopState holds and tells it what was
// pressed. Zero-sized while hidden, so the bar's input mask takes no room for it.
Item {
    id: card
    objectName: "noticedCard"
    required property var loop        // a LoopState
    required property var chip        // the NoticedChip it rises from
    property string screenName: ""

    readonly property bool shown: loop.cardOpen && loop.cardScreen === screenName
    // Above the chip; beside the pill the chip is lower than the pill's top, so above everything the
    // bar draws in the pill's column (the status line with its Undo and Details, the chips).
    readonly property real atGap: chip.beside ? chip.edge + chip.columnHeight + 6 : chip.bottomGap + chip.implicitHeight + 8
    // Where it stands: there, except that it does not sink while the pointer is on it (a line that fades would
    // take it out from under the hand). It still rises over one that comes, so it never lies on a Stop or Undo.
    property real bottomGap: 0
    readonly property bool over: onCard.hovered || onBridge.hovered
    function _place() { if (!over || !shown || atGap > bottomGap) bottomGap = atGap }
    onAtGapChanged: _place()
    onShownChanged: _place()
    onOverChanged: { loop.hoverCard(screenName, over); _place() }
    Component.onCompleted: bottomGap = atGap
    // How far above the window's bottom edge the card reaches: the layer must grow to hold it.
    readonly property real reach: shown ? bottomGap + implicitHeight + 12 : 0
    // And how far it would reach from the chip that is up. The bar keeps that room, so that a hover which opens
    // it does not resize the window under the pointer (BarHeight.qml).
    readonly property real room: chip.shown ? atGap + implicitHeight + 12 : 0
    // The way from the chip up to it, for the bar's input mask.
    readonly property Item bridge: way

    implicitWidth: 300
    implicitHeight: body.implicitHeight + 26
    width: shown ? implicitWidth : 0
    height: shown ? implicitHeight : 0
    visible: shown
    // Its right edge is the chip's.
    x: Math.max(chip.gap, chip.x + chip.implicitWidth - implicitWidth)
    anchors.bottom: parent.bottom
    anchors.bottomMargin: bottomGap

    Rectangle {
        anchors.fill: parent
        radius: Kit.Theme.radius
        color: Kit.Theme.glassCard
        border.width: 1
        border.color: Kit.Theme.border
    }

    // The pointer may cross the gap between the chip and the card: the loop waits a moment.
    HoverHandler { id: onCard }
    // Beside the pill that gap is as tall as the pill's whole column: the way up, as wide as the chip, is part of
    // the card, so that a hand on its way does not lose it.
    Item {
        id: way
        x: card.chip.x - card.x
        y: card.implicitHeight
        width: card.shown ? card.chip.implicitWidth : 0
        height: card.shown ? Math.max(0, card.bottomGap - card.chip.bottomGap - card.chip.implicitHeight) : 0
        HoverHandler { id: onBridge }
    }

    ColumnLayout {
        id: body
        x: 14
        y: 12
        width: card.implicitWidth - 28
        spacing: 10

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2
            Text {
                objectName: "noticedTitle"
                text: "Noticed"
                color: Kit.Theme.fg
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.headingSize
                font.weight: Font.Medium
            }
            Text {
                objectName: "noticedWhy"
                Layout.fillWidth: true
                text: card.loop.why()
                color: Kit.Theme.muted
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.captionSize
                textFormat: Text.PlainText
                elide: Text.ElideRight
                maximumLineCount: 1
            }
        }

        Repeater {
            model: card.loop.shownRows

            ColumnLayout {
                id: row
                required property var modelData
                required property int index
                readonly property var prim: card.loop.primary(modelData)
                readonly property var ways: card.loop.others(modelData)
                readonly property var quiet: card.loop.quiet(modelData)
                readonly property bool waysOpen: card.loop.focusedRow === String(modelData.id)
                readonly property bool waiting: card.loop.pending === String(modelData.id)
                readonly property var answer: {
                    const r = card.loop.result
                    return r !== null && r.id === String(modelData.id) && (!r.ok || r.preview !== "") ? r : null
                }
                Layout.fillWidth: true
                spacing: 3

                Rectangle {
                    visible: row.index > 0
                    Layout.fillWidth: true
                    Layout.bottomMargin: 7
                    implicitHeight: 1
                    color: Kit.Theme.border
                }

                // Their own words for an offer.
                Text {
                    objectName: "noticedRowTitle"
                    Layout.fillWidth: true
                    text: String(row.modelData.title || "")
                    color: Kit.Theme.fg
                    font.family: Kit.Theme.fontFamily
                    font.pixelSize: Kit.Theme.smallSize
                    font.weight: Font.Medium
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    maximumLineCount: 2
                    elide: Text.ElideRight
                }
                // How often, with the ways of saying no at the right end: they are for the whole row.
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    Text {
                        objectName: "noticedRowMeta"
                        Layout.fillWidth: true
                        text: String(row.modelData.meta || "")
                        color: Kit.Theme.muted
                        font.family: Kit.Theme.fontFamily
                        font.pixelSize: Kit.Theme.captionSize
                        textFormat: Text.PlainText
                        elide: Text.ElideRight
                        maximumLineCount: 1
                    }
                    Repeater {
                        model: row.quiet
                        LineButton {
                            required property var modelData
                            objectName: modelData.op === "never" ? "noticedNever" : "noticedNotNow"
                            quiet: true
                            label: modelData.label
                            enabled: !row.waiting
                            onClicked: modelData.op === "never" ? card.loop.never(row.modelData) : card.loop.notNow(row.modelData)
                        }
                    }
                }
                // One line of what would happen.
                Text {
                    objectName: "noticedRowWhat"
                    Layout.fillWidth: true
                    visible: text !== ""
                    text: String(row.modelData.what || "")
                    color: Kit.Theme.fg
                    font.family: Kit.Theme.fontFamily
                    font.pixelSize: Kit.Theme.captionSize
                    textFormat: Text.PlainText
                    wrapMode: Text.Wrap
                    maximumLineCount: 3
                    elide: Text.ElideRight
                }

                // What a preview showed, or why a tap did not work.
                Rectangle {
                    objectName: "noticedResult"
                    Layout.fillWidth: true
                    Layout.topMargin: 3
                    visible: row.answer !== null
                    implicitHeight: answerText.implicitHeight + 14
                    radius: Kit.Theme.radiusSmall
                    color: Kit.Theme.sunken
                    border.width: 1
                    border.color: Kit.Theme.border
                    Text {
                        id: answerText
                        objectName: "noticedResultText"
                        x: 10
                        y: 7
                        width: parent.width - 20
                        text: row.answer === null ? "" : (row.answer.ok ? row.answer.preview : (row.answer.text || "That did not work."))
                        color: row.answer !== null && !row.answer.ok ? Kit.Theme.badInk : Kit.Theme.fg
                        font.family: Kit.Theme.fontFamily
                        font.pixelSize: Kit.Theme.captionSize
                        textFormat: Text.PlainText
                        wrapMode: Text.Wrap
                        maximumLineCount: 6
                        elide: Text.ElideRight
                    }
                }

                Flow {
                    Layout.fillWidth: true
                    Layout.topMargin: 5
                    spacing: 4

                    LineButton {
                        objectName: "noticedPrimary"
                        label: row.prim.label
                        primary: true
                        enabled: !row.waiting
                        onClicked: card.loop.press(row.modelData)
                    }
                    LineButton {
                        objectName: "noticedOtherWays"
                        visible: row.ways.length > 0
                        quiet: true
                        label: "Other ways"
                        onClicked: card.loop.toggleWays(row.modelData)
                    }
                }

                // The other forms, as small choices: a tap on one is the ask for that form.
                Flow {
                    objectName: "noticedWays"
                    Layout.fillWidth: true
                    visible: row.waysOpen && row.ways.length > 0
                    spacing: 6
                    Repeater {
                        model: row.ways
                        LineButton {
                            required property var modelData
                            objectName: "noticedWay"
                            label: modelData.label
                            enabled: !row.waiting
                            onClicked: card.loop.choose(row.modelData, modelData)
                        }
                    }
                }
            }
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 6
            visible: restingText.text !== "" || latelyText.text !== ""

            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 1
                color: Kit.Theme.border
            }
            Text {
                id: restingText
                objectName: "noticedResting"
                Layout.fillWidth: true
                visible: text !== ""
                text: card.loop.restingLine()
                color: Kit.Theme.muted
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.captionSize
                textFormat: Text.PlainText
                wrapMode: Text.Wrap
            }
            RowLayout {
                Layout.fillWidth: true
                visible: latelyText.text !== ""
                spacing: 0
                Text {
                    id: latelyText
                    objectName: "noticedLately"
                    Layout.fillWidth: true
                    text: card.loop.latelyLine()
                    color: Kit.Theme.muted
                    font.family: Kit.Theme.fontFamily
                    font.pixelSize: Kit.Theme.captionSize
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    maximumLineCount: 1
                }
                LineButton {
                    objectName: "noticedSeeAll"
                    quiet: true
                    label: "See all"
                    onClicked: card.loop.openWindow()
                }
            }
        }
    }
}
