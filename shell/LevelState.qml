import QtQuick

// The level a key of the keyboard just changed (the sound, the microphone, the screen's light), for the line above the
// pill to show for a moment (StatusLine.qml). bombadil-key makes the change and then tells the bar how things stand:
// `quickshell ipc ... call -- level show volume 45 false` (shell.qml). Any program of the person's can do that, so it
// passes the name of something in the lists below and never words: the line is where agentd's warnings are read, and
// nothing else gets to say what it likes there.
// Plain QtQuick with no Quickshell types, so tests can drive it offscreen.
QtObject {
    id: level

    property bool on: false          // a level is up; what it said stays in the properties while the line fades
    property string kind: ""
    property int value: 0            // 0 to 100
    property bool muted: false
    property string screen: ""       // the screen that shows it: the one the person was on ("" = every screen)

    // How long it stays after the last press: a level is glanced at, words have to be read.
    readonly property int stays: metered || kind === "mic" ? 1500 : 3500

    // Has a percentage and a bar.
    readonly property bool metered: kind === "volume" || kind === "brightness"
    readonly property string words: kind === "volume" ? (muted ? "Sound off" : "Volume")
                                    : kind === "mic" ? (muted ? "Microphone off" : "Microphone on")
                                    : kind === "brightness" ? "Brightness"
                                    : (says[kind] || "")
    // What a key did that has no level, and why one did nothing.
    readonly property var says: ({
        "screenshot": "Saved a picture of the screen",
        "no-brightness": "The brightness of this screen can’t be changed here",
        "no-sound": "There is nothing to play sound on",
        "no-mic": "There is no microphone",
        "no-player": "Nothing is playing",
        "no-picture": "The picture of the screen could not be saved",
        "no-password": "Set a password first: type \"set a password\".",
        "no-lock": "The screen could not be locked"
    })

    function show(kind, value, muted, screen) {
        const known = ["volume", "mic", "brightness"].indexOf(kind) >= 0 || says.hasOwnProperty(kind)
        if (!known) return
        level.kind = kind
        level.value = Math.max(0, Math.min(100, Math.round(Number(value) || 0)))
        level.muted = muted === true
        level.screen = String(screen || "")
        on = true
        _end.restart()   // (a held key keeps it up)
    }

    // Runs only while a level is up.
    property Timer _end: Timer {
        interval: level.stays
        onTriggered: level.on = false
    }
}
