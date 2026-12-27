import QtQuick

// What the quick settings card shows and asks (SettingsCard.qml). agentd reads and sets the machine (controls.py), and
// nothing is read while the card is down: the parts of the section that is up are asked for when it opens and every
// few seconds after, so a cable pulled out or a key pressed on the keyboard shows. A change is shown at once and the
// answer says what became of it.
// Plain QtQuick with no Quickshell types, so tests can drive it offscreen.
QtObject {
    id: state

    property bool open: false
    property string section: "quick"     // quick, wifi, sound, display or power

    // The parts, as agentd last said them; null or [] until it has. (The screens and the updates are null until it has:
    // none of either is something the card says.)
    property var wifi: null
    property var bluetooth: null
    property var volume: null
    property var mic: null
    property var sinks: []
    property var sources: []
    property var brightness: null
    property var screens: null
    property var battery: null
    property var profile: null
    property var lid: null
    property var idle: null
    property var updates: null           // "" when none wait

    property string note: ""             // why the last change did not take
    property string joining: ""          // the network being joined
    property string askFor: ""           // the network whose password is wanted
    property Item box: null              // the password box that last had the keys
    readonly property bool typing: box !== null && box.activeFocus       // ... and whether it has them now
    property bool scanning: false
    property string armed: ""            // "restart" or "shutdown" after a first press
    property bool asked: false           // a get is on its way: the next tick waits for it
    property bool stale: false           // a change was made while it was: its answer is from before the change
    property var inflight: ({})          // key -> sets sent and not yet answered, so an old answer does not move a slider

    signal outgoing(var msg)
    signal requested()                   // a word opened the card: the pill takes the keyboard
    signal done()                        // the card did something that takes the keyboard elsewhere

    function show(name) {
        const known = ["quick", "wifi", "sound", "display", "power"].indexOf(name) >= 0
        section = known ? name : "quick"
        note = ""
        askFor = ""
        armed = ""
        open = true
        refresh(section === "wifi")
    }
    function close() {
        open = false
        askFor = ""
        armed = ""
        note = ""
        joining = ""
        scanning = false
        asked = false
        stale = false
        inflight = ({})
    }
    // agentd went away, or was not there to hear: nothing asked or sent before now will be answered.
    function lost() {
        inflight = ({})
        joining = ""
        asked = false
        scanning = false
        stale = false
    }
    function toggle() { if (open) close(); else show("quick") }

    function go(name) { if (name !== section) show(name) }

    function refresh(scan) {
        if (!open) return
        asked = true
        if (scan === true) scanning = true
        outgoing({ type: "settings", op: "get", section: section, scan: scan === true })
        _unanswered.restart()
    }

    function set(key, value, screen) {
        note = ""
        armed = ""
        if (asked) stale = true
        const counts = Object.assign({}, inflight)
        counts[key] = (counts[key] || 0) + 1
        inflight = counts
        _show(key, value)
        const msg = { type: "settings", op: "set", key: key, value: value, section: section }
        if (screen) msg.screen = screen
        outgoing(msg)
    }

    // What the card draws before the answer, for what a hand is on: a slider or a switch must not spring back.
    function _show(key, value) {
        if (key === "volume" && volume) volume = Object.assign({}, volume, { value: value, muted: value > 0 ? false : volume.muted })
        else if (key === "mic-volume" && mic) mic = Object.assign({}, mic, { value: value })
        else if (key === "brightness" && brightness) brightness = Object.assign({}, brightness, { value: value })
        else if (key === "mute" && volume) volume = Object.assign({}, volume, { muted: value === true })
        else if (key === "mic-mute" && mic) mic = Object.assign({}, mic, { muted: value === true })
        else if (key === "wifi" && wifi) wifi = Object.assign({}, wifi, { on: value === true })
        else if (key === "bluetooth" && bluetooth) bluetooth = Object.assign({}, bluetooth, { on: value === true })
    }

    function connect(ssid, password) {
        note = ""
        joining = ssid
        const msg = { type: "settings", op: "connect", ssid: ssid, section: section }
        if (password) msg.password = password
        outgoing(msg)
    }
    function askPassword(ssid) { note = ""; askFor = ssid }
    function disconnect() { note = ""; outgoing({ type: "settings", op: "disconnect", section: section }) }
    function forget(ssid) { note = ""; outgoing({ type: "settings", op: "forget", ssid: ssid, section: section }) }
    // The card stays until the answer: one that did not open says why.
    function terminal() { note = ""; outgoing({ type: "settings", op: "terminal", section: section }) }

    // Lock, Sleep and the two that end things. Restart and Shut down take a second press.
    function power(action) {
        if ((action === "restart" || action === "shutdown") && armed !== action) {
            armed = action
            _disarm.restart()
            return
        }
        outgoing({ type: "local", action: action })
        close()
        done()
    }
    function devices() { outgoing({ type: "local", action: "bluetooth" }); close(); done() }

    function handle(ev) {
        if (ev.type !== "settings") return
        if (ev.op === "open") {
            show(ev.section)
            requested()
            return
        }
        if (ev.op !== "state") return
        // The answer to a get sent before a change would put the old value back: it is dropped, and the next tick asks.
        if (stale && ev.did === undefined) {
            stale = false
            asked = false
            scanning = false
            return
        }
        const counts = Object.assign({}, inflight)
        if (ev.did !== undefined && counts[ev.did]) {
            counts[ev.did] -= 1
            inflight = counts
        }
        // A slider whose own sets are still out keeps what the hand set.
        const held = k => (counts[k] || 0) > 0
        // A box being typed in stays until the person is done with it: taken away by a radio that goes off or a read
        // that fails, it would hand the rest of the password to the pill.
        const gone = ev.wifi !== undefined && (ev.wifi.available === false || !ev.wifi.on)
        if (gone && askFor !== "" && ev.did === undefined) {
            if (ev.wifi.available !== false) note = "Wi-Fi is off. Esc closes the box."
        } else if (ev.wifi !== undefined && !held("wifi")) {
            // Keep the list as it was where the answer has none, and while a password is being typed: a list that sorts
            // itself again would take the box out from under the hand. Set once: a list in a new order for a moment
            // would do the same.
            const was = wifi
            const keep = was && was.networks !== undefined
                         && (ev.wifi.networks === undefined && section === "wifi" || askFor !== "")
            wifi = keep ? Object.assign({}, ev.wifi, { networks: was.networks }) : ev.wifi
            // No box once the Wi-Fi is off: it would hold the old list when it comes on again.
            if (!ev.wifi.on) askFor = ""
        }
        if (ev.bluetooth !== undefined && !held("bluetooth")) bluetooth = ev.bluetooth
        if (ev.volume !== undefined && !held("volume") && !held("mute")) volume = ev.volume
        if (ev.mic !== undefined && !held("mic-volume") && !held("mic-mute")) mic = ev.mic
        if (ev.sinks !== undefined) sinks = ev.sinks
        if (ev.sources !== undefined) sources = ev.sources
        if (ev.brightness !== undefined && !held("brightness")) brightness = ev.brightness
        if (ev.screens !== undefined) screens = ev.screens
        if (ev.battery !== undefined) battery = ev.battery
        if (ev.profile !== undefined) profile = ev.profile
        if (ev.lid !== undefined) lid = ev.lid
        if (ev.idle !== undefined) idle = ev.idle
        if (ev.updates !== undefined) updates = ev.updates
        if (ev.did === undefined) {
            asked = false
            scanning = false
            return
        }
        note = ev.ok ? "" : (ev.text || "That did not work.")
        if (ev.did === "connect") {
            // Another network's answer leaves the box being typed in, and the one being joined, alone.
            if (joining === ev.ssid) joining = ""
            if (ev.ok) {
                if (askFor === ev.ssid) askFor = ""
                refresh(false)
            } else if (ev.need_password && section === "wifi" && (askFor === "" || askFor === ev.ssid)) askFor = ev.ssid || ""
        } else if (ev.did === "disconnect" || ev.did === "forget") refresh(false)
        else if (ev.did === "terminal" && ev.ok && open) {
            close()
            done()
        }
    }

    // Only while the card is up. A scan is slow, so it is asked for once and not again with every tick.
    property Timer _poll: Timer {
        interval: 3000
        repeat: true
        running: state.open
        onTriggered: if (!state.asked) state.refresh(false)
    }
    // An answer that never came (agentd restarted) must not stop the asking.
    property Timer _unanswered: Timer {
        interval: 20000
        onTriggered: { state.asked = false; state.scanning = false }
    }
    property Timer _disarm: Timer {
        interval: 4000
        onTriggered: state.armed = ""
    }
}
