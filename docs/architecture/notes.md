# Notes

> **Status:** Shipped
> **Code:** `src/bombadil/notes.py`, `src/bombadil/launcher.py`, `src/bombadil/agentd.py` (`_note`, `_note_undo`, `_note_redo`, `_note_back`, `_note_press`), `src/bombadil/homeundo.py` (`own_write`), `src/bombadil/agenda.py` (`meeting_now`), `src/bombadil/today.py` (`meetings_of`, `title_of`), `src/bombadil/paths.py` (`notes_dir`), `shell/PillState.qml`, `shell/StatusLine.qml`
> **Design:** [Bombadil at work, after the first four](../design/everyday-work-brief.md#after-these-in-order), item 5
> **Verified:** 2026-12-25 against the branch of this pull request, by reading the code and running `tests/test_notes.py`, `tests/test_launcher.py`, `tests/test_pill_qml.py` and the Tips tests. Not tried on a running desktop, with a real calendar or with a real Brain over the files ([known gaps](#known-gaps))

A line that starts with `note:` is written into a plain Markdown file in `~/Notes`, with no model and no network, and
the line above the pill says where: `Noted in Design review.` or `Noted in today's notes.` The word `note` alone shows
the notes of what is on, or of today. It exists for the moment in a meeting or a lecture when there is something to keep and no time to ask for it:
the line is answered at once, it works offline and while the AI rests, and it needs no window.

There is no Notes app and there is meant to be none. The files are the person's, in a folder they can see, and anything
that opens text opens them.

## How it works

```mermaid
flowchart LR
    PILL["the pill:<br/>note: Leo owns the empty state"] --> M["launcher.match:<br/>Action('note', text, 'add')"]
    M --> AG["agentd._note"]
    AG -->|"0.8 s at most"| AGD["agenda.meeting_now:<br/>the calendar copy"]
    AGD --> P["notes.meeting_place<br/>or notes.day_place"]
    P --> W["notes.add:<br/>append to the file"]
    W --> L["the line: Noted in …<br/>with Undo"]
    W --> B["the Brain indexes ~/Notes"]
```

1. **The line.** `notes.body` takes a line that starts with `note:` (any case, spaces before the colon allowed). What
   follows is kept as typed, in any script, with only control characters and blank ends removed. `launcher.match` tries
   it before anything else but the `!` rule, so no other word in the line can turn it into something else: `note: undo
   the sale` is a note. A line that is only `note`, `open note`, `show note` or `note:` with nothing after it opens the
   notes. An app called `note` keeps the name, and `notes`, `make a note` and `close note` go to the agent. Only the
   person's own line is a note: one that a coding session or a turn's process sends is a request, and goes to the agent.
   A `note:` line that holds a calendar's private link connects that calendar instead, as any line with one does
   ([calendar](../CALENDAR.md)).
2. **Which file.** agentd asks the calendar copy (`agenda.meeting_now`, at most 0.8 seconds, so a connection service that
   is not up costs less than a second and the note goes to today's file). The meeting is, in this order: one under way
   (of several, the one that began last, so a short meeting inside a long block wins); else one that begins within 5
   minutes, which the line before a meeting already calls yours; else one that ended within the last 5. A meeting the
   person declined, time marked free, something due and a day-long thing are not meetings. The same meeting in two
   calendars is one (`today.meetings_of`).
   The word `note` opens the file a note would go to now, else today's day file, else whichever of today's meeting
   files was written last; with none it says `No notes yet today. Type note: and a line.`
3. **The write.** A meeting's file is `~/Notes/2026-10-05 Design review.md`, a day's is `~/Notes/2026-10-05.md`. A new
   file starts with a heading (the title, the date and the times); every note is one `- 10:12 …` entry, and further
   lines of the same note are indented under it. The file is only ever appended to, and a file that does not end with a
   newline gets one first, so nothing the person wrote is glued onto.
4. **The line's answer** carries the Undo of that note (`undo_msg`). Over a running turn it stays up to 8 seconds, or
   until the turn ends, and otherwise as long as the line stands.

### A title is someone else's words

A meeting's title is written by whoever sent the invitation. It is used where a name is: in the file name, in the
heading and in the line, cleaned first. In a file name, path separators and odd characters become spaces, leading and
trailing dots and spaces go (so no hidden file and no way out of the folder), and it is cut to 120 bytes. In the line it
is cut to 60 characters. A title that is empty, only says `Busy` or cleans to nothing gives `Meeting 10.00.md` and
`Noted in the 10:00 meeting.` Neither the title nor the words are put into anything the model is told or into the log:
the next turn hears only that a note was written in `~/Notes`, and the history says `Noted.` (A failure shows the
system's reason on the line, without the path, which holds the title.)

### Undo

A note is a file the person's own line wrote, outside any turn. The machine's `undo` takes back what turns did, from
the restore points round them ([undo for your own files](home-undo.md)), and a note is none of them, also when it was
written while a turn ran: agentd records every write of a note (`homeundo.own_write`), and undo leaves such a file as
it is and says so (`Left Notes/2026-10-05.md alone: you or an app wrote it meanwhile.`). A note undoes itself instead:

- The **Undo** under its answer sends `{"type": "note", "op": "undo", "id": …}`. agentd takes it only from the person, not
  from a turn's own process.
- A typed **`undo`** right after a note means that note, not the machine. Right after means that nothing else has been
  typed or pressed since, no turn has started or ended since, and no more than 5 minutes have passed
  (`notes.RIGHT_AFTER`, counting time asleep). What is typed is counted as it arrives, so a slow calendar or a slow
  drawer cannot change the order. A turn that was already running when the note was written goes on: `undo` takes back
  the note and leaves the turn alone. Once, that is; the next `undo` is the machine's. Only the person's `undo` means a
  note: a coding session's or a turn's own is the machine's. The button labelled `Undo` under a turn's line, and the one
  on the Away card, always mean the turn.
- A note that did not happen is still what `undo` is about, once. After `Could not write that note` or `Could not take
  that note back`, the next typed `undo` says `No note to take back there. Say undo again to undo the last change.` and
  touches nothing; only the one after it is the machine's.
- A typed **`redo`** right after a note was taken back writes it again (`Noted in today's notes again.`), with its
  Undo, and the machine is not touched. Right after means what it does for `undo`, the `redo` itself being the only
  thing typed since; a `redo` that comes later is the machine's ([redo](home-undo.md#redo)). There is no Redo button on
  the line of a note.
- Taking it back removes exactly what was added. If the note is no longer where it was written because someone changed
  it, the file is left alone and the line says `Could not take that note back: the note changed since it was written.`
  A line that the person has since quoted or indented counts as changed. Text added after it stays, and a file that the
  note made and that holds nothing else is removed.
- If agentd was restarted under the line, its Undo says `Could not take that note back. “note” opens the file.`

## Interfaces other pieces depend on

| Interface | What it is |
|---|---|
| `launcher.Action("note", body, "add", "your notes")`, `Action("note", "", "open", …)` | What `match` returns. `target` of an `add` is the note's text, which is never sent on to the clients or written to the log |
| `{"type": "local", "action": "note"}`, then `{"type": "event", "kind": "local", "action": "note", "verb": "add"\|"open"\|"take", "phase": "start"\|"done", "ok", "text", "undo_msg"?}` | agentd's answer to the line, and its events for it. `undo_msg` is on a done `add` only |
| `{"type": "note", "op": "undo", "id": s}` | The line's Undo |
| `homeundo.own_write(path)` | Every write of a note (`add`, `take_back`, `put_back`) records when and where, so that [undo](home-undo.md) leaves a note written while a turn ran |
| `notes.meeting_now(events, now)`, `notes.meeting_place`, `notes.day_place` | Which meeting and which file. The names and the headings are the file format |
| `local:note` | The evidence a Tips row counts: a note that was written, not a look at the notes |
| The turns log | One `local` row per note or take-back: `action` `note`, `verb` `add`, `open` or `take`, `prompt` `note:` for an added note, `result` `Noted.`, `Took the note back.` or `Showed their notes.`, or that it failed, without the reason. Never the words, never a meeting's title |

## Where state lives

| What | Where | Notes |
|---|---|---|
| The notes | `~/Notes/*.md` | The person's. `BOMBADIL_NOTES` names another folder (tests, development) |
| Which note the next `undo` or `redo` means, and the last 50 notes' Undo | agentd's memory | Gone when agentd restarts: the files stay, and the person edits them like any file |
| What Bombadil itself wrote lately, for undo to leave | `~/.local/state/bombadil/own-writes.json` | When and where, never the words; the newest 500. The path of a meeting's file holds its title |
| Notes typed on the USB stick | `~/Notes` | Carried to the installed system (`install/carry.list`). A refresh adds them to the computer's own and replaces none: a file of the same name comes beside it as `… (from the USB stick).md` |
| Nothing else | | No database, no index of its own; [the Brain](brain.md) watches `~/Notes` like any folder of the person's |

## Principles it keeps

- [Something true in 200 ms](../principles.md#something-true-in-200-ms): `Noting it` shows before the calendar is asked,
  and neither the model nor the network is in the way.
- [Plain files stay the truth](../principles.md#plain-files-stay-the-truth): the notes are Markdown in a folder, with no
  database beside them. The file is opened for appending, and it is changed otherwise only to take back a note that is
  still exactly there: the file is cut back in place when that note is the last thing in it, else rewritten through a
  temporary file and a rename that keeps the file's mode and a link.
- [Full access with undo](../principles.md#full-access-with-undo): a note has its own Undo, taking it back never
  removes what it did not add, and `redo` writes it again.

## Extending it

- **Another source of "the thing you are in"** (a lecture from a school calendar, the page or document in front): give
  `agentd._note` a `Place` of its own before the meeting's. A `Place` is a path, the name the line says and the heading of
  a new file.
- **The page or slide in front** (the brief's `with BIO201-L9.pdf page 14`) belongs to the "this" chip, which is not
  built. It would add a second line to the entry and a clause to the answer.
- **A Redo button** on the line of a note taken back would need a message of its own beside `{"type": "note",
  "op": "undo"}`; the typed `redo` is what there is.

## Tests

`tests/test_notes.py` covers reading the line, the words, which file and which meeting, hostile titles, adding and taking
back (with the person's own edits in between, a link and the file mode), that each write is recorded, and the daemon:
the line, the calendar that does not answer, what the log and the next turn are told, the Undo from the button and from
the typed word, the typed `redo`, when `undo` and `redo` stop meaning the note, and that a turn's process or a coding
session can neither write nor press one. The line and its Undo button are in `tests/test_pill_qml.py`, the Tips row in
the Tips tests, and that undo leaves a note written during a turn in `tests/test_homeundo.py`.

## Known gaps

- Never tried on a running desktop, with a real calendar or with the Brain over real files.
- The notes' Undo does not survive a restart of agentd.
- A meeting that was moved since the last look at the calendar (every 15 minutes) is noted under its old time.
- A recurring meeting gets a new file each day it happens, on purpose: the folder reads in date order.
