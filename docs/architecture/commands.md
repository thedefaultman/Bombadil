# The card of what can be typed

> **Status:** Shipped
> **Code:** `src/bombadil/commands.py`, `src/bombadil/launcher.py` (`COMMANDS_WORDS`, `TERMINAL_SPELLINGS`, `remotestatus`, `remotestop`), `src/bombadil/agentd.py` (`_commands_card`, `_command_picked`), `src/bombadil/cards.py`, `src/bombadil/remote.py` (`summary`), `bin/bombadil` (`commands`), `shell/shell.qml`, `shell/PillState.qml`, `shell/CardHost.qml`, `shell/ListFace.qml`
> **Design:** [What you can type](../design/what-you-can-type.md)
> **Verified:** 2026-12-26 against the branch of this pull request, by reading the code, running `tests/test_commands.py` and `tests/test_commands_qml.py`, and using the card on a desktop in a headless compositor

Bombadil answers a set of words itself, with no model. This piece lists all of them in one place: the card
**What you can type** above the pill and, for a terminal, `bombadil commands`. The words live in the
launcher's tables. `commands.py` only says which of them to show, in which group and what each one does, so
there is one list to keep in step and the tests keep it.

## How it works

```mermaid
flowchart LR
    MARK["the ? on the pill<br/>{type: commands}"] --> AG["agentd._commands_card"]
    WORD["commands, ?, what can i type<br/>launcher.match: Action('commands')"] --> AG
    AG --> CMD["commands.card:<br/>GROUPS + your words,<br/>apps and projects + terminal"]
    CMD --> V["cards.accept<br/>(source commands, layout words)"]
    V --> BAR["the card above the pill"]
    BAR -->|"press a row: card_action open"| PICK["agentd._command_picked"]
    PICK -->|"summon with the words"| PILL["the words are in the pill;<br/>nothing has run"]
```

1. **Asking.** The `?` button sends `{"type":"commands"}`. The words `commands`, `all commands`, `what can i type`,
   `what can i say`, `bombadil help` and `?` become `Action("commands")` in `launcher.match`; an app of yours called
   `commands` keeps the word, and a project of that name does not take it. `?` is answered before the line is
   normalized, because normalizing strips it. Asked in words, the line says `Here is what you can type.`; the button
   says nothing. Either way counts as trying the tip that teaches the card.
2. **Making the card.** `commands.groups` walks `GROUPS` in order. For each line it asks `launcher.match` whether the
   line's word, or one of its `alts`, still does what the line says on this computer (`_spelling`). A spelling that
   does is shown; when none does, the row is dim and reads `A folder or an app of yours has this word.` Rows marked
   `live` (`install`) are left out on an installed system, rows marked `installed` (`undo`, `redo`, `update`,
   `updates`, `recovery key`, `new recovery key`) are left out on the USB stick, and a row marked `turn` (`why`) is
   dim unless a task runs, because otherwise Enter would ask the AI. Then come your own. *Your words* are the active
   rows of `words.toml` (`loop/words.py`) that still open something. Your apps, projects and named sessions come from
   `launcher.entries`; a row is pressable only when what it puts in the pill opens that very app or project. Another
   way of typing it is tried before it is given up on: `open <name>`, or `reviewer on <project>` for a session's
   name that two projects have. Each of the three groups lists at most 30 (`MAX_YOURS`). The terminal's commands
   come last.
3. **Drawing.** The card is a `list` with `source: "commands"` and `layout: "words"`. `ListFace.qml` draws the word in
   a column of its own with what it does beside it. A row that cannot be pressed is either what only a
   terminal does (set in the terminal's type) or a word that would not do it now (dim). Every row takes Tab, so a
   keyboard reaches the last one. The card is as wide as a day card and scrolls.
4. **A press.** A row with `opens` sends `card_action` `open` with the row's id. agentd looks up the words it kept for
   that row (`_command_fills`) and broadcasts `summon` with them to the pill on that screen. Nothing runs: the person's
   Enter runs them, through the same path as a typed line. A row that needs a name (`connect …`, `note: …`,
   `claude …`, `pause …`) puts its start in the pill (`fill`). A press on `why` after its task has ended sends
   nothing to the pill: the card is made again, and the row is dim.
5. **Leaving.** Typing in the pill closes the card (`PillState.closeCommands`), Esc closes it without stopping a
   running turn, and the `?` again closes it. It also goes when the bar loses agentd, because the next agentd does
   not know what its rows put in the pill. Opening it closes the Widgets card and a kept Noticed card, which would
   hide it, and gives the pill the keyboard.

The words can be said as well as typed: [talk](talk.md) puts what was heard in the pill's field and sends it
through the same path, so the card stays up while the person talks and goes when the words arrive. The card's foot
says so.

`bombadil <word>` typed in the pill is a second way in: `launcher.TERMINAL_SPELLINGS` maps the terminal forms to the
words, so `bombadil remote status` does what `remote status` does. Any other line that starts with `bombadil` goes to
the AI, except `bombadil help`, which is one of the words for this card. A spelling with a `?` goes to the AI too,
unless what it names only answers (`launcher.TERMINAL_ASKED`), and the pill's hint follows the same rule
(`PillState.exact`).

`remote status` answers with `remote.summary()`: whether remote control is on, never the link or what the session's
screen says, because the line is logged and can be told to the AI. `remote stop` runs `remote.stop()` with the number of live sessions that Bombadil's remote control serves (`remote.own`), which its answer then says.

## Interfaces other pieces depend on

| Name | What it is |
|---|---|
| `{"type":"commands"}` | A client asks for the card |
| card `commands`, source `commands` | The list card's id and source. At most 250 rows (`cards.MAX_COMMAND_ROWS`); `via` reads `This computer` |
| `layout: "words"` | A list drawn as a word with what it does beside it |
| `card_action` `open` on that card | Puts the row's words in the pill (`summon` with `text`) |
| `Action("commands")` | The launcher action of the words |
| `bombadil commands` | The same list, printed. An app's title is printed on one line with no control characters, and a long one does not widen the column (`commands.SAY_WIDTH`) |

## Where state lives

agentd keeps the words behind each row in memory, and the open card as every list card. Nothing is written to disk.
Bombadil's words are the launcher's tables; the person's own are read each time the card is made, from their apps,
`~/Projects`, their coding sessions and `words.toml`.

## Principles it keeps

- [One pill, and three things to learn](../principles.md#stupidly-simple): the card is a word in the pill and a mark on
  the pill, with no new key, window or settings page.
- [Something true in 200 ms](../principles.md#something-true-in-200-ms): the list is built from tables on this computer,
  with no model.
- A press on a line of this card never acts by itself. The same holds for a tip's button. Do not make a row run.

## Extending it

1. Add a word to the launcher as usual. `tests/test_commands.py` walks the launcher's tables of words, its verbs for
   Autopilot and for desk cards and the tools a coding session starts with, and fails until each has a line. A new
   pattern that is in none of those has to be added to `OTHER_WORDS` there.
2. Add a `Line(say, does, covers)` to the group it belongs to in `commands.GROUPS`. `covers` names the launcher actions
   it stands for, as `commands.key` writes them. Keep `does` to one short sentence.
3. If an app or folder can take the word, give the line other spellings (`alts`). If the word needs a name, set `fill`
   (what goes in the pill) and `probe` (a whole sentence that can be checked). A `say` with `…` in it and no `probe`
   is shown as it is. Set `live` or `installed` when the word works only on the USB stick or only off it.
4. What only a terminal does goes in `commands.TERMINAL`.
5. A terminal form that the pill should accept goes in `launcher.TERMINAL_SPELLINGS`.

## Tests

`tests/test_commands.py` walks the launcher's tables and verbs, checks every row's words against what Enter does, the
person's own rows, the card against `cards.accept` (full ones too), the terminal text and `bombadil commands`, and the
press through agentd to the `summon`. `tests/test_agentd_tips.py` checks that the `?` counts for its tip.
`tests/test_commands_qml.py` draws the card offscreen with the real bar. `tests/test_launcher.py` covers the words and the
terminal spellings, and `tests/test_remote.py` covers `remote status` and `remote stop`.

## Known gaps

- The card has no filter. You scroll to the word (`shell/ListFace.qml`).
- A word that the launcher matches by pattern rather than from a table (a picture phrase with another wording, say) has
  its line only for the wording shown.
