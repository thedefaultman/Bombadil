import QtQuick
import Bombadil as Kit

// What a turn has just kept in Autopilot, beside its closing line: a clock, its name and when, and Stop. After a
// while (never under the pointer) it slides down into the dot, which is where the person finds it again.
Rectangle {
    id: chip
    objectName: "keptChip"
    required property var modelData      // {name, title, when}
    required property var pill           // a PillState
    property bool held: false            // somebody reads the line

    implicitWidth: mark.width + words.implicitWidth + stop.implicitWidth + 30
    implicitHeight: Kit.Theme.chipHeight
    radius: implicitHeight / 2
    color: Kit.Theme.glassChip
    border.width: 1
    border.color: Kit.Theme.border
    transformOrigin: Item.BottomLeft

    Kit.Icon {
        id: mark
        anchors { left: parent.left; leftMargin: 10; verticalCenter: parent.verticalCenter }
        name: "clock"
        size: 14
        color: Kit.Theme.accent
    }
    Text {
        id: words
        objectName: "keptWords"
        anchors { left: mark.right; leftMargin: 6; right: stop.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
        text: chip.modelData.title + (chip.modelData.when ? " · " + chip.modelData.when : "")
        color: Kit.Theme.muted
        font.family: Kit.Theme.fontFamily
        font.pixelSize: Kit.Theme.smallSize
        textFormat: Text.PlainText
        elide: Text.ElideRight
        maximumLineCount: 1
    }
    LineButton {
        id: stop
        objectName: "keptStop"
        anchors { right: parent.right; rightMargin: 2; verticalCenter: parent.verticalCenter }
        label: "Stop"
        onClicked: chip.pill.stopKept(chip.modelData.name)
    }

    Timer {
        interval: Math.max(1, chip.pill.keptAt + chip.pill.keptFor - Date.now())
        running: !chip.held && !leave.running
        onTriggered: leave.start()
    }
    SequentialAnimation {
        id: leave
        ParallelAnimation {
            NumberAnimation { target: slide; property: "x"; to: -chip.x; duration: Kit.Theme.slow; easing.type: Easing.InCubic }
            NumberAnimation { target: slide; property: "y"; to: chip.height * 1.5; duration: Kit.Theme.slow; easing.type: Easing.InCubic }
            NumberAnimation { target: chip; property: "scale"; to: 0.3; duration: Kit.Theme.slow; easing.type: Easing.InCubic }
            NumberAnimation { target: chip; property: "opacity"; to: 0; duration: Kit.Theme.slow; easing.type: Easing.InCubic }
        }
        ScriptAction { script: chip.pill.keptWent() }      // they came together and go together
    }
    transform: Translate { id: slide }
}
