# Model and effort: you pick what answers, and how hard it thinks

> **Status:** Shipped
> **Code:** `src/bombadil/config.py`, `models.py`, `agentd.py`, `providers.py`, `launcher.py`, `rest.py`, `narrate.py`, `bin/bombadil`, `shell/ModelChip.qml`, `AiCard.qml`, `PillState.qml`, `shell.qml`
> **Design:** this page. It changes part of [D-398](../decisions/agent-providers-and-sessions.md#d-398), from [Riding with Bombadil](passenger-brief.md#decisions-i-picked-a-default-for), and builds part of [D-470](../decisions/agent-providers-and-sessions.md#d-470), from [The poor man switch](poor-man-switch-brief.md#decisions-i-picked-a-default-for)
> **Decided by:** the owner asked for a way to change the model and set the effort (2026-12-25). The rest are defaults
> **Verified:** 2026-12-25 against the change that adds this page: the words, the card, the chip, the command, the config file and the tests named at the foot of [agentd, Models](../architecture/agentd.md#models)

The pill shows `Sonnet` beside its clock. You have a job that needs more thought. You click the word and a
card opens above the pill with two rows of choices, **Model** (Fable, Opus, Sonnet, Haiku) and
**Effort** (Default, Low, Medium, High, X-high, Max), with one plain line under them saying what the one
you point at costs you. You press Opus and High. The chip now reads `Opus · high`, and the next thing you
ask is answered that way. Tomorrow, after a restart, it still is. When you type `use sonnet` it goes
back, and you never opened a settings screen.

## The rules

1. **The choice is yours and you can see it.** The pill names the model at rest, and the effort when you
   chose one. What each choice costs is said in plain words where you choose it.
2. **A word is enough.** Everything the card does can be typed, with no model turn and without the pointer:
   `use opus`, `effort high`, `model`.
3. **It holds from the next message.** A turn that is running keeps what it started with, and the card says
   so.
4. **It is kept.** The choice is in the config file in your home folder, so it outlives a restart and a
   reboot, and you can read it and edit it. If the file is written in a way Bombadil cannot edit safely,
   the line says the choice holds only until the computer restarts.
5. **Nothing asks you to confirm.** No dialog, no second step. The machine says more only when a model
   cannot answer as chosen: at a limit of one model, where it says which word goes on past it, and when
   your account does not have the chosen model.
6. **Only you change it, or a turn you asked for.** Ask in your own words ("use the strongest model",
   "think less") and the agent changes it for you. A routine, an app's or a coding session's ask, and
   anything an earlier turn left running cannot, by the words or by the command.

## What you see

| Where | What it says |
|---|---|
| Beside the clock | the model's name, and the effort when one is chosen, for example `Opus · high`. On a narrow pill only the name. Click it for the card. It is hidden while the pill is a capsule and while the launcher shows what Enter will do |
| The AI card, under the AI's row | **Model** and **Effort**, each a row of choices with the chosen one lit; one hint line for the choice under the pointer; and one note: that the running task keeps what it started with, or which model the last answer came from, or that the words work too |
| The line, after a word | `Using Opus from the next message. Say "use sonnet" to go back.`, or `High effort from the next message. Say "effort default" to go back.` |
| The line, after `model` or `which model` | what is chosen (`Claude uses Sonnet 5.6, with default effort.`), and the card opens |
| The resting line, at a limit of one model | `Claude is at its Opus limit until 16:00. Say "use sonnet" to go on now.` Choosing that model by a word says the same line |
| The line, when your account does not have the newest model of the one chosen | Claude Code's own words, for example `Switched to Fable 5.1 because Fable 5.2 is not available`, and the chip says the version that answered |

The words are `use fable`, `use opus`, `use sonnet`, `use haiku` (also `switch to ...` and
`use claude ...`), `effort default`, `effort low`, `effort medium`, `effort high`, `effort xhigh`,
`effort max` (also `... effort` and `set effort to ...`), and `model` or `effort` alone for the card. The
full table is in [keys and timings](../ux/keys-and-timings.md#the-launcher-words). `think harder` is not
one of them: it is kept for redoing one answer ([D-398](../decisions/agent-providers-and-sessions.md#d-398)).

In a terminal, `bombadil model` and `bombadil effort` say what is chosen, and `bombadil model opus` or
`bombadil effort high` choose it. The agent uses the same command when you ask it in your own words.

## The names, and what Default means

The models are named with Claude Code's own aliases (`fable`, `opus`, `sonnet`, `haiku`), so each is the
newest of its kind that the installed CLI knows, and no release of Bombadil is needed when a newer one
appears. The chip and the line say the version once an answer has named it (`Sonnet 5.6`). Sonnet is the
default, as before.

Effort has five levels and **Default**. Default passes no `--effort` flag, so the model uses its own. It
is also the place where a rule that picks effort for each ask would go ([D-398](../decisions/agent-providers-and-sessions.md#d-398)): a level you choose
would override such a rule. No such rule exists.

Checked on 2026-12-25 with Claude Code 2.1.358: `--model` takes the four aliases, `--effort` takes `low`, `medium`, `high`, `xhigh` and `max`, and one turn run with `--model haiku --effort low` answered. Claude Code's documentation, read the same day, says the environment variable `CLAUDE_CODE_EFFORT_LEVEL` beats `--effort`, so a chosen effort overrides it.

A change of model in the middle of a conversation is not free: a prompt cache belongs to one model, so the
next turn reads the conversation again, which takes longer and uses more of the limit once. The choice is
still yours, and the conversation itself is kept.

## Where it is kept

```toml
# ~/.config/bombadil/config.toml
[models]
claude = "opus"

[effort]
claude = "high"
```

A choice changes only its own lines, so what you wrote by hand stays. When there is no config file yet,
because no AI is chosen, the choice is held in the runtime directory and written when you choose an AI.
The machine-wide `/etc/bombadil/config.toml` still sets a default under yours.

## Decisions I picked a default for

- **Where is the choice kept?** In the config file, so it holds after a reboot. Not taken: only the runtime
  state file, which a reboot clears, or a new file of its own, a second place to look.
- **Which names?** The CLI's aliases. Not taken: pinned ids, which were a generation out of date within
  months, or a list fetched from the API, which needs a key and a network to draw a card.
- **Where does it show?** A word beside the clock that opens the AI card. Not taken: a settings app, a second
  card, or a menu on the stone.
- **Do routines use it?** Yes. A routine runs on the model you chose, like anything you ask for.
- **Can the agent change it?** From inside a turn you typed, pressed or retried, so "use a cheaper model for
  this" works. Not from a routine, an app, a coding session, a page or something an earlier turn left running: it would let something you did not
  ask for spend more. This is a check and not a wall: the agent runs with your rights and can write the
  config file itself ([security model](../security-model.md#checks-that-are-conventions)).
- **Codex.** A Codex machine shows its name on the chip and has nothing to choose. Claude comes first.

## Not built

- Effort picked for each ask from a table of rules, and a button that redoes an answer at full effort
  ([D-398](../decisions/agent-providers-and-sessions.md#d-398)).
- A move off a model at its weekly limit by itself ([D-470](../decisions/agent-providers-and-sessions.md#d-470)). The line says which word does it.
- A choice of model and effort for Codex.
