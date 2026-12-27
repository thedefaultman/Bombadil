"""Talking instead of typing: push to talk, with the words recognised on this computer.

The person holds Super+Space, or presses the mic in the pill. agentd records from the default microphone with
pw-record, shows the words in grey in the pill as they come (whisper.cpp, run again on the growing recording),
and when they let go, reads the whole recording once more and hands the words to that bar, which puts them in
the field and sends them as if they had been typed. Nothing leaves the computer, no recording is kept, and the
microphone is open only while talking.

  bar -> agentd   {"type": "talk", "op": "start", "n": 3}   the person pressed (the bar numbers its takes);
                                                            refused from inside a turn. "bare": true from a
                                                            bar with no field to show the words in
                  {"type": "talk", "op": "latch"}    the press was a tap: go on, and end at a pause
                  {"type": "talk", "op": "finish"}   they let go, or pressed again
                  {"type": "talk", "op": "cancel"}   Esc: throw it away
  agentd -> bar   {"type": "talk", "state": "ready"}   after its hello: this agentd can hear
                  {"type": "talk", "state": "getting", "n": 3, "line": "..."}   the speech model, the first time
                  {"type": "talk", "state": "listening", "n": 3, "text": "...", "level": 0.4, "latched": false}
                  {"type": "talk", "state": "writing", "n": 3, "text": "..."}
                  {"type": "talk", "state": "heard", "n": 3, "text": "...", "send": true, "line": ""}
                  {"type": "talk", "state": "off", "n": 3, "line": "..."}       nothing came of it, and why

Only the bar that asked is told, never every client: what somebody said is theirs. The words reach the agent
only through that bar's own prompt, like typed words, so nothing that is not the person can make agentd take
something for said. docs/architecture/talk.md.
"""

import asyncio
import hashlib
import math
import os
import re
import shlex
import shutil
import signal
import struct
import sys
import tempfile
from array import array
from dataclasses import dataclass, field
from pathlib import Path

from . import config, launcher, paths

TYPES = frozenset({"talk"})

RATE = 16000                       # what whisper.cpp hears: 16 kHz, one channel, 16 bit
BYTES_PER_SECOND = RATE * 2
FRAME = BYTES_PER_SECOND // 10     # a tenth of a second is looked at at a time

MAX_SECONDS = 60.0        # the longest one take: what was said by then is sent
PAUSE_SECONDS = 2.0       # a tapped take ends after this long without speech
NOTHING_SECONDS = 8.0     # ... and is dropped when nothing was said at all
MIN_SECONDS = 0.4         # less than this is a slip of the hand
PARTIAL_FIRST = 1.0       # seconds of sound before the first grey words
PARTIAL_EVERY = 0.5       # and this much new sound before the next look
FIRST_BYTES = 4.0         # a recorder that gives nothing by now has no microphone (pw-record waits for ever)
STALLED = 5.0             # ... and one that stops giving has lost it
PASS_TIMEOUT = 45.0       # whisper on a minute of sound, on a slow computer, with margin
QUIET_RMS = 250.0         # nothing under this is speech (of 32767): the hiss of a laptop's mic
ROOM_CAP = 600.0          # how loud a room is taken to be at most, so that speech never hides under it
MAX_TEXT = 4000

NOT_INSTALLED = 'Speech recognition is not installed yet. Say "update" to get it.'
MUTED = "The microphone is off. Turn it on with its key, or type “sound”."
NO_MIC = "There is no microphone."
MIC_STOPPED = "The microphone stopped."
NOT_HEARD = "I didn't hear anything."
NOT_WRITTEN = "The words could not be written down."
NO_DOWNLOAD = "Could not get the speech model. It needs the internet once."
READY_LINE = "Ready. Hold Super+Space or press the mic, and talk."
ENTER_LINE = "Press Enter to {}."
REFUSED = "A task started this bar, so it cannot listen. Super+Ctrl+Escape restarts it."
GETTING_LINE = "Getting the speech model, {} MB, only this once"

# Words with no way back. Heard, they wait in the field: a word the machine got wrong must not restart the
# computer, make a new recovery key, start an update, close a window, end a session or (needs_enter) throw
# away something that runs on its own.
NEEDS_ENTER = {"restart": "restart", "shutdown": "shut down", "newkey": "make a new recovery key",
               "update": "update", "terminals": "close the terminals", "window": "close the window",
               "end": "end that session", "remotestop": "turn remote control off"}

# -- the speech models --

_HF = "https://huggingface.co"
_WHISPER = f"{_HF}/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1"
_VAD = f"{_HF}/ggml-org/whisper-vad/resolve/9ffd54a1e1ee413ddf265af9913beaf518d1639b"


@dataclass(frozen=True)
class Model:
    name: str
    url: str
    size: int
    sha256: str


BASE = Model("ggml-base.en-q8_0.bin", f"{_WHISPER}/ggml-base.en-q8_0.bin", 81_781_811,
             "a4d4a0768075e13cfd7e19df3ae2dbc4a68d37d36a7dad45e8410c9a34f8c87e")
# Without AVX2 the base model takes many seconds for a few words; this one is a third the size.
TINY = Model("ggml-tiny.en-q5_1.bin", f"{_WHISPER}/ggml-tiny.en-q5_1.bin", 32_166_155,
             "c77c5766f1cef09b6b7d47f21b546cbddd4157886b3b5d6d4f709e91e66c7c2b")
# Finds where the speech is, so that silence is not heard as "you" (which whisper does on its own).
SILENCE = Model("ggml-silero-v6.2.0.bin", f"{_VAD}/ggml-silero-v6.2.0.bin", 885_098,
                "2aa269b785eeb53a82983a20501ddf7c1d9c48e33ab63a41391ac6c9f7fb6987")


def has_avx2(cpuinfo: str = "/proc/cpuinfo") -> bool:
    try:
        text = Path(cpuinfo).read_text(errors="replace")
    except OSError:
        return True
    flags = next((line for line in text.splitlines() if line.startswith("flags")), "")
    return not flags or " avx2 " in f"{flags} "


def default_model() -> Model:
    return BASE if has_avx2() else TINY


def speech_dir() -> Path:
    base = os.environ.get("XDG_CACHE_HOME") or str(paths.home() / ".cache")
    return paths._env_path("BOMBADIL_SPEECH_DIR", Path(base) / "bombadil" / "speech")


# -- the sound --

def rms(frame: bytes) -> float:
    samples = array("h")
    samples.frombytes(frame[:len(frame) // 2 * 2])
    if sys.byteorder == "big":
        samples.byteswap()
    if not samples:
        return 0.0
    return math.sqrt(sum(x * x for x in samples) / len(samples))


def level(loudness: float) -> float:
    """0 to 1 for the bar's mic, over the range a voice has at a laptop's mic (-50 to -10 dB of full scale)."""
    if loudness <= 0:
        return 0.0
    db = 20 * math.log10(loudness / 32767)
    return round(min(max((db + 50) / 40, 0.0), 1.0), 2)


class Voiced:
    """Is this tenth of a second speech, or only the room? The room is the quietest heard lately (it falls at
    once and rises very slowly, so that a long sentence never becomes the room), and speech is well over it."""

    def __init__(self):
        self.room: float | None = None

    def __call__(self, loudness: float) -> bool:
        if self.room is None or loudness < self.room:
            self.room = loudness
        else:
            self.room += (loudness - self.room) * 0.002
        return loudness > max(QUIET_RMS, min(self.room, ROOM_CAP) * 2.5)


def wav(pcm: bytes) -> bytes:
    """The recording as a WAV file in memory, which is what whisper-cli reads from its input."""
    header = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36 + len(pcm), b"WAVE", b"fmt ", 16, 1, 1, RATE,
                         BYTES_PER_SECOND, 2, 16, b"data", len(pcm))
    return header + pcm


# What whisper writes for sound that is not words: "[BLANK_AUDIO]", "(music)", "*coughs*".
_NOT_WORDS = re.compile(r"\[[^\]\n]{0,40}\]|\*[^*\n]{0,30}\*|\((?=[^()\n]{0,40}\))[^()\n]*?"
                        r"(?:music|applause|laugh|cough|sigh|noise|silence|breath|inaudible|blank)[^()\n]*?\)",
                        re.IGNORECASE)


def clean(text: str) -> str:
    """One line of words as typed: no sound tags, no newlines, and never a leading "!" (which runs a command)."""
    text = _NOT_WORDS.sub(" ", str(text))
    text = "".join(c if c.isprintable() else " " for c in text)
    text = " ".join(text.split())
    return text.lstrip("! ")[:MAX_TEXT].strip()


_NUMBERS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve")
_WRITTEN = (
    # "close terminal two": the pill takes the number in figures.
    (re.compile(rf"(?i)\b((?:terminal|console)(?: number)?) ({'|'.join(_NUMBERS)})\b"),
     lambda m: f"{m[1]} {_NUMBERS.index(m[2].lower()) + 1}"),
    (re.compile(r"(?i)\bcodecs\b"), "codex"),          # "use codex" comes out as "Use codecs."
    (re.compile(r"(?i)^male(?=\W*$)"), "mail"),         # "mail" alone can come out as "Male."
    # Nobody says the colon of a "note:" line. ("Note that …" and the like stay the agent's.)
    (re.compile(r"(?i)^note(?:\s+colon)?(?:\s*[,.:]\s*|\s+(?!(?:colon|that|the|this|how|down|it|if|whether)\b))"
                r"(?=\S)"), "note: "),
)


def meant(text: str) -> str:
    """`text` with what was most likely said in place of what was written for it. It is taken only when the words
    as written are no launcher word and these are one, so that a sentence for the agent keeps its own."""
    for pattern, put in _WRITTEN:
        text = pattern.sub(put, text)
    return text


def needs_enter(action: launcher.Action | None) -> str:
    """"" when heard words go at once; else what Enter would do with them ("restart"). `action` is what the
    pill would do with them (agentd matches them as it matches typed words)."""
    if action is None:
        return ""
    if (action.kind, action.target, action.verb) == ("panel", "terminal", "close"):
        return "close the terminal"
    if (action.kind, action.verb) == ("kept", "stop"):     # "forget new PDFs": a watcher, or a job that runs
        return f"stop {action.title}"
    return NEEDS_ENTER.get(action.kind, "")


# -- one take --

@dataclass(eq=False)
class Take:
    n: int
    writer: object
    latched: bool = False
    bare: bool = False                # a bar with no field (a full-screen window): Super+Escape is its Esc
    long: bool = False                # it ran to MAX_SECONDS: nobody said when to stop
    before: asyncio.Task | None = None    # the take this one follows: its words go to the bar first
    state: str = "listening"          # listening | writing
    audio: bytearray = field(default_factory=bytearray)
    measured: int = 0                 # bytes of `audio` that have been looked at
    level: float = 0.0
    text: str = ""                    # the latest grey words
    heard: bool = False               # speech was found, by the sound or by the words
    spoke_at: float = 0.0             # seconds into the take when it was last found
    seen: int = 0                     # bytes the last look at the words had
    failed: str = ""                  # why it came to nothing
    cancelled: bool = False
    voiced: Voiced = field(default_factory=Voiced)
    end: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task | None = None
    partial: asyncio.Task | None = None
    procs: set = field(default_factory=set)

    @property
    def seconds(self) -> float:
        return self.measured / BYTES_PER_SECOND

    def fail(self, why: str) -> None:
        self.failed = self.failed or why
        self.end.set()


class Talk:
    def __init__(self, agentd, settings=None):
        self.agentd = agentd
        self.settings = settings or config.load   # read at each take, so a changed file counts
        self.takes: set[Take] = set()
        self.take: Take | None = None     # the one that is listening
        self.getting: asyncio.Task | None = None    # the speech model on its way down
        self.waiting: dict = {}           # the bars that asked for it: writer -> the take number to answer

    # -- messages from the bar --

    async def handle(self, msg: dict, writer) -> None:
        op = msg.get("op")
        if writer not in self.agentd.voice.bars:
            return     # only a bar talks, and only a bar is told what was said
        if op == "start":
            n = msg.get("n")
            if not isinstance(n, int) or isinstance(n, bool):
                return
            if not await self.agentd._persons(writer):
                print("agentd: talk: a turn's process asked for the microphone, and was not given it",
                      file=sys.stderr)
                await self.agentd._send(writer, {"type": "talk", "state": "off", "n": n, "line": REFUSED})
                return
            self._start(writer, n, msg.get("bare") is True)
        elif op == "latch" and (take := self._mine(writer)) is not None:
            take.latched = True
            self._tell(take)
        elif op == "finish" and (take := self._mine(writer)) is not None:
            if take.state == "listening":
                take.end.set()
        elif op == "cancel":
            self.cancel(writer)

    async def hello(self, writer) -> None:
        """A bar said it is here: tell it this agentd can hear, so that it may show its mic."""
        await self.agentd._send(writer, {"type": "talk", "state": "ready"})

    def on_disconnect(self, writer) -> None:
        self.cancel(writer, quiet=True)

    def stopped(self, writer) -> bool:
        """Stop came in (Super+Escape, or the Stop button). Whatever is being said is thrown away. True when
        that was all it meant: Super+Escape while the person still holds Super+Space, or while a bar with no
        field listens, is Esc for the words being said, not a stop for the machine."""
        only_words = self.take is not None and not self.take.end.is_set() \
            and (self.take.bare or not self.take.latched)    # (let go: nobody is saying anything any more)
        for take in list(self.takes):
            self._cancel(take)
        return only_words and writer not in self.agentd.voice.bars

    def cancel(self, writer=None, quiet: bool = False) -> None:
        """Throw away what is being said or written down (all of it, or `writer`'s), and stop waiting for the
        speech model: with nobody left who waits for it, the download ends too."""
        for take in [t for t in self.takes if writer is None or t.writer is writer]:
            self._cancel(take, quiet)
        if writer is None:
            self.waiting.clear()
        else:
            self.waiting.pop(writer, None)
        if not self.waiting and self.getting is not None:
            self.getting.cancel()
            self.getting = None

    def _cancel(self, take: Take, quiet: bool = False) -> None:
        take.cancelled = True
        take.end.set()
        if take.task is not None:
            take.task.cancel()
        if not quiet:
            self._tell(take, state="off")
        self._drop(take)

    def close(self) -> None:
        self.cancel(quiet=True)

    @property
    def busy(self) -> bool:
        return bool(self.takes)

    def _mine(self, writer) -> Take | None:
        return self.take if self.take is not None and self.take.writer is writer else None

    def _start(self, writer, n: int, bare: bool = False) -> None:
        if self.take is not None and not self.take.end.is_set():
            # A bar that starts again while one still listens has lost track of it: this one counts. Another
            # bar's take is thrown away too (one microphone), and that bar is told.
            self._cancel(self.take, quiet=self.take.writer is writer)
        # (one that was let go goes on to be written down, and its words are told before this one's)
        before = next((t.task for t in sorted(self.takes, key=lambda t: -t.n) if t.writer is writer), None)
        take = self.take = Take(n, writer, bare=bare, before=before)
        self.takes.add(take)
        self._tell(take)    # something true on screen at once (the recorder is a moment behind)
        take.task = self.agentd._background(self._run(take))

    def _drop(self, take: Take) -> None:
        self.takes.discard(take)
        if self.take is take:
            self.take = None
        for proc in list(take.procs):
            _kill(proc)
        if take.partial is not None:
            take.partial.cancel()

    def _tell(self, take: Take, state: str | None = None, **extra) -> None:
        state = state or take.state
        msg = {"type": "talk", "state": state, "n": take.n}
        if state in ("listening", "writing"):
            msg["text"] = take.text
        if state == "listening":
            msg.update(level=take.level, latched=take.latched)
        msg.update(extra)
        self.agentd._enqueue(take.writer, msg)

    # -- the take --

    async def _run(self, take: Take) -> None:
        try:
            await self._hear(take)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 - a take that breaks says so, and never stays listening
            print(f"agentd: talk: {type(e).__name__}: {e}", file=sys.stderr)
            if not take.cancelled:
                await self._done(take, state="off", line=NOT_WRITTEN)
        finally:
            self._drop(take)

    def _settings(self):
        try:
            return self.settings()
        except ValueError:     # a config file that names no provider it knows: talking still works
            return config.Config()

    async def _done(self, take: Take, **what) -> None:
        """The last word on a take, after the one before it has had its own: what was said first arrives first."""
        if take.before is not None:
            await asyncio.wait([take.before])
        if not take.cancelled:
            self._tell(take, **what)

    async def _hear(self, take: Take) -> None:
        whisper = shutil.which(os.environ.get("BOMBADIL_WHISPER") or "whisper-cli")
        if whisper is None:
            return self._tell(take, state="off", line=NOT_INSTALLED)
        models = self._models(take)
        if models is None:
            return
        blocked = await self._mic_blocked()
        if blocked:
            return await self._done(take, state="off", line=blocked)
        if take.cancelled:
            return
        await self._record(take, whisper, models)
        if take.cancelled:
            return
        if take.failed:
            return await self._done(take, state="off", line=take.failed)
        if take.seconds < MIN_SECONDS:
            return await self._done(take, state="off", line=NOT_HEARD)
        take.state = "writing"
        if self.take is take:
            self.take = None     # the next press starts the next take, while this one is written down
        self._tell(take)
        model, silence, own = models
        if silence is None:
            silence = await self._detector()
            if silence is None and not take.heard:     # without it, silence is written down as "you"
                return await self._done(take, state="off", line=NOT_HEARD)
            models = model, silence, own
        text = await self._transcribe(take, bytes(take.audio), whisper, models, final=True)
        if take.cancelled:
            return
        if text is None:
            return await self._done(take, state="off", line=NOT_WRITTEN)
        if not text:
            return await self._done(take, state="off", line=NOT_HEARD)
        action = await self.agentd._match(text)
        if action is None and (other := meant(text)) != text:
            action = await self.agentd._match(other)
            text = other if action is not None else text
        wants = needs_enter(action)
        if not wants and (take.long or silence is None):
            # Nobody said when to stop (a stuck key, or something that is not the person), or there was no
            # detector, and then a click can come out as "you": the person looks before it goes.
            wants = "send"
        send = not wants and self._settings().talk_send
        await self._done(take, state="heard", text=text, send=send, line=ENTER_LINE.format(wants) if wants else "")

    # -- the model, and the mic --

    def _models(self, take: Take) -> tuple[Path, Path | None, bool] | None:
        """The model to hear with, the one that finds speech in silence, and whether the first is the person's
        own. None when there is nothing to hear with yet: what is missing is on its way down. With a model of
        their own nothing is waited for: a detector that is not there yet is None, and fetched after the take."""
        own = self._settings().talk_model
        folder = speech_dir()
        model = Path(own).expanduser() if own else folder / default_model().name
        if own and not model.is_file():
            self._tell(take, state="off", line=f"There is no speech model at {own}.")
            return None
        silence = folder / SILENCE.name
        if own:
            return model, silence if silence.is_file() else None, True
        missing = [m for m in (default_model(), SILENCE) if not (folder / m.name).is_file()]
        if not missing:
            return model, silence, False
        # The take ends here. The download is nobody's take: talking again, Esc on a take and Stop leave it be.
        self.waiting[take.writer] = take.n
        line = GETTING_LINE.format(max(1, round(sum(m.size for m in missing) / 1_000_000)))
        self._tell(take, state="getting", line=line)
        if self.getting is None:
            self.getting = self.agentd._background(self._get(missing, folder, line))
        return None

    async def _get(self, missing: list[Model], folder: Path, line: str) -> None:
        total = sum(m.size for m in missing)
        done = 0
        shown = -1
        try:
            for m in missing:
                async def progress(got, before=done):
                    nonlocal shown
                    percent = int((before + got) * 100 / total)
                    if percent != shown:
                        shown = percent
                        self._answer("getting", f"{line}: {percent}%")
                await fetch(m, folder, progress)
                done += m.size
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001 - offline, a full disk, a file that is not the one expected
            print(f"agentd: talk: the speech model: {type(e).__name__}: {e}", file=sys.stderr)
            self._answer("off", NO_DOWNLOAD)
        else:
            # The person has let go of the key long ago: say it is there, and let them talk when they are ready.
            self._answer("off", READY_LINE)
        self.waiting.clear()
        self.getting = None

    async def _detector(self) -> Path | None:
        """The model that finds speech in silence, for a person with a model of their own who never needed a
        download. None when it cannot be had (offline): their model still hears them."""
        try:
            return await asyncio.wait_for(fetch(SILENCE, speech_dir()), 20)
        except Exception as e:  # noqa: BLE001 - TimeoutError too
            print(f"agentd: talk: the speech detector: {type(e).__name__}: {e}", file=sys.stderr)
            return None

    def _answer(self, state: str, line: str) -> None:
        """A word on the speech model to every bar that asked for it."""
        for writer, n in self.waiting.items():
            self.agentd._enqueue(writer, {"type": "talk", "state": state, "n": n, "line": line})

    async def _mic_blocked(self) -> str:
        """Why the default microphone cannot be heard, or "" (also when it cannot be told: the recording says)."""
        wpctl = shutil.which(os.environ.get("BOMBADIL_WPCTL") or "wpctl")
        if wpctl is None:
            return ""
        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(
                wpctl, "get-volume", "@DEFAULT_AUDIO_SOURCE@",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            out, err = await asyncio.wait_for(proc.communicate(), 2)
        except (OSError, TimeoutError):
            return ""
        finally:
            if proc is not None:
                _kill(proc)      # (a sound server that does not answer leaves nothing behind)
        said = (out + err).decode(errors="replace")
        if "[MUTED]" in said:
            return MUTED
        # With no microphone wpctl says so and still leaves with 0.
        return "" if "Volume:" in said else NO_MIC

    # -- recording --

    async def _record(self, take: Take, whisper: str, models) -> None:
        command = shlex.split(os.environ.get("BOMBADIL_RECORDER") or
                              f"pw-record --raw --rate {RATE} --channels 1 --format s16 -")
        if shutil.which(command[0]) is None:
            return take.fail(NO_MIC)
        if shutil.which("setpriv"):      # the recorder never outlives agentd, however agentd ends
            command = ["setpriv", "--pdeathsig", "KILL", "--", *command]
        proc = await asyncio.create_subprocess_exec(
            *command, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL)
        take.procs.add(proc)
        reader = asyncio.create_task(self._read(take, proc, whisper, models))
        try:
            await take.end.wait()
        finally:
            # SIGINT is what makes pw-record write out what it holds; the reader takes that last part.
            if proc.returncode is None:
                try:
                    proc.send_signal(signal.SIGINT)
                except ProcessLookupError:
                    pass
            if take.cancelled:
                reader.cancel()
            try:
                await asyncio.wait_for(reader, 1.5)
            except (TimeoutError, asyncio.CancelledError):
                pass
            _kill(proc)
            await proc.wait()
            take.procs.discard(proc)
            if take.partial is not None:
                take.partial.cancel()
        take.measured = len(take.audio) // 2 * 2

    async def _read(self, take: Take, proc, whisper: str, models) -> None:
        first = True
        while True:
            try:
                chunk = await asyncio.wait_for(proc.stdout.read(FRAME), FIRST_BYTES if first else STALLED)
            except TimeoutError:
                return take.fail(NO_MIC if first else MIC_STOPPED)
            if not chunk:
                if first and not take.end.is_set():
                    return take.fail(NO_MIC)    # pw-record leaves at once when there is no source
                take.end.set()                  # it went away mid-take: what was heard is written down
                return
            first = False
            take.audio += chunk
            if take.end.is_set():
                continue                        # the tail pw-record writes out: kept, not looked at
            while len(take.audio) - take.measured >= FRAME:
                self._measure(take, bytes(take.audio[take.measured:take.measured + FRAME]))
            self._maybe_partial(take, whisper, models)

    def _measure(self, take: Take, frame: bytes) -> None:
        loudness = rms(frame)
        take.measured += len(frame)
        take.level = level(loudness)
        if take.voiced(loudness):
            take.heard = True
            take.spoke_at = take.seconds
        if take.latched:
            if take.heard and take.seconds - take.spoke_at >= PAUSE_SECONDS:
                take.end.set()
            elif not take.heard and take.seconds >= NOTHING_SECONDS:
                take.fail(NOT_HEARD)
        if take.seconds >= MAX_SECONDS and not take.end.is_set():
            take.long = True
            take.end.set()
        self._tell(take)

    def _maybe_partial(self, take: Take, whisper: str, models) -> None:
        """Look at the words so far, one look at a time."""
        have = take.measured
        if models[1] is None and not take.heard:
            return      # no detector: silence would come out as words
        if take.end.is_set() or (take.partial is not None and not take.partial.done()):
            return
        if have < PARTIAL_FIRST * BYTES_PER_SECOND or have - take.seen < PARTIAL_EVERY * BYTES_PER_SECOND:
            return
        take.seen = have
        take.partial = asyncio.create_task(self._partial(take, bytes(take.audio[:have]), whisper, models))

    async def _partial(self, take: Take, pcm: bytes, whisper: str, models) -> None:
        text = await self._transcribe(take, pcm, whisper, models, final=False)
        if text is None or take.cancelled or take.state != "listening":
            return
        if len(text.split()) > len(take.text.split()):
            take.heard = True      # words are speech too, however quiet the mic
            take.spoke_at = max(take.spoke_at, len(pcm) / BYTES_PER_SECOND)
        take.text = text
        self._tell(take)

    # -- whisper.cpp --

    async def _transcribe(self, take: Take, pcm: bytes, whisper: str, models, final: bool) -> str | None:
        """The words in `pcm`, or None when whisper could not be run. A look while the person is still talking
        is made short (less of the 30 seconds whisper always hears), and only the last one is read in full."""
        model, silence, own = models
        seconds = len(pcm) / BYTES_PER_SECOND
        command = [whisper, "-m", str(model), "-f", "-", "-of", "/dev/null", "-nt", "-np", "-sns",
                   "-bs", "1", "-bo", "1", "-nf", "-t", str(min(4, os.cpu_count() or 4))]
        if not final and seconds < 28:
            command += ["-ac", str(min(1500, max(256, math.ceil(seconds * 50) + 128)))]
        if silence is not None:
            command += ["--vad", "-vm", str(silence)]
        if own:
            command += ["-l", "auto"]      # their model may be for another language; an English one stays so
        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(
                *command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
                env={**os.environ, "OMP_WAIT_POLICY": "PASSIVE"})   # does not spin beside the agent's own work
            take.procs.add(proc)
            out, _ = await asyncio.wait_for(proc.communicate(wav(pcm)), PASS_TIMEOUT)
        except (OSError, TimeoutError) as e:
            print(f"agentd: talk: whisper: {type(e).__name__}: {e}", file=sys.stderr)
            return None
        finally:
            if proc is not None:
                _kill(proc)
                take.procs.discard(proc)
        if proc.returncode != 0:
            print(f"agentd: talk: whisper left with {proc.returncode}", file=sys.stderr)
            return None
        return clean(out.decode(errors="replace"))


def _kill(proc) -> None:
    if proc.returncode is None:
        try:
            proc.kill()
        except ProcessLookupError:
            pass


async def fetch(model: Model, folder: Path, progress=None) -> Path:
    """Download one model into `folder`, and keep it only when it is the very file expected."""
    import httpx   # here, so that a machine that never talks never loads it

    base = os.environ.get("BOMBADIL_SPEECH_URL")     # (a test serves its own)
    url = f"{base.rstrip('/')}/{model.name}" if base else model.url
    folder.mkdir(parents=True, exist_ok=True)
    handle, name = tempfile.mkstemp(dir=folder, prefix=f"{model.name}.", suffix=".part")
    os.close(handle)
    part = Path(name)     # this fetch's own: two at once never write into one another
    digest = hashlib.sha256()
    got = 0
    try:
        async with httpx.AsyncClient(follow_redirects=True, timeout=30) as client, \
                client.stream("GET", url) as response:
            response.raise_for_status()
            with open(part, "wb") as f:  # noqa: ASYNC230 - 64 KiB into the page cache
                async for block in response.aiter_bytes(1 << 16):
                    f.write(block)
                    digest.update(block)
                    got += len(block)
                    if got > model.size:
                        raise ValueError("larger than expected")
                    if progress is not None:
                        await progress(got)
        if got != model.size or digest.hexdigest() != model.sha256:
            raise ValueError("not the file expected")
        os.replace(part, folder / model.name)
    finally:
        part.unlink(missing_ok=True)
    return folder / model.name
