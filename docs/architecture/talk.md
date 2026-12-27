# Talk

> **Status:** Shipped
> **Code:** `src/bombadil/talk.py`, `shell/TalkState.qml`, `shell/MicButton.qml`, `shell/PillKeys.qml` (`talkKey`), `shell/shell.qml`, `shell/StatusLine.qml` (`talkLine`), `shell/PillState.qml` (`say`), `src/bombadil/config.py` (`[talk]`), `share/hypr/bombadil.lua` (Super+Space), `share/qml/Bombadil/icons/mic.svg`
> **Design:** [Push to talk](../design/push-to-talk.md)
> **Verified:** 2026-12-26 against the pull request that adds this page, by reading the code and running `tests/test_talk.py`, `tests/test_talk_qml.py`, `tests/test_pill_keys_qml.py` and `tests/test_iso_profile.py`, one run of agentd with the real `whisper-cli` on a recorded sentence, and one run of the real bar under a headless compositor (sway) with a stand-in microphone and engine. Not tried with a computer's own microphone, on Hyprland or in a virtual machine

The person holds Super+Space or presses the mic in the pill, talks, and lets go. `agentd` records from the default
microphone, shows the words in the pill as whisper.cpp reads them, and hands the whole sentence back to that bar,
which sends it as if it had been typed. Nothing leaves the computer and no recording is kept. Nothing runs when
nobody is talking.

This is what the person says. What Bombadil says about itself is [voice](voice.md), a different piece.

## How it works

```mermaid
sequenceDiagram
    participant P as Person
    participant B as Bar (TalkState)
    participant A as agentd (talk.py)
    participant W as pw-record, whisper-cli
    P->>B: holds Super+Space
    B->>A: talk start n=3
    A->>W: pw-record from the default mic
    A-->>B: listening, level, words so far
    A->>W: whisper-cli on the sound so far
    P->>B: lets go
    B->>A: talk finish
    A->>W: whisper-cli on the whole take
    A-->>B: heard "install ffmpeg" send=true
    B->>A: prompt "install ffmpeg"
```

1. **The press.** Hyprland binds `SUPER + space` to the global shortcut `bombadil:talk` (`share/hypr/bombadil.lua`),
   which `PillKeys.qml` answers with both the press and the release. `MicButton.qml` does the same for the pointer.
   `TalkState.qml` numbers each take (`n`), so an answer that arrives late says which take it is of.
2. **Who may.** `talk.py` takes messages only from a connection that said it is a bar, and `start` only from the
   person: `agentd` refuses a process inside a turn (`_persons`) and tells that bar why it cannot listen, and the
   bar's `desk inject` takes no `talk` message. So Bombadil gives the agent no way to say something. That is a rule about what Bombadil does, not a wall
   round the microphone ([security model](../security-model.md#what-the-agent-can-do), "Hear the room"): a turn with the person's rights
   can record, and can fire the global shortcut. A shortcut fired with no release is a take nobody ends, so it
   runs to the minute and waits for Enter.
3. **The engine and the model.** No `whisper-cli` means one line that says to run `update`. The first press with no
   model starts its download and ends there. The download is no take: the pill works as usual meanwhile, the
   percentage is on the line when the line has nothing else to say, Esc with nothing else to put away stops it, and
   so does the bar going away. Stop and Super+Esc leave it. Size and SHA-256 are checked and the `.part` is removed
   on failure. With a `[talk] model` of the person's own nothing is waited for: a missing voice activity detector is
   fetched after the first take, and offline the take is read without it: dropped when nothing sounded like speech,
   and otherwise waiting for Enter, since a click can then come out as a word. `wpctl` is asked before recording whether the source is muted or missing.
4. **Recording.** `pw-record --raw --rate 16000 --channels 1 --format s16 -` streams into memory. `setpriv
   --pdeathsig KILL` keeps the recorder from outliving `agentd`. Each tenth of a second gives a level for the mic's
   ring and says whether it was speech (`Voiced`: well over the quietest heard lately).
5. **Grey words.** One whisper pass at a time, on the recording so far, with a shorter audio context so it
   returns sooner. A newer pass starts only after the last one returned, after half a second more sound.
6. **The end.** Letting go, a second press, or for a tapped take a 2-second pause (8 seconds of nothing drops it),
   or 60 seconds. `pw-record` gets `SIGINT` so it writes out what it holds, and the whole take is read once more
   with the Silero voice activity detector, which is what keeps silence from being heard as "you".
7. **Said.** The words are cleaned (no sound tags, no newlines, no leading `!`, at most 4000 characters) and matched
   as typed words are (`agentd._match`). When they are no launcher word as written, what speech commonly writes for
   one is put right (`talk.meant`: `note …` to `note: …`, `codecs` to `codex`, `Male.` to `mail`, a terminal's number
   in words), and that line is taken only if it is one. `TalkState.place` puts them in the field: into an empty one they are sent
   through the bar's own `prompt`; said onto something already there they are added to it and wait for Enter, so
   that the whole line is looked over and a word that waits never rides along with the next thing said. A bar's
   takes are answered in the order they were spoken, a take let go goes on to be written down while the next is
   heard, and its words go back to the pill they were said to.

### The line during a take

The take's words for the line are drawn over whatever it says, which goes on underneath (`StatusLine.talkTop`).
Three rules keep that from hiding what matters:

- **A step that cannot be undone is never covered.** While one is on the line, its command and red edge stay, and
  what is said of the take goes under them (`StatusLine.beside`). Passing words go there too, whether they come
  from a take or not: the answer to "why", or what a take came to.
- **Covered is not read.** The line's clocks stand still while a take covers it (`PillState.holdLine`), and a kept
  chip does not leave, so an answer or a warning that arrived meanwhile is still there afterwards. What the shell
  says when a take ends goes over a finished task's words, not in place of them (`PillState.say`).
- **A take is about the task that was on the line when it began.** As a take starts the shell asks
  `PillState.aim`, which then names an only task too, since another may have taken the line by the time the words
  are sent (`sendAbout`). Words that wait for Enter are aimed when Enter is pressed, like typed ones.

### Words that wait for Enter

`talk.needs_enter`, by the launcher's action: `restart`, `shut down`, `new recovery key`, `update`, closing
terminals or a window, ending a coding session, `close the terminal`, `remote stop` (it ends the session that is
steered from the phone), and `forget` or `stop` with the name of something that runs on its own. The line says `Press Enter to restart.` A take that ran to the 60 seconds waits
too, and with `[talk] send = false` everything does. If the person has taken the keyboard elsewhere meanwhile, it
stays there and the line says to click the pill first. Under a full-screen window there is no field, so what would
wait is not kept, and the line says to say it again.

### Not into a password box

The [quick settings card](quick-settings.md) asks for a Wi-Fi password in a box of its own, and said words go to
the pill and from there to the agent, so the two never share the keys. No take starts while the box is up, a
box that would open during a take waits for it to end, and words that arrive while the box has the keys are
dropped with a line that says to say them again.

### Stopping

Esc in the pill throws a take away at any point before its words are sent, including after the key was let go
(`TalkState.cancel`, which also ignores late answers of that take). The pill then gives the keyboard back, unless
words are in it or a card that the next Esc puts away is up (`shell.qml`): the Widgets or Noticed card, the reading
panel, [the card of what can be typed](commands.md), and, when no turn is running, the AI card or any card above the
pill. While a take is on, Tab stays in the field, so that Esc reaches the take. Super+Esc (`bombadil stop`) throws away any
take; while Super+Space is still held, or while a bar with no field listens (`bare` on its `start`), it does only
that, and does not stop the machine's turn. A bar that disconnects takes its takes with it.

## Interfaces other pieces depend on

| Name | What it is |
|---|---|
| `{"type": "talk", "op": "start" / "latch" / "finish" / "cancel", "n": 3}` | what a bar sends; `n` is the take, on `start` only, as is `"bare": true` from a bar with no field |
| `{"type": "talk", "state": "ready"}` | sent after a bar's hello; the mic shows only then, so an older agentd after an update shows none |
| `{"type": "talk", "state": "getting" / "listening" / "writing" / "heard" / "off", "n": 3, ...}` | what only the asking bar is told: `line`, `text`, `level`, `latched`, `send` |
| `bombadil:talk` | the Hyprland global shortcut, pressed and released |
| `[talk] send` (default `true`), `[talk] model` (a path, default none) | `config.toml` |
| `BOMBADIL_RECORDER`, `BOMBADIL_WHISPER`, `BOMBADIL_WPCTL`, `BOMBADIL_SPEECH_DIR`, `BOMBADIL_SPEECH_URL` | for tests: the recorder command, the engine, `wpctl`, the model folder, where models come from |

## Where state lives

| What | Where |
|---|---|
| The speech models | `~/.cache/bombadil/speech/` (`XDG_CACHE_HOME` when set), a folder restore points leave out |
| The settings | `config.toml`, table `[talk]` |
| A take | memory only, in `agentd`; the recording is never written to disk |

The models are pinned by the commit of their repository on Hugging Face, with size and SHA-256
(`talk.BASE`, `TINY`, `SILENCE`): `ggml-base.en-q8_0.bin` (82 MB), `ggml-tiny.en-q5_1.bin` (32 MB, without AVX2)
and `ggml-silero-v6.2.0.bin` (1 MB).

## Principles it keeps

- [Something true within 200 ms](../principles.md): the bar shows `Listening` the moment the key goes down, before
  `agentd` answers. The trap: waiting for the recorder.
- [The person is a passenger](../principles.md): the words are shown before and as they are sent.
- [No prompts](../principles.md): no confirmation except Enter for the words with no way back.
- [Nothing runs on its own](../principles.md): the microphone opens only for a press, and the recorder dies with
  `agentd`. The trap: a long-lived speech service or a wake word.
- [The person's press reaches people](../principles.md#the-persons-press-reaches-people): said words are only typed
  words, so `send it` is still not a send.

## Cost

Nothing at rest: no process, timer or animation. While a take is on, one `pw-record` and one `whisper-cli` at a time
(two for a moment, when a new take starts while the last is being written down), each with at most four threads and
`OMP_WAIT_POLICY=PASSIVE`. Without that setting the threads spin, and on a busy
computer a pass took 28 seconds instead of 1.7 (measured once, in a container).

## Extending it

1. Another key: change the `hl.bind` line in `share/hypr/bombadil.lua` and run `scripts/hypr-old-versions.py`.
2. Another word that must wait: add its action kind to `talk.NEEDS_ENTER` with what Enter will do (or to
   `talk.needs_enter`, when it depends on the verb).
3. Another language: point `[talk] model` at a multilingual model. `whisper-cli` is then given `-l auto`, so it
   works the language out for each take.

## Tests

`tests/test_talk.py` runs `agentd` on a socket with a fake microphone and a fake `whisper-cli`: holding, tapping,
pauses, the length limit, Esc, Stop, disconnects, takes that overlap, muted and missing microphones, the download,
its checksum and who can stop it, a model of one's own, the words that wait and who may talk.
`tests/test_talk_qml.py` drives `TalkState`, the mic and the line offscreen, with where said words go.
`tests/test_iso_profile.py` checks the bind and `tests/test_pill_keys_qml.py` the shortcut names.

## Known gaps

- Not run against a real microphone or Hyprland key events. `bombadil-smoke` only checks that the shortcut is
  registered (`pill_shortcuts`).
- The pinned models are English only. With a model of one's own, a very short take can be taken for the wrong
  language.
- The words so far lag the voice by about a second, more on a slow computer.
