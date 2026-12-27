import QtQuick
import Quickshell.Hyprland

// The keys that give the pill the keyboard, answered here in the bar's own process. hyprland.lua
// binds a tap on Super and Alt+Space to these two shortcuts (hl.dsp.global("bombadil:pill-release")
// and "bombadil:pill-press"), so the key reaches the pill at once. It used to run `bombadil pill`,
// a Python start and a round trip through agentd, and on a busy machine the first letters
// had gone to the window underneath before the pill had the keyboard.
//
// A name says which edge it listens to, and the bind has to give it that edge: a tap fires when Super
// is let go (a bind with release = true), Alt+Space when it goes down. Hyprland drops a shortcut nobody
// has registered without a word, so the names are the same in the lua; tests/test_iso_profile.py
// holds them together. Make this once: the protocol refuses a second registration of the same
// appid and name, and the client that comes second crashes, so it is not made per screen.
//
// A tap that came to nothing gets another one. While the bar is still starting, or the machine is flat out, Hyprland
// keeps the taps and the bar gets them all at once when it listens again: the first gave the pill the keyboard and the
// second took it back, so a person who tapped twice saw nothing. Taps this close together are one wish, and count once.
QtObject {
    id: keys
    required property var pill   // the PillState to summon
    readonly property int together: 400   // ms
    property double last: -1e9
    property var clock: () => Date.now()   // (a test has its own)
    property var loop: null      // the LoopState that tells agentd a key was pressed here (it cannot see one)
    property var talk: null      // the TalkState that Super+Space, held or tapped, talks to

    function tapped() {
        const at = clock()
        const again = at >= last && at - last < together   // (a clock set back never makes the keys deaf)
        last = at
        if (!again) summon()
    }

    // agentd hears of the key first, so that how long the keyboard took is counted from the press. It is one
    // line on an open socket: nothing waits for it.
    function summon() {
        if (loop) loop.summonedHere()
        pill.summon("")
    }

    // (A QtObject has no default property for children: each shortcut is a property.)
    property GlobalShortcut tap: GlobalShortcut {
        appid: "bombadil"
        name: "pill-release"
        description: "Tap Super: the pill takes the keyboard (a second tap gives it back)"
        onReleased: keys.tapped()
    }
    property GlobalShortcut talkKey: GlobalShortcut {
        appid: "bombadil"
        name: "talk"
        description: "Hold Super+Space and talk; let go to send. A tap goes on until the next tap."
        onPressed: if (keys.talk) keys.talk.press()
        onReleased: if (keys.talk) keys.talk.release()
    }
    property GlobalShortcut key: GlobalShortcut {
        appid: "bombadil"
        name: "pill-press"
        description: "Alt+Space: the pill takes the keyboard (a second press gives it back)"
        onPressed: keys.tapped()
    }
}
