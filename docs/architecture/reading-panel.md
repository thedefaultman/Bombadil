# The reading panel

> **Status:** Partly shipped. On `main`: the panel, its formatted answers, Copy, Reply to an answer and to a running task, a card for each running task, "What it did" and the words `chat` and `close chat`. Not built: search, the "to: …" tag that a question would set by itself, and Copy on a step's output.
> **Code:** `src/bombadil/blocks.py`, `src/bombadil/conversation.py`, `shell/ConversationState.qml`, `shell/ReaderWindow.qml`, `shell/ReadingPanel.qml`, `shell/AnswerBlocks.qml`, `shell/ReaderEntry.qml`, `shell/ReaderSteps.qml`, `shell/ReaderTask.qml`, and the panel's parts of `shell/StatusLine.qml`, `shell/PillState.qml`, `shell/shell.qml`, `src/bombadil/agentd.py`, `src/bombadil/providers.py`, `src/bombadil/launcher.py` and `src/bombadil/notifications.py`
> **Design:** [Where answers live](../design/conversation-brief.md), [the page](../design/pages/where-answers-live.html)
> **Verified:** 2026-12-26 against the branch that builds it: the files above were read, the tests under [Tests](#tests) were run, and the panel was drawn once by the real shell and `agentd` with a stand-in AI under a headless sway. What is said of several tasks was checked the same day in the code and by the tests, with the panel offscreen. Nothing was run on Hyprland or a laptop.

The line above the pill shows the start of a finished answer. The reading panel shows all of it, with the asks before it, down the right edge of the screen. It exists so that an explanation, a draft or a comparison can be read, copied from and followed while the person works beside it. It is not a chat window: it has no box to type in, it is never there at rest and it opens only when asked.

## What is built and what is designed

| Part | On `main` |
|---|---|
| The panel: days, past asks and whole answers, a line where the AI started fresh, older pages on request | `shell/ReaderWindow.qml`, `shell/ReadingPanel.qml`, `shell/ReaderEntry.qml` |
| Formatted answers, read by Bombadil's own reader | `src/bombadil/blocks.py`, `shell/AnswerBlocks.qml` |
| Copy of a whole answer, a code block or a step's command | `conversation_copy`, `wl-copy` |
| Reply to an answer | the pill's "to: …" tag, `prompt` with `about` |
| "What it did": each step, its command, its output folded, what was read | `shell/ReaderSteps.qml`, `conversation.steps` |
| A card for each running task at the foot, with its step, Reply and Stop | `shell/ReaderTask.qml`, the `tasks` list in `status` |
| **Read** on the line, and the words `chat` and `close chat` | `shell/StatusLine.qml`, `launcher.py` |

| Part (designed) | What it will do |
|---|---|
| Search | A box in the panel's header that finds an old answer by its words |
| "to: …" for a question | A task that ends with a question points the pill at itself |

## How it works

```mermaid
flowchart LR
    subgraph shell["the bar (Quickshell)"]
        LINE["StatusLine: Read"]
        PILL["PillState, the pill"]
        STATE["ConversationState"]
        PANEL["ReaderWindow and ReadingPanel"]
    end
    subgraph daemon["agentd"]
        AGENT["agentd.py"]
        CONV["conversation.py, blocks.py"]
    end
    LOG["turns.jsonl and turns/*.jsonl"]
    CLIP["wl-copy"]
    LINE -->|"read"| STATE
    PILL -->|"prompt with about"| AGENT
    STATE --> PANEL
    STATE -->|"conversation, steps, copy"| AGENT
    AGENT -->|"page, steps, copied, changed"| STATE
    AGENT --> CONV
    CONV --> LOG
    AGENT --> CLIP
```

**Opening.** Three things open it: Read on a finished line, Details (or a click) on a finished turn's line, and the word `chat`. Read and Details point at the turn, so the panel scrolls to it, and Details also opens "What it did". `chat` goes to the foot. It opens on the screen that has the focus. Read and Details reach the panel only for a turn that will be on it (`turn_end` with `on_panel`: not a routine's run, and not a turn that runs again after a limit or a sign-in) and only when no full-screen window covers it; otherwise Read is not offered and Details opens the terminal drawer as before.

**Reading.** The shell asks for a page (`conversation`). `agentd` reads the end of `turns.jsonl` in a thread, keeps the rows that are an ask of the person's and how it ended (not launcher words, routine runs or turns that will run again), and turns each into an entry: the ask without what the machine put beside it, the answer as blocks, a note for a stopped or failed turn, the model's family name and the time it took. Thirty to a page, oldest first. When a turn ends, `agentd` writes the row and then broadcasts `conversation_changed`, and an open panel asks for the newest page again. A `!command` entry is what the command printed, taken from the turn's own log (the row keeps only its last four lines), with its exit code and whether only the end is kept.

**Staying put.** The panel changes its list in place: an entry that did not change keeps its item, so selected text, unfolded steps and opened output survive a new answer. The view follows the newest end until the person scrolls away, an ask of their own brings it back, the turn that Read points at stays at the top while the text is still being laid out, and Show earlier adds older ones above what is being read. A closed panel keeps only the newest thirty entries.

**The reader of marks.** An answer can quote web pages and mail, so it is never given to a markdown or HTML engine. `blocks.parse` reads headings, paragraphs, lists, fenced code, quotes, tables, and bold, italic, code and links into plain data, and `AnswerBlocks.qml` escapes every run before it is drawn. An image is its words and its address. A link is its words with the address beside it, never a button. Underscores are not marks, so `__init__.py` keeps its name. Characters that draw as nothing are removed. A very long answer is cut at 60,000 characters on screen, and Copy still has all of it (up to 200,000).

**The line above the pill.** When a turn ends well, `agentd` adds two things to `turn_end`: `closing`, the first words of the answer without its marks, when it had marks, and `more: true` when there is more than the line shows. The line then offers **Read**, and it does not fade until the answer has been read, the next ask begins or a notice needs the place.

**Fresh starts.** The AI's own conversation is identified by the `session` of each row. Where it changes, the panel draws "Bombadil started fresh here", and when the last answer belongs to a session other than the live one it draws "Bombadil has started fresh since then" at the foot.

**Reply.** Reply on an answer sets the pill's "to: …" tag. The next words the person types go with `about`, the answer's id, and `agentd` puts a line in front of the prompt: which earlier answer is meant, and, when it was in an older session, ran beside the conversation or was the person's own `!command`, the ask and what was said or printed, quoted and marked as something to read rather than instructions. A task that ran beside the conversation left its own conversation behind, and while `agentd` still has that, a Reply goes on in it and nothing is quoted. Quoted words may hold what a web page or a mail said, so the conversation then counts as having read something from outside, as for a page it opened (the Keep step of memory, for one, applies). The raw error of a failed turn is not quoted. A launcher word or a `!command` does not take the tag.

**Several tasks.** Up to three asks can run at once ([several tasks](../design/several-tasks.md)). The `tasks` list in `status` gives the panel a card for each, and one that waits says "waiting". A task's `status` and `plan` events change its own card, so the steps of two never mix. **Stop** on a card sends `stop` with that task's turn. **Reply** on a card sends `follows`, and the words go on in that task's own conversation once it has ended. A "then" said as a Reply runs only if what it follows worked, as a typed one does. A task that ran beside the conversation is logged with `beside`: its row is not taken for a fresh start of the conversation, and a Reply to its answer goes on in that task's own conversation, or quotes it when `agentd` no longer has that one, because your conversation only got a line about it. What is said in reply about one answer runs one after another, and its words are not read as a correction of a running task. The panel shows the cards of what runs and of the first two that wait, then "and N more waiting", so that a long queue does not push the conversation off it. A card keeps its place while its line changes, and a press within half a second of the cards moving does nothing, since it may have been meant for another one (`ConversationState.slip`, as `PillState.slip` does for Esc). A task that ended beside others is a "done" chip on the bar; for an answer longer than the line holds, a press on it opens the panel.

**The × on windows.** The × that [closing windows](running.md) draws is left out where the panel lies (`CloseButtons.panel`), so on a narrow screen no covered window's × shows over it.

**Right-click.** A right-click, or a long press on a touchscreen, on any words of the panel offers to copy them: the panel finds them with `Kit.Pointed`, `ReaderWindow` puts the place in screen coordinates, and the bar draws its one menu there ([copy and paste](copy-and-paste.md)).

**Copy.** A Copy button sends `conversation_copy` with the answer's id and, for a code block or a command, its number. `agentd` reads the text from the log and puts it on the clipboard with `wl-copy`, so that the whole of it goes, however long. It takes this message only from the person's own shell, as it does for a press that sends something.

**Where it sits.** `ReaderWindow` is a second layer surface in the Top layer, anchored to the top, right and bottom, with an exclusive zone of its width so windows make room. Below 1100 pixels of screen width the zone is 0 and it covers windows, and it stops above whatever rises from the pill (the line, a card), so neither covers the other. It takes the keyboard only while the pointer is over it. A full-screen window covers it. The bar keeps what it draws left of the panel by taking the panel's width off its own column when the compositor has not already narrowed the bar for it, and the desk counts its places from the left of the panel (`DeskState.panelTaken`), so the right rail stays visible and folds to strips when too little is left.

**Esc.** In the pill, Esc puts away the Widgets card, then a Noticed card, then the card opened for the model, then the "to: …" tag, then the panel, and only then stops a turn. In the panel it closes the panel.

## Interfaces other pieces depend on

| Name | Direction | What it carries |
|---|---|---|
| `conversation` | shell to `agentd` | `before`: the id of the oldest entry on screen, or `""` for the newest page |
| `conversation` | `agentd` to shell | `before`, `entries`, `more`, `fresh_now` |
| entry | inside `conversation` | `id`, `t`, `ask`, `app`, `blocks`, `note`, `failed`, `model`, `fresh`, `seconds`, `steps` (whether there is anything to show) |
| block | inside an entry | `kind` `p`, `h` (`level`), `li` (`depth`, `mark`), `quote`, `code` (`lang`, `text`), `table` (`rows` of cells of runs) or `rule`; a run is `t` with `b`, `i`, `c` and `u` |
| `conversation_steps` | both ways | the request has `id`; the reply has `id`, `steps` (`words`, `command`, `risk`, `why`, `after`, `output`, `outcome`), `read`, `irreversible`, `missing` |
| `conversation_copy` | shell to `agentd` | `id`, optionally `block` or `step`; from the person only |
| `conversation_copied` | `agentd` to shell | `id`, `block`, `step`, `ok` |
| `conversation_changed` | `agentd` to every client | `turn`, `id`; after the row is written |
| `reader` | `agentd` to the bars | `op` `open` or `close`, for the words `chat` and `close chat` |
| `prompt` with `about` | shell to `agentd` | the id of the answer the words reply to |
| `prompt` with `follows` | shell to `agentd` | a turn number, from **Reply** on a task card; the words go on in that task's conversation |
| `turn_end` with `closing`, `more`, `on_panel` | `agentd` to clients | the line's words, that there is more to read, and that the turn will be on the panel |
| `stop` with `turn` | shell to `agentd` | from a task card; stops that task and no other |
| words | the pill | `chat`, `the chat`, `open chat`, `show chat`, `conversation` and their forms; `close chat`, `hide chat`. An app, project or word of the person's own with that name keeps it, and a new app cannot take it |

## Where state lives

Nothing of the panel's own is kept on disk. Entries come from `~/.local/state/bombadil/turns.jsonl` (the last 8 MB of it) and each turn's log under `~/.local/state/bombadil/turns/`, which `agentd` already writes. A step's command and output are read only from a log inside that directory. What is open, which steps and output are unfolded and the "to: …" tag live in the bar and are gone when it restarts.

## Principles it keeps

- [The answer is the thing](../principles.md): for work, the window or card is the answer and the reply stays short. The panel is for words the person asked to read, and the trap is to let the agent write long answers for work it did.
- [Quiet at rest](../principles.md): it is not loaded when closed and never opens by itself. A contributor must not add a way for an answer to open it.
- [One machine, one conversation](../principles.md): no new-chat button, no list of chats, no bubbles.
- [The person is a passenger](../principles.md): "What it did" says each step in plain words with the exact command under it, and it never claims a memory the AI does not have.

## Extending it

- **Draw a new mark.** Add it to `blocks.parse` (or `runs`) with a test in `tests/test_blocks.py` that also feeds it hostile text, then draw it in `shell/AnswerBlocks.qml`, escaping what it shows. Never give the text to a markdown or HTML renderer.
- **Add something to an entry.** Set it in `conversation.entry`, clean it with `blocks.clean`, and draw it in `shell/ReaderEntry.qml` with `textFormat: Text.PlainText`.
- **Add a button that acts.** Send a message from `ConversationState` and gate anything that changes the machine or reaches another person with `AgentD._persons`, as Copy is.
- **Open it from somewhere else.** Call `pillState.read(steps)` for the turn on the line, or `ConversationState.show(screen, turn, steps)`.

## Tests

`tests/test_blocks.py` holds the reader of marks, including text written to be slow or to smuggle markup and paths with stars that must stay as written. `tests/test_conversation.py` holds the pages, the steps, the copy, the fresh marks, `!command` entries, what a Reply tells the AI and the `agentd` messages. `tests/test_reader_qml.py` drives the panel's QML offscreen (it needs PySide6): what it draws, what survives a new page, where the view stays and when Read and Details keep the drawer. `tests/test_desk_qml.py` holds the desk beside the panel, `tests/test_launcher.py` the word against an app of yours with that name. `tests/test_providers.py` holds the reply rule. Run them with:

```sh
python3 -m pytest tests/test_blocks.py tests/test_conversation.py tests/test_reader_qml.py tests/test_providers.py
```

On 2026-12-26 the panel was drawn by the real shell under a headless sway: it opened on `chat`, the terminal made room, and `close chat` put it away. `ReaderWindow.qml` needs a Wayland compositor and is not covered by the offscreen tests.

## Known gaps

- Not tried on Hyprland or a laptop: the exclusive zone beside apps in special workspaces, the slide, and how taking the keyboard on hover feels (`shell/ReaderWindow.qml`).
- A Codex answer appears only when it ends, because Codex sends no partial text (`src/bombadil/providers.py`).
- Older pages reach back only as far as the last 8 MB of `turns.jsonl` (`conversation.TAIL`).
- A step's output may hold a secret and has no Copy button for that reason (`shell/ReaderSteps.qml`); it can still be selected and copied by hand.
- The pill is a single line, so a pasted error loses its line breaks (`shell/shell.qml`).

## When it ships

The status above changes to Shipped when search and the question tag are on `main`, with the brief's status block and the row in [the roadmap](../roadmap.md).
