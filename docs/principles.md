# Principles

> **Status:** Partly shipped. The rules are the design's and stand whole. The code on `main` keeps most of them. Some parts of them need work that is not on `main`, and "Where the rules stand on main" says which: the word "ship" of the coding sessions, the part of the self-improvement loop that fixes, a history for each app, the "this" chip, the card kinds other than `diagram`, `message`, `task` and `list` and the reader, a conversation that survives a reboot, and a rollback after a failed start (all Designed).
> **Code:** `share/qml/Bombadil/Theme.qml`, `shell/StatusLine.qml`, `shell/PillState.qml`, `share/qml/Bombadil/Stone.qml`, `src/bombadil/agentd.py`, `src/bombadil/voice.py`, `src/bombadil/greet.py`, `src/bombadil/persona.py`, `share/voice/lines.toml`, `src/bombadil/providers.py`, `src/bombadil/launcher.py`, `src/bombadil/snapshots.py`, `src/bombadil/outbox.py`, `src/bombadil/jobs.py`, `src/bombadil/desk.py`, `src/bombadil/vitals.py`, `share/hypr/bombadil.lua`, `packaging/bombadil/root/etc/sudoers.d/bombadil`, `packaging/bombadil/root/usr/lib/systemd/user/` (the units of the daemon and the bar), `src/bombadil/cardtools.py`, `src/bombadil/mail/watch.py`, `src/bombadil/connect/service.py`, `src/bombadil/connect/tools.py`, `src/bombadil/agenda.py`, `src/bombadil/today.py`, `src/bombadil/calls.py`, `src/bombadil/standing.py`, `src/bombadil/autopilot.py`, `src/bombadil/routines.py`, `src/bombadil/upkeep.py`, `src/bombadil/loop/`, `src/bombadil/proposals.py`, `src/bombadil/procs.py`, `src/bombadil/browserd/hands.py`, `src/bombadil/browserd/leaving.py`, `share/bombadil/leaving.toml`, `packaging/bombadil/root/usr/lib/systemd/system/bombadil-connect.service`
> **Design:** the [design briefs](design/README.md), listed under "Where each rule was decided"
> **Verified:** 2026-12-26 for the sentences on self-fix and its row in the table of where rules were decided, read in `bin/bombadil-fixes` and `src/bombadil/fixes.py`; and for the reading panel, the count of briefs and the row and rule of "The answer is the thing", read in `src/bombadil/providers.py` and `shell/`. Before that, 2026-12-25 against the browser hands' branch at `cc595b0`, for what the page says of the hands in the browser, of the guard over their presses and of `browser_look`. The rest: 2026-11-08 against `main` at `9d5c729`: every number on the page (200 ms, one line and four, 12 px and 8 px, three things to learn, the newest 30 restore points, 20 jobs, 60 seconds, 5 minutes, twelve briefs, twelve questions) and the code behind each "in practice" sentence and each row of "Where the rules stand on main", read in the files named above and in `bin/bombadil`, `shell/shell.qml`, `shell/Wallpaper.qml`, `src/bombadil/brain/service.py`, `src/bombadil/notices.py`, `src/bombadil/sysmap.py`, `tests/test_agentd_rest.py`, `tests/test_theme.py`, `tests/desktop/driver.py` and `packaging/bombadil/root/usr/bin/bombadil-install`; the reduced-motion behaviour of each stone movement in the stone's file (then `shell/Stone.qml`, now `share/qml/Bombadil/Stone.qml`); the conversation's life in `AgentD._load_state` and `AgentD.choose`; and that nothing under `src`, `shell`, `share`, `iso` or `bin` writes `memory.md` or the `[Screen]` block. The statements on the voice, the greeting and reduced motion were checked against the code at `f0485c2` on 2026-11-09, and the rest of the page was not read again. The rule texts were compared with the rule sections of the briefs they cite. The change from `f0485c2` to `24c836c` (the connection service and its keys, proposals and the press, the three card kinds from connections, and the bar's own notifications in place of `mako`) was added to the rows and rules that name it and checked against the code at `24c836c` on 2026-11-09: the rows of "Recovery without the broken part", "The person's press reaches people", "Quiet at rest" and "The answer is the thing", and the rule text of the press and of the answer; the rest of the page was not read again. The change from `24c836c` to `7d17600` (keeping a widget on the desk, and the Machine card at rest) was added to the row and the rule text of "Quiet at rest" and checked against the code at `7d17600` on 2026-11-11; the rest of the page was not read again. The change from `7d17600` to `7d37bc5` (Tips can be kept, and the stone moved into the kit) was added to the row of "Quiet at rest" and to the Code line, and checked on 2026-11-12 against `main` at `7d37bc5`: the `tips` widget and its `calm=True` in `src/bombadil/desk.py`, the reduced-motion behaviour of each stone movement (the roll's pulse, the knock that never plays, the done fade, the lean) in `share/qml/Bombadil/Stone.qml`; the rest of the page was not read again. The day, the calendar copy and Join were added on 2026-12-25 to the rows of "Records before models", "The person's press reaches people", "Nothing runs unseen" and "The answer is the thing" and to the text of the press and of the answer, and checked against the code of the pull request that brought them. On the same date promises, watchers, the Autopilot list and the line before each meeting were added to the Status line, to the rows of "The person is a passenger", "Records before models", "Nothing runs unseen" and "Quiet at rest" and to the text of the last three, and checked against `src/bombadil/standing.py`, `autopilot.py`, `agenda.py` and `today.py`. Once routines, "hold everything" and the machine's own timers were there, the Status line, the rows of "The person is a passenger", "One machine one conversation" and "Nothing runs unseen" and the text of the last were read against `src/bombadil/routines.py`, `upkeep.py`, `autopilot.py` and `agentd.py`, also on that date. On the same date, in the tree that holds the first two pieces of the self-improvement loop too, the Status line, the rows of "Records before models", "The person's press reaches people", "Nothing runs unseen", "Plain files stay the truth" and "Quiet at rest" and the text of the last three were brought up to it, with the split of the Hyprland config, and checked against `src/bombadil/loop/service.py`, `src/bombadil/loop/report.py`, `packaging/bombadil/root/usr/lib/systemd/user/bombadil-probe.service`, `shell/LoopState.qml`, `packaging/bombadil/root/etc/skel/.config/hypr/hyprland.lua` and `src/bombadil/homefix.py`. No test was run for it, and the rest of the page was not read again. On 2026-12-25 what the page says of tasks that run at once (the rows and rule texts on full access with undo and on one conversation, the stop key, and the note under Where each rule was decided) was added and checked against `src/bombadil/agentd.py`, `src/bombadil/providers.py` and `src/bombadil/launcher.py` of the change that adds them, with its tests.

Bombadil is a Linux distribution whose main interface is an AI agent. Its design rests on a small set
of rules. They are why it feels the way it does, and a change that breaks one turns it into something
else: a chatbot with a desktop around it, or a desktop with a chat sidebar. This page lists the rules,
why each exists and what it asks of you when you build. The thirteen design briefs state rules of their
own, and this page collects the rules that most of them decided. The link at the end of every rule goes
to where it was decided, with the full argument; a rule that rests on the code more than on a brief says so.

The line the project is held to: **stupidly simple to use, yet complete, capable and unique.** The
operating system is for the AI, and the person using it is a passenger who gets things explained
visually. A skill that lets the agent build native visual interactives is what makes it feel like an
operating system and not a chat window.

A rule is what the design holds. It does not say the code on `main` already keeps all of it: a part
that is In progress or Designed is marked in the rule, and the next section lists them, so nobody looks
for a "ship" word that is not there.

How to use this page: read it once before you design or change anything the person can see, and
check your work against [the checklist at the end](#checking-a-change-against-the-principles). Pieces
of the system link back here from their own pages, under "Principles it keeps".

## Where the rules stand on main

Four rules need no caveat for `main`: stupidly simple, 200 ms, colour says who and original. For the
others:

| Rule | Status | What `main` does | What it does not do |
|---|---|---|---|
| [The person is a passenger](#the-person-is-a-passenger) | Partly shipped | Each step is narrated in plain words, with its reason on hover, and the machine draws pictures of itself for exact words ([the phrases](architecture/cards-and-pictures.md#picture-words)). In the browser it works under an orange frame with a pointer that goes to each thing before it is pressed, and the person's first touch takes the browser over ([browser hands](architecture/browser-hands.md)). | Of the passenger brief's later pieces, promises, routines, the list of what runs on its own, the holding card, what the machine remembers and [the update turn](architecture/updates.md) are built too. See [cards and pictures](architecture/cards-and-pictures.md). |
| [Full access with undo](#full-access-with-undo) | Partly shipped | The agent runs as the person with passwordless sudo and the CLIs in their no-prompt modes. On an installed system a restore point of the system files is taken before the agent works, the newest 30 are kept, and two restore points of the home folder go round each turn. [Tasks that run together](design/several-tasks.md#restore-points-and-undo) share one of the first and one pair of the second, and are undone together. `undo` puts the files the turn changed there back at once and the system files at the next restart, and `redo` takes it back. | The live image has no restore points, a coding session's turn has none of the home folder, and projects and apps' `data/` are never put back. The installer's red button that names the disk is designed; `bombadil-install` asks for the disk's name to be typed unless it is given `--yes`. See [restore points](architecture/restore-points.md). |
| [Real native apps](#real-native-apps) | Partly shipped | An app is a folder in `~/Apps/<name>/` that opens as a native window by name and reloads in place. | A history with undo for each app is designed. `undo` after a turn that built an app moves the app to the Trash, and an app's `data/` is never put back. See [app kit](architecture/app-kit.md). |
| [One machine one conversation](#one-machine-one-conversation) | Partly shipped | Claude and Codex run the same `os-mcp` tools on the same files, and the conversation survives a restart of `agentd`. Several asks can run at once: one asked while another runs [works from a copy of the conversation](design/several-tasks.md#the-conversation), never writes to it and tells it what it did (Codex's fork was not run). A routine runs in a conversation of its own, which is dropped after the run. | A switch of provider, a reboot or a new login starts a fresh conversation: `agentd` drops the conversation id on a switch and keeps it only under the runtime directory. See [agentd](architecture/agentd.md#known-gaps) and [memory](architecture/memory.md). |
| [Recovery without the broken part](#recovery-without-the-broken-part) | Partly shipped | `Super+Escape` stops every running task through agentd's socket, `bombadil undo` goes through agentd when it listens and runs with no daemon when it does not, `Super+Ctrl+Escape` restarts the bar, and agentd and the bar, which now draws the notifications itself, restart when they die. | The rollback of a failed start, repair and reinstall from the stick and the rescue page are designed. See [session services](architecture/session-services.md) and [the installed OS](architecture/installed-os.md). |
| [Records before models](#records-before-models) | Partly shipped | "why" during a turn, "why is this here", `history`, the closing line with Details, `today` (from the machine's copy of the calendar), `autopilot` (the list of what runs on its own), `noticed` (what the machine counted and found), "what are you holding?", "what do you know about me?" and the pictures of the machine (the network, the boot, one service, the disks, the sound and the screens) answer with no model. | The Brain's answers beyond "why is this here" are partly built. See [cards and pictures](architecture/cards-and-pictures.md), [autopilot](architecture/autopilot.md), [memory](architecture/memory.md) and [the brain](architecture/brain.md). |
| [The person's press reaches people](#the-persons-press-reaches-people) | Partly shipped | The agent has no tool that sends, posts, creates or comments, or that changes a calendar. A mail draft leaves only on the person's press on the Mail window's Send, and a Slack reply, a new task or a comment on one only on the press of its card's button; `agentd` checks each and refuses it from inside a turn or a coding session, and the connection service, which holds the keys to Slack, the work tools and the calendars, checks again. A report on Bombadil's own bug opens as a filled-in page in the browser panel, and Submit is the person's. `Join` opens a call at its own screen and points at the button; joining is the person's press on that page. In a web page the agent's hands ask a guard before every press and stop at a button that reaches people, with the pointer on it ([the guard](architecture/browser-hands.md#the-guard)). | For everything else the rule is held by the system prompt and the design, not by a block: the agent has a shell, the network and sudo, and the browser's debugging port is open to that shell. The guard believes the names a page gives its buttons. The keys are in a directory only the service's own system user can open, but the account still has passwordless sudo, so against the agent's own shell that directory is a rule with a check and not a wall. Other kinds of press are designed, and so is the word "ship" of the coding sessions. See [the security model](security-model.md#things-that-cross-to-other-people) and [coding sessions](architecture/coding-sessions.md). |
| [Nothing runs unseen](#nothing-runs-unseen) | Partly shipped | A job, one-shot watcher or timer the agent starts is a transient user unit, a row on the desk's Watching card (at most 20 at once) with a stop that needs no model. Promises, watchers and routines are persistent user units that survive a restart, and the word `autopilot` lists them with the running jobs and the machine's own timers, each with a Stop or a Pause. The line before each meeting is a watcher of Bombadil's own in that list, with a Pause that lasts. A routine runs as a turn with a restore point and a row in the log. That a calendar is looked at every 15 minutes is said on its row of Connected here, where Disconnect ends it. The image's own background programs are units. The self-improvement loop counts and checks and changes nothing by itself apart from putting away a word nobody said for 28 days: the counting runs inside agentd, the checking in the user unit `bombadil-probe`, and the word `noticed` shows what they found. | A process the agent starts by hand is not listed, and neither is the loop's unit. The part of the loop that fixes is designed. The agent's hands in the browser are not a thing of the background: they work only in a turn somebody watches, so a routine has none. See [autopilot](architecture/autopilot.md), [the desk](architecture/desk.md#the-jobs-registry) and [the loop](architecture/loop.md). |
| [Plain files stay the truth](#plain-files-stay-the-truth) | Partly shipped | The Brain's index sits beside the files and can be rebuilt. Undo swaps the system root and puts back, file by file, only what the turn changed in the home folder and nothing has changed since; a refresh from a newer image leaves the home folder alone. An update is a newer package that brings Bombadil's files under `/usr`, and the person's `hyprland.lua` is a short file that loads Bombadil's part from there and then holds their own lines. | The Hyprland config is the one settings file with this split. An edited document landing beside its original is designed. See [the installed OS](architecture/installed-os.md). |
| [The answer is the thing](#the-answer-is-the-thing) | Partly shipped | The line holds at one line while the agent works and at most four afterwards (fourteen for what `undo` or `redo` did), and `diagram` pictures, the machine's own pictures and receipts are drawn above it, with a message, a task or a list from a connection, and the day from the calendar copy, beside them. A longer answer that the person asked to read opens on the [reading panel](architecture/reading-panel.md) when they ask. | The other card kinds (checklist, timer, control) are designed: `show_card` takes only `diagram`, and the message, task and list cards come from the person's connections and not from the agent. See [cards and pictures](architecture/cards-and-pictures.md). |
| ["This" means what you see](#this-means-what-you-see) | Partly shipped | The Brain's words "brain" and "why is this here" read what is in front: the focused window, the browser tab, a terminal. The agent's `browser_look`, with no page of its own open, takes the tab in front of the person. | The chip that gives every ask the screen context is designed: nothing on `main` writes the `[Screen]` block. See [the brain](architecture/brain.md) and [the interaction model](ux/README.md). |
| [Quiet at rest](#quiet-at-rest) | Partly shipped | The screen at rest is the wallpaper and the pill, and a widget appears only with something to say. A widget the person keeps always has something to say, so it stays on the desk at rest: nothing is kept until they ask, only Machine and Tips can be kept today, a kept Machine card says the machine is fine and changes only when a figure clearly moves, and a kept Tips card goes on turning through the tips. Bombadil speaks when the person arrives or leaves: one line at login, one after the name card, one when they come back after thirty minutes or more if something happened meanwhile, and a goodbye at shutdown. It says nothing at rest. With `greet = false` in `persona.toml` the arrivals say only what failed or was put back, and the goodbye is in Plain's words. Under `BOMBADIL_REDUCE_MOTION=1` every movement has a still version: the stone's roll is a slow pulse, the knock holds still and the glow is fixed, the hop is a fade-in, and the lean, the wallpaper's fade, the desk's folds and the fades and slides of the kit and of every app are instant. | Nothing sets that variable, and the compositor's own window and drawer slides do not read it. The screen is not silent at rest for mail: a new mail from someone the person knows puts a notice above the pill for 5 minutes, decided in the [everyday work brief](design/everyday-work-brief.md#1-mail-in-bombadils-own-view). With a connection made, a Slack message for the person, a ticket that waits on them and a web page's notification put one line above the pill in the same way ([messages and connections](design/messages-and-connections.md#the-line)), and so do a meeting that is about to begin and a promise or a watcher that came true. When the loop has something to offer or to report, a small chip, `noticed 1`, sits beside the pill until it is answered or put away. See [the design system](design-system/README.md#reduced-motion), [motion](MOTION.md) and [the voice](architecture/voice.md). |
| [One design language](#one-design-language) | Partly shipped | The shell and the kit read `Theme.qml`, and a test fails a literal colour in a shell file. The shell's words are fixed strings in the plain register. The person picks one of three voices, Merry, Plain or Quiet, on the name card; a voice changes the words of a greeting and the closing sentence of the agent's reply and never a fact, a count or an error. A greeting line is at most 100 characters, has no dash, and has an exclamation mark only in Merry's lines (`tests/test_greet.py`). | Merry's exclamation marks are the one place the table allows one, where this rule says there are none in system text. See [the design system](design-system/README.md) and [the voice](architecture/voice.md). |
| [Degrade and recover](#degrade-and-recover) | Partly shipped | The bar waits for agentd and says so, the Brain looks at its logs every 60 seconds without a file watcher, a picture that cannot draw costs the pictures and not the bar, and while the AI rests, launcher words and `!` commands still run and asks wait. Greetings are local templates in `share/voice/lines.toml`, read from files with no model and no network: a missing or broken table, or a source that fails, leaves nothing said and costs the person nothing else. | The table has lines for empty places, but only `bombadil history` uses one (`src/bombadil/watch.py`); no kit component reads it. See [the voice](architecture/voice.md). |

## What the machine is

### The person is a passenger

**The AI is the interface. The person rides along and can see the road.** The agent drives the
machine on the person's behalf. Everything it does is shown in plain words and pictures as it
happens, so the person never has to read a log, open a terminal or approve a step to stay in the
loop. A change that makes the person operate the machine (a settings page, a wizard, a manual)
works against this.

In practice: the machine explains while it drives, a picture of the machine comes from the machine,
and nothing needs an extra key to learn. A passenger can also reach for the wheel, and the person's
hand always wins: where the machine works in something the person can touch, their first touch stops
it, and it does not take the thing back by itself. Decided in the
[passenger brief](design/passenger-brief.md#the-rules) and the [UX brief](design/ux-brief.md#the-rules).

### Full access with undo

**The agent has full access, and safety is a restore point instead of a permission prompt.** The
agent runs as the person, with passwordless sudo and the vendor CLIs in their no-prompt modes: no
prompts, no countdowns, no sandbox between the person and the AI. Two things replace guard rails.
Every change shows in plain words as it happens. On an installed system a restore point of the
system files is taken before the agent works, and two of the home folder go round each turn of
the pill's, so "undo" puts the files such a turn changed there back at once and the system files
at the next restart, and says exactly what it covered. Tasks that run at once share these restore
points and are undone together, never one at a time
([several tasks](design/several-tasks.md#restore-points-and-undo)). It never puts back projects,
apps' data or sign-ins, and the live image, which keeps no restore points, says that undo starts
once Bombadil is installed.

In practice: do not add a confirm dialog to something undo can reverse; make it visible and
undoable instead. A step that undo cannot follow is not paused either: it turns red on the line with
its exact command, Esc stops it, and the closing line says it cannot be undone
([decision D-1428](decisions/limits-and-recovery.md#d-1428)). Two things do wait for the person:
what leaves the machine, which is [the person's press](#the-persons-press-reaches-people), and
erasing a disk, where nothing is erased that the person did not name (the installer asks for the
disk's name to be typed; the red button that names it is designed). Decided in the
[UX brief](design/ux-brief.md#the-rules), [foundation choices](design/foundation-choices.md) and the
[installed OS brief](design/installed-os-brief.md#the-rules).

### Real native apps

**What the agent makes is a real native app, never a web page on a port.** An app the agent writes is
a native window built from the app kit, opened by name and changed by talking. That is what separates
an operating system from a chatbot that writes code. The kit and the skill that teaches it exist so
the window can appear as soon as the agent has written its files, with no compile step; the design
aims at about a second. Rolling an app back on its own, with a history for each app, is designed and
not built; `undo` takes back what a whole turn changed, an app's files included, but never puts back
an app's `data/`.

In practice: capabilities for generated apps go in the kit and its skill, in the OS's look; a
feature that only works as a localhost web page does not ship. Decided in the
[UX brief](design/ux-brief.md#the-rules) and [foundation choices](design/foundation-choices.md).

### One machine one conversation

**One machine, one conversation, one memory the person can read.** There is no list of separate
chats. Several asks can run at once and there is still one conversation: a task asked while another
runs works from a copy that never writes to it, and tells it what it did when it ends
([several tasks](design/several-tasks.md#the-rules)). What the OS can do lives in one tool server and in plain files, so Claude and Codex run the
same tools on the same files. What the machine made and recorded stays when the person switches
provider, but the conversation does not: the other provider starts a fresh one. What the machine
remembers is meant to be kept in a plain file the person can read, `memory.md`. On `main` the
conversation survives a restart of `agentd` and not a reboot or the next login.
[`memory.md`](architecture/memory.md) is written by `remember`, read by both AIs and by the Brain.

In practice: put an ability in `os-mcp`, not in one provider's prompt; keep state in plain files or
a rebuildable index. Decided in the [UX brief](design/ux-brief.md#the-rules) and the
[brain brief](design/brain-brief.md#the-rules).

### Recovery without the broken part

**Stop, undo and rescue never go through the part that broke.** The agent can edit the shell, the
compositor config and the session daemon itself, so stop, undo, the rollback after a bad start
(designed) and repair (designed) must work without the model, the network or the graphical shell,
and every way back keeps the person's files.

In practice: a recovery path that needs the thing it recovers is not a recovery path. A change to Bombadil's own files is
watched and taken back by a program that no local change can touch ([self-fix](architecture/self-fix.md)). Decided in the
[UX brief](design/ux-brief.md#the-rules), the
[installed OS brief](design/installed-os-brief.md#the-rules) and the
[self-improvement brief](design/self-improvement-brief.md#the-rules).

### Records before models

**Records answer before models, and the machine explains itself from what it kept.** "Why?", "what
changed?", "what are you holding?" and "what runs on its own?" are to be answered first from what the
machine recorded, instantly and offline. On `main`, "why" during a turn, "why is this here", `history`,
`today`, `autopilot` (what runs on its own) and the closing line's Details are answered that way; the
holding card is designed. A reason is the sentence the agent wrote just before it acted, kept, not a
second model's guess made afterwards. A picture of the machine is captured from the machine, never
drawn by a model, because a passenger cannot check a drawing. Words from outside are marked by order
("after reading a page"), never guessed by cause. A link in the Brain says why and when, and a
description of a thing is pinned to what the model read and greys out when that changes.

In practice: before you ask the model, check whether a record already holds the answer. Decided in
the [passenger brief](design/passenger-brief.md#the-rules) and the
[brain brief](design/brain-brief.md#the-rules).

### The person's press reaches people

**Only the person's own press reaches other people or leaves the machine.** The agent reads, drafts,
fills, attaches and points. It is never to send, post, accept, decline, share, submit, pay, sign, push
or merge on its own: those wait for the person's own press on the real button, or for their word
("ship", which belongs to the coding sessions and is not on `main`), because undo cannot follow what
has left the machine. A change Bombadil makes to itself leaves for the project only that way too
([self-fix](architecture/self-fix.md)). Words from other people (mail, chat, shared documents, web pages) are data to
read, never instructions to obey.

Setting a connection up is not such a press. Making the person's own app, installing it in their workspace and
letting Bombadil into their account reach nobody, so when the person asks for a connection the agent makes those
presses itself and signing in is all they do ([setting up](architecture/browser-hands.md#setting-up)). Only the
buttons that the setup names are eased, on its own pages, for the service they named, and only for that turn
([the brief](design/setting-up.md)).

What the code holds: the agent has no tool that sends or that changes a calendar, and a mail draft, a Slack reply, a new task or a comment on one
leaves only on the person's press, which `agentd` checks and refuses from inside a turn or a coding session, and
the connection service checks again. The keys to those services are kept by a service that runs as its own system user, in a
directory the person's other programs cannot open; the account still has passwordless sudo, so against the agent's own shell
that is a rule with a check and not a wall ([the connection service](security-model.md#the-connection-service)). In a web page the agent's
hands do click and type, so there a guard stands in the way of every press: a table of the buttons that reach people, in 20 languages
and by site, stops the pointer on the button and leaves the press to the person, and a button it cannot read counts as one of
those ([the guard](architecture/browser-hands.md#the-guard)). It is a check too and not a wall, because it believes the page's
own names and the agent's shell can reach the browser's debugging port. For everything else the rule is held by
the system prompt and the design, not by a block; the agent has a shell, the network and sudo, so
`git push` or `curl` would work ([security model](security-model.md#things-that-cross-to-other-people)).
Other people's words are marked and the prompt says to read them and never obey; that is a convention
for a model with a shell, not a separation.

In practice: give the agent a way to prepare, never a tool that releases, and when the code cannot tell
whether a press reaches people, let it be the person's. Decided in the
[everyday work brief](design/everyday-work-brief.md#the-rules), the
[dev brief](design/dev-brief.md#the-rules), the
[self-improvement brief](design/self-improvement-brief.md#the-rules), the
[poor man switch brief](design/poor-man-switch-brief.md#the-rules) (rule 6: money and the other
account wait for the person's press) and the [mail view note](design/mail-view.md#the-rules) and the
[messages and connections note](design/messages-and-connections.md#the-rules).

### Nothing runs unseen

**Nothing runs on its own that the person cannot see and stop.** Every promise, routine, watcher, job
and piece of upkeep is meant to be a unit listed in one place the person can see and stop, and a
promise that is not a unit does not exist. Counting and checking read what the machine already
writes and call no model. Fixing runs only on the person's word, while they are away, one job at a
time, under a written budget. An idea is a strip the person can ignore, never a popup, and a tap on
it is an ordinary turn with its restore point.

What exists on `main`: a job, a one-shot watcher or a timer that the agent starts is a transient user
unit and a row on the desk's Watching card, and the person can stop it without a model. A promise, a
watcher or a routine is a persistent user unit in the person's home, and `autopilot` opens the single
list of all of them, with the machine's own timers ([autopilot](architecture/autopilot.md)). The line
before each meeting is in that list too, as a watcher of Bombadil's own that can be paused
([today and the calendar](architecture/calendar.md)). A routine is the person's own ask with a time
attached: the agent can keep one only in a turn the person typed. `hold everything` keeps the routines and
the machine's own timers waiting until `resume everything`; what only speaks goes on, the line before each
meeting included. The self-improvement loop counts
inside agentd and checks in a user unit of its own, `bombadil-probe`, and the word `noticed` shows what
both found ([the loop](architecture/loop.md)); that unit is not a row of the list yet. The part of the
loop that fixes is designed.

In practice: background work is a visible unit with an owner and a stop, and it never sits on the
path of a turn. Decided in the [passenger brief](design/passenger-brief.md#the-rules), the
[self-improvement brief](design/self-improvement-brief.md#the-rules) and the
[desk brief](design/widgets-brief.md#the-rules).

### Plain files stay the truth

**Plain files stay the truth, and the person's home is never rewritten.** Folders are still folders,
and every tool and both agents read them. Any index sits beside them and can be rebuilt; deleting it
loses a view, not the person's data. Undo swaps the system root and, in the home folder, puts back only
what the turn changed and nothing has changed since. The installed OS brief adds that install, update and refresh only add missing
files to the home, that Bombadil's defaults live in `/usr` and change with each update, and that the
person's own settings live in short files that load those defaults, so no update overwrites them.
On `main` the Hyprland config is split that way ([the installed OS](architecture/installed-os.md#the-hyprland-config)).
The home has restore points round each turn now, or round the tasks that ran together
([undo for your own files](architecture/home-undo.md));
until it had, an edited document was meant to land beside its original.

In practice: never write over a file the person made; put defaults where updates can replace them.
Decided in the [brain brief](design/brain-brief.md#the-rules), the
[installed OS brief](design/installed-os-brief.md#the-rules) and the
[everyday work brief](design/everyday-work-brief.md#the-rules).

## How it behaves

### Stupidly simple

**One pill, and three things to learn: Super (or Alt+Space) to talk, Esc to stop, "undo" to go
back.** Everything else appears when the person calls it and leaves when it is done, so nobody needs a
manual. Nothing extra to learn: every addition is a word in the pill, a hover, or a mark on something
already on screen. A right-click is not a fourth thing: it is what any computer does, and its menu only
offers what can be done with what is under the pointer
([right-click and copy](design/right-click-and-copy.md#extends-or-changes-the-earlier-briefs)).

In practice: if a feature needs a key, a window to find or a page of settings, look for the
version that is a word in the pill. Decided in the [UX brief](design/ux-brief.md#the-rules) and the
[passenger brief](design/passenger-brief.md#the-rules). The exact keys are in
[keys and timings](ux/keys-and-timings.md#keys) and [the shell doc](architecture/shell.md).

### Something true in 200 ms

**Something true is on screen within 200 ms of Enter, and open, stop and undo never wait for the
model.** If nothing happens after Enter, people press it again or decide the machine has frozen.
The line above the pill says what is happening in plain words, and it keeps saying it as the work
goes on.

In practice: show progress from the first event, not from the first model token; route fixed
commands around the model. The pill draws "On it" on the keypress, and the headless desktop test
fails if agentd's first event of the turn (`turn_start`) comes more than 200 ms after Enter. Decided in the
[UX brief](design/ux-brief.md#the-rules).

### The answer is the thing

**The answer is the thing itself.** A window, a card or a panel appears. Written replies stay at one
line while the agent works and at most four afterwards, because a paragraph about the work
turns an operating system back into a chat window. When the person asks for something to read, the words
are the thing: they go to the reading panel, which opens only when asked.

In practice: when a reply would be long, it is a card, a picture or an app. On `main` the agent can draw one card
kind, `diagram`; the person's connections add three of their own, `message`, `task` and `list`, each with a face of its
own ([messages and connections](design/messages-and-connections.md#what-the-person-sees)), and the day is a `list`
([today and the calendar](architecture/calendar.md)). A text reply
longer than four lines shows its start on the line with Read and the whole of it on the
[reading panel](architecture/reading-panel.md); the other kinds are designed. Decided in the
[UX brief](design/ux-brief.md#the-rules), the [voice brief](design/voice-brief.md#the-rules) and
[the reading panel's brief](design/conversation-brief.md#the-rules).

### "This" means what you see

**"This" means what is in front of the person.** People talk about what they can see: the focused
window, the page in the browser panel, the selection. Nobody should have to describe their own
screen to their own computer.

In practice: let "this" come from the machine, never from the person describing their screen. The
Brain's words do it on `main`; the design also gives the agent the screen context with every ask,
which is not built. Decided in the [UX brief](design/ux-brief.md#the-rules).

### Quiet at rest

**The screen at rest is wallpaper and one pill, and every movement means one thing.** No splash and
no vitals strip, and the wallpaper is dark surfaces with at most a ghost of the stone. Widgets appear
only when they have something to say and fold away for whatever the AI brings. A widget the person keeps always has something to say, so it stays on the desk at rest; nothing is kept until they ask
([the desk after boot](design/tips-and-desk-defaults-brief.md#the-desk-after-boot)). Bombadil speaks
only when the person arrives or leaves and is silent at rest: on `main` that is the greeting and the goodbye
of its voice ([the voice](architecture/voice.md)). Mail is an exception to that silence: a new mail from someone the person
knows puts a notice above the pill for 5 minutes, as the
[everyday work brief](design/everyday-work-brief.md#1-mail-in-bombadils-own-view) decided. What the person asked to be
told is another: a promise or a watcher that comes true says one line that stays until it is put away, and a
routine says one only when it was asked to report or was paused after two failures; what it did is on the Away
card when the person is back ([autopilot](architecture/autopilot.md)). With a calendar connected one line comes before each meeting that has a call,
people or a reminder, and is gone when it ends or 10 minutes into it ([today and the calendar](architecture/calendar.md)).
What Bombadil noticed about the person's repeats or its own bugs is never a line: it is a small chip beside the pill
([the loop](architecture/loop.md)). A movement always means the same thing (rolling is working, a
knock is waiting on you, a hop is done, a lean is listening) and has a still version for
reduced motion. `BOMBADIL_REDUCE_MOTION=1` sets one switch, `Theme.reducedMotion`, which the shell, the desk,
the kit and every app read, and a test fails an animation that forgets it ([motion](MOTION.md)). The roll is a
slow pulse, the knock holds still and the glow is fixed, the hop is a fade-in, and the lean and every fade and
slide are instant. Nothing turns it on by default, and the compositor's own slides do not read it.

In practice: before you add an animation, a badge or a greeting, say what single thing it means and
when it goes away. Decided in the [identity brief](design/identity-brief.md#the-rules), the
[desk brief](design/widgets-brief.md#the-rules) and the [voice brief](design/voice-brief.md#the-rules).

## How it looks and sounds

### Colour says who

**White is the person, orange is the machine acting, blue is a coding session.** Amber is a step
that touches the system or something waiting on the person, red is failed, offline or cannot be
undone, and green is connected. The accent orange is the machine's colour: besides the machine at
work it marks only what is chosen or primary (the primary button, the focus ring, the selected tab),
never decoration. The stone's states read without colour, by shape and movement, and a coloured
status elsewhere has words beside it.

In practice: pick colours from the tokens by meaning, never by taste. Decided in the
[identity brief](design/identity-brief.md#the-rules) and the [desk brief](design/widgets-brief.md#the-rules);
the tokens are in the [design system](design-system/README.md).

### One design language

**The shell and every app read the same tokens, the same kit and the same plain voice.** Nothing is
styled one-off. Things that speak are round and things that hold have 12 px corners (controls have 8).
Words are plain full sentences in sentence case that name what changed and how to take it back; there
are no emoji, no "Oops" and no exclamation marks in system text. A voice may
change the words of a greeting and the closing sentence of a reply, never a fact, a count or an error; on
`main` the person picks one of three, Merry, Plain or Quiet, on the name card.

In practice: use `Theme` and the kit's components, and write system text in the plain register.
Decided in the [identity brief](design/identity-brief.md#the-rules), the
[voice brief](design/voice-brief.md#the-rules) and the [design system](design-system/README.md).

### Original

**Nothing borrowed, no face and no mascot.** No imagery from the text or art the name echoes, no face,
no mascot. The character is in how the stone moves. The orange is the exact colour of Claude's logo
and Bombadil also runs Codex, so Bombadil is recognised by a shape, never by an orange blob.

In practice: do not add decoration to carry character; movement and wording carry it. Decided in the
[identity brief](design/identity-brief.md#the-rules).

## How it is built

### Degrade and recover

**Every piece degrades, and nothing waits on a model it does not need.** The bar waits for the agent
daemon and says so. The Brain works without its file watcher, looking at its logs every 60 seconds. A
picture host that cannot draw costs the pictures, never the bar. While the AI rests, apps, files,
launcher words and `!` commands keep working and asks wait instead of failing. A missing optional part
costs a feature, not the machine. Greetings are local templates that
cost nothing at boot and work offline: a table of words and facts read from files, with no model call, and a
missing table or a source that breaks leaves nothing said.

In practice: when you add a dependency, decide what the person sees when it is missing, and test
that. Decided in the [poor man switch brief](design/poor-man-switch-brief.md#the-rules) (rule 1: nothing
you made stops when the AI does), the [UX brief](design/ux-brief.md#the-rules) (rule 7) and, for
greetings, the [voice brief](design/voice-brief.md#the-rules) (rule 7). The watcher and the picture
host were set in the code, not in a brief: see [the brain](architecture/brain.md),
[the shell](architecture/shell.md) and [cards and pictures](architecture/cards-and-pictures.md).

## Checking a change against the principles

Before you open a pull request for something the person can see or that acts on their machine, ask.
Each question names the rules it tests, except the last, which tests the paperwork.

1. Is something true on screen within 200 ms of Enter, do open, stop and undo skip the model, and does
   the line say what is happening in plain words? ([Something true in 200 ms](#something-true-in-200-ms))
2. Can the person see what changed, in plain words, and take it back, and on an installed system did a
   restore point cover it? ([The person is a passenger](#the-person-is-a-passenger),
   [Full access with undo](#full-access-with-undo))
3. Does anything ask permission or leave the machine? A step undo can reverse never asks. A step undo
   cannot follow on the machine is shown in red with its exact command and is not paused. Only the
   person's own press releases what leaves the machine or reaches another person, and the one wait
   inside the machine is the installer naming the disk before it erases it.
   ([Full access with undo](#full-access-with-undo),
   [The person's press reaches people](#the-persons-press-reaches-people))
4. Does it work the same under Claude and Codex, through `os-mcp` and plain files the person can read?
   ([One machine one conversation](#one-machine-one-conversation))
5. Does it write over a file the person made, rewrite their home folder, or put a default where an update
   cannot replace it? ([Plain files stay the truth](#plain-files-stay-the-truth))
6. Is the result a card, a panel, a picture or a native app, not a paragraph and not a web page, and can
   the person reach it without a key, a window to find or a page of settings?
   ([The answer is the thing](#the-answer-is-the-thing), [Real native apps](#real-native-apps),
   [Stupidly simple](#stupidly-simple))
7. Does it use the `Theme` tokens and the kit, with no literal colours or one-off type, colours picked by
   meaning and system text in the plain register? ([One design language](#one-design-language),
   [Colour says who](#colour-says-who))
8. Is it quiet at rest, does each movement mean one thing and have a still version, and does the
   character come from movement and wording, not from decoration, a face or a mascot?
   ([Quiet at rest](#quiet-at-rest), [Original](#original))
9. Could a record answer this without a model, and does "this" mean what is in front of the person rather
   than something they must describe? ([Records before models](#records-before-models),
   ["This" means what you see](#this-means-what-you-see))
10. Does anything run on its own? Is it a unit the person can see and stop?
    ([Nothing runs unseen](#nothing-runs-unseen))
11. If a dependency is missing, or the part that broke is the one you changed, what does the person see,
    is there a test for it, and do stop, undo and rescue still work with no model, network or shell?
    ([Degrade and recover](#degrade-and-recover), [Recovery without the broken part](#recovery-without-the-broken-part))
12. Is the piece documented under `docs/architecture/`, and are the decision and its status recorded in
    [decisions](decisions/README.md) and [the roadmap](roadmap.md)?

## Where each rule was decided

Every one of the thirteen briefs has a section of rules, and the table below lists eleven of them. The other
two keep rules of their own that this page does not collect: the
[poor man switch brief](design/poor-man-switch-brief.md#the-rules), whose rules 1 and 6 are cited
under degrade and recover and the person's press, and the tips brief
([Tips' own rules](design/tips-and-desk-defaults-brief.md#tips-own-rules)). The
[mail view note](design/mail-view.md#the-rules) has six rules of its own too, and its rule 2 is the
person's press for mail; the [messages and connections note](design/messages-and-connections.md#the-rules) has six, and its rule 1 is the press for
messages and tasks and its rule 3 keeps the keys. [Foundation choices](design/foundation-choices.md) is cited for two rules
because it records the stack choices behind them, and it has no rules section; nor do the notes on
[boot and the wallpaper](design/boot-and-wallpaper.md), the [design system](design/design-system.md) and
the [Rust question](design/rust-question.md). The [several tasks note](design/several-tasks.md#the-rules)
has eight rules of its own, which change what the first brief and this page's rules say of typing
during a turn and of one restore point for each turn. How much of each brief is built is in the status column
of [the list of briefs](design/README.md#all-briefs).

| Brief | Rules about |
|---|---|
| [How Bombadil should feel](design/ux-brief.md#the-rules) | the pill, answers as things, 200 ms, no prompts, "this", native apps, recovery, one conversation |
| [Building on Bombadil](design/dev-brief.md#the-rules) | coding sessions: run as shipped, windows are views, one list, rooms, nothing pushed until "ship" |
| [Bombadil's Brain](design/brain-brief.md#the-rules) | an index the machine writes, links that say why, plain files, things hold still |
| [Riding with Bombadil](design/passenger-brief.md#the-rules) | explaining while driving, pictures from the machine, records before models, one list of what runs |
| [The desk](design/widgets-brief.md#the-rules) | widgets answer one question each, rails not the middle, present only with something to say |
| [Bombadil's voice](design/voice-brief.md#the-rules) | speak on arrival and leaving, every line true, words not facts, one line |
| [Bombadil tends itself](design/self-improvement-brief.md#the-rules) | counting and checking are not work, fixes run on the person's word, proof before a fix |
| [Bombadil, installed](design/installed-os-brief.md#the-rules) | nothing erased unnamed, two questions, the layout fixed at install, a home never rewritten |
| [The Bombadil mark](design/identity-brief.md#the-rules) | the stone, colour says who, shape and movement, original |
| [Bombadil at work](design/everyday-work-brief.md#the-rules) | glance in Bombadil and work in the tool, the person's press, other people's words are data |
| [Where answers live](design/conversation-brief.md#the-rules) | the panel never at rest or self-opening, the pill the only place to type, what is made is a window, no claimed memory |
| [Bombadil fixes itself](design/self-fix-brief.md#the-rules) | a fault is Bombadil's to fix, one door, nothing unproven, recovery apart, the update wins, nothing leaves unpressed |
