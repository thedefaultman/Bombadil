# Push to talk: say it instead of typing it

> **Status:** Shipped
> **Code:** `src/bombadil/talk.py`, `shell/TalkState.qml`, `shell/MicButton.qml`, `shell/PillKeys.qml`, `shell/shell.qml`, `shell/StatusLine.qml`, `src/bombadil/config.py`, `share/hypr/bombadil.lua`
> **Design:** this page. It builds [D-908 and D-909](../decisions/voice-and-words.md#d-908), from [How Bombadil should feel](ux-brief.md#decisions-i-picked-a-default-for), and its own defaults are [D-1970 to D-1978](../decisions/voice-and-words.md#d-1970)
> **Decided by:** the owner asked for a way to give voice commands (2026-12-26). The rest are defaults
> **Verified:** 2026-12-26 against the pull request that adds this page: the code above, the tests named at the foot of [talk](../architecture/talk.md#tests), and one run of the real speech engine on a recording. Not tried on a computer's own microphone, on Hyprland or in a virtual machine

You hold Super+Space and say "install ffmpeg". The stone's line says it is listening, and your words come up in
grey in the pill as you say them. You let go. A moment later the same words are in the pill in white, and they are
sent, as if you had typed them and pressed Enter. The microphone was on only while you held the key, and nothing
left the computer to turn your voice into words.

## The rules

1. **The microphone is on only while you talk, and you can see it.** A press turns it on, letting go (or a pause,
   after a tap) turns it off, and the mic in the pill is white while it is on. There is no wake word and nothing
   listens otherwise, on a machine where the agent has sudo.
2. **It is heard on this computer.** No sound and no recording leaves it, and nothing is kept. Only the words
   go on, to the same places typed words go.
3. **Said is typed.** The words take the pill's own path: the same launcher words, the same guards, the same
   "sending is yours". Bombadil gives the agent no way to say something. (A rule about what Bombadil does, not a
   wall: with full access, anything on the machine can record and press keys.)
4. **A word you cannot take back is never heard alone.** Restart, shut down, a new recovery key, an update, closing
   terminals or a window, ending a session, turning remote control off and forgetting or stopping something that runs
   on its own wait in the pill for your Enter.
5. **Esc throws it away,** at any moment before it is sent, also after you let go.

## What you see

- **The mic in the pill.** It is there once the daemon can hear. Press it, or hold Super+Space, from any window.
- **Hold to talk.** Keep it down, say it, let go. The line says `Listening. Let go to send, Esc throws it away.`
- **Tap to talk.** A press shorter than 0.4 seconds keeps listening with nobody holding anything, and ends after a
  2-second pause, at a second press, or after a minute. With nothing said for 8 seconds it gives up.
- **Grey words.** While you speak, the pill shows what has been heard so far in grey. They are looks at a growing
  recording, so the last word can change; the whole recording is read once more after you let go.
- **What you had typed stays.** Spoken words are added after it, and the whole line waits for your Enter.
- **While something is running.** The line about your take is drawn over the line's own words, and what you say is
  about the task that was there when you began. A step that cannot be undone is never covered: its command stays,
  and "Listening", or what came of your take, goes under it.
- **What can I say?** The words on the [card of what can be typed](what-you-can-type.md) can be said too, except
  the ones only a terminal takes. Open it with `?`, or say `commands`, and it stays up while you talk, so you can
  read a word off it as you say it.
- **What speech gets wrong.** Where a word of the pill's is written otherwise, it is put right when the line as
  written would not be one: `note call mum` becomes a `note:` line (nobody says the colon), `use codecs` becomes
  `use codex`, and `close terminal two` becomes `close terminal 2`. A sentence for the AI keeps its own words.
- **Under a full-screen window** the words show on the line beside the dot, `Super+Esc` throws them away, and what
  would need your Enter is not kept: the line says to say it again.
- **The first time.** The speech model is about 83 MB and comes from the internet on the first press. The pill
  works as usual while it does, the percentage is on the line when nothing else is, and Esc with nothing else to put
  away stops it. The line says `Ready. Hold Super+Space or press the mic, and talk.` when it is there. After that no
  network is needed.
- **When it cannot.** A muted microphone, no microphone, or a computer without the speech engine each get one
  line that says what to do.

## Decisions I picked a default for

**Does letting go send, or wait for Enter?** Default: it sends. It is how a walkie-talkie and talking to someone
work; the grey words and Esc are the check, and the words with no way back wait anyway. A take that runs to the full
minute waits too, since nobody said when to stop. `[talk] send = false` in the config file makes every take wait
for Enter.

**And when something is already in the pill?** Default: the spoken words join it and the line waits for Enter. You
look over a line you half typed before it goes, and words that were held back cannot ride along unseen with the next
thing you say. Cut: sending the whole line.

**What does a tap do?** Default: it keeps listening until a pause, so that the mic in the pill is usable with a
pointer. Cut: a tap that does nothing, or one that only shows how to hold.

**Which engine?** Default: whisper.cpp, run once per look on the growing recording. It is in Arch, needs no
server and no network, and reads a few seconds of speech in a second or two on a recent laptop. Cut: a service
that stays running with the model in memory (its own server offers a network port with no key, on a machine where
the agent has sudo), and a cloud speech service.

**Which model?** Default: `base.en` (quantised, 82 MB), and `tiny.en` on a processor without AVX2. Both are
English only. `[talk] model = "/path/to/a/model.bin"` uses another one, in whatever language it knows. The voice
activity detector (Silero, 1 MB) comes with them, because without it silence is heard as "you".

**Where is the model kept?** Default: `~/.cache/bombadil/speech`, a folder of its own that restore points leave
alone, so a model is fetched once and never goes back in time with the rest.

**Does it need a button?** Default: yes. A visible button is found without instructions, and Super+Space is for
the person who has used it once.

## Not built

- Languages other than English. The models here are English only.
- Talking while the screen is locked, and dictating into other apps' windows.
- Speaking back. Bombadil answers on the screen.
- A push-to-talk key other than Super+Space. It is one line in `share/hypr/bombadil.lua`.

## Extends or changes the earlier briefs

It builds D-908 and D-909 of [How Bombadil should feel](ux-brief.md) as written, with these additions: a tap
latches, words with no way back and words said onto typed ones wait for Enter, and no speech daemon is added, because agentd runs the recorder
and whisper.cpp itself only while a take is on. It costs nothing at rest ([IDLE-COST](../IDLE-COST.md)).

## Gaps worth thinking about

- The grey words lag the voice by about a second, more on a slower computer.
- A noisy room is read as speech longer, so a tapped take may not end at a pause until it goes quiet.
- The virtual machine gets a microphone only when asked (`MIC=1`, [running it in QEMU](../architecture/iso-and-install.md#running-it-in-qemu)).
