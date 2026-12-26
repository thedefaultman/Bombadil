import QtQuick

// What the reading panel shows, from agentd's messages: the asks and whole answers a page at a time, the turn that
// runs, one turn's steps, and what a Reply points the pill at. Plain QtQuick with no Quickshell types, so tests can
// drive it offscreen. The panel's contents are ReadingPanel.qml and its surface ReaderWindow.qml.
QtObject {
    id: conv

    // Messages for agentd; shell.qml writes them to the socket.
    signal outgoing(var msg)
    // The person said "chat" or "close chat" (agentd's "reader"): the shell knows which screen they are on.
    signal asked(string op)
    // Reply was pressed: the pill takes the keyboard.
    signal replyWanted()
    // The person asked something new: the panel follows the newest end again.
    signal askedNow()
    // They are about to unfold or fold something on an entry: it stays where it is on screen.
    signal unfolding(string id)
    // Their Reply was sent beside their words and no turn has taken it yet: the "to: …" tag stays until one does.
    property bool replyAwaits: false

    property bool open: false
    property string screen: ""
    property int footRoom: 0         // how far the panel keeps above the screen's foot (narrow screens: the bar's cards)
    property var entries: []         // oldest first, as agentd sends them (conversation.py)
    property bool loaded: false      // a page has arrived since the bar started
    property bool loading: false
    property bool more: false        // there are older ones
    property bool freshNow: false    // the AI no longer remembers what is above the foot
    // What "Read" or Details asked for: the turn whose answer to show, and whether with its steps.
    property var wantTurn: null
    property bool wantSteps: false
    property string target: ""       // the entry to put in view; "" is the foot
    property int shows: 0            // counts up each time the view should be put at `target`
    property var openSteps: ({})     // entry id -> its "What it did" is open
    property var shownOutput: ({})   // copy key of a step -> what it printed is open
    property var steps: ({})         // entry id -> agentd's conversation_steps
    property var copied: ({})        // copy key -> true (copied) or false (it could not)
    property var running: null       // the turn that runs: {turn, ask, line, done, total, started}
    property var tasks: []           // the same, when agentd's status lists several of them
    readonly property var rows: tasks.length > 0 ? tasks : running ? [running] : []
    // The cards at the panel's foot: what runs, and the first two that wait, so that a long queue does not push the
    // conversation off the panel.
    readonly property var cards: {
        let waiting = 0
        return rows.filter(t => !t.waiting || ++waiting <= 2)
    }
    readonly property int moreWaiting: rows.length - cards.length
    // Cards move when a task comes or ends: a press just after that may have been meant for another one.
    readonly property int slip: 500     // (ms, as PillState.slip)
    property string _cardsAre: ""
    property double _movedAt: 0
    onCardsChanged: {
        const are = cards.map(t => t.turn).join(" ")
        if (are === _cardsAre) return
        if (_cardsAre !== "") _movedAt = Date.now()
        _cardsAre = are
    }
    function slipped() { return Date.now() - _movedAt < slip }
    property var replyTo: null       // {label, about: entry id} or {label, follows: turn}
    property var _ids: ({})          // turn -> entry id

    readonly property int kept: 30   // the entries held while the panel is closed (a page; "Show earlier" has the rest)

    function handle(ev) {
        if (!ev) return
        if (ev.type === "reader") {
            asked(ev.op === "close" ? "close" : "open")
        } else if (ev.type === "conversation") {
            _page(ev)
        } else if (ev.type === "conversation_changed") {
            if (ev.id) _ids[ev.turn] = String(ev.id)
            if (open) _request("")
        } else if (ev.type === "conversation_steps") {
            steps = _with(steps, String(ev.id), ev)
        } else if (ev.type === "conversation_copied") {
            copied = _with(copied, copyKey(ev.id, ev.block, ev.step), ev.ok === true)
        } else if (ev.type === "status") {
            if (Array.isArray(ev.tasks)) tasks = ev.tasks.map(_task).filter(t => t !== null)
            else if (!ev.busy) running = null
        } else if (ev.type === "queued") {
            // agentd's answer to a prompt that is a turn. A word it answers itself has none, and keeps the tag.
            if (replyAwaits) { replyAwaits = false; clearReply() }
        } else if (ev.type === "event") {
            _event(ev)
        }
    }

    function _event(ev) {
        if (ev.kind === "turn_start") {
            running = { turn: ev.turn, ask: shortAsk(ev.prompt), line: "On it", done: 0, total: 0 }
        } else if (ev.kind === "status" || ev.kind === "plan") {
            // Several can run: the step is its own task's, in the list and in the one the list may not have yet.
            if (running !== null && ev.turn === running.turn) running = _step(running, ev)
            tasks = tasks.map(t => t.turn === ev.turn ? _step(t, ev) : t)
        } else if (running !== null && ev.turn === running.turn && ev.kind === "turn_end") {
            running = null
        } else if (ev.kind === "local" && ev.action === "hide" && ev.phase === "done" && ev.ok === true) {
            close()      // "hide" puts the panel away with the rest
        }
    }

    function _task(t) {
        if (!t || typeof t !== "object" || t.turn === undefined) return null
        const was = tasks.find(x => x.turn === t.turn) || (running !== null && running.turn === t.turn ? running : null)
        const line = t.state === "waiting" ? "waiting"
                     : t.line || (was ? was.line : "") || (t.state === "running" ? "On it" : t.state || "")
        return { turn: t.turn, ask: shortAsk(t.prompt), line: String(line), waiting: t.state === "waiting",
                 done: was ? was.done : 0, total: was ? was.total : 0 }
    }

    // What a status or a plan of a task changes on its row.
    function _step(task, ev) {
        if (ev.kind === "status") return _with(task, "line", ev.text || task.line)
        const all = Array.isArray(ev.steps) ? ev.steps : []
        return Object.assign({}, task, { total: all.length, done: all.filter(s => s.status === "completed").length })
    }

    function _page(ev) {
        loading = false
        const got = Array.isArray(ev.entries) ? ev.entries : []
        if (ev.before) {                       // older ones, above what is there
            entries = got.concat(entries)
            more = !!ev.more
            return
        }
        // The newest page again (a turn ended): older pages the person asked for stay above it.
        const at = got.length > 0 ? entries.findIndex(e => e.id === got[0].id) : -1
        if (at > 0) entries = entries.slice(0, at).concat(got)
        else { entries = got; more = !!ev.more }
        freshNow = !!ev.fresh_now
        loaded = true
        if (wantTurn !== null) {
            const id = _ids[wantTurn]
            const found = id === undefined ? undefined : entries.find(e => e.id === id)
            target = found ? found.id : ""
            // Only the turn that was asked for is unfolded: another's steps would read as this one's.
            if (wantSteps && found && found.steps && !openSteps[found.id]) toggleSteps(found.id)
            // Its row may not be written yet (turn_end comes first): it is looked for again when it is.
            if (id !== undefined) wantTurn = null
            shows++
        }
    }

    // Opened by "chat" (the foot), by Read on a finished line or by Details (that turn, with its steps).
    function show(screenName, turn, withSteps) {
        screen = screenName || ""
        open = true
        wantTurn = turn === undefined || turn === null ? null : turn
        wantSteps = withSteps === true
        if (wantTurn === null) { target = ""; shows++ }
        _request("")
    }

    function close() {
        open = false
        wantTurn = null
        if (entries.length > kept) { entries = entries.slice(-kept); more = true }
    }

    function lost() {
        loading = false
        running = null
        tasks = []
    }

    function _request(before) {
        loading = true
        outgoing({ type: "conversation", before: before })
    }

    function older() {
        if (more && !loading && entries.length > 0) _request(entries[0].id)
    }

    function toggleSteps(id) {
        const now = !openSteps[id]
        openSteps = _with(openSteps, id, now)
        if (now && !steps[id]) outgoing({ type: "conversation_steps", id: id })
    }

    function toggleOutput(key) { shownOutput = _with(shownOutput, key, shownOutput[key] ? undefined : true) }

    function copyKey(id, block, step) {
        return String(id) + ":" + (block === undefined || block === null ? "" : block)
                          + ":" + (step === undefined || step === null ? "" : step)
    }

    // A Copy button: agentd copies from its log, so the whole of it goes, however long.
    function copy(id, block, step) {
        const msg = { type: "conversation_copy", id: id }
        if (block !== undefined && block !== null) msg.block = block
        if (step !== undefined && step !== null) msg.step = step
        const key = copyKey(id, block, step)
        if (copied[key] !== undefined) copied = _with(copied, key, undefined)
        outgoing(msg)
    }

    function shortAsk(prompt) {
        const parts = String(prompt || "").replace(/^\[from app [^\]\s]+\]\s*/, "").split(/\n[ \t]*\n/)
        const own = parts.filter(p => !/^\[(Screen\]|asked by )/.test(p))
        return (own.length > 0 ? own : parts).join(" ").replace(/\s+/g, " ").trim()
    }

    function replyToEntry(entry) {
        replyTo = { label: shortAsk(entry.ask), about: entry.id }
        replyWanted()
    }

    function replyToTask(task) {
        replyTo = { label: task.ask, follows: task.turn }
        replyWanted()
    }

    function clearReply() { replyTo = null }

    // What goes beside the words the pill sends while "to: …" is up.
    // The person pressed Enter in the pill. `tagged` says the Reply's answer went beside the words.
    function sent(tagged) {
        replyAwaits = tagged && replyTo !== null
        askedNow()
    }

    function extra() {
        if (replyTo === null) return ({})
        return replyTo.about ? { about: replyTo.about } : { follows: replyTo.follows }
    }

    function narrow(screenWidth) { return screenWidth < 1100 }

    // About two fifths of the screen; on a narrow one it covers the windows rather than squeezing them.
    function widthFor(screenWidth) {
        if (narrow(screenWidth)) return Math.min(520, screenWidth - 24)
        return Math.round(Math.max(400, Math.min(520, screenWidth * 0.38)))
    }

    function _with(map, key, value) {
        const out = Object.assign({}, map)
        if (value === undefined) delete out[key]
        else out[key] = value
        return out
    }
}
