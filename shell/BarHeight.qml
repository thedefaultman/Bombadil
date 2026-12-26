import QtQuick

// How tall the bar's window is. The window is anchored to the bottom, so a change of height moves its top edge,
// and until the pointer moves nothing tells the bar where the pointer now is: it takes it to rest on what stood
// there before, and what a hover had shown goes, comes back and goes. So the bar asks for room for what a hover
// may show before it shows it (`wanted`, shell.qml), and while the pointer is on the bar (`holds`) the window
// gets no shorter, when a line fades or a chip leaves above what is being read.
QtObject {
    id: height

    property real wanted: 0         // what the bar needs now
    property bool holds: false      // the pointer is on the bar
    property real value: 0          // what the window is

    onWantedChanged: value = holds ? Math.max(value, wanted) : wanted
    onHoldsChanged: if (!holds) value = wanted
    Component.onCompleted: value = Math.max(value, wanted)
}
