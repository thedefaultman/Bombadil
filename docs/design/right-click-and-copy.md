# Right-click and copy

> **Status:** Shipped
> **Code:** `shell/PointerMenu.qml`, `shell/Copier.qml`, `share/qml/Bombadil/Pointed.qml`, `share/qml/Bombadil/AppWindow.qml`, `share/xdg/foot/foot.ini`, `packaging/bombadil/root/usr/lib/systemd/user/bombadil-clipboard.service`
> **Design:** this note; how it is built is in [Right-click and copy](../architecture/copy-and-paste.md)
> **Decided by:** the owner asked for a right-click and for copying text and items (2026-12-25); the choices under [Defaults picked](#defaults-picked) have not been ruled on
> **Verified:** 2026-12-26 against the branch that adds it, with the tests named on the [architecture page](../architecture/copy-and-paste.md#tests) and by screenshots of the bar in a headless sway desktop. No real computer running Hyprland has run it

You read an answer on the line above the pill and want it somewhere else. You right-click it, and a small
menu opens at the pointer: **Copy answer**, with its first words beside it. One press, the row says
"Copied", and the menu is gone. You right-click a row on the desk, a card, a reply box, a row in an app, and
the same menu offers what can be done with what is under the pointer. In the terminal you drag over a line
and it is copied, and a right-click pastes (in a coding session's window, `Shift` with a right-click). You close
the window you copied from, and the words are still on
the clipboard.

This note extends the [first brief](ux-brief.md) and leaves its decisions in force.

## The rules

1. **A right-click on words offers to copy them, with nothing selected first.** The pill and the line above it
   are one elided line in a window that takes the keyboard only when asked, so selecting by dragging is the
   wrong tool there.
2. **The menu shows what it will do.** A row does what its label says and nothing else. In the bar's menu (the
   bar, the desk and the wallpaper) each copy row also carries the first words it would copy; the rows of an
   app's menu show the label.
3. **One menu in the bar, one rule everywhere.** The bar, the desk and the wallpaper share one menu, and apps
   built from the kit offer the same rows, so what a right-click means does not change from place to place.
4. **It opens on the person's press and goes with the next one.** Nothing pops up by itself
   ([quiet at rest](../principles.md#quiet-at-rest)). A press beside it only puts it away, and `Esc` does the
   same. The keyboard goes back to where it was.
5. **Nothing in the menu reaches another person.** It copies, pastes, selects, or opens a thing of the
   person's own; it never sends, posts or confirms
   ([the person's press](../principles.md#the-persons-press-reaches-people)).
6. **A secret is not shown and not kept.** The recovery key offers nothing. A secret value is left out of "copy
   everything", its row shows no preview, and it is marked as a secret on the clipboard.
7. **What you copy stays.** Closing the window you copied from does not empty the clipboard.

## What you see

| Where you right-click | Rows |
|---|---|
| The line, after an answer | Copy answer (the whole answer, not the shortened line) |
| The line while working | Copy, and Copy command where the step is a command |
| The pill, a reply box, the name card's field | Cut, Copy, Paste, Copy all, Select all, as the field allows |
| A card above the pill | Copy or Copy this (the words under the pointer), Copy card, Copy message or Copy row |
| A card or a row on the desk | Copy, Copy row, Copy card |
| The wallpaper | Paste into the ask line, Browser, Files, Terminal, Take a screenshot |
| An app built from the kit | Copy, Copy row, Copy all; `Ctrl+C` copies the selected row; a text field keeps its own menu |
| The terminal | Selecting copies; a right-click pastes |
| A coding session's window | Selecting copies; `Shift` with a right-click pastes |

A button, a switch and a chip that only acts (on a notice, or during setup) offer nothing: their label is not
something to copy. A chip that carries words, such as a queued ask or a session's name, offers them. On a
touchscreen a long press does what a right-click does, except in an app over a button or a row that a tap
opens: there it is left to the tap. On a touchpad a right-click is a two-finger tap, or a press in its bottom
right corner.

## Defaults picked

**Select text on the line, or open a menu?** A menu, with nothing selected. Not taken: selectable text on
every surface of the bar, which needs the keyboard before it shows a highlight and cuts off at the line's
edge.

**A menu of its own window, or drawn in the bar?** Drawn in the bar's window. The bar holds the keyboard by a
grab that names that one window, and a second window over it would end the grab. Not taken: a Qt popup.

**What does a right-click do in the terminal?** It pastes, which is what people coming from other systems
expect; a shell with bracketed paste, such as bash, waits for `Enter`. Not taken: extending the selection,
which is foot's own default. A `~/.config/foot/foot.ini` of the person's own is read instead of Bombadil's. Two
places differ. A coding session's window runs zellij, which takes the mouse itself: there `Shift` with a
right-click pastes, and a plain one does nothing, because zellij's own menu (its "Close pane" ends the session) is
turned off. The viewers in the details drawer close at any key, so a right-click pastes nothing into them.

**What keeps the words after their window closes?** `wl-clip-persist`, which holds only the current selection
and keeps nothing else. It leaves a copy marked as a secret with the program that made it. Not taken: a
history of what was copied, which needs a surface and keeps things the person did not choose to keep.

**Should a two-finger press on a touchpad be a right-click, as on a Mac?** Not changed: a two-finger tap
already is one, and changing what a press does would change clicking for everyone. The owner can turn it on
with `clickfinger_behavior` in Hyprland's touchpad settings.

## Cut, and why

- **A clipboard history.** "Paste what I copied before" belongs to the
  [passenger brief](passenger-brief.md#everything-else-by-moment), which already says it must skip what is
  marked sensitive. The keeper built here honours that mark.
- **A menu that opens on hover.** It would pop up by itself.
- **A copy button on every row.** It puts a control on every line to do what a right-click does.
- **Open, delete or close in the menu.** Running programs and closing windows are their own piece of work.

## Extends or changes the earlier briefs

The [first brief](ux-brief.md) keeps three things to learn: Super, `Esc` and `undo`. A right-click is not a
fourth: it is what a person already does on any computer, it appears only when asked for and leaves when it is
done. It adds no setting and no control to the bar at rest ([stupidly simple](../principles.md#stupidly-simple)).

## Gaps worth thinking about

- No key opens the menu (`Menu` or `Shift+F10`), so it cannot be reached from the keyboard alone.
- A picture or a diagram cannot be copied as an image, only the words on it.
- In an app, a row that is a button or has a click of its own offers copying to a right-click only, not to a long
  press.
- In a coding session's window a plain right-click does nothing. Making it paste would cost zellij its mouse
  scrolling.
- Text in the browser panel and in other programs has those programs' own menus, not this one.
- It has not run on Hyprland on a real computer: the focus grab while the menu is up was read from Hyprland's
  behaviour as the code of the bar describes it, not watched.
