import QtQuick
import Quickshell.Io

// Puts words on the clipboard with wl-copy, which needs no keyboard focus, so a row in the menu works whether
// or not the bar has the keys, and which goes on holding the words after the bar has moved on. The words go in
// on stdin, so a secret is never an argument another process could read, and a secret is marked as one.
Item {
    id: copier
    property var waiting: []
    function copy(text, secret) {
        waiting.push({ text: String(text), secret: secret === true })
        _next()
    }
    function _next() {
        if (proc.running || waiting.length === 0) return
        const job = waiting.shift()
        proc.words = job.text
        proc.command = ["wl-copy", "--type", "text/plain;charset=utf-8"].concat(job.secret ? ["--sensitive"] : [])
        proc.stdinEnabled = true
        proc.running = true
    }
    Process {
        id: proc
        property string words: ""
        onStarted: {
            write(words)
            words = ""
            stdinEnabled = false     // closes it: wl-copy takes what it was given
        }
        onExited: copier._next()
    }
}
