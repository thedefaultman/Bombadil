# Autopilot: promises, watchers, routines and the one list

> **Status:** Shipped. Promises ("tell me when the ISO is done"), watchers ("tell me whenever a PDF lands in Downloads"), routines ("every night, do this"), the one list with Pause, Resume and Stop, "hold everything", the machine's own care in the list, the check that catches a promise made in words alone, and the interface for watchers of Bombadil's own. What is missing is under [Known gaps](#known-gaps)
> **Code:** `src/bombadil/standing.py`, `src/bombadil/autopilot.py`, `src/bombadil/routines.py`, `src/bombadil/upkeep.py`, `bin/bombadil-check`, `bin/bombadil-promise-check`, `bin/bombadil` (`autopilot`), `src/bombadil/agentd.py` (`_standing_tool`, `_autopilot_*`, `_routine_*`, `_presence`, `_away_undo`, `_ask_as`, `_meeting_due`), `src/bombadil/launcher.py` (`AUTOPILOT_COMMANDS`, `HOLD_WORDS`, `_kept_action`, `undoes`, `undone_turns`), `src/bombadil/away.py` (`_routine_item`, `undoes`), `src/bombadil/jobs.py` (`start` with `out`), `src/bombadil/procs.py` (`AGENT_SCOPES`), `src/bombadil/mcp_server.py` (`promise`, `set_watcher`, `set_routine`, `autopilot`), `src/bombadil/cards.py` (`validate_list`), `src/bombadil/notices.py` (`keep`, `reword`), `src/bombadil/paths.py` (`standing_dir`, `user_units`), `src/bombadil/providers.py` (`base_prompt`, `PROMISE_HOOK`, `LATER_TOOLS`), `src/bombadil/narrate.py`, `packaging/bombadil/root/etc/codex/requirements.toml`, `packaging/bombadil/root/usr/lib/systemd/system/timer.d/50-bombadil-hold.conf`, `shell/ListFace.qml`, `shell/KeptChip.qml`, `shell/PillState.qml` (`noticeShown`, `_takeCard`, `kept`), `shell/DeskState.qml` (`_awayAct`)
> **Design:** [Passenger brief, piece 4](../design/passenger-brief.md#4-promises-that-keep-and-one-autopilot-list), and rule 5 of [its rules](../design/passenger-brief.md#the-rules): nothing runs on its own that is not in one list
> **Verified:** 2026-12-25 against the change that adds it, on top of `main` at `169135e`: the tests named under [Tests](#tests), `tests/standing/on_systemd.py` on systemd 263 in an Arch container with a real user manager, "hold everything" there over a restart, the headless desktop (`tests/desktop/run.sh`), and the promise check with the real Claude Code 2.1.358 against a stand-in for the API. Not yet tried on an installed machine. The own watcher `meetings`, `Notices.reword` and which own watchers are listed were checked on 2026-12-25 in the code that holds the calendar too: `tests/test_autopilot.py`, `tests/test_standing.py`, `tests/test_notices.py` and `test_the_line_before_a_meeting_is_a_watcher_of_autopilots` passed, and `meetings` has not been run on a real systemd, and the check not with a real Codex. On 2026-12-25 what several tasks at once change for routines and for undo was read in `agentd.py` and `launcher.py`

A passenger has to be able to trust "I'll let you know". A model cannot keep that by itself: its process ends with the turn, and nothing wakes it. So a promise in Bombadil is a file that systemd acts on. It waits without `agentd` and without the AI, it is there after a restart, and it stands in one list the person can open with a word and stop with a press. If it is not in that list, it does not exist.

A **promise** speaks once and is gone. A **watcher** stays and speaks every time, until it is stopped. A **routine** does something again and again: it is the person's own ask with a time attached.

## What the person sees

- **Asking.** "Tell me when the ISO in Downloads is complete", "remind me at five to call the dentist", "let me know whenever a PDF lands in Downloads". The line says "Making a note to tell you: …" or "Keeping an eye on …" while the agent sets it up, and the turn ends at once: nobody waits for it.
- **It comes true.** One line rises above the pill, and stays until it is put away, however long that takes and over a restart too. A line about a new file has Open. A watcher's line has Stop watching. A watcher that speaks again keeps to its one line, which then says how often: "c.pdf landed in Downloads · 3 times since 12:10", and Open is the folder.
- **It does not wait behind something else.** The line takes the place of "Claude is signed out", and of the sentence that stands under an open card once that has been read. While a turn runs it shows for eight seconds over the turn's line, and is there when the turn ends. A warning still comes first.
- **There are many.** Four lines are up at once. What had to make room for a newer one is not gone: it comes back when a place is free, the newest first.
- **It was missed.** When the time went by while the computer was off, the line comes at the next sign-in and says so: "Late, this was for 17:00: Call the dentist". One that was said on time and that nobody put away says what day it is from when it is said again: "From Tue 17:00: Call the dentist".
- **It cannot look.** A check that stopped working says one line, "I cannot check “The site is up”: curl: command not found", with Fix (a turn that mends the check) and Stop. A laptop that is offline for an evening, or shut for a weekend, is not such a case, and nothing is said.
- **"Every night, clear old installers out of Downloads."** The agent does it at once, while the person watches, and then says "I'll do this every night at 22:00". Beside that line stands a small chip with a clock, "Clear old installers · Every night at 22:00", and Stop. After ten seconds it slides down into the dot (never under the pointer), so one sees where it went. A promise and a watcher get the same chip.
- **It runs while nobody is there.** Later runs wait until nobody has touched the computer for five minutes, on any screen, and come one at a time after whatever the person asked, with nothing else running beside them. A routine whose hour the person named ("at nine, exactly") runs at that hour. Each run is an ordinary turn, with its own restore point, its steps and its row in the log, under the routine's name. Back at the computer, the desk's Away card says what ran and how it ended, with Undo when the run changed the system and is still the last thing that did. A routine that was asked to report ("every morning, tell me what is new") puts its answer above the pill, with its steps behind Steps.
- **It does not work.** One failed run is a note in its row. After two in a row the routine is paused and one line says so, with Fix and Stop; it stays until it is pressed or put away, over a restart too, since a routine runs when nobody is there to read it. Fix is a turn that finds out why, and puts a mended routine in the place of the old one or resumes it. Being offline, signed out or out of plan is not a failure: it waits, and runs once when it can. `run clear old installers` tries it at once, and one that is paused runs that once and stays paused.
- **"Hold everything."** Routines and the machine's care wait until "resume everything", over a restart too. Promises and watchers go on, since they only speak, and so do the lines before a meeting and the looks at a calendar. The first row of the list says that everything is held, and since when, with Resume. What is paused or stopped while everything is held does not start with the rest.
- **The list.** `autopilot`, `what are you watching`, `my reminders` or `promises` in the pill opens one card with everything that runs on its own, in groups: Routines, Promises, Watching, Running now, The machine's care (telling the disk what is free, clearing old restore points: anything the system has on a timer) and Something else (a timer that somebody made by hand, for the system or for themselves, and a crontab). Each row says how it looks ("Looks every 5 min, no AI"), whether it runs a command, when it last spoke and, for a time, when it comes. Pause and Stop are on the row; a click on the row opens the drawer with the person's own words, the check and what it last found, or for the machine's care its unit files. `pause new pdfs`, `resume new pdfs`, `stop watching new pdfs` and `run clear old installers` do the same by name, and the answer says what stopped ("Stopped: The ISO is done. You will not be told."). None of this asks the model, so it works when the AI is resting. The machine's care answers to its words too (`pause clear old restore points`) and to its unit's name. What could mean two things goes to the agent: a question ("cancel the dentist?"), a name that two rows have, and "stop" with the name of an app, a project or a session. With an app of the person's own called Reminders, `reminders` opens that app.
- **What Bombadil keeps itself.** With a calendar connected, Watching also has the row "Meeting lines": "Before each meeting, no AI", with the time the next line comes. It is there while a meeting with a line is ahead, or while it is paused, and it has Pause and no Stop: `pause meeting lines` lasts until it is resumed, and `stop meeting lines` is a pause too.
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

1. **Keeping it.** The os-mcp tool sends one `standing-tool` line to `agentd`, which accepts it only from a turn that is running. `Standing.add` checks the words, the time or the check, and tries the check once in a unit of its own (`systemd-run --user --wait`). A check that does not work is refused with the reason, so the agent mends it while the person is there. A promise that is already true is not kept: the agent is told to say so now, or to write a check that can tell a new one from what is there. When the person presses Stop while the check is tried, nothing is kept.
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

### A routine's run

A routine is a service and an `OnCalendar` timer like a promise for a time, with `When`, `Exact`, `Tell` and `Model` in its `[X-Bombadil]` section, and `run` in its folder: a command, or what the AI is asked each time. The agent is told to prefer a command, which costs no AI. `Persistent=yes` brings a night that was missed at the next sign-in, once.

When its time comes, `due` is left like for a promise, and it *stays* there until `agentd` can run it. `AgentD._routines_soon` looks when something may have changed: a word from a unit, the person leaving, the end of a turn, the AI coming back, "resume everything", `run <name>`. `Standing.next_routine` then picks the one that has waited longest and may run: not paused, nothing held, the person away (or the hour named, or the run asked for), and the AI ready if it needs it. With no way to the AI, one that is a command goes ahead of one that asks it. The worker looks once more, under the lock, when it takes the turn (`Standing.begin`): a routine that was stopped, paused or held in between, or whose person is back, does not begin and stays due.

A run that something else cut off (the plan's limit, a sign-in that was gone) does not wait in the queue, where nothing would look at it again. `Standing.again` makes it due as it was, on the disk, so everything above holds for its next try as well: a stop is a stop, a restart loses nothing, and it runs once, however many of its times went by.

```mermaid
stateDiagram-v2
    [*] --> Waiting
    Waiting --> Due: its time (systemd), or "run it"
    Due --> Running: nobody there, nothing else runs, nothing held
    Running --> Waiting: it worked, or the person stopped it
    Running --> Due: the plan's limit, or a sign-in that is gone
    Running --> Waiting: the first failure in a row
    Running --> Paused: the second, and one line says so
    Paused --> Waiting: resume, or a new one in its place (Fix)
    Paused --> Running: "run it", once, and it stays paused
```

- **It is a turn.** `_routine_start` puts it in the queue. It starts only when nothing else runs, and nothing starts beside it: an ask typed meanwhile waits (`AgentD._may_start`, [several tasks at once](../design/several-tasks.md#what-starts-and-what-waits)). That it is a routine is known by its place in `_routines`, and `turn()` marks it `asked_by: "routine"` from that, so nothing in it counts as the person's own word: not for the desk, not for an address, and not for another routine. A command goes the way of `!command`. Everywhere the turn is shown it is called by the routine's title; what it was told is what a click on its row in Autopilot opens. It is refused the eight browser tools, because nobody watches it ([browser hands](browser-hands.md#who-has-the-browser)): what needs a page in the browser is named in its closing line and waits for the person's own ask.
- **In a conversation of its own.** The AI starts fresh each time and is told what it is, when it runs, what the person said when they set it up, and that nobody is there to answer (`routines.told`). Its conversation is dropped after the run: the person's own goes on where it was, and does not count as a reader of the mail a routine read ([mail](mail.md)). The person's next turn hears one sentence: that it ran, whether it worked, and where its steps are.
- **How it went** is the outcome of the turn: the CLI's result, or a command's exit status. A run longer than an hour is ended, and that is a failure. One the person stops is not. One the plan's limit cuts off is no failure: it is due again, and told then what the tries before had done. What the person did meanwhile counts: paused while it ran, it does not come back, and held, it waits with the rest. One that finds the sign-in gone runs once more after it; when that says the same, it has failed.
- **Two failures** pause it. The line that says so is on the disk before the pause is (`Line.failed` in `lines.json`). Fix begins a turn that may do two things nobody typed: resume that one item, and call `set_routine` under its title, which puts the new one in its place (`Standing._replace_routine`: the person's words, the turn that made it, and `exact` and `tell` where the call leaves them out, stay, and until the new one stands the old one does). The line goes when the routine is resumed or stopped, by a press, a word or the `bombadil` command (`Standing.gave_up`, looked at whenever `agentd` reads what is due). What the run printed is not in the prompt, only where its steps are.
- **Undo** in the Away card names the turn it means. `agentd` checks at the press that "undo" would still take back exactly that one (`Launcher.undoes`), and otherwise says that something else ran after it. A run counts whatever it seems to have done: what a script changes is not to be seen from outside, and an undo that goes past it would take back more than the person asked for. As for any turn, `undo` takes the system back at the next restart and puts back at once the files of the home folder that the run changed ([undo for your own files](home-undo.md)); a routine is still told to move files to the trash and not to delete them.
- **A disk that is full or cannot be written** may be what a routine is there to mend, so it runs, and how it went is said and counted in memory (`Standing.ended`). One that cannot be taken off what is due does not begin, as it would run again and again; `agentd` looks again ten minutes later, and goes on with what the person asks.
- **Undoing the turn that made something** takes it out of the list as well: `[X-Bombadil]` holds the number of that turn, and the answer says what is gone. When turns ran together on the restore point that is taken back, what each of them made goes. Turns are counted from one again after an install, so what was made before that turn's restore point was taken is left alone. When undo finds a turn that the waiting restart takes back anyway, what that turn had made goes too.

### Holding everything, and the machine's care

`upkeep.py` asks systemd what else runs on a timer. Where a unit's file is decides what it is:

| The file | In the list | What can be done |
|---|---|---|
| in a package's folder (`/usr/lib/systemd`), of the system or of the person's session | The machine's care, in plain words where `WORDS` knows it | Pause (`systemctl mask --now`, which holds over a restart) and Resume |
| in `/etc/systemd/system` or the person's home folder, or made by `systemd-run` | Something else, by its name | Stop, and the answer says what brings it back |
| a crontab | Something else, with how many lines it has | nothing here: `crontab -e` |

A timer whose service runs at this moment has no next time, so which timers there are is read from the units (`list-units`) and only when from `list-timers`.

"Hold everything" writes `standing/held.json`, with the system's timers that were on, and then stops those with `sudo`. In that order, so that what was stopped is always known. Said again, it stops what goes on all the same: what `sudo` refused the first time, or what was started since. Stopping lasts until a restart. Over a restart the package's drop-in for every timer of the system holds them: `timer.d/50-bombadil-hold.conf` is one condition, that nobody's `held.json` is there. Without it, each timer that catches up (`Persistent=`) would run its service at the start, before `agentd` is there to say no. Where the drop-in is not installed (a checkout), `agentd` stops the timers again when it starts.

"Resume everything" removes `held.json` and then starts what it named. systemd starts none of several units when one of them cannot be, so then each is started by itself; one that is masked or gone is left, and any other that will not start is named in the answer. It starts by itself at the next restart, since a hold never masks and never disables. A timer that somebody switched on meanwhile starts with the rest: systemd kept it from starting without a word, and its condition says so. If `held.json` were lost, the machine's care would simply run again. If it is there and cannot be read, everything still counts as held, and then what starts with the computer is started (`timers.target`).

One that `systemd-run` made is not held: stopping it is the end of it, and what it was for would never happen.

### The check for a promise in words alone

Both CLIs run `bin/bombadil-promise-check` when a turn is about to end (a Stop hook: `--settings` for Claude Code, `requirements.toml` for Codex, where it does nothing outside the machine's own agent). When the last message says "I'll let you know", "I'll remind you", "I'll keep an eye on it" and the like, outside quotes and code, and `agentd` answers that this turn has kept nothing and started no job, the agent is told so once and goes on: it keeps the promise, or says plainly that it will not. It never asks twice in a turn, says nothing while a helper or a command still works in the background, and with no `agentd`, or anything else out of the ordinary, the turn just ends. Claude Code's own tools for coming back later (`Claude.LATER_TOOLS`) are switched off for the machine's agent, since they end with its process.

### Why units and files

- **Not a scheduler in `agentd`.** `agentd` restarts when it is updated and stops when it breaks. A promise must not depend on it.
- **Not transient units.** What `systemd-run --on-calendar` makes lives in the runtime directory and is gone at a restart. That is right for a background job ([the desk](desk.md)) and wrong for a promise.
- **Not the vendors' own schedulers.** Those of a `claude -p` run end with its process, and nobody sees them.
- **No AI in a look.** A check that asked a model every five minutes would spend the person's plan on nothing. What needs judgment is a turn, and that is what a routine is.
- **Its doing is the agent's.** The units, the first look and the jobs they start have names `procs.AGENT_SCOPES` knows, so a press, a chip or a `bombadil ask` from a check or a command is never taken for the person's ([who may do what](../security-model.md)).

## Interfaces other pieces depend on

| Interface | What it is |
|---|---|
| `promise(title, say, at? \| path? \| check?, every?, run?)` | os-mcp tool: tell the user once |
| `set_watcher(title, say, path? and/or check?, every?, run?)` | os-mcp tool: tell the user every time |
| `set_routine(title, when, do \| run, exact?, tell?)` | os-mcp tool: do something again and again. `when` is systemd's calendar, `do` what the AI is asked, `run` a command |
| `autopilot(op, name?)` | os-mcp tool: `list`, `pause`, `resume`, `stop`, `run`, `hold`, `release`. What makes something run (`resume`, `run`, `release`) only in a turn the person typed, or for the one item whose Fix began the turn |
| `{"type": "standing-tool", "id", "turn", "op", ...}` | the four tools' line to `agentd`, answered with `standing-result` (`id`, `ok`, `text`) to the sender only. `op: "followed"` is the promise check's question |
| `kept` on `turn_end` | what the turn kept and is still kept when it ends: `[{name, title, when}]`, for the chips |
| `{"type": "away", "op": "undo", "key": "turn:N"}` | Undo in the Away card |
| `{"type": "standing-fire"}` | something is due; sent by `bombadil autopilot fire`. It names nothing, so all it can do is have `agentd` read its folders |
| `keep` on a `notice`, `room` on a `notice_end`, `refresh` on a `card` | a line the person asked for; it only made room for another; the open card's rows again, for a bar that still has it |
| `bombadil autopilot [list]`, `show NAME`, `pause\|resume\|stop\|run NAME`, `hold`, `release`, `fire NAME` | the same list in a terminal. It reads the units itself, so it works with `agentd` down |
| `bombadil-check [--path PATH] [--every SECONDS] FOLDER`, with `--first` or `--after` | a look, and with a path the ones after it while something is on its way; 0 is "tell the user", 1 is "not now" |
| a `list` card with `id` and `source` `autopilot` | the list, with `section` on each row and the row actions `pause`, `resume` and `stop` ([cards](cards-and-pictures.md)) |
| `Autopilot.own` and `Autopilot.schedule` | watchers that ship with Bombadil, see [below](#a-watcher-of-bombadils-own) |
| `Notices.reword(id, line, actions)` | the line that is up, in the words of the moment and with the chips that go with them: a countdown, which is the same news and is not put before newer ones |

`when` is a calendar time as `systemd-analyze calendar` reads it (`*-*-* 22:00`, `Mon..Fri 09:00`, `*-*-01 07:00`), and is kept the way systemd writes it. `standing.in_words` says the common ones as a person would ("every night at 22:00", "on weekdays at 09:00") and shows the others as they are.

A check is a script that ends with 0 when it is so and 1 when it is not. Anything else means it could not look. What it prints is what `{out}` in `say` stands for (the last line; for a folder, the new files' names) and what `run` finds in `$OUT` (for a folder, the full paths, one a line). `run` is kept and started exactly as it was given.

`path` is a folder (each new file in it), the last part of it a pattern with `*` and `?` (`~/Downloads/*.pdf`: each new file like that), or one file (when it appears or changes). What was there before does not count.

`at` takes `17:00` (the next one), `2026-12-31 09:00` or `+90m`. A time is this machine's, in the zone it has at that moment (`_zone` reads it again each time, since it can be set while `agentd` runs), and it is kept as seconds since 1970, so a later change of zone does not move it.

### Limits

| Limit | Value | Where |
|---|---|---|
| Promises, watchers and routines kept at once | 50 | `MAX_ITEMS` |
| A look | 30 s, 20 MB written; of what it prints the last 64 KB, from the start of a line | `bin/bombadil-check` |
| New files in one look | about 60 KB of paths; the rest are the next look's | `standing._LAND` |
| Between two looks | 15 s at the least, 7 days at the most; a promise looks every 60 s and a watcher every 300 s when nobody said | `MIN_EVERY`, `MAX_EVERY`, `EVERY` |
| A path, looked at anyway | every 600 s | `PATH_EVERY` |
| Between two runs of a routine | 1 h at the least when it asks the AI, 15 min for a command | `GAP_AI`, `GAP` |
| A routine's run | 1 h; then it is ended and has failed | `routines.LONGEST` |
| Failed runs in a row | 2, then it is paused | `GIVE_UP` |
| "Away" | 5 minutes without a touch, on every screen (`IDLE_SECONDS`) | `voice.py`, `AgentD._is_away` |
| No way to the AI | a routine that needs it tries again after 10 min | `agentd.ROUTINE_RETRY` |
| The chip | 10 s | `PillState.keptFor` |
| Late | the line says so from 120 s after the time | `LATE` |
| A line nobody put away | said again for 7 days | `KEEP_LINES` |
| A file is whole | nothing written for 2 s and no program of the person's has it open to write, or nothing written for a minute | `standing._WRITTEN` |
| Looks while something is on its way | the pause grows with the wait, to 30 s | `bin/bombadil-check` |
| A look by the time of day | from every 4 hours up (`SELDOM`) | `standing.py` |
| "I cannot check" | at the second look in a row that cannot run (126 or 127), or after a day and at least five looks without one that worked | `bin/bombadil-check` |
| Lines on screen | 4 with the other notices (`MAX_NOTICES`); the rest wait on the disk | `notices.py` |
| Furthest time | two years | `FARTHEST` |
| Times of a watcher of Bombadil's own | the nearest 64; one that came more than 600 s ago is let go unless it is declared with `late=True` | `MAX_TIMES`, `OWN_LATE` |
| Rows on the card | 40; the rest are counted in its sentence | `MAX_ROWS` |

## Where state lives

| Path | What it holds |
|---|---|
| `~/.config/systemd/user/bombadil-{promise,watch,routine}-<slug>.{service,timer,path}` | the registry, `bombadil-watch-meetings` of Bombadil's own among them. `BOMBADIL_UNITS` moves it for a test |
| `~/.local/state/bombadil/standing/<kind>-<slug>/` | one folder each, mode 0700 |
| … `check`, `run` | the script that looks; the command that starts when it comes true (read only when the unit says `Runs=yes`); for a routine, its command or what the AI is asked |
| … `work/` | where the check runs, with what it writes there, and for a path `seen`, what was there |
| … `was`, `said` | how the last look ended, and what it printed when it last spoke |
| … `fails`, `broken` | looks in a row that could not look and since when; what to tell the user about it |
| … `looked` | (its time) the last look that worked, for the ones that look seldom |
| … `due`, `paused`, `half`, `last.json` | it came true and `agentd` has not read it; the person paused it; its units are being written and systemd has not taken them yet; when it last spoke, or how a routine's last run went, whether it has said how yet (`unfinished`) and how many in a row have failed |
| … `asked` | somebody asked for a routine to run now, so it waits neither until they are away nor for a pause or a hold to end |
| `~/.local/state/bombadil/standing/held.json` | since when everything is held, and the system's timers that were stopped for it. While it is there no timer of the system starts |
| `~/.local/state/bombadil/standing/lines.json` | the lines nobody has put away: the words, when they came true, the time they were for, what Open opens, how often it has spoken since when, and whether it says that a routine was paused |

A pause is `systemctl --user disable --now` and the `paused` file, so it holds over a restart. Stop removes the units, what systemd remembers of them (`systemctl clean --what=state`) and the folder. An install from the USB stick brings both folders along (`install/carry.list`).

## Principles it keeps

- **[Nothing runs that the person cannot see and stop](../principles.md).** Every item is a row with a Stop, the row opens to the script itself, and `systemctl --user list-timers` shows the same.
- **A promise is a unit or it is not made.** The prompt forbids "I'll let you know" in words alone, and a hook catches it when it is said all the same.
- **The agent never starts work on its own.** A routine is kept, resumed or run by the agent only in a turn the person typed, a hold is lifted only there, and one routine cannot make another. An app's ask and a coding session's are not typed. What makes less run (stop, pause, hold) needs nothing.
- **A run can be watched, stopped and taken back** like any turn.
- **It is said, not repeated, and never dropped.** One item has one line. What is still true is not news. Nothing but the person takes a line away.
- **Late is said, never hidden.**
- **Other people's words stay data.** What a check or a routine's run printed is shown to the person and never put into a prompt, nor into the list the agent gets. Fix sends the agent to the script or the steps and does not quote them. The drawer takes out what a terminal would obey.
- **Local first.** The word, the card, the names, Pause and Stop work with no model and no network.
- **Cheap at rest.** A look is a shell process with `Nice=10`, timers get slack (a tenth of their period, at most a minute) so systemd can wake the machine once for several, and nothing polls while there is nothing to watch ([idle cost](idle-cost.md)).

What this does not protect from is in [the security model](../security-model.md): a check runs as the person, with their rights apart from `NoNewPrivileges`, and a `run` command with all of them, exactly as a command the agent runs in a turn does. So the line says while it is being set up that a command will run, with the mark that command would have now, and the row says it too.

## Extending it

### A watcher of Bombadil's own

A piece of Bombadil that has to act at times that change declares a watcher and gives it times. It gets a row in the list with Pause, wakes without a poll, and does not invent a second scheduler. There is one: `meetings`, "Meeting lines", for the line before each meeting. The times are worked out from the copy of the calendar (`src/bombadil/agenda.py`, `Agenda.plan`), and what the line says is in [agentd's page](agentd.md#the-day).

```python
# once, when agentd is made (src/bombadil/agentd.py)
self.autopilot.own("meetings", "Meeting lines", self._meeting_due, note="before each meeting, no AI", late=True)
self.agenda.schedule = functools.partial(self.autopilot.schedule, "meetings")

# whenever the calendar changes: the same times again cost nothing, and a pause stays a pause
await self.schedule(times)

async def _meeting_due(self, due: float, late: float):
    self._background(self.agenda.meeting(due, late))   # what to say is yours; late is how many seconds ago the time was
```

- **What is yours.** The function is awaited for each time as it comes, and one that raises is a line in the log and no more: its next time still comes. Ask again what is true before you speak, as `Agenda.meeting` asks the copy, because the times are a plan and a meeting moves. Do not make the others wait: `_meeting_due` starts its work in the background. "Hold everything" does not hold it: a pause of its own row does.
- **A time that was missed.** `late=False` (the default) lets go of a time missed by more than ten minutes. `late=True` brings it whenever the machine is back, and is for a piece that can tell by itself whether there is still something to say. `meetings` is one: a laptop opened four minutes into a meeting still gets the line, and one opened after lunch does not.
- **The times.** Only times ahead are kept, at most 64, the nearest first, so call `schedule` again when some have passed. A time that has just come stays until it was told. When the last time told lies in the future, because the clock was ahead and has been set right since, the times of the last ten minutes (`OWN_LATE`) are told instead of none (`standing._up_to`). The next `schedule` writes `last.json` anew then, with the present time (or just before the first time that is still on its way), so a time that the wrong clock told already is told again when it comes. The same times again do nothing once systemd has them; when it refused them (`half` is there), `schedule` raises, and the times given again are handed on again: `Agenda` tries 15 s later, up to four times for each reason to plan (`AGAIN_SECONDS`, `TRIES`).
- **No times, no unit.** While there has never been a time to wait for, no unit is written. The name is taken all the same: a watcher of the person's called "Meetings" becomes `watch-meetings-2` (`Standing._free`). When the last time goes, the timer goes with it and the `.service` stays, with nothing to start it.
- **In the list only while it waits.** The card, the `autopilot` tool and the names that `pause` and `resume` take have an own watcher while it has a time ahead or is paused (what is paused is shown, or nobody could resume it), and only if this `agentd` declares it. `bombadil autopilot list` reads the units and not `agentd`, so it shows one as long as its `.service` is there. It has Pause and no Stop, and a stop by name is a pause. While it is paused, new times are written and not started, and nothing is said.
- **A line that counts down.** Post it once with `keep`, and change it with `Notices.reword(id, line, actions)`: "Design review in 5 min" becomes "in 4 min". The news stays as old as it was, so the line does not go before newer ones and is not flashed over a running turn again, nothing is sent when the words and the chips are the same, and `False` says that the line is gone. `Agenda._count_down` sets one timer for the next full minute, and none while no such line is up.

### Another trigger

A trigger is a unit that starts the item's `.service`. Add its text in `Standing.trigger_texts`, its extension in `_TRIGGERS`, and its words in `how`. Prefer what systemd has (`OnCalendar`, `PathChanged`, a `.socket`) over a loop in a check. Try it with `tests/standing/on_systemd.py`: what a unit does after a restart is not visible in a unit test.

### Another button or group

A row is made in `item_row`, `unit_row` or `job_row`; its `section` is the heading above it. An action needs its name in `cards.ACTIONS`, and `Autopilot._act` does it. Whatever it does has to be possible by name in the pill as well.

### Words for a unit of the machine's care

`upkeep.WORDS` has a unit's name and what it does, in a few words a person would use. A unit that is not there is shown by its name.

## Tests

- `tests/test_routines.py`: a routine's units and words, when one may run, its turn through a real `agentd` (away and back, one at a time, a failure, an hour, no network, the plan's limit), undo, "hold everything" and the machine's care with a stand-in for systemctl.
- `tests/test_routine_turns.py`: what happens when things go wrong or at the same time, through a real `agentd`: a run that is cut off and then stopped, paused, held or passed by the person's own ask, a sign-in that is gone twice, what a turn nobody typed may do, Fix, what Undo takes back, and a full disk.
- `tests/test_promise_check.py`: the phrases that count and those that do not, the hook as a process, and that both CLIs run it.
- `tests/test_standing.py`: times, words, slugs, the text of every unit, the first look, pausing, stopping, own watchers and their times, what happens when it stops between two steps, and `bin/bombadil-check` and the two path scripts run for real in a temporary folder.
- `tests/test_autopilot.py`: the lines, the list, the buttons, the tools and the words through a real `agentd` with a stand-in for systemd, and what happens when `agentd` dies between the steps. An own watcher is a function with times, one that breaks does not stop the others, and it is in the list only while it waits for something or is paused.
- `tests/test_agentd_connect.py` (`test_the_line_before_a_meeting_is_a_watcher_of_autopilots`): `meetings` in a real `agentd`, from the copy of a calendar to the line. What is due when is `tests/test_agenda.py` and `tests/test_today.py`.
- `tests/desktop/driver.py` has a section on a routine (run by name, in the Away card and in the list) and one on the day, where the list has "Meeting lines" with Pause and no Stop. There is no systemd in it, so the times are marked as come by hand.
- `tests/test_connect_cards_qml.py` and `tests/test_pill_qml.py`: the card in the shell, its groups, its buttons and the keyboard; when the line takes the place of another.
- `tests/standing/on_systemd.py` runs the whole path on a real user manager in about a minute: a time that comes, a file that lands and one that was not meant, a command and whose doing it is, files that land close after one another, a download that is slow and stalls, `agentd` away, a time missed while the manager was off, a check every 15 seconds, a routine at its time and one that waits for the person to go, pause and resume, and that nothing is left behind. pytest does not collect it, because it needs `systemd --user`. On an installed Bombadil, or in any Arch container whose first process is systemd, run it as a normal user who has a session (`loginctl enable-linger`):

```sh
XDG_RUNTIME_DIR=/run/user/$(id -u) python3 tests/standing/on_systemd.py
```

It makes its own units, state folder and socket, and removes them.

## Known gaps

- **The promise check knows English** and a table of phrases. What it does not know is only forbidden by the prompt. Under Codex it was tried with the CLI against a scripted API, not with a signed-in account.
- **"Away" is the bar's word.** With no bar connected nobody can say that the person is gone, and routines wait. A film that keeps the screen awake counts as somebody being there.
- **Redo does not bring back** what undoing a turn took out of the list; its line names what stays gone.
- **The Away card does not mention what a promise or a watcher said** while the person was away. The line itself waits above the pill.
- **A watcher is not told about a change that came and went between two looks.** Only a path is noticed at once.
- **A file another machine writes to a share** counts as whole two seconds after the last bytes: nobody here can see who has it open.
- **A folder is watched and not the folders in it.** The agent can write a check for a tree.
- **"Last spoke" of an own watcher is the last time that came**, also when there was nothing left to say by then (the meeting had moved): `Standing.done` notes it before the piece is asked (`src/bombadil/autopilot.py`, `_came_true`). When a clock that was ahead has been set right, it is the moment the times were set next, because the one that was noted is still to come.
- **"Undo" after a run that changed nothing** goes back to before that run, says so, and has to be asked again for the change before it, as after a question ([restore points](restore-points.md#known-gaps)). In the Away card only the last run can have `Undo`.
- **One user's hold is the computer's.** When somebody else with an account here holds everything, no timer of the system starts for anybody, and only they can lift it.
- **While everything is held, no timer of the system starts,** one that `systemd-run` is asked for included. `systemctl start` says nothing about it: the unit's condition does.
- **The agent's `rollback` tool** takes back the last turn as the word does, files included, or with a number takes only the system back to that restore point, and either way leaves what the turn had kept in the list. The word and the button take it out. In a turn that shares its restore point with others the tool refuses and changes nothing.
- **The machine has to be on.** Nothing wakes a sleeping laptop; what was missed is said when it wakes.
- **A routine cannot use the browser.** The machine clicks and types in a page only while the person watches, so a routine that needs a site they are signed in to can only say so.
