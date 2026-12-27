# What you can type: every word on one card

> **Status:** Shipped
> **Code:** `src/bombadil/commands.py`, `launcher.py`, `agentd.py`, `cards.py`, `remote.py`, `bin/bombadil`, `shell/shell.qml`, `PillState.qml`, `CardHost.qml`, `ListFace.qml`, `share/tips/tips.toml`
> **Design:** this page. It keeps [the first brief's](ux-brief.md#the-rules) rule of one pill and nothing extra to learn: the card is a word in the pill and a mark on the pill
> **Decided by:** the owner asked for an intuitive way to see every command and, from three designs, chose a card you ask for (2026-12-26). The rest are defaults
> **Verified:** 2026-12-26 against the change that adds this page: the words, the card, the `?`, the command and the tests named at the foot of [the card's architecture page](../architecture/commands.md#tests), and on a desktop in a headless compositor

You wonder what you can type. At the end of the pill there is a small `?`. You press it, and a card opens
above the pill with every word Bombadil answers by itself, in groups: what is going on, stop and undo,
from your phone, open and close, and on down to your own words and apps and what only a terminal does. Each line is
the word and one plain sentence on what it does. You press `remote status`: the word goes into the pill
and nothing else happens. You press Enter, and the line says whether remote control is on. Typing puts the
card away, and so does Esc. Typing `?`, `commands` or `what can I type` and pressing Enter opens the same
card. Its words can be said too, except the ones only a terminal takes: hold Super+Space, or
press the mic in the pill ([push to talk](push-to-talk.md)). A word with no way back, such as `restart`, waits for
your Enter.

## The rules

1. **Every word is there.** A word the launcher learns gets a line on the card in the same change. A word
   without one fails the tests. The words Bombadil made for you from what you keep asking are there too,
   under *Your words*.
2. **A line says what Enter really does on this computer.** An app or a folder of yours can take a word.
   The card then shows another spelling that still works, such as `open sleep` for your app called Sleep, or
   shows the line dim and says why it cannot be pressed. `why` is dim unless a task runs, because otherwise it
   would be a question for the AI. A word that only an installed Bombadil can do (`undo`, `update`,
   `recovery key`) is left off the USB stick, and `install` is only on it.
3. **A press puts the words in the pill and sends nothing.** Your own Enter runs them, so a press on
   `restart` cannot restart anything.
4. **It is there only when you ask.** It never opens by itself, and typing, Esc or the `?` again puts it
   away.
5. **No model is asked.** The list is made on this computer from the launcher's own words, so it is there
   when the AI rests or there is no network.
6. **The word it adds for looking says nothing private.** `remote status` says whether remote control is on and
   leaves the link out, because what the pill says is logged and told to the AI. `remote` itself still says the
   link when it turns remote control on, as it did before this card; see the
   [known issues](../known-issues.md).

## What you see

| Where | What it says |
|---|---|
| The pill | A `?` beside the clock while the field is empty and there is room |
| The pill's field | `?`, `commands`, `all commands`, `what can i type`, `what can i say` or `bombadil help`, then Enter |
| The line above the pill | `Here is what you can type.` when the card was asked for in words |
| The card | Titled **What you can type**, scrolling, with the foot `Press a line, then Enter. Or hold Super+Space and say it. Scroll for more.` |
| A line | The word on the left, what it does on the right. A line for what only a terminal does is set in the terminal's type and cannot be pressed |
| A terminal | `bombadil commands` prints the same list |

The groups, in order: *See what is going on*, *Stop and undo*, *From your phone*, *Open and close*,
*Desk cards*, *Your day and messages*, *The AI*, *This computer*, *Settings*, *Power and upkeep*,
*Coding*, *Your words*, *Your apps*, *Your projects*, *Help* and *In a terminal only*. Your words, apps and
projects are listed by the words that open each, up to 30 of each, with a line saying how many more there
are. Two coding sessions with one name, on two projects, each say their project (`reviewer on acme`).

Two words came with the card. `remote status` says whether remote control is on, and `remote stop` turns it
off. Both only had a terminal form before. A line that starts with `bombadil` and matches one of a short
list does what the word does: `bombadil remote`, `bombadil remote status`, `bombadil remote stop`,
`bombadil undo`, `redo`, `stop`, `history`, `signin`, `provider claude`, `provider codex`,
`model` (also with a model's name), `effort` with a level, `autopilot` (also `list`, `hold` and `release`),
`dev list` and `commands`.

## Decisions I picked a default for

**Which shape?** A card you ask for, above the pill, like the card of what is running. The owner chose it
(confirmed 2026-12-26). Not taken: a list under the pill that narrows as you type, and a searchable window
of its own.

**What does a press do?** It puts the words in the pill. Running at once would make a slip on `shut down`
final.

**Does `bombadil` work in the pill?** Only for the exact lines above, and `bombadil help`, which is one of the
words for this card. Any other line that starts with `bombadil` goes to the AI, because `bombadil restart` may
well mean Bombadil and not the computer. So does a question such as `bombadil undo?`, except `bombadil commands?`
and `bombadil remote status?`, which only answer.

**Is `help` this card?** No. `help` and `what can you do` stay the words of the Tips app, which teaches what
to ask. This card lists words, and one tip teaches the card.

**Which groups come first?** What is going on, then stop and undo, then your phone, because those are what a
person wants while the machine is working on its own.

**What does a `?` alone do?** It opens the card. A `?` anywhere else in a line means what it meant before.

## Cut, and why

- **A line for `! command`.** The `!` line runs whatever you write in a shell. It is not a word whose effect
  the card can say.
- **A search box on the card.** The pill is the only field. A list that narrows as you type was the second
  design and can follow.

## Gaps worth thinking about

- The card is long and has no filter: you scroll to the word.
- A word that needs a name (`connect …`, `note: …`, `claude …`, `end …`, `pause …`, `what does … need`) puts
  only its start in the pill, and you finish it.
- `bombadil signin claude` still goes to the AI: the pill has no word that signs in again to an AI you name.
