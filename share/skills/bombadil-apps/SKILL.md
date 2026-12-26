---
name: bombadil-apps
description: Build native apps for the Bombadil user on the spot with QML and the Bombadil kit (real windows that slide in, no web servers or ports). Use whenever the user asks for an app, tool, viewer, dashboard, manager, tracker, monitor, editor or any other visual interface, or asks to change one.
---

# Building Bombadil apps

On Bombadil, anything the user wants to *see or use* becomes a native app: a QML file
using the Bombadil kit, created with the `create_app` tool of the `bombadil-os` MCP
server. It opens as a real window that slides in over the desktop within a second. Never
build a web page, a local server, a port, an Electron app or a terminal UI for this.

## Where things are

The kit is the QML module `Bombadil`, in `/usr/share/bombadil/share/qml/Bombadil/`. `import
Bombadil` in `main.qml` finds it; there is nothing to install, copy or search for, and you
do not need to read its QML files: `references/components.md` documents every component,
property and signal. This skill is in `/usr/share/bombadil/share/skills/bombadil-apps/`
(also `~/.claude/skills/bombadil-apps` and `~/.agents/skills/bombadil-apps`). Never
`find /` or `grep -r` the disk for `Theme.qml` or any other kit file.

## The loop

1. Pick the closest pattern below. For a complete app, read the example folders next to
   this file, `examples/password-manager/` and `examples/memory/` (or call
   `app_guide("password-manager")` / `app_guide("memory")`).
2. Write `main.qml` rooted at `AppWindow`, composed from kit components and native
   bindings. Add `app.py` only for something the bindings cannot do.
3. Call `create_app(title, qml)`. It writes `~/Apps/<name>/`, loads the app offscreen,
   and returns `ok`, errors with `file:line`, `console.log` output and a **screenshot**.
4. `ok: false` → fix exactly what the errors name and call `create_app` again with the
   whole file. `ok: true` → look at the screenshot like a designer (clipped text, empty
   areas, misalignment, unreadable contrast, placeholder data) and fix what you see.
5. Tell the user in one short line what you built. It is already on screen.

To change an app later, call `create_app` again with the same title: it hot reloads in
place and keeps the app's saved state. `list_apps`, `open_app`, `show_app`, `hide_app`,
`close_app`, `check_app` and `app_status` manage what exists.

## Skeleton

```qml
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import Bombadil

AppWindow {
    id: win
    title: "Reading List"
    icon: "list"
    width: 760; height: 560

    Store { id: store; property var books: [] }     // saved across runs

    RowLayout {
        Layout.fillWidth: true; Layout.fillHeight: true
        spacing: Theme.gap
        ItemList {
            id: list
            Layout.preferredWidth: 260; Layout.fillHeight: true
            model: store.books
            titleRole: "title"; subtitleRole: "author"
        }
        Panel {
            Layout.fillWidth: true; Layout.fillHeight: true
            title: list.current ? list.current.title : "No book selected"
            DetailGrid { Layout.fillWidth: true; rows: list.current ? [{ label: "Author", value: list.current.author }] : [] }
        }
    }
}
```

## Rules that prevent the usual failures

- Use exactly these four imports, in this order. Nothing else is needed for the kit.
- The root is `AppWindow`. Its children stack vertically in a `ColumnLayout`: size them
  with `Layout.fillWidth` / `Layout.fillHeight` / `Layout.preferredWidth`, never anchors.
  Inside any `RowLayout`/`ColumnLayout` use `Layout.*`, never `anchors` or `x`/`y`.
- Colors, radii, spacing and fonts come from `Theme` (`Theme.fg`, `Theme.muted`,
  `Theme.accent`, `Theme.gap`, ...). Never hard-code a color.
- Plain `Button`, `TextField`, `ComboBox`, `Switch`, `TabBar`, `Dialog`, ... are already
  styled. `highlighted: true` makes the one primary button; `icon.source: Theme.icon("plus")`.
- Anything the user would expect to find again goes in a `Store` (or a `Vault` for
  secrets). **Assign, never mutate**: `store.items = store.items.concat([x])`, not `push`.
- Live system data comes from `System`, `Processes` and `Command`; charts get history from
  a `Series`. Don't write your own Timer + file polling.
- JS-array models: delegates declare `required property var modelData` and
  `required property int index`. For long lists use `ItemList`, `DataTable` or `ListView`,
  never a `Repeater` over hundreds of items.
- No `QtCharts`, `QtWebEngine`, `Qt5Compat.GraphicalEffects`, `MultiEffect`, shaders or
  `layer.effect`: they are not installed or not rendered by the check.
- Show real data or a real empty state (`EmptyState`), never lorem ipsum.
- Size the window with `width`/`height` on `AppWindow`: about 760×560 for a manager or
  a tool, up to about 1200×760 for a dashboard. Bigger windows are shrunk to fit the screen.
- Keep `main.qml` under ~250 lines; move a self-contained piece into its own file via
  `create_app(..., files: {"EntryRow.qml": "..."})` and use it as `EntryRow {}`. That file
  starts with the same four imports and cannot see `main.qml`'s ids: pass data in as
  properties and send actions out as signals (`examples/memory/ProcessDetails.qml`).

## Patterns

| The user wants | Shape |
|---|---|
| a manager / notes / contacts / bookmarks | `RowLayout { ItemList (260 px) ; Panel { DetailGrid or Form } }`, `SearchField` in `actions`, a `Store` |
| a monitor / dashboard | a `RowLayout { uniformCellSizes: true }` of `Panel { Stat {} }` cards; `Panel`s holding `LineChart`s fed by `Series { value: System.cpu }`, `Ring`, `Meter`, `StackedBar` |
| a table explorer (processes, files, logs) | `SearchField` in `actions`, a full-size `DataTable`, a detail `Panel` or `Dialog` on `activated` |
| a form tool (converter, generator, calculator) | a `Panel` with a `Form` of `Field`s and a result `Mono` with a copy `IconButton` |
| an editor (notes, config files, scripts) | `Editor { path: "~/notes.md" }` with a file list beside it |
| an explainer (how it works, what depends on what, what changed) | a `Diagram` with a `spec`: `chain` for a path, `layers` for needs, `compare` for before and after, `timeline` for a sequence |
| anything with secrets | `Vault` behind an unlock screen (`examples/password-manager/LockScreen.qml`), `Clipboard.copy(pw, 30)`, close what shows secrets `onUnlockedChanged`, check `vault.error` after assigning `data`, reset a `PasswordField`'s `revealed` after unlock |

## The kit at a glance

Layout and surfaces: `AppWindow`, `Panel`, `ScrollPane`, `Spacer`, `Divider`.
Text: `Heading`, `Body`, `Caption`, `Mono`. Bits: `Icon`, `IconButton`, `Badge`, `Stat`,
`EmptyState`, `DetailGrid`. Lists: `SearchField`, `ItemList`, `ListRow`, `DataTable`.
Forms: `Form`, `Field`, `PasswordField`. Editing: `Editor`. Feedback: `ConfirmDialog`,
`win.toast(text, tone)`. Charts: `Series`, `LineChart`, `BarChart`, `Sparkline`, `Meter`,
`Ring`, `StackedBar`. Pictures: `Diagram`. Formatting: `Fmt.bytes()`, `Fmt.percent()`, `Fmt.duration()`,
`Fmt.relative()`, ...
Copying is built in (right-click, long press, `Ctrl+C` on a row): do not add copy buttons or menus
of your own for plain words (`app_guide("components")`, AppWindow, says how to add a row).

Native: `App` (name, dataDir, hide(), notify(), openUrl()), `Store`, `Vault`, `System`
(cpu, memory, disks, network, ...), `Processes`, `Command`, `TextFile`, `Clipboard`,
`Agent` (ask the OS agent from inside the app, or put words in the bar for the user to send), `Highlighter`.

Full APIs: `references/components.md`, `references/native.md`, `references/runtime.md`
next to this file, or `app_guide("components")`, `app_guide("native")`,
`app_guide("runtime")`. Read the reference for any component whose properties you are
not sure of; guessing a property name is the most common error.
