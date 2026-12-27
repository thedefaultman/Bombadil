# The loop

> **Status:** Partly shipped  
> **Code:** `src/bombadil/loop/`, `share/apps/noticed/`, `shell/LoopState.qml`, `shell/NoticedChip.qml`, `shell/NoticedCard.qml`, `shell/PillKeys.qml`, `shell/shell.qml`, `bin/bombadil-probe`, `bin/bombadil`, `packaging/bombadil/root/usr/lib/systemd/user/bombadil-probe.service`, `packaging/bombadil/root/usr/bin/bombadil-smoke`, and the loop's parts of `src/bombadil/agentd.py`, `src/bombadil/launcher.py`, `src/bombadil/providers.py`, `src/bombadil/mcp_server.py`, `src/bombadil/paths.py` and `src/bombadil/watch.py`. The gate, the mender, generations, the guard, the growth of components and processes and the desk face have no code; of growth, only putting a word away after 28 days is built  
> **Design:** [Bombadil tends itself](../design/self-improvement-brief.md), [the page](../design/pages/bombadil-tends-itself.html); the contract is [LOOP.md](../LOOP.md), and each part has a page in [`docs/loop/`](../LOOP.md#building-on-it)  
> **Verified:** 2026-12-25 on the change that brought the first two pieces to `main` (from `main` at `524ced4`): the code behind each claim below was read, and the loop's tests and the tests of the shared files were run, and so was the headless desktop test (280 checks and 7 of the idle watch, all passed). The VM smoke's loop checks ran the same day on a built image, on the stick and installed: agentd starts the prober under a real user manager, the bar reports itself, and `bombadil doctor --live` finds nothing wrong. No check there makes an offer or a report, so the chip on a real Hyprland and Chromium taking the issue page are unproven ([Tests](#tests)). The reason `answer` was added later that day and read in `src/bombadil/loop/habits.py` and `store.py` at `44f103f`. What the loop meets of the day and of Autopilot (the origin of a turn that a press asked for and of a routine's, the order of the words, the watcher and routine forms) was read on 2026-12-25 in the code that holds all three, where the `tests/test_loop_*.py` files passed; the desktop test was not run again

The loop lets Bombadil keep itself in good shape without becoming a chore for the person. It counts the requests the person keeps typing and offers, once and on a small chip beside the pill, to turn a repeat into something smaller. It checks its own state for bugs and writes up what it finds, for the person to send to the project or not. Later it will fix what it can prove while the person is away. It exists because Bombadil's faults were found by hand, by someone testing in a VM and relaying what they hit, and because history that was not recorded cannot be recovered later. The design holds itself to a budget: in an ordinary week, no line above the pill (except a put-back), no mark on the dot, no card raised on its own, at most three new offers and no new word to learn.

## What it does

- **Noticing (built).** The ledger in `turns.jsonl` keeps what a later count needs: a lasting `id`, `seconds`, `origin`, `tools`, `cost`, the `model` the provider reports, and a row for `stop`; old rows stay readable. A typed prompt that went to the model counts as an ask; `!` lines, sign-ins, a bare "continue" and its like (`answer`, since it goes on with an ask), private things, pasted text over 300 characters and turns that were stopped, failed or undone within 60 s do not, and neither does a turn that the plan's limit stopped (its second run is the ask). Asks are grouped with no model, from their words, a verb class, the apps and panels they name and the route the turn took. Three asks on two days within 21 days, and worth building, become one offer: at most one new offer a day and three a week, "Not now" returns only when the count has doubled or after 30 days, and two silent expiries or two Nevers in a row rest every offer for 30 days. The bar rises from 3 to 5 asks when fewer than 3 of the last 10 offers were taken (`asks_needed` in `src/bombadil/loop/offers.py`). Counts live in `loop.db`, read from `turns.jsonl` by byte offset 150 rows to a transaction, by a service inside agentd (`LoopService`, one background worker that owns the database) that is never on a turn's path. The service counts when agentd starts, about 2 s after the last of a burst of new rows, and at least every 10 minutes; while a client is connected it reads the prober's findings about once a minute; and it records an offer as shown only while no turn runs, nothing is queued and the bar has said `hello` (`DEBOUNCE`, `INGEST_EVERY`, `FINDINGS_EVERY` and `_idle` in `src/bombadil/loop/service.py`). An offer can build only a word (a row in `words.toml` that opens an app or a panel and runs nothing else, at most 30 active ones) or a new app (an ordinary turn that the person's tap starts). The other forms the brief lists (a card, a widget, a routine, a watcher, a preference) are designed, and each waits for its builder; the routine and the watcher have theirs, [Autopilot](autopilot.md), and are not joined to it yet. One optional model call may name or split a group about to be offered; it is switched off. The Noticed window, a kit app, lists what they ask most, what changed (each with Undo), what it found, what they said no to and the words made. Once a day the service puts away every word not used for 28 days and writes an `improve` row for it, whose Undo brings the word back.
- **The chip and its card (built).** A small chip beside the pill says how many things wait, and a card above it says what they are (`shell/LoopState.qml`, `shell/NoticedChip.qml`, `shell/NoticedCard.qml`).
  - **When it shows.** The chip reads `noticed N` and sits right of the pill, past the right desk strips when they are shown, or above the pill when there is no room. It is visible only while N is more than 0, Noticed is not hidden, no turn runs, agentd is connected and no full-screen window covers this screen, and it never turns up by itself while the pill has the keyboard; one already up stays. N is the number of rows waiting, which `LoopService._state` builds: at most one offer, plus the findings not yet reported, plus the reports held for sending. It is not capped at the three rows the card shows.
  - **How the card opens and closes.** Resting the pointer on the chip for 250 ms peeks the card, which closes 300 ms after the pointer has left the chip and the card. A click keeps the card up, gives the pill the keyboard and sends `noticed_do` with op `open`, which opens the Noticed window; a second click, Esc, a turn starting, the pill giving the keyboard back, the AI card or the Widgets card opening, or agentd going away puts a kept card away. The words `noticed`, `open noticed` and `show noticed` also keep it up, and `hide noticed` hides the chip and the card until one of those words is said.
  - **What the card shows.** It is 300 px wide and titled Noticed, with one line of why such as "1 idea · 1 thing it found", at most three rows, then "Resting offers until <day>" while offers rest, and "Lately: N changes this week" with a See all button that opens the window. A row shows the person's own words, how often, one line of what would happen, one button (`BUTTONS` in `src/bombadil/loop/service.py`: "Make the word" for form A, "Make an app" for D, "Got it" when the thing already has a word, "Send to the project" for a finding, "See the report" for a held one), a quiet "Not now" and "Never", and up to two "Other ways". Pressing the button is the ask: no second question follows.
- **Seeing itself (built).** 23 probes, pure functions over `hyprctl` JSON, the bar's rectangles, coredumps and the ledger, look for a drawer that took no keyboard, stacked app windows, a window under the bar, a monitor under 1024 px and a Super tap that left the pill without the keyboard. An invariant counts only when it is red again 500 ms later (5 s when `agentd-ping` is among the red ones); an event, a crash or a drift counts at its first sighting, and friction at three sightings on two days (or at one sighting with another probe firing within five minutes). A probe that goes red and then green on its retry three times in a week is left out and becomes a finding about itself (`src/bombadil/loop/findings.py`). A finding keeps an evidence bundle under `findings/<fp>/`. When the person asks, it becomes a report built from typed fields with at most three log lines, opened as a prefilled new-issue page in the browser panel; the person presses Submit and no token is stored. The bar sends `hello`, `alive`, its rectangles, `summoned`, `focus_ack`, `focus_cancel` and `friction`, and agentd answers `ping`. The prober, `bombadil-probe`, is a user unit that agentd starts and that outlives it. It looks when Hyprland says a window opened or closed or a panel slid in or out (the layout checks run about a second later, the drawer's about two seconds after it opens), and once a minute while the person is away (no prompt for 10 minutes, or the screen locked); it reads coredumps at most every 5 minutes and, while the person is away, runs the idle doctor once a day (`src/bombadil/loop/runner.py`). Fixtures cover five of the six bugs found by hand; the one left, Chromium's first-run dialog, is a report by design.
- **The room and the gate (designed).** A fixed program in `/usr/lib/bombadil/fixed/`, root-owned and shipped in the image, will judge every candidate fix and the fixer cannot edit it. The new test must fail on the base commit and pass on the candidate, no test may be removed, weakened or skipped, no protected path may change (the loop, probes, gate, guard, existing tests, sudoers, managed settings, the fence, snapshots, rollback, installer, CI) and a fix will be at most 5 files and 200 lines. Tiers will run from ruff and pytest through offscreen QML tests to the room: a second agentd and bar on scratch `BOMBADIL_STATE`, `BOMBADIL_RUNTIME` and `BOMBADIL_SOCKET`. The other provider will review read-only. The room is unproven: whether a headless Hyprland starts on a VM's software rendering is unchecked, and without it focus and layout bugs in the bar stay reports.
- **The mender, generations and the guard (designed).** One tap on Start mending, once, will write `bombadil-mend.timer` with the person's own words and the budget inside it, listed in Autopilot ([riding brief](../design/passenger-brief.md)) with Pause and Stop. A fenced coding session with role `mender` ([coding sessions](coding-sessions.md)) will work in a clone while the person is away, at most 3 starts and 2 landings a day. It will fix its own words and data, its apps and kit extras, and Bombadil's code that the gate can prove; compositor config, boot, `/etc`, sudoers, packages, vendor bugs and the loop itself will be reports. A passing fix will be exported as a generation under `~/.local/share/bombadil/gen/<sha>/` and switched by a `current` link, with `previous` kept. `bombadil-guard`, outside every generation, will check agentd, the bar and a few other signs for 10 minutes after a landing, and flip back on three reds in a row, a coredump of a Bombadil program or a failed unit. Undo will flip the link with no model. A repair that the person asks for, in an ordinary turn, is a separate piece and is built: [self-fix](self-fix.md).
- **Growth (designed; putting a word away is built).** New kit components will go only into an overlay named `BombadilExtra` and never replace `Theme` or `AppWindow`, at most 2 a week and 12 in all. Processes will be `bombadil-*` user units with an `[X-Bombadil]` record, at most 8, each an Autopilot row. A word unused for 28 days is put away once a day, and Undo or the `bring_back` op brings it back and starts the 28 days again (`_sweep` in `src/bombadil/loop/service.py`, `put_away` and `bring_back` in `src/bombadil/loop/words.py`). A widget or a unit unused for 28 days will be put away with Bring back in the same way, and a kit component unused for 60 days will be archived and stay loadable; those parts are designed. The loop will write no skills, notes or lessons for the agent to read.
- **The desk face (designed).** Noticed will be a desk widget at the top of the right rail (bottom up: Needs you, Away, Machine, Noticed) that starts as its strip. A widget can be folded to its strip by hand today and the set of folded ones starts empty, so a `noticed` widget would need to start in it (the `desk.py` row below). A night's changes will merge into one Away row, "Changed 2 things about itself", Time in the [brain](brain.md) will show `kind: "improve"` rows in the machine's orange, and Watching will show a "Mending" row while a fix runs. The right rail holds Needs you, Away, Machine and Tips (`DeskState.widgetIds`); the Tips card ([Tips](tips.md)) holds the rail's top slot until Noticed becomes a rail widget.

## How it works

Counting and offering run inside agentd as `LoopService`, beside the turns and never on their path. Checking runs in its own user unit, `bombadil-probe`, so that it outlives an agentd crash and can see it. Both write `loop.db`, and the bar draws what they found as the chip and its card.

```mermaid
flowchart LR
    AGENTD["agentd: turns.jsonl"]
    LAUNCH["launcher.match"]
    BAR["the bar: chip, card, its own signals"]
    KIT["app kit"]
    HOST["hyprctl, coredumps, app status"]
    subgraph built["the loop, built"]
        NOTICE["noticing: counts and offers, a service in agentd"]
        SEE["seeing itself: probes and findings, in bombadil-probe"]
        WIN["Noticed window"]
    end
    subgraph designed["the loop, designed"]
        GATE["room and gate"]
        MEND["mender, generations, guard"]
        FACE["desk face: right rail, Away, Time"]
    end
    AGENTD -->|"rows after each turn"| NOTICE
    NOTICE -->|"an ordinary turn, origin loop"| AGENTD
    NOTICE -->|"words.toml"| LAUNCH
    NOTICE <-->|"noticed, noticed_do"| BAR
    BAR -->|"hello, alive, rects, summoned, focus_ack"| AGENTD
    AGENTD -->|"signals.jsonl, bar.json"| SEE
    HOST -->|"read only"| SEE
    SEE -->|"findings"| NOTICE
    KIT -->|"runs the window"| WIN
    WIN <-->|"noticed_list, noticed_do"| NOTICE
    SEE -.->|"a fixable finding"| GATE
    GATE -.->|"a tested tree"| MEND
    MEND -.->|"a generation"| AGENTD
    NOTICE -.-> FACE
```

Solid lines are built. Dotted lines are designed only.

One offer, from the third ask to its Undo:

```mermaid
sequenceDiagram
    participant P as the person
    participant B as the bar
    participant A as agentd
    participant S as LoopService
    P->>A: "show me my passwords", for the third time in a week
    A->>A: the turn runs, its row goes to turns.jsonl
    A-->>S: on_row
    S->>S: count it, group it, 2 s after the last row
    S->>S: an offer is ripe and nothing runs
    S->>B: noticed, count 1
    B->>P: a chip beside the pill, "noticed 1"
    P->>B: hover, then Make the word
    B->>A: noticed_do accept
    A->>A: a press of the person's, not of a turn's process?
    A->>S: accept
    S->>S: words.toml gains "my passwords", the trail a row
    S->>B: "Made “my passwords” open Passwords.", with Undo
    P->>A: "my passwords"
    A->>P: Passwords opens, with no model
```

**What it meets in the rest of Bombadil**

| Piece | What the loop does there |
|---|---|
| `src/bombadil/agentd.py`: `_log`, `_log_line`, `_turn_keys`, `_loop_hook` | Every row goes through `_log_line`, which hands it to the service (`on_row`) after it is written. `_turn_keys` adds ledger v2's keys to a model row beside the ones the brain and the Away card read (`n`, `unit`, `read`, `files`, `changed`, `made`; the shapes are in [agentd](agentd.md#the-turn-log)). `model` is what the CLI reported when it reports one, else what the provider was set to. A turn the account's limit stopped, or one that found the login gone, writes `requeued: true` and runs again; the counts and the probes skip that first row. |
| `src/bombadil/agentd.py`: `handle`, `_origins`, `_forget_origin` | A prompt carries an `origin`, kept for each queued ask until its row is written. The loop's own ask (an app, on the person's tap) comes from inside agentd with no client and origin `loop`: it is not typed words, so it is not counted, does not teach a tip and is not a sign that the person is at the pill. An ask of the loop's that is taken out of the queue is told to the service (`on_dropped`), because no row will end it. A turn that somebody else asked for (`asked_by`: a coding session, or a press on `Fix` or `Brief me`) is written with the origin `session` and is not counted either, and neither is a routine's run, whose row has the origin `routine`. |
| `src/bombadil/agentd.py`: `_persons`, `_was_agent` | agentd can tell a client that is a process inside an agent's turn from the person. The service asks it before any op that changes or sends something, as agentd does for a notice chip, a dismissal and the press on Send. |
| `src/bombadil/providers.py`: `Claude._events`, `Codex._events` | The `meta` events carry the model, the cost, the usage, the rate-limit event and `drift` (stream lines of a type the adapter does not know), which agentd writes in the row. |
| `src/bombadil/launcher.py`: `match`, `means`, `entries` | `words.toml` is matched after everything else and can only open or show, so a made word never shadows an app, a panel, a command, a project or a coding session. `means()` says what a phrase already does, and `words.add` refuses a phrase that means something. `entries()` adds the command `noticed`. |
| `src/bombadil/rest.py` | While the AI rests, counting and checking go on. An app accepted then is kept with the other waiting asks and says so; the optional model step waits. A limit is never a finding. |
| `shell/shell.qml`, `shell/PillKeys.qml` | The input `mask` has a `Region` for the chip and one for the card. The bar passes each line from its `Socket` to `LoopState.handle` as it does to `PillState` and `DeskState`. The keys the bar answers itself (Super, Alt+Space) are told to `LoopState.summonedHere` first, so that the check "the pill got the keyboard" covers them. The bar reports five rectangles (`statusLine`, `chips`, `pillBox`, `noticedChip`, `noticedCard`). |
| `src/bombadil/mcp_server.py` | The read-only tool `asks` answers "what do I ask you most?" ([os-mcp](os-mcp.md)). |
| `src/bombadil/apps.py` | The Noticed window is a built-in kit app, `share/apps/noticed/`, found through `apps.load` as an app is run: a copy of the person's own in `~/Apps` first, then the one that ships ([app kit](app-kit.md)). |
| `src/bombadil/watch.py`: `history_lines` | `bombadil history` shows an `improve` row as a dim line with its title, and skips kinds it does not know. |
| `src/bombadil/snapshots.py` | Bare `undo` takes back a turn's restore point. What the loop made is not a restore point, so its Undo is its own: the receipt's button, or the window. |
| [Idle cost](idle-cost.md) | The bar's `alive` is every 30 s, the prober waits on Hyprland's socket and wakes itself once a minute, and the service looks at its clock every 15 s. |
| `src/bombadil/brain/witnesses.py` | The brain reads turn rows by `n` and skips every row that is not a turn (`paths.is_turn_row`), so `improve` rows never reach it. Time, where the design shows them, has no code ([brain](brain.md)). |
| `src/bombadil/finder.py` | `finder.read_asks` reads `turns.jsonl` for the person's asks by its own, looser rule, a second definition of an ask beside the loop's ([the resting state](poor-man-switch.md)). |

## Interfaces it adds

The wire formats are in [LOOP.md](../LOOP.md#agentd--clients).

| Name | What it is | Status |
|---|---|---|
| Ledger v2 in `turns.jsonl` | On a model row `v`, `id`, `seconds`, `origin`, `tools`, `cost`, `usage`, `rate_limit`, `drift` and `model`. On a `local` row `v`, `verb`, `via`, `word`, `of`, `of_snapshot`. A row for `stop`. The brief also names `undone_by`; a reader works it out from the undo rows | Shipped |
| `kind: "improve"` rows | The trail of what the loop changed: `t`, `v`, `id`, `what`, `title`, `group`, `undo` (an op: `remove_word`, `trash_app` or `bring_back_word`), `undone`, and `of`, the `id` of the change that an undo or a bring back row answers | Shipped; Away and Time do not show them yet (Designed) |
| `origin` on a `prompt` message | `typed`, `button`, `app`, `session`, `routine`, `loop`, `retry`, `cli`, `offer` | Shipped |
| Bar to agentd | `hello`, `alive`, `rects`, `summoned`, `focus_ack`, `focus_cancel`, `friction` | Shipped |
| Any client to agentd | `ping`, answered by `pong` | Shipped |
| Agentd to the bar | `summon` carries an `id`; a `local` event may carry `undo_msg`, the message the line's Undo sends in place of the machine's undo | Shipped |
| Noticed messages | `noticed`, `noticed_open`, `noticed_result`, `noticed_full` to clients; `noticed_state`, `noticed_list`, `noticed_do` from them, with ops `open`, `accept`, `not_now`, `never`, `got_it`, `other_ways`, `preview`, `report`, `send`, `undo`, `bring_back`, `forget_asks`, `clear_found`, `hide`, `show` | Shipped |
| Files in `paths.loop_dir()` | `loop.db`, `signals.jsonl`, `bar.json`, `agentd.json`, `doctor.json`, `findings/<fp>/`, `reports/<fp>.md` and an optional `config.toml` (`[offers]`, `[refine]`). Default `~/.local/state/bombadil/loop`, env `BOMBADIL_LOOP` | Shipped |
| `words.toml` | At `paths.words_file()`, rows `[[word]]` with `phrase`, `opens`, `made`, `from_group`, `away`, at most 30 active (`MAX_WORDS`; a word put away does not count). `opens` is an app or a panel; the brief adds a card and a desk face | Shipped |
| Pill words | `noticed`, `open noticed`, `show noticed`, `hide noticed` (launcher action kind `noticed`) | Shipped |
| Commands | `bombadil loop asks`, `status`, `replay`, `report`, `forget`, `probe`; `bombadil probe`; `bombadil doctor [--live]` | Shipped |
| os-mcp tool `asks` | Read-only, optional `limit`: what the person asks most | Shipped |
| `bombadil-probe`, `bombadil-probe.service` | The prober and its user unit (`Restart=always`, idle priority), started by agentd's loop service | Shipped |
| `share/apps/noticed/` | The Noticed window, a kit app | Shipped |
| `BOMBADIL_BUILD` | Optional; read by the bar for the `build` field of its `hello` | Shipped |
| `BOMBADIL_MACHINE` | Optional word naming the machine kind in a report | Shipped |
| Smoke checks | `loop-agentd-json`, `loop-bar-hello`, `loop-bar-alive`, `coredump-handler`, `loop-probe-unit-active`, `loop-status-answers`, `loop-doctor-live`, `loop-asks-tool` in `bombadil-smoke` | Shipped |
| `bombadil check`, `bombadil-check`, `bombadil-room`, `/usr/lib/bombadil/fixed/`, `tests/new/` | The gate, the room and the fixed part | Designed |
| `bombadil-mend.timer` | User unit with an `[X-Bombadil]` section; the words "stop mending", "pause mending" and "hold everything" | Designed |
| `~/.local/share/bombadil/gen/<sha>/`, `current`, `previous`, `bombadil-guard` | Generations, the link and the guard service | Designed |
| `BombadilExtra` under `~/.local/share/bombadil/qml`, `bombadil-loop.slice` | The kit overlay and the slice for `bombadil-*` units | Designed |
| A `noticed` entry in `desk.WIDGETS` | The right-rail card, the Away row, `improve` rows in Time | Designed |

## Where state lives

The loop's files sit in `paths.loop_dir()`, in the state directory, and `words.toml` in the config directory: both are in the home folder. `undo` never puts the state directory back, and puts `words.toml` back only when a turn changed it and nothing has since ([undo for your own files](home-undo.md)). An install or a refresh carries the config directory to the new system (`install/carry.list`), so the words made come along; the counts and the findings stay behind and start again. The loop has no socket of its own: its messages travel over agentd's.

| Path | Holds | Written by |
|---|---|---|
| `paths.state_dir()/turns.jsonl` | the ledger, and the `improve` rows of the trail | agentd only (`_log_line`); the service hands its own rows to that writer |
| `paths.state_dir()/turns/<ms>-<id>.jsonl` | a turn's events, read for the route of a turn | agentd |
| `paths.loop_dir()/loop.db` with `-wal` and `-shm` | counts, groups, offers, what the person said no to, findings, the byte offset read so far in `turns.jsonl`, and whether Noticed is hidden | the service in agentd and the prober, both writers of one WAL file |
| `signals.jsonl`, `bar.json`, `agentd.json` in the loop directory | what the bar and agentd say about themselves; `signals.jsonl` is cut to its last 1 MB when agentd starts and it is over 2 MB | agentd |
| `doctor.json` | the last idle doctor | the prober |
| `findings/<fp>/` | the evidence bundle of a finding | the prober |
| `reports/<fp>.md` | the report held for sending | the service, when the person asks for the report |
| `trash/<name>-<time>` | the folder of an app made for an offer, after its Undo | the service |
| `config.toml` | optional numbers (`[offers]`, `[refine]`) | the person |
| `paths.words_file()` (`words.toml`, in the config directory) | the words made, at most 30 | the service; the launcher reads it |
| `bombadil-probe.service` | the prober's user unit: `Restart=always`, `RestartSec=5`, `Nice=15`, idle CPU and I/O scheduling, no `[Install]` section | started by agentd with `systemctl --user start` |

The loop directory is made 0700, and `loop.db`, its `-wal` and `-shm` and `reports/` are kept owner-only (files 0600, directories 0700, older ones tightened) because they hold the person's own words: `src/bombadil/loop/db.py` does this for the directory and the database files (`connect`, `private_dir`), and `src/bombadil/loop/report.py` for `reports/` and the 0600 report file (`hold`). A damaged `loop.db` is never replaced: the service says so once on stderr and counts nothing until the person deletes it with its `-wal` and `-shm`, after which `turns.jsonl` is counted again from the top and what was said no to, what was offered and what was forgotten are lost.

## Principles it keeps

- [Nothing runs on its own that the person cannot see and stop](../principles.md#nothing-runs-unseen): an offer never starts anything; the person's tap does, and agentd refuses the tap from a process of an agent's turn. Fixing will run on one standing yes, kept as a unit the person can pause and stop. The trap is a hidden timer, or letting a count or a probe start work.
- [Records answer before models](../principles.md#records-before-models): counts read what the machine already writes, and no model counts. A fixed program will decide whether a fix may land; the other provider's read-only review can only block it. The trap is asking a model to group asks; the one optional call may only name or split a group, never add a member.
- [Only the person's own press reaches other people](../principles.md#the-persons-press-reaches-people): nothing leaves until the person presses Send to the project. That opens the project's new-issue page with the report in its address, so the report reaches GitHub when the page loads, and runs one unauthenticated search of the project's public issues for the report's fingerprint (`report.already_reported`, called from `LoopService._send_report`). Nothing is posted until the person presses Submit on that page, and no token is stored. The trap is a stored token, an auto-filed issue or the person's words in a report.
- [Quiet at rest](../principles.md#quiet-at-rest): a chip while something waits, never a popup, a sound, a mark on the dot or a digest. The one line the loop may ever put above the pill is a guard's put-back. The trap is letting the chip's number grow into a mark on the dot, or putting an offer on the line, which `notices.py` makes one call away.
- [Recovery never goes through the part that broke](../principles.md#recovery-without-the-broken-part): the guard and a first line in the Lifeboat ([ux brief](../design/ux-brief.md)) will sit outside every generation, and the fixer cannot edit its judges. The trap is an undo that runs from the tree a bad fix replaced.
- [Every piece degrades](../principles.md#degrade-and-recover): counting and probes are never on a turn's path, and either can die while turns carry on. The trap is a turn, an undo or the pill waiting on `loop.db`.

## Extending it

**A new thing a repeat can become (a form)**

1. Add a `Form` to `FORMS` in `src/bombadil/loop/forms.py`: the plain sentence the card shows, and in `needs` the name of the piece that builds it. A form whose `needs` is not in `BUILT` is never offered, and `forms.available` names the piece it waits for.
2. Add that name to `BUILT` once the builder exists. It holds `words` and `create_app`.
3. Teach `LoopService` to run it: a button in `BUTTONS` and a branch in `_accept`, both in `src/bombadil/loop/service.py`.
4. Write the change into the trail with `_improve` and an `undo` that names an op, and add that op to `_op_undo` and to `UNDOABLE`, so the Noticed window can offer Undo for it.
5. Cover it in `tests/test_loop_forms.py` and `tests/test_loop_service.py`.

**A new op on `noticed_do`**

Add it to `_ops` in `LoopService.__init__` and to `CHANGING` in `tests/test_loop_service.py`. It is the person's press unless you add it to `LOOKING`, and only an op that changes and sends nothing belongs there.

**A new check**

1. Write a function over the `Observation` in `src/bombadil/loop/probes.py` and register it with `@probe(id, component, kind, title, what, needs)`. It returns `red()`, `green()` or `unchecked()`, and it only reads: no socket, no process, no file, and no window title, prompt or path in what it reports.
2. If it needs data no `Observation` field holds, add the field, a collector of the same name to `Collectors` in `src/bombadil/loop/runner.py` and the field to `COLLECTED`. A collector never raises and never waits past its own deadline.
3. Add a bad and a fixed fixture under `tests/fixtures/loop/probes/`, red on the bug and green on the fix, and a test in `tests/test_loop_probes.py`.

**A new surface (another shell, or a command)**

Speak the messages in the interface table: `noticed_state`, `noticed_list` and `noticed_do` from the client, `noticed` and `noticed_full` back. `_noticed_do` in `bin/bombadil`, which `bombadil loop forget` uses to send the op `forget_asks`, is the smallest client.

**A fork**

The issue link's default target is this project's repository (`report.issue_url`). Change it before you ship reports ([forking](../forking.md)).

## Tests

They run as the others do ([development](../contributing/development.md)): `pytest tests/test_loop_service.py` runs one file. The Qt files skip without PySide6.

| Covers | Files |
|---|---|
| The ledger and the rows agentd writes | `tests/test_loop_ledger.py`, `tests/test_loop_ledger_rows.py` (a real `AgentD` run, with a sample kept in `tests/fixtures/loop/ledger_v2.jsonl`) |
| Counting, grouping and offers | `tests/test_loop_habits.py`, `test_loop_route.py`, `test_loop_forms.py`, `test_loop_offers.py`, `test_loop_store.py`, `test_loop_refine.py`; the habits and store tests also use the synthetic corpus in `tests/fixtures/loop/golden_*` |
| Words and the service | `tests/test_loop_words.py`, `tests/test_loop_service.py` (the presses that are the person's, the ask kept while the AI rests) |
| What the bar says, probes, findings and the prober | `tests/test_loop_signals.py`, `test_loop_probes.py` (the five fixtures), `test_loop_findings.py`, `test_loop_runner.py` (how seldom it wakes, and that a stop ends its wait) |
| Reports, versions, commands and the `asks` tool | `tests/test_loop_report.py`, `test_loop_versions.py`, `test_loop_cli.py`, `tests/test_mcp_asks.py` |
| The chip, the card and the window (PySide6) | `tests/test_loop_qml.py`, `test_loop_fixes_bar_qml.py`, `tests/test_pill_keys_qml.py`, `tests/test_noticed_app.py`, `tests/test_noticed_with_service.py` |
| Fixes from review, one test per defect | `tests/test_loop_fixes_bar.py`, `test_loop_fixes_reports.py`, `test_loop_fixes_service.py`, `test_loop_fixes_store.py` |
| Shared files | `tests/test_agentd.py`, `test_launcher.py`, `test_providers.py`, `test_watch.py`, `test_iso_profile.py` |

Section 33 of `tests/desktop/driver.py` seeds three asks on three days, waits for the chip, clicks it and presses the offer; it runs through `tests/desktop/run.sh`, which needs Docker, and passed on 2026-12-25 on headless sway. The smoke's loop checks need the VM. On 2026-12-25 they passed on the stick and on the installed system, but for `coredump-handler`, which knew only one of the two ways systemd takes a dump and failed on the stick; it knows both now ([Coredumps](../loop/probes.md#traps)). No test makes an offer on the real Hyprland or has a browser take the issue page.

## Known gaps

- No fix is made by the loop. `Finding.fixable` is `False` for every finding (`src/bombadil/loop/findings.py`), and `bombadil check`, `bombadil-room` and `bombadil-guard` do not exist.
- An offer can build only a word or a new app: `BUILT` in `src/bombadil/loop/forms.py` holds `words` and `create_app`, the card, widget and preference forms wait for their builders, the routine and watcher forms wait to be joined to [Autopilot](autopilot.md), which is on `main` (they need `autopilot`, which `BUILT` does not hold), and the kit-part and fix forms are `offered=False`. [Autopilot](autopilot.md) can keep a watcher and a routine, but nothing hands it one from an offer yet, so those two forms wait too.
- The optional model call in `src/bombadil/loop/refine.py` is off unless the loop's `config.toml` turns it on, and it has not been checked on both providers.
- The grouping has been measured on a synthetic corpus only. The brief asks for a real `turns.jsonl` and 100 hand-labelled pairs, with 90% precision on "same request"; `bombadil loop replay` prints the sheet for that and nobody has filled one in.
- A machine with no user systemd has no prober: `start_prober` in `src/bombadil/loop/service.py` runs `systemctl --user start`, and `bombadil loop status` then reports the prober as not running or not known.
- A damaged `loop.db` stops all counting until the person deletes it, and deleting it loses what was said no to (`src/bombadil/loop/db.py`).
- No tip teaches Noticed ([Tips](tips.md#known-gaps)).
- The bar reports five of its parts. Another card above the pill (the AI card, the found chips) is not one of them, so an app window under it is not a finding.

## Before you build on it

- **Order (the brief).** 1 noticing and 2 seeing itself are built. Then 3 the room and the gate (starting with a spike: does a second headless Hyprland run in a VM), 4 the mender, generations and the guard, 5 growth, 6 the desk face. The mender needs the coding sessions' fence, out-of-sight sessions, a conversation id that outlives a reboot and a login, a clone, pytest and ruff in the image, and the Lifeboat line. `main` saves `AgentD.session_id` in `agentd-state.json` under `paths.runtime_dir()`, so the conversation survives a restart of agentd, but not a reboot or a new login. Its quota rule (start below half of each window) can read the row's `rate_limit`.
- **Waits on the owner.** Every default is confirmed (options 1a, 2a and 3a chosen and the plan approved on 30 Sep 2026). Open for the owner, later: whether other people's Bombadils should ever report to the owner's repository, and whether anyone but the owner should default to find-and-report only. The thresholds stay guesses until four weeks of real offers are counted.
- **Do not break.** The fields already in a `turns.jsonl` row and the `kind: "local"` rows, which `bombadil history` prints as `HH:MM  prompt: result` and the VM smoke test matches (`launcher_done`). The exactness of `launcher.match`: a word may only open or show and never shadows an app, a panel or a command. Bare `undo` meaning the machine's last turn. `bombadil-rollback`, which stays plain bash.
