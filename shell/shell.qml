//@ pragma UseQApplication
// The Bombadil bar: a Quickshell shell that is the whole visible UI at login.
// A pill at the bottom takes what you type; the line above it says what the agent is doing
// while it works and how the turn ended, and, when nothing else has it, a notice another service
// asked agentd to say (new mail). The pill is also the launcher: an app or panel name
// ("passwords", "browser") opens at once, and undo and stop never wait for the model.
// Above the pill's left end, a chip per project holds a dot per coding session; when one waits
// for you the pill's empty line says so, and Tab goes there. While the browser is yours and not the machine's, a row
// over the pill says so, with Continue and Done (WheelRow.qml).
// Everything else on screen is a panel or an app the agent opened. The bar also owns the desktop's notification
// name (Notifications.qml), and sends what arrives to agentd, which decides what the person sees.
// Beside the pill a small "noticed" chip appears while the loop has something waiting; hovering
// it shows a card, and the bar tells agentd where its parts are and whether its keys work.
import Quickshell
import Quickshell.Io
import Quickshell.Hyprland
import Quickshell.Wayland
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Bombadil as Kit

ShellRoot {
    id: root
    property bool connected: false
    // The screen whose pill has the keyboard after a tap on Super ("" = none).
    property string summonedOn: ""
    property string draft: ""          // words an app put in the pill, taken by the summoned pill
    property bool draftTip: false      // they are a tip's: they wait in an empty pill and never replace typed words
    readonly property bool hyprland: !!Quickshell.env("HYPRLAND_INSTANCE_SIGNATURE")
    // The screens that show the card and the welcome: the ones that had the focus when they
    // arrived ("" = every screen).
    property string cardOn: ""
    // The keyboard goes to the card (not the pill) when a screen turns summoned: the card asked for it
    // or was clicked. Super and a click on the pill clear it, so they always mean the pill.
    property bool cardKeys: false
    property string welcomeOn: ""
    property string keyOn: ""      // the screen the recovery key card came up on
    // Reduced motion (BOMBADIL_REDUCE_MOTION=1): the stone pulses instead of rolling and knocking, and
    // everything else that moves goes instant. The kit's Theme holds the switch for every surface.
    readonly property bool reducedMotion: Quickshell.env("BOMBADIL_REDUCE_MOTION") === "1"
    Binding { target: Kit.Theme; property: "reducedMotion"; value: root.reducedMotion }

    // The Widgets card is open only while the pill holds the keyboard: whatever lets go of it (Esc, a click
    // elsewhere, Super, Enter, the drawer taking it) closes the card with it.
    onSummonedOnChanged: if (summonedOn === "") { deskState.closeWidgets(); settingsState.close() }

    // Talking instead of typing (TalkState.qml, talk.py). One take at a time, shown on the screen it began on.
    TalkState {
        id: talkState
        onOutgoing: msg => root.write(msg)
        onStarting: root.talkStarts()
        onSaid: line => pillState.say(line)
        // Nothing is said into a password box: heard words go to the pill, and from there to the agent.
        barred: settingsState.open && settingsState.askFor !== "" && !talkState.taking     // (a box that is up)
                ? "Not listening while a password box is open." : ""
    }
    property string talkScreen: ""
    // The pill takes the keyboard, so that Esc and Enter reach the take (not under a full-screen window, where there
    // is no field to take them: Super+Escape throws the words away there).
    function talkStarts() {
        root.talkScreen = root.focusedScreenName()
        talkState.screen = root.talkScreen
        talkState.aimAt = pillState.aim(true)     // (before the take covers the line)
        talkState.bare = deskState.capsule && root.talkScreen === root.deskScreen
        if (!talkState.bare) root.takeKeyboard()
    }

    // Not "pill": inside StatusLine { pill: ... } that name is the line's own property.
    PillState {
        id: pillState
        onOutgoing: msg => root.write(msg)
        onSummoned: (text, tip) => root.summon(text, tip)
        onHandOff: root.release()
        onAiOpenChanged: if (aiOpen) { deskState.closeWidgets(); loopState.closeCard(); settingsState.close() }   // one card over the pill at a time
        onAsked: root.summonKeep()
        onWelcomeShown: root.welcomeOn = root.focusedScreen()
        // The recovery key card comes up on the focused screen; it takes no keyboard.
        onRecoveryKeyChanged: if (recoveryKey !== null) root.keyOn = root.focusedScreen()
        // A full-screen window in front: a greeting is dropped rather than drawn over it.
        fullscreen: !!(Hyprland.focusedMonitor && Hyprland.focusedMonitor.activeWorkspace && Hyprland.focusedMonitor.activeWorkspace.hasFullscreen)
    }

    // Away and back: agentd times a welcome-back from this. respectInhibitors stays on, so a
    // video being watched counts as present. A quick settings card left up is put away with nobody there: it asks
    // for its parts every few seconds, and a computer that never locks would go on asking.
    IdleMonitor {
        timeout: Number(Quickshell.env("BOMBADIL_IDLE_SECONDS")) || 300
        onIsIdleChanged: {
            pillState.presence(isIdle)
            if (isIdle && settingsState.open) { settingsState.close(); root.release() }
        }
    }

    // The first key or pointer movement after a welcome starts its fade. Keys typed into other
    // windows are invisible to the bar, so this watches for a pause of a second and the activity after it.
    IdleMonitor {
        timeout: 1
        respectInhibitors: false
        enabled: pillState.mode === "welcome" && pillState.touchedAt === 0
        onIsIdleChanged: if (!isIdle) pillState.touched()
    }

    // The notification server, in place of mako. It draws nothing: each notification goes to agentd, which decides
    // what the person sees. Loaded on its own, so a Quickshell without the service costs the notifications and
    // nothing else.
    Loader {
        id: notifications
        source: "Notifications.qml"
        Binding { target: notifications.item; property: "link"; value: root.connected; when: notifications.item !== null }
        Connections {
            target: notifications.item
            function onOutgoing(msg) { root.write(msg) }
        }
    }

    // The screen that has the card with a box in it, where the person is when it arrives and for as long as it is
    // there ("" = a picture, which every screen draws). Two boxes for one draft would be two people typing in one.
    property string cardScreen: ""
    signal cardKeysWanted(string name)
    function focusedScreenName() {
        if (root.summonedOn !== "" && root.hasScreen(root.summonedOn)) return root.summonedOn
        const m = Hyprland.focusedMonitor
        if (m && root.hasScreen(m.name)) return m.name
        return Quickshell.screens.length > 0 ? Quickshell.screens[0].name : ""
    }
    Connections {
        target: pillState
        function onCardIdChanged() { root.cardScreen = pillState.cardId === "" ? "" : root.focusedScreenName() }
        // The person pressed Reply, or clicked in the card's box: the bar on the card's screen takes the keyboard and
        // the box has it. (A card an agent opened asks for nothing, so it never takes the keys from what is typed.)
        function onCardKeys() {
            root.cardKeysWanted(root.hasScreen(root.cardScreen) ? root.cardScreen : root.focusedScreenName())
        }
    }

    // A right-click on the desk or the wallpaper: its menu is drawn by the bar on that screen (PointerMenu.qml),
    // so that it looks and works the same everywhere. `x` and `y` are the screen's.
    signal menuWanted(string screen, var rows, real x, real y)
    Copier { id: clipboard }

    // Super tapped, Alt+Space pressed: Hyprland tells the bar itself, with no `bombadil pill` and no
    // round trip through agentd in between (PillKeys.qml). Only on Hyprland, and only once.
    Loader {
        active: root.hyprland
        sourceComponent: PillKeys { pill: pillState; loop: loopState; talk: talkState }
    }

    // "Starting" shows for the first seconds, until agentd answers; after that, no answer is "offline".
    Timer { interval: 15000; running: true; onTriggered: pillState.booting = false }

    // The ground under everything: the wallpaper, on every screen. A right-click on it is the desktop's menu.
    Wallpaper {
        reducedMotion: Kit.Theme.reducedMotion
        onMenuAsked: (screen, x, y) => root.menuWanted(screen, [
            { label: "Paste into the ask line", action: "paste", text: "" },
            { label: "Browser", action: "browser", text: "" },
            { label: "Files", action: "files", text: "" },
            { label: "Terminal", action: "terminal", text: "" },
            { label: "Take a screenshot", action: "screenshot", text: "" }
        ], x, y)
    }

    // The desk: cards on two rails under every window, strips beside the pill when they fold.
    DeskState {
        id: deskState
        pill: pillState
        cardsUp: pillState.recoveryKey !== null && !pillState.busy   // the Tips card waits for the key card
        onOutgoing: msg => root.write(msg)
        onWindowOpened: pillState.windowOpened()
        // The words "widgets" put the card above the pill, and the pill takes the keyboard for it (every time:
        // the card is open only while the pill holds it).
        onWidgetsRequested: {
            pillState.closeAi()
            loopState.closeCard()
            settingsState.close()
            root.takeKeyboard()
            if (root.summonedOn === "") deskState.closeWidgets()   // no screen to hold it: it has no card
        }
    }
    // The word "model" put the AI card up for the model and effort: like the Widgets card, the pill takes the
    // keyboard for it, so Esc puts it away.
    Connections {
        target: pillState
        function onModelRequested() {
            deskState.closeWidgets()
            settingsState.close()
            loopState.closeCard()
            root.takeKeyboard()
        }
    }
    // The screen the desk lives on: the one desk.toml names, or the first when it names none or one
    // that is not plugged in (a desk on no screen would hide Needs you too).
    readonly property string deskScreen: {
        if (deskState.screen !== "")
            for (const s of Quickshell.screens) if (s.name === deskState.screen) return s.name
        return Quickshell.screens.length > 0 ? Quickshell.screens[0].name : ""
    }
    // The desk screen's size, in the pixels windows and cards are laid out in.
    function fullscreenOn(name) {
        for (const m of Hyprland.monitors.values)
            if (m.name === name) return !!(m.activeWorkspace && m.activeWorkspace.hasFullscreen)
        return false
    }
    readonly property var deskScreenObject: {
        for (const s of Quickshell.screens) if (s.name === root.deskScreen) return s
        return Quickshell.screens.length > 0 ? Quickshell.screens[0] : null
    }
    Binding { target: deskState; property: "screenWidth"; value: root.deskScreenObject ? root.deskScreenObject.width : 1920 }
    Binding { target: deskState; property: "screenHeight"; value: root.deskScreenObject ? root.deskScreenObject.height : 1080 }
    Binding {
        target: deskState; property: "panelTaken"
        value: conversation.open && conversation.screen === root.deskScreen && !conversation.narrow(deskState.screenWidth)
               ? conversation.widthFor(deskState.screenWidth) : 0
    }
    // The rails stop where the bar's zone starts, and that zone grows with the rows of chips above the pill.
    readonly property int deskZone: {
        for (const w of bars.instances) if (w.onDesk) return w.exclusiveZone
        return 64
    }
    Binding { target: deskState; property: "rowZone"; value: root.deskZone }
    HyprCover { desk: deskState; screenName: root.deskScreen }

    // The × on a window that has no close of its own (a terminal), on every screen.
    CloseButtons {
        id: closeButtons
        connected: root.connected
        panel: reader.item && reader.item.screen
               ? { screen: reader.item.screen.name, left: reader.item.screen.width - reader.item.across } : null
        onOutgoing: msg => root.write(msg)
    }
    // Stand-in windows for the × in a session without Hyprland (the headless test): {"spots": [...]}, as
    // CloseTargets.targets gives them. Only on a bar started for a test: what an × sends is the person's own press.
    IpcHandler {
        target: "closes"
        function take(spots: string): void { if (root.forTest) closeButtons.take(JSON.parse(spots).spots) }
    }
    Variants {
        model: Quickshell.screens
        DeskRails {
            required property var modelData
            desk: deskState
            screen: modelData
            active: modelData.name === root.deskScreen
            onMenuAsked: (rows, x, y) => root.menuWanted(modelData.name, rows, x, y)
        }
    }
    readonly property bool forTest: Quickshell.env("BOMBADIL_BAR_INJECT") === "1"
    IpcHandler {
        target: "loop"
        // What the chip and card show, as JSON.
        function state(): string { return JSON.stringify(loopState.snapshot()) }
        // The taps, for the headless test (no pointer there): the chip, and a row's buttons. Only on a bar started
        // for a test (as `desk inject` below): what the bar sends counts as the person's own press, and any process
        // of theirs, an agent's shell included, can call this.
        function chip(screen: string): void { if (root.forTest) loopState.chipClicked(screen) }
        function press(id: string): void { if (root.forTest) loopState.press(loopState.rowById(id)) }
        function notNow(id: string): void { if (root.forTest) loopState.notNow(loopState.rowById(id)) }
    }
    IpcHandler {
        target: "desk"
        // What the desk is showing, as JSON.
        function state(): string { return JSON.stringify(deskState.snapshot()) }
        // Stand-in windows for a session without Hyprland: {"windows": [{x, y, w, h, fullscreen}]}.
        // (The command line takes the brackets off a bare list, so the list goes in an object.)
        function cover(windows: string): void {
            const v = JSON.parse(windows)
            deskState.setWindows(Array.isArray(v) ? v : (Array.isArray(v.windows) ? v.windows : [v]))
        }
        // A message as agentd would send it, for demos and the desktop test. A notice, or its end, whose the
        // browser is, and what was said (which the bar sends as the person's own words), only on a bar started for
        // a test (BOMBADIL_BAR_INJECT=1, which no session of the image sets): the line above the pill is where
        // agentd's warnings about mail show, and any process of the person's, an agent's shell included, that could
        // say what it likes there could take one down, say "You have the browser" when they do not, or speak for
        // them. The other kinds are as open as they were (docs/MAIL.md says so).
        function inject(message: string): void {
            let ev
            try { ev = JSON.parse(message) } catch (e) { return }
            const agentdsOnly = ev && (String(ev.type).startsWith("notice") || ev.type === "wheel" || ev.type === "talk")
            if (agentdsOnly && Quickshell.env("BOMBADIL_BAR_INJECT") !== "1") return
            root.handle(message)
        }
    }
    IpcHandler {
        target: "line"
        // What the line above the pill is saying, notices included, as JSON: for the VM smoke test and the
        // desktop test.
        function state(): string { return JSON.stringify(pillState.snapshot()) }
    }

    // The keys for the sound and the screen's light: bombadil-key makes the change and says here how things stand, and
    // the line above the pill shows it for a moment, on the screen the person is on. It takes no keyboard.
    LevelState { id: levelState }
    IpcHandler {
        target: "level"
        function show(kind: string, value: int, muted: bool): void {
            levelState.show(kind, value, muted, root.focusedScreen())
        }
        // What it is showing, as JSON, for the tests of the whole desktop.
        function state(): string {
            return JSON.stringify({ on: levelState.on, kind: levelState.kind, value: levelState.value,
                                    muted: levelState.muted, words: levelState.words, screen: levelState.screen })
        }
    }

    // The coding sessions (dev.py): their dots, and the line the pill shows while one waits.
    DevState {
        id: devState
        onOutgoing: msg => root.write(msg)
    }
    IpcHandler {
        target: "dev"
        // Where the first screen's chips sit, as JSON.
        function chips(): string {
            const w = bars.instances.length > 0 ? bars.instances[0] : null
            return JSON.stringify(w ? w.chipsGeometry() : {})
        }
    }

    // The reading panel: past asks and whole answers, down the right of one screen (docs/architecture/reading-panel.md).
    // It is only there while it is open, and loads on its own, so a panel that will not draw costs the panel and never
    // the bar.
    ConversationState {
        id: conversation
        onOutgoing: msg => root.write(msg)
        onAsked: op => op === "close" ? conversation.close() : conversation.show(root.focusedScreenName(), null, false)
        onReplyWanted: root.takeKeyboard()
    }
    Loader {
        id: reader
        active: conversation.open
        Component.onCompleted: setSource("ReaderWindow.qml", { conv: conversation })
    }
    Binding { target: pillState; property: "readerHere"; value: reader.status !== Loader.Error }
    Connections {
        target: reader.item
        ignoreUnknownSignals: true
        function onMenuAsked(rows, x, y) { if (reader.item.screen) root.menuWanted(reader.item.screen.name, rows, x, y) }
    }
    Connections {
        target: pillState
        function onReadWanted(turn, steps) { conversation.show(root.focusedScreenName(), turn, steps) }
    }

    // agentd may start after the shell or restart under it. A Quickshell Socket that failed
    // to connect does not retry, so each attempt is a fresh Socket.
    property var agentd: null
    Component {
        id: link
        Socket {
            path: (Quickshell.env("BOMBADIL_SOCKET") || (Quickshell.env("XDG_RUNTIME_DIR") + "/bombadil/agentd.sock"))
            connected: true
            parser: SplitParser {
                onRead: message => root.handle(message)
            }
            onConnectionStateChanged: {
                root.connected = connected
                deskState.connected = connected
                // (the quick settings on both edges: what was sent while it was down went nowhere)
                if (connected) { pillState.connected = true; settingsState.lost() }
                else {
                    pillState.lost(); deskState.lost(); devState.lost(); conversation.lost(); talkState.lost()
                    settingsState.lost()
                }
            }
        }
    }
    Timer {
        interval: 1500; repeat: true; running: !root.connected; triggeredOnStart: true
        onTriggered: {
            if (root.agentd) root.agentd.destroy()
            root.agentd = link.createObject(root)
        }
    }

    // What agentd has noticed, and what the bar reports about itself.
    LoopState {
        id: loopState
        connected: root.connected
        busy: pillState.stoppable
        typing: root.summonedOn !== ""
        drawer: pillState.drawerUp
        pid: Quickshell.processId || 0
        build: Quickshell.env("BOMBADIL_BUILD") || ""
        onOutgoing: msg => root.write(msg)
        onOpened: root.noticedOpened()
    }

    function handle(message) {
        let ev
        try { ev = JSON.parse(message) } catch (e) { return }
        loopState.handle(ev)
        pillState.handle(ev)
        deskState.handle(ev)
        settingsState.handle(ev)   // only its own "settings" messages
        if (notifications.item) notifications.item.handle(ev)
        devState.handle(ev)   // only its own "dev" messages
        talkState.handle(ev)   // only its own "talk" messages
        conversation.handle(ev)
        closeButtons.handle(ev)   // only its own "close_window" answers
    }

    function write(msg) {
        if (!root.connected || !root.agentd) return
        root.agentd.write(JSON.stringify(msg) + "\n")
        root.agentd.flush()
    }

    // Super tapped (Hyprland's global shortcut, or `bombadil pill` relayed by agentd): the pill on
    // the focused screen takes the keyboard. A second tap gives it back.
    function summon(text, tip) {
        const m = Hyprland.focusedMonitor
        const name = m ? m.name : (Quickshell.screens.length > 0 ? Quickshell.screens[0].name : "")
        root.cardKeys = false
        if (text) {
            // Words to finish: always take the keyboard, never toggle it away. A card holding the keys
            // here gives them to the pill.
            root.draftTip = tip === true
            root.draft = text
            root.summonedOn = name
            if (pillState.personaAsk !== null) pillState.focusPill()
            return
        }
        // Super while the card holds the keyboard here means the pill: the card stays, the keys move.
        if (pillState.personaAsk !== null && root.summonedOn === name) { pillState.focusPill(); return }
        root.summonedOn = root.summonedOn === name ? "" : name
        // The tap that gives the pill back asks for no keyboard: say so, or the summon looks unanswered.
        if (root.summonedOn === "") loopState.summonCancelled()
    }

    function release() { root.cardKeys = false; root.summonedOn = "" }

    function focusedScreen() {
        const m = Hyprland.focusedMonitor
        return m ? m.name : (Quickshell.screens.length > 0 ? Quickshell.screens[0].name : "")
    }

    // A screen unplugged while the card or a welcome was on it: show them everywhere, not nowhere.
    function hasScreen(name) {
        for (let i = 0; i < Quickshell.screens.length; i++)
            if (Quickshell.screens[i].name === name) return true
        return false
    }

    // The card asks what to call you: it comes up on the focused screen and takes the keyboard
    // there. Unlike summon() this never gives the keyboard back, and it works on every compositor.
    function summonKeep() {
        root.cardKeys = true
        root.cardOn = root.focusedScreen()
        root.summonedOn = root.cardOn
    }

    // The pill that was typed into (else the one on the focused screen) takes the keyboard and keeps it: no toggle,
    // for what asks for it (the Widgets card), not for a tap on Super. The keys are the pill's, as after a tap on Super.
    function takeKeyboard() { root.cardKeys = false; root.summonedOn = root.focusedScreenName() }

    // The quick settings (SettingsCard.qml): a word, or a click on the clock, which puts them away again. One card
    // over the pill at a time, and the pill takes the keyboard so Esc puts it away.
    function raiseSettings() {
        pillState.closeAi()
        pillState.closeCommands()
        loopState.closeCard()
        deskState.closeWidgets()
        root.takeKeyboard()
        if (root.summonedOn === "") { settingsState.close(); return }   // no screen to hold it: it has no card
        pillState.focusPill()   // (from a box on another card too: that card is put away, and it had the keys)
    }
    function clockPressed() {
        if (settingsState.open && root.summonedOn === root.focusedScreenName()) {
            settingsState.close()
            root.release()
            return
        }
        settingsState.show("quick")
        raiseSettings()
    }

    SettingsState {
        id: settingsState
        onOutgoing: msg => root.write(msg)
        onRequested: root.raiseSettings()
        onDone: root.release()      // a drawer opened, or the screen is locked: the keys go with it
    }

    // They said "noticed": the card stays up on the focused screen, and its pill takes the keyboard
    // so Esc puts the card away. One card over the pill at a time. Under a full-screen window the pill
    // is only the dot and the clock, so there is no card, only the window that the word opens as well.
    function noticedOpened() {
        const screen = root.focusedScreenName()
        if (deskState.capsule && screen === root.deskScreen) { loopState.closeCard(); return }
        pillState.closeAi()
        deskState.closeWidgets()
        settingsState.close()
        loopState.cardScreen = screen
        if (root.hyprland) root.takeKeyboard()
        pillState.focusPill()   // (from a box on another card too: that card is put away, and it had the keys)
    }

    // The screen the card is on was unplugged: a card nobody can see is not up, nor a pill nobody can type in.
    Connections {
        target: Quickshell
        function onScreensChanged() {
            if (loopState.kept && !root.hasScreen(loopState.cardScreen)) loopState.closeCard()
            if (root.summonedOn !== "" && !root.hasScreen(root.summonedOn)) root.release()
            if (talkState.busy && !root.hasScreen(root.talkScreen)) root.talkScreen = root.focusedScreenName()
        }
    }

    // Running apps, for the chips above the prompt. Each app window lives in its own special
    // workspace "special:app-<name>" (bombadil-app's placement.py puts it there).
    property var specials: ({})   // monitor name -> special workspace shown on it ("" = none)
    readonly property string activeSpecial: {
        const m = Hyprland.focusedMonitor
        if (!m) return ""
        if (m.name in root.specials) return root.specials[m.name]
        const ipc = m.lastIpcObject
        return ipc && ipc.specialWorkspace ? ipc.specialWorkspace.name : ""
    }
    readonly property var apps: {
        const seen = {}
        const out = []
        for (const t of Hyprland.toplevels.values) {
            const ws = t.workspace ? t.workspace.name : ""
            if (!ws.startsWith("special:app-") || seen[ws]) continue
            seen[ws] = true
            out.push({ name: ws.slice(12), title: t.title || ws.slice(12) })
        }
        return out.sort((a, b) => a.name.localeCompare(b.name))
    }
    Connections {
        target: Hyprland
        function onRawEvent(event) {
            if (event.name === "activespecial") {
                const args = event.parse(2)   // "special:app-x,DP-1", or ",DP-1" when hidden
                const s = Object.assign({}, root.specials)
                s[args[1]] = args[0]
                root.specials = s
            } else if (event.name === "openwindow" || event.name === "closewindow" || event.name === "movewindowv2") {
                Hyprland.refreshToplevels()
            }
        }
    }

    Variants {
        id: bars
        model: Quickshell.screens
        PanelWindow {
            id: win
            required property var modelData
            screen: modelData
            readonly property bool summoned: root.summonedOn !== "" && root.summonedOn === modelData.name
            readonly property bool cardHere: root.cardOn === "" || root.cardOn === modelData.name || !root.hasScreen(root.cardOn)
            readonly property bool welcomeHere: root.welcomeOn === "" || root.welcomeOn === modelData.name || !root.hasScreen(root.welcomeOn)
            readonly property bool keyHere: root.keyOn === "" || root.keyOn === modelData.name || !root.hasScreen(root.keyOn)
            // The desk narrows the pill and turns it into a capsule under a full-screen window on the
            // screen it lives on; the pill on another screen is as it always was.
            readonly property bool onDesk: modelData.name === root.deskScreen
            readonly property bool capsule: onDesk && deskState.capsule
            // An app's window is up on this screen.
            readonly property bool appShown: {
                const here = root.specials[modelData.name]
                const focused = Hyprland.focusedMonitor && Hyprland.focusedMonitor.name === modelData.name
                return String(here !== undefined ? here : focused ? root.activeSpecial : "").startsWith("special:app-")
            }
            onCapsuleChanged: if (capsule && loopState.cardScreen === modelData.name) {
                const held = loopState.kept && summoned   // the pill had the keyboard for the card, and has no field now
                loopState.closeCard()
                if (held) root.release()
            }
            // The width the reading panel takes from this bar. Where the compositor has already narrowed the bar for
            // the panel's zone this is nothing; where it has not, what the bar draws keeps left of the panel.
            // (A full-screen window covers the panel: nothing is kept clear for what cannot be seen.)
            readonly property real panelTaken: conversation.open && conversation.screen === modelData.name
                    && !conversation.narrow(modelData.width) && win.width >= modelData.width - 1
                    && !root.fullscreenOn(modelData.name)
                    ? conversation.widthFor(modelData.width) : 0
            readonly property real pillMax: onDesk ? deskState.pillWidth : Kit.Theme.pillMaxWidth
            // A picture beside a window is wider than the pill (see DeskState.pictureTarget).
            readonly property real pictureMax: onDesk ? deskState.pictureWidth : Kit.Theme.pillMaxWidth
            // On a narrow screen the panel covers the windows, and what rises above the pill would cover its foot: the
            // panel stops above it (never giving up more than half the screen).
            Binding {
                target: conversation; property: "footRoom"
                when: conversation.open && conversation.screen === win.modelData.name
                value: conversation.narrow(win.modelData.width)
                       ? Math.round(Math.max(0, Math.min(column.implicitHeight + 12 - win.exclusiveZone,
                                                         win.modelData.height / 2)))
                       : 0
            }
            anchors { left: true; right: true; bottom: true }
            // The layer holds the column, the chip (when it sits above the pill), the open card, and the room a
            // hover may take, so that showing something on hover never resizes it (BarHeight.qml): a session's
            // details over its chip, the reason over the line of a turn that runs, the noticed chip's card. What is
            // not drawn on is transparent and takes no clicks (the mask).
            readonly property real sessionRoom: devState.sessions.length > 0
                ? 12 + stacked([sessionRow, appChips, aiCard, widgetsCard, settingsCard, pillBox]) + sessionPeek.tallest + 8 : 0
            readonly property real turnRoom: pillState.mode === "working"
                ? 12 + stacked([personaCard, foundChips, setupChips, chips, wheelRow, sessionRow, appChips, aiCard,
                                widgetsCard, settingsCard, pillBox]) + statusLine.tallest + 8 : 0
            // What these rows of the column take, from the bottom up. By their own heights, not where the layout
            // has put them: it places them a frame later.
            function stacked(rows) {
                let h = 0
                for (let i = 0; i < rows.length; i++)
                    if (rows[i].visible) h += rows[i].implicitHeight + column.spacing
                return h
            }
            BarHeight {
                id: barHeight
                holds: barHover.hovered
                wanted: Math.max(column.implicitHeight + 24, win.sessionRoom, win.turnRoom, noticedChip.reach,
                                 noticedCard.reach, noticedCard.room, pointerMenu.reach)
            }
            HoverHandler { id: barHover }
            implicitHeight: barHeight.value
            color: "transparent"
            // Where the session chips sit against the pill, for the desktop test (`quickshell ipc call dev chips`).
            function chipsGeometry() {
                const c = sessionChips.mapToItem(null, 0, 0)
                const p = pillBox.mapToItem(null, 0, 0)
                return { visible: sessionChips.visible, x: c.x, y: c.y, width: sessionChips.width,
                         height: sessionChips.height, pillX: p.x, pillY: p.y, pillWidth: pillBox.width,
                         peeked: devState.peeked, windowHeight: win.height,
                         peek: sessionPeek.visible ? { y: sessionPeek.y, height: sessionPeek.height } : null }
            }
            WlrLayershell.layer: WlrLayer.Overlay
            WlrLayershell.namespace: "bombadil-bar"
            // On Hyprland the pill takes keys only while summoned (a tap on Super, or a click on the
            // pill). The focus grab below gives it the keyboard at once, and a click anywhere else
            // takes it away. Going from OnDemand back to None makes Hyprland hand the keyboard to the
            // window you were in when we let go (Enter, Esc, idle). Never Exclusive there: that
            // commit reaches Hyprland after the grab (Quickshell applies it at the next polish) and
            // Hyprland ends any grab when a layer turns exclusive, so the keys went to the window
            // under the pointer. Other compositors have no focus grab, so Exclusive it is (this is
            // also what the headless sway test runs).
            WlrLayershell.keyboardFocus: root.hyprland
                ? (summoned ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None)
                : (summoned ? WlrKeyboardFocus.Exclusive : WlrKeyboardFocus.OnDemand)
            // The prompt bar, plus the app chips while apps run, so windows never cover them.
            exclusiveZone: 64 + (appChips.visible ? appChips.implicitHeight + column.spacing : 0)
                           + (sessionRow.visible ? sessionRow.implicitHeight + column.spacing : 0)
            // Clicks go through the transparent parts of the bar to the windows behind it.
            mask: Region {
                Region { item: pointerMenu.visible ? pointerMenu : null }   // (a press beside the menu only puts it away)
                Region { item: cardHost }
                Region { item: statusLine }
                // (a hidden item keeps its last place)
                Region { item: personaCard.visible ? personaCard : null }
                Region { item: recoveryCard.visible ? recoveryCard : null }
                Region { item: foundChips.visible ? foundChips : null }
                Region { item: noticedChip }
                Region { item: noticedCard }
                Region { item: noticedCard.bridge }   // (nothing while the card is down)
                Region { item: sessionPeek.visible ? sessionPeek : null }
                Region { item: setupChips.visible ? setupChips : null }   // (a hidden item keeps its last place)
                Region { item: chips }
                Region { item: wheelRow.visible ? wheelRow : null }   // (it covers the foot of a page while it is up)
                Region { item: sessionChips.visible ? sessionChips : null }   // (a hidden item keeps its last place)
                Region { item: appChips }
                Region { item: aiCard.visible ? aiCard : null }
                Region { item: widgetsCard.visible ? widgetsCard : null }
                Region { item: settingsCard.visible ? settingsCard : null }
                Region { item: pillBox }
                Region { item: stripsLeft }
                Region { item: stripsRight }
            }

            // This screen's pill shows the take (the grey words, the mic's ring, the line's instructions).
            readonly property bool talking: talkState.taking && root.talkScreen === modelData.name
            Connections {
                target: talkState
                function onStarting() {
                    if (root.talkScreen === win.modelData.name && win.summoned) input.forceActiveFocus()
                }
                // What was said goes after what was typed; TalkState.place says whether it is sent from there.
                function onHeard(words, send, line, screen, on) {
                    // (the pill the take was said to; one that has been unplugged since hands them on)
                    if ((root.hasScreen(screen) ? screen : root.talkScreen) !== win.modelData.name) return
                    // Words of an earlier take do not take the keys out of a password box, or its half-typed words.
                    if (settingsState.typing) { pillState.say("Not sent: a password box is open. Say it again."); return }
                    const to = talkState.place(input.text, words, send, line, win.capsule, win.summoned)
                    input.text = to.text
                    input.cursorPosition = input.text.length
                    if (to.send) { input.enter(on); return }
                    if (win.summoned && !win.capsule) input.forceActiveFocus()
                    pillState.say(to.say)
                }
            }

            // The card's box is to have the keyboard when this bar gets it, not the pill's field.
            property bool boxNext: false
            onSummonedChanged: {
                if (summoned) {
                    if (boxNext) focusBox()
                    // The persona card, when it is up here, is where typing goes; the pill stays one click away.
                    else if (root.cardKeys && personaCard.shown) personaCard.takeKeys()
                    else {
                        input.forceActiveFocus()
                        // Under a full-screen window there is no field to take the keys: nothing went wrong.
                        if (win.capsule) loopState.summonCancelled()
                        // Already holding the keyboard: no change will say so, and the summon worked.
                        else if (input.activeFocus) loopState.inputFocused()
                    }
                } else {
                    boxNext = false
                    pointerMenu.close()
                    // The Noticed card a click kept up lasts while the pill has the keyboard.
                    if (root.hyprland) loopState.keyboardLost(modelData.name)
                }
                grab.active = summoned
                takeDraft()
            }
            function focusBox() {
                boxNext = false
                // (a frame later: the card may have been drawn in this same turn of the loop)
                Qt.callLater(() => { if (!(cardHost.item && cardHost.item.focusBox())) input.forceActiveFocus() })
            }
            Connections {
                target: root
                function onCardKeysWanted(name) {
                    if (name !== win.modelData.name) return
                    const had = win.summoned
                    win.boxNext = true
                    root.summonedOn = name
                    if (had) win.focusBox()      // (already summoned: nothing changes below to do it)
                }
            }
            Connections {
                target: pillState
                function onTyping() { if (idle.running) idle.restart() }     // (a card may have stopped it)
            }
            Connections {
                target: loopState
                // The pill held the keyboard for the card. With words in the field, or another card up, it still has a use.
                function onWentAway(screen) {
                    if (screen === win.modelData.name && win.summoned && input.text === ""
                            && !widgetsCard.shown && !personaCard.shown && !settingsCard.shown) root.release()
                }
            }
            // What a tip's button put in this pill, to tell those words from the person's own when the next one comes.
            property string tipWords: ""
            function takeDraft() {
                if (!summoned || root.draft === "") return
                if (win.capsule) loopState.summonCancelled()      // (no field under a full-screen window, see onSummonedChanged)
                else if (input.activeFocus) loopState.inputFocused()   // words sent to a pill that had the keyboard already
                // A tip's words wait in an empty pill and leave typed words alone (the person's draft is never lost);
                // words an earlier tip put there and nobody changed are replaced (PillState.draftFor decides).
                const taken = pillState.draftFor(input.text, root.draft, root.draftTip, win.tipWords)
                input.text = taken.text
                if (!taken.kept) input.cursorPosition = input.text.length
                win.tipWords = taken.tipWords
                root.draft = ""
            }
            Connections {
                target: root
                function onDraftChanged() { win.takeDraft() }
            }

            function takeCard() { if (personaCard.shown) personaCard.takeKeys() }

            Connections {
                target: pillState
                // The card asked while this screen already had the keyboard: summoned did not
                // change, so hand it over here. Later, once the card is shown.
                function onAsked() { if (win.summoned) Qt.callLater(win.takeCard) }
                function onFocusPill() {
                    if (!win.summoned) return
                    input.forceActiveFocus()
                    if (input.activeFocus) loopState.inputFocused()   // (it may have had it already)
                }
                // Folded by anything (an answer from another bar, a dropped socket): the pill's field is the
                // focus again, and a keyboard the card was holding goes back to the windows at once.
                function onPersonaAskChanged() {
                    if (pillState.personaAsk !== null) return
                    input.forceActiveFocus()
                    if (win.summoned && root.cardKeys) root.release()
                }
            }

            // ---- right-click and copy (PointerMenu.qml) ----
            property bool menuHadKeys: false     // the pill was summoned before the menu was asked for
            property Item menuFocus: null        // and this had the keyboard
            function menuAt(x, y, finger) {
                // (a finger held on the mic is talking, not asking for the menu)
                if (finger && micButton.visible && micButton.contains(micButton.mapFromItem(win.contentItem, x, y))) return
                let rows = Kit.Pointed.rows(win.contentItem, x, y)
                // On the pill but beside its words: what its field offers (Paste).
                if (rows.length === 0 && pillBox.contains(pillBox.mapFromItem(win.contentItem, x, y)))
                    rows = Kit.Pointed.rows(input, 1, 1)
                openMenu(rows, x, win.height - y,
                         cardHost.visible && cardHost.contains(cardHost.mapFromItem(win.contentItem, x, y)))
            }
            // `left` from the window's left, `bottom` up from its bottom.
            function openMenu(rows, left, bottom, onCard) {
                if (rows.length === 0) {
                    pointerMenu.close()
                    return
                }
                if (!pointerMenu.open) {
                    menuHadKeys = summoned
                    menuFocus = summoned ? pointerMenu.Window.activeFocusItem : null
                }
                root.cardKeys = false
                // A card the menu is about stays up under it.
                pillState.menuOnCard = !!onCard || inCard(menuFocus) || rows.some(r => !!r.target && inCard(r.target))
                summonHere()     // the keys for the menu, and a press anywhere else puts it away
                pointerMenu.show(rows, left, bottom)
                if (idle.running) idle.restart()     // (a menu just asked for is not left alone)
            }
            function inCard(item) {
                for (let i = item; i; i = i.parent) if (i === cardHost) return true
                return false
            }
            // A row was run, or the menu was put away: the keyboard goes back to where it was.
            function menuClosed(how) {
                if (how === "edit") return
                if (menuFocus && menuFocus.visible) menuFocus.forceActiveFocus()
                else input.forceActiveFocus()
                if (summoned && !menuHadKeys) root.release()
            }
            // A row of the desktop's menu.
            function menuAction(action) {
                if (action === "paste") {
                    input.forceActiveFocus()
                    input.paste()
                    return
                }
                root.release()
                if (action === "screenshot") shot.start()
                else pillState.submit(action)     // the launcher's own words
            }
            // (a frame for the menu to be gone before the picture is taken)
            Timer { id: shot; interval: 200; onTriggered: Quickshell.execDetached(["bombadil-key", "screenshot"]) }
            Connections {
                target: root
                function onMenuWanted(name, rows, x, y) {
                    if (name === win.modelData.name) win.openMenu(rows, x, win.modelData.height - y)
                    else pointerMenu.close()
                }
            }

            // Clicking the pill is the same as tapping Super: it is where you type. (Elsewhere the
            // layer takes clicks on demand by itself.)
            function summonHere() { if (root.hyprland) root.summonedOn = modelData.name }
            // A click on the pill: its field has the keys, card or no card.
            function focusPill() {
                root.cardKeys = false
                summonHere()
                if (summoned) input.forceActiveFocus()
            }

            // While summoned the pill holds the keyboard; a click anywhere else hands it back,
            // so typing meant for another window (a password prompt) never lands in the pill.
            HyprlandFocusGrab {
                id: grab
                windows: [win]
                onCleared: root.release()
            }

            Wait {
                // Summoned and left alone: give the keyboard back to the windows. Typing starts
                // the wait again; text already typed stays in the pill. In real time (Wait.qml): given back too
                // early, the words typed next go to the window underneath.
                id: idle
                // (a person writing a reply in a card is not idle, and a longer pause is a person thinking)
                wait: pillState.composing ? 120000 : (input.text === "" ? 20000 : 60000)
                // Not while a card is up: the Widgets card and the Noticed card are read at the person's pace, and
                // the persona card is waiting for an answer that is slow to type; the keyboard stays.
                running: win.summoned && !widgetsCard.shown && !personaCard.shown && !noticedCard.shown && !settingsCard.shown && !talkState.taking
                onOver: root.release()
            }

            // The cards that folded, beside the pill. A drag from them reports the screen's coordinates,
            // so they need to know where this window sits (only where the desk lives).
            DeskStrips {
                id: stripsLeft
                desk: deskState; side: "left"; active: win.onDesk
                origin: Qt.point(0, deskState.screenHeight - win.height)
                pillEdge: column.x + pillBox.x
                pillCentreY: column.y + pillBox.y + pillBox.height / 2
            }
            DeskStrips {
                id: stripsRight
                desk: deskState; side: "right"; active: win.onDesk
                origin: Qt.point(0, deskState.screenHeight - win.height)
                pillEdge: column.x + pillBox.x + pillBox.width
                pillCentreY: column.y + pillBox.y + pillBox.height / 2
            }

            // What the card above the line may take on this screen, and whether the key card has to make way.
            CardRoom {
                id: cardRoom
                stack: column; picture: cardHost; aside: recoveryCard
                screenHeight: modelData.height
                shrinks: !(cardHost.item && cardHost.item.boxed)
                // (while it fades out too: it is still drawn at its height, and the key card waits for it to be gone)
                least: cardHost.item && (cardHost.item.shown || cardHost.item.opacity > 0) ? cardHost.item.least : 0
            }

            ColumnLayout {
                id: column
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 12
                          rightMargin: 12 + win.panelTaken }
                spacing: 8

                // A picture the machine drew from itself, or the agent drew: above the line, over the
                // windows. It draws with the kit's Diagram, so it loads on its own: a picture
                // that will not draw costs the pictures, never the bar.
                Loader {
                    id: cardHost
                    visible: status === Loader.Ready && item !== null && item.opacity > 0
                    Layout.fillWidth: true
                    // As wide as the pill, so it stays between the desk's rails; beside a window, up to
                    // about 560 where the rails leave the room (the pill is 360 then). A message or a task needs less.
                    Layout.maximumWidth: {
                        const wide = Math.max(360, win.pictureMax)
                        const want = cardHost.item ? cardHost.item.preferredWidth : 0
                        return want > 0 ? Math.min(want, wide) : wide
                    }
                    Layout.alignment: Qt.AlignHCenter
                    Component.onCompleted: setSource("CardHost.qml", { pill: pillState })
                    // Six tenths of the screen, less on a short one with the recovery key card up (cardRoom).
                    Binding { target: cardHost.item; property: "maxHeight"; value: cardRoom.most; when: cardHost.item !== null }
                    // A full-screen window on this screen, the Widgets card, or a Noticed card that was clicked up, puts the
                    // picture away (it is still there after): the picture may take 60% of the screen, and the two together
                    // would push the top off a small one. (Not a Noticed card that only peeks: the chip may sit on top of
                    // the picture, and would slip out from under the pointer.)
                    Binding { target: cardHost.item; property: "suppressed"; value: win.capsule || widgetsCard.shown || (noticedCard.shown && loopState.kept) || settingsCard.shown; when: cardHost.item !== null }
                    // A card with a box is drawn on one screen (a picture, on every one: the host knows which is which).
                    Binding {
                        target: cardHost.item; property: "onThisScreen"; when: cardHost.item !== null
                        value: root.cardScreen === "" || root.cardScreen === win.modelData.name || !root.hasScreen(root.cardScreen)
                    }
                }

                // The disk's recovery key, once, after the first installed start (recovery_card.py in agentd). Above
                // the line, so a question the line asks (which AI, at the very first start) keeps its choices under it.
                RecoveryCard {
                    id: recoveryCard
                    pill: pillState
                    here: win.keyHere
                    suppressed: win.capsule || widgetsCard.shown || (noticedCard.shown && loopState.kept) || settingsCard.shown
                    crowded: cardRoom.crowded
                    Layout.fillWidth: true
                    Layout.maximumWidth: 560
                    Layout.alignment: Qt.AlignHCenter
                }

                StatusLine {
                    id: statusLine
                    pill: pillState
                    here: win.welcomeHere
                    overApp: win.appShown
                    field: input
                    level: levelState
                    // (under a full-screen window the pill has no field, so the grey words are here)
                    // (no field under a full-screen window: the newest of the words go after the line)
                    talkLine: !talkState.busy || root.talkScreen !== win.modelData.name ? ""
                              : talkState.line + (win.capsule && talkState.words ? "  " + talkState.recent : "")
                    talkQuiet: talkState.state === "getting"     // the model's download covers nothing
                    // (a screen unplugged meanwhile: show it everywhere, not nowhere)
                    levelHere: levelState.screen === "" || levelState.screen === win.modelData.name || !root.hasScreen(levelState.screen)
                    Layout.fillWidth: true
                    Layout.maximumWidth: Math.max(360, win.pillMax)
                    Layout.alignment: Qt.AlignHCenter
                }

                PersonaCard {
                    id: personaCard
                    pill: pillState
                    here: win.cardHere
                    Layout.fillWidth: true
                    Layout.maximumWidth: 620
                    Layout.alignment: Qt.AlignHCenter
                    // A click on the card is a click on the pill: take the keyboard (Hyprland gives none unasked).
                    onWantKeys: {
                        root.cardKeys = true
                        win.summonHere()
                        win.takeCard()
                    }
                    onClosed: {
                        root.release()
                        input.forceActiveFocus()
                    }
                }

                // While the AI rests: what the sentence you typed nearly names on this computer (an app, a
                // word, a past ask), under the line that says the ask is kept. A press opens it.
                FoundChips {
                    id: foundChips
                    pill: pillState
                    // As wide as its chips (the input mask lets clicks beside them through), and no wider
                    // than the bar: three long labels shrink and cut themselves short.
                    Layout.fillWidth: false
                    Layout.alignment: Qt.AlignHCenter
                    Layout.maximumWidth: Math.min(Math.max(360, win.pillMax), column.width)
                }

                // Which AI, Sign in, Show sign-in: the choices under the setup line.
                SetupChips {
                    id: setupChips
                    pill: pillState
                    Layout.fillWidth: false
                    Layout.alignment: Qt.AlignHCenter
                    Layout.maximumWidth: Kit.Theme.pillMaxWidth
                }

                QueueChips {
                    id: chips
                    pill: pillState
                    // A layout fills the width by default; this one stays as wide as its chips,
                    // so the input mask lets clicks beside them through.
                    Layout.fillWidth: false
                    Layout.alignment: Qt.AlignHCenter
                    // (Never wider than the bar: several running tasks and waiting asks wrap instead.)
                    Layout.maximumWidth: Math.min(Math.max(360, win.pillMax), column.width)
                }

                // While the browser is the person's: the words that say so, Continue and Done. Under the queue's
                // chips, so that what comes and goes above it (the line, a notice, the "continue" that waits) never
                // moves it from under the pointer. It is not in the exclusive zone: that would resize the browser,
                // and move the page, at the moment the person takes it.
                WheelRow {
                    id: wheelRow
                    pill: pillState
                    // As wide as its words and chips (the input mask lets clicks beside it through); in a narrow bar
                    // its words are cut.
                    Layout.fillWidth: false
                    Layout.alignment: Qt.AlignHCenter
                    Layout.maximumWidth: Math.min(Math.max(360, win.pillMax), column.width)
                }

                // The sessions' chips, above the pill's left end (the desk's strips keep the row beside it).
                Item {
                    id: sessionRow
                    // Not sessionChips.visible: a child is only visible while its parent is, so the row
                    // would never come back once hidden.
                    visible: devState.sessions.length > 0
                    Layout.fillWidth: true
                    Layout.maximumWidth: win.pillMax
                    Layout.alignment: Qt.AlignHCenter
                    implicitHeight: sessionChips.implicitHeight
                    SessionChips {
                        id: sessionChips
                        dev: devState
                        x: 14
                        width: implicitWidth
                        height: implicitHeight
                    }
                }

                // Running apps: a chip per app. Click slides it in or out, × quits it.
                RowLayout {
                    id: appChips
                    Layout.alignment: Qt.AlignHCenter
                    Layout.fillWidth: false
                    Layout.maximumWidth: Kit.Theme.pillMaxWidth
                    visible: root.apps.length > 0
                    spacing: 6
                    Repeater {
                        model: root.apps
                        Rectangle {
                            id: chip
                            required property var modelData
                            readonly property bool shown: root.activeSpecial === "special:app-" + modelData.name
                            implicitWidth: chipRow.implicitWidth + 28
                            implicitHeight: 28
                            radius: 14
                            color: shown ? Kit.Theme.glassRaised : Kit.Theme.glassChip
                            border.width: 1
                            border.color: shown ? Kit.Theme.accent : Kit.Theme.border
                            Behavior on border.color { ColorAnimation { duration: Kit.Theme.duration(150) } }
                            MouseArea {
                                anchors.fill: parent
                                cursorShape: Qt.PointingHandCursor
                                onPressAndHold: {}     // (a long press asks for the menu: it is not a click)
                                onClicked: Hyprland.dispatch('hl.dsp.workspace.toggle_special("app-' + chip.modelData.name + '")')
                            }
                            RowLayout {
                                id: chipRow
                                anchors.centerIn: parent
                                spacing: 8
                                Text {
                                    font.family: Kit.Theme.fontFamily
                                    Layout.maximumWidth: 180
                                    text: chip.modelData.title
                                    color: chip.shown ? Kit.Theme.fg : Kit.Theme.muted
                                    font.pixelSize: Kit.Theme.smallSize
                                    textFormat: Text.PlainText
                                    elide: Text.ElideRight
                                }
                                Text {
                                    font.family: Kit.Theme.fontFamily
                                    text: "×"
                                    color: closeArea.containsMouse ? Kit.Theme.fg : Kit.Theme.muted
                                    font.pixelSize: 15
                                    MouseArea {
                                        id: closeArea
                                        anchors.fill: parent
                                        anchors.margins: -6
                                        hoverEnabled: true
                                        cursorShape: Qt.PointingHandCursor
                                        onPressAndHold: {}
                                        onClicked: Quickshell.execDetached(["bombadil-app", "close", chip.modelData.name])
                                    }
                                }
                            }
                        }
                    }
                }

                // The AI card: one row per AI with a switch, opened by a click on the stone while no turn runs.
                AiCard {
                    id: aiCard
                    pill: pillState
                    Layout.fillWidth: false
                    Layout.alignment: Qt.AlignHCenter
                }

                // The Widgets card: what each widget is set to (Keep, When needed, Off), opened by the word
                // "widgets". Open only while this pill holds the keyboard.
                WidgetsCard {
                    id: widgetsCard
                    desk: deskState
                    active: win.summoned
                    Layout.fillWidth: false
                    Layout.alignment: Qt.AlignHCenter
                }

                // The quick settings: sound, Wi-Fi, Bluetooth, the screens and power, set with no model. Open only while
                // this pill holds the keyboard.
                SettingsCard {
                    id: settingsCard
                    settings: settingsState
                    active: win.summoned
                    talking: talkState.taking
                    maxHeight: Math.max(260, modelData.height - 150)
                    onClosed: { settingsState.close(); root.release() }
                    onTypingDone: input.forceActiveFocus()
                    onShowUpdates: {
                        settingsState.close()
                        root.release()
                        // "Show" shows: toggleUpdates would put away an updates card that is already up.
                        const up = pillState.card
                        if (!(up && up.type === "list" && up.id === "updates")) pillState.toggleUpdates()
                    }
                    Layout.fillWidth: false
                    Layout.alignment: Qt.AlignHCenter
                }

                // Prompt bar
                Rectangle {
                    id: pillBox
                    Layout.fillWidth: true
                    Layout.maximumWidth: win.pillMax
                    Layout.alignment: Qt.AlignHCenter
                    implicitHeight: Kit.Theme.pillHeight
                    radius: Kit.Theme.radiusPill
                    color: Kit.Theme.glassPill
                    border.color: pillState.busy ? Kit.Theme.accent : (win.summoned ? Kit.Theme.borderActive : (pillState.face === "offline" ? Kit.Theme.badLine : Kit.Theme.border))
                    border.width: Kit.Theme.pillBorder
                    Behavior on border.color { ColorAnimation { duration: Kit.Theme.slow } }
                    TapHandler { onTapped: win.focusPill() }

                    RowLayout {
                        anchors.fill: parent; anchors.leftMargin: 12; anchors.rightMargin: 12
                        spacing: 8

                        // The stone: Bombadil's mark, in the dot's place. Its face says what the machine is
                        // doing (Kit.Stone); while a turn runs, hover turns it into Stop and a click stops
                        // it; otherwise a click opens the AI card (and another closes it).
                        Rectangle {
                            id: dotBox
                            readonly property bool stoppable: pillState.stoppable && dotHover.hovered && !win.capsule
                            property bool copySkip: true     // (Stop is a button, not words to copy)
                            implicitWidth: stoppable ? stopRow.implicitWidth + 16 : 24
                            implicitHeight: 24
                            radius: 12
                            color: stoppable ? Kit.Theme.accentSoft : "transparent"
                            Behavior on implicitWidth { NumberAnimation { duration: Kit.Theme.fast } }
                            Kit.Stone {
                                id: stone
                                objectName: "stone"
                                visible: !dotBox.stoppable
                                anchors.centerIn: parent
                                // The screen that holds the keyboard leans toward what you type.
                                face: win.summoned && pillState.face === "rest" ? "listening" : pillState.face
                                reducedMotion: Kit.Theme.reducedMotion
                            }
                            Row {
                                id: stopRow
                                visible: dotBox.stoppable
                                anchors.centerIn: parent
                                spacing: 6
                                Rectangle { width: 9; height: 9; radius: 2; color: Kit.Theme.accent; anchors.verticalCenter: parent.verticalCenter }
                                Text { font.family: Kit.Theme.fontFamily; text: "Stop"; color: Kit.Theme.accentInk; font.pixelSize: Kit.Theme.smallSize }
                            }
                            HoverHandler { id: dotHover; cursorShape: Qt.PointingHandCursor }
                            TapHandler { onTapped: pillState.stoppable ? pillState.stop() : pillState.toggleAi() }
                        }

                        // Reply on the reading panel: what the words will answer, until Enter, a press here or Esc.
                        Rectangle {
                            objectName: "toTag"
                            visible: conversation.replyTo !== null && !win.capsule
                            Layout.maximumWidth: pillBox.width * 0.4
                            implicitWidth: toRow.implicitWidth + 20
                            implicitHeight: 28
                            radius: 14
                            color: Kit.Theme.raised
                            border.width: 1
                            border.color: Kit.Theme.borderActive
                            RowLayout {
                                id: toRow
                                anchors.fill: parent; anchors.leftMargin: 10; anchors.rightMargin: 10
                                spacing: 6
                                Text {
                                    Layout.fillWidth: true
                                    font.family: Kit.Theme.fontFamily
                                    text: conversation.replyTo ? "to: " + conversation.replyTo.label : ""
                                    color: Kit.Theme.fg
                                    font.pixelSize: Kit.Theme.smallSize
                                    elide: Text.ElideRight
                                    textFormat: Text.PlainText
                                }
                                Text { font.family: Kit.Theme.fontFamily; text: "×"; color: Kit.Theme.muted; font.pixelSize: Kit.Theme.smallSize }
                            }
                            HoverHandler { cursorShape: Qt.PointingHandCursor }
                            TapHandler { onTapped: conversation.clearReply() }
                        }

                        Item {
                            visible: !win.capsule     // a full-screen window: the pill is the dot and the clock
                            Layout.fillWidth: true
                            implicitHeight: input.implicitHeight

                            TextField {
                                id: input
                                font.family: Kit.Theme.fontFamily
                                anchors.fill: parent
                                enabled: !win.capsule   // hidden in the capsule: nothing can be typed blind
                                // While a coding session waits for you, the empty pill says so ("reviewer on
                                // Bombadil: run the migration?") and Tab goes there (or to a notice that is on the
                                // line); else, while the AI rests, it says what still works and when asks run.
                                // (a take draws its own words over the field, after what was typed)
                                readOnly: win.talking
                                cursorVisible: activeFocus && !win.talking
                                placeholderText: win.talking ? ""
                                                 : pillState.face === "starting" ? "Starting"
                                                 : (!root.connected ? "Waiting for agentd…"
                                                    : (devState.line !== ""
                                                       ? devState.line + (pillState.noticeShown ? "" : "   ⇥")
                                                       : (pillState.restHint || "Ask anything")))
                                color: win.talking ? "transparent" : Kit.Theme.fg
                                placeholderTextColor: devState.line !== "" && root.connected && pillState.face !== "starting"
                                                      ? Kit.Theme.accentInk : Kit.Theme.muted
                                font.pixelSize: Kit.Theme.promptSize
                                background: null
                                focus: true
                                ContextMenu.menu: null     // a right-click opens the bar's own menu (PointerMenu.qml)
                                // The field takes the press itself, so the pill's own handler never sees it.
                                TapHandler { onTapped: win.focusPill() }
                                // Enter, and what was said when a take ends.
                                function enter(aimed) {
                                    // (a launcher word and a "!command" go to no answer: "to: …" stays for the next)
                                    const answering = pillState.exact(text) === "" && !text.trim().startsWith("!")
                                    if (pillState.sendAbout(text, conversation.extra(), aimed)) {
                                        conversation.sent(answering)
                                        text = ""
                                        // (an earlier take's words are sent while the next one is being heard)
                                        if (!talkState.taking) root.release()
                                    } else {
                                        pillState.dismissWelcome()   // Enter on nothing ends a greeting too
                                    }
                                }
                                onAccepted: {
                                    // Enter while talking ends the take; its words are sent when they are written.
                                    if (win.talking) talkState.finish()
                                    else enter()
                                }
                                onTextChanged: {
                                    if (win.summoned) idle.restart()
                                    if (text !== "") pillState.dismissWelcome()
                                    if (text !== "") pillState.closeAi()
                                    if (text !== "") pillState.closeCommands()
                                    if (text !== "") deskState.closeWidgets()
                                    if (text !== "") settingsState.close()
                                }
                                // A summon counts as worked once the input really has the keyboard.
                                onActiveFocusChanged: if (activeFocus && win.summoned) loopState.inputFocused()
                                // Tab takes the suggested name: "pass" + Tab = "passwords". In an empty
                                // pill it goes on to the rows of a list card that is up (a day's Join), else to the
                                // chips of the notice on the line (a meeting's Join), and Shift+Tab there comes back;
                                // else it walks to the next session waiting for you.
                                Keys.onTabPressed: {
                                    // While words are being said the keys stay here, so that Esc reaches the take.
                                    if (win.talking) return
                                    if (text === "" && cardHost.item && cardHost.item.shown && cardHost.item.kind === "list"
                                            && cardHost.item.focusFrom(input)) return
                                    if (text === "" && statusLine.focusNotice()) return
                                    if (text === "" && devState.sessions.length > 0) {
                                        devState.next()
                                        root.release()
                                        return
                                    }
                                    const rest = pillState.completion(text)
                                    if (rest) text = text + rest
                                }
                                // (Shift+Tab leaves typed words alone too: past them is a notice's cross, on a narrow
                                // line as well, where the chips stand under it.)
                                Keys.onBacktabPressed: event => {
                                    event.accepted = win.talking || text !== "" || statusLine.focusNotice(true)
                                }
                                // Esc puts the Widgets card away first, whatever is running: it is the card on top, and
                                // it can be open while a turn works (a launcher word does not wait for a turn), so the
                                // first Esc closes it and a second one stops the turn. A Reply's "to: …" and then the
                                // reading panel go before anything is stopped. Then it stops a running turn or a
                                // sign-in; otherwise it puts the AI card away, clears, then puts the line, the picture
                                // and the drawer away. Closing a card gives the keyboard back.
                                Keys.onEscapePressed: {
                                    // Words being said go first: Esc throws them away and nothing else. A card that
                                    // the next Esc puts away keeps the keyboard for it (not one that Esc only reaches
                                    // after stopping a turn).
                                    if (talkState.taking && talkState.cancel()) {
                                        const under = widgetsCard.shown || settingsCard.shown || loopState.cardOpen || conversation.open
                                                      || pillState.modelCardUp
                                                      || (!pillState.stoppable && (pillState.aiOpen || !!pillState.card))
                                                      || pillState.commandsUp
                                        if (text === "" && !under) root.release()
                                    }
                                    else if (widgetsCard.shown) { deskState.closeWidgets(); root.release() }
                                    else if (settingsCard.shown) { settingsState.close(); root.release() }
                                    // A Noticed card a click kept up goes next; what was typed stays. (The loop also counts
                                    // the presses of Esc that put nothing away.)
                                    else if (loopState.esc()) { if (text === "") root.release() }
                                    // So does the card opened for the model: it can be up while a turn works, and Esc
                                    // must not stop the turn to put it away.
                                    else if (pillState.modelCardUp) { pillState.closeAi(); root.release() }
                                    // And the list of commands: it is for reading, and a turn may be working meanwhile.
                                    else if (pillState.commandsUp) { pillState.closeCommands(); root.release() }
                                    // "to: …" goes, then the reading panel: it closes before anything is stopped.
                                    else if (conversation.replyTo !== null) conversation.clearReply()
                                    else if (conversation.open) { conversation.close(); root.release() }
                                    else if (pillState.stoppable) pillState.onEsc()
                                    else if (pillState.aiOpen) { pillState.closeAi(); root.release() }
                                    else if (text !== "") text = ""
                                    // With nothing else to put away, Esc stops the speech model's download.
                                    else if (talkState.state === "getting") { talkState.cancel(); root.release() }
                                    else { pillState.dismiss(); pillState.dismissWelcome(); pillState.closeDetails(); root.release() }
                                }
                            }

                            // What is being said, in grey after what was typed. It keeps its newest end in view.
                            Item {
                                objectName: "talkWords"
                                property bool copySkip: true
                                visible: win.talking && !win.capsule
                                anchors.fill: parent
                                anchors.leftMargin: input.leftPadding
                                clip: true
                                Row {
                                    anchors.verticalCenter: parent.verticalCenter
                                    x: Math.min(0, parent.width - width)
                                    spacing: 6
                                    Text { visible: input.text !== ""; text: input.text; font: input.font; color: Kit.Theme.fg; textFormat: Text.PlainText }
                                    Text {
                                        objectName: "talkHeard"
                                        text: talkState.words !== "" ? talkState.words
                                              : (talkState.listening && input.text === "" ? "Say it" : "…")
                                        font: input.font
                                        color: talkState.words !== "" ? Kit.Theme.muted : Kit.Theme.faint
                                        textFormat: Text.PlainText
                                    }
                                }
                            }

                            // The rest of a name Tab would complete, drawn after what was typed.
                            Row {
                                property bool copySkip: true    // (not words to copy: a guess, drawn after the typed ones)
                                x: input.leftPadding
                                anchors.verticalCenter: parent.verticalCenter
                                visible: input.text !== "" && ghost.text !== "" && !win.talking
                                Text { text: input.text; font: input.font; color: "transparent"; textFormat: Text.PlainText }
                                Text { id: ghost; text: pillState.completion(input.text); font: input.font; color: Kit.Theme.faint; textFormat: Text.PlainText }
                            }
                        }

                        // Talk instead of typing (TalkState.qml): press and hold while you speak, or press once and
                        // again. White while it listens, with a ring as wide as your voice.
                        MicButton {
                            id: micButton
                            talk: talkState
                            visible: talkState.ready && !win.capsule
                        }

                        // An exact launcher word: say it opens here, without the model.
                        Text {
                            id: launcherHint
                            font.family: Kit.Theme.fontFamily
                            readonly property string target: pillState.exact(input.text)
                            property string copyText: ""
                            visible: target !== "" && !win.capsule
                            text: "↵ " + target
                            color: Kit.Theme.muted
                            font.pixelSize: Kit.Theme.captionSize
                        }

                        // Which model answers (ModelChip.qml). Not beside a launcher word's "↵" hint: the field
                        // needs the room.
                        ModelChip {
                            id: modelChip
                            pill: pillState
                            wide: win.pillMax >= 480
                            visible: !win.capsule && root.connected && pillState.modelName !== "" && launcherHint.target === ""
                        }

                        // Everything that can be typed, on a card. Only beside an empty field: with words in it the
                        // room is theirs.
                        Rectangle {
                            objectName: "commandsButton"
                            property bool copySkip: true     // (a button: its mark is not words to copy)
                            visible: !win.capsule && root.connected && input.text === "" && win.pillMax >= 360
                            implicitWidth: 24
                            implicitHeight: 24
                            radius: 12
                            color: pillState.commandsUp ? Kit.Theme.raised : "transparent"
                            border.width: 1
                            border.color: commandsHover.hovered ? Kit.Theme.borderActive : Kit.Theme.borderStrong
                            Accessible.role: Accessible.Button
                            Accessible.name: "What you can type"
                            Text {
                                anchors.centerIn: parent
                                text: "?"
                                textFormat: Text.PlainText
                                font.family: Kit.Theme.fontFamily
                                font.pixelSize: Kit.Theme.smallSize
                                font.weight: Font.DemiBold
                                color: pillState.commandsUp || commandsHover.hovered ? Kit.Theme.fg : Kit.Theme.muted
                            }
                            HoverHandler { id: commandsHover; cursorShape: Qt.PointingHandCursor }
                            // No grab of its own, so the pill's handler gets the tap too and takes the keyboard: Esc
                            // and typing put the card away.
                            TapHandler {
                                onTapped: {
                                    if (!pillState.commandsUp) { deskState.closeWidgets(); loopState.closeCard(); settingsState.close() }
                                    pillState.toggleCommands()
                                }
                            }
                        }

                        // A click: the quick settings, with what is waiting to be updated. Nothing pops up by itself. (Not
                        // beside a full-screen window: cards wait there, and this one would appear long after its click.)
                        Text {
                            id: clock
                            property string copyText: ""     // (a right-click here is on the pill: its field's menu)
                            HoverHandler { enabled: !win.capsule; cursorShape: Qt.PointingHandCursor }
                            // (The press is the clock's alone: the pill's own handler would take the keyboard again
                            // as this puts the card away.)
                            TapHandler { enabled: !win.capsule; gesturePolicy: TapHandler.ReleaseWithinBounds; onTapped: root.clockPressed() }
                            font.family: Kit.Theme.fontFamily
                            text: Qt.formatTime(new Date(), "HH:mm"); color: Kit.Theme.muted; font.pixelSize: Kit.Theme.smallSize
                            Timer { interval: 30000; running: true; repeat: true; onTriggered: clock.text = Qt.formatTime(new Date(), "HH:mm") }
                        }
                    }
                }
            }

            // A session's last few lines, over its chip while the pointer rests there (SessionPeek.qml). Not in the
            // column: showing them moves nothing.
            SessionPeek {
                id: sessionPeek
                dev: devState
                chips: sessionChips
                row: sessionRow
                stack: column
            }

            // The "noticed" chip beside the pill and the card that rises from it. Each is empty
            // while hidden, so the mask above takes no room for it.
            NoticedChip {
                id: noticedChip
                loop: loopState
                screenName: modelData.name
                pillRight: column.x + pillBox.x + pillBox.width
                pillHeight: pillBox.height
                columnHeight: column.height
                windowWidth: win.width - win.panelTaken
                quiet: win.capsule
                // Past the desk's strips on this side of the pill, when there are any.
                taken: stripsRight.shown ? stripsRight.width + 12 : 0
                // A click keeps the card up, and the pill takes the keyboard so Esc can put it away. One card over
                // the pill at a time.
                onClicked: {
                    if (loopState.kept) {
                        pillState.closeAi()
                        deskState.closeWidgets()
                        settingsState.close()
                        win.focusPill()    // (the keys may be in a card's box, which goes with its card)
                    } else if (win.summoned) root.release()
                }
            }
            NoticedCard {
                id: noticedCard
                loop: loopState
                chip: noticedChip
                screenName: modelData.name
            }

            // A right-click (a long press on a touchscreen) anywhere the bar takes presses: the words there, and
            // what to do with them. Left presses go on to what is under this.
            // (A handler inside the MouseArea would make Qt give it the left presses too: it has an item of its own.)
            MouseArea {
                anchors.fill: parent
                z: 90
                acceptedButtons: Qt.RightButton
                onClicked: mouse => win.menuAt(mouse.x, mouse.y)
            }
            Item {
                anchors.fill: parent
                z: 90
                TapHandler {
                    acceptedDevices: PointerDevice.TouchScreen
                    onLongPressed: win.menuAt(point.position.x, point.position.y, true)
                }
            }
            PointerMenu {
                id: pointerMenu
                z: 100
                copier: clipboard
                onClosed: how => win.menuClosed(how)
                onPicked: row => win.menuAction(row.action)
                onMoved: (x, y) => win.menuAt(x, y)
                onUsed: if (idle.running) idle.restart()
                // A finished line does not fade from under the menu that is copying it.
                onOpenChanged: {
                    pillState.hovers = Math.max(0, pillState.hovers + (open ? 1 : -1))
                    if (!open) pillState.menuOnCard = false     // (the keys are back in the field by then)
                }
            }

            // Where this bar's parts are, in the screen's pixels, once the layout settles and again
            // when it moves, and whenever agentd has just been met (it has heard nothing yet).
            readonly property string rectsKey: [statusLine, chips, pillBox, noticedChip, noticedCard]
                .map(it => [it.visible, it.x, it.y, it.width, it.height].join(",")).join("|") + "|" + column.x + "," + column.y + "," + win.height
            onRectsKeyChanged: rectsTimer.restart()
            function reportRects() {
                loopState.reportRects(modelData.name, modelData.width, modelData.height, modelData.height - win.height,
                    [["statusLine", statusLine], ["chips", chips], ["pillBox", pillBox],
                     ["noticedChip", noticedChip], ["noticedCard", noticedCard]])
            }
            Timer { id: rectsTimer; interval: 250; onTriggered: win.reportRects() }
            Connections { target: loopState; function onAnnounce() { win.reportRects() } }
        }
    }
}
