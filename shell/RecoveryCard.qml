import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// The disk's recovery key, at the first installed start: the key to write down and a QR code of it for a phone's
// camera, with "I saved it" (agentd then deletes the saved copy) and "Later". It takes no keyboard: the pill
// keeps it, and typing words for the card would be a way to close it by accident. shell.qml shows it on one screen
// and puts it away while a turn runs (the agent looks at the screen), a sign-in is under way, the browser is the
// person's or waits for their press (the card would lie over that page), the name card is up or a window is full
// screen, and on a screen too short for it and the card above the line (CardRoom.qml).
Rectangle {
    id: card
    required property var pill       // a PillState
    property bool copySkip: true     // the key is for paper: no menu puts it on the clipboard
    property bool here: true
    property bool suppressed: false
    property bool crowded: false     // no room for it beside the card above the line: it waits until that closes

    readonly property var key: pill.recoveryKey
    readonly property bool wanted: key !== null && key !== undefined && here && !suppressed
                                   && !pill.busy && pill.personaAsk === null && pill.setupState !== "signing_in"
                                   && !pill.wheel.on
    readonly property bool shown: wanted && !crowded
    readonly property real fullHeight: content.implicitHeight + 28     // what it takes when it is up
    // The key as agentd sends it, "abcdefgh-ijklmnop-...": four lines of two groups read and copy best. Every
    // hyphen is drawn, with no spaces, so what is copied from the card is the key as the password prompt takes it.
    readonly property var groups: key ? key.key.split("-") : []
    readonly property var lines: {
        const out = []
        for (let i = 0; i < groups.length; i += 2)
            out.push(groups.slice(i, i + 2).join("-") + (i + 2 < groups.length ? "-" : ""))
        return out
    }
    readonly property var rows: key ? key.qr : []
    // The code's dark squares, side by side ones joined into one bar: [{x, y, w}].
    readonly property var bars: {
        const out = []
        for (let y = 0; y < rows.length; y++) {
            const re = /1+/g
            let m
            while ((m = re.exec(rows[y])) !== null) out.push({ x: m.index, y: y, w: m[0].length })
        }
        return out
    }

    implicitHeight: shown ? fullHeight : 0
    radius: Kit.Theme.radius
    color: Kit.Theme.glassCard
    border.width: 1
    border.color: Kit.Theme.border
    opacity: shown ? 1 : 0
    visible: shown || opacity > 0
    clip: true
    Behavior on opacity { NumberAnimation { duration: Kit.Theme.normal } }
    Behavior on implicitHeight { NumberAnimation { duration: Kit.Theme.fast; easing.type: Easing.OutCubic } }

    // A click on the card is not a click on the window behind it.
    TapHandler {}

    ColumnLayout {
        id: content
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 14; leftMargin: 18; rightMargin: 18 }
        spacing: Kit.Theme.gap

        Text {
            objectName: "keyTitle"
            Layout.fillWidth: true
            text: card.key && card.key.again ? "Your new recovery key" : "Your recovery key"
            color: Kit.Theme.fg
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.lineSize
            font.weight: Font.DemiBold
            textFormat: Text.PlainText
        }
        Text {
            objectName: "keyWhy"
            Layout.fillWidth: true
            text: (card.key && card.key.again ? "The old one no longer opens this disk. " : "")
                  + "If you forget your password, type this key when the computer asks for the password. "
                  + "Write it down, or take a photo of it with your phone."
            color: Kit.Theme.muted
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.smallSize
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 18

            // Dark squares on a light ground, with the white border a camera needs around them.
            Rectangle {
                objectName: "keyQr"
                visible: card.rows.length > 0
                readonly property int cell: card.rows.length > 0 ? Math.max(3, Math.floor(160 / (card.rows.length + 8))) : 0
                implicitWidth: cell * (card.rows.length + 8)
                implicitHeight: implicitWidth
                Layout.alignment: Qt.AlignVCenter
                radius: Kit.Theme.radiusSmall
                color: Kit.Theme.groundLight

                Repeater {
                    model: card.bars
                    Rectangle {
                        required property var modelData
                        objectName: "keySquares"
                        readonly property int cell: parent ? parent.cell : 0
                        x: (modelData.x + 4) * cell
                        y: (modelData.y + 4) * cell
                        width: modelData.w * cell
                        height: cell
                        color: Kit.Theme.inkOnLight
                    }
                }
            }

            ColumnLayout {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                spacing: 4
                Repeater {
                    model: card.lines
                    Text {
                        required property string modelData
                        objectName: "keyLine"
                        Layout.fillWidth: true
                        text: modelData
                        color: Kit.Theme.fg
                        font.family: Kit.Theme.monoFamily
                        font.pixelSize: Kit.Theme.lineSize
                        textFormat: Text.PlainText
                        fontSizeMode: Text.HorizontalFit
                        minimumPixelSize: 10
                    }
                }
            }
        }

        Text {
            objectName: "keyProblem"
            Layout.fillWidth: true
            visible: text !== ""
            text: card.key ? card.key.problem : ""
            color: Kit.Theme.badInk
            font.family: Kit.Theme.fontFamily
            font.pixelSize: Kit.Theme.captionSize
            textFormat: Text.PlainText
            wrapMode: Text.Wrap
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Kit.Theme.gapSmall
            CardButton {
                objectName: "keySaved"
                label: "I saved it"
                tone: "primary"
                onActivated: card.pill.recoverySaved()
            }
            CardButton {
                objectName: "keyLater"
                label: "Later"
                onActivated: card.pill.recoveryLater()
            }
            Text {
                Layout.fillWidth: true
                Layout.leftMargin: Kit.Theme.gapSmall
                text: "Say “new recovery key” to make a fresh one."
                color: Kit.Theme.muted
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.captionSize
                textFormat: Text.PlainText
                horizontalAlignment: Text.AlignRight
                elide: Text.ElideRight
            }
        }
    }
}
