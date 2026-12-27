import QtQuick

// Talking instead of typing, as the bar sees it: the take agentd is hearing (talk.py), and the presses of the mic
// and of Super+Space. A press held longer than `tap` ms ends when it is let go; a shorter one was a tap, and it
// goes on listening until the next press or a pause. Esc throws the words away, whatever is on its way.
// "getting" is not a take: the speech model is on its way down, and the pill works as usual meanwhile.
// Plain QtQuick with no Quickshell types, so tests can drive it offscreen.
QtObject {
    id: talk

    property bool ready: false        // agentd can hear: it said so after our hello, and the mic shows
    property string state: "off"      // off | getting | listening | writing
    property string words: ""         // what has been heard so far, drawn in grey
    // The newest of those words, whole ones, for a line that has room for few of them.
    readonly property string recent: words.length <= 60 ? words
                                     : "…" + words.slice(-60).slice(words.slice(-60).indexOf(" ") + 1)
    property real level: 0            // how loud, 0 to 1, for the mic's ring
    property bool latched: false      // a tap: nobody is holding anything
    property string note: ""          // agentd's words while it gets the speech model
    property bool bare: false         // no field to show the words in (a full-screen window): Super+Esc, not Esc
    property string screen: ""        // where the take being started is shown, set as it starts
    property var _screens: ({})       // ... and where each was: its words go back there
    property var aimAt: null          // the task the take being started is about (PillState.aim), set as it starts
    property var _aims: ({})          // ... and what each was: its words are about that one
    property string barred: ""        // why no take can start just now, said when one is asked for

    readonly property bool listening: state === "listening"
    readonly property bool busy: state !== "off"
    // A take is on: the pill shows its words, and Esc is for them.
    readonly property bool taking: state === "listening" || state === "writing"
    // The line above the pill while a take is on, or the model is on its way.
    readonly property string line: state === "listening" ? "Listening. " + (latched ? "Press again" : "Let go")
                                                          + " to send, " + (bare ? "Super+Esc" : "Esc") + " throws it away."
                                   : state === "writing" ? "Writing it down"
                                   : state === "getting" ? note + (bare ? "." : ". Esc stops it.") : ""

    property int tap: 400             // ms
    property var clock: () => Date.now()   // (a test has its own)
    property real _down: 0            // when the press still held went down; 0 while none is
    property int _n: 0                // the newest take, numbered here so that each answer says which it is of
    property int _dead: 0             // takes up to here were thrown away: nothing more of theirs counts
    property string _missed: ""       // why an earlier take came to nothing, said when the one that is on ends

    signal outgoing(var msg)
    signal starting()                 // the pill takes the keyboard, so that Esc and Enter reach it
    signal heard(string words, bool send, string line, string screen, var on)    // put these words in that pill
    signal said(string line)          // a sentence for the line, when a take came to nothing

    // Where said words go in the pill's field, whether they go on from there, and what the line says if not.
    // Into an empty field they are sent as Enter would send them. Onto something already there they join it and
    // wait: the whole line is looked over before it goes, and a word that waits for Enter never rides along with
    // the next thing said. With no field (`hidden`) nothing can be looked over, so what would wait is not kept.
    // `held`: the pill still has the keyboard; a keyboard the person took elsewhere stays where they took it.
    function place(typed, words, send, line, hidden, held) {
        const onto = typed.trim() !== ""
        if (hidden && (onto || !send)) {
            _missed = ""
            return { text: typed, send: false, say: "Not sent. Leave full screen, then say it again." }
        }
        const text = onto ? typed.trim() + " " + words : words
        if (send && !onto) return { text: text, send: true, say: "" }
        _missed = ""          // (words that wait, or are not kept, say so: an older failure is not said over it)
        const wait = !onto && line ? line : "Press Enter to send."
        return { text: text, send: false,
                 say: held ? wait : "Click the pill, then " + wait.charAt(0).toLowerCase() + wait.slice(1) }
    }

    function press() {
        if (!ready || _down > 0) return
        if (state === "listening") { finish(); return }
        if (state === "getting") { said(note + "."); return }     // (where it has got to, over whatever the line says)
        if (barred !== "") { said(barred); return }
        state = "listening"           // something true at once; agentd confirms
        words = ""; level = 0; latched = false; note = ""
        _n += 1
        _down = clock()
        starting()                    // (which says where this one is, and whether that is a bare one)
        _screens[_n] = screen
        _aims[_n] = aimAt
        outgoing({ type: "talk", op: "start", n: _n, bare: bare })
    }

    function release() {
        const down = _down
        _down = 0
        if (down <= 0 || state !== "listening") return
        if (clock() - down < tap) {
            latched = true
            outgoing({ type: "talk", op: "latch" })
        } else finish()
    }

    function finish() {
        if (state !== "listening") return
        _down = 0
        state = "writing"
        level = 0
        outgoing({ type: "talk", op: "finish" })
    }

    // Esc.
    function cancel() {
        if (!busy) return false
        _dead = _n
        _off()
        outgoing({ type: "talk", op: "cancel" })
        _tellMissed("")
        return true
    }

    function _off() {
        state = "off"; words = ""; level = 0; latched = false; note = ""
        _down = 0
    }

    // The line is the take's while one is on, so an earlier take's failure waits for it to end.
    function _tellMissed(instead) {
        const missed = _missed
        _missed = ""
        if (instead) said(instead)
        else if (missed) said(missed)
    }

    // The socket to agentd dropped: whatever it was hearing is gone with it.
    function lost() {
        ready = false
        _missed = ""
        _off()
    }

    function handle(ev) {
        if (!ev || ev.type !== "talk") return
        if (ev.state === "ready") { ready = true; return }
        const n = Number(ev.n) || 0
        if (n <= _dead || n > _n) return     // thrown away, or a take this bar never began
        if (ev.state === "heard") {
            // (an earlier take, written down while the next one is being heard, still goes)
            if (n === _n) _off()
            heard(String(ev.text || ""), ev.send === true, String(ev.line || ""), _screens[n] || "",
                  _aims[n] === undefined ? null : _aims[n])
            if (n === _n) _tellMissed("")      // (not said when `place` held the words: that line comes first)
            return
        }
        // An earlier take that came to nothing still says why, without touching the one that is on.
        if (n !== _n) {
            if (ev.state === "off" && ev.line) { if (taking) _missed = String(ev.line); else said(String(ev.line)) }
            return
        }
        if (state === "off") return
        if (ev.state === "listening") {
            if (state === "writing") return     // a level on its way when we finished
            state = "listening"
            words = String(ev.text || "")
            level = Number(ev.level) || 0
            latched = ev.latched === true || latched
        } else if (ev.state === "writing") {
            state = "writing"
            words = String(ev.text || "")
        } else if (ev.state === "getting") {
            state = "getting"
            note = String(ev.line || "")
        } else if (ev.state === "off") {
            _off()
            _tellMissed(String(ev.line || ""))
        }
    }
}
