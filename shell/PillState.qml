import QtQuick

// What the pill and the line above it show, worked out from agentd's events.
// Plain QtQuick with no Quickshell types, so tests can drive it offscreen.
QtObject {
    id: pill

    // Messages for agentd; shell.qml writes them to the socket.
    signal outgoing(var msg)
    // The bar is asked to take the keyboard (Super was tapped, or Alt+Space was pressed), or an app
    // asked for the pill with words already in it ("About ~/lease.pdf: ", from the Brain's Ask about this).
    // `tip` is a tip's button (the Tips card, the Tips app): its words wait for the person, and never replace theirs.
    signal summoned(string text, bool tip)
    // The drawer is opening: the bar gives the keyboard back so the drawer can take it.
    signal handOff()
    // A card with a box wants the keyboard: the person pressed Reply and this is the card that came of it, or
    // clicked in a box. The bar takes the keyboard on the screen they are on and gives it to the box.
    signal cardKeys()
    // The person typed in a card's box, or moved in a list or over a notice's chips with the keyboard: whoever holds
    // the keyboard for it (the bar's idle timer) starts waiting again.
    signal typing()
    // agentd asked what to call the user: the card is up and wants the keyboard.
    signal asked()
    // Super while the card holds the keyboard: the keys go to the pill's field (shell.qml).
    signal focusPill()
    // A welcome line just took the line: the shell notes which screen had the focus.
    signal welcomeShown()

    property bool connected: false
    property bool busy: false
    property string provider: ""
    property var entries: []         // launcher words: [{name, title, kind, words}]
    property var queue: []           // prompts waiting their turn: [{turn, prompt, wait, now}]; wait says when it runs or what it waits for

    // Several asks can run at once (docs/design/several-tasks.md). The line is of one of them, `turn`; each one that
    // runs has a record: {turn, prompt, startedAt, line, source, risk, command, because, why, after, result, ok, error}.
    property var tasks: []
    readonly property var also: tasks.filter(t => t.turn !== turn)     // the others, as "also" chips
    property var done: []            // ended while others still ran: their words wait here, {turn, prompt, words, source}
    property bool together: false    // the closing line's Undo takes back several tasks
    property string _doneFlash: ""   // the flash that is a finished task's words: Esc puts it away, a new ask is about it
    property var _doneFlashTurn: null
    property string _saidOver: ""    // ... with a sentence of the shell's over them (say): both, the sentence and
    property string _saidWords: ""   // the words under it
    property string _saidUnder: ""
    property var _shownWas: null     // the task on the line before this one, and when this one came to it
    property double _shownAt: 0

    // Whether the machine can talk to its AI yet (agentd's "setup"): which AI (first boot),
    // signed in, the sign-in under way in the browser, out of plan or paused by hand ("resting").
    // Its line shows when no turn runs, with chips under it; prompts typed meanwhile wait in the queue.
    property string setupState: ""   // choose, checking, signed_out, offline, signing_in, resting, ready
    property string setupLine: ""
    property string setupTone: "step" // step, ask, error, done
    property var setupActions: []    // chips: [{id, label, style: big | primary | quiet}]
    readonly property bool ready: setupState === "" || setupState === "ready" || setupState === "checking"
    // The AI is out of plan or spending, or paused by hand: asks wait, everything else works.
    readonly property bool resting: setupState === "resting"
    // While resting: agentd's {provider, why, kind, until, when, hint, note, wait}, else null.
    property var rest: null
    // What the empty field says while resting ("Open or find anything. Asks wait for 15:00."), else "".
    readonly property string restHint: resting && rest && rest.hint ? String(rest.hint) : ""
    // While resting, what agentd found on this computer for the ask just kept (apps, launcher words, past
    // asks): {turn, line, matches: [{id, kind, label, hint}]}, else null. The line says when the ask runs
    // and what was found, and the matches are the chips under it, only while that line is on screen.
    property var found: null
    readonly property bool foundShown: mode === "resting" && found !== null && line === found.line
    readonly property var foundChips: foundShown ? found.matches : []

    // Notices: lines another service says (new mail, a draft that is ready, a receipt), kept by
    // agentd and sent here as "notice" and "notice_end". The newest takes the line while nothing
    // else has it (no turn, no setup, no answer to something typed); a warning stays ahead of news,
    // so a run of new mail never hides "That was not your press on Send".
    // A warning also takes the line from a finished turn, an answer and the setup line, which can last
    // for good (a sticky Undo, a signed-out AI) and so would keep a warning from ever being read; only a
    // turn that is running keeps the line from it, and the warning is there when it ends. News waits.
    // What the person asked to be told (`keep`: a promise's line) cannot wait for what may last for good either: it
    // takes the line from the setup line, and from a line that stays only for its picture once that line has had its
    // time. While a turn runs it shows for a moment over the turn's line, and is there when the turn ends.
    // One that has something to press now (`keep` with the tone "ask": a meeting's Join) does not wait for a warning
    // that stands all day either: a warning that has had its reading time (`read`) is behind it until it goes.
    // [{id, source, line, tone, actions: [{id, label, style, notice}], ttl, at, keep, ended, read}]
    property var notices: []
    readonly property var notice: notices.length > 0 ? notices[0] : null
    readonly property bool noticeShown: notice !== null && flash === ""
                                        && (mode === "idle" || (notice.tone === "error" && mode !== "working")
                                            || (notice.keep && (mode === "setup"
                                                || (mode !== "working" && pictureStays && lineRead))))
    readonly property int maxNotices: 8   // agentd keeps four; a number here only guards against a runaway
    readonly property int noticeOnLine: noticeShown ? notice.id : -1
    onNoticeOnLineChanged: noticeAt = _now()
    property double noticeAt: 0      // when the notice on the line took it, or last had something new to say
    property int readFor: 12000      // how long a warning is on the line before it counts as read (ms)
    property bool noticeKeys: false  // the keyboard is on a chip of the line, on any screen
    // A line with something to press now waits or is read. The line that says the AI rests does not take its place: it
    // is owed until that one has gone. Gone by a press on it, what the press brings has the line first, and what is
    // owed waits until the pill is asked for or another line has gone.
    readonly property bool toPress: notices.some(n => n.keep && n.tone === "ask")
    onToPressChanged: if ((mode === "idle" || (lineRead && pictureStays && (mode === "local" || mode === "closing")
                                                && !_lineHeld())) && connected && !_answered) _sayOwed()
    property bool _answered: false   // the notice that ends just now was pressed

    // The wheel of the browser: `on` while the browser is the person's ("You have the browser": they took it, or
    // the machine handed it over) or a button there waits for their own press ("Yours: Send"). `host` is the page's.
    // agentd turns it on and off. It lasts through the rest of the turn, its closing line, the idle pill and a turn
    // somebody else asks for, so nothing here ends it with a turn or a line: only Done does, and a lost socket.
    // WheelRow draws it.
    readonly property var _noWheel: ({ on: false, line: "", host: "" })
    property var wheel: _noWheel
    // A "continue" is on its way: pressed or typed, it waits in the queue or runs. Continue is gone meanwhile, so
    // that one press is one "continue". `_goingOn` covers the moments the queue does not: "asked" from the press
    // until agentd lists it, "runs" from the start of its turn until agentd says whose the wheel is.
    readonly property bool continuing: _goingOn !== "" || queue.some(q => _isContinue(q.prompt))
    property string _goingOn: ""     // "", asked, runs
    property double _continuedAt: 0  // when Continue was last pressed
    readonly property int slip: 500  // the second click of a double click comes within this (ms)
    readonly property int glance: 150   // ... and a task on the line for less than this was not seen there

    // The line: "working" while a turn runs, "closing" for how it ended, "local" for an
    // open/undo/stop answered without the model, "welcome" for agentd's greeting, "setup" for choosing
    // the AI and signing in, "resting" for the AI out of plan or paused (it fades like a closing line),
    // "idle" when there is nothing to say.
    property string mode: "idle"
    property string line: ""
    property string source: "step"   // step (plain words), agent (its own words), error
    property string risk: ""         // "", "system" (amber) or "irreversible" (red)
    property string command: ""      // the exact command under a marked step
    property string because: ""      // why this step happens, in the agent's own words from just before it
    property string why: ""          // the reason of the last step, kept over the agent's own words that follow it
    property string after: ""        // "after reading wireguard.com/quickstart", on a marked step after an outside read
    property double startedAt: 0     // for the seconds counter
    property var turn: null
    property bool optimistic: false  // "On it" shown before agentd confirmed a turn
    property bool changed: false
    property bool irreversible: false
    property bool stopped: false
    property bool sticky: false      // a closing line that stays until the next prompt
    property var undoMsg: null       // a local receipt's own Undo: the message the button sends, not the machine's undo
    property int undoPoint: 0        // the restore point of the turn the closing line is about: what its Undo goes back to
    // The line of an undo that can be taken back: it carries a Redo button while it is what is on screen.
    property string redoLine: ""
    readonly property bool canRedo: mode === "local" && redoLine !== "" && line === redoLine
    // What undo and redo did: several files and reasons, so the line may run longer than the others.
    property string accountLine: ""
    readonly property bool isAccount: mode === "local" && accountLine !== "" && line === accountLine
    // What the turn kept in Autopilot ({name, title, when}): a chip beside its closing line, for a while.
    property var kept: []
    property var offers: []          // the buttons under an update's closing line (agentd's turn_end)
    property var offerTurn: null
    // The next steps offered under an answer (offer_actions; turn_end "asks"): {id, label}, of the turn `nextTurn`. They
    // go with the answer's words (`nextLine`) and are only shown where those words are.
    property var nextSteps: []
    property var nextTurn: null
    property string nextLine: ""
    property double nextAt: 0        // when they appeared: a click meant for what was there before is not a press
    readonly property var shownNext: nextSteps.length > 0 && (flash !== "" ? flash === nextLine
                                     : (mode === "closing" || mode === "local") && line === nextLine) ? nextSteps : []
    // What the turn learned about the person, forgot, or holds until they press Keep (agentd's turn_end): {id, text,
    // from, done}. `done` is what a press made of one ("Forgotten", "Kept", "Put back").
    property var learned: []
    property var forgot: []
    property var held: []
    property double keptAt: 0
    readonly property int keptFor: 10000
    property double lineAt: 0        // when the closing or local line appeared
    property int fadeAfter: 12000    // how long a closing or local line stays (ms)
    property bool lineRead: false    // a line kept by its picture has been there that long (StatusLine keeps the time)
    onLineAtChanged: lineRead = false
    // The reading panel is there (shell.qml): a finished turn's Details and a click on its line open it there, not in
    // the drawer. A running turn keeps the drawer, which follows it as it goes.
    property bool readerHere: false
    signal readWanted(var turn, bool steps)
    property bool more: false        // agentd says the answer is longer than the line shows (turn_end "more")
    // The turn's row is on the panel (turn_end "on_panel"). A routine's run, or a turn that will run again, is not:
    // its Details keeps the drawer.
    property bool onPanel: false
    property bool opened: false      // it has been opened on the panel since: the line fades as any other does
    property string flash: ""        // a local answer shown over a running turn for a moment
    property double flashAt: 0
    property int flashFor: 3500      // how long it stays (ms); the reason for "why" stays longer
    property var flashUndo: null     // the Undo of a flash that has one (a note taken while a turn runs)
    property string _flashUndoFor: ""
    onFlashChanged: if (flash !== _flashUndoFor) flashUndo = null
    property int hovers: 0           // lines being hovered, on any screen: none fades meanwhile
    // The picture above the line (a diagram card from show_card, system_map or a receipt), or null.
    // One at a time: a newer one replaces it; Esc and its × put it away; the next turn clears it.
    property var card: null
    // A picture you asked for keeps the line that came with it. The picture sits above the line, so
    // when the line faded the picture dropped by the line's height, and a click aimed at its × (or at
    // a box) missed. A receipt is not asked for: it fades with its line. Esc or × puts both away.
    readonly property bool pictureStays: !!card && !card.receipt && !card.partial
    property double cardAt: 0
    // Which card, and how many times agentd has handed the bar a whole card (not a change of a draft): a face that
    // drew the same card before tells agentd again what it has drawn, since agentd may have lost it meanwhile.
    readonly property string cardId: card && typeof card.id === "string" ? card.id : ""
    property int cardEpoch: 0
    // The kinds of card the bar draws. A diagram is the machine's or the agent's; the rest come from connections
    // (agentd checks them with cards.py before they get here) and have faces of their own (CardHost).
    readonly property var cardKinds: ["diagram", "message", "task", "list"]

    // A message or task card has a box the person writes in, and a button that sends what is in it.
    // `composeId` is the card whose box the person is in (it has the keyboard, or words in it): that card is not
    // taken away by a window opening or by the next turn the way a picture is, because the person is in the
    // middle of something. A face tells the pill through compose(); it is false for any other card.
    property string composeId: ""
    property bool composeFocus: false
    property bool composeText: false
    readonly property bool composing: !!card && composeId !== "" && card.id === composeId && (composeFocus || composeText)
    // Somebody is writing in it: the keyboard is in the box, or words the person typed stand there and have not gone.
    // What was sent or copied, and a draft only the agent wrote, keep nothing else from the screen.
    property bool composeOwn: false
    readonly property bool writing: composing && (composeFocus || composeOwn)
    // The newest picture (or list, see _takeCard) that came meanwhile. It is shown when the card has gone, or nobody
    // writes in it any more and the keyboard leaves it, so never as Send is pressed: the card says then what came of
    // it. Not once it is old news, as one on the screen would go.
    property var _waiting: null
    property bool _drawing: false       // a word asked for a picture ("how am i connected"), and it is on its way
    property bool cardHasKeys: false    // the keyboard is on the card, on any screen
    // The right-click menu (PointerMenu.qml) was asked for on a field of the card: the person is still in it,
    // though the menu has the keys for now.
    property bool menuOnCard: false
    onMenuOnCardChanged: if (!menuOnCard) Qt.callLater(_showWaiting)
    readonly property bool _cardFree: !card || !(writing || cardHasKeys || menuOnCard)
    onCardHasKeysChanged: Qt.callLater(_showWaiting)     // (it goes from box to box in a task)
    onCardIdChanged: Qt.callLater(_showWaiting)
    // The proposal whose press is out: the Send button is dimmed from the press until agentd answers, so a second
    // click on it sends nothing, and the line agentd said of a press it refused (shown under the button).
    property string pressOut: ""
    property string pressLine: ""
    property string pressLineFor: ""    // the proposal that line is about: it goes when that one is typed in again
    // When the person last pressed Reply (a chip on a notice, a button on a card, a row that opens a thread): the
    // card with a box that comes of it, in the seconds after, takes the keyboard. One the agent opened takes nothing.
    property double _askedAt: 0
    readonly property int askGrace: 8000
    property string _askedCard: ""      // the card that press opens, whoever wrote the draft in it ("" = it names none)
    property int _askedNotice: -1       // the notice it was on: agentd ends that one right after the card it brings
    property string _heard: ""          // the kind of agentd's last message
    // The AI card, which a click on the stone opens when no turn runs: one row per AI with its
    // switch. aiRows is agentd's "ai" message: [{name, title, state, text, on, enabled, current}].
    property var aiRows: []
    property bool aiOpen: false
    // The model and effort, from agentd's "model" message: {name, effort_word, chosen, provider, model, effort, models,
    // efforts, answered}. The chip beside the clock shows the name; the AI card has the choices.
    property var modelInfo: ({})
    readonly property string modelName: String(modelInfo.name || "")
    readonly property string modelEffort: String(modelInfo.effort_word || "")
    // The card was opened for the model (the chip, or the word "model"), so a turn does not put it away.
    property bool _forModel: false
    readonly property bool modelCardUp: aiOpen && _forModel
    signal modelRequested()     // the word "model": shell.qml gives the card the keyboard
    property bool _holdingComing: false      // a click asked for the holding card and it has not arrived
    property double _dropHoldingUntil: 0     // ... and the click was taken back before it did
    // Details was asked for and not put away since: the bar cannot see the drawer, so this is its
    // guess, enough to tell an Esc that should have closed something from one that had nothing to close.
    property bool drawerUp: false
    // Esc and the Stop dot act while a turn runs, from the moment Enter showed "On it", and
    // while a sign-in is under way (they call it off).
    readonly property bool stoppable: busy || optimistic || setupState === "signing_in"
    onStoppableChanged: if (stoppable && !_forModel) aiOpen = false   // the stone is Stop now

    // The welcome line (mode "welcome"): a greeting from agentd. It waits for the first key or
    // pointer movement, fades fadeAfter ms later, and is never on screen longer than welcomeMax.
    property double touchedAt: 0     // 0 until that first touch after the welcome appeared
    property int welcomeMax: 30000
    property int welcomeId: 0
    // A full-screen window is in front (shell.qml binds it): a greeting is dropped, not queued.
    property bool fullscreen: false
    // Presence as the bar last told agentd (the IdleMonitor in shell.qml).
    property bool idle: false
    // agentd's persona_ask while the card is up, else null:
    // {line, name, voice, current, voices: [{id, name, card}]}
    property var personaAsk: null
    // agentd's recovery_key while the card is up, else null: {card, key, qr: ["1011...", ...], again, problem}
    property var recoveryKey: null
    // The mark's face (Kit.Stone): what the machine is doing, in a word. The pill adds "listening" for
    // the screen that holds the keyboard.
    //   starting  since boot, until agentd first answers (not yet offline)
    //   offline   agentd was there and is gone, or never came
    //   needs     the machine waits on you: a session asks (needsYou, the desk sets it), or setup does
    //   working   a turn runs, "On it" is showing, or a sign-in is under way
    //   resting   the AI is out of plan or paused by hand: nothing for you to do, so never needs
    //   stopped   the closing line says it was stopped
    //   done      a turn just finished (the stone hops once, then sits as at rest)
    //   rest      otherwise
    property bool booting: true      // the shell turns this off a while after it starts
    property bool seen: false        // agentd has answered since the bar started
    property bool needsYou: false
    readonly property string face: {
        if (!connected) return !seen && booting ? "starting" : "offline"
        if (needsYou || (mode === "setup" && (setupState === "choose" || setupState === "signed_out" || setupState === "offline")))
            return "needs"
        if (busy || optimistic || mode === "working" || setupState === "signing_in") return "working"
        // A turn the limit stopped is resting already, before agentd's setup says so.
        if (resting || (mode === "closing" && _cutOff)) return "resting"
        if (mode === "closing") return stopped ? "stopped" : (source === "error" ? "rest" : "done")
        return "rest"
    }
    // Back from a drop: a press that was out when it dropped is no longer waited on. Agentd's state of the draft decides
    // (it is asked to send only from open, so a press that did go is refused, and one that did not may be made again).
    onConnectedChanged: if (connected) { seen = true; pressOut = "" }

    property string _result: ""
    property bool _resultOk: true
    property string _error: ""
    property bool _helloSent: false
    property bool _cutOff: false     // the closing line is of a turn the limit stopped halfway
    property bool _restOwed: false   // the resting line is due as soon as the line is free (a turn, or a line with Undo, holds it)
    property bool _foundOwed: false  // the same for the line of what was found
    property var _gone: []           // asks that left the queue (dropped, or started): a found for one is late news
    property string _backLine: ""    // "Claude is back. Running your 3 waiting asks.", while it is on screen
    property var _drawerTurn: null

    function _now() { return Date.now() }

    function _firstLines(text, n) {
        const lines = String(text || "").trim().split("\n").map(s => s.trim()).filter(s => s.length > 0)
        return lines.slice(0, n).join("\n")
    }

    // -- the tasks that run --

    function _task(t) { return tasks.find(x => x.turn === t) || null }

    function _record(t, prompt, startedAt, line) {
        return { turn: t, prompt: prompt, startedAt: startedAt, line: line, source: "step", risk: "", command: "",
                 because: "", why: "", after: "", result: "", ok: true, error: "" }
    }

    function _keep(t, changes) { tasks = tasks.map(x => x.turn === t ? Object.assign({}, x, changes) : x) }

    function _rank(t) { return t.risk === "irreversible" ? 2 : t.risk === "system" ? 1 : 0 }

    // The task the line is of: one at a red step, else one at an amber step, else the newest.
    function _pick() {
        let best = null
        for (const t of tasks)
            if (!best || _rank(t) > _rank(best) || (_rank(t) === _rank(best) && t.startedAt >= best.startedAt)) best = t
        return best
    }

    function _show(t) {
        if (!t) return
        if (turn !== t.turn) {
            // What a Stop just after this is for is the last one that could be seen: one that only passed over the line
            // (a task ends and the next starts at once) is not it.
            if (_shownWas === null || _now() - _shownAt >= glance) _shownWas = turn
            _shownAt = _now(); turn = t.turn
        }
        line = t.line; source = t.source; risk = t.risk; command = t.command; because = t.because; why = t.why
        after = t.after
        startedAt = t.startedAt; _result = t.result; _resultOk = t.ok; _error = t.error
    }

    // What a Stop is for: the task on the line, unless it has only just come there under the finger.
    function _aimed() {
        return _shownWas !== null && _now() - _shownAt < slip && _task(_shownWas) !== null ? _shownWas : turn
    }

    // What a turn_end says on the line, and how it is drawn.
    function _closing(ev, result, ok, error) {
        if (ev.stopped) return { line: ev.line || "Stopped.", source: "step" }
        if (ev.requeued) return { line: ev.line || setupLine, source: "step" }
        if (ev.closing) return { line: String(ev.closing), source: "agent" }
        if ((error && !ok) || (error && !result)) return { line: _firstLines(error, 2), source: "error" }
        if (result) return { line: result.trim(), source: "agent" }
        if (ev.summary) return { line: ev.summary, source: "step" }
        return { line: "Done.", source: "step" }
    }

    // A task that ends while others run: its words wait as a chip and show over the line for a while, and the line
    // goes on with what runs.
    function _besideEnded(ev, t) {
        const said = t ? _closing(ev, t.result, t.ok, t.error) : _closing(ev, "", true, "")
        const prompt = t ? t.prompt : ""
        learned = learned.concat(_facts(ev.learned)); forgot = forgot.concat(_facts(ev.forgot, 500))
        held = held.concat(_facts(ev.held)); kept = kept.concat(_keptRows(ev.kept)).slice(0, 2)
        if (!ev.requeued)
            done = done.filter(d => d.turn !== ev.turn)
                       .concat([{ turn: ev.turn, prompt: prompt, words: said.line, source: said.source,
                                  // (More to the answer than the line holds, and the panel has all of it.)
                                  onPanel: ev.more === true && ev.on_panel === true && !ev.stopped,
                                  next: _nextRows(ev.asks) }]).slice(-3)
        if (ev.turn === turn) _show(_pick())
        else { const next = _pick(); if (next && next.turn !== turn) _show(next) }
        if (risk !== "irreversible") {      // nothing covers the command of a step that cannot be undone
            flash = said.line; flashAt = _now(); flashFor = ev.requeued ? 3500 : 6000
            // (Only an answer is something to read: "Stopped." is not, and a second Esc stops the next one.)
            _doneFlash = ev.requeued || ev.stopped ? "" : flash; _doneFlashTurn = ev.turn
        }
    }

    // The words of a task that ended while others ran, on the line again. An answer with more to it than the line
    // holds opens on the reading panel, as Read does.
    function readDone(t) {
        const d = done.find(x => x.turn === t)
        if (!d) return
        const panel = d.onPanel && readerHere && !fullscreen
        // Nothing covers the command of a step that cannot be undone. The words go over the line, which keeps its
        // Undo, and for that while the next ask is about their task, also when the panel shows the rest of them.
        if (risk !== "irreversible") {
            if (panel || mode === "working" || (mode === "closing" && sticky)) {
                flash = d.words; flashAt = _now(); flashFor = 12000; _doneFlash = flash; _doneFlashTurn = t
                // Its buttons come with its words, unless the line under them has its own.
                if (d.next.length > 0 && (nextSteps.length === 0 || mode === "working")) _setNext(d.next, t, d.words)
            } else {
                mode = "local"; line = d.words; source = d.source; sticky = d.next.length > 0; undoMsg = null; risk = ""
                command = ""; lineAt = _now(); fadeAfter = 30000
                _setNext(d.next, t, d.words)
            }
        }
        if (panel && !_offline()) readWanted(t, false)
    }

    function dismissDone(t) { done = done.filter(x => x.turn !== t) }

    function stopTask(t) {
        if (_offline()) return
        outgoing({ type: "stop", turn: t })
        _keep(t, { line: "Stopping", risk: "", command: "" })
    }

    // The press on a chip that waits for a task: start it now, beside that one.
    function runNow(t) {
        if (_offline()) return
        outgoing({ type: "run_now", turn: t })
    }

    // Esc: a finished task's words are put away first, so that no Esc meant for them stops what runs.
    function onEsc() {
        if (flash !== "" && flash === _doneFlash && mode === "working") { flash = ""; return }
        stop()
    }

    function _setQueue(q) {
        queue = q
        if (_goingOn === "asked" && q.some(x => _isContinue(x.prompt))) _goingOn = ""   // (the queue says it from here)
    }

    function _facts(list, most) {
        return (list && typeof list === "object" ? Array.from(list) : []).filter(f => f && typeof f === "object"
                && typeof f.id === "string" && typeof f.text === "string").slice(0, most || 20)
    }

    function _nextRows(list) {
        return (list && typeof list === "object" ? Array.from(list) : []).filter(a => a && typeof a === "object"
                && typeof a.id === "string" && typeof a.label === "string" && a.label !== "").slice(0, 3)
    }

    function _setNext(list, of, words) {
        nextSteps = list; nextTurn = of; nextLine = words; nextAt = _now()
    }

    function _keptRows(list) {
        return (list && typeof list === "object" ? Array.from(list) : []).filter(k => k && typeof k === "object"
                && typeof k.name === "string" && typeof k.title === "string")
    }

    // agentd's answer to a Keep, Forget or Put back: the chip says what became of its fact.
    function _memoryAnswer(ev) {
        const done = ev.op === "forget" ? "Forgotten" : ev.op === "keep" ? "Kept" : ev.op === "put_back" ? "Put back" : ""
        if (!ev.ok || !done || typeof ev.id !== "string") return
        const mark = list => list.map(f => f.id === ev.id ? Object.assign({}, f, { done: done }) : f)
        learned = mark(learned); forgot = mark(forgot); held = mark(held)
        // The last of what waited for a press is answered: the line has nothing left to wait for.
        // (Only the closing line: a later receipt's own Undo stays where it is.)
        if (mode === "closing" && sticky && held.length > 0 && held.every(f => f.done) && !(changed && (!stopped || together))
                && offers.length === 0 && nextSteps.length === 0) {
            sticky = false
            if (!lineRead) lineAt = _now()   // (a line that had its time does not come back over a meeting's Join)
        }
    }

    // Forget, Keep or Put back on a chip: the person's press, with the fact's id and never its words.
    function memoryPress(op, id) {
        if (_offline()) return
        outgoing({ type: "memory", op: op, id: id })
    }

    // See on a chip of several: the card with everything remembered and what waits.
    function seeMemory() {
        if (_offline()) return
        _noteAsk("memory", -1)
        _dropHoldingUntil = 0
        outgoing({ type: "holding", card: "memory" })
    }

    // A picture from agentd: a whole card, a half-drawn one ("partial") or {id, gone} taking one back.
    // `refresh`: agentd drew the open card's rows again, for whoever still has it. One put away stays away.
    // `worded`: it answers a word ("how am i connected"), so the person wants it now.
    function _takeCard(c, refresh, worded) {
        if (!c || typeof c !== "object") return
        if (refresh === true && (!card || card.id !== c.id)) {
            if (_waiting && _waiting.id === c.id) _waiting = c
            return
        }
        if (c.gone) {
            if (_waiting && _waiting.id === c.id) _waiting = null
            if (card && card.id === c.id) card = null
            return
        }
        if (cardKinds.indexOf(c.type) < 0) return
        if (c.type !== "diagram" && (typeof c.id !== "string" || c.id === "")) return   // (a face keys its box on it)
        if (c.id === "holding" && refresh !== true) {
            _holdingComing = false
            if (_dropHoldingUntil !== 0 && _now() <= _dropHoldingUntil) {   // the click that asked was taken back
                _dropHoldingUntil = 0
                outgoing({ type: "card_action", card: "holding", action: "dismiss" })
                return
            }
        }
        // A list that a turn reads out waits too when it comes into the middle of a sentence: the rest of it, and its
        // Enter, would go to the window behind. One the person asked for finds the keyboard elsewhere, or is the one
        // behind the clock, which a click opens from the middle of a sentence too. A picture that was asked for by a
        // word finds it elsewhere as well: the line says that it is showing, and it takes the place where agentd keeps
        // what was written.
        if (menuOnCard && card && c.id !== card.id) { _waiting = c; return }     // (the menu's field is on this one)
        const waits = c.type === "diagram" ? (writing || (_waiting !== null && !_cardFree))
                                             && !(worded === true && !cardHasKeys && _isKept())
                    : c.type === "list" && writing && composeText && cardHasKeys && !_asked(c.id)
        if (waits) { _waiting = c; return }
        // Another card: what the last press said, and a press still out, were about that one.
        if (!card || card.id !== c.id) { pressLine = ""; pressLineFor = ""; _waiting = null }
        card = c
        if (refresh !== true) cardAt = _now()
        cardEpoch += 1
        // A receipt comes just after the closing line: read the two together, so both start their time now.
        if (c.receipt && mode === "closing") { lineAt = cardAt; fadeAfter = Math.max(fadeAfter, 15000) }
        // The card that comes of the person's Reply takes the keyboard; one that arrives on its own waits for a click.
        // The card of a row may be of a later message: a long thread is read from its end. It is known by the place
        // then, the id up to its last "/".
        const r = _replyOf(c)
        if (r !== null && (c.id === _askedCard
                           || (r.by !== "agent" && c.id.startsWith(_askedCard.replace(/\/[^/]*$/, "/"))))) _giveKeys()
    }

    // A Reply, or a row, was pressed. `cardId` is the card it opens, when that is known.
    function _noteAsk(cardId, notice) { _askedAt = _now(); _askedCard = cardId; _askedNotice = notice }

    // Is this the card a press named, just now?
    function _asked(id) { return _askedAt !== 0 && _askedCard === id && _now() - _askedAt <= askGrace }

    // The card on screen is the one that was asked for: its box takes the keyboard, once.
    function _giveKeys() {
        if (_askedAt === 0 || _now() - _askedAt > askGrace) return
        _askedAt = 0
        cardKeys()
    }

    function _showWaiting() {
        const c = _waiting
        if (c === null || !_cardFree) return
        _waiting = null
        if (!c.receipt || mode === "closing") _takeCard(c)     // (a receipt belongs to a closing line)
    }

    // Where a card's draft stands: a message card's `reply`, a task card's `proposal`; null for any other card.
    function _replyOf(c) {
        const r = c && c.type === "message" ? c.reply : c && c.type === "task" ? c.proposal : null
        return r && typeof r === "object" ? r : null
    }

    // Nothing is lost when the open card makes room: agentd has its words as a draft (it never hears those for a
    // notification's page, nor the first ones of a draft that is still to come), and no press on it is out, whose
    // answer only this card says.
    function _isKept() {
        const r = _replyOf(card)
        return r !== null && r.kind !== "copy" && !!r.proposal && r.state !== "sending" && pressOut !== r.proposal
    }

    // A card with a box that the person is in is kept through what would put a picture away.
    function _keepsCard() { return composing || menuOnCard }

    // Esc or the card's ×. A message or task card tells agentd it was put away, and an empty box goes with it; one with
    // words in it stays as a draft that agentd keeps.
    function dismissCard() {
        const c = card
        if (c && (c.type === "message" || c.type === "task" || c.type === "list")) {
            const r = _replyOf(c)
            if (connected) {
                outgoing({ type: "card_action", card: c.id, action: "dismiss" })
                if (r && r.proposal && r.kind !== "copy" && r.state === "open" && !(composeId === c.id && composeText))
                    outgoing({ type: "proposal", op: "discard", id: r.proposal })
            }
        }
        card = null
    }

    // -- the draft in a card's box --

    // A face tells the pill whether the person is in its box (has the keyboard, or has words in it), and whether those
    // words are the person's (`own`).
    function compose(id, focused, hasText, own) {
        composeId = id; composeFocus = focused; composeText = hasText; composeOwn = own
    }

    // A word typed in a box: the bar's idle wait starts again, and what the last press said is old news.
    function noteTyped() {
        pressLine = ""; pressLineFor = ""
        typing()
    }

    // A click in a card's box: the bar takes the keyboard for it (a bar that is not summoned gets no keys).
    function wantKeys() { cardKeys() }

    // Reply on a card that has no draft yet: agentd opens one and sends the card again with its box.
    function openReply(kind, target) {
        if (_offline()) return
        _noteAsk(cardId, -1)
        outgoing({ type: "proposal", op: "open", kind: kind, target: target })
    }

    // The box changed, and the box drew it: agentd keeps the draft, and says when what it holds is what was drawn.
    // Nothing is said while the socket is down (the face says it again when it is back).
    function proposalEdit(id, content) {
        if (pressLineFor === id) { pressLine = ""; pressLineFor = "" }
        if (connected) outgoing({ type: "proposal", op: "edit", id: id, content: content })
    }
    function proposalShown(id, content) {
        if (connected) outgoing({ type: "proposal", op: "shown", id: id, content: content })
    }

    // The press on a card's Send, Create or Comment. One per proposal until agentd answers (a double click, or a
    // click while the first is out, sends nothing). `fingerprint` is the one agentd last sent for the content on screen.
    function press(kind, id, fingerprint, again) {
        if (pressOut === id) return false
        if (_offline()) return false
        pressOut = id
        pressLine = ""; pressLineFor = ""
        const m = { type: "press", kind: kind, id: id, fingerprint: fingerprint }
        if (again === true) m.again = true
        outgoing(m)
        return true
    }

    // A button on a card or one of its rows: agentd does it (open, connect, disconnect). Opening a card from a row
    // may be a Reply, so it counts as one. False when agentd is not there to hear it.
    function cardAction(cardId, action, row, text) {
        if (_offline()) return false
        // (a card's own "Open in Slack" leaves for another window, and a card that comes after it was not asked for)
        if (action === "open" && row !== undefined && row !== null && row !== "") {
            const r = Array.from((card && card.rows) || []).find(r => r.id === row)
            _noteAsk(String(r && r.opens ? r.opens.value : row), -1)
            clickedAt = _askedAt      // the window that opens is what the click asked for: the card stays beside it
        }
        // The browser is a window over the whole screen: the keyboard goes back before it comes, and the card (with the
        // AI card the same click opened) is not left lying on the page.
        const browser = cardId === "holding" && action === "open" && row === "browser"
        if (browser) handOff()
        const m = { type: "card_action", card: cardId, action: action }
        if (row !== undefined && row !== null && row !== "") m.row = row
        if (typeof text === "string") m.text = text
        outgoing(m)
        if (browser) { closeAi(); dismissCard() }
        return true
    }

    // "Copy and open": agentd puts the words on the clipboard (wl-copy) and brings forward the page they are for.
    function copyOpen(cardId, text) { return cardAction(cardId, "copy_open", "", String(text)) }

    // agentd's word on a proposal: the open card takes its state, whether it is lit, its fingerprint, receipt, warnings
    // and note, and its content (the face decides whether that goes in the box: never over what is being typed).
    function _takeProposal(p) {
        if (!p || typeof p !== "object" || typeof p.id !== "string" || !card) return
        const key = card.type === "task" ? "proposal" : card.type === "message" ? "reply" : ""
        const r = key === "" ? null : card[key]
        if (!r || r.proposal !== p.id) return
        // Agentd has said what became of a press once the draft is no longer open: an update that says it still is
        // (the box's own echo) is not an answer, and the button stays dim until one comes.
        if (pressOut === p.id && typeof p.state === "string" && p.state !== "open") pressOut = ""
        if (p.state === "discarded") { card = null; return }
        const next = Object.assign({}, r)
        if (typeof p.state === "string") next.state = p.state
        next.ready = p.ready === true    // only agentd's word lights a button
        if (typeof p.fingerprint === "string") next.fingerprint = p.fingerprint
        if (p.receipt === null || (p.receipt && typeof p.receipt === "object")) next.receipt = p.receipt
        if (Array.isArray(p.warnings))
            next.warnings = p.warnings.filter(w => w && typeof w.text === "string")
                .map(w => ({ kind: String(w.kind || ""), text: _plain(w.text, 240) }))
        if (typeof p.note === "string") next.note = _plain(p.note, 240)
        if (p.content !== undefined && p.content !== null) next.content = p.content
        // What the box held when agentd took characters out of it that draw as nothing (a paste from a page often has
        // some): the face gives the box the cleaned words back while the box still holds exactly this.
        if (p.cleaned_from !== undefined && p.cleaned_from !== null) next.cleaned_from = p.cleaned_from
        else delete next.cleaned_from
        const c = Object.assign({}, card)
        c[key] = next
        card = c
    }

    // What became of a press, said to the one who pressed.
    function _pressResult(ev) {
        const id = String(ev.id === undefined || ev.id === null ? "" : ev.id)
        if (pressOut === id) pressOut = ""
        const key = card && card.type === "task" ? "proposal" : card && card.type === "message" ? "reply" : ""
        if (key === "" || !card[key] || card[key].proposal !== id) return
        const next = Object.assign({}, card[key])
        if (ev.ok === true) {
            next.state = "sent"
            next.ready = false
            next.receipt = ev.receipt && typeof ev.receipt === "object" ? ev.receipt : { line: _plain(ev.line, 240) || "Sent." }
            pressLine = ""; pressLineFor = ""
        } else {
            if (ev.code === "unknown_outcome") { next.state = "unknown"; next.ready = false }
            pressLine = ev.code === "unknown_outcome" ? "" : (_plain(ev.line, 240) || "That did not go. Nothing was sent.")
            pressLineFor = pressLine === "" ? "" : id
        }
        const c = Object.assign({}, card)
        c[key] = next
        card = c
    }

    // A window opened on the stage, however: Super+Enter, an app, a panel, the Brain. A picture left
    // over the middle of the screen would sit on top of it (and at the pill's width, which a window
    // narrows to 360, it can no longer be read), so it goes. Not one only just drawn - the window is
    // probably what the same ask opened - and not one you just clicked in, whose window is what the
    // click opened. A picture still being drawn goes on.
    property double clickedAt: 0     // when you last clicked a box in the picture
    readonly property int windowGrace: 2500
    readonly property int clickGrace: 5000
    function windowOpened() {
        if (!card || card.partial || _keepsCard()) return
        const t = _now()
        if (t - cardAt < windowGrace || t - clickedAt < clickGrace) return
        _waiting = null
        dismissCard()
    }

    // A click on a box that names a thing: a file, a service, a package, a page or a turn.
    function openThing(target) {
        if (!target || typeof target !== "object" || !target.kind) return
        if (_offline()) return
        clickedAt = _now()
        if (target.kind === "turn") {
            handOff()
            outgoing({ type: "details", turn: Number(target.value) })
        } else {
            outgoing({ type: "open", kind: target.kind, value: String(target.value) })
        }
    }

    // The pill is asked for: agentd relays `bombadil pill` and the apps' words, and the bar's own
    // global shortcuts (PillKeys.qml, from Hyprland's Super tap and Alt+Space) call it directly.
    function summon(text, tip) {
        summoned(text, tip === true)
        // The pill comes up: say why the AI does not answer, unless a line is being read.
        if (resting && setupLine) {
            if (foundShown) return   // the line of what was found is being read: it stays
            if (!toPress && (mode === "idle" || mode === "resting")) _showRest()
            else if (mode !== "resting") _restOwed = true
        }
    }

    function handle(ev) {
        if (!ev || typeof ev !== "object") return
        const before = _heard
        _heard = String(ev.type)
        if (ev.type === "status") {
            connected = true
            busy = !!ev.busy
            provider = ev.provider || ""
            _setQueue(ev.queue || [])
            if (ev.busy && mode !== "working" && ev.turn !== undefined && ev.turn !== null) {
                // The bar (re)connected in the middle of a turn.
                mode = "working"; turn = ev.turn; line = "Working"; source = "step"
                risk = ""; command = ""; because = ""; why = ""; after = ""; startedAt = _now()
                kept = []; learned = []; forgot = []; held = []   // what an older ask left is not this one's
                const running = (ev.tasks || []).filter(t => t && t.state !== "waiting")
                tasks = running.map(t => _record(t.turn, t.prompt || "", t.started ? t.started * 1000 : _now(),
                                                 t.line || "Working"))
                if (_task(turn)) _show(_task(turn))
            } else if (!ev.busy) {
                tasks = []
            }
            // agentd cannot tell this bar from `bombadil ask`: say who we are, once per connection.
            // Not in the socket's connected handler: the shell's write() drops it there.
            if (!_helloSent) { _helloSent = true; outgoing({ type: "bar", idle: idle }) }
            return
        }
        if (ev.type === "entries") { entries = ev.entries || []; return }
        if (ev.type === "setup") { _setup(ev); return }
        if (ev.type === "notice") { _notice(ev); return }
        if (ev.type === "notice_end") {
            // Reply on a notice may go back to a draft the agent wrote. Nothing comes between the card of a Reply and
            // the end of its notice, so that card is told from one that arrived on its own.
            if (before === "card" && Number(ev.id) === _askedNotice && _replyOf(card) !== null) _giveKeys()
            _noticeEnd(ev.id)
            return
        }
        if (ev.type === "wheel") { _takeWheel(ev); return }
        if (ev.type === "ai") { aiRows = ev.rows && typeof ev.rows === "object" ? Array.from(ev.rows) : []; return }
        if (ev.type === "model") { _takeModel(ev); return }
        if (ev.type === "memory") { _memoryAnswer(ev); return }
        if (ev.type === "found") { _takeFound(ev); return }
        // A card for the bar (as the event below, from agentd itself), a draft that changed, an answer to a press.
        if (ev.type === "card") { _takeCard(ev.card, ev.refresh === true); return }
        if (ev.type === "proposal") { _takeProposal(ev.proposal); return }
        if (ev.type === "press_result") { _pressResult(ev); return }
        if (ev.type === "summon") { summon(typeof ev.text === "string" ? ev.text : "", ev.tip === true); return }
        if (ev.type === "welcome") { _welcome(ev); return }
        if (ev.type === "persona_ask") { _ask(ev); return }
        if (ev.type === "persona") { personaAsk = null; return }
        if (ev.type === "recovery_key") { _keyCard(ev); return }
        if (ev.type === "local") {
            // agentd answered our prompt without the model: no turn is coming.
            if (_goingOn === "asked") _goingOn = ""
            if (optimistic) { optimistic = false; mode = "local"; line = "…"; source = "step"; sticky = false; undoMsg = null; lineAt = _now() }
            return
        }
        if (ev.type === "queued") {
            // agentd accepted our prompt as this turn: follow it, even if it ends before it starts.
            if (optimistic && turn === null) turn = ev.turn
            return
        }
        if (ev.type !== "event") return
        switch (ev.kind) {
        case "queued":
            _gone = _gone.filter(t => t !== ev.turn)   // (a turn the limit cut off goes back to the front under its id)
            if (!queue.some(q => q.turn === ev.turn))
                _setQueue(queue.concat([{ turn: ev.turn, prompt: ev.prompt || "", wait: ev.wait || _waitFor(ev.prompt) }]))
            break
        case "unqueued":
            // Also an app's newer ask taking its older one's place ("replaced"): the chip goes, with no line.
            _setQueue(queue.filter(q => q.turn !== ev.turn))
            _dropFound(ev.turn)
            break
        case "card":
            _takeCard(ev.card, false, _drawing && ev.turn === null)
            break
        case "turn_start": {
            const beside = tasks.some(t => t.turn !== ev.turn)    // it starts while another runs
            if (!beside) {
                _waiting = null
                done = []
                _dropDone()                                            // ... and its words, if they are still up
                if (!_keepsCard()) card = null   // (a box the person is writing in stays: they are in the middle of it)
            }
            // "Claude is back. Running your 3 waiting asks." goes on being said over the turn it starts.
            if (_backLine !== "" && mode === "local" && line === _backLine) { flash = line; flashAt = lineAt; flashFor = fadeAfter }
            if (_isContinue(ev.prompt) && !ev.asked_by) _goingOn = "runs"   // (before it leaves the queue)
            _setQueue(queue.filter(q => q.turn !== ev.turn))
            _dropFound(ev.turn)
            const since = !optimistic || mode !== "working" ? _now() : startedAt
            optimistic = false
            mode = "working"; busy = true
            changed = false; irreversible = false; stopped = false; together = false; sticky = false; undoMsg = null
            undoPoint = 0
            offers = []; nextSteps = []; more = false; opened = false; onPanel = false
            if (!beside) { kept = []; learned = []; forgot = []; held = [] }
            tasks = (beside ? tasks.filter(t => t.turn !== ev.turn) : [])
                    .concat([_record(ev.turn, ev.prompt || "", since, "On it")])
            _show(_pick())
            if (!beside) _shownWas = null      // (what was on the line before is long over)
            break
        }
        case "status": {
            if (mode !== "working") break
            const of = ev.turn === undefined ? turn : ev.turn
            const one = _task(of)
            const now = { line: ev.text || (one ? one.line : line), source: ev.source || "step", risk: ev.risk || "",
                          command: ev.command || "", because: ev.because || "",
                          after: (ev.after && ev.after.text) || "" }
            // A step gives its own reason or none. The agent's words between steps leave the last one, so that it
            // does not vanish while it is being read.
            now.why = now.because !== "" || now.source !== "agent" ? now.because : (one ? one.why : why)
            if (one) { _keep(of, now); _show(_pick()) }
            else if (of === turn) {
                line = now.line; source = now.source; risk = now.risk; command = now.command; because = now.because
                why = now.why; after = now.after
            }
            if (risk === "irreversible") _dropDone()
            break
        }
        case "error":
            if (ev.turn === null || ev.turn === undefined) {
                if (_goingOn === "asked") _goingOn = ""   // (it may have been our "continue" that was refused)
                if (mode === "working" && !optimistic) { flash = _firstLines(ev.text, 1); flashAt = _now(); flashFor = 3500 }
                else { optimistic = false; mode = "local"; line = _firstLines(ev.text, 2); source = "error"; sticky = false; undoMsg = null; lineAt = _now() }
            } else {
                _keep(ev.turn, { error: ev.text || "" })
                if (ev.turn === turn) _error = ev.text || ""
            }
            break
        case "result":
            _keep(ev.turn, { result: ev.text || "", ok: ev.ok !== false })
            if (ev.turn !== turn) break
            _result = ev.text || ""
            _resultOk = ev.ok !== false
            break
        case "turn_end": {
            const ended = _task(ev.turn)
            if (!ended && ev.turn !== turn) break
            tasks = tasks.filter(t => t.turn !== ev.turn)
            if (tasks.length > 0) { _besideEnded(ev, ended); break }
            if (ev.turn !== turn && ended) _show(ended)
            optimistic = false
            busy = false
            together = !!ev.together
            stopped = !!ev.stopped
            changed = !!ev.changed
            undoPoint = ev.point || 0
            irreversible = !!ev.irreversible
            risk = ""; command = ""; because = ""; why = ""; after = ""
            _cutOff = !stopped && !!ev.requeued
            if (_backLine !== "" && flash === _backLine) flash = ""   // the turn's own line is next
            // A note's receipt gives way too: the buttons under the turn's line are the turn's. So do the words of a
            // task that ended earlier, which have their "done" chip.
            if (flashUndo !== null) flash = ""
            else _dropDone()
            // (A turn the limit stopped halfway has no error and no "Done.": it waits as a chip and carries on at
            // the reset.)
            const said = _closing(ev, _result, _resultOk, _error)
            line = said.line; source = said.source
            // A queued prompt starts at once; still say what was stopped for a moment.
            if (stopped) { flash = line; flashAt = _now(); flashFor = 3500 }
            // A turn that changed something keeps its line, with Undo, until the next prompt. So do buttons.
            offers = (ev.offers && typeof ev.offers === "object" ? Array.from(ev.offers) : []).filter(o => o && typeof o === "object"
                        && typeof o.id === "string" && typeof o.label === "string").slice(0, 2)
            offerTurn = ev.turn
            _setNext(_nextRows(ev.asks), ev.turn, said.line)
            learned = learned.concat(_facts(ev.learned)); forgot = forgot.concat(_facts(ev.forgot, 500))
            held = held.concat(_facts(ev.held))
            // (what waits for Keep needs a press, as the update's buttons do)
            sticky = (changed && (!stopped || together)) || offers.length > 0 || nextSteps.length > 0 || held.length > 0
            more = ev.more === true && !stopped
            onPanel = ev.on_panel === true
            opened = false
            kept = kept.concat(_keptRows(ev.kept)).slice(0, 2)
            keptAt = _now()
            mode = "closing"; lineAt = _now(); fadeAfter = 12000
            if (_goingOn === "runs") _goingOn = ""   // (whose the browser still is, they may say it again)
            break
        }
        case "local":
            // A picture that could not be drawn puts the last one away: the error under a picture of
            // something else reads as if it were about that picture. So does the question a word ends in.
            const asks = ev.phase === "done" && notices.some(n => n.id === ev.asks)
            if (ev.action === "picture") _drawing = ev.phase === "start"
            if ((ev.action === "picture" || asks) && ev.phase === "done" && ev.ok === false) {
                _waiting = null
                if (!_keepsCard()) card = null
            }
            // A window the launcher just opened (the Brain, an app, a panel) takes the stage: a picture
            // left over the middle of the screen would sit on top of it.
            if (ev.phase === "done" && ev.ok === true && ev.verb === "open" && !_keepsCard()
                    && (ev.action === "brain" || ev.action === "app" || ev.action === "panel"
                        || ev.action === "note")) card = null
            // The recovery key was asked for by words: the card above the line steps aside, or on a short screen
            // the key card would wait under it (CardRoom.qml) while the line says it is there. A box the person is in,
            // or wrote in, stays.
            if (ev.phase === "done" && ev.ok === true && (ev.action === "showkey" || ev.action === "newkey")
                    && recoveryKey !== null && !writing) card = null
            if (mode === "working" && !optimistic) {
                // "why" answered from the reason the agent gave: long enough to read it. A question the word ends in
                // shows over the turn's line already (_notice), and these words do not take its place.
                if (!asks) {
                    flash = ev.text || ""; flashAt = _now()
                    // A reason, and a word about what undo or a waiting ask will do, stay long enough to read.
                    flashFor = ev.action === "why" || (ev.ok === false && (ev.action === "undo" || ev.action === "then"))
                               ? 8000 : 3500
                    // A receipt that can take itself back keeps its button over the turn's line, for longer.
                    _flashUndoFor = flash
                    flashUndo = ev.undo_msg && typeof ev.undo_msg === "object" ? ev.undo_msg : null
                    // (what an undo would take is a sentence or two to read before pressing)
                    if (flashUndo !== null) flashFor = ev.action === "undo" ? 15000 : 8000
                }
            } else {
                optimistic = false
                mode = "local"; line = ev.text || ""; source = ev.ok === false ? "error" : "step"
                risk = ""; command = ""; sticky = false; lineAt = _now()
                // A receipt that knows how to take itself back (a word the loop made) stays, with
                // Undo, like a turn that changed something, and its Undo sends that message.
                undoMsg = ev.undo_msg && typeof ev.undo_msg === "object" ? ev.undo_msg : null
                sticky = undoMsg !== null
                var undoes = (ev.action === "undo" || ev.action === "redo") && ev.phase === "done"
                redoLine = undoes && ev.redo === true ? line : ""
                accountLine = undoes ? line : ""
                // Undo says what it covered, and a picture brings its own words: give people time to read them.
                // "Looking for updates" stands until its answer comes; agentd gives the look 180 s. (StatusLine lets
                // it go after 15 s when a notice or the "Sign in" button waits behind it.)
                fadeAfter = ev.action === "updates" && ev.phase === "start" ? 185000
                          : undoes ? 15000
                          : ev.action === "picture" && ev.phase === "done" ? 8000 : 5000
                // The answer to "pause claude" is the resting line itself. It stays the resting line, with its
                // button, whichever of the two (this answer, agentd's setup) comes first.
                if (resting && ev.phase === "done" && setupLine !== "" && line === setupLine) {
                    mode = "resting"; fadeAfter = 12000
                }
                // The answer is a question with something to press ("Which calendar shall I connect?"), which waits in
                // a notice: it has the line now, and not once these words had their time.
                if (asks) _putLineAway()
            }
            break
        }
    }

    // agentd's greeting. It yields to everything else: a line already on screen (a warning notice stays
    // on the line in every mode but "working", so the greeting would never be drawn: news waits behind
    // the greeting instead), a running turn, the card, a full-screen window. Dropped, never queued, and
    // agentd hears only about one shown.
    function _welcome(ev) {
        const text = String(ev.text || "").trim()
        if (!text || mode !== "idle" || busy || optimistic || flash !== "" || personaAsk !== null || fullscreen
                || (notice !== null && notice.tone === "error"))
            return
        mode = "welcome"; line = text; source = "step"; risk = ""; command = ""; sticky = false
        welcomeId = ev.id === undefined || ev.id === null ? 0 : ev.id
        // Set here, not inherited: the fade clock of a local line that follows is its own.
        lineAt = _now(); touchedAt = 0; fadeAfter = ev.first ? 15000 : 8000
        outgoing({ type: "welcomed", id: welcomeId })
        welcomeShown()
    }

    // The first key or pointer movement after the welcome appeared starts its fade.
    function touched() {
        if (mode === "welcome" && touchedAt === 0) touchedAt = _now()
    }

    // Hover holds it; else it is done fadeAfter after the first touch, or welcomeMax after it appeared.
    function welcomeDone(now) {
        return mode === "welcome" && hovers === 0
            && ((touchedAt > 0 && now - touchedAt > fadeAfter) || now - lineAt > welcomeMax)
    }

    // Typing, Enter or Esc in the pill ends a welcome, and only a welcome.
    function dismissWelcome() {
        if (mode === "welcome") { mode = "idle"; line = ""; touchedAt = 0 }
    }

    function _ask(ev) {
        // A greeting over the card would be noise: the card has its own line.
        dismissWelcome()
        personaAsk = {
            line: String(ev.line || ""),
            name: String(ev.name || ""),
            voice: String(ev.voice || ""),
            current: !!ev.current,
            voices: ev.voices && typeof ev.voices.length === "number" ? Array.from(ev.voices) : []
        }
        asked()
    }

    function personaAnswer(name, voice) {
        if (personaAsk === null) return
        outgoing({ type: "persona", name: String(name || "").trim(), voice: String(voice || "") })
        personaAsk = null
    }

    function personaSkip() {
        if (personaAsk === null) return
        outgoing({ type: "persona_skip" })
        personaAsk = null
    }

    function _keyCard(ev) {
        if (!ev.key) { recoveryKey = null; return }
        recoveryKey = {
            card: ev.card,   // which card this is, so a press names it
            key: String(ev.key),
            qr: ev.qr && typeof ev.qr.length === "number" ? Array.from(ev.qr, String) : [],
            again: !!ev.again,
            problem: String(ev.problem || "")
        }
    }

    // The card's two buttons. agentd answers by taking the card away (or saying why it could not).
    function recoverySaved() {
        if (recoveryKey !== null && connected) outgoing({ type: "recovery_saved", card: recoveryKey.card })
    }

    function recoveryLater() {
        if (recoveryKey !== null && connected) outgoing({ type: "recovery_later", card: recoveryKey.card })
    }

    // The bar's IdleMonitor: the user went away or came back.
    function presence(isIdle) {
        idle = !!isIdle
        outgoing({ type: "presence", idle: idle })
    }

    function _showSetup() {
        mode = "setup"; line = setupLine; source = setupTone === "error" ? "error" : "step"
        risk = ""; command = ""; sticky = false; flash = ""
    }

    // The AI rests: its line, for 12 s. The empty field says it after that.
    function _showRest() {
        mode = "resting"; line = setupLine; source = "step"
        risk = ""; command = ""; sticky = false; flash = ""
        lineAt = _now(); fadeAfter = 12000
        _restOwed = false
    }

    // What is on the line is not wiped by those two: a line with Undo, or one with something to press, which can have
    // it from a line that stays for its picture.
    function _lineHeld() {
        return (mode === "closing" && (_cutOff || sticky))
            || (toPress && (mode === "idle" || (noticeShown && mode !== "setup")))
    }

    // The line of what was found, for 12 s, with its chips under it.
    function _showFound() {
        mode = "resting"; line = found.line; source = "step"
        risk = ""; command = ""; sticky = false; flash = ""
        lineAt = _now(); fadeAfter = 12000
        _restOwed = false; _foundOwed = false
    }

    // The matches of this ask go, and its line ("Kept for 15:00 ...") with them when that is the line on screen:
    // the ask is on its way out, so the line is no longer true.
    function _clearFound(t) {
        if (found === null || found.turn !== t) return
        if (foundShown) { mode = "idle"; line = "" }
        found = null
    }

    // The ask left the queue (dropped, or started). A found for it that comes late is ignored.
    function _dropFound(t) {
        if (_gone.indexOf(t) < 0) _gone = _gone.concat([t]).slice(-50)
        _clearFound(t)
    }

    // A waiting ask of the user's own, not an app's ("[from app notes] ...") nor a shell command.
    function _isUserAsk(prompt) {
        const p = String(prompt || "")
        return !p.startsWith("!") && !/^\[from app /.test(p)
    }

    // agentd looked on this computer for the ask it just kept. The "queued" event comes first; one that has
    // not come yet is no reason to wait.
    function _takeFound(ev) {
        if (!resting || ev.turn === undefined || ev.turn === null || typeof ev.line !== "string" || ev.line === "") return
        if (_gone.indexOf(ev.turn) >= 0) return     // dropped, or already running, while agentd looked
        // A newer ask waits too: these are the matches for a sentence you have moved on from.
        if (queue.some(q => q.turn > ev.turn && _isUserAsk(q.prompt))) return
        const matches = []
        for (const m of (ev.matches && typeof ev.matches === "object" ? Array.from(ev.matches) : [])) {
            if (matches.length >= 3) break
            if (!m || typeof m !== "object" || m.id === undefined || m.id === null || !m.label) continue
            matches.push({ id: String(m.id), kind: String(m.kind || ""), label: String(m.label), hint: String(m.hint || "") })
        }
        found = { turn: ev.turn, line: ev.line, matches: matches }   // replaces any older one
        // A turn has the line, and a line with Undo is not wiped (as for the resting line): it waits for the line to go.
        _foundOwed = mode === "working" || _lineHeld()
        if (!_foundOwed) _showFound()
    }

    function _setup(ev) {
        const was = setupState, wasLine = setupLine
        setupState = ev.state || ""
        setupLine = ev.line || ""
        setupTone = ev.tone || "step"
        setupActions = ev.actions || []
        rest = resting && ev.rest && typeof ev.rest === "object" ? ev.rest : null
        // The line is due the moment the state flips (or says something new), however busy the line is.
        const flipped = resting && setupLine !== "" && (was !== "resting" || setupLine !== wasLine)
        if (flipped) _restOwed = true
        // What was found is of this state: it goes when the AI is back, and when what it says of the wait changes.
        if (!resting || flipped) { found = null; _foundOwed = false }
        if (mode === "working" && !optimistic) return   // a turn has the line; the setup waits for it
        if (resting) {
            if (mode === "working") optimistic = false   // the ask "On it" was for waits instead
            if (!setupLine) return
            if (!flipped && foundShown) return   // the same words again (not news): the found line stays
            // A turn the limit stopped keeps its closing line (with Undo); so does one that changed something.
            if (mode === "working" || mode === "resting" || (flipped && !_lineHeld())) _showRest()
            return
        }
        _restOwed = false
        if (!ready && setupLine) {
            optimistic = false
            _showSetup()
        } else if (setupState === "ready" && setupLine && was !== "" && (was !== "ready" || setupLine !== wasLine)) {
            // "Signed in to Claude. Ask me for anything.": said once, then it fades. (Not said
            // again to a bar that has just started: it was not there for it.)
            optimistic = false
            mode = "local"; line = setupLine; source = "step"; risk = ""; command = ""; undoMsg = null
            sticky = false; lineAt = _now(); fadeAfter = 8000
            if (was === "resting") _backLine = line
        } else if (mode === "setup" || mode === "resting") {
            mode = "idle"; line = ""
        }
    }

    function setupAction(id) {
        if (_offline()) return
        // The sign-in page and the Wi-Fi list open a window that must take the keyboard (a summoned
        // pill holds it, and the password would go into the pill); Cancel opens nothing, nor do
        // Resume and Try again.
        if (id !== "cancel" && id !== "resume" && id !== "retry") handOff()
        outgoing({ type: "setup_action", id: id })
    }

    // -- notices --

    // Mail is other people's words: nothing in a line may start another line or turn the text around.
    // agentd strips this already; the bar does not lean on it.
    function _plain(s, limit) {
        const t = String(s === undefined || s === null ? "" : s)
            .replace(/[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u202a-\u202e\u2066-\u2069]+/g, " ")
            .replace(/\s+/g, " ").trim()
        return t.length > limit ? t.slice(0, limit - 1) + "…" : t
    }

    property int _seq: 0
    property var _acted: ({})        // ids the person pressed a chip of: agentd's end of them is not to be read

    // Errors first, then what the person asked to be told, then the newest; and once the newest error was read, a line
    // with something to press now (a meeting's) before them all. (`at` is agentd's clock, and a replaced notice carries
    // a new one; `seq` settles a tie by arrival.)
    function _ordered(list) {
        const newer = (a, b) => (b.at - a.at) || (b.seq - a.seq)
        const error = list.filter(n => n.tone === "error").sort(newer)[0]
        const rank = n => n.tone === "error" ? 2 : !n.keep ? 0 : n.tone === "ask" && error && error.read ? 3 : 1
        return list.slice().sort((a, b) => (rank(b) - rank(a)) || newer(a, b))
    }

    // StatusLine's tick, while a warning that has not been read has the line. The pointer or the keyboard on it gives
    // it more time, not for good: a pointer may only have been left there.
    function readNotice(now) {
        const id = noticeOnLine
        if (now - noticeAt > readFor * (hovers > 0 || noticeKeys ? 5 : 1))
            notices = _ordered(notices.map(n => n.id === id ? Object.assign({}, n, { read: true }) : n))
    }

    // An ended notice goes at once, unless it is the line being read.
    function _settled(list) { return list.filter((n, i) => !n.ended || (i === 0 && hovers > 0)) }

    function _notice(ev) {
        const id = Number(ev.id)
        const words = _plain(ev.line, 400)
        // Nothing to say once the control characters are gone (a mail made of them): not a line.
        if (!isFinite(id) || words === "") return
        delete _acted[id]   // changed by agentd, so what was pressed is not this
        const raw = ev.actions || [], actions = []
        for (let i = 0; i < raw.length && actions.length < 3; i++) {
            const a = raw[i]
            if (!a || typeof a.id !== "string" || a.id === "" || _plain(a.label, 40) === "") continue
            actions.push({ id: a.id, label: _plain(a.label, 40), style: a.style === "primary" ? "primary" : "quiet",
                           notice: id })   // a chip knows whose it is
        }
        const n = { id: id, source: _plain(ev.source, 40), line: words,
                    tone: ["step", "ask", "done", "error"].indexOf(ev.tone) >= 0 ? ev.tone : "step",
                    actions: actions, ttl: Number(ev.ttl) || 0, at: Number(ev.at) || _now() / 1000,
                    keep: ev.keep === true, seq: ++_seq, ended: false, read: false }
        // (Only one that has just come true: a bar that connects during a turn is sent the old ones too, and a line
        // that counts the minutes down is the same news each time.)
        const was = notices.find(x => x.id === id), news = !was || was.at !== n.at
        if (n.keep && mode === "working" && _now() / 1000 - n.at < 60 && news) {
            flash = words; flashAt = _now(); flashFor = 8000
        }
        if (!news) n.read = was.read
        else if (noticeOnLine === id) noticeAt = _now()
        notices = _settled(_ordered(notices.filter(x => x.id !== id).concat([n]))).slice(0, maxNotices)
    }

    function _noticeEnd(id) {
        id = Number(id)   // as _notice took it
        const i = notices.findIndex(n => n.id === id)
        const acted = _acted[id] === true
        delete _acted[id]
        if (i < 0) return
        if (!acted && i === 0 && noticeShown && hovers > 0) {
            // Being read: it stays until the pointer leaves, as the other lines do, but without its chips,
            // since agentd has let go of it. (Not when the press that ended it was this person's: the pointer
            // is on the chip they pressed, and nothing is left to read.)
            const kept = notices.slice()
            kept[0] = Object.assign({}, kept[0], { actions: [], ended: true })
            notices = kept
        } else {
            _answered = acted
            notices = _ordered(notices.filter(n => n.id !== id))
            _answered = false
        }
    }

    onHoversChanged: if (hovers === 0 && notices.some(n => n.ended)) notices = _ordered(notices.filter(n => !n.ended))

    // A chip of a notice. The chip brings its notice's id: one that took the line a moment ago must
    // never be handed a chip that was drawn for the one before.
    function noticeAction(id, action) {
        if (_offline()) return
        // A window slides in (Reply and Open for mail), and it must be able to take the keyboard. A Reply on a
        // message or a notification opens a card in the bar instead: the card that comes takes it back.
        const shown = notices.find(x => x.id === id)
        if (action === "reply" && shown && (shown.source === "connect" || shown.source === "notify")) _noteAsk("", id)
        handOff()
        // agentd ends the notice as it answers: a notice the pointer is still on goes then, not when it leaves.
        const acted = {}
        for (const n of notices) if (n.id === id || _acted[n.id] === true) acted[n.id] = true   // none for a gone one
        _acted = acted
        outgoing({ type: "notice_action", id: id, action: action })
    }

    function dismissNotice(id) {
        if (_offline()) return
        outgoing({ type: "notice_dismiss", id: id })
        notices = _ordered(notices.filter(n => n.id !== id))
    }

    // -- the wheel of the browser --

    // agentd's word on whose the browser is. The name in "Yours: Send" is a button's on somebody's page, so the
    // line is made plain as a notice's is. One that is on and says nothing still has its row: Continue is the way
    // back.
    function _takeWheel(ev) {
        if (_goingOn === "runs" || ev.on !== true) _goingOn = ""   // newer than the "continue" that ran
        wheel = ev.on === true
            ? { on: true, line: _plain(ev.line, 200) || "You have the browser", host: _plain(ev.host, 120) } : _noWheel
    }

    function _isContinue(prompt) { return /^continue[.!]*$/i.test(String(prompt || "").trim()) }

    // Continue on the row: the word itself, as if it was typed ("On it" at once, or a waiting chip while a turn
    // runs or the AI rests). agentd takes the wheel when that turn starts. No window opens, so the keyboard stays
    // where it is.
    function continueTurn() {
        if (continuing || _offline()) return
        _goingOn = "asked"       // (before it is sent: a socket that drops on the write clears it again)
        _continuedAt = _now()
        submit("continue")
    }

    // The row's words: the browser, back on the screen from behind whatever is in front of it.
    function wheelShow() {
        if (_offline()) return
        handOff()       // (what is typed next is for the page: a password must not land in a summoned pill)
        outgoing({ type: "wheel", op: "show" })
    }

    // Done on the row: the person is finished there and nothing is to go on. The row goes at the press, as a
    // dismissed notice does. Not for the second click of a double click on Continue: that chip has just gone, and in
    // a row that a long name made wide, Done slid to where the pointer is.
    function wheelDone() {
        if (_offline()) return
        const since = _now() - _continuedAt
        if (since >= 0 && since < slip) return
        outgoing({ type: "wheel", op: "done" })
        wheel = _noWheel
    }

    // What the line is saying, for `quickshell ipc call line state` (the VM smoke test and the desktop test).
    function snapshot() {
        const r = _replyOf(card)
        return { mode: mode, line: line, flash: flash, noticeShown: noticeShown, notices: notices, kept: kept,
                 card: card ? { id: card.id, type: card.type, title: card.title,
                                draft: r ? { proposal: r.proposal || "", state: r.state, ready: r.ready === true } : null }
                            : null,
                 wheel: wheel.on ? { line: wheel.line, host: wheel.host, continuing: continuing } : null }
    }

    function submit(text) { return send(text, null) }

    // The task an ask sent now would be about, null when none is singled out: the finished one whose words are up, or
    // with several, the one on the line. With `alone`, an only task is named too: for words that are sent later, when
    // another may have taken the line.
    function aim(alone) {
        if (flash !== "" && flash === _doneFlash) return _doneFlashTurn
        return tasks.length > (alone ? 0 : 1) ? _aimed() : null
    }

    // `extra` goes beside the words for agentd: what a Reply on the reading panel points at. A launcher word and a
    // "!command" go without it.
    function send(text, extra) { return sendAbout(text, extra, undefined) }

    // The same, about the task `aimed` (null: about none in particular), where that was settled before the words
    // were sent: said words are about what was on the line as the take began, since the take hides it meanwhile.
    // `undefined` asks the line now.
    function sendAbout(text, extra, aimed) {
        const t = String(text || "").trim()
        if (!t) return false
        if (!connected) {
            mode = "local"; line = "Not connected to the agent yet."; source = "error"; sticky = false; undoMsg = null
            lineAt = _now(); fadeAfter = 4000
            return false
        }
        _dropHoldingUntil = 0   // (a typed "holding" is a new ask)
        // A prompt while the card is up simply runs; the card folds with the defaults agentd saved.
        if (personaAsk !== null) personaSkip()
        // With several, or with a finished one's words up, say which task the ask is about, if it is about one.
        const on = aimed !== undefined ? aimed : aim()
        const msg = on === null ? { type: "prompt", text: t } : { type: "prompt", text: t, on: on }
        outgoing(Object.assign(msg, extra && exact(t) === "" && !t.startsWith("!") ? extra : {}))
        nextSteps = []
        _sent(t)
        return true
    }

    // What the line does once an ask is on its way: typed, or a button's words.
    function _sent(t) {
        if (resting && !t.startsWith("!")) {
            // The AI rests: the ask waits as a chip and the line says so (a launcher word does not wait:
            // its own answer is the line). Never "On it".
            if (exact(t) === "") { found = null; _foundOwed = false }   // an earlier ask's matches are not this one's
            if (exact(t) === "" && setupLine) { if (mode === "working") _restOwed = true; else _showRest() }
            return
        }
        if (!ready && !t.startsWith("!")) {
            // No AI to answer yet: the prompt waits in the queue, the setup line stays (or
            // comes back over a finished line that would hide it).
            if (mode === "closing" || mode === "local") {
                sticky = false
                if (setupLine) _showSetup()
            }
            return
        }
        if (!busy && mode !== "working") {
            // Something true on screen at once; agentd confirms with turn_start (or a local answer).
            optimistic = true
            mode = "working"; line = "On it"; source = "step"; risk = ""; command = ""
            startedAt = _now(); turn = null; sticky = false; stopped = false; undoMsg = null
            flash = ""   // a "Stopped while…" still showing would hide "On it"
        } else if (mode === "closing" || mode === "local" || mode === "welcome") {
            mode = "idle"
        }
    }

    // The socket dropped: agentd restarted or died. Its status says what runs when it is back.
    function lost() {
        connected = false
        tasks = []; done = []   // what runs is said again when agentd is back, and its turn numbers may start over
        notices = []   // agentd's own stack died with it; the new one sends what is live
        nextSteps = []   // ... and with it what its buttons would send
        _acted = ({})
        wheel = _noWheel; _goingOn = ""   // the same: its chips reach nobody, and it is sent again if it still holds
        busy = false
        optimistic = false
        _helloSent = false
        // No greeting over an offline state, and no card whose answer would go nowhere: agentd
        // asks again when we are back, if the question is still open.
        dismissWelcome()
        personaAsk = null
        recoveryKey = null   // its buttons reach nobody; agentd sends it again when we are back
        aiOpen = false   // its switches reach nobody now
        _forModel = false
        found = null; _foundOwed = false; _gone = []   // its chips reach nobody; its turn numbers may start over
        if (card && card.partial) card = null   // a half-drawn picture will not be finished
        closeCommands()   // the new agentd does not know what its rows put in the pill
        if (_waiting && _waiting.partial) _waiting = null
        _drawing = false
        // A press that was out may have gone: the button stays dim until agentd says what became of it, and says so.
        if (pressOut !== "") { pressLine = "I lost touch with the agent while that went, so I can't tell whether it did."; pressLineFor = pressOut }
        if (mode === "working") {
            mode = "local"; line = "Lost touch with the agent. Reconnecting."; source = "error"; undoMsg = null
            risk = ""; command = ""; lineAt = _now(); fadeAfter = 8000
        } else if (mode === "setup") {
            // "Sign in" and "Claude" chips under a dead agentd answer nobody; the new one sends the setup again.
            mode = "idle"; line = ""
        } else if (mode === "local" && fadeAfter > 15000) {
            mode = "idle"; line = ""   // "Looking for updates": its answer died with agentd
        }
    }

    // Nothing reaches agentd while the socket is down: say so, and keep what is on screen.
    function _offline() {
        if (connected) return false
        flash = "Not connected to the agent yet."; flashAt = _now(); flashFor = 3500
        return true
    }

    // A short sentence over the line for a few seconds, from what is not a turn (a take that heard nothing).
    // What the shell has to say of a take that came to nothing, or of words that wait for Enter. A finished task's
    // words stay under it, and the next ask is still about that task.
    function say(words) {
        const done = flash !== "" && flash === _doneFlash
        const under = !done ? "" : flash === _saidOver ? _saidUnder : flash
        flash = done ? words + "\n" + under : words
        flashAt = _now(); flashFor = done ? 6000 : 4500
        if (done) { _saidWords = words; _saidUnder = under; _saidOver = _doneFlash = flash }
    }

    // A finished task's words give way. What the shell was saying over them stays for its own time.
    function _dropDone() {
        if (flash !== "" && flash === _doneFlash) flash = flash === _saidOver ? _saidWords : ""
    }

    // Something else is drawn over the line (what is being said): the line's time does not run meanwhile, so what
    // came under it is still there to read.
    function holdLine(now) {
        lineAt = now; noticeAt = now
        if (flash !== "") flashAt = now
        if (touchedAt > 0) touchedAt = now
    }

    // Stop on the stone, and Esc: the task on the line. With one task it is a plain Stop, which also calls off a
    // sign-in. (Super+Escape stops them all.)
    function stop() {
        if (_offline()) return
        // (The task that has just left the line, even when it has ended: a press meant for it never reaches the next.)
        const aim = _shownWas !== null && _now() - _shownAt < slip ? _shownWas : tasks.length > 1 ? turn : null
        outgoing(aim === null ? { type: "stop" } : { type: "stop", turn: aim })
        if (mode !== "working") return
        if (aim !== null) _keep(aim, { line: "Stopping", risk: "", command: "" })
        if (aim === null || aim === turn) { line = "Stopping"; source = "step"; risk = ""; command = "" }
    }

    function unqueue(t) {
        if (_offline()) return
        outgoing({ type: "unqueue", turn: t })
        _setQueue(queue.filter(q => q.turn !== t))
        _dropFound(t)
    }

    // A press on a chip under the found line: agentd opens the thing (an app, a panel or a word, or the steps
    // of a past ask) and lets go of the kept ask it came from. The opened window must take the keyboard.
    function openFound(id) {
        if (_offline()) return
        if (found === null || !found.matches.some(m => m.id === String(id))) return
        handOff()
        outgoing({ type: "found_open", turn: found.turn, id: String(id) })
        // agentd lets go of the ask it came from ("unqueued"), unless the thing could not be opened.
        _clearFound(found.turn)
    }

    // When a prompt that has to wait will run ("15:00", "paused"), the label of its chip; "" when it does not wait.
    function _waitFor(prompt) {
        return resting && rest && rest.wait && !String(prompt || "").startsWith("!") ? String(rest.wait) : ""
    }

    // What a waiting chip says of its prompt. An app's ask carries its name ("[from app notes] summarise
    // this"): "Notes: summarise this".
    function queueText(prompt) {
        const m = /^\[from app ([^\]\s]+)\]\s*/.exec(String(prompt || ""))
        if (!m) return String(prompt || "")
        const name = m[1].replace(/[-_]+/g, " ")
        return name.charAt(0).toUpperCase() + name.slice(1) + ": " + String(prompt).slice(m[0].length)
    }

    // A click on the stone when no turn runs: what it is holding, and the AI card with fresh rows under it. Again,
    // both go.
    function toggleAi() {
        if (aiOpen) { closeAi(); return }
        if (stoppable || _offline()) return   // (while a turn runs the stone is Stop)
        _forModel = false
        aiOpen = true
        _dropHoldingUntil = 0
        // Not over a reply or a ticket the person is writing in: the AI card alone then.
        _holdingComing = !_keepsCard()
        if (_holdingComing) outgoing({ type: "holding" })
        outgoing({ type: "ai", op: "get" })
    }

    // The AI card goes, and with it the holding card that the same click drew, or is still bringing.
    function closeAi() {
        if (aiOpen && card && card.type === "list" && card.id === "holding") dismissCard()
        else if (aiOpen && _holdingComing) _dropHoldingUntil = _now() + askGrace
        _holdingComing = false
        aiOpen = false
        _forModel = false
    }

    // The chip beside the clock: the AI card for the model and effort, whether or not a turn runs. Again, it goes.
    function toggleModel() {
        if (aiOpen) { closeAi(); return }
        openModel()
    }

    function openModel() {
        if (_offline()) return
        _forModel = true
        aiOpen = true
        outgoing({ type: "ai", op: "get" })
    }

    // A model or an effort pressed on the card. What is chosen already has nothing to press; the card follows when
    // agentd says what is chosen now.
    function choose(key, id) {
        if (_offline() || modelInfo[key] === id) return
        const msg = { type: "model", op: "set" }
        msg[key] = id
        outgoing(msg)
    }

    function _takeModel(ev) {
        modelInfo = ev
        if (ev.reply === true && ev.ok === false && ev.text) { flash = String(ev.text); flashAt = _now(); flashFor = 3500 }
        if (ev.open === true) { openModel(); modelRequested() }
    }

    // A switch on the card: on lets the AI answer (resume), off rests it by hand (pause). The row follows
    // when agentd sends the rows again.
    function setAi(name, on) {
        if (_offline()) return
        outgoing({ type: "ai", op: on ? "resume" : "pause", provider: name })
    }

    function undoFlash() {
        if (_offline() || flashUndo === null) return
        outgoing(flashUndo); flashUndo = null
    }

    function undo() {
        if (_offline()) return
        // A receipt with its own Undo puts back only what it made; the machine's undo is for turns.
        if (mode === "local" && undoMsg !== null) { outgoing(undoMsg); undoMsg = null }
        else outgoing(mode === "closing" && undoPoint > 0 ? { type: "local", action: "undo", point: undoPoint }
                                                           : { type: "local", action: "undo" })
        sticky = false; kept = []; offers = []; nextSteps = []     // (undo takes those back too)
        learned = []; forgot = []; held = []
    }

    function redo() {
        if (_offline()) return
        redoLine = ""
        outgoing({ type: "local", action: "redo" })
    }

    // A button under an update's closing line: Restart, Restart and go back, Finish it, Update anyway.
    function offer(id) {
        if (_offline()) return
        outgoing({ type: "offer", turn: offerTurn, id: id })
        sticky = false; offers = []
    }

    // A next step under an answer: its words are the person's next ask, and the line says so at once.
    function pressNext(id) {
        const a = nextSteps.find(x => x.id === id)
        if (!a || _offline() || _now() - nextAt < slip) return
        outgoing({ type: "offer", turn: nextTurn, id: id })
        done = done.map(d => d.turn === nextTurn ? Object.assign({}, d, { next: [] }) : d)   // one press each
        nextSteps = []; flash = ""; sticky = false
        _dropHoldingUntil = 0
        _sent(a.label)
    }

    // The "?" on the pill, and the word "commands": the card of everything that can be typed. Typing puts it away.
    readonly property bool commandsUp: !!card && card.type === "list" && card.id === "commands"
    function toggleCommands() {
        if (commandsUp) { dismissCard(); return }
        if (_offline()) return
        _noteAsk("commands", -1)
        outgoing({ type: "commands" })
    }
    function closeCommands() { if (commandsUp) dismissCard() }

    // The card about what is waiting to be updated (Show on quick settings). Again, it goes.
    function toggleUpdates() {
        if (card && card.type === "list" && card.id === "updates") { dismissCard(); return }
        if (_offline()) return
        _noteAsk("updates", -1)
        outgoing({ type: "updates" })
    }

    // Stop on the chip of something the turn kept: the same press as Stop on its row in Autopilot.
    function stopKept(name) {
        if (_offline()) return
        outgoing({ type: "card_action", card: "autopilot", row: name, action: "stop" })
        dropKept(name)
    }
    function dropKept(name) { kept = kept.filter(k => k.name !== name) }
    function keptWent() { kept = [] }

    // Read, on a finished line: the answer on the reading panel; with `steps`, what the turn ran opened under it.
    function read(steps) {
        if (_offline()) return
        opened = true
        readWanted(turn, steps === true)
    }

    // Details opens the reading panel on a finished turn's steps, else the drawer (which it closes when that
    // already shows this turn): for a running turn, one that is not on the panel, or under a full-screen window,
    // which covers the panel.
    function details() {
        if (_offline()) return
        if (readerHere && onPanel && !fullscreen && mode !== "working" && !busy && turn !== null) { read(true); return }
        handOff()
        drawerUp = !(drawerUp && _drawerTurn === turn)
        _drawerTurn = turn
        outgoing({ type: "details", turn: turn })
    }

    // Esc in the pill with nothing to stop or clear: put the drawer away too.
    function closeDetails() {
        if (!connected) return
        drawerUp = false
        outgoing({ type: "close_details" })
    }

    // The finished line goes; before sign-in the setup line comes back rather than an empty pill. A
    // resting line that is due (a turn the limit stopped had the line) comes now, once.
    function _putLineAway() {
        if (mode === "closing" || mode === "local" || mode === "resting") {
            sticky = false
            undoMsg = null
            nextSteps = []
            if (line === setupLine) _restOwed = false     // it has just been said
            if (!ready && !resting && setupLine) _showSetup()
            else if (!_sayOwed()) { mode = "idle"; line = "" }
        }
        flash = ""
    }

    // The line is free: what is owed to it comes, unless there is something to press now, which goes first. False when
    // nothing came.
    function _sayOwed() {
        if (!resting || toPress) return false
        if (_foundOwed && found !== null) _showFound()
        else if (_restOwed && setupLine !== "") _showRest()
        else return false
        return true
    }

    // Esc: put the line and the picture away.
    function dismiss() {
        // (A finished task's words over the closing line are put away first, and the line stays.)
        if (flash !== "" && flash === _doneFlash) { flash = ""; return }
        _putLineAway()
        _waiting = null
        dismissCard()
    }

    // A finished line nobody is looking at fades, and takes a receipt picture with it; a picture the
    // user asked for stays until Esc or the next turn.
    function fade() {
        _putLineAway()
        if (card && card.receipt) card = null
    }

    // -- the launcher: completing and recognising names --

    readonly property var _verbs: ["open ", "show ", "launch ", "start ", "close ", "quit ", "hide ", "keep "]
    // A widget's name means the desk only after one of these ("start now" is for the agent).
    readonly property var _widgetVerbs: ["open ", "show ", "close ", "hide "]
    // "keep machine on the desk": only the widgets on the Widgets card take it (the entry says so: `keep`), and the
    // tail says where, which the verb already means. Nothing else is kept: "keep calendar" is for the agent.
    readonly property var _keepTails: [" on the desk", " on my desk"]

    function _split(text) {
        const t = String(text || "").toLowerCase().replace(/^\s+/, "")
        for (const v of _verbs)
            if (t.startsWith(v)) return { verb: v, rest: t.slice(v.length) }
        return { verb: "", rest: t }
    }

    // As launcher.py's _key: only spaces, hyphens and underscores fold away; any other sign
    // or letter outside a-z makes it no launcher word ("" never matches).
    function _key(s) {
        const k = String(s || "").toLowerCase().replace(/[\s_-]+/g, "")
        return /^[a-z0-9]+$/.test(k) ? k : ""
    }

    function _title(s) { return String(s || "").trim().split(/\s+/).join(" ").toLowerCase() }

    // A widget entry that says `open: false` has "open" and "show" words nothing answers (they are the Tips app's,
    // not the desk's), so the pill hints and completes it only with the verbs that are the desk's.
    function _opens(e, verb) { return !(e.open === false && (verb === "open " || verb === "show ")) }

    // The rest of the word Tab would fill in, or "".
    function completion(text) {
        const s = _split(text)
        if (s.rest.length < 2) return ""
        for (const e of entries) {
            if (s.verb && e.kind === "command") continue
            if (s.verb === "keep ") { if (e.kind !== "widget" || !e.keep) continue }
            else if (e.kind === "widget" && (_widgetVerbs.indexOf(s.verb) < 0 || !_opens(e, s.verb))) continue
            for (const w of (e.words || [])) {
                if (w.length > s.rest.length && w.startsWith(s.rest)) return w.slice(s.rest.length)
            }
        }
        return ""
    }

    // What the pill holds after a summon with words, given what it holds now. Words an app put there (the
    // Brain's "Ask about this") replace what was typed. A tip's words (`tip`) fill an empty pill only: words
    // the person typed and has not sent stay, and nothing is lost. Words an earlier tip put there (`tipWords`) and
    // nobody has changed are not typed words: the next tip replaces them, so a second press is never silent. A tip
    // whose words end in an ellipsis ("In Tickets, add…") fills the words before it and a space, so the cursor waits
    // for the person's detail.
    function summonText(current, text, tip, tipWords) {
        const words = String(text || "")
        if (words === "") return String(current || "")
        if (tip !== true) return words
        if (_typed(current, tipWords)) return String(current)
        return /…\s*$/.test(words) ? words.replace(/\s*…\s*$/, "") + " " : words
    }

    // Words in the pill that are the person's: not empty, and not what a tip's button put there and nobody has
    // changed (`tipWords`, which the pill remembers; one more typed word makes them the person's).
    function _typed(current, tipWords) {
        return String(current || "").trim() !== "" && String(current) !== String(tipWords || "")
    }

    // What the pill takes from a summon with words: its new text, whether the person's own typed words stayed (`kept`,
    // so the cursor stays where it was; otherwise it goes to the end), and what a tip's button put there now
    // (`tipWords`, "" when the words are the person's or came from an app). The pill (shell.qml) applies it as it is,
    // so a press of a tip's button over typed words changes nothing in the pill and the draft is never lost.
    function draftFor(current, text, tip, tipWords) {
        const out = summonText(current, text, tip, tipWords)
        if (String(text || "") === "") return { text: out, kept: true, tipWords: String(tipWords || "") }
        const kept = tip === true && _typed(current, tipWords)
        return { text: out, kept: kept, tipWords: tip === true && !kept ? out : "" }
    }

    // What an exact launcher word would open ("Passwords"), or "" when it goes to the agent.
    function exact(text) {
        if (String(text || "").trim().startsWith("!")) return ""
        if (String(text || "").trim() === "?") return "All commands"
        // A "note:" line is written here, with no model, whatever it says.
        if (/^\s*note\s*:\s*\S/i.test(String(text || ""))) return "your notes"
        const s = _split(text)
        let rest = s.rest.trim().replace(/[.!?,;:]+$/, "")
        if (s.verb === "keep ") {
            for (const tail of _keepTails)
                if (rest.endsWith(tail)) { rest = rest.slice(0, rest.length - tail.length).trim(); break }
        }
        const k = _key(rest)
        const title = _title(rest)
        if (!k && !title) return ""
        // A question about the desk or an update ("desk?", "show machine?", "update?") goes to the agent, not the launcher.
        const asks = /\?\s*$/.test(String(text || ""))
        for (const e of entries) {
            // Only the widgets on the card are kept, and nothing else by that word.
            if (s.verb === "keep " && (e.kind !== "widget" || !e.keep || asks)) continue
            if (e.kind === "app" && title === _title(e.title)) return e.title || e.name
            if (!k || (s.verb && e.kind === "command")) continue
            if (e.kind === "widget" && (asks || !_opens(e, s.verb)
                    || (s.verb !== "keep " && _widgetVerbs.indexOf(s.verb) < 0))) continue
            if (asks && ["desk", "widgets", "update", "chat", "closechat"].indexOf(e.name) >= 0) continue
            // (A command's name is agentd's own, "showkey"; its words and its title are what a person types.
            // `also`: other spellings that run it, which Tab never completes to, "bombadil remote".)
            const own = e.kind === "command" ? [] : [e.name]
            for (const w of (e.words || []).concat(own, String(e.title || "").toLowerCase())) {
                if (_key(w) === k) return e.title || e.name
            }
            for (const w of (e.also || [])) {
                // A terminal's spelling runs only as it is written, and as a question it is the agent's, unless
                // what it names only answers (launcher.TERMINAL_ASKED).
                if (!w.startsWith("bombadil ")) {
                    if (_key(w) === k) return e.title || e.name
                } else if (_title(rest) === w && (!asks || ["commands", "remotestatus"].indexOf(e.name) >= 0)) {
                    return e.title || e.name
                }
            }
        }
        // "note" alone opens the notes, unless an app has the name (above). Not an entry: nothing to complete.
        if (k === "note" && (s.verb === "" || s.verb === "open " || s.verb === "show ")) return "your notes"
        return ""
    }
}
