pragma Singleton
import QtQuick
import QtQuick.Templates as T

// What a right-click, or a long press on a touchscreen, means at a spot: the words there and what can be done
// with them. The bar's menu (shell/PointerMenu.qml) and every app's (AppWindow) ask here, so copying works the
// same everywhere and nothing has to be selected first.
//
// Words are found by themselves: the text of whatever is under the pointer. An item says more by declaring any of:
//   copyActions  [{label, text}]  its own rows, in place of the plain "Copy" (the line: "Copy answer")
//   copyGroup    "Copy card"      a row that copies every word under the item
//   copyText     "the words"      what its words are, where it draws a cut or made-up version of them
//   copySkip     true             nothing under it is offered (the recovery key)
//   secretText   true             its words are a secret: left out of a copyGroup, and copied as one
QtObject {
    // A popup of an app stands above the window's own handlers, so the kit's Popup and Dialog say here that they
    // were pressed, and AppWindow opens its menu for them. `under` is the popup's own item; x and y are in it.
    signal popupPressed()
    signal popupAsked(Item under, real x, real y)

    // The rows of a menu at (x, y) of `root`: [{label, text, secret, edit, target}]. A row with `edit`
    // ("cut", "copy", "paste" or "selectAll") acts on the field `target`; any other copies `text`.
    // `fields` false leaves the fields of Qt's controls to the menu they have of their own.
    function rows(root, x, y, fields) {
        const path = _at(root, x, y) || []
        if (path.length === 0 || path.some(i => i.copySkip === true))
            return []
        const secret = path.some(i => i.secretText === true)
        const leaf = path[0]
        if (fields === false && _field(leaf) && leaf.placeholderText !== undefined)
            return []
        if (_field(leaf) && leaf.readOnly === false)
            return _editRows(leaf, secret)
        const out = []
        const add = (label, text, hidden) => {
            if (text && !out.some(r => r.text === text))
                out.push({ label: label, text: text, secret: hidden === undefined ? secret : !!hidden })
        }
        const owner = path.find(i => i.copyActions !== undefined && i.copyActions !== null)
        const own = owner ? Array.from(owner.copyActions).filter(a => a && a.text) : []
        // The words under the pointer come first, unless they are what one of the item's own rows copies.
        if (!path.some(i => _button(i))) {
            const selected = _field(leaf) ? _lines(leaf.selectedText) : ""
            const words = selected || _words(leaf)
            if (!own.some(a => String(a.text) === words))
                add(own.length > 0 ? "Copy this" : "Copy", words)
        }
        for (const a of own)
            add(a.label, String(a.text), secret || a.secret === true)
        const group = path.find(i => typeof i.copyGroup === "string" && i.copyGroup !== "")
        if (group)
            add(group.copyGroup, _gather(group), false)     // (the gathered words leave the secrets out)
        return out
    }

    // A button or a clickable area at (x, y): it would be clicked as well when a finger that long-pressed it lifts.
    function onButton(item, x, y) {
        if (!_shown(item) || !item.enabled)
            return false
        const inside = x >= 0 && y >= 0 && x < item.width && y < item.height
        if (item.clip && !inside)
            return false
        if (inside && (item instanceof T.AbstractButton
                       || (item instanceof MouseArea && (item.acceptedButtons & Qt.LeftButton))))
            return true
        return _children(item).some(c => {
            const p = item.mapToItem(c, x, y)
            return onButton(c, p.x, p.y)
        })
    }

    // Every word under an item, as its copyGroup row would copy them: for Ctrl+C on a selected row.
    function words(item) { return item ? _gather(item) : "" }

    // The first words of a row's text, on one line, for the menu to show what it would copy.
    function preview(text) {
        const one = String(text || "").replace(/\s+/g, " ").trim()
        return one.length > 40 ? one.slice(0, 39) + "…" : one
    }

    // ---- what is under the pointer ----

    // The path from the topmost item at (x, y) that has something to offer, up to `item`; null where there is
    // nothing; and an empty list where something drawn there hides what lies under it.
    function _at(item, x, y) {
        if (!_shown(item))
            return null
        const inside = x >= 0 && y >= 0 && x < item.width && y < item.height
        if (item.clip && !inside)
            return null
        let hidden = false
        // What lies on a field a person types in (its placeholder) is the field's.
        for (const child of _field(item) && item.readOnly === false ? [] : _children(item)) {
            const p = item.mapToItem(child, x, y)
            const path = _at(child, p.x, p.y)
            if (!path)
                continue
            if (path.length === 0) {     // nothing under it is seen: what is left is the item itself
                hidden = true
                break
            }
            path.push(item)
            return path
        }
        if (inside && _matters(item))
            return [item]
        return hidden || (inside && _covers(item)) ? [] : null
    }

    // Something a person cannot see through: an opaque box (a cover, a toast), or what is marked copySkip.
    function _covers(item) {
        if (item.copySkip === true)
            return true
        return item.radius !== undefined && item.color !== undefined && item.color.a >= 0.95 && !item.gradient
    }

    // Topmost first: the highest z, and of those the last one drawn.
    function _children(item) {
        const list = []
        for (let i = 0; i < item.children.length; i++)
            list.push({ item: item.children[i], at: i })
        list.sort((a, b) => (b.item.z - a.item.z) || (b.at - a.at))
        return list.map(e => e.item)
    }

    function _shown(item) { return item.visible && item.opacity > 0.01 }
    // A TextInput or a TextEdit.
    function _field(item) { return item.selectedText !== undefined && item.cursorPosition !== undefined }
    function _password(item) { return item.echoMode !== undefined && item.echoMode !== 0 }   // 0 is Normal
    // A button (not a row that is one): its label is not something to copy.
    function _button(item) { return item instanceof T.AbstractButton && !(item instanceof T.ItemDelegate) }
    function _matters(item) {
        return _field(item) || _words(item) !== "" || item.copyActions !== undefined || item.copyGroup !== undefined
    }

    // An item's words, or "" when it has none worth copying.
    function _words(item) {
        if (_password(item))
            return ""
        let text = ""
        if (typeof item.copyText === "string") {
            text = item.copyText
        } else if (typeof item.text === "string" && item.contentWidth !== undefined) {
            if (typeof item.getText === "function")
                text = _lines(item.getText(0, item.length))
            else
                text = _plain(item)
        }
        // A close mark, a tick or an arrow on its own is not words.
        return text.replace(/[\s×✓✔✗✕•●○…⇥↵→←↑↓‹›·|\-–—+*]/g, "") === "" ? "" : text
    }

    // Text.PlainText is 0 and Text.MarkdownText is 3 (copied as written); the others may carry markup.
    function _plain(item) {
        const s = item.text
        if (item.textFormat === 0 || item.textFormat === 3 || !/<\/?[a-z][^>]*>/i.test(s))
            return s
        return s.replace(/<br\s*\/?>|<\/p>/gi, "\n").replace(/<[^>]*>/g, "").replace(/&lt;/g, "<")
                .replace(/&gt;/g, ">").replace(/&quot;/g, "\"").replace(/&amp;/g, "&")
    }

    // A rich document's paragraph and line marks, as ordinary line breaks.
    function _lines(s) { return String(s || "").replace(/[\u2028\u2029]/g, "\n") }

    // Every word under `group`, top to bottom, the parts of one row apart by a tab.
    function _gather(group) {
        const found = []
        const walk = item => {
            if (!_shown(item) || item.copySkip === true || item.secretText === true || _button(item))
                return
            const words = _words(item)
            if (words !== "") {
                const p = item.mapToItem(group, 0, 0)
                found.push({ x: p.x, y: p.y + item.height / 2, h: item.height, words: words })
                return
            }
            for (let i = 0; i < item.children.length; i++)
                walk(item.children[i])
        }
        walk(group)
        found.sort((a, b) => a.y - b.y)
        const lines = []
        let line = []
        for (const f of found) {
            if (line.length > 0 && f.y - line[0].y > Math.min(f.h, line[0].h) / 2) {
                lines.push(line)
                line = []
            }
            line.push(f)
        }
        if (line.length > 0)
            lines.push(line)
        return lines.map(l => l.sort((a, b) => a.x - b.x).map(f => f.words).join("\t")).join("\n")
    }

    // ---- a field ----

    function _editRows(field, secret) {
        const rows = []
        const selected = _lines(field.selectedText)
        const hidden = _password(field)
        if (selected && !hidden) {
            rows.push({ label: "Cut", edit: "cut", target: field, text: selected, secret: secret })
            rows.push({ label: "Copy", edit: "copy", target: field, text: selected, secret: secret })
        }
        rows.push({ label: "Paste", edit: "paste", target: field, text: "" })
        if (field.length > 0) {
            if (!selected && !hidden)
                rows.push({ label: "Copy all", edit: "copy", target: field, secret: secret,
                            text: _lines(field.getText(0, field.length)) })
            rows.push({ label: "Select all", edit: "selectAll", target: field, text: "" })
        }
        return rows
    }
}
