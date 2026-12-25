import QtQuick

// A wait that matters to a person, in real time: how long the pill keeps the keyboard, how long a Send that has just
// come up refuses a press, how long a level stays to be read.
//
//   Wait { wait: 20000; running: win.summoned; onOver: root.release() }
//
// A plain Timer goes by Qt's clock for animations, which counts a frame as one refresh of the screen however long it
// took. After slow frames (a virtual machine, a computer with no graphics driver, a screen that was off) that clock is
// behind, and when the last animation ends every running Timer jumps forward by the difference at once: the pill's
// 20 seconds were over 2 seconds after a tap. This one looks at the time when it rings and waits for the rest. (Qt has
// a driver that goes by the time, QSG_USE_SIMPLE_ANIMATION_DRIVER, but with it every window of the bar is drawn again
// for each frame of any animation, the full-screen wallpaper included: docs/IDLE-COST.md.)
//
// `wait` takes the place of `interval`, and `over` of `triggered`. Everything else is the Timer's: `running`,
// `restart()` and `stop()`, and a new `wait` begins the wait again, as a new `interval` does. For one wait, not for
// `repeat`. Plain QtQuick, so tests can drive it offscreen.
Timer {
    id: timer

    property int wait: 1000          // ms
    signal over()

    property real _began: 0          // when this wait began; 0 while nothing runs
    property int _rest: 0            // what was left when it rang too early; 0 for a wait that has not

    interval: _rest > 0 ? _rest : wait
    onWaitChanged: { _rest = 0; if (running) _began = Date.now() }
    onRunningChanged: {
        if (!running) { _began = 0; _rest = 0 }
        else if (_began === 0) _began = Date.now()
    }
    onTriggered: {
        const began = Math.min(_began, Date.now())   // (somebody may have put the computer's clock back)
        const left = wait - (Date.now() - began)
        if (left <= 20) { over(); return }
        restart()
        _began = began
        _rest = left
    }
}
