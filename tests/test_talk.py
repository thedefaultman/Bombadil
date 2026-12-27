"""Talking instead of typing (talk.py): a fake microphone and a fake whisper on real sockets.

The fake recorder plays a plan of speech and silence as raw 16 kHz sound, faster than life; the fake whisper
writes one word for each stretch of loud sound it is handed, so what was heard follows what was recorded.
"""

import asyncio
import hashlib
import http.server
import json
import os
import shutil
import sys
import threading
from pathlib import Path

import pytest

from bombadil import agentd, config, launcher, paths, procs, providers, talk
from test_voice import running

WORDS = "install ffmpeg and open the browser please now thank you very much indeed".split()

MIC = '''
import math, signal, sys, time
from array import array
plan, speed = sys.argv[1], float(sys.argv[2])
if plan == "none":
    sys.exit(1)
stop = []
signal.signal(signal.SIGINT, lambda *a: stop.append(1))
if plan == "hang":
    while not stop:
        time.sleep(0.05)
    sys.exit(0)
def tenth(loud):
    a = array("h", [int(8000 * math.sin(i / 3.0)) if loud else 0 for i in range(1600)])
    return a.tobytes()
queue = []
for part in plan.split(","):
    kind, seconds = part.split(":")
    queue += [kind == "speech"] * int(round(float(seconds) * 10))
i = 0
while not stop:
    sys.stdout.buffer.write(tenth(queue[i] if i < len(queue) else False))
    sys.stdout.buffer.flush()
    i += 1
    time.sleep(0.1 / speed)
'''

WHISPER = '''
import json, math, os, sys
from array import array
data = sys.stdin.buffer.read()
log = os.environ.get("FAKE_WHISPER_LOG")
if log:
    with open(log, "a") as f:
        f.write(json.dumps({"args": sys.argv[1:], "bytes": len(data) - 44,
                            "wait": os.environ.get("OMP_WAIT_POLICY")}) + "\\n")
if os.environ.get("FAKE_WHISPER_FAIL"):
    sys.exit(3)
if os.environ.get("FAKE_WHISPER_SLOW") and len(data) > 44 + 3 * 32000 and "-ac" not in sys.argv:
    import time
    time.sleep(1.0)
pcm = array("h"); pcm.frombytes(data[44:])
loud = sum(1 for i in range(0, len(pcm) - 1599, 1600)
           if math.sqrt(sum(x * x for x in pcm[i:i + 1600]) / 1600) > 1000)
text = os.environ.get("FAKE_WHISPER_TEXT")
if text is None:
    text = " ".join(WORDS[:loud // 4])
if loud:
    print(" " + text)
'''


@pytest.fixture
def speech(home, monkeypatch):
    """A machine that can hear: a model on disk, a fake mic and a fake whisper, and nothing to mute."""
    monkeypatch.setattr(procs, "cgroup_of", lambda pid: None)     # the client here is a person's
    folder = home / "speech"
    folder.mkdir()
    (folder / talk.default_model().name).write_bytes(b"model")
    (folder / talk.SILENCE.name).write_bytes(b"vad")
    monkeypatch.setenv("BOMBADIL_SPEECH_DIR", str(folder))
    (home / "mic.py").write_text(MIC)
    (home / "whisper.py").write_text(f"WORDS = {WORDS!r}\n" + WHISPER)
    whisper = home / "whisper-cli"
    whisper.write_text(f'#!/bin/sh\nexec {sys.executable} {home / "whisper.py"} "$@"\n')
    whisper.chmod(0o755)
    monkeypatch.setenv("BOMBADIL_WHISPER", str(whisper))
    monkeypatch.setenv("FAKE_WHISPER_LOG", str(home / "whisper.log"))
    monkeypatch.delenv("FAKE_WHISPER_TEXT", raising=False)
    monkeypatch.delenv("FAKE_WHISPER_FAIL", raising=False)
    wpctl = home / "wpctl"
    wpctl.write_text('#!/bin/sh\necho "${FAKE_WPCTL:-Volume: 1.00}"\n')
    wpctl.chmod(0o755)
    monkeypatch.setenv("BOMBADIL_WPCTL", str(wpctl))

    def mic(plan: str, speed: float = 20.0):
        monkeypatch.setenv("BOMBADIL_RECORDER", f"{sys.executable} {home / 'mic.py'} {plan} {speed}")
    mic("speech:2.0,silence:0.5")
    return mic


def make() -> agentd.AgentD:
    return agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())


async def bar(connect):
    c = await connect()
    await c.send("bar", idle=False)
    await c.get("talk", state="ready")
    return c


async def start(c, n=1):
    await c.send("talk", op="start", n=n)
    await c.get("talk", state="listening", n=n)


def words_of(msgs, n=1):
    return [m for m in msgs if m.get("type") == "talk" and m.get("n") == n]


async def done(c, n=1, timeout=8.0):
    """The message that ends take `n`."""
    end = asyncio.get_running_loop().time() + timeout
    while True:
        for m in words_of(c.msgs, n):
            if m["state"] in ("heard", "off"):
                return m
        assert asyncio.get_running_loop().time() < end, words_of(c.msgs, n)
        await asyncio.sleep(0.01)


async def quiet(d, timeout=3.0):
    """No take is left and no recorder or whisper of one is running."""
    end = asyncio.get_running_loop().time() + timeout
    while d.talk.busy:
        assert asyncio.get_running_loop().time() < end
        await asyncio.sleep(0.01)


def test_hold_to_talk_writes_the_words_down_and_sends_them(speech):
    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            await asyncio.sleep(0.5)
            await c.send("talk", op="finish", n=1)
            last = await done(c)
            assert last["state"] == "heard" and last["send"] is True and last["line"] == ""
            assert last["text"] == " ".join(WORDS[:5])          # two seconds of speech, written down once
            states = [m["state"] for m in words_of(c.msgs)]
            assert states.index("writing") > states.index("listening")
            assert [m for m in words_of(c.msgs) if m["state"] == "listening" and m["level"] > 0.5]
            await quiet(d)

    asyncio.run(go())


def test_grey_words_come_while_the_person_talks(speech):
    speech("speech:3.0,silence:30", speed=4.0)

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            end = asyncio.get_running_loop().time() + 8
            while not (grey := [m["text"] for m in words_of(c.msgs) if m["state"] == "listening" and m["text"]]):
                assert asyncio.get_running_loop().time() < end
                await asyncio.sleep(0.02)
            assert WORDS[0] in grey[0]
            await c.send("talk", op="cancel", n=1)
            await quiet(d)

    asyncio.run(go())
    passes = [json.loads(line) for line in (paths.home() / "whisper.log").read_text().splitlines()]
    # A look while talking is made short, finds speech in silence, and does not spin beside the agent's work.
    assert "-ac" in passes[0]["args"] and "--vad" in passes[0]["args"] and passes[0]["wait"] == "PASSIVE"


def test_the_last_reading_is_the_whole_of_it(speech):
    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            await asyncio.sleep(0.3)
            await c.send("talk", op="finish", n=1)
            await done(c)

    asyncio.run(go())
    passes = [json.loads(line) for line in (paths.home() / "whisper.log").read_text().splitlines()]
    assert "-ac" not in passes[-1]["args"] and passes[-1]["bytes"] >= passes[0]["bytes"]


def test_a_tap_ends_by_itself_at_a_pause(speech):
    speech("silence:0.5,speech:1.5,silence:1.0,speech:1.0,silence:30")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            await c.send("talk", op="latch", n=1)
            last = await done(c)
            # The pause of a second between the two parts did not end it, the long one after them did.
            assert last["state"] == "heard" and last["text"] == " ".join(WORDS[:(15 + 10) // 4])
            assert any(m.get("latched") for m in words_of(c.msgs) if m["state"] == "listening")

    asyncio.run(go())


def test_a_held_key_is_not_ended_by_a_pause(speech):
    speech("speech:1.0,silence:5.0")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            await asyncio.sleep(0.6)       # well past the pause that ends a tap, at this speed
            assert not [m for m in words_of(c.msgs) if m["state"] in ("writing", "heard", "off")]
            await c.send("talk", op="finish", n=1)
            assert (await done(c))["state"] == "heard"

    asyncio.run(go())


def test_a_tap_that_nobody_speaks_into_gives_up(speech):
    speech("silence:30")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            await c.send("talk", op="latch", n=1)
            assert await done(c) == {"type": "talk", "state": "off", "n": 1, "line": talk.NOT_HEARD}
            await quiet(d)

    asyncio.run(go())


def test_silence_alone_is_not_heard_as_words(speech):
    speech("silence:30")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            await asyncio.sleep(0.3)
            await c.send("talk", op="finish", n=1)
            assert (await done(c)) == {"type": "talk", "state": "off", "n": 1, "line": talk.NOT_HEARD}

    asyncio.run(go())


def test_a_take_that_runs_to_the_longest_it_may_waits_for_enter(speech, monkeypatch):
    monkeypatch.setattr(talk, "MAX_SECONDS", 2.0)
    speech("speech:30")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            # Nobody said when to stop: a stuck key, or a shortcut fired by something that is not the person.
            last = await done(c)
            assert last["state"] == "heard" and last["send"] is False and last["line"] == "Press Enter to send."

    asyncio.run(go())


def test_esc_throws_the_words_away_and_the_mic_goes_quiet(speech):
    speech("speech:30")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            await asyncio.sleep(0.3)
            await c.send("talk", op="cancel", n=1)
            assert (await done(c))["state"] == "off"
            await quiet(d)
            await c.none("talk", wait=0.3, state="heard")

    asyncio.run(go())


def test_a_bar_that_goes_takes_its_take_with_it(speech):
    speech("speech:30")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            c.close()
            await quiet(d)

    asyncio.run(go())


def test_the_next_take_starts_while_the_last_is_written_down(speech):
    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c, 1)
            await asyncio.sleep(0.3)
            await c.send("talk", op="finish", n=1)
            await c.get("talk", state="writing", n=1)
            await start(c, 2)
            assert (await done(c, 1))["state"] == "heard"      # still written down, and still sent
            await asyncio.sleep(0.2)
            await c.send("talk", op="finish", n=2)
            assert (await done(c, 2))["state"] == "heard"

    asyncio.run(go())


def test_the_mic_that_is_muted_or_missing_is_said(speech, monkeypatch):
    async def go(expect):
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await c.send("talk", op="start", n=1)
            assert (await done(c))["line"] == expect
            await quiet(d)

    monkeypatch.setenv("FAKE_WPCTL", "Volume: 1.00 [MUTED]")
    asyncio.run(go(talk.MUTED))
    monkeypatch.setenv("FAKE_WPCTL", "Translate ID error: '-1' is not a valid ID")
    asyncio.run(go(talk.NO_MIC))
    monkeypatch.delenv("FAKE_WPCTL")
    speech("none")               # pw-record leaves at once when there is no source
    asyncio.run(go(talk.NO_MIC))
    monkeypatch.setattr(talk, "FIRST_BYTES", 0.3)
    speech("hang")               # ... and waits for ever when there is no audio at all
    asyncio.run(go(talk.NO_MIC))


def test_no_speech_recognition_is_said(speech, monkeypatch):
    monkeypatch.setenv("BOMBADIL_WHISPER", "no-such-whisper")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await c.send("talk", op="start", n=1)
            assert (await done(c))["line"] == talk.NOT_INSTALLED

    asyncio.run(go())


def test_a_whisper_that_fails_says_so(speech, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_FAIL", "1")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            await asyncio.sleep(0.3)
            await c.send("talk", op="finish", n=1)
            assert (await done(c))["line"] == talk.NOT_WRITTEN

    asyncio.run(go())


@pytest.mark.parametrize("said,shown", [("Restart.", "restart"), ("shut down", "shut down")])
def test_words_that_close_everything_wait_for_enter(speech, monkeypatch, said, shown):
    monkeypatch.setenv("FAKE_WHISPER_TEXT", said)

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            await asyncio.sleep(0.3)
            await c.send("talk", op="finish", n=1)
            last = await done(c)
            assert last["send"] is False and last["line"] == f"Press Enter to {shown}."

    asyncio.run(go())


@pytest.mark.parametrize("written,taken,shown", [
    ("Note, call the bank.", "note: call the bank.", None),
    ("Close terminal two.", "Close terminal 2.", "close the terminals"),
    ("Use codecs.", "Use codex.", None),
    ("Note that the meeting moved.", "Note that the meeting moved.", None),     # a sentence for the agent
    ("Tell me about codecs.", "Tell me about codecs.", None),
])
def test_what_is_written_for_a_word_that_was_said_is_put_right(speech, monkeypatch, written, taken, shown):
    monkeypatch.setenv("FAKE_WHISPER_TEXT", written)

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            await asyncio.sleep(0.3)
            await c.send("talk", op="finish", n=1)
            last = await done(c)
            assert last["text"] == taken and last["send"] is (shown is None)
            assert last["line"] == (f"Press Enter to {shown}." if shown else "")

    asyncio.run(go())


@pytest.mark.parametrize("written,word", [
    ("Note call the bank.", "note"), ("Note colon by milk.", "note"), ("Switch to codecs.", "provider"),
    ("Male.", "mail"), ("Close console number three.", "terminals"),
])
def test_a_word_said_is_the_pills_word(written, word):
    assert launcher.match(written, []) is None or word == "mail"
    assert launcher.match(talk.meant(written), []).kind == word


def test_a_note_about_nothing_and_a_request_stay_as_written():
    for written in ("Note.", "Notes.", "Note colon.", "Note down the meeting.", "Notebook, open."):
        assert talk.meant(written) == written


def test_send_can_be_left_to_enter(speech):
    path = config.user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("[talk]\nsend = false\n")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            await asyncio.sleep(0.3)
            await c.send("talk", op="finish", n=1)
            last = await done(c)
            assert last["state"] == "heard" and last["send"] is False and last["line"] == ""

    asyncio.run(go())


def test_the_talk_settings_survive_a_change_of_provider(home):
    path = config.user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text('provider = "claude"\n\n[talk]\nsend = false\nmodel = "/m/ggml-small.bin"\n')
    config.save_user("codex")
    cfg = config.load()
    assert cfg.provider == "codex" and cfg.talk_send is False and cfg.talk_model == "/m/ggml-small.bin"


def test_stop_while_super_space_is_held_throws_away_only_the_words(speech):
    speech("speech:30")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            key = await connect()                     # `bombadil stop`, Super+Escape
            await start(c)
            stops = []
            original = d.stop

            async def spy(**kw):
                stops.append(kw)
                return await original(**kw)
            d.stop = spy
            acts = d._acts
            await key.send("stop")
            assert (await done(c))["state"] == "off"
            await quiet(d)
            assert stops == []                        # held: nothing but the words was stopped
            assert d._acts == acts                    # nor was anything done: "undo" still takes back a note

            await start(c, 2)
            await c.send("talk", op="latch", n=2)
            await asyncio.sleep(0.05)
            await key.send("stop")
            assert (await done(c, 2))["state"] == "off"
            await asyncio.sleep(0.1)
            assert stops                              # nobody is holding a key: Stop means stop

    asyncio.run(go())


def test_the_stop_button_throws_the_words_away_and_stops(speech):
    speech("speech:30")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            stops = []
            original = d.stop

            async def spy(**kw):
                stops.append(kw)
                return await original(**kw)
            d.stop = spy
            await c.send("stop")
            assert (await done(c))["state"] == "off"
            await asyncio.sleep(0.1)
            assert stops

    asyncio.run(go())


def test_a_turns_process_cannot_turn_the_mic_on(speech, monkeypatch):
    monkeypatch.setattr(procs, "cgroup_of", lambda pid: Path("/sys/fs/cgroup/user.slice/bombadil-turn-1-2-3.scope"))

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await c.send("talk", op="start", n=1)
            # It is told, or its pill would wait for ever.
            assert (await done(c))["line"] == talk.REFUSED
            await c.none("talk", wait=0.3, state="listening")
            assert not d.talk.busy

    asyncio.run(go())


def test_only_a_bar_may_talk(speech):
    async def go():
        d = make()
        async with running(d) as connect:
            other = await connect()
            await other.send("talk", op="start", n=1)
            await other.none("talk", wait=0.3)
            assert not d.talk.busy

    asyncio.run(go())


def test_what_is_said_reaches_only_the_bar_that_asked(speech):
    async def go():
        d = make()
        async with running(d) as connect:
            c, watcher = await bar(connect), await connect()
            await start(c)
            await asyncio.sleep(0.3)
            await c.send("talk", op="finish", n=1)
            await done(c)
            assert not [m for m in watcher.msgs if m.get("type") == "talk"]

    asyncio.run(go())


@pytest.fixture
def models(speech, home, monkeypatch):
    """A machine with no speech model yet, and a place to fetch one from. `held` cleared: the place answers
    nothing, so a download stays under way."""
    served = home / "served"
    served.mkdir()
    bodies = {talk.default_model().name: b"m" * 300_000, talk.SILENCE.name: b"v" * 1000}
    for name, body in bodies.items():
        (served / name).write_bytes(body)
    held = threading.Event()
    held.set()

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=str(served), **kw)

        def do_GET(self):
            held.wait(10)
            super().do_GET()

        def log_message(self, *a):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Quiet)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("BOMBADIL_SPEECH_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    folder = talk.speech_dir()
    shutil.rmtree(folder)
    for attr in ("BASE", "TINY", "SILENCE"):
        was = getattr(talk, attr)
        body = bodies.get(was.name, b"")
        monkeypatch.setattr(talk, attr, talk.Model(was.name, was.url, len(body), hashlib.sha256(body).hexdigest()))
    yield served, bodies, folder, held
    held.set()
    server.shutdown()


def test_the_model_is_fetched_once_and_checked(models):
    served, bodies, folder, _ = models

    async def go(expect):
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await c.send("talk", op="start", n=1)
            assert (await done(c, timeout=10))["line"] == expect
            return [m["line"] for m in words_of(c.msgs) if m["state"] == "getting"]

    said = asyncio.run(go(talk.READY_LINE))
    assert said[0].startswith("Getting the speech model") and said[-1].endswith("100%")
    assert {p.name for p in folder.iterdir()} == set(bodies)

    # A file that is not the one expected is thrown away, not used.
    shutil.rmtree(folder)
    (served / talk.default_model().name).write_bytes(b"x" * 300_000)
    asyncio.run(go(talk.NO_DOWNLOAD))
    assert not (folder / talk.default_model().name).exists() and not list(folder.glob("*.part"))


def test_the_download_is_no_take_so_stop_and_the_next_press_leave_it(models):
    _, bodies, folder, held = models
    held.clear()

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            key = await connect()
            await c.send("talk", op="start", n=1)
            await c.get("talk", state="getting", n=1)
            await quiet(d)                     # nothing is being said
            await key.send("stop")
            await asyncio.sleep(0.2)           # (another connection: the stop is in before the next press)
            await c.send("talk", op="start", n=2)
            await c.get("talk", state="getting", n=2)
            assert d.talk.getting is not None
            held.set()
            assert (await done(c, 2, timeout=10))["line"] == talk.READY_LINE
            assert {p.name for p in folder.iterdir()} == set(bodies)

    asyncio.run(go())


@pytest.mark.parametrize("how", ["esc", "the bar goes"])
def test_the_download_stops_when_the_bar_that_asked_stops_waiting(models, how):
    _, _, folder, held = models
    held.clear()

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await c.send("talk", op="start", n=1)
            await c.get("talk", state="getting", n=1)
            if how == "esc":
                await c.send("talk", op="cancel", n=1)
            else:
                c.close()
            end = asyncio.get_running_loop().time() + 3
            while d.talk.getting is not None:
                assert asyncio.get_running_loop().time() < end
                await asyncio.sleep(0.01)

    asyncio.run(go())
    held.set()
    assert not folder.exists() or not list(folder.iterdir())


def test_a_model_of_their_own_hears_in_any_language_and_gets_the_detector(models, home):
    _, _, folder, _ = models
    own = home / "ggml-small.bin"
    own.write_bytes(b"model")
    path = config.user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'[talk]\nmodel = "{own}"\n')

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            await asyncio.sleep(0.3)
            await c.send("talk", op="finish", n=1)
            assert (await done(c, timeout=10))["state"] == "heard"

    asyncio.run(go())
    last = json.loads((paths.home() / "whisper.log").read_text().splitlines()[-1])["args"]
    assert last[last.index("-m") + 1] == str(own) and last[last.index("-l") + 1] == "auto"
    assert last[last.index("-vm") + 1] == str(folder / talk.SILENCE.name)


def test_a_model_of_their_own_works_offline_without_the_detector(speech, home, monkeypatch):
    own = home / "ggml-small.bin"
    own.write_bytes(b"model")
    (talk.speech_dir() / talk.SILENCE.name).unlink()
    monkeypatch.setenv("BOMBADIL_SPEECH_URL", "http://127.0.0.1:1")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    path = config.user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f'[talk]\nmodel = "{own}"\n')

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c)
            await asyncio.sleep(0.3)
            await c.send("talk", op="finish", n=1)
            # With nothing to tell speech from a click, the person looks before it goes.
            last = await done(c, timeout=10)
            assert last["state"] == "heard" and last["send"] is False and last["line"] == "Press Enter to send."
            speech("silence:30")
            await start(c, 2)
            await asyncio.sleep(0.3)
            await c.send("talk", op="finish", n=2)
            assert (await done(c, 2, timeout=10))["line"] == talk.NOT_HEARD    # not written down as "you"

    asyncio.run(go())


def test_a_press_while_the_last_is_still_closing_keeps_both_in_order(speech, monkeypatch):
    # The first take is long to write down, the second short: the first is still told first.
    monkeypatch.setenv("FAKE_WHISPER_SLOW", "1")
    speech("speech:30")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await start(c, 1)
            await asyncio.sleep(0.5)
            await c.send("talk", op="finish", n=1)
            await c.send("talk", op="start", n=2)      # at once: take 1's recorder is still closing
            await asyncio.sleep(0.15)
            await c.send("talk", op="finish", n=2)
            await done(c, 1)
            await done(c, 2)
            heard = [m["n"] for m in c.msgs if m.get("type") == "talk" and m.get("state") == "heard"]
            assert heard == [1, 2]

    asyncio.run(go())


def test_a_take_let_go_at_once_is_not_a_missing_mic(speech):
    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await c.send("talk", op="start", n=1)
            await c.send("talk", op="finish", n=1)
            assert (await done(c))["line"] == talk.NOT_HEARD

    asyncio.run(go())


def test_super_escape_from_a_bar_with_no_field_throws_away_only_the_words(speech):
    speech("speech:30")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            key = await connect()
            await c.send("talk", op="start", n=1, bare=True)
            await c.send("talk", op="latch", n=1)
            await asyncio.sleep(0.05)
            stops = []
            original = d.stop

            async def spy(**kw):
                stops.append(kw)
                return await original(**kw)
            d.stop = spy
            await key.send("stop")
            assert (await done(c))["state"] == "off"
            await asyncio.sleep(0.1)
            assert stops == []

    asyncio.run(go())


def test_another_bar_that_takes_the_microphone_tells_the_first(speech):
    speech("speech:30")

    async def go():
        d = make()
        async with running(d) as connect:
            one, two = await bar(connect), await bar(connect)
            await start(one, 1)
            await start(two, 1)
            assert (await done(one))["state"] == "off"
            await two.send("talk", op="cancel", n=1)
            await quiet(d)

    asyncio.run(go())


def test_stop_just_after_letting_go_still_stops(speech, monkeypatch):
    monkeypatch.setenv("FAKE_WHISPER_SLOW", "1")
    speech("speech:30")

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            key = await connect()
            await start(c)
            stops = []
            original = d.stop

            async def spy(**kw):
                stops.append(kw)
                return await original(**kw)
            d.stop = spy
            await asyncio.sleep(0.3)
            await c.send("talk", op="finish", n=1)
            await asyncio.sleep(0.02)
            await key.send("stop")
            assert (await done(c))["state"] == "off"
            await asyncio.sleep(0.1)
            assert stops

    asyncio.run(go())


def test_two_fetches_of_one_model_never_share_a_file(models):
    _, _, folder, _ = models

    async def go():
        await asyncio.gather(talk.fetch(talk.SILENCE, folder), talk.fetch(talk.SILENCE, folder))

    asyncio.run(go())
    assert [p.name for p in folder.iterdir()] == [talk.SILENCE.name]


def test_a_sound_server_that_does_not_answer_is_not_left_running(speech, home):
    pid = home / "wpctl.pid"
    (home / "wpctl").write_text(f'#!/bin/sh\necho $$ > {pid}\nexec sleep 30\n')

    async def go():
        d = make()
        async with running(d) as connect:
            c = await bar(connect)
            await c.send("talk", op="start", n=1)
            end = asyncio.get_running_loop().time() + 3
            while not pid.exists() or not pid.read_text().strip():
                assert asyncio.get_running_loop().time() < end
                await asyncio.sleep(0.01)
            await c.send("talk", op="cancel", n=1)
            while os.path.exists(f"/proc/{pid.read_text().strip()}"):
                assert asyncio.get_running_loop().time() < end
                await asyncio.sleep(0.01)

    asyncio.run(go())


@pytest.mark.parametrize("raw,cleaned", [
    (" And so my fellow Americans.\n", "And so my fellow Americans."),
    ("[BLANK_AUDIO]", ""),
    (" (upbeat music) open the browser *coughs*", "open the browser"),
    ("!rm -rf ~", "rm -rf ~"),
    ("!!! !shutdown", "shutdown"),
    ("copy the list (the long one) to notes", "copy the list (the long one) to notes"),
])
def test_what_whisper_writes_is_one_line_of_words(raw, cleaned):
    assert talk.clean(raw) == cleaned


def test_the_words_with_no_way_back_wait_for_enter():
    def waits(text, dev_names=None):
        return talk.needs_enter(launcher.match(text, [], dev_names))

    assert waits("Restart.") == "restart" and waits("Shut down.") == "shut down"
    assert waits("Make a new recovery key.") == "make a new recovery key"
    assert waits("Close all terminals.") == "close the terminals"
    assert waits("Close this window.") == "close the window"
    assert waits("Close the terminal.") == "close the terminal"
    assert waits("Update.") == "update"
    assert waits("Remote stop.") == waits("Stop remote control.") == "turn remote control off"

    def kept(text):
        return talk.needs_enter(launcher.match(text, [], None, False, [("watch-pdfs", "new PDFs")]))

    assert kept("Forget new PDFs.") == kept("Stop watching new PDFs.") == "stop new PDFs"
    assert kept("Pause new PDFs.") == ""       # which resumes
    # What can be taken back, and what only looks like one of them, goes at once.
    for said in ("lock the screen", "restart the web server", "show my recovery key", "open the terminal", "undo"):
        assert waits(said) == "", said


def test_a_computer_without_avx2_gets_the_smaller_model(tmp_path):
    cpu = tmp_path / "cpuinfo"
    cpu.write_text("processor : 0\nflags\t\t: fpu vme sse4_2 avx avx2 fma\n")
    assert talk.has_avx2(str(cpu))
    cpu.write_text("processor : 0\nflags\t\t: fpu vme sse4_2\n")
    assert not talk.has_avx2(str(cpu))


def test_speech_is_told_from_the_room():
    voiced = talk.Voiced()
    assert not any(voiced(r) for r in [120, 130, 110, 140])       # a quiet room
    assert voiced(3000) and voiced(1200)
    assert not voiced(150)
    loud_room = talk.Voiced()
    assert not loud_room(600) and not loud_room(900) and loud_room(4000)
    # A long sentence never becomes the room.
    long = talk.Voiced()
    long(100)
    assert all(long(2000) for _ in range(600))


def test_the_models_are_pinned_to_one_file_each():
    for model in (talk.BASE, talk.TINY, talk.SILENCE):
        assert model.url.startswith("https://huggingface.co/") and "/resolve/main/" not in model.url
        assert len(model.sha256) == 64 and model.url.endswith(model.name) and model.size > 100_000
