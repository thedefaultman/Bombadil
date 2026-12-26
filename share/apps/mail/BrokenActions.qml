import QtQuick
import Bombadil

// What to do with an account that has stopped working: set it up again, or take it away. Taking it away also
// drops its drafts and "Needs a reply" marks, so that press is asked for twice. One under the other, so that the
// longer words of the second press stay under the pointer.
Column {
    id: root

    property bool sure: false

    signal repair()
    signal remove()

    spacing: 4
    onVisibleChanged: sure = false

    // A second press that follows at once is the same press (a double click), not an answer to the question.
    Timer {
        id: settle
        interval: Qt.styleHints.mouseDoubleClickInterval
    }

    LinkButton {
        objectName: "repairAccount"
        text: "Try again"
        icon: ""
        onClicked: {
            root.sure = false
            root.repair()
        }
    }
    LinkButton {
        objectName: "removeAccount"
        text: root.sure ? "Press again to remove it" : "Remove"
        icon: ""
        onClicked: {
            if (settle.running)
                return
            if (root.sure)
                root.remove()
            root.sure = !root.sure
            settle.restart()
        }
    }
}
