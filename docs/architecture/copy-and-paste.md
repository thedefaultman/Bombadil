# Right-click and copy

> **Status:** Shipped
> **Code:** `shell/PointerMenu.qml`, `shell/Copier.qml`, `shell/shell.qml`, `shell/PillState.qml`, `shell/DeskRails.qml`, `shell/Wallpaper.qml`, `shell/ReadingPanel.qml`, `shell/ReaderWindow.qml`, `share/qml/Bombadil/Pointed.qml`, `share/qml/Bombadil/AppWindow.qml`, `share/xdg/foot/foot.ini`, `share/hypr/bombadil.lua`, `bin/bombadil-shell`, `packaging/bombadil/root/usr/lib/systemd/user/bombadil-clipboard.service`
> **Design:** [Right-click and copy](../design/right-click-and-copy.md)
> **Verified:** 2026-12-26 by running `tests/test_copy_menu.py`, `tests/test_wallpaper.py`, `tests/test_key.py` and `tests/test_launcher.py`; by screenshots and `wl-paste` in a headless sway desktop; and by checking that foot loads the settings file and that `wl-clip-persist` 0.5.0 keeps a plain copy and drops one marked as a secret. No computer running Hyprland has run it ([known gaps](#known-gaps))

A right-click, or a long press on a touchscreen, on anything Bombadil draws offers what can be done with what
is under the pointer, mostly copying its words. [The design note](../design/right-click-and-copy.md) says
what the person sees; this page says how it is built.

## How it works

```mermaid
flowchart LR
    BAR["a press on the bar"] --> READ["Kit.Pointed reads what is under it"]
    DESK["a press on a desk card"] --> ASK["menuAsked, in screen coordinates"]
    PANEL["a press on the reading panel"] --> ASK
    WALL["a press on the wallpaper"] --> ASK
    DESK -.-> READ
    ASK --> MENU
    READ --> MENU["PointerMenu in the bar window"]
    MENU --> COPIER["Copier runs wl-copy"]
    APP["a press in a kit app"] --> READ2["AppWindow asks Kit.Pointed"] --> KITCLIP["Kit.Clipboard"]
    COPIER --> CLIP["the clipboard"]
    KITCLIP --> CLIP
    CLIP --> KEEP["wl-clip-persist holds plain copies"]
```

**Reading what is under the pointer.** `share/qml/Bombadil/Pointed.qml` is a singleton with no window of its
own. `rows(root, x, y, fields)` walks the items under the point from the topmost down, skipping what is hidden
or clipped away, and returns rows of `{label, text, secret, edit, target}`. An opaque surface ends the walk at
what it covers, so words that are not on screen are not offered. The words of an item are its `text`, with markup
removed from rich text; a password is never read, and a button's label is not offered. An editable field answers
with `Cut`, `Copy`, `Paste`, `Copy all` and `Select all`, as far as they apply.

**The bar.** A `MouseArea` over the whole bar window takes right presses only, and a separate item beside it takes
a long press from a touchscreen (a handler inside the `MouseArea` would make Qt hand it the left presses too).
`menuAt` asks `Pointed.rows`, `openMenu` remembers who had the keyboard, summons the bar and shows
`PointerMenu`, and `menuClosed` puts the keyboard back. The menu opens below the pointer where there is room and
above it where there is not; the window grows to hold it (`reach`), and while it is up it takes every press.
Three things keep what the menu is about from changing under it. The menu takes the keyboard with Qt's popup
reason, so a field keeps what is selected in it for `Cut`, `Copy` and `Paste`. While the menu is about a card, or
a field on one, `PillState.menuOnCard` holds back the next card until the menu closes. The timer that gives the
keyboard back after a quiet spell starts over. A long press that opens the menu on a chip or on a card's cross
does not also press it.

**The desk, the wallpaper and the reading panel.** Their windows are on other layers, so they do not draw menus.
`DeskRails` and the [reading panel](reading-panel.md) read the rows under the pointer and `Wallpaper` only reports
the place; all emit `menuAsked` in screen coordinates, and `shell.qml` opens the menu on that screen's bar. The bar's menu sits on the `Overlay` layer, above every window.

**Copying.** `Copier.qml` runs `wl-copy --type text/plain;charset=utf-8` with the words on standard input, so that
they are never an argument another process can read, and adds `--sensitive` for a secret, which marks the copy
with the clipboard's password hint.

**Apps.** `AppWindow.qml` watches for a right-click with a `PointHandler` and for a touchscreen's long press with a
`TapHandler`, and opens a `Menu` of the rows `Pointed` gives when nothing else answers the same press. It stays
away when a menu or a dialog of the app's own opens with that press, and an open modal dialog blocks a press
outside it. It is a `PointHandler` because it takes no grab: a `TapHandler` for the right button stops Qt's context
menu events, so fields and apps would lose their own menus. A Qt Controls field keeps its own edit menu; a bare
`TextInput` or `TextEdit` gets `Cut`, `Copy`, `Paste`, `Copy all` and `Select all` from this one. Selecting a row
in an `ItemList` or a `DataTable` and pressing `Ctrl+C` copies the row.

Four things about the apps' menu are not obvious from reading it:

- **The long press is watched from on top.** The `TapHandler` lies on an item above everything, because a list or
  a scroll pane under a finger keeps a press to itself and nothing behind it hears of it.
- **A long press is left alone over what a tap would press.** A button, and a `MouseArea` that takes the left
  button, would be clicked as the finger lifts, so `Pointed.onButton` keeps the menu away from them. Rows of an
  `ItemList` and a `DataTable` act on a tap, not on a release, and do get the menu.
- **The menu is modal**, so the press that puts it away does not also press what is under it. It takes the keyboard
  while it is up, and `AppWindow.copying` says so: a popup that lives only while its field has the keyboard, such
  as the Brain's search results, stays open on that too (`share/apps/brain/main.qml`).
- **A popup stands above the window's handlers**, so the kit's `Popup`, `Dialog` and `Drawer` each hold a
  `CopyPress` (`share/qml/Bombadil/Style/CopyPress.qml`) that says where they were pressed through `Pointed`, and
  the window they are in opens the menu over them.

**The terminal.** `share/xdg/foot/foot.ini` includes foot's own settings and then sets `selection-target=both` and
a right-click to paste. `share/hypr/bombadil.lua` puts `/usr/share/bombadil/share/xdg` first in
`XDG_CONFIG_DIRS`, inside a `pcall`, so foot reads it unless the person has a `~/.config/foot/foot.ini`.
`providers.py` hands the variable on to a Codex turn's tools, so a terminal the agent opens has the same settings.
The details drawer's viewers close at any key, so `launcher.py` starts them with
`-o mouse-bindings.clipboard-paste=none`. A coding session's window runs zellij, which takes the mouse: there
`Shift` with a right-click reaches foot and pastes. zellij's own right-click menu is turned off in
`share/zellij/config.kdl`, because its "Close pane" ends the session.

**Keeping copies.** A Wayland clipboard is held by the program that copied: when it closes, the words are gone.
`bombadil-clipboard.service` runs `wl-clip-persist --clipboard regular`, which takes the selection over and holds
it in memory. Its `--all-mime-type-regex` leaves a copy that carries `x-kde-passwordManagerHint` alone, so a
secret goes when its program does. The Hyprland start hook restarts it at each login
([session services](session-services.md#who-starts-them)).

**Data control.** `bin/bombadil-shell` sets `QT_WAYLAND_USE_DATA_CONTROL=1` (a value the person set is kept), so
that the bar's fields copy and paste through the compositor's data-control protocol, which needs no keyboard
focus.

## Interfaces other pieces depend on

An item of the bar or of a kit app says what a right-click on it offers by declaring properties. Nothing has
to be registered.

| Property or call | Meaning |
|---|---|
| `copyActions: [{label, text, secret}]` | rows of its own, in place of the plain `Copy`; with them the words under the pointer become `Copy this` |
| `copyGroup: "Copy card"` | a row that copies every word under the item, top to bottom, parts of one line apart by a tab, without buttons, secrets and `copySkip` items |
| `copyText: "..."` | the words to copy where the item draws a shortened or made-up version of them; `""` offers nothing |
| `copySkip: true` | nothing under the item is offered |
| `secretText: true` | the words are a secret: left out of a `copyGroup`, copied as one and not shown in the menu |
| `Kit.Pointed.rows(root, x, y, fields)` | the rows at a point; `fields` false leaves a Qt Controls field to its own menu |
| `Kit.Pointed.words(item)` | every word under an item, as `copyGroup` would copy it |
| `Kit.Pointed.onButton(item, x, y)` | whether a button or a clickable area is at that place, where a long press is left to the tap |
| `AppWindow.copying` | the copy menu is up and has the keyboard |
| `Kit.Pointed.popupPressed()`, `popupAsked(under, x, y)` | signals: a surface above an app window's handlers says it was pressed, and asks for the menu at a place in its item `under` |
| `menuAsked(rows, x, y)` on `DeskRails` and `ReaderWindow`, `menuAsked(screen, x, y)` on `Wallpaper` | a right-click that wants the menu at a place on the screen |
| `menuWanted(screen, rows, x, y)` on `shell.qml` | what opens the menu on that screen's bar; `rows` of the desktop menu carry an `action` (`paste`, `browser`, `files`, `terminal`, `screenshot`) |

`Browser`, `Files` and `Terminal` are typed into the pill's launcher as those words. The bar handles `Paste into
the ask line` and `Take a screenshot` itself.

## Where state lives

| What | Where |
|---|---|
| The clipboard | the compositor's selection, held by `wl-copy`, by the program that copied, or by `wl-clip-persist`, in memory only |
| The unit | `/usr/lib/systemd/user/bombadil-clipboard.service`, no `[Install]` section: the hook starts it |
| The terminal's settings | `/usr/share/bombadil/share/xdg/foot/foot.ini`, the package's |

Nothing is written to disk, and nothing keeps a history.

## Principles it keeps

- [Nothing pops up by itself](../principles.md#quiet-at-rest): the menu opens on a press and closes on the next
  one, and nothing brings it back. It holds the keyboard only while it is up.
- [One design language](../principles.md#one-design-language): the menu takes colours, type and radii from
  `Kit.Theme`; the app menu is the kit's own `Menu`.
- [The person's press reaches people](../principles.md#the-persons-press-reaches-people): no row sends anything.
- [Stupidly simple](../principles.md#stupidly-simple): a right-click is the only addition, and it is one a person
  already knows. The trap is putting a control in this menu that belongs in a word in the pill.

## Extending it

1. **Make a new surface copyable.** Nothing to do if its words are `Text` items. Give it `copyGroup` to offer the
   whole of a card or row, `copyText` where it draws less than it has, `copyActions` where the useful words are
   not the ones under the pointer, and `copySkip` or `secretText` for what must not leave.
2. **Add a row to the desktop's menu.** Add `{label, action}` to the list in `shell.qml`'s `onMenuAsked`; handle
   the action in `menuAction` unless it is a launcher word.
3. **A new window that takes the pointer** (another layer) emits `menuAsked` with screen coordinates, as `DeskRails`
   does, and `shell.qml` connects it to `menuWanted`. It does not draw a menu of its own.

## Tests

| File | Covers |
|---|---|
| `tests/test_copy_menu.py` (28 cases) | `Pointed` with fields, rich text, groups, buttons, secrets and overlapping items; `PointerMenu`'s placement, keys, clicks, copy, cut and paste; a card held while the menu is up; the kit app's right-click, long press (lists, scroll panes, and what a tap would press), a press beside the menu, `Ctrl+C`, fields, dialogs, popups, drawers and an app's own menus; the Brain's search results under the menu; and, read as text, the bar's and the desk's wiring, what is marked `copySkip`, `wl-copy`'s arguments, `foot.ini`, the lua and the unit |
| `tests/test_wallpaper.py` | the wallpaper takes only the right button and a touchscreen's long press, and never moves |
| `tests/test_key.py` | `XDG_CONFIG_DIRS` in the lua keeps the system's folders, and a failure there leaves the rest of the desktop |
| `tests/test_launcher.py`, `tests/test_mcp_server.py`, `tests/test_vm_harness.py` | a drawer viewer takes no paste and a typed-into program does; a Codex turn's tools get `XDG_CONFIG_DIRS`; the unit is in the machine test's list of static units |
| `packaging/bombadil/root/usr/bin/bombadil-smoke` | `clipboard-keeper-running`, and the unit is `static` |

The bar's right-click was tried with a real pointer only in headless sway, which does not use Hyprland's focus
grab.

## Known gaps

- No key opens the menu, so it cannot be reached from the keyboard alone.
- It has not run on Hyprland on a real computer. The grab that gives the bar the keyboard while the menu is up,
  and the rails' right-click on the `Bottom` layer, are read from the code and the compositor's documented
  behaviour.
- A picture or a diagram cannot be copied as an image (`shell/CardHost.qml`).
- Words in a popup an app builds from `QtQuick.Templates` have no menu: it holds no `CopyPress`.
- In an app, a long press on a delegate that is a button, or on a row with a `MouseArea` of its own (the Brain's
  trail and lines), is left to the tap; a right-click copies there.
- In a coding session's window a plain right-click does nothing: zellij takes the mouse, and `Shift` with a
  right-click pastes (`share/zellij/config.kdl`).
- A secret that a program copies without the password hint is kept like any other copy, until something else
  is copied.
