import QtQuick
import Bombadil as Kit

// Beside the clock: the model that answers, and the effort when one is chosen ("Opus · high"). A click opens
// the AI card to choose them, also while a turn runs. On a Codex machine it names Codex.
Text {
    id: chip
    required property var pill       // a PillState
    property bool wide: true         // room for the effort too (a pill beside a window has none)

    objectName: "modelChip"
    text: pill.modelName + (wide && pill.modelEffort !== "" ? " · " + pill.modelEffort : "")
    textFormat: Text.PlainText
    font.family: Kit.Theme.fontFamily
    font.pixelSize: Kit.Theme.captionSize
    color: hover.hovered || pill.modelCardUp ? Kit.Theme.fg : Kit.Theme.muted
    HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor; margin: 6 }
    TapHandler { margin: 6; onTapped: chip.pill.toggleModel() }
}
