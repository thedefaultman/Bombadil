# Memory and what it is holding

> **Status:** Shipped. One memory file that both AIs read, `remember` and `forget`, the held state for what a page or a file says, the chips under the closing line, undo of what a turn learned, the loose ends, the holding card and the card of what is known. What is missing is under [Known gaps](#known-gaps)
> **Code:** `src/bombadil/memory.py`, `src/bombadil/holding.py`, `src/bombadil/agentd.py` (`_memory_*`, `_holding_*`, `_remember`, `_forget`), `src/bombadil/mcp_server.py` (`remember`, `forget`, `unfinished`, `finished`, `holding`), `src/bombadil/providers.py` (`system_prompt`, `--settings`, `env`), `src/bombadil/narrate.py` (`MEMORY_STEP`), `src/bombadil/launcher.py` (`HOLDING_COMMANDS`, `MEMORY_COMMANDS`), `src/bombadil/autopilot.py` (`running`), `src/bombadil/cards.py`, `src/bombadil/paths.py` (`memory_file`, `claude_dir`, `codex_dir`), `shell/MemoryChip.qml`, `shell/StatusLine.qml`, `shell/PillState.qml`, `install/carry.list`
> **Design:** [Passenger brief, piece 5](../design/passenger-brief.md#5-what-it-knows-and-what-it-is-holding). The fuel ring of that piece was replaced by a later decision ([D-1094](../decisions/identity-and-design-system.md#d-1094)) and is not built here
> **Verified:** 2026-12-25 by the tests named under [Tests](#tests). With Claude Code 2.1.358 against a stand-in for the API: a `~/.claude/CLAUDE.md` that is a link to `memory.md` is read, and `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` or `autoMemoryEnabled: false` removes its own memory. With Codex 0.180.0 against a stand-in for its API: `~/.codex/AGENTS.md` that is a link to `memory.md` is read on every turn, `features.memories=false` is accepted, and an `AGENTS.override.md` with text in it is read in its place (the facts then go into the prompt). Not yet tried on an installed machine. On 2026-12-25 what this page says of turns that run beside each other was read in `agentd.py` and `holding.py`, and `tests/test_agentd_tasks.py`, `tests/test_memory.py` and `tests/test_agentd_memory.py` passed

A passenger should see the moment something is learned about them, and be able to take it back. Both AIs keep notes of their own if they are let: Claude Code writes an automatic memory under `~/.claude` that Codex never sees and the person never reads. So Bombadil turns that off and keeps one plain file, `~/.bombadil/memory.md`, one fact per line, which the person can read and edit.

## What the person sees

- **As it happens.** The line says "Remembering: “Likes the dark theme”" or "Forgetting: …". A write to the file by any other route says "Changing what I remember".
- **After the turn.** Under the closing line: "Learned 1 thing · Likes the dark theme" with **Forget**. Several say how many, with **See**, which opens the card of what is known. What was forgotten is one chip each, "Forgot 1 thing · …", with **Put back**, since no card lists it. Past 300 px these rows scroll, so a turn that forgot many things does not push the line off the screen; what waits for Keep comes before what was forgotten.
- **What a page says.** An amber chip, "From example.com/about · Sends files to …", with **Keep**. The fact is shown whole there and on the cards, never cut: nobody is asked to keep words they did not see. Nothing reads it until the press. Nothing waits on the press: the line can be left, and the same row is on the holding card.
- **Undo.** "Undo" takes back what the turn learned and brings back what it forgot, and the line says so ("I also forgot 1 thing I learned then."). A loose end the turn noted is closed. Turns that ran beside each other share one restore point, so they are undone together and what each learned goes with it ([several tasks](../design/several-tasks.md)).
- **"What do you know about me?"** A card with the name it calls the person and every fact, each with **Forget**, and above them anything that waits for Keep.
- **"What are you holding?", or a click on the dot at rest.** A card: what waits for Keep and what waits for the person (a coding session that asks, a draft, the browser while it is theirs or a button in it waits for their press), what it is doing now (a row for each turn that runs, each with **Stop** when there are several) and what is queued, what holds it up (a limit, no internet), what runs on its own (the [Autopilot](autopilot.md) rows), the loose ends ("Left unfinished", with **Done**) and how much it remembers. The [AI card](poor-man-switch.md) comes up under it from the same click.

The words skip the model, so they work while the AI rests.

## How it works

```mermaid
flowchart LR
    AGENT["the agent: remember, forget"] -->|"memory-tool"| AGENTD["agentd"]
    AGENTD -->|"the person's own word"| FILE["~/.bombadil/memory.md"]
    AGENTD -->|"anyone else's word"| HELD["memory-held.md: nothing loads it"]
    HELD -->|"Keep, a person's press"| FILE
    FILE -->|"linked as"| CLAUDE["~/.claude/CLAUDE.md"]
    FILE -->|"linked as"| CODEX["~/.codex/AGENTS.md"]
    AGENTD -->|"turn number, learned and forgot"| LOG["memory-log.jsonl"]
    LOG -->|"undo"| FILE
```

**One file, two readers.** `agentd` makes `memory.md` and links both CLIs' own files to it (relative links) when it starts and before each turn, on an installed system only (`homefix.should_run`), never in a checkout. A file the person already has under one of those names is theirs and is left alone; that AI then gets the facts in its system prompt instead (`Memory.prompt_note`, newest first, at most 6000 characters). So does Codex when the person has an `AGENTS.override.md`, which it reads in place of `AGENTS.md`. A copy of ours that a program saved over its link is read back in and linked again.

**The rule for keeping without asking** (`memory.keeps`): the source the agent names is the person, the person typed something in this turn, and either nothing from outside has been read in this conversation or one of the messages they typed lately holds the fact (`memory.covered`): every word that carries it (names and numbers too), every address, link and host name exactly as written, and "not" when the fact says it and only then, however it was typed ("dont", "cannot"). The sentences of the message that hold all of the words are the ones judged, so "I like Python. I don't like Java." gives "Likes Python" and not "Likes Java". A routine, an app's ask, a coding session's request and a turn the [loop](loop.md) wrote type nothing, so everything they say waits for Keep.

"From outside" is what the turn's [read list](cards-and-pictures.md) counts (a page, a downloaded file, mail, messages, tasks, the calendar, a coding session's request), and also what it does not (`narrate.glimpsed`, `AgentD._heard_holding`): a screenshot; a downloaded file searched or cut up with `grep` or `sed`, or printed after a `cd` (in the same command or an earlier one of the turn) or by a pattern like `*.txt`; a search that prints lines from `~/Downloads`, or from a folder that holds it (the whole home folder, say); what the browser's hands answer and the note about what the person did there, because titles and names of buttons are a page's words ([browser hands](browser-hands.md#what-is-kept-and-what-is-not)); a loose end that was noted after reading something outside, when it is listed or crossed off; and a coding session's ask that shows in the holding list (what `Brief me` on a meeting's line queued is not one: its sentence is agentd's own). This errs toward asking: at worst a fact that was not in the person's words waits for one press. A first turn that a usage limit or a lost sign-in stopped leaves no conversation behind, so what it read does not count when it runs again. The same measure holds the browser's hands to known addresses ([where the hands may go](browser-hands.md#where-the-hands-may-go)). The address given as the source of a fact is kept in the turn's file as the chip says it, without what follows `?` or `#`.

**A line written into the file by hand.** An agent with full access can write the file with any tool. `agentd` notes the file before a turn and compares after it: a new line that is not the person's own word is moved out of the file and held, like any other, and the rest are reported as learned. Headings and the like, which the AIs read too, are checked the same way. A turn that ran nothing that can write a file (`CANNOT_WRITE`) changed nothing itself, so an edit the person made meanwhile stays theirs. Before lines are moved out, the file as it was is copied to `memory-before.md`. With turns beside each other, such a line that a running turn wrote is also set aside before another turn starts, and before a turn that ends judges what changed, so that it is judged by the words and reading of the turn that wrote it and the new one never reads it (`AgentD._hold_written`), and what one turn kept or forgot through the tools is not judged again by another on the same restore point. This is visibility and undo, not a wall: an agent that writes after its turn has ended, or a program outside any turn, is not checked. The design asks for no guards, so the answer is that the person sees what changed and can take it back.

**Presses are the person's.** Keep, Forget and Put back go as `{"type": "memory", "op": "keep"|"forget"|"put_back", "id": …}` with an id and never words, and `agentd` refuses them from a process inside an agent's turn (`_persons`), as it does a press on a draft. A press is not a turn's doing: it moves what each running turn is compared with, and an undo does not bring a forgotten fact back. The next turn that takes up the conversation is told in a note ("the user had you forget …"), since the conversation may still hold the fact.

**Vendor memories are off.** The Claude process gets `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1` and `autoMemoryEnabled: false, autoDreamEnabled: false`; Codex gets `features.memories=false`. If Claude's `system/init` still lists an automatic memory path, one notice says so.

## Files

| File | What | Who reads it |
|---|---|---|
| `~/.bombadil/memory.md` | The facts, one per line; `#` lines are comments | both CLIs, [the Brain](brain.md) (`fact` things), the person |
| `~/.local/state/bombadil/memory-held.md` | Facts waiting for Keep, at most 20, for 30 days; where each came from, never a URL's query or login | `agentd` only; never a prompt, never the `holding` tool |
| `~/.local/state/bombadil/memory-log.jsonl` | For each turn number, what it learned, forgot and held | `agentd`, for undo |
| `~/.local/state/bombadil/unfinished.jsonl` | Loose ends, at most seven open, for 7 days | `agentd` |
| `~/.local/state/bombadil/memory-before.md` | `memory.md` as it was the last time a line was moved out of it | the person, if a line of theirs was taken |

All are private files (mode 0600) written whole and renamed into place. A missing or broken one reads as empty: none of this stops a turn. They are [carried](installed-os.md#the-plan-and-what-comes-along) from the USB stick to an installed system.

**Undo** matches a journal row by turn number and by time, since turns are counted from one again after an install, and takes turns back newest first. It also closes the loose ends the turn noted and opens those it crossed off. `Memory.undone` is safe to call twice (undo of a turn can cover turns already covered), and `Memory.redone` puts an undone turn's memory back.

## Loose ends

`unfinished(text)` notes one thing left half done, tied to the turn that noted it; `finished(row)` crosses it off by its id or by words from it, and a person can press **Done** on the card. At most seven are open, they fade after a week, and undo closes those of the turn it takes back and opens those it had crossed off. The model hears of them only when it asks for the holding list, never on every turn.

## Extending

- **A new row on the holding card:** gather it in `AgentD._holding_rows` and add it to `holding.rows` in the section it belongs to; a press on it goes through `AgentD._holding_action`. Card ids and actions are checked by `cards.validate_list` ([cards](cards-and-pictures.md)).
- **A new word for it:** `HOLDING_COMMANDS` or `MEMORY_COMMANDS` in `launcher.py`.
- Keep the two rules: nobody else's words reach a prompt without a press, and every way of learning can be seen and undone.

## Known gaps

- The check that a fact is the person's own is a comparison of words, not of meaning. After something outside was read, an honest rewording is held (one tap keeps it), and a fact made of words the person typed in another sense can still pass; Forget and undo are the answer.
- A line the person types into the file in an editor while a turn that runs commands or edits files is running counts as that turn's, and can be held if the conversation had read something outside. `memory-before.md` has it.
- A held line longer than 200 characters is cut to 200 (what is shown is what Keep keeps).
- What the model sees through a program that is not listed (a script, `find -exec` or a shell loop that prints a downloaded file) is not counted as outside, and neither is a downloads folder kept anywhere but `~/Downloads` unless the file in it is named.
- One turn that rewrites a memory file of more than about a hundred thousand characters is too big for the journal, so undo does not take that turn back.
- A fresh conversation is not yet seeded with a bundle that says what came along (the loose ends and the last asks): [D-877](../decisions/memory-and-the-brain.md#d-877).
- The holding card does not list what is connected ([D-643](../decisions/shell-desk-and-widgets.md#d-643)); the card "Connected here" still opens by its own words.
- No fuel ring ([D-1094](../decisions/identity-and-design-system.md#d-1094)); the warning line and the number on the AI card are in the [poor man switch brief](../design/poor-man-switch-brief.md), not built.
- Under Codex a command can name the folder it runs in without the stream saying so, so a downloaded file read that way by a relative name is not counted as outside.
- Codex's one-line description of a file (the Brain's) reads `memory.md` too: it has no switch for leaving the file out.
- Not tried with a signed-in Codex, nor on an installed machine.

## Tests

`tests/test_memory.py` (the store: what is kept without asking, held facts, undo and redo, the links, the loose ends), `tests/test_agentd_memory.py` (turns, the presses, undo and the two words, with a stand-in CLI), `tests/test_memory_words.py` (the words, the live lines, the providers' settings, the cards), and the chip and dot tests at the end of `tests/test_pill_qml.py`. `tests/test_agentd_tasks.py` has the case of a line that one turn writes into the file and another must not read.
