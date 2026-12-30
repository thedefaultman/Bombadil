# Several tasks at once

> **Status:** Shipped. Up to three asks run beside each other, tasks that ran together are undone together, and a task that builds on another waits for it. Running tasks and their answers are on the [reading panel](../architecture/reading-panel.md). Not built: keeping a stretch through a restart of `agentd` (see [Gaps](#gaps-worth-thinking-about)).
> **Code:** `src/bombadil/agentd.py`, `src/bombadil/providers.py`, `src/bombadil/snapshots.py`, `src/bombadil/launcher.py`, `src/bombadil/recovery.py`, `src/bombadil/browserd/tools.py`, `src/bombadil/mail/tools.py`, `src/bombadil/mcp_server.py`, `src/bombadil/config.py`, `src/bombadil/procs.py`, `bin/bombadil`, `shell/PillState.qml`, `shell/QueueChips.qml`, `shell/DeskState.qml`
> **Design:** this page. It replaces the "Parallel helper agents" cut in [the UX brief](ux-brief.md#cut-and-why)
> **Verified:** 2026-12-26 on the branch that adds it: the tests in [Checked](#checked), read against the code. No VM was booted and no real desktop was used

You ask Bombadil to build you a little tool that renames your photos by the day they were taken. While it
is writing it you remember the printer, press Super and say "why is my printer not showing up?". Both run.
The line shows the printer, the newer ask, and the tool sits beside it as a small chip marked "also", with
a ×. The printer answer arrives first: it rises on the line for a few seconds and stays beside it as a chip
marked "done", and the line goes back to the tool. When the tool is done the line closes with the tool's
words, and its one Undo takes back both, because they ran at the same time. The line that answers the undo
says that the task that ran with it went back too.

Before this, the second ask waited as a grey chip until the first was over. The owner asked for both to
run, which replaces the first brief's cut of a second agent ([D-104](../decisions/experience-and-interaction.md#d-104)).
The reason for that cut was real and this page answers it rather than dropping it: two agents with `sudo`
on one machine make "this", restore points and undo ambiguous.

This page changes the first brief and the rules that follow from it: typing during a turn no longer only
queues, and "one turn, one restore point" becomes one restore point for the tasks that ran together.
[Coding sessions](dev-brief.md) are unchanged.

Words used here: a **task** is what you asked for and the AI's turn that does it. A **stretch** is the time
from the moment a task starts with nothing else running until nothing runs again, and the tasks in it.

## The rules

1. **What you ask starts at once, up to three.** Waiting was the complaint. A fourth ask waits as a grey
   chip that you can take back. The number is `tasks_at_once` in the config, at most eight.
2. **There is still one conversation.** The task that holds it goes on as before. A task asked while another
   runs works from a copy of it, never writes to it, and tells it what it did when it ends.
3. **Tasks that ran together are undone together.** A stretch has one restore point for the system and
   one for your files. Undo takes back the whole stretch. It never takes back half of one task.
4. **Stop reaches each task, and one key reaches all.** The × on a chip stops that task. Esc stops the one
   on the line. Super+Escape, `bombadil stop` and the word "stop" stop everything.
5. **Nothing runs unseen.** Every running task is on the line or beside it, with its own stop.
6. **What must run alone, runs alone.** An update, what goes with it and a routine run with nothing beside
   them. A `!` line and an ask that you did not type wait until nothing runs.
7. **A task that builds on another waits for it, and is not run over its failure.** "Then delete the
   originals" does not run if the task before it did not work.
8. **One pair of hands in the browser.** The first task that uses the browser keeps it until it ends. A
   browser you have taken stays yours: only something you ask after taking it can have it back.

## How it works

```mermaid
flowchart TB
    ask["An ask"] --> can{"May it start?"}
    can -- "no: the cap, runs alone, waits for a task" --> chip["A grey chip that says why"]
    chip --> can
    can -- "yes, nothing running" --> open["Open a stretch: restore points of / and /home"]
    can -- "yes, something running" --> join["Join the stretch"]
    open --> main["Holds the conversation"]
    join --> fork["Works from a copy of the conversation"]
    fork --> told["Tells the conversation what it did"]
    main --> end["Ends"]
    told --> end
    end --> last{"Was it the last one of the stretch?"}
    last -- yes --> close["Close it: second restore point of /home, one Undo"]
    last -- no --> keep["The others go on"]
```

### What starts, and what waits

`agentd` keeps the queue it had and starts whatever may start, each turn in a task of its own
(`AgentD._may_start`).

| An ask | When it starts |
|---|---|
| Typed by you, fewer than the cap running | At once, also beside a `!` line or an app's ask |
| Typed by you, the cap running | When one ends (`!` lines do not count against the cap) |
| Begins "then", "after that", "once that's done", "when you're finished" | When every task running or queued now has ended, and only if each of them worked. If not, it is dropped and the line says so. Said as a reply to one task, it waits for that task and what was said about it, with the same condition |
| A correction or a word that only points ("actually, use the other folder", "make it blue", "continue") | When the task that was on the line when you typed it has ended, however it ended, and so has everything asked about the same thing before, also a correction of a correction |
| "continue" while the browser is yours | It goes to the task the browser was taken from, whatever is on the line, waits for it if it still runs, and is told what you did there |
| A reply to one task (**Reply** on its card on the reading panel, `follows` in the socket message) | When that task has ended, in that task's own conversation |
| A **Reply** to an answer on the reading panel (`about`) | At once, unless something else about the same answer runs or waits, and then after it. Its words are not read as a correction. An answer of a task that ran beside yours goes on in that task's own conversation. One that begins "then" waits as a typed "then" does |
| A `!` line, an app's ask, a coding session's, the loop's | When nothing runs |
| An update, what goes with it, a routine | When nothing runs, and nothing starts beside it |
| Asks that waited for the AI to come back | One after another, in the order asked |

A chip says why it waits: "after “build me a tool”", "after the update", "next", "3 running", or the time
the AI is back. A chip that only waits for a task has "run now", which starts it beside that task. It is
not offered when the press would start nothing (the number at once is reached, an update or a routine is
ahead, the AI rests), because pressing it gives up what "then" protects. Only your own press does that.

The words are a short list in English (`THEN` and `MORE` in `agentd.py`). When an ask gets past them and
a task that runs beside others finds that it can only be done after one of them, or is about it, it calls
the `later` tool and stops, and the ask runs again once the others are done. It can do that once, and only
before it has changed anything, so `undo` does not count it among the tasks that ran together and does not
name it. `bombadil ask` goes on waiting through it, and ends with an error when its ask is dropped.

### Restore points and undo

The first task of a stretch takes the restore points that every turn used to take. A task that joins takes
none: it runs on the same ones, and when there are none because they could not be taken, it says so too. The second restore point of your home folder is taken when the last task
of the stretch has ended and everything a stop left behind has gone.

This is the only grouping that stays truthful. Going back to a restore point swaps the whole root for a
copy, so it cannot take back one of two tasks that wrote at the same time, and a restore point taken in the
middle of the other task would hold half of its work. The restore point keeps the name of the first task,
and the numbers of every task of the stretch are written beside it (`stretches.json`), so that what the
tasks learned, promised and left running is taken back with them.

| You say | While | What happens |
|---|---|---|
| "undo" | tasks of the stretch still run, and more than one has done anything in it | The line says once that they are still working and that undo takes back everything they did together. "undo" again stops them and takes it back; said more than ten minutes later, the line is given again first |
| "undo" | one task runs, alone since it began | It is stopped and taken back, as before |
| "undo" | nothing runs | When more than one task ran, the line first says what the others did (`what “…” did at the same time`) and asks again, unless it has just asked while they ran. Then the last stretch is taken back, and the line says that the others went back too |
| "redo" | tasks run | It is refused and says so ("Redo waits until the running tasks end"). Say it again when they have |
| "undo that" to the AI in a task that shares its restore point | it runs | The task does not do it, and says that only your own "undo" can |

A turn that is cut off before it did anything has its empty restore point passed by. A stretch is passed
by only when it changed nothing and every task in it was such a one. The closing line of the last task of a
stretch has Undo when any of them changed something, and says in red what undo cannot take back when any
of them did such a thing. A task that ran with others gets no before-and-after picture, because it would
show their changes as its own. A start that fails after a stretch counts its restore point as changed if
any task in it changed something or left no row in the log.

### The conversation

A task that starts when no running task holds the conversation holds it, resumes it and writes it back, as
every turn did before. A task that starts beside it works from a copy: Claude Code is run with `--resume`
and `--fork-session`, and Codex with `exec fork` when its help lists it. The copy has everything that was
said, including the ask that is still running. When there is nothing to copy, the task starts a fresh
conversation and is told what you asked lately.

A task beside others is told, in front of the ask:

- what else is running, that each goes on, and not to redo, check or touch what they are working on;
- that a step the copy shows as cut off was not cut off;
- to wait for pacman's lock and never to delete it, and not to restart, shut down or roll back the machine;
- to hand the ask back with the `later` tool when it can only be done after one of them, or is about one.

When a task that ran beside the conversation ends, the conversation's next ask is told who asked what (you,
an app or a helper) and how it ended, framed as a record and not something to do. A task that starts
beside others meanwhile hears it too. What the task read from outside (a web page, a mail, a message)
counts for the conversation as well, because its words are now in it, and the same guards follow.

A reply to one task, and a correction of one, goes on in that task's own conversation, so it has what that
task did and said. What is said about one thing, also about a correction of it, runs one after another in
the first task's conversation, each from where the last one left it, because two programs that write one
conversation can lose messages. "run now" can still start two together; the second then works from a
copy. A correction started before its task has ended works from a copy of your conversation, and does not
take the place of the task's own.

Memory lines are judged against the words typed for the task that wrote them. Before another task reads
the memory file, and before a task that ends judges what changed in it, a line a running task wrote into
it that is not your own word waits for Keep, as it would at the end of that task. A line that stands in
the command of a `!` line you typed is your own word.

### Stop

Super+Escape, `bombadil stop` and the word "stop" end everything that is running and leave what waits,
which then starts. The × on a chip, and `stop` with a `turn` on the socket, end that one. Esc and the
stone's Stop end the one on the line; if the line has only just changed to another task, they end the one
that was there, so a press meant for one task never reaches the next. A task that only passed over the
line, as when one ends and the next starts at once, is not the one that was there. With the words of a finished task
up, the first Esc puts them away. An update that is installing is not stopped, whatever else runs.

A stopped task does not come back, and an ask that was to follow it with "then" is dropped and said so.
Stopping a task that never used the browser leaves a browser you have, and its row, as they are.

### What two agents with sudo can do to each other

| Risk | What stops it |
|---|---|
| A restore point that holds half a task | One restore point per stretch |
| Both install at once | pacman's own lock; a task is told to wait for it and never to delete it. A second pacman refused the lock no longer hides an install that is under way (`procs.installing`) |
| One restarts the machine under the other | Every turn's system prompt says not to unless its own ask says so; your own restart and shutdown stop everything first |
| Both edit the same files | The copy is told what the other is doing and not to touch it. This is an instruction, not a wall |
| One acts on the words you typed for the other | Every task has its own typed words, and its tools are checked against them. A tool call that says it speaks for another turn than the scope it runs in, or a turn number that is not a whole number, gets no turn's words. Without systemd scopes there is no scope to compare, so this check does nothing there |
| One forgets what the other read on a web page or in a mail | What a task read is kept per task, the copy inherits the conversation's, and the conversation inherits the task's |
| Both drive the browser | One owner until it ends; the other is told and can wait with `later`. A task asked before you took the browser never takes it back, and a task that opens a window does not take it from the one working in it |
| "undo" from inside one takes the others back | Refused; only your own "undo" takes a shared restore point back |

## Screen

The line keeps its place and its words. It shows one task: one at a red step, else one at an amber step,
else the newest. The others are chips beside the queue, marked "also", each with a ×. A task that ends
while others run shows its closing words for six seconds over the line, never over a red step, and stays
as a chip marked "done" that you press to read again (at most three). For an answer longer than the line holds, the press opens it on the reading panel. The last one to end writes the
closing line, and it also carries what the earlier ones learned, held for Keep and left running, so that
none of it is lost with their words. Finished words never cover the closing line: they go when it arrives,
and reading a "done" chip afterwards lays them over it, so Undo stays. The chips wrap to a second row
rather than run past the bar, and the ones that wait say why ([above](#what-starts-and-what-waits)).

While one task runs, or none, the line is as it was. The Now card on the desk follows the newest task and
goes on with another that still runs; while several run it does not say "Esc stops", since Esc is for the
task on the line. "why" answers for the task on the line, and "What are you holding?" has a row for each,
with Stop when there are several.

Running tasks and past answers are also on the [reading panel](../architecture/reading-panel.md), with a
card for each running task: its step, Reply and Stop. How answers are shown as a conversation is its own
design; this page keeps the change to the line to the smallest that keeps every task seen and stoppable.

## Interfaces other pieces depend on

| Name | What |
|---|---|
| `prompt.on` | The turn on the line when the person typed, so a correction waits for it |
| `prompt.follows` | The turn a reply is to: it waits for it and goes on in its conversation |
| `stop.turn` | Stop that task, or drop it if it has not started. Without it, everything |
| `run_now` `{turn}` | Start a task that only waits for another. A person's press; a turn's own process is refused |
| `later-tool` `{turn, reason}`, `later-result` | The os-mcp tool `later` |
| `status.turn`, `status.tasks` | The newest running turn, and a row for each running or waiting task. A running one is `{turn, prompt, started, line, state: running or stopping, beside}`, a waiting one is its queue entry with `state: waiting` |
| `status.queue[]` | `wait` is why it waits; `now` is true when `run_now` would start it |
| `queued` event `wait` | The same words, for a chip |
| `turn_end.together` | How many tasks ran together, on the last of them. `changed` and `irreversible` there are of the whole stretch |
| `turn_end.requeued`, `turn_end.later` | The ask goes back to the queue; `later` says it was the task's own doing and it runs after another |
| every turn event's `turn` | Which task it is of; events of several tasks are mixed in one stream |
| `tasks_at_once` | Config, default 3, 1 to 8. 1 gives the old queue back |
| `<state dir>/stretches.json` | `{restore point: [turn numbers]}`, the last 100 |

## Decisions I picked a default for

Each is a default, not a question the owner has answered.

**How many run at once?** Three. Every running task is a program that uses memory and the plan's limit, and
a fourth line of work is more than one line can show. `tasks_at_once = 1` in the config gives back the old
queue.

**What does Esc stop?** The task on the line, because Esc means "stop that" and it is what you are looking
at. Not taken: Esc stops everything. Super+Escape does.

**What does undo take back?** The whole stretch, after saying so once when tasks still run. Not taken: undo
of one task, which a swap of the whole root cannot do; refusing undo until only one task is left, which
would take the way out away when it is wanted most.

**What does a task beside the conversation know?** A copy of it. Not taken: a fresh conversation every
time, which would not know what "it" means; one conversation written by two programs at once, which loses
messages.

**What does "then" wait for?** Everything that runs or waits, and all of it must have worked. Not taken: the
task on the line only, because "then delete them" after two copies would delete what the other had not yet
copied.

**What runs alone?** Updates and routines, because they act in the middle of pacman or when nobody is
watching. `!` lines and asks nobody typed wait for quiet. Not taken: everything runs beside everything,
which would put a script's or an app's work into a restore point the person did not ask for it.

## Extending it

1. A new attribute that belongs to one turn goes on `_Turn` and is named on `AgentD` with `_per_turn`, or
   two turns share it.
2. A new tool a turn sends for itself goes in `TURN_TOOLS`, so `handle` answers it with that turn's state.
3. A new kind of ask that must not run beside others goes in `_exclusive_ask` (nothing beside it) or
   `_waits_for_quiet` (it waits, others may join it later).
4. A resource only one task may use follows the browser's broker: claim it at the first use, refuse the
   others in words that name `later`, and free it at the turn's end.
5. A new way a task's words reach another task must carry the outside and mail marks with them, as
   `_report_beside` does.

## Cut, and why

| Cut | Why |
|---|---|
| Undo of one task out of a stretch | A rollback swaps the whole root. Telling apart what each task changed there is not something the machine can do |
| A separate workspace for every task | The machine is the workspace. A task that installs a package has to install it on this machine |
| As many tasks as you like | Memory, the plan's limit, and a screen that stays readable |
| Tasks that talk to each other while they run | Each would need to trust what the other says. What a finished task did reaches the conversation, and the person |

## Gaps worth thinking about

As of 2026-12-25, in the code:

- A restart of `agentd` in the middle of a stretch forgets the restore point of the home folder it took, so
  undo after it cannot put those files back, and a task left running by the old daemon is not shown and
  cannot be stopped from the pill. Both were so for one turn before; there can now be several.
- A string of asks that keeps overlapping makes one long stretch, and one Undo takes all of it back. The
  closing line does not say how many tasks that is; the line that answers undo does.
- Two tasks asked to change the same thing are not kept apart by anything but the instruction.
- The words that make an ask wait are English and few. A miss starts a copy that is told to call `later`,
  which it may not.
- Where systemd scopes are unavailable, a task's process is told from the person's only by its process
  tree, and one task's tool could speak with another's turn number.
- The loop's "you had to ask again" signal compares one turn's row with the row before it. With tasks that
  ran together, the row before may be an unrelated one.
- The memory file does not say who wrote a line. While a task that has read a web page or a mail runs
  beside others, a line that is yours and that a program wrote there for another task can wait for Keep.
- Codex's `exec fork` was not run.

## Checked

- 2026-12-25: `claude` 2.1.358 lists `--fork-session` in `claude --help`. A fork taken while the parent was
  in the middle of a tool call, against a scripted API, exited 0 with a new session id. The copy held the
  unfinished call with a note that its result was not recorded, and the parent finished unharmed. Its
  messages were not in the parent's when the parent was resumed later.
- 2026-12-25: two programs resuming one Claude Code session can lose messages
  ([sessions](https://code.claude.com/docs/en/sessions)).
- 2026-12-25: the Codex source at `rust-v0.180.0` has `codex exec fork <SESSION_ID> [PROMPT]` and takes a
  writer lock for each thread. Not run: no Codex on the machine that built this.
- 2026-12-26: `tests/test_agentd_tasks.py` (the rules above, with a scripted AI), `tests/test_tasks_qml.py`
  (the line, the chips, Esc and the Now card), `tests/test_browser_tools.py` (who has the browser),
  `tests/test_bombadil_ask.py` (`later` and a dropped ask), `tests/test_procs.py` (an install behind a
  refused pacman) and `tests/test_recovery.py` (a shared restore point) pass.
