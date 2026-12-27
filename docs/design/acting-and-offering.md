# Bombadil does it: next steps as buttons, and long work carried through

> **Status:** Shipped
> **Code:** `src/bombadil/providers.py`, `offers.py`, `agentd.py`, `mcp_server.py`, `narrate.py`, `finder.py`, `bin/bombadil-promise-check`, `share/skills/bombadil-connect/SKILL.md`, `shell/PillState.qml`, `StatusLine.qml`, `LineButton.qml`
> **Design:** this page. It changes [D-219](../decisions/experience-and-interaction.md#d-219) for one case and [D-296](../decisions/agent-providers-and-sessions.md#d-296) for Claude
> **Decided by:** the owner asked that Bombadil do things itself or offer to, not hand over commands, and that a long task be carried through, with a workflow when asked (2026-12-26). The rest are defaults
> **Verified:** 2026-12-26 against the change that adds this page, by its unit, daemon and QML tests and by runs of Claude Code 2.1.358 against a scripted API. No run has shown how often a real model follows the new rules

You ask to set up something that fails halfway. The line does not end with a command for you to type. It
says what stopped it in a sentence or two, and under it stand buttons such as **Try the other server** and
**Show me the settings first**. You press one, and the work goes on in the same conversation. Later you ask
for something that takes an hour. The plan stays on the desk, the line says which part is being done,
including what the helpers are doing, and when it ends there is one closing line about all of it.

This changes how a turn ends and what a turn does on the way. It keeps one turn, one restore point, Stop,
and the rule that only your press reaches other people.

## The rules

1. **Bombadil does the work.** It runs commands itself and does not hand you one to run. It fixes what
   stands in the way, says only what it checked, and after two fixes that fail it says what stopped it.
2. **Your steps are shown, not described.** When a step can only be yours (your own password or sign-in, a
   code sent to you, a payment, a press on Send or Allow), it opens the window or page for it and says the
   one thing to do there. Logins and pairing codes of programs it sets up are its own.
3. **It builds, and then offers what is left.** A thing that can be done several ways is built the best way,
   and the reply says which. Up to three buttons stand under the line when it is stopped, or when it could
   do something you did not ask for. A finished job with nothing to follow gets none.
4. **A button says exactly what it sends.** Its words are your next ask, shown in full. Nothing is hidden
   behind it, it is not offered where its words read as a send or a payment or are a word of the pill, and the
   agent is told that a press covers neither.
5. **A press is your go-ahead, not your typing.** It starts the work. Nothing that asks for your own words
   (an address, a draft's text, the desk, a routine) accepts a button's, and no button offers to do one.
   One thing looks back: adding a mail account again counts the address you typed for the ask the button
   answers, so that a retry works.
6. **Long work ends in the same turn.** It is not handed back halfway. What it starts reports back before
   the turn ends, and Stop stops all of it.
7. **Helpers are seen.** What a helper does is narrated as the turn's own, its words are not passed off
   as Bombadil's, and it gets the same hard rules. Where it cannot be given them, it is not offered.

## What you see

| Moment | What it says or shows |
|---|---|
| Something did not work | up to four short sentences: what happened and what Bombadil can do now, whatever voice is set |
| Something is left to do | a row of one to three buttons under the answer |
| You press a button | "On it", then the work, as for a typed ask |
| A button whose answer has gone | "That button is old, so nothing was done." |
| Helpers at work | each step they take, as the turn's own |
| A workflow at work | the part it is on, for example `Setting up: checking the settings (1 of 3 done)`; Esc stops all of it |
| Nothing but waiting | the last step stays on the line, with its counter; it no longer says Claude is not answering |
| Waited four hours | "I waited as long as I can, so what was still running behind my answer was stopped and did not finish." |

The buttons go with the answer they belong to: at the next ask, at Esc, or when the line fades for a waiting
notice. A task that ended while others ran brings its buttons back with its words when you press its chip, unless the
line under them has buttons of its own or they were already pressed. A button too long for the line wraps onto
more lines: what it sends is all on it. The answer stays on the reading panel.

## How it works

```mermaid
sequenceDiagram
    participant M as model (one CLI turn)
    participant T as bombadil-os tools
    participant A as agentd
    participant B as the bar
    participant P as you
    M->>T: offer_actions(["Try the other server"])
    T->>A: offer-tool, with the turn's number
    A-->>T: accepted, or why not
    M-->>A: the call as the turn's own agent made it (the CLI's stream)
    M-->>A: the closing words
    A->>B: turn_end with asks
    P->>B: press
    B->>A: offer, turn, id
    A->>A: queue the button's words, about that answer
    A->>M: a new turn, with its own restore point
```

**What a button may say** (`offers.py`). One line of 70 characters at most, with nothing in it that draws as
nothing or reorders its letters (`plaintext.strip`, after Unicode NFKC). No `!`, no web or e-mail address
(a typed address is what the browser and the mail draft trust), and no word the pill answers itself (`restart`,
`undo`, `use opus`, `connect slack`), so that a press and typing the same words never do different things. No
send or payment: `send`, `pay`, `buy`, `publish`, `push`, `merge` and their like are refused wherever they
stand, and words that also name things (`order`, `post`, `reply`, `email`, `share`, `sign` but not `sign in`)
where they are the verb, so `Set up mail` is a button and `Email it to Sam` is not. Nothing that only typed
words can do either: a routine (`every night`), the desk, another model. A refusal is said to the model, which
words the button again. This is a check of words and not the gate on sending: what reaches other people still
needs the person's own press on the real button, and the turn a button starts is told that its words were the
agent's own.

**Which turns get buttons.** Only one you started: typed, `bombadil ask`, a retry of yours, or a button. Not an
app's, a coding session's, a background job's or the loop's ask, a routine's run, a `!` command or an update,
whose line has its own buttons. agentd shows what the turn's **own** agent passed to `offer_actions`, read
from the CLI's stream: a helper reaches the same tool and its call puts up nothing.

**What a press does.** agentd keeps the words (a client names a button and never writes them), and queues
them like a typed ask, straight to the model and never through the pill's words. The turn has no typed words,
like the loop's: `turn_prompt` is empty, so the desk, the memory's own check, mail and browser addresses and a
promise's words see nothing you did not type, and the words are not added to what you have said. The one
exception is `mail_add` and `mail_fix`: agentd keeps what you typed for the ask beside the buttons offered
under its answer, and a pressed turn may add an address that was in it, or name who handles the mail if you
did. An address that only a button or the model wrote is refused ([mail](../architecture/mail.md)). The turn is
told which answer it is about, and that you pressed a button it wrote: a go-ahead for that step, never for
sending, posting, pushing or paying. `turns.jsonl` records it with origin `offer`, which the finder does not show
as one of your past asks.

**Long work.** Claude Code's own helpers (`Agent`) and workflows are used. Changes to the machine are made by
the agent or its helpers, whose steps are narrated; a workflow is for finding out and checking, and a turn
that ran one is marked as possibly changed (Undo is offered) and as having read from outside. agentd reads the
CLI's `task_progress` and `background_tasks_changed` lines, shows where a workflow is (never over a step that
is running), and keeps the silence check quiet while something works in the background. The turn waits
`BG_WAIT_CEILING` (four hours) for it, because Claude Code would stop it ten minutes after the reply and report
success. When the CLI gives up all the same, only a line on its stderr says so, and the closing line says it.
Helpers get Bombadil's hard rules through `--append-subagent-system-prompt`; a Claude Code without that flag is
given no helpers and no workflow. A helper starts no helpers of its own
(`CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1`): the steps of a second level are not in the CLI's stream, so what it
read from outside would not be known. Every turn also passes `--system-prompt-snapshot off`,
without which a resumed conversation keeps the rules it began with and a new Bombadil would not be heard until
the conversation was compacted.

## Decisions I picked a default for

- **Buttons, or just a question?** Buttons: a press needs no typing. Not taken: a question in the reply only.
- **Is a button's ask separate from its words?** No. Not taken: a short label with a longer hidden
  instruction, which a page the agent had read could have written.
- **Is a press the same as typing?** No. Not taken: counting it as your words, which would let the model
  write the words that the desk, the memory, the mail draft and the browser take as yours. Also not taken:
  refusing the address you typed one ask earlier when a button tries the mail account again.
- **Where are the buttons?** Under the answer, in a row of their own that wraps. Not taken: a card (it covers
  more screen) or the reading panel (it is for reading).
- **Which helpers?** Claude's own. A workflow only when you ask for one: it is Claude Code's own rule, it
  costs several times as much, and its agents' steps are shown as progress and not one by one.
- **Under Codex?** Buttons work the same. Helpers stay off ([D-1890](../decisions/agent-providers-and-sessions.md#d-1890)):
  their work is not in Codex's stream. Long work is one agent with a plan.
- **How long may background work go on?** Four hours after the reply, and Stop at any time. A routine's turn
  keeps its hour.

## Cut, and why

- **Buttons on a finished job** ("Open it", "Undo it"): the line has Undo and Details, and a button under
  every answer is a thing to read every time.
- **A yes/no dialog before acting**: acting is the point; Undo is the way back.
- **Offers made with no ask**: the Noticed chip stays the place for those
  ([D-211](../decisions/experience-and-interaction.md#d-211)).
- **Buttons that outlive their answer**: once you have asked something else you have moved on, and the words
  are on the reading panel.

## What is not solved

- A sign-in link that a command prints (`tailscale up`) cannot be opened by the browser tools: they open only
  addresses you typed or a page linked ([browser hands](../architecture/browser-hands.md)). The reply says
  so and you open it. Opening such a link for you needs a source that is not the model's words.
- A certificate warning in the browser panel is the browser's own page, which the hands do not press.

## Extends or changes the earlier briefs

- [D-219](../decisions/experience-and-interaction.md#d-219) ("no offer on the line") was about ideas the
  machine has on its own. These buttons are the next step of the ask you just made, like the buttons an
  update's line already has. D-219 stands for everything you did not ask about.
- [D-296](../decisions/agent-providers-and-sessions.md#d-296) refused helpers the model starts, for one
  restore point and one machine. Claude's helpers are now used inside one turn, which keeps one restore
  point and one Stop. Codex's stay off.

## What would make it a chat window instead

- Buttons under every answer, or buttons that ask "anything else?".
- A reply that explains how you could do it.
- A turn that stops to ask whether to go on.
- Helpers that talk to you in their own voices.
