import QtQuick
import QtQuick.Layouts
import Bombadil as Kit

// A task that runs or waits, at the foot of the reading panel: what was asked, what it does now, and Reply and Stop.
Rectangle {
    id: task
    required property var conv
    required property var data_
    implicitHeight: rows.implicitHeight + 18
    radius: Kit.Theme.radiusLine
    color: Kit.Theme.raised
    border.width: 1
    border.color: Kit.Theme.border

    ColumnLayout {
        id: rows
        anchors { left: parent.left; right: parent.right; top: parent.top; margins: 9; leftMargin: 12 }
        spacing: 4
        RowLayout {
            Layout.fillWidth: true
            spacing: 8
            Kit.Stone {
                small: true
                ground: Kit.Theme.raised
                face: task.data_.waiting ? "rest" : "working"
                reducedMotion: Kit.Theme.reducedMotion
            }
            Text {
                objectName: "taskAsk"
                Layout.fillWidth: true
                text: task.data_.ask
                color: Kit.Theme.fg
                elide: Text.ElideRight
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.smallSize
                font.weight: Font.DemiBold
                textFormat: Text.PlainText
            }
            LineButton {
                objectName: "replyTask"
                label: "Reply"
                onClicked: if (!task.conv.slipped()) task.conv.replyToTask(task.data_)
            }
            LineButton {
                objectName: "stopTask"
                label: "Stop"
                onClicked: if (!task.conv.slipped()) task.conv.outgoing({ type: "stop", turn: task.data_.turn })
            }
        }
        RowLayout {
            Layout.fillWidth: true
            Text {
                objectName: "taskLine"
                Layout.fillWidth: true
                text: task.data_.line
                color: Kit.Theme.muted
                elide: Text.ElideRight
                maximumLineCount: 1
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.captionSize
                textFormat: Text.PlainText
            }
            Text {
                visible: task.data_.total >= 2
                text: "step " + Math.min(task.data_.done + 1, task.data_.total) + " of " + task.data_.total
                color: Kit.Theme.faint
                font.family: Kit.Theme.fontFamily
                font.pixelSize: Kit.Theme.captionSize
                textFormat: Text.PlainText
            }
        }
    }
}
