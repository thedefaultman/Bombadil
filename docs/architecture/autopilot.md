# Autopilot: promises, watchers and the one list

> **Status:** Partly shipped. Promises ("tell me when the ISO is done"), watchers ("tell me whenever a PDF lands in Downloads"), the Autopilot list with Pause, Resume and Stop, and the interface for watchers of Bombadil's own are built. Routines ("every night, do this"), "hold everything", the machine's own upkeep in the list, the check that catches a promise made in words alone and the chip that slides into the dot are Designed
> **Code:** `src/bombadil/standing.py`, `src/bombadil/autopilot.py`, `bin/bombadil-check`, `bin/bombadil` (`autopilot`), `src/bombadil/agentd.py` (`_standing_tool`, `_autopilot_*`, `_ask_as`), `src/bombadil/launcher.py` (`AUTOPILOT_COMMANDS`, `_kept_action`), `src/bombadil/jobs.py` (`start` with `out`), `src/bombadil/procs.py` (`AGENT_SCOPES`), `src/bombadil/mcp_server.py` (`promise`, `set_watcher`, `autopilot`), `src/bombadil/cards.py` (`validate_list`), `src/bombadil/notices.py` (`keep`), `src/bombadil/paths.py` (`standing_dir`, `user_units`), `src/bombadil/providers.py` (`base_prompt`), `src/bombadil/narrate.py`, `shell/ListFace.qml`, `shell/PillState.qml` (`noticeShown`, `_takeCard`)
> **Design:** [Passenger brief, piece 4](../design/passenger-brief.md#4-promises-that-keep-and-one-autopilot-list), and rule 5 of [its rules](../design/passenger-brief.md#the-rules): nothing runs on its own that is not in one list
> **Verified:** 2026-12-25 against the change that adds it, on top of `main` at `524ced4`: the tests named under [Tests](#tests), and `tests/standing/on_systemd.py` on systemd 263 in an Arch container with a real user manager. Not yet tried on an installed machine

A passenger has to be able to trust "I'll let you know". A model cannot keep that by itself: its process ends with the turn, and nothing wakes it. So a promise in Bombadil is a file that systemd acts on. It waits without `agentd` and without the AI, it is there after a restart, and it stands in one list the person can open with a word and stop with a press. If it is not in that list, it does not exist.

A **promise** speaks once and is gone. A **watcher** stays and speaks every time, until it is stopped.

## What the person sees

- **Asking.** "Tell me when the ISO in Downloads is complete", "remind me at five to call the dentist", "let me know whenever a PDF lands in Downloads". The line says "Making a note to tell you: …" or "Keeping an eye on …" while the agent sets it up, and the turn ends at once: nobody waits for it.
- **It comes true.** One line rises above the pill, and stays until it is put away, however long that takes and over a restart too. A line about a new file has Open. A watcher's line has Stop watching. A watcher that speaks again keeps to its one line, which then says how often: "c.pdf landed in Downloads · 3 times since 12:10", and Open is the folder.
- **It does not wait behind something else.** The line takes the place of "Claude is signed out", and of the sentence that stands under an open card once that has been read. While a turn runs it shows for eight seconds over the turn's line, and is there when the turn ends. A warning still comes first.
- **There are many.** Four lines are up at once. What had to make room for a newer one is not gone: it comes back when a place is free, the newest first.
- **It was missed.** When the time went by while the computer was off, the line comes at the next sign-in and says so: "Late, this was for 17:00: Call the dentist". One that was said on time and that nobody put away says what day it is from when it is said again: "From Tue 17:00: Call the dentist".
- **It cannot look.** A check that stopped working says one line, "I cannot check “The site is up”: curl: command not found", with Fix (a turn that mends the check) and Stop. A laptop that is offline for an evening, or shut for a weekend, is not such a case, and nothing is said.
- **The list.** `autopilot`, `what are you watching`, `my reminders` or `promises` in the pill opens one card with everything that runs on its own, in groups: Promises, Watching, Running now. Each row says how it looks ("Looks every 5 min, no AI"), whether it runs a command, when it last spoke and, for a time, when it comes. Pause and Stop are on the row; a click on the row opens the drawer with the person's own words, the check and what it last found. `pause new pdfs`, `resume new pdfs` and `stop watching new pdfs` do the same by name, and the answer says what stopped ("Stopped: The ISO is done. You will not be told."). None of this asks the model, so it works when the AI is resting. What could mean two things goes to the agent: a question ("cancel the dentist?"), a name that two rows have, and "stop" with the name of an app, a project or a session. With an app of the person's own called Reminders, `reminders` opens that app.
- **With the keyboard.** Tab in an empty pill goes to the first row of the open list, Tab walks on through the rows and their buttons, the list scrolls along, and Esc puts it away.

The words are plain and short because the person is reading them days later: the line is the sentence they asked to be told, not a report about a job.

## How it works

```mermaid
flowchart LR
    AGENT["the agent: promise, set_watcher"] -->|"standing-tool"| AGENTD["agentd: autopilot.py"]
    AGENTD -->|"standing.py writes"| UNITS["user units: .service, .timer, .path"]
    AGENTD -->|"and one folder each"| FOLDER["standing/kind-slug: check, said, due"]
    SYSTEMD["systemd --user"] -->|"runs"| UNITS
    UNITS -->|"ExecCondition"| CHECK["bombadil-check: one look"]
    CHECK -->|"it is so: writes said and due"| FOLDER
    CHECK -->|"exit 0"| FIRE["bombadil autopilot fire"]
    FIRE -->|"a time has come: writes due"| FOLDER
    FIRE -->|"standing-fire"| AGENTD
    AGENTD -->|"a line, or the list"| SHELL["the shell"]
```

1. **Keeping it.** The os-mcp tool sends one `standing-tool` line to `agentd`, which accepts it only from the running turn. `Standing.add` checks the words, the time or the check, and tries the check once in a unit of its own (`systemd-run --user --wait`). A check that does not work is refused with the reason, so the agent mends it while the person is there. A promise that is already true is not kept: the agent is told to say so now, or to write a check that can tell a new one from what is there. When the person presses Stop while the check is tried, nothing is kept.
2. **The units.** Then it writes `bombadil-<kind>-<slug>.service` and a `.timer`, a `.path` or both into `~/.config/systemd/user`, reloads and enables them. The service's `[X-Bombadil]` section holds the title, the line to say, the person's words and the turn that made it. systemd ignores sections whose name begins with `X-`, so the unit files are the registry and there is no second list that could disagree with what really runs.
3. **Waiting.** systemd does it. A promise for a time is an `OnCalendar=@<seconds>` timer with `Persistent=yes`, so a time that passed while the machine was off is caught up with. A check runs from the end of one look to the start of the next (`OnUnitInactiveSec`), so a slow look is never on top of another. That clock stands still while a laptop sleeps, so a look that comes every four hours or less often goes by the time of day instead: the timer asks once an hour, and `bombadil-check --every` lets the look through when its time has come, which also means that one that failed because the network was not up yet is tried again within the hour. A path is a `.path` unit, noticed within seconds, with a look every ten minutes beside it for a folder whose changes the kernel does not report (a network share). A path that ends in a pattern (`~/Downloads/*.pdf`) watches the folder and reports only the new files that match, in capitals or not.
4. **One look.** `bin/bombadil-check` is the service's `ExecCondition`. It runs the item's `check` for at most 30 seconds, in a folder of its own (`work`, so that no file a check writes can be taken for one of the item's), and decides: a promise speaks the first time it is so; a watcher speaks when it *becomes* so, and again when what the check prints is different. A look that finds nothing is one small shell process: no Python, no AI, and systemd shows the unit as skipped and not as failed. systemd starts nothing for a change that comes *while* the unit runs, so with a path a look is only the last one when nothing changed during it and nothing is on its way: a file that is still being written (it was written to in the last two seconds, or in the last minute and a program still has it open to write) is not there yet, and the check goes on looking, with pauses that grow to half a minute, until it is whole. A disk or a share that is unmounted leaves an empty folder; that is not taken for files that went, so nothing is news when it is mounted again.
5. **Coming true.** The look that finds it writes what the check printed (`said`), then `due`, and only then what it has seen, so a power cut in between repeats a look and loses nothing. `ExecStart` is `bombadil autopilot fire <name>`, which leaves `due` for a time that has come and pokes `agentd` with `standing-fire`. That message carries no words: `agentd` reads what is due from the folders, and reads them once whenever it starts, so with `agentd` away nothing is lost. A `due` that nobody has taken after a minute pokes again at the next look, a watcher with a path looks once more after it was told (`bombadil-check --after`), until there is nothing new; a fire that fails is tried again each minute (`Restart=on-failure`), and a promise whose time went by with nothing to show for it (a home folder copied to a new disk, where systemd has no record of the timer) is taken as due when `agentd` next looks (`Standing.overdue`).
6. **Saying it.** `Autopilot.fire` writes the line to `standing/lines.json` first, then removes the promise's units, then posts the notice (`keep`). Whatever breaks in between, the line is said at least once, and it is said again after a restart until the person puts it away (for 7 days). The words that place it in time (`Line.said`) are made when it is said and not when it came true. A notice that only made room for another ends with `room`, and `Autopilot` posts its line again when one ends. The agent hears of it at its next turn as a note, without the text a check printed, since that is somebody else's words.

```mermaid
sequenceDiagram
    participant S as systemd
    participant C as bombadil-check
    participant F as bombadil autopilot fire
    participant A as agentd
    participant P as the person
    S->>C: a look (timer or path)
    C-->>S: exit 1, not yet
    S->>C: the next look
    C->>C: writes said, then due, then what it has seen
    C-->>S: exit 0, it is so
    S->>F: ExecStart
    F->>A: standing-fire
    A->>A: line on the disk, then the promise's units go
    A->>P: one line above the pill, until it is put away
```

### Why units and files

- **Not a scheduler in `agentd`.** `agentd` restarts when it is updated and stops when it breaks. A promise must not depend on it.
- **Not transient units.** What `systemd-run --on-calendar` makes lives in the runtime directory and is gone at a restart. That is right for a background job ([the desk](desk.md)) and wrong for a promise.
- **Not the vendors' own schedulers.** Those of a `claude -p` run end with its process, and nobody sees them.
- **No AI in a look.** A check that asked a model every five minutes would spend the person's plan on nothing. What needs judgment is a turn, and that is what a routine is (Designed).
- **Its doing is the agent's.** The units, the first look and the jobs they start have names `procs.AGENT_SCOPES` knows, so a press, a chip or a `bombadil ask` from a check or a command is never taken for the person's ([who may do what](../security-model.md)).

## Interfaces other pieces depend on

| Interface | What it is |
|---|---|
| `promise(title, say, at? \| path? \| check?, every?, run?)` | os-mcp tool: tell the user once |
| `set_watcher(title, say, path? and/or check?, every?, run?)` | os-mcp tool: tell the user every time |
| `autopilot(op, name?)` | os-mcp tool: `list`, `pause`, `resume`, `stop` |
| `{"type": "standing-tool", "id", "turn", "op", ...}` | the three tools' line to `agentd`, answered with `standing-result` (`id`, `ok`, `text`) to the sender only |
| `{"type": "standing-fire"}` | something is due; sent by `bombadil autopilot fire`. It names nothing, so all it can do is have `agentd` read its folders |
| `keep` on a `notice`, `room` on a `notice_end`, `refresh` on a `card` | a line the person asked for; it only made room for another; the open card's rows again, for a bar that still has it |
| `bombadil autopilot [list]`, `show NAME`, `pause\|resume\|stop NAME`, `fire NAME` | the same list in a terminal. It reads the units itself, so it works with `agentd` down |
| `bombadil-check [--path PATH] [--every SECONDS] FOLDER`, with `--first` or `--after` | a look, and with a path the ones after it while something is on its way; 0 is "tell the user", 1 is "not now" |
| a `list` card with `id` and `source` `autopilot` | the list, with `section` on each row and the row actions `pause`, `resume` and `stop` ([cards](cards-and-pictures.md)) |
| `Autopilot.own` and `Autopilot.schedule` | watchers that ship with Bombadil, see [below](#a-watcher-of-bombadils-own) |

A check is a script that ends with 0 when it is so and 1 when it is not. Anything else means it could not look. What it prints is what `{out}` in `say` stands for (the last line; for a folder, the new files' names) and what `run` finds in `$OUT` (for a folder, the full paths, one a line). `run` is kept and started exactly as it was given.

`path` is a folder (each new file in it), the last part of it a pattern with `*` and `?` (`~/Downloads/*.pdf`: each new file like that), or one file (when it appears or changes). What was there before does not count.

`at` takes `17:00` (the next one), `2026-12-31 09:00` or `+90m`. A time is this machine's, in the zone it has at that moment (`_zone` reads it again each time, since it can be set while `agentd` runs), and it is kept as seconds since 1970, so a later change of zone does not move it.

### Limits

| Limit | Value | Where |
|---|---|---|
| Promises and watchers kept at once | 50 | `MAX_ITEMS` |
| A look | 30 s, 20 MB written; of what it prints the last 64 KB, from the start of a line | `bin/bombadil-check` |
| New files in one look | about 60 KB of paths; the rest are the next look's | `standing._LAND` |
| Between two looks | 15 s at the least, 7 days at the most; a promise looks every 60 s and a watcher every 300 s when nobody said | `MIN_EVERY`, `MAX_EVERY`, `EVERY` |
| A path, looked at anyway | every 600 s | `PATH_EVERY` |
| Late | the line says so from 120 s after the time | `LATE` |
| A line nobody put away | said again for 7 days | `KEEP_LINES` |
| A file is whole | nothing written for 2 s and no program of the person's has it open to write, or nothing written for a minute | `standing._WRITTEN` |
| Looks while something is on its way | the pause grows with the wait, to 30 s | `bin/bombadil-check` |
| A look by the time of day | from every 4 hours up (`SELDOM`) | `standing.py` |
| "I cannot check" | at the second look in a row that cannot run (126 or 127), or after a day and at least five looks without one that worked | `bin/bombadil-check` |
| Lines on screen | 4 with the other notices (`MAX_NOTICES`); the rest wait on the disk | `notices.py` |
| Furthest time | two years | `FARTHEST` |
| Rows on the card | 40; the rest are counted in its sentence | `MAX_ROWS` |

## Where state lives

| Path | What it holds |
|---|---|
| `~/.config/systemd/user/bombadil-{promise,watch}-<slug>.{service,timer,path}` | the registry. `BOMBADIL_UNITS` moves it for a test |
| `~/.local/state/bombadil/standing/<kind>-<slug>/` | one folder each, mode 0700 |
| … `check`, `run` | the script that looks; the command that starts when it comes true (read only when the unit says `Runs=yes`) |
| … `work/` | where the check runs, with what it writes there, and for a path `seen`, what was there |
| … `was`, `said` | how the last look ended, and what it printed when it last spoke |
| … `fails`, `broken` | looks in a row that could not look and since when; what to tell the user about it |
| … `looked` | (its time) the last look that worked, for the ones that look seldom |
| … `due`, `paused`, `last.json` | it came true and `agentd` has not read it; the person paused it; when it last spoke |
| `~/.local/state/bombadil/standing/lines.json` | the lines nobody has put away: the words, when they came true, the time they were for, what Open opens, and how often it has spoken since when |

A pause is `systemctl --user disable --now` and the `paused` file, so it holds over a restart. Stop removes the units, what systemd remembers of them (`systemctl clean --what=state`) and the folder. An install from the USB stick brings both folders along (`install/carry.list`).

## Principles it keeps

- **[Nothing runs that the person cannot see and stop](../principles.md).** Every item is a row with a Stop, the row opens to the script itself, and `systemctl --user list-timers` shows the same.
- **A promise is a unit or it is not made.** The prompt forbids "I'll let you know" in words alone, and the tools say the same in their descriptions.
- **It is said, not repeated, and never dropped.** One item has one line. What is still true is not news. Nothing but the person takes a line away.
- **Late is said, never hidden.**
- **Other people's words stay data.** What a check printed is shown to the person and never put into a prompt. Fix sends the agent to the script and does not quote its output. The drawer takes out what a terminal would obey.
- **Local first.** The word, the card, the names, Pause and Stop work with no model and no network.
- **Cheap at rest.** A look is a shell process with `Nice=10`, timers get slack (a tenth of their period, at most a minute) so systemd can wake the machine once for several, and nothing polls while there is nothing to watch ([idle cost](idle-cost.md)).

What this does not protect from is in [the security model](../security-model.md): a check runs as the person, with their rights apart from `NoNewPrivileges`, and a `run` command with all of them, exactly as a command the agent runs in a turn does. So the line says while it is being set up that a command will run, with the mark that command would have now, and the row says it too.

## Extending it

### A watcher of Bombadil's own

A piece of Bombadil that has to act at times that change (a line before a meeting) declares a watcher and gives it times. It gets a row in the list with Pause, wakes without a poll, and does not invent a second scheduler.

```python
# once, when agentd is made
self.autopilot.own("meetings", "Meeting lines", self._meeting_due, note="speaks 10 min before each meeting, no AI")

# whenever the calendar changes: the same times again cost nothing, and a pause stays a pause
await self.autopilot.schedule("meetings", [t1, t2, t3])

async def _meeting_due(self, due: float, late: float) -> None:
    ...   # what to say is yours; late is how many seconds ago the time was
```

`late=False` (the default) lets go of a time missed by more than ten minutes, since a line about a meeting that is over helps nobody; `late=True` brings it whenever the machine is back. At most 64 times are kept, the nearest first, so call `schedule` again when some have passed. An own watcher has Pause and no Stop.

### Another trigger

A trigger is a unit that starts the item's `.service`. Add its text in `Standing.trigger_texts`, its extension in `_TRIGGERS`, and its words in `how`. Prefer what systemd has (`OnCalendar`, `PathChanged`, a `.socket`) over a loop in a check. Try it with `tests/standing/on_systemd.py`: what a unit does after a restart is not visible in a unit test.

### Another button or group

A row is made in `item_row` or `job_row`; its `section` is the heading above it. An action needs its name in `cards.ACTIONS`, and `Autopilot._act` does it. Whatever it does has to be possible by name in the pill as well.

## Tests

- `tests/test_standing.py`: times, words, slugs, the text of every unit, the first look, pausing, stopping, own watchers, what happens when it stops between two steps, and `bin/bombadil-check` and the two path scripts run for real in a temporary folder.
- `tests/test_autopilot.py`: the lines, the list, the buttons, the tools and the words through a real `agentd` with a stand-in for systemd, and what happens when `agentd` dies between the steps.
- `tests/test_connect_cards_qml.py` and `tests/test_pill_qml.py`: the card in the shell, its groups, its buttons and the keyboard; when the line takes the place of another.
- `tests/standing/on_systemd.py` runs the whole path on a real user manager in about a minute: a time that comes, a file that lands and one that was not meant, a command and whose doing it is, files that land close after one another, a download that is slow and stalls, `agentd` away, a time missed while the manager was off, a check every 15 seconds, pause and resume, and that nothing is left behind. pytest does not collect it, because it needs `systemd --user`. On an installed Bombadil, or in any Arch container whose first process is systemd, run it as a normal user who has a session (`loginctl enable-linger`):

```sh
XDG_RUNTIME_DIR=/run/user/$(id -u) python3 tests/standing/on_systemd.py
```

It makes its own units, state folder and socket, and removes them.

## Known gaps

- **Routines are not built.** "Every night, clear old installers out of Downloads" has no tool yet, so the agent has to say it cannot. Designed in [the brief](../design/passenger-brief.md#4-promises-that-keep-and-one-autopilot-list), with "hold everything" and the machine's own upkeep as rows.
- **Only the prompt stops a promise in words alone.** The Stop hook that catches "I'll let you know" with no `promise` call behind it is Designed.
- **Undo does not take a promise back.** A restore point covers the system and not the home folder ([restore points](restore-points.md)), so undoing the turn that made one leaves it; Stop is in the list.
- **The Away card does not mention what spoke** while the person was away. The line itself waits above the pill.
- **A watcher is not told about a change that came and went between two looks.** Only a path is noticed at once.
- **A file another machine writes to a share** counts as whole two seconds after the last bytes: nobody here can see who has it open.
- **A folder is watched and not the folders in it.** The agent can write a check for a tree.
- **The machine has to be on.** Nothing wakes a sleeping laptop; what was missed is said when it wakes.
