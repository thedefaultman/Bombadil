# Where answers live: the reading panel

> **Status:** Partly shipped
> **Code:** `src/bombadil/blocks.py`, `src/bombadil/conversation.py`, `shell/ReadingPanel.qml`, `shell/ReaderWindow.qml`, `shell/ConversationState.qml`, and the panel's parts of `shell/StatusLine.qml`, `shell/PillState.qml`, `shell/shell.qml`, `src/bombadil/agentd.py`, `src/bombadil/providers.py` and `src/bombadil/launcher.py`
> **Design:** this brief and its page, [Where Bombadil's answers live](pages/where-answers-live.html)
> **Decided by:** the owner, 2026-12-25, who picked the panel on the right over a sheet from the pill and over cards only
> **Pieces:** 1 is built differently, 2, 3 and 4 are built, with the gaps listed under each
> **Verified:** 2026-12-26 against the branch that builds it: the files and behaviour named below were read and tested there, and the panel was drawn once by the real shell under a headless sway, not on Hyprland or a laptop

You ask how to back up your photos every night. The line above the pill gives you the first sentence, with **Read** beside it. You press Read and a panel slides in from the right. Your windows make room. The answer is there with its steps and two code blocks, each with its own Copy. You copy the script into your editor while the panel stays open. You press × and the panel is gone.

This adds one surface to [How Bombadil should feel](ux-brief.md): the reader from the right that it already planned for long answers (D-762). It differs from that plan in two ways: it opens only when asked, not by itself, and it keeps earlier asks and answers instead of one answer. The pill stays the only place to type, short answers stay on the line, and things Bombadil makes are still windows and cards.

> **Reading note.** Sentences under "Checked" and "Gaps worth thinking about" that say what the code does "today" describe 2026-12-25, before any of this was built. The status block and the notes under each piece say what exists.

## The rules

1. **The panel is never there at rest and never opens by itself.** A panel that appears on its own, or stays on the desk, is the chat sidebar the principles warn about.
2. **The pill is the only place to type.** The panel has no input of its own, so there is one way to talk to the machine.
3. **What Bombadil makes is a window or a card, never a message.** The panel holds words you asked to read.
4. **One conversation.** No "new chat", no list of chats, no chat names, no bubbles, faces or avatars.
5. **Following up is predictable.** Words go to the conversation, or start a task beside one that is busy. They go to a particular task or answer when the pill says "to: ..." because the person pressed Reply, or because that task ended with a question. Without the tag, only a short list of first words ties them to a task: "then", and corrections such as "actually" or "continue" ([what starts, and what waits](several-tasks.md#what-starts-and-what-waits)).
6. **Nothing on screen is fetched or run by showing an answer.** An answer can quote web pages and mail, so it is drawn by Bombadil's own reader of a small set of marks: no images, no HTML, no remote content.
7. **Esc closes the panel before it stops anything**, the order the Widgets card already uses. × closes it too. Stop is a button on each task.
8. **It never claims a memory it does not have.** Where the AI's own conversation started again (a restart, a new login, a change of AI), the panel draws a line. A reply to something above the line sends the old ask and answer along, quoted.

## Build these first

### 1. The full answer is kept and copyable

**What you see:** a finished answer is no longer lost at four lines: Copy takes all of it.

**Built differently (2026-12-26).** The line above the pill did not become selectable and did not get its own Copy, because selectable text cannot cut off with an ellipsis. The line shows **Read** when there is more to it, and Copy is on the panel, taken from the turn log by `agentd` so that all of it goes. A right-click Copy on the line belongs to the work on right-click menus.

### 2. Answers may be formatted

**What you see:** headings, lists and code when you ask for something to read (instructions, an explanation, a draft). Work reports stay one or two sentences.

**What changes:** the reply rule in `src/bombadil/providers.py`, a small block parser with tests (`src/bombadil/blocks.py`) and one reader item (`shell/AnswerBlocks.qml`).

**Built (2026-12-26).** An answer with parts, order or change is still drawn as a picture, as the reply rule says.

### 3. The panel

**What you see:** the panel from the right, filled with your asks and answers, newest at the foot, running tasks under them. It opens with **Read** on a finished line or with the word `chat`. The line with Read stays until it is read or the next ask.

**What changes:** a second layer surface owned by the shell (not a separate app window), anchored right with an exclusive zone so windows make room; history read from `~/.local/state/bombadil/turns.jsonl`, which already holds each ask and its full reply.

**Built (2026-12-26), except** the search in the panel's header drawn on the page. More than one running task at once came with [several tasks](several-tasks.md): the panel has a card for each, with Reply and Stop. Not yet tried on Hyprland or a real laptop: how windows make room, and how smoothly it slides.

### 4. What it did, natively

**What you see:** each step in plain words with its exact command and folded output, and Copy, where a terminal drawer opened before. `bombadil watch` stays as a command, and a running turn keeps the drawer, which follows it as it goes.

**Built (2026-12-26), except:** Copy is on the command only. A step's output can be opened and selected but has no Copy button, because nothing hides secrets in it yet.

## Decisions, confirmed by the owner on 2026-12-25

**Where does a long answer open?** A panel from the right. It is comfortable to read and can stay open beside the thing you are doing. Not taken: a sheet growing out of the pill (sits over your work and has to close to get out of the way), cards only (no conversation on screen; finding an earlier answer takes a word and a list).

## Decisions I picked a default for

**Does it close when you click elsewhere?** No. Following instructions means clicking elsewhere all the time. It closes on ×, on the word `close chat`, or on Esc while the pill or the panel has the keyboard.

**Cover windows or make room?** Make room.

**Which way to open it?** Read on the line, or the word `chat`. No new key to learn. `history` is left to Rewind, which the design has for what changed.

**Full-screen windows and narrow screens.** It does not open over a full-screen window: the panel is in the layer below one. On a narrow screen it covers windows instead of pushing them.

**Secrets and private text.** "What it did" has Copy for a command and none for its output until something hides secrets in it.

**A click on a finished line or Details.** It opens the panel on what that turn did, and on the answer's whole text when there is more. A running turn's line still opens the terminal drawer.

## Cut, and why

- **A chat app in its own window.** It would be a second place to type, cannot sit beside the browser (each app has its own special workspace), and is the chat window the design has always refused.
- **A chat or transcript widget on the desk** (D-590) stays cut.
- **A native chat window for coding agents** (D-333) stays cut. Coding sessions keep their terminals.
- **Threads, a new-chat button, a provider picker.** One machine, one conversation.
- **The sheet from the pill and cards only.** See above; both are drawn on the page.

## Gaps worth thinking about

In the code on 2026-12-26:

- Codex sends no text until the end, so a Codex answer appears whole.
- The pill is a one-line field. Once text can be copied, people will paste errors back, so it should grow to a few lines.
- Older pages come from the last 8 MB of `turns.jsonl`, so very old asks cannot be shown.
- The panel takes the keyboard only while the pointer is over it, for selecting and Ctrl+C. How that feels on Hyprland has not been tried.

Not designed yet:

- A task that ended with a question, and the pill saying "to: ..." on its own (rule 5).
- Finding an old answer by its words.

## What would make it feel like a chat window instead

- The panel open when you sit down, or opening when an answer lands.
- A box to type in at the bottom of the panel.
- Bubbles, avatars, typing dots, a time on every line.
- Answers written long when nobody asked for something to read.
- A card, a picture or an app replaced by a paragraph about it.

## Extends or changes the earlier briefs

- **D-118** (the reply box never grows into a scrolling log with markdown and history): changed. The line above the pill still never grows. There is now a scrolling, formatted history, in a place the person opens, where that decision left the past to Rewind.
- **D-762** (long answers slide in from the right as a reader that closes with Esc): built, and the reader also keeps the conversation and opens only when asked.
- **D-098** (clicking the line opens a terminal with the commands): a finished turn's line opens the panel; a running turn's still opens the terminal.
- The agent's reply rule, "one or two plain sentences, no markdown, no lists": kept for work it has done, lifted when the person asks for something to read. The rule to draw parts, order or change as a picture stays.
- The principle "The answer is the thing": unchanged for doing; for a question, the words are the thing and may be long, in the panel.

## Checked

2026-12-25, before building, read and not run: the line cut a finished reply at four lines (`shell/StatusLine.qml`); Details and a click on the line ran `bombadil watch` in a `foot` drawer (`src/bombadil/launcher.py`); each turn's ask and full reply are appended to `turns.jsonl` (`src/bombadil/agentd.py`); the reply rule is in `src/bombadil/providers.py`. 2026-12-26, built: see [the reading panel](../architecture/reading-panel.md#tests) for what was run.
