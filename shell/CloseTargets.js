.pragma library

// Which windows get an × drawn on them, and where. No state and no compositor, so it is tested by itself
// (tests/test_close_buttons.py). The windows are Hyprland's `j/clients` entries and the monitors its `j/monitors`.

var SIZE = 40            // the square that takes the tap (a fingertip), at the window's top right
var INSET = 2

// Windows with no close of their own and nothing of theirs in that corner: terminals and the viewers of coding
// sessions. A window that draws its own (Files, the browser), the apps made on this machine (their header's buttons
// sit there) and the drawers that are only put away are left alone.
var TERMINALS = ["foot", "footclient", "bombadil-terminal", "kitty", "Alacritty", "alacritty"]

function isTerminal(cls) {
    return TERMINALS.indexOf(cls) >= 0
}

function wanted(cls) {
    return isTerminal(cls) || cls.indexOf("bombadil-session-") === 0
}

function overlaps(a, b) {
    return a.x < b.x + b.w && b.x < a.x + a.w && a.y < b.y + b.h && b.y < a.y + a.h
}

// The reading panel lies down the right of one screen, on a narrow one over the windows: no × shows through it.
// `panel` is {screen, left} in that screen's own pixels, or null.
function uncovered(list, panel) {
    if (!panel) return list
    return list.filter(function (t) { return t.monitor !== panel.screen || t.x + SIZE <= panel.left })
}

function rectOf(o) {
    return { x: o.at[0], y: o.at[1], w: o.size[0], h: o.size[1] }
}

// Whether window `o` is drawn over window `w`: pinned over floating over tiled, and between two floating windows
// the one used last (Hyprland says no more about their order).
function above(o, w) {
    if (!!o.pinned !== !!w.pinned) return !!o.pinned
    if (!!o.floating !== !!w.floating) return !!o.floating
    return !!o.floating && o.focusHistoryID < w.focusHistoryID
}

var READ_MS = 600        // a second tap sooner than this is the same gesture, not an answer

// Whether a tap on the × of `spot` is meant. `last` is the tap before it ({address, monitor, x, y, at}); `askedAt` is
// when this × began asking, or 0 when it is not. A double tap must not answer its own question, nor reach the × of a
// window that slid into the place of the one just closed.
function meant(spot, now, last, askedAt) {
    if (askedAt && now - askedAt < READ_MS) return false
    if (now - last.at >= READ_MS || last.address === spot.address) return true
    return last.monitor !== spot.monitor || Math.abs(last.x - spot.x) >= SIZE || Math.abs(last.y - spot.y) >= SIZE
}

// Of those, the ones the bar can draw now: a terminal's × needs agentd, which asks before it takes work.
function offered(list, connected) {
    return list.filter(function (t) { return connected || !isTerminal(t.cls) })
}

// One {address, monitor, x, y, cls} for each × to draw: x and y are the corner of its square on that monitor.
function targets(clients, monitors) {
    var out = []
    for (var i = 0; i < monitors.length; i++) {
        var m = monitors[i]
        if (!m || !m.activeWorkspace) continue
        var special = m.specialWorkspace && m.specialWorkspace.name ? m.specialWorkspace.name : ""
        var shown = []
        for (var j = 0; j < clients.length; j++) {
            var c = clients[j]
            if (!c || !c.at || !c.size || !c.workspace || c.mapped === false || c.hidden === true || c.monitor !== m.id)
                continue
            if (c.workspace.name === special || c.workspace.id === m.activeWorkspace.id) shown.push(c)
        }
        // A drawer that is out covers the workspace under it, so only the windows in it take one.
        var front = shown.filter(function (c) { return special === "" || c.workspace.name === special })
        // A pinned window is drawn over a drawer too, so it takes a corner there as any window on top does.
        var over = front.concat(shown.filter(function (c) { return c.pinned && front.indexOf(c) < 0 }))
        // A fullscreen window hides the rest; the × comes back when it leaves. A maximized one hides all but itself.
        if (front.some(function (c) { return c.fullscreen === 2 || c.fullscreen === 3 })) continue
        var big = front.filter(function (c) { return c.fullscreen === 1 })
        var candidates = big.length > 0 ? big : front
        for (var k = 0; k < candidates.length; k++) {
            var w = candidates[k]
            var cls = String(w["class"] || w.initialClass || "")
            if (!wanted(cls) || w.size[0] < SIZE + INSET || w.size[1] < SIZE + INSET) continue
            var spot = { x: w.at[0] + w.size[0] - SIZE - INSET, y: w.at[1] + INSET, w: SIZE, h: SIZE }
            var covered = over.some(function (o) {
                return o !== w && above(o, w) && overlaps(spot, rectOf(o))
            })
            if (covered) continue
            out.push({ address: String(w.address), monitor: m.name, x: spot.x - (m.x || 0), y: spot.y - (m.y || 0),
                       cls: cls })
        }
    }
    return out
}
