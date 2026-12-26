import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland
import QtQuick
import Bombadil as Kit
import "CloseTargets.js" as Targets

// The × on a window. Windows have no title bars (Hyprland draws none), so a terminal had nothing to close it with but
// Super+Q and `exit`. It is always there and quiet, since a finger has no hover: a small surface of its own just above
// the windows, at each window's top right, which follows the windows as the desk's cover does (HyprCover.qml).
//
// Closing is asked of agentd, which looks at what the window runs first: with work in it the × says so and takes a
// second tap (docs/architecture/running.md). With agentd down nothing can say what a terminal runs, so terminals have
// no × until it is back (Super+Q still closes them); a session's viewer loses nothing and keeps its own.
Scope {
    id: root
    property bool connected: false       // agentd's socket is up
    property var panel: null             // where the reading panel lies: {screen, left}, or null
    property bool live: !!Quickshell.env("HYPRLAND_INSTANCE_SIGNATURE")
    property var spots: ({})             // address -> Targets.targets' entry
    property var addresses: []           // which windows have one, in the order found (its surfaces)
    property var asked: ({})             // address -> what its × asks now ("Close htop?")
    property var askedAt: ({})           // address -> when it began asking
    property var lastTap: ({ address: "", monitor: "", x: 0, y: 0, at: 0 })
    // Windows Hyprland said are closed. Quickshell brings one back when an answer asked for before it closed arrives
    // after, and keeps it for good, which would leave an × standing on the bare desktop.
    property var gone: ({})
    signal outgoing(var msg)

    function refresh() {
        if (!live) return
        Hyprland.refreshMonitors()
        Hyprland.refreshToplevels()
        if (!settleTimer.running) settleTimer.start()
        lateTimer.restart()
    }

    function settle() {
        const clients = Hyprland.toplevels.values.map(t => t.lastIpcObject || null).filter(c => c && !gone[c.address])
        const monitors = Hyprland.monitors.values.map(m => m.lastIpcObject || null)
        take(Targets.targets(clients, monitors))
    }

    // (Also the way a test hands in what Hyprland would have said.)
    function take(list) {
        const shown = Targets.uncovered(Targets.offered(list, connected), panel)
        const by = {}
        for (const t of shown) by[t.address] = t
        spots = by
        const next = shown.map(t => t.address)
        if (JSON.stringify(next) !== JSON.stringify(addresses)) addresses = next
    }

    onConnectedChanged: refresh()
    onPanelChanged: refresh()

    function press(address) {
        const spot = spots[address]
        const saw = asked[address] || ""
        const now = Date.now()
        if (!spot || !Targets.meant(spot, now, lastTap, saw ? askedAt[address] : 0)) return
        lastTap = { address: address, monitor: spot.monitor, x: spot.x, y: spot.y, at: now }
        if (connected) outgoing(saw ? { type: "close_window", address: address, confirm: saw }
                                    : { type: "close_window", address: address })
        else closeHere(address)
    }

    // agentd's answer to a tap: a question to tap again for, or nothing left to ask.
    function handle(ev) {
        if (!ev || ev.type !== "close_window") return
        if (ev.confirm) return ask(ev.address, ev.confirm)
        forget(ev.address)
        if (ev.ok) {                     // closed now, or already gone: either way there is no window to mark
            gone[ev.address] = true
            refresh()
        }
    }

    function closeHere(address) {
        forget(address)
        // The selector is a table: a bare string is ignored by Hyprland, which would close the focused window.
        if (/^0x[0-9a-fA-F]+$/.test(address))
            Hyprland.dispatch('hl.dsp.window.close({ window = "address:' + address + '" })')
    }

    function ask(address, label) {
        const next = Object.assign({}, asked)
        next[address] = String(label)
        asked = next
        const at = Object.assign({}, askedAt)
        at[address] = Date.now()
        askedAt = at
        expire.restart()
    }

    function forget(address) {
        const next = Object.assign({}, asked)
        delete next[address]
        asked = next
    }

    Timer {
        id: expire
        interval: 6000
        onTriggered: root.asked = ({})
    }

    Timer {
        id: settleTimer
        interval: 40
        onTriggered: root.settle()
    }
    Timer {
        id: lateTimer
        interval: 250
        onTriggered: root.settle()
    }
    // A window that is dragged or resized says nothing, so while any × is up the windows are asked for again.
    Timer {
        interval: 400
        repeat: true
        running: root.live && root.addresses.length > 0
        onTriggered: root.refresh()
    }

    Connections {
        target: Hyprland
        enabled: root.live
        function onRawEvent(event) {
            // Their data starts with the window's address, without the 0x the clients' list writes.
            if (event.name === "closewindow") root.gone["0x" + String(event.data)] = true
            else if (event.name === "openwindow") delete root.gone["0x" + String(event.data).split(",")[0]]
            switch (event.name) {
            case "openwindow": case "closewindow": case "movewindow": case "movewindowv2":
            case "workspace": case "workspacev2": case "activespecial": case "activespecialv2":
            case "fullscreen": case "monitoradded": case "monitorremoved": case "focusedmon":
            case "changefloatingmode": case "activewindow": case "pin":
                root.refresh()
                break
            }
        }
    }

    Component.onCompleted: refresh()

    Variants {
        model: root.addresses
        PanelWindow {
            id: button
            required property string modelData
            readonly property var spot: root.spots[modelData] || null
            readonly property string question: root.asked[modelData] || ""
            // Found apart from `screen`, which Quickshell writes to as the window maps: a `visible` that read it loops.
            readonly property var monitor: Array.from(Quickshell.screens).find(s => spot && s.name === spot.monitor) || null
            screen: monitor
            visible: spot !== null && monitor !== null
            WlrLayershell.layer: WlrLayer.Top      // above the windows, under the bar and the cards
            WlrLayershell.namespace: "bombadil-close"
            WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
            exclusionMode: ExclusionMode.Ignore
            anchors { top: true; left: true }
            // The right edge stays at the window's corner; a question grows to the left of it.
            margins.left: spot ? Math.max(0, spot.x + Targets.SIZE - face.implicitWidth) : 0
            margins.top: spot ? spot.y : 0
            implicitWidth: face.implicitWidth
            implicitHeight: Targets.SIZE
            color: "transparent"

            Item {
                id: face
                anchors.fill: parent
                implicitWidth: button.question !== "" ? Math.max(Targets.SIZE, ask.implicitWidth + 28) : Targets.SIZE
                Accessible.role: Accessible.Button
                Accessible.name: button.question !== "" ? button.question : "Close window"

                Rectangle {
                    anchors.centerIn: parent
                    width: button.question !== "" ? parent.width - 6 : 24
                    height: button.question !== "" ? Kit.Theme.chipHeight : 24
                    radius: height / 2
                    color: hover.hovered ? Kit.Theme.glassRaised : Kit.Theme.glassChip
                    border.width: 1
                    border.color: button.question !== "" ? Kit.Theme.accent
                                  : (hover.hovered ? Kit.Theme.borderActive : Kit.Theme.border)
                    Behavior on width { NumberAnimation { duration: Kit.Theme.duration(150) } }
                }
                Text {
                    id: ask
                    anchors.centerIn: parent
                    visible: button.question !== ""
                    font.family: Kit.Theme.fontFamily
                    font.pixelSize: Kit.Theme.captionSize
                    color: Kit.Theme.fg
                    textFormat: Text.PlainText
                    text: button.question
                }
                Text {
                    anchors.centerIn: parent
                    visible: button.question === ""
                    font.family: Kit.Theme.fontFamily
                    font.pixelSize: 15
                    color: hover.hovered ? Kit.Theme.fg : Kit.Theme.muted
                    textFormat: Text.PlainText
                    text: "×"
                }
                HoverHandler { id: hover; cursorShape: Qt.PointingHandCursor }
                TapHandler { onTapped: root.press(button.modelData) }
            }
        }
    }
}
