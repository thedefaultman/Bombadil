"""Routines: "every night, do this". The units, when one may run, the turn it runs as, how it went, "hold everything",
the machine's care in the list, and the Away card's row with Undo. systemd is the stand-in of test_standing.py, which
also reads calendar times here."""

import asyncio
import json
import os
import re
import subprocess
import time
from datetime import UTC, datetime, timedelta

import pytest
from test_agentd import RecordingSnaps, Scripted, _another, _ask, _events_until, _read_until, _say, _start
from test_autopilot import ROOT, card, cli, make, notice, off, said, tool
from test_standing import NOON, Clock, Systemd, unit

from bombadil import (
    agentd,
    autopilot,
    away,
    cards,
    launcher,
    paths,
    procs,
    providers,
    recovery_card,
    rest,
    routines,
    snapshots,
    standing,
)
from bombadil.standing import Standing, StandingError
from bombadil.upkeep import Unit, Upkeep, UpkeepError, words_of

NIGHTLY, HOURLY, WEEKDAYS = "*-*-* 22:00", "hourly", "Mon..Fri 09:00"


class Calendar(Systemd):
    """`systemd-analyze calendar` for the few times these tests use, in the words it uses itself."""
    TIMES = {NIGHTLY: ("*-*-* 22:00:00", 86400), HOURLY: ("*-*-* *:00:00", 3600), "*:0/5": ("*-*-* *:00/5:00", 300),
             "*:0/20": ("*-*-* *:00/20:00", 1200), WEEKDAYS: ("Mon..Fri *-*-* 09:00:00", 86400),
             "2026-12-31 09:00": ("2026-12-31 09:00:00", 0)}

    def __call__(self, argv, **kw):
        if argv[0] != "systemd-analyze":
            return super().__call__(argv, **kw)
        assert argv[:2] == ["systemd-analyze", "calendar"] and argv[-2] == "--" and kw["env"]["LC_ALL"] == "C"
        if argv[-1] not in self.TIMES:
            return subprocess.CompletedProcess(argv, 1, "", "Failed to parse calendar specification: Invalid argument")
        norm, step = self.TIMES[argv[-1]]
        first = datetime(2026, 3, 10, 21, 0, tzinfo=UTC)
        lines = [f"  Original form: {argv[-1]}", f"Normalized form: {norm}"]
        for n in range(12 if step else 1):
            t = first + timedelta(seconds=n * step)
            lines += [f"{'Next elapse' if not n else f'Iteration #{n + 1}':>15}: "
                      f"{t + timedelta(hours=1):%a %Y-%m-%d %H:%M:%S} CET",
                      f"{'(in UTC)':>15}: {t:%a %Y-%m-%d %H:%M:%S} UTC", "       From now: 14h left"]
        return subprocess.CompletedProcess(argv, 0, "\n".join(lines) + "\n", "")


def registry():
    return Standing(runner=Calendar(), clock_=Clock())


@pytest.fixture
def kept(home):
    s = registry()
    s.sd = s._run
    return s


@pytest.fixture
def person(home, monkeypatch):
    monkeypatch.setattr(procs, "cgroup_of", lambda pid: None)


def nightly(kept, title="Clear old installers", run="echo cleared", **kw):
    return kept.add_routine(title, NIGHTLY, run=run, words="every night, clear old installers", **kw)


def past(snaps, description):
    """The restore point of a turn that is over, with its end noted as agentd notes it (Undo asks first about one
    that has none)."""
    snapshots.note_end(snaps.create(description).number, time.time())


# -- the units --

def test_a_routine_is_a_timer_and_the_words_it_was_asked_for_in(kept):
    item = kept.add_routine("  Read the  news ", NIGHTLY, do="Look at the news.\n\nSay what is new.", tell=True,
                            words="every night, tell me the news", turn=7)
    assert item.name == "routine-read-the-news" and kept.items() == [kept.get(item.name)] == [item]
    assert (item.model, item.tell, item.exact, item.turn, item.when) == (True, True, False, 7, "*-*-* 22:00:00")
    assert item.run == "Look at the news.\n\nSay what is new."
    timer, service = unit(kept, item.name, "timer"), unit(kept, item.name)
    assert "OnCalendar=*-*-* 22:00:00\n" in timer and "Persistent=yes\n" in timer
    assert "ExecCondition" not in service and f"autopilot fire {item.name}\n" in service
    assert kept.sd.enabled == {f"bombadil-{item.name}.timer"}
    assert standing.how(item) == "every night at 22:00, asks the AI each time, while you are away"
    one = kept.add_routine("Back up", WEEKDAYS, run="rsync a b", exact=True)
    assert standing.how(kept.get(one.name)) == "on weekdays at 09:00, no AI"


@pytest.mark.parametrize("args, words", [
    ({"when": NIGHTLY}, "Give what to do"), ({"when": NIGHTLY, "do": "x", "run": "y"}, "Give what to do"),
    ({"when": "every night", "run": "x"}, "I cannot read the time 'every night'"), ({"when": "", "run": "x"}, "Say when"),
    ({"when": "2026-12-31 09:00", "run": "x"}, "only once"), ({"when": "*:0/5", "run": "x"}, "too often"),
    ({"when": "*:0/20", "do": "x"}, "every 1 h at the most often when it asks the AI"),
])
def test_what_makes_no_routine_is_said_plainly(kept, args, words):
    when = args.pop("when")
    with pytest.raises(StandingError, match=re.escape(words)):
        kept.add_routine("X", when, **args)
    assert kept.items() == [] and not list(kept.units.glob("*"))


def test_a_zone_that_is_gmt_all_year_has_times_too(kept):
    """systemd says each time once there, with no line for UTC (Accra, Reykjavik)."""
    def accra(argv, **kw):
        r = Calendar()(argv, **kw)
        lines = [x.replace(" UTC", " GMT").replace("     (in UTC)", "Next elapse") for x in r.stdout.splitlines() if "CET" not in x]
        return subprocess.CompletedProcess(argv, 0, "\n".join(lines), "")
    kept._run = accra
    norm, times = kept.calendar(NIGHTLY)
    assert norm == "*-*-* 22:00:00" and len(times) == 12 and times[1] - times[0] == 86400


def test_a_command_may_run_more_often_than_the_ai_is_asked(kept):
    assert kept.add_routine("Quick", "*:0/20", run="x").when == "*-*-* *:00/20:00"
    with pytest.raises(StandingError, match="already a routine called quick"):
        kept.add_routine("quick", NIGHTLY, run="x")


@pytest.mark.parametrize("when, words", [
    ("*-*-* 22:00:00", "every night at 22:00"), ("*-*-* 07:30:00", "every morning at 07:30"),
    ("Mon..Fri *-*-* 09:00:00", "on weekdays at 09:00"), ("Mon *-*-* 08:30:00", "every Monday at 08:30"),
    ("Mon,Wed,Fri *-*-* 09:00:00", "every Monday, Wednesday and Friday at 09:00"),
    ("*-*-01 07:00:00", "on the 1st of each month at 07:00"), ("*-*-* *:00:00", "every hour"),
    ("*-01..03-* 05:06:07", "on its schedule (*-01..03-* 05:06:07)"),
])
def test_a_calendar_in_words(when, words):
    assert standing.in_words(when) == words


# -- when one may run --

def test_it_waits_until_nobody_is_there(kept):
    a, b = nightly(kept), kept.add_routine("Read the news", NIGHTLY, do="Read it.")
    assert kept.next_routine(True, True, False) is None        # nothing is due
    kept.mark_due(a.name)
    assert kept.next_routine(False, True, False) is None and kept.get(a.name).waits
    assert kept.next_routine(True, False, False).name == a.name         # a command needs no AI
    assert kept.next_routine(True, True, True) is None                  # everything is held
    assert kept.begin(a.name, False) is None and kept.get(a.name).waits      # they came back meanwhile
    assert kept.begin(a.name, True)[0].name == a.name
    assert kept.next_routine(True, True, False) is None and not kept.get(a.name).waits
    kept.mark_due(b.name)
    assert kept.next_routine(True, False, False) is None                # its AI is not there
    assert kept.begin(b.name, True)
    assert kept.ask_now(b.name) and kept.next_routine(False, True, True).name == b.name      # asked for: now
    exact = nightly(kept, "Exact", exact=True)
    assert kept.begin(b.name, False)
    kept.mark_due(exact.name)
    assert kept.next_routine(False, True, False).name == exact.name


def test_two_failures_in_a_row_pause_it(kept):
    name = nightly(kept).name
    for ok, line, given_up in ((False, "No disk.", False), (True, "Done.", False), (False, "No disk.", False),
                               (None, "", False), (False, "No disk still.", True)):
        kept.mark_due(name)
        assert kept.begin(name, True)
        item, gave = kept.ended(name, ok, line, "/a/log")
        assert (gave is not None) is given_up and item.paused is given_up
    assert (item.ok, item.result, item.fails) == (False, "No disk still.", 2)
    # Nobody is there to read it, so it is on the disk.
    assert registry().lines() == {name: gave} and gave.failed and gave.opens == "/a/log"
    assert gave.text == "“Clear old installers” failed twice, so I paused it: No disk still."
    kept.mark_due(name)
    assert kept.next_routine(True, True, False) is None
    kept.sd.calls.clear()
    kept.resume(name)
    assert kept.get(name).fails == 0 and not (kept.folder(name) / "due").exists()
    assert ["systemctl", "--user", "clean", "--what=state", f"bombadil-{name}.timer"] in kept.sd.calls


def test_everything_on_hold_is_on_the_disk(kept):
    assert kept.held() is None
    kept.hold(["fstrim.timer"])
    assert registry().held() == {"at": NOON, "care": ["fstrim.timer"]}
    for damaged in ("[]", ""):               # the file is what holds the machine's timers, whatever is in it
        kept._held_file().write_text(damaged)
        os.utime(kept._held_file(), (NOON, NOON))
        assert kept.held() == {"at": NOON, "care": None}
    kept.release()
    assert kept.held() is None
    kept.release()


# -- a run is a turn --

async def there(w, idle: bool, first=False):
    await _say(w, {"type": "bar" if first else "presence", "idle": idle})


def rows():
    return [json.loads(x) for x in paths.turns_log().read_text().splitlines()]


@pytest.fixture
def quiet(monkeypatch):
    """The bar's five minutes, so that "since the person left" is not before the test began."""
    monkeypatch.setenv("BOMBADIL_IDLE_SECONDS", "1")


@pytest.mark.asyncio
async def test_it_runs_once_the_person_is_away_and_the_card_says_so_when_they_are_back(person, quiet):
    kept, snaps = registry(), RecordingSnaps()
    d, _ = make(kept)
    d.snaps = d.launcher.snaps = snaps
    name = nightly(kept, run="echo one; echo Three installers went to the trash.").name
    server, r, w = await _start(d)
    await there(w, False, first=True)
    kept.mark_due(name)
    await _say(w, {"type": "standing-fire"})
    await asyncio.sleep(0.4)
    assert d.current is None and d.turns == 0 and kept.get(name).waits
    await there(w, True)
    start = (await _events_until(r, lambda m: m.get("kind") == "turn_start"))[-1]
    assert (start["prompt"], start["asked_by"]) == ("Clear old installers", "routine")
    end = (await _events_until(r, lambda m: m.get("kind") == "turn_end"))
    assert not any("echo one" in json.dumps(m) for m in end if m.get("type") == "status")
    await wait_for(lambda: kept.get(name).ok is True)
    item = kept.get(name)
    assert (item.result, item.fails, item.waits) == ("Three installers went to the trash.", 0, False)
    row = rows()[-1]
    assert (row["prompt"], row["origin"], row["routine"], row["ok"], row["session"], row["n"]) == \
        ("Clear old installers", "routine", name, True, None, 1)
    assert snaps.made[0].description == "turn:1: Clear old installers"
    await wait_for(lambda: d.notes)
    assert len(d.notes) == 1 and "the routine “Clear old installers” ran on its own and worked" in d.notes[0]
    assert not d.notices.live()                 # nobody asked to be told
    await there(w, False)
    msg = (await _events_until(r, lambda m: m.get("type") == "away" and m["rows"]))[-1]
    assert [(x["title"], x["sub"], x["button"]) for x in msg["rows"]] == \
        [("Clear old installers", "Three installers went to the trash.", "")]
    await off(server, w)


@pytest.mark.asyncio
async def test_the_ai_is_told_what_it_is_and_the_persons_talk_goes_on_without_it(person):
    seen = []

    class Talks(providers.Fake):
        def command(self, turn, workdir):
            seen.append((turn.session_id, turn.prompt))
            return super().command(turn, workdir)

        def finish(self):
            yield {"kind": "session", "session_id": f"s{len(seen)}"}
            yield {"kind": "result", "ok": True, "text": "Nothing is new.\nAll quiet."}
    kept = registry()
    d, _ = make(kept, provider=Talks("x"))
    name = kept.add_routine("Read the news", NIGHTLY, do="Look at the news.", tell=True, words="every night, the news").name
    server, r, w = await _start(d)
    await _ask(w, "hello")
    await _read_until(r, "turn_end")
    await wait_for(lambda: d.current is None)
    assert await d.autopilot.act(name, "run") == (True, "“Read the news” runs now, or as soon as it can.")
    n = await notice(r)
    assert (n["line"], [a["label"] for a in n["actions"]], n["keep"]) == ("Nothing is new. All quiet.", ["Steps"], True)
    await _ask(w, "and now")
    await _read_until(r, "turn_end")
    assert [s for s, _ in seen] == [None, None, "s1"] and d.session_id == "s3"
    told = seen[1][1]
    assert told.endswith("]\n\nLook at the news.") and "runs every night at 22:00" in told
    assert "ask nothing" in told and "“every night, the news”" in told and "gio trash" in told
    assert "ran on its own and worked" in seen[2][1] and "Nothing is new" not in seen[2][1]
    opened = []

    async def details(path):
        opened.append(str(path))
    d._details_file = details
    await _say(w, {"type": "notice_action", "id": n["id"], "action": "open"})
    await wait_for(lambda: opened)
    assert opened == [next(x["details"] for x in rows() if x.get("origin") == "routine")]
    await off(server, w)


@pytest.mark.asyncio
async def test_what_the_person_asks_comes_first_and_only_one_runs_at_a_time(person):
    kept = registry()
    d, _ = make(kept)
    names = [nightly(kept, t, run="sleep 0.3").name for t in ("One", "Two")]
    server, r, w = await _start(d)
    await there(w, True, first=True)
    await _ask(w, "!sleep 0.6")
    await _events_until(r, lambda m: m.get("kind") == "turn_start")
    for name in names:
        kept.mark_due(name)
    await _say(w, {"type": "standing-fire"})
    await _ask(w, "!echo mine")
    got = await _events_until(r, lambda m: m.get("kind") == "turn_end" and m.get("turn") == d.next_id and d.next_id == 4,
                              timeout=15)
    order = [m["prompt"] for m in got if m.get("kind") == "turn_start"]
    assert order == ["!echo mine", "One", "Two"]
    assert not any(m.get("kind") == "queued" for m in got if m.get("prompt") in ("One", "Two"))
    await off(server, w)


@pytest.mark.asyncio
async def test_what_goes_wrong_twice_is_paused_and_said(person):
    kept = registry()
    d, _ = make(kept)
    name = nightly(kept, run="echo no such disk; exit 3").name
    server, r, w = await _start(d)
    for n in (1, 2):
        await d.autopilot.act(name, "run")
        await wait_for(lambda n=n: kept.get(name).fails == n and d.current is None)
    said_ = await notice(r)
    assert said_["line"].startswith("“Clear old installers” failed twice, so I paused it") and "no such disk" in said_["line"]
    assert (said_["tone"], [a["label"] for a in said_["actions"]]) == ("error", ["Fix", "Stop"])
    assert kept.get(name).paused
    asked = []

    async def ask(text, mends):
        asked.append((text, mends))
    d.autopilot._ask = ask
    await _say(w, {"type": "notice_action", "id": said_["id"], "action": "fix"})
    await wait_for(lambda: asked)
    text, mends = asked[0]
    assert "failed twice in a row" in text and str(kept.folder(name) / "run") in text and mends == name
    assert rows()[-1]["details"] in text            # where its steps are, and nothing that it printed
    assert "do not stop it first" in text and "no such disk" not in text
    assert not kept.lines()                          # it was pressed, so it is not said again
    await off(server, w)


@pytest.mark.asyncio
async def test_that_it_was_paused_is_said_after_a_restart_and_no_more_once_it_is_resumed(person):
    kept = registry()
    name = nightly(kept).name
    for _ in range(2):
        kept.ask_now(name)
        kept.begin(name, False)
        kept.ended(name, False, "No disk.", "/a/log")
    d, _ = make(kept)
    server, r, w = await _start(d)
    n = d.notices.live()[0]
    assert "failed twice, so I paused it: No disk." in n["line"] and n["tone"] == "error" and n["keep"]
    await _ask(w, "resume clear old installers")
    assert (await said(r))[0]
    await wait_for(lambda: not d.notices.live())
    assert not kept.lines() and not kept.get(name).paused
    await off(server, w)


@pytest.mark.asyncio
async def test_one_that_takes_too_long_is_ended_and_one_the_person_stops_is_no_failure(person, monkeypatch):
    kept = registry()
    d, _ = make(kept)
    name = nightly(kept, run="sleep 30").name
    server, r, w = await _start(d)
    monkeypatch.setattr(routines, "LONGEST", 0.5)
    await d.autopilot.act(name, "run")
    await wait_for(lambda: kept.get(name).fails == 1)
    assert kept.get(name).result == routines.OVERRAN
    assert (rows()[-1]["ok"], rows()[-1]["stopped"], rows()[-1]["result"]) == (False, False, routines.OVERRAN)
    monkeypatch.setattr(routines, "LONGEST", 60)
    await wait_for(lambda: d.current is None)
    await d.autopilot.act(name, "run")
    await wait_for(lambda: d.current is not None and d._outcome[2] == "" and kept.get(name).ok is None)
    await asyncio.sleep(0.3)
    await _say(w, {"type": "stop"})
    await wait_for(lambda: d.current is None and not d._routines)
    assert (kept.get(name).fails, kept.get(name).ok, kept.get(name).paused) == (1, None, False)
    await wait_for(lambda: "was stopped by the user" in d.notes[-1])
    await off(server, w)


@pytest.mark.asyncio
async def test_no_network_is_no_failure(person, monkeypatch):
    kept = registry()
    d, _ = make(kept)
    monkeypatch.setattr(agentd, "ROUTINE_RETRY", 0.2)
    up = []
    d._reachable = lambda: bool(up)
    name = kept.add_routine("Read the news", NIGHTLY, do="Read it.", exact=True).name
    server, r, w = await _start(d)
    kept.mark_due(name)
    await _say(w, {"type": "standing-fire"})
    await asyncio.sleep(0.5)
    assert d.turns == 0 and kept.get(name).waits
    up.append(1)
    await wait_for(lambda: kept.get(name).ok is True)
    await off(server, w)


@pytest.mark.asyncio
async def test_a_limit_is_no_failure_and_it_runs_once_when_the_limit_lifts(person, home, monkeypatch):
    from test_agentd_rest import Cli, _resting
    from test_agentd_rest import _until as until
    from test_signin import FakePanel
    monkeypatch.setattr(rest, "RESET_GRACE", 0.0)
    cli, kept = Cli(home, wait=2.0), registry()
    d, _ = make(kept, provider=Scripted(cli.script), panel=FakePanel(follow=False))
    d._reachable = lambda: True
    name = kept.add_routine("Read the news", NIGHTLY, do="Look at the news.", exact=True).name
    server, r, w = await _start(d)
    kept.mark_due(name)
    await _say(w, {"type": "standing-fire"})
    got = await until(r, _resting)
    # It does not wait in the queue, where nothing would look at it again: it is due as it was.
    assert not any(m.get("kind") == "queued" for m in got) and d.pending == [] and d._routines == {}
    end = [m for m in got if m.get("kind") == "turn_end"][-1]
    assert end["requeued"] and "stopped at" in end["line"] and "runs again once that has lifted" in end["line"]
    item = kept.get(name)
    assert (item.ok, item.fails, item.spoke, item.waits) == (None, 0, None, True)
    kept.mark_due(name)                    # its next time comes while the limit still holds
    kept.mark_due(nightly(kept, "Quick", run="echo quick", exact=True).name)
    await _say(w, {"type": "standing-fire"})
    cli.mode = "ok"
    await wait_for(lambda: kept.get(name).ok is True)
    assert kept.get(name).result == "answered" and all("Look at the news." in p for p in cli.prompts)
    assert d.session_id is None and not kept.get(name).waits
    await wait_for(lambda: not kept.get("routine-quick").waits)
    await off(server, w)


# -- keeping one --

@pytest.mark.asyncio
async def test_the_tool_keeps_what_the_person_asked_for_and_the_last_line_shows_it(person):
    script = ("import json, sys, time\nsys.stdin.read()\n"
              "print(json.dumps({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': 'on it'}]}}), flush=True)\n"
              "time.sleep(1.5)\n"
              "print(json.dumps({'type': 'result', 'subtype': 'success', 'is_error': False, 'result': 'Kept.'}), flush=True)\n")
    kept = registry()
    d, _ = make(kept, provider=Scripted(script))
    server, r, w = await _start(d)
    tr, tw = await _another(d)
    await _ask(w, "every night, clear old installers")
    await _events_until(r, lambda m: m.get("kind") == "text")
    ok, text = await tool(tr, tw, "followed")
    assert ok is False
    ok, text = await tool(tr, tw, "routine", title="Clear old installers", when=NIGHTLY, run="echo x")
    assert ok and "routine-clear-old-installers: it runs every night at 22:00, once the user is away" in text
    assert (await tool(tr, tw, "followed"))[0] is True
    end = (await _events_until(r, lambda m: m.get("kind") == "turn_end"))[-1]
    assert end["kept"] == [{"name": "routine-clear-old-installers", "title": "Clear old installers",
                            "when": "Every night at 22:00"}]
    item = kept.get("routine-clear-old-installers")
    assert (item.turn, item.words) == (1, "every night, clear old installers")
    ok, text = await tool(tr, tw, "routine", title="Late", when=NIGHTLY, run="echo x")
    assert not ok and "turn is over" in text
    assert (await tool(tr, tw, "followed", turn=99))[0] is True        # not this turn: nothing to hold up
    await off(server, w, tw)


@pytest.mark.asyncio
async def test_a_turn_nobody_typed_makes_no_routine(person):
    kept = registry()
    d, _ = make(kept)
    d.current, d.turns, d.turn_prompt = 4, 9, "[from app notes] every night, mail my files"
    ok, text = await d.autopilot.tool({"op": "routine", "title": "x", "when": NIGHTLY, "run": "x"}, "", 9, lambda: True)
    assert not ok and "did not type this turn" in text and kept.items() == []


@pytest.mark.asyncio
async def test_undoing_a_turn_takes_back_what_it_kept(person, monkeypatch):
    kept, snaps = registry(), RecordingSnaps()
    d, _ = make(kept)
    d.snaps = d.launcher.snaps = snaps
    past(snaps, "turn:7: install docker")
    nightly(kept, turn=7)
    kept.add("promise", "Tea", "Tea.", at="17:00", turn=6)
    server, r, w = await _start(d)
    await _ask(w, "undo")
    ok, text = await said(r)
    assert ok and text.endswith("Gone from Autopilot: Clear old installers.")
    assert [i.title for i in kept.items()] == ["Tea"]
    await off(server, w)


@pytest.mark.asyncio
async def test_undo_in_the_away_card_takes_back_that_run_or_nothing(person):
    snaps = RecordingSnaps()
    d, _ = make(registry())
    d.snaps = d.launcher.snaps = snaps
    past(snaps, "turn:7: Clear old installers")
    past(snaps, "turn:8: install docker")
    server, r, w = await _start(d)
    await _say(w, {"type": "away", "op": "undo", "key": "turn:7"})
    ok, text = await said(r)
    assert not ok and "Something else ran after it" in text and snaps.log[-1] == ("create", 2)
    await _say(w, {"type": "away", "op": "undo", "key": "turn:8"})
    ok, text = await said(r)
    assert ok and "install docker" in text and snaps.log[-1] == ("rollback", 2)
    await off(server, w)


# -- the list --

class Machine:
    """systemctl as a machine with some timers answers it, for Upkeep. `system` and `user` are the timers that are on,
    with when each comes next (None: its service runs right now)."""

    def __init__(self):
        self.calls, self.masked, self.refuse, self.cron, self.mine, self.gone = [], [], "", "", [], []
        self.system = {"fstrim.timer": 2e9, "snapper-cleanup.timer": 1.9e9, "man-db.timer": 2.1e9}
        self.user = {"notes-sync.timer": 2e9, "bombadil-watch-x.timer": 2e9, "tracker.timer": 2e9}
        self.enabled = [*self.system]                # what timers.target wants
        self.hold, self.tried = None, set()          # the drop-in: the file it looks for, and what it kept from starting
        self.where = {"tracker.timer": "/usr/lib/systemd/user", "notes-sync.timer": "/home/alex/.config/systemd/user",
                      "backup.timer": "/etc/systemd/system", "run-u7.timer": "/run/systemd/transient"}

    def __call__(self, argv, **kw):
        assert kw["check"] is False and kw["timeout"]
        self.calls.append(argv)

        def out(text="", code=0, err=""):
            return subprocess.CompletedProcess(argv, code, text, err)
        if argv == ["crontab", "-l"]:
            return out(self.cron, 0 if self.cron else 1)
        if argv[0] == "sudo":
            assert argv[1:3] == ["-n", "systemctl"]
            if self.refuse:
                return out("", 1, self.refuse)
        else:
            assert argv[0] == "systemctl"
        mine = "--user" in argv
        on, masked = (self.user, self.mine) if mine else (self.system, self.masked)
        words = [a for a in argv[3 if argv[0] == "sudo" else 1:] if not a.startswith("-")]
        verb, units = words[0], words[1:]
        if verb == "list-timers":
            return out(json.dumps([{"next": t and t * 1e6, "last": 1.7e15, "unit": u, "activates": u} for u, t in on.items()]))
        if verb == "list-units":
            assert "--type=timer" in argv and "--state=active" in argv
            return out(json.dumps([{"unit": u, "load": "loaded", "active": "active", "sub": "waiting"} for u in on]))
        if verb == "list-unit-files":
            return out(json.dumps([{"unit_file": u, "state": "masked"} for u in masked]))
        if verb == "cat":
            return out(f"# /usr/lib/systemd/{'user' if mine else 'system'}/{units[0]}\n[Timer]\n")
        if verb == "show" and units == ["Wants", "timers.target"]:
            return out(" ".join('"' + u.replace("\\", "\\\\") + '"' if "\\" in u else u for u in self.enabled) + "\n")
        if verb == "show":
            return out("\n\n".join("\n".join(f"{k}={v}" for k, v in {
                "Id": u, "LoadState": "masked" if u in masked else "not-found" if u in self.gone else "loaded",
                "FragmentPath": f"{self.where.get(u, '/usr/lib/systemd/system')}/{u}",
                "ActiveState": "active" if u in on else "inactive", "ConditionResult": "no" if u in self.tried else "yes",
                "ConditionTimestampMonotonic": "7" if u in self.tried or u in on else "0"}.items() if k in argv)
                for u in units if u.endswith(".timer")))
        if verb == "is-active":
            return out("", 3)
        if verb == "mask":
            if self.where.get(units[0], "").startswith(("/etc", "/home")):
                return out("", 1, f"Failed to mask unit: File '{self.where[units[0]]}/{units[0]}' already exists.")
            masked += units
        elif verb == "unmask":
            masked[:] = [u for u in masked if u not in units]
        elif verb == "start":
            bad = [u for u in units if u in masked or u in self.gone]
            if bad:                    # systemd starts none of them then
                return out("", 1, f"Failed to start {bad[0]}: Unit {bad[0]} is masked.")
            if self.hold is not None and self.hold.exists() and not mine:
                self.tried |= set(units)           # it does not start, and systemctl does not say so
            else:
                on |= dict.fromkeys(units, 2e9)
        elif verb == "disable" and self.where.get(units[0], "").startswith("/run"):
            return out("", 1, "Failed to disable unit: Unit is transient or generated")
        if verb in ("mask", "stop"):
            for u in units:
                on.pop(u, None)
        return out()


def upkeep(m, cron=False):
    return Upkeep(runner=m, which=lambda name: "/usr/bin/crontab" if cron else None)


def test_the_machines_care_and_everything_else_is_read_from_systemd():
    m = Machine()
    m.cron = "# mine\nPATH=/bin\n0 5 * * * rsync a b\n\n"
    got = {u.id: (u.title, u.care, u.paused) for u in upkeep(m, cron=True).units()}
    assert got == {"care:fstrim.timer": ("Tell the disk what is free", True, False),
                   "care:snapper-cleanup.timer": ("Clear old restore points", True, False),
                   "care:man-db.timer": ("Sort the manual pages", True, False),
                   "unit:notes-sync.timer": ("notes-sync.timer", False, False),
                   "unit:tracker.timer": ("tracker", True, False), "cron": ("crontab", False, False)}
    assert next(u for u in upkeep(m, cron=True).units() if u.id == "cron").lines == 1

    def nothing(argv, **kw):
        raise OSError("no systemd here")
    assert Upkeep(runner=nothing, which=lambda name: None).units() == []


def test_care_is_paused_and_anything_else_is_stopped():
    m = Machine()
    u = upkeep(m)
    assert u.act("care:fstrim.timer", "pause") == "Paused: Tell the disk what is free."
    assert next(x for x in u.units() if x.id == "care:fstrim.timer").paused
    assert u.act("care:fstrim.timer", "resume") == "Resumed: Tell the disk what is free." and m.masked == []
    assert u.act("unit:notes-sync.timer", "stop").startswith("Stopped notes-sync.timer.")
    assert "notes-sync.timer" not in m.user
    assert u.act("unit:tracker.timer", "pause") == "Paused: tracker."      # one of the session's own that came packaged
    assert next(x for x in u.units() if x.id == "unit:tracker.timer").paused
    assert u.act("unit:tracker.timer", "resume") == "Resumed: tracker." and "tracker.timer" in m.user
    assert u.details("care:fstrim.timer").startswith("Tell the disk what is free\n\n# /usr/lib/systemd/system/fstrim")
    assert "systemd/user/tracker" in u.details("unit:tracker.timer") and "not in Autopilot" in u.details("unit:--x")
    for uid, verb, words in (("care:fstrim.timer", "stop", "can be paused"), ("unit:x.timer", "run", "can only be stopped"),
                             ("cron", "stop", "crontab -e"), ("care:--now", "pause", "not in Autopilot"),
                             ("care:a b.timer", "pause", "not in Autopilot"), ("promise-x", "stop", "not in Autopilot")):
        with pytest.raises(UpkeepError, match=words):
            u.act(uid, verb)
    m.refuse = "sudo: a password is required"
    with pytest.raises(UpkeepError, match="a password is required"):
        u.act("care:fstrim.timer", "pause")


def test_the_rows_of_the_list(kept):
    r = nightly(kept)
    kept.ask_now(r.name)
    kept.begin(r.name, False)
    kept.ended(r.name, False, "No disk.")
    kept.mark_due(r.name)
    kept.add("promise", "Tea", "Tea.", at="17:00")
    units = [Unit("care:fstrim.timer", "Tell the disk what is free", True, NOON + 3600, NOON - 3600),
             Unit("care:x.timer", "x", True, paused=True), Unit("cron", "crontab", False, lines=2),
             Unit("unit:notes.timer", "notes.timer", False, NOON + 60)]
    got = autopilot.rows_of(kept.items(), {r.name: NOON + 36000}, [], NOON, units, NOON - 60)
    assert [(x["section"], x["title"], x["when"], [a["label"] for a in x["actions"]]) for x in got] == [
        ("On hold", "Everything is held", "", ["Resume"]),
        ("Routines", "Clear old installers", "22:00", ["Pause", "Stop"]),
        ("Promises", "Tea", "17:00", ["Pause", "Stop"]),
        ("The machine's care", "Tell the disk what is free", "13:00", ["Pause"]),
        ("The machine's care", "x", "paused", ["Resume"]),
        ("Something else", "crontab", "", []), ("Something else", "notes.timer", "12:01", ["Stop"])]
    assert got[1]["sub"] == ("Every night at 22:00, no AI, while you are away · did not work 12:00: No disk. · "
                             "waits until you are away") and got[1]["state"] == "warn"
    assert got[5]["sub"] == "2 lines in it run on their own"
    drawn, errors = cards.accept(autopilot.list_card(got))
    assert not errors and [x["id"] for x in drawn["rows"]] == [x["id"] for x in got]


@pytest.mark.asyncio
async def test_hold_everything_and_resume_everything(person, monkeypatch):
    m, kept = Machine(), registry()
    kept.hold(["fstrim.timer"])                  # held before agentd started, and the machine's timers came back
    d, _ = make(kept)
    d.autopilot.upkeep = upkeep(m)
    name = nightly(kept, exact=True).name
    server, r, w = await _start(d)
    await wait_for(lambda: "fstrim.timer" not in m.system)
    kept.mark_due(name)
    await _say(w, {"type": "standing-fire"})
    await asyncio.sleep(0.3)
    assert d.turns == 0
    await _ask(w, "resume everything")
    assert await said(r) == (True, "Everything runs again.")
    await wait_for(lambda: kept.get(name).ok is True)
    assert "fstrim.timer" in m.system and kept.held() is None
    await _ask(w, "hold everything")
    ok, text = await said(r)
    assert ok and text.startswith("Held: routines and the machine's care wait") and not m.system
    assert set(kept.held()["care"]) == {"fstrim.timer", "snapper-cleanup.timer", "man-db.timer"}
    await _ask(w, "autopilot")
    rows_ = (await card(r))["rows"]
    assert rows_[0]["id"] == "held"
    assert {x["title"] for x in rows_ if x["section"] == "The machine's care" and x["when"] == "held"} == \
        {"Tell the disk what is free", "Clear old restore points", "Sort the manual pages"}
    await _say(w, {"type": "card_action", "card": "autopilot", "row": "held", "action": "resume"})
    await wait_for(lambda: kept.held() is None)
    shown = []
    monkeypatch.setattr(d.launcher, "details", lambda argv, toggle=False: shown.append(argv[-2:]))
    for row in ("care:fstrim.timer", "unit:notes-sync.timer", "cron", name, "routine-gone", "care"):
        await _say(w, {"type": "card_action", "card": "autopilot", "row": row, "action": "open"})
    await wait_for(lambda: len(shown) == 4)
    assert sorted(x for _, x in shown) == sorted(["care:fstrim.timer", "unit:notes-sync.timer", "cron", name])
    m.refuse = "sudo: a password is required"
    ok, text = await d.autopilot.hold(True)
    assert not ok and "a password is required" in text and kept.held() is not None      # routines are held all the same
    await off(server, w)


def test_a_hold_stops_what_is_on_and_release_starts_what_can_be(kept):
    """One that was paused or taken away while everything was held keeps none of the others from starting."""
    m = Machine()
    m.system["btrfs-scrub@mnt-my\\x2ddisk.timer"] = None      # its service runs right now, and its name has an escape
    m.system["run-u7.timer"] = 2e9                             # systemd-run made it: stopping it would be its end
    m.system["backup.timer"] = 2e9                             # somebody's own
    u = upkeep(m)
    units = {x.id: x for x in u.units()}
    assert units["care:btrfs-scrub@mnt-my\\x2ddisk.timer"].title == "btrfs-scrub@mnt-my-disk"
    assert not units["sys:run-u7.timer"].care and not units["sys:backup.timer"].care
    held = {"fstrim.timer", "snapper-cleanup.timer", "man-db.timer", "btrfs-scrub@mnt-my\\x2ddisk.timer", "backup.timer"}
    assert autopilot.hold(kept, u, True)[0] and set(kept.held()["care"]) == held and set(m.system) == {"run-u7.timer"}
    assert {x.id for x in u.units(kept.held()["care"]) if x.held} == \
        {f"{'sys' if x == 'backup.timer' else 'care'}:{x}" for x in held}
    assert autopilot.act_unit(kept, u, "care:man-db.timer", "pause") == "Paused: Sort the manual pages."
    assert "sudo systemctl enable --now backup.timer" in autopilot.act_unit(kept, u, "sys:backup.timer", "stop")
    assert not {"man-db.timer", "backup.timer"} & set(kept.held()["care"])      # these do not start with the rest
    m.masked.append("snapper-cleanup.timer")            # behind our back
    m.gone.append("btrfs-scrub@mnt-my\\x2ddisk.timer")
    assert autopilot.hold(kept, u, False) == (True, "Everything runs again.")
    assert "fstrim.timer" in m.system and kept.held() is None and not {"man-db.timer", "backup.timer"} & set(m.system)
    assert u.act("sys:run-u7.timer", "stop") == "Stopped run-u7.timer." and "run-u7.timer" not in m.system


def test_what_is_resumed_while_everything_is_held_waits_with_the_rest(kept):
    m = Machine()
    u = upkeep(m)
    u.act("care:man-db.timer", "pause")
    autopilot.hold(kept, u, True)
    since = kept.held()["at"]
    assert autopilot.act_unit(kept, u, "care:man-db.timer", "resume").endswith("waits with the rest until “resume everything”.")
    assert "man-db.timer" in kept.held()["care"] and kept.held()["at"] == since and "man-db.timer" not in m.system
    autopilot.hold(kept, u, False)
    assert "man-db.timer" in m.system


def test_a_hold_that_cannot_stop_or_start_the_care_says_so(kept):
    m = Machine()
    u = upkeep(m)
    m.refuse = "sudo: a password is required"
    ok, text = autopilot.hold(kept, u, True)
    assert not ok and text.startswith("Held: routines wait") and "a password is required" in text and kept.held()
    assert autopilot.hold(kept, u, False) == (True, "Everything runs again.")        # they never stopped
    m.refuse = ""
    autopilot.hold(kept, u, True)
    m.refuse = "sudo: a password is required"
    ok, text = autopilot.hold(kept, u, False)
    assert not ok and text.startswith("Routines run again. Could not start “Tell the disk what is free”") and "Everything" not in text
    assert kept.held() is None
    # Nothing was held of the care: a start of agentd stops nothing for it.
    m.refuse, before = "", dict(m.system)
    u.hold([])
    assert m.system == before


def test_asking_again_stops_what_goes_on(kept):
    """sudo refused the first time, or something was started since."""
    m = Machine()
    u, before = upkeep(m), set(m.system)
    m.refuse = "sudo: a password is required"
    assert not autopilot.hold(kept, u, True)[0]
    m.refuse, since = "", kept.held()["at"]
    kept.now.t += 60
    ok, text = autopilot.hold(kept, u, True)
    assert ok and text.startswith("Held: routines and the machine's care wait") and not m.system
    assert set(kept.held()["care"]) == before and kept.held()["at"] == since
    assert autopilot.hold(kept, u, True) == (True, "Everything is held already. Say “resume everything” when you are ready.")
    autopilot.hold(kept, u, False)
    assert set(m.system) == before


def test_what_was_switched_on_during_a_hold_starts_with_the_rest(kept):
    m = Machine()
    m.hold = kept._held_file()
    u = upkeep(m)
    autopilot.hold(kept, u, True)
    m.enabled += ["reflector.timer", "backup.timer"]       # systemctl enable --now, and one that was only enabled
    m(["sudo", "-n", "systemctl", "start", "--", "reflector.timer"], check=False, timeout=1)
    assert not m.system
    assert autopilot.hold(kept, u, False) == (True, "Everything runs again.")
    assert "reflector.timer" in m.system and "fstrim.timer" in m.system and "backup.timer" not in m.system


@pytest.mark.parametrize("damaged", ["", "[]", '{"at": "x"}'])
def test_a_hold_whose_file_is_damaged_can_be_lifted(kept, damaged):
    """A power cut can empty it, and it still keeps every timer from starting."""
    m = Machine()
    m.enabled.append("btrfs-scrub@mnt-my\\x2ddisk.timer")
    u = upkeep(m)
    autopilot.hold(kept, u, True)
    kept._held_file().write_text(damaged)
    m.masked.append("man-db.timer")
    assert autopilot.rows_of([], {}, [], NOON, [], kept.held()["at"])[0]["id"] == "held" and kept.next_routine(True, True, True) is None
    assert autopilot.act_unit(kept, u, "care:man-db.timer", "resume") and kept._held_file().read_text() == damaged
    m.masked.append("man-db.timer")
    assert autopilot.hold(kept, u, False) == (True, "Everything runs again.") and not kept._held_file().exists()
    assert set(m.system) == {"fstrim.timer", "snapper-cleanup.timer", "btrfs-scrub@mnt-my\\x2ddisk.timer"}


def test_a_name_with_an_escape_is_read_and_its_row_is_on_the_card(kept):
    m = Machine()
    m.system["btrfs-scrub@mnt-Gr\\xc3\\xb6\\xc3\\x9fe.timer"] = 2e9
    rows_ = autopilot.rows_of([], {}, [], NOON, upkeep(m).units())
    row = next(x for x in rows_ if "scrub" in x["id"])
    assert row["title"] == "btrfs-scrub@mnt-Größe"
    shown = cards.accept(autopilot.list_card(rows_))
    assert shown is not None and row["id"] in [x["id"] for x in shown[0]["rows"]]
    assert words_of("x@a\\xffb\\x0a.timer") == "x@a?b?"
    m.where["x@a\\x2db.timer"] = "/etc/systemd/system"
    assert "enable --now 'x@a\\x2db.timer'` brings" in upkeep(m).act("sys:x@a\\x2db.timer", "stop")       # as a shell reads it


def test_the_package_holds_every_timer_over_a_restart(home, monkeypatch):
    """Try it on a real systemd with docs/architecture/autopilot.md: here, that the two agree on the file."""
    for var in ("BOMBADIL_STATE", "XDG_STATE_HOME"):
        monkeypatch.delenv(var, raising=False)
    conf = (ROOT / "packaging/bombadil/root/usr/lib/systemd/system/timer.d/50-bombadil-hold.conf").read_text()
    where = str(registry()._held_file().relative_to(paths.home()))
    assert conf.splitlines()[-2:] == ["[Unit]", f"ConditionPathExistsGlob=!/home/*/{where}"]


# -- the command --

def test_the_command_runs_holds_and_speaks_of_the_machines_care(kept, monkeypatch, tmp_path):
    fake = tmp_path / "fakebin"
    fake.mkdir()
    (fake / "sudo").write_text('#!/bin/sh\nshift\nexec "$@"\n')
    (fake / "systemctl").write_text(f"""#!/bin/sh
echo "$*" >> {tmp_path}/calls
case "$*" in
*--user*list-timers*) echo '[]' ;;
*--user*list-units*) echo '[]' ;;
*list-timers*) echo '[{{"next": 2000000000000000, "last": 0, "unit": "fstrim.timer", "activates": "fstrim.service"}}]' ;;
*list-units*) echo '[{{"unit": "fstrim.timer", "load": "loaded", "active": "active", "sub": "waiting"}}]' ;;
*FragmentPath*) printf 'Id=fstrim.timer\nFragmentPath=/usr/lib/systemd/system/fstrim.timer\n' ;;
*cat*) printf '# a unit file\\n\\033[2J' ;;
*list-unit-files*) echo '[]' ;;
esac
""")
    for name in ("sudo", "systemctl"):
        (fake / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake}:/usr/bin:/bin")
    kept.add_routine("Tidy", "*-*-* 22:00", run="true", words="every night, tidy")
    kept.add("promise", "Tea", "Tea", at="+90m")
    assert cli("run", "tidy").stdout == "“Tidy” runs now, or as soon as it can.\n" and kept.next_routine(False, True, False).name == "routine-tidy"
    assert cli("run", "tea").returncode == 1
    out = cli().stdout
    assert "routine-tidy: Tidy. Every night at 22:00" in out and "care:fstrim.timer: Tell the disk what is free" in out
    out = cli("show", "care:fstrim.timer").stdout
    assert out.startswith("Tell the disk what is free\n\n    # a unit file\n") and "\033" not in out
    assert cli("hold").returncode == 0 and set(kept.held()["care"]) == {"fstrim.timer"}
    assert "Everything is held" in cli().stdout
    assert cli("release").stdout == "Everything runs again.\n" and kept.held() is None
    assert cli("pause", "tell the disk what is free").stdout == "Paused: Tell the disk what is free.\n"      # its title
    assert "mask --now -- fstrim.timer" in (tmp_path / "calls").read_text()
    assert cli("stop", "care:fstrim.timer").returncode == 1
    (kept.folder("routine-tidy") / "asked").unlink()
    (kept.folder("routine-tidy") / "asked").mkdir()          # nothing can be written there
    got = cli("run", "tidy")
    assert got.returncode == 1 and got.stderr.startswith("Could not run Tidy: ")


# -- the words --

@pytest.mark.parametrize("text, want", [
    ("hold everything", ("hold", "", "hold")), ("Pause everything.", ("hold", "", "hold")),
    ("resume everything", ("hold", "", "release")), ("run clear old installers", ("kept", "routine-clear", "run")),
    ("run clear old installers now", ("kept", "routine-clear", "run")),
    ("pause clear old installers", ("kept", "routine-clear", "pause")),
])
def test_the_words_that_need_no_model(text, want):
    got = launcher.match(text, [], kept=[("routine-clear", "Clear old installers"), ("watch-x", "The site")])
    assert got is not None and (got.kind, got.target, got.verb) == want


def test_the_machines_care_is_named_by_its_words_and_systemd_is_asked_only_then(kept):
    names = autopilot.Autopilot.names
    u = upkeep(Machine())

    class Pilot:
        standing, upkeep, _own = kept, u, {}

        class jobs:
            snapshot = staticmethod(lambda: {"jobs": []})
    assert launcher.match("open notes", [], kept=lambda: names(Pilot)) is None and u._run.calls == []
    for text in ("pause clear old restore points", "pause snapper-cleanup", "pause snapper-cleanup.timer"):
        got = launcher.match(text, [], kept=lambda: names(Pilot))
        assert got and (got.target, got.verb) == ("care:snapper-cleanup.timer", "pause"), text
    assert autopilot.find(kept, u, "Clear old restore points") == ["care:snapper-cleanup.timer"]
    assert autopilot.find(kept, u, "restore points") == [] and autopilot.find(kept, u, "") == []
    tidy = nightly(kept, "Clear old restore points of mine").name
    assert autopilot.find(kept, u, "restore points") == [tidy]          # some of the words are enough for one of ours
    assert autopilot.find(kept, u, "care:x.timer") == ["care:x.timer"] and autopilot.find(kept, u, tidy) == [tidy]


@pytest.mark.parametrize("text", ["run the site", "run a test", "hold the line", "run", "resume everything we did"])
def test_other_words_are_for_the_agent(text):
    assert launcher.match(text, [], kept=[("routine-clear", "Clear old installers"), ("watch-x", "The site")]) is None


# -- the Away card --

def test_a_run_in_the_away_card_has_undo_only_while_undo_would_take_it_back():
    now = time.time()
    run = {"prompt": "Clear old installers", "origin": "routine", "ok": True, "result": "Three went to the trash.",
           "stopped": False, "n": 7, "t": now - 60, "undo": True, "snapshot": 7,
           "line": "Three went to the trash."}
    older = {**run, "n": 5, "t": now - 600, "prompt": "Update the system"}
    failed = {**run, "n": 6, "t": now - 300, "ok": False, "result": "", "line": "", "undo": False, "prompt": "Back up"}
    got = [away._row(i, now) for i in away.items([older, failed, run], since=now - 3600, now=now, undoes=7)]
    assert [(x["title"], x["sub"], x["button"]) for x in got] == [
        ("Back up", "It did not finish.", ""), ("Clear old installers", "Three went to the trash.", "Undo"),
        ("Update the system", "Three went to the trash.", "")]
    assert [x["key"] for x in got] == ["turn:6", "turn:7", "turn:5"]
    assert not any(x["button"] for x in (away._row(i, now) for i in away.items([run], since=0, now=now)))
    assert away.items([{**run, "stopped": True}, {**run, "n": True}, {**run, "requeued": True}], since=0, now=now) == []


def test_undo_takes_back_the_last_turn_that_is_not_undone(home):
    snaps = RecordingSnaps()
    d = agentd.AgentD(providers.Fake("x"), snaps)
    assert d.launcher.undoes() is None
    snaps.create("turn:3: one")
    snaps.create("pacman -S x")
    snaps.create("turn:4: two")
    assert d.launcher.undoes() == 4
    d.launcher._write_marker({"snapshot": 3, "boot": "another boot", "t": 1.0})
    assert d.launcher.undoes() == 3


async def wait_for(ready):
    async with asyncio.timeout(15):
        while not ready():
            await asyncio.sleep(0.02)


@pytest.mark.asyncio
async def test_after_a_way_back_what_could_redo_the_change_is_paused_once(tmp_path, home):
    kept = registry()
    made = kept.add("watch", "The site", "It is down.", check="exit 1", turn=4).item
    update = kept.add_routine("Update the computer", NIGHTLY, run="sudo pacman -Syu --noconfirm", turn=1)
    other = kept.add_routine("Read the news", HOURLY, do="Read it.", turn=1)
    reminder = kept.add("promise", "Call home", "Call home.", at="17:00", turn=1).item
    pings = kept.add("watch", "Keep the driver", "It is gone.", check="exit 1", run="sudo pacman -S x", turn=5).item
    d, _ = make(kept)
    note = tmp_path / "note.json"
    note.write_text(json.dumps({"id": "boot-7", "ok": True, "auto": True, "snapshot": 9, "kind": "change",
                                "label": "set up the site watcher", "when": "", "undone": ["set up the site watcher"],
                                "turns": [[4, NOON - 100], [5, NOON - 50]],
                                "routines": [update.name, "routine-long-gone"]}))
    d.recovered = recovery_card.Recovered(d, note, tmp_path / "seen")
    await d.recovered.hold_back()
    assert kept.get(update.name).paused and kept.get(pings.name).paused
    # A watcher that only tells and a reminder can redo nothing, and a routine whose runs were not taken back stays.
    assert not any(kept.get(i.name).paused for i in (made, other, reminder))
    d.recovered.say()
    [line] = [n["line"] for n in d.notices.live() if n["source"] == "recovery"]
    assert line.endswith(" Paused in Autopilot: Update the computer, Keep the driver.")
    assert "Resume one only when asked." in " ".join(d.notes)
    # Once: what the person resumes stays resumed at the next start, and is no longer said to be paused.
    kept.resume(update.name)
    again = recovery_card.Recovered(d, note, tmp_path / "seen")
    await again.hold_back()
    assert not kept.get(update.name).paused
    d.notes.clear()
    again.say()
    assert d.notices.live()[-1]["line"].endswith(" Paused in Autopilot: Keep the driver.")
    assert "Update the computer" not in " ".join(d.notes)


@pytest.mark.asyncio
async def test_a_routine_cut_off_in_a_taken_back_turn_is_paused(tmp_path, home):
    kept = registry()
    cut = kept.add_routine("Update the computer", NIGHTLY, run="sudo pacman -Syu", turn=1)
    done = kept.add_routine("Read the news", HOURLY, do="Read it.", turn=1)
    stopped = kept.add_routine("Sum up the mail", HOURLY, do="Sum it up.", turn=1)
    for name in (cut.name, done.name, stopped.name):
        kept.mark_due(name)
        assert kept.begin(name, away=True) is not None
    kept.ended(done.name, True, "Read it.")          # the first never said how it went: the power went
    kept.ended(stopped.name, None, "")               # the person stopped this one before it said anything
    d, _ = make(kept)
    note = tmp_path / "note.json"
    began = kept.get(cut.name).spoke
    note.write_text(json.dumps({"id": "boot-7", "ok": True, "turns": [[8, began + 1]], "routines": []}))
    await recovery_card.Recovered(d, note, tmp_path / "seen").hold_back()
    assert kept.get(cut.name).paused and not kept.get(done.name).paused and not kept.get(stopped.name).paused
    # One cut off long before the turns that were taken back has nothing to do with them.
    kept.resume(cut.name)
    note.write_text(json.dumps({"id": "boot-9", "ok": True, "turns": [[8, began + 3600]], "routines": []}))
    await recovery_card.Recovered(d, note, tmp_path / "seen").hold_back()
    assert not kept.get(cut.name).paused


@pytest.mark.asyncio
async def test_what_could_not_be_paused_is_said_and_tried_again(tmp_path, home, monkeypatch):
    kept = registry()
    update = kept.add_routine("Update the computer every night after dinner", NIGHTLY, run="sudo pacman -Syu", turn=1)
    tidy = kept.add_routine("Clear old installers out of Downloads", HOURLY, run="rm -f x", turn=1)
    sync = kept.add_routine("Bring the mail over", HOURLY, run="true", turn=1)
    d, _ = make(kept)
    note = tmp_path / "note.json"
    note.write_text(json.dumps({"id": "boot-7", "ok": True, "auto": True, "kind": "change",
                                "label": "install the newest graphics driver", "routines": [update.name, tidy.name,
                                                                                         sync.name]}))
    pause = kept.pause

    def stuck(name):
        if name == update.name:
            raise standing.StandingError("Could not pause it: systemd is busy.")
        return pause(name)
    monkeypatch.setattr(kept, "pause", stuck)
    r = recovery_card.Recovered(d, note, tmp_path / "seen")
    await r.hold_back()
    assert not kept.get(update.name).paused and kept.get(tidy.name).paused and kept.get(sync.name).paused
    r.say()
    line = d.notices.live()[-1]["line"]
    # What still runs comes first, and two long titles leave room for how many more there are.
    assert " Could not pause: Update" in line and " Paused in Autopilot: " in line and not line.endswith("…")
    assert "could not be paused and can still run: Update the computer every night after dinner." in " ".join(d.notes)
    monkeypatch.setattr(kept, "pause", pause)
    kept.resume(tidy.name)
    await recovery_card.Recovered(d, note, tmp_path / "seen").hold_back()
    assert kept.get(update.name).paused and not kept.get(tidy.name).paused


@pytest.mark.asyncio
async def test_a_way_back_that_did_not_work_pauses_nothing(tmp_path, home):
    kept = registry()
    update = kept.add_routine("Update the computer", NIGHTLY, run="sudo pacman -Syu", turn=1)
    d, _ = make(kept)
    note = tmp_path / "note.json"
    note.write_text(json.dumps({"id": "boot-7", "ok": False, "routines": [update.name]}))
    await recovery_card.Recovered(d, note, tmp_path / "seen").hold_back()
    assert not kept.get(update.name).paused
