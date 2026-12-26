"""Autopilot through a real agentd: what is said when something comes true, the list and its buttons, the words that
need no model, and the agent's tools. systemd is the stand-in of test_standing.py."""

import asyncio
import json
import socket
import subprocess
import sys
from pathlib import Path

import pytest
from test_agentd import (
    DESK_TURN,
    Scripted,
    _ask,
    _client,
    _events_until,
    _in_a_turn,
    _say,
    _silent,
    _start,
    _stop,
)
from test_standing import NOON, Clock, Systemd, look, old, told

from bombadil import agentd, apps, autopilot, cards, launcher, paths, procs, providers, standing
from bombadil.jobs import JobError, Jobs
from bombadil.standing import Item, Standing

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def nothing_of_the_real_home(home):
    return home


@pytest.fixture
def person(monkeypatch):
    monkeypatch.setattr(procs, "cgroup_of", lambda pid: None)


@pytest.fixture
def agent(monkeypatch):
    monkeypatch.setattr(procs, "cgroup_of", lambda pid: Path("/sys/fs/cgroup/user.slice/bombadil-turn-1-2-3.scope"))


def registry():
    return Standing(runner=Systemd(), clock_=Clock())


def make(kept=None, provider=None, **kw):
    kept = kept or registry()
    d = agentd.AgentD(provider or providers.Fake("x"), agentd._NoSnapshots(), standing=kept,
                      stopper=procs.Stopper(grace=1.0), **kw)
    return d, kept


async def fired(kept, name):
    """The unit's ExecStart, without the process."""
    assert await asyncio.to_thread(kept.mark_due, name)


async def notice(r, line=None):
    return (await _events_until(r, lambda m: m.get("type") == "notice" and (line is None or line in m["line"])))[-1]


async def card(r):
    return (await _events_until(r, lambda m: m.get("type") == "card" and m["card"].get("id") == "autopilot"))[-1]["card"]


async def said(r):
    got = await _events_until(r, lambda m: m.get("kind") == "local" and m.get("phase") == "done")
    return got[-1]["ok"], got[-1]["text"]


async def tool(r, w, op, turn=1, **args):
    await _say(w, {"type": "standing-tool", "id": "a", "turn": turn, "op": op, **args})
    got = (await _events_until(r, lambda m: m.get("type") == "standing-result"))[-1]
    assert got["id"] == "a"
    return got["ok"], got["text"]


async def off(server, *writers):
    for w in writers:
        w.close()
    server.cancel()
    await asyncio.gather(server, return_exceptions=True)


# -- what is said --

@pytest.mark.asyncio
async def test_a_promise_is_said_once_and_stays_until_it_is_put_away(person):
    d, kept = make()
    kept.add("promise", "The ISO is done", "The ISO is there.", at="17:00", turn=3)
    server, r, w = await _start(d)
    kept.now.t = kept.get("promise-the-iso-is-done").due
    await fired(kept, "promise-the-iso-is-done")
    await _say(w, {"type": "standing-fire"})
    n = await notice(r)
    assert (n["source"], n["line"], n["tone"], n["ttl"], n["actions"]) == \
        ("autopilot", "The ISO is there.", "done", 0, [])
    assert kept.items() == []
    await _say(w, {"type": "standing-fire"})     # a second word for the same thing finds nothing
    r2, w2 = await _client(d.socket_path)        # a bar that connects later is told
    assert (await notice(r2))["line"] == "The ISO is there."
    assert list(kept.lines()) == ["promise-the-iso-is-done"]
    await _say(w, {"type": "notice_dismiss", "id": n["id"]})
    await _events_until(r, lambda m: m.get("type") == "notice_end")
    assert kept.lines() == {}
    # The agent hears that it was said, and never what a check printed.
    assert d.notes == ["the promise “The ISO is done” came true and the user was told"]
    row = json.loads(paths.turns_log().read_text().splitlines()[-1])
    assert (row["kind"], row["action"], row["target"], row["result"], row["made_by"]) == \
        ("local", "promise", "The ISO is done", "The ISO is there.", 3)
    await off(server, w, w2)


@pytest.mark.asyncio
async def test_what_came_true_while_agentd_was_away_is_said_when_it_starts(person):
    kept = registry()
    kept.add("promise", "Call home", "Call home.", at="17:00")
    kept.keep_line(told("promise", "Tea", "Tea is ready."))    # said before the restart, and nobody saw it
    kept.now.t = kept.get("promise-call-home").due + 7200
    await fired(kept, "promise-call-home")
    d, _ = make(kept)
    server, _, w = await _start(d)
    await _until(lambda: len(d.notices) == 2)
    assert [n["line"] for n in d.notices.live()] == ["From 12:00: Tea is ready.", "Late, this was for 17:00: Call home."]
    assert d.notices.live()[0]["at"] == NOON and all(n["keep"] for n in d.notices.live())
    # And again after another restart, both, until they are put away.
    again, _ = make(kept)
    await again.autopilot.start()
    assert len(again.notices) == 2
    await off(server, w)


@pytest.mark.asyncio
async def test_a_promise_whose_timer_never_fired_is_said_all_the_same(person):
    """systemd does not catch up with a time it has no record of waiting for (a home folder copied to a new disk)."""
    kept = registry()
    for title, at in (("Call home", "17:00"), ("Paused", "17:00"), ("Not yet", "23:00")):
        kept.add("promise", title, f"{title}.", at=at)
    kept.pause("promise-paused")
    kept.now.t = kept.get("promise-call-home").due + 3600
    d, _ = make(kept)
    server, _, w = await _start(d)
    await _until(lambda: len(d.notices) == 1)
    assert [n["line"] for n in d.notices.live()] == ["Late, this was for 17:00: Call home."]
    assert {i.name for i in kept.items()} == {"promise-paused", "promise-not-yet"}
    await off(server, w)


async def _until(pred, timeout=5.0):
    for _ in range(int(timeout / 0.02)):
        if pred():
            return
        await asyncio.sleep(0.02)
    raise AssertionError("gave up waiting")


@pytest.mark.asyncio
async def test_a_watcher_has_one_line_opens_what_it_found_and_can_be_stopped_there(person, monkeypatch):
    d, kept = make()
    opened = []
    monkeypatch.setattr(d.launcher, "open_thing", lambda kind, value: (opened.append((kind, value)), (True, "Opened."))[1])
    folder = paths.home() / "Downloads"
    folder.mkdir()
    kept.add("watch", "New files", "{out} landed in Downloads", path=str(folder))
    server, r, w = await _start(d)
    lines = []
    for name in ("a.pdf", "b.pdf"):
        old(folder / name)
        assert await asyncio.to_thread(look, kept, "watch-new-files")
        await _say(w, {"type": "standing-fire"})
        lines.append(await notice(r, name))
    assert lines[0]["id"] == lines[1]["id"] and len(d.notices) == 1       # it takes its own place
    assert lines[1]["line"] == "b.pdf landed in Downloads · 2 times since 12:00"
    assert [a["label"] for a in lines[1]["actions"]] == ["Open", "Stop watching"]
    await _say(w, {"type": "notice_action", "id": lines[1]["id"], "action": "open"})
    await _events_until(r, lambda m: m.get("type") == "notice_end")
    assert opened == [("path", str(folder))]         # two of them: the folder they are in
    assert kept.lines() == {} and kept.get("watch-new-files") is not None
    old(folder / "c.pdf")
    assert await asyncio.to_thread(look, kept, "watch-new-files")
    await _say(w, {"type": "standing-fire"})
    n = await notice(r, "c.pdf")
    await _say(w, {"type": "notice_action", "id": n["id"], "action": "stop"})
    assert n["line"] == "c.pdf landed in Downloads"  # the other two were put away
    assert await said(r) == (True, "Stopped watching: New files.")
    assert kept.items() == [] and len(d.notices) == 0 and kept.lines() == {}
    await off(server, w)


@pytest.mark.asyncio
async def test_a_command_starts_as_a_job_with_what_was_found(person):
    d, kept = make()
    started = []

    def start(title, command="", *a, **kw):
        started.append((title, command, kw["out"]))
        return {"id": "abcd"}
    d.jobs.start = start
    kept.add("watch", "Unpack zips", "Unpacking {out}", check="exit 1", run='unzip "$OUT"')
    (kept.folder("watch-unpack-zips") / "check").write_text("#!/bin/sh\necho \"it's; rm -rf.zip\"\n")
    assert await asyncio.to_thread(look, kept, "watch-unpack-zips")
    await d.autopilot.fire()
    assert started == [("Unpack zips", 'unzip "$OUT"', "it's; rm -rf.zip")]


@pytest.mark.asyncio
async def test_a_command_of_several_lines_is_kept_whole(person):
    d, kept = make()
    started = []
    d.jobs.start = lambda title, command="", *a, **kw: started.append(command)
    kept.add("promise", "Two steps", "Going", at="17:00", run="cd /tmp\nls '%h' $HOME\n")
    await fired(kept, "promise-two-steps")
    await d.autopilot.fire()
    assert started == ["cd /tmp\nls '%h' $HOME\n"]


@pytest.mark.asyncio
async def test_a_check_that_broke_says_so_and_fix_asks_the_agent(person):
    d, kept = make(provider=Scripted(DESK_TURN))
    kept.add("watch", "The site", "It is down", check="exit 1")
    folder = kept.folder("watch-the-site")
    (folder / "broken").write_text("curl: no such host\n")
    server, r, w = await _start(d)
    await fired(kept, "watch-the-site")
    await _say(w, {"type": "standing-fire"})
    n = await notice(r)
    assert (n["line"], n["tone"]) == ("I cannot check “The site”: curl: no such host", "error")
    assert [a["label"] for a in n["actions"]] == ["Fix", "Stop"]
    await _say(w, {"type": "notice_action", "id": n["id"], "action": "fix"})
    start = (await _events_until(r, lambda m: m.get("kind") == "turn_start"))[-1]
    # agentd's own words, not the person's: they open no gate, and what the check said is not among them.
    assert start["asked_by"] == "autopilot" and str(folder) in start["prompt"] and "curl" not in start["prompt"]
    assert d.turn_prompt is None
    await _stop(r, w, server)


@pytest.mark.asyncio
async def test_new_mail_does_not_push_a_promise_off(person):
    d, kept = make()
    d.autopilot._post("promise-x", kept.keep_line(told("promise", "X", "What you asked for")))
    for n in range(6):
        d.notices.post("mail", f"mail {n}")
    assert [n["line"] for n in d.notices.live()] == ["What you asked for", "mail 3", "mail 4", "mail 5"]


@pytest.mark.asyncio
async def test_more_lines_than_there_are_places_and_none_is_lost(person):
    """Six promises and a watcher come true, nobody is there, mail comes, agentd restarts: every one of them is said."""
    d, kept = make()
    for n in range(6):
        kept.now.t = NOON + n
        d.autopilot._post(f"promise-p{n}", kept.keep_line(told("promise", f"P{n}", f"Line {n}", at=NOON + n)))
    live = [n["line"] for n in d.notices.live()]
    assert live == ["Line 2", "Line 3", "Line 4", "Line 5"] and len(kept.lines()) == 6
    d.notices.post("mail", "New mail")
    assert len(kept.lines()) == 6                        # mail had a place made for it, and nothing was lost for that
    again, _ = make(kept)                                # a restart: the newest four, the rest behind them
    await again.autopilot.start()
    seen = []
    while len(again.notices):
        n = max(again.notices.live(), key=lambda n: n["at"])         # the one the pill shows
        seen.append(n["line"])
        again.notices.dismiss(n["id"])
    assert seen == [f"Line {n}" for n in (5, 4, 3, 2, 1, 0)] and kept.lines() == {}


@pytest.mark.asyncio
async def test_stopping_a_watcher_drops_its_line_and_the_next_one_takes_the_place(person):
    d, kept = make()
    kept.add("watch", "W", "x", check="exit 1")
    for n in range(5):
        d.autopilot._post(f"promise-p{n}", kept.keep_line(told("promise", f"P{n}", f"Line {n}", at=NOON + n)))
    d.autopilot._post("watch-w", kept.keep_line(told("watch", "W", "It is so", at=NOON + 9)))
    await d.autopilot.act("watch-w", "stop")
    assert "watch-w" not in kept.lines()
    assert {n["line"] for n in d.notices.live()} == {"Line 1", "Line 2", "Line 3", "Line 4"}


# -- Bombadil's own watchers --

@pytest.mark.asyncio
async def test_an_own_watcher_is_a_function_with_times(person):
    d, kept = make()
    heard = []

    async def fire(due, late):
        heard.append((due, late))
    d.autopilot.own("meetings", "Meeting lines", fire, note="before each meeting, no AI")
    await d.autopilot.schedule("meetings", [NOON + 60, NOON + 120])
    kept.now.t = NOON + 125                              # the lid was closed: both have gone by
    await fired(kept, "watch-meetings")
    await d.autopilot.fire()
    assert heard == [(NOON + 60, 65.0), (NOON + 120, 5.0)]
    assert d.autopilot.names() == [("watch-meetings", "Meeting lines")]
    await d.autopilot.fire()
    assert len(heard) == 2 and len(d.notices) == 0       # what to say is its own business


@pytest.mark.asyncio
async def test_an_own_watcher_that_breaks_does_not_stop_the_others(person, capsys):
    d, kept = make()

    async def fire(due, late):
        raise RuntimeError("no calendar")
    d.autopilot.own("meetings", "Meeting lines", fire)
    await d.autopilot.schedule("meetings", [NOON + 60])
    kept.add("promise", "Tea", "Tea.", at="+1m")
    kept.now.t = NOON + 61
    await fired(kept, "watch-meetings")
    await fired(kept, "promise-tea")
    await d.autopilot.fire()
    assert [n["line"] for n in d.notices.live()] == ["Tea."]
    assert "no calendar" in capsys.readouterr().err


@pytest.mark.asyncio
async def test_an_own_watcher_nobody_declares_any_more_is_not_shown_and_says_nothing(person):
    kept = registry()
    kept.schedule(kept.own("old", "Something from last year"), [NOON + 60])
    d, _ = make(kept)
    kept.now.t = NOON + 61
    await fired(kept, "watch-old")
    await d.autopilot.fire()
    assert d.autopilot.names() == [] and len(d.notices) == 0 and kept.due() == []


@pytest.mark.asyncio
async def test_an_own_watcher_is_in_the_list_while_it_waits_for_something(person):
    d, kept = make()

    async def fire(due, late):
        pass
    d.autopilot.own("meetings", "Meeting lines", fire)
    await d.autopilot.schedule("meetings", [])
    assert d.autopilot.names() == [] and kept.items() == []          # nothing to wait for: no unit was made for it
    await d.autopilot.schedule("meetings", [NOON + 60])
    assert d.autopilot.names() == [("watch-meetings", "Meeting lines")] and len(d.autopilot._rows()) == 1
    assert [r["title"] for r in d.autopilot.running()] == ["Meeting lines"]     # what the holding card lists
    await d.autopilot.schedule("meetings", [])
    assert d.autopilot.names() == [] and d.autopilot._rows() == [] and d.autopilot.running() == []
    kept.pause("watch-meetings")                                     # what is paused is shown, or nobody could resume it
    assert d.autopilot.names() == [("watch-meetings", "Meeting lines")] and len(d.autopilot._rows()) == 1


@pytest.mark.asyncio
async def test_a_watcher_of_the_persons_called_meetings_leaves_the_meeting_lines_alone(person):
    d, kept = make()                                                 # agentd declares its own when it is made
    kept.add("watch", "Meetings", "A new one.", check="exit 1")
    systemd = kept._run
    systemd.refuse["enable"] = "Connection timed out"                # a busy sign-in: systemd does not answer once
    with pytest.raises(standing.StandingError):
        await d.autopilot.schedule("meetings", [NOON + 60])
    systemd.refuse.clear()
    await d.autopilot.schedule("meetings", [NOON + 60])
    assert d.autopilot.names() == [("watch-meetings-2", "Meetings"), ("watch-meetings", "Meeting lines")]
    assert systemd.enabled == {"bombadil-watch-meetings-2.timer", "bombadil-watch-meetings.timer"}


# -- the list --

def rows(kept, jobs=(), nexts=None):
    return autopilot.rows_of(kept.items(), nexts or {}, jobs, kept.now())


def test_the_list_says_what_each_is_and_when():
    kept = registry()
    kept.add("promise", "Later", "x", check="exit 1", every=120)
    kept.add("promise", "Call home", "x", at="17:00")
    kept.add("watch", "The site", "x", check="exit 1", every=7200)
    kept.schedule(kept.own("meetings", "Meeting lines", "before each meeting, no AI"), [NOON + 60])
    kept.pause("watch-meetings")
    (kept.folder("watch-the-site") / "fails").write_text(f"4 {int(NOON) - 3600}\n")
    job = {"id": "abc1", "title": "Ubuntu ISO", "kind": "job", "state": "running", "started": NOON - 200, "pct": 41.6}
    timer = {"id": "abc2", "title": "Timer, 10 min", "kind": "timer", "state": "running", "started": NOON,
             "deadline": NOON + 540, "pct": None}
    gone = {"id": "abc3", "title": "Old", "kind": "job", "state": "done", "started": NOON, "pct": None}
    got = rows(kept, [job, timer, gone], {"watch-the-site": NOON + 5400, "watch-meetings": NOON + 60})
    assert [(r["section"], r["title"], r["sub"], r["when"], r["state"], [a["label"] for a in r["actions"]]) for r in got] == [
        ("Promises", "Call home", "Tells you once, no AI", "17:00", "active", ["Pause", "Stop"]),
        ("Promises", "Later", "Looks every 2 min and tells you once, no AI", "", "active", ["Pause", "Stop"]),
        ("Watching", "The site", "Looks every 2 h, no AI · has not managed to look since 11:00", "13:30", "warn",
         ["Pause", "Stop"]),
        ("Watching", "Meeting lines", "Before each meeting, no AI", "paused", "gone", ["Resume"]),
        ("Running now", "Ubuntu ISO", "Running 3 min · 42%", "", "active", ["Stop"]),
        ("Running now", "Timer, 10 min", "9 min left", "", "active", ["Stop"]),
    ]
    shown, errors = cards.accept(autopilot.list_card(got))
    assert errors == [] and shown["via"] == "This computer"
    assert shown["text"].splitlines()[:3] == ["Autopilot", "Promises:", "Call home (Tells you once, no AI), 17:00: Pause, Stop"]
    assert "[cannot look]" in shown["text"] and "not connected" not in shown["text"] and "in use" not in shown["text"]
    assert "- promise-call-home: Call home. Tells you once, no AI · 17:00" in autopilot.as_text(got)
    assert autopilot.as_text([]).startswith("Nothing runs on its own")


def test_a_long_list_fits_the_card_and_says_how_much_is_left_out():
    many = [autopilot.item_row(Item("watch", f"w{n}", f"W {n}", every=60), None, NOON) for n in range(50)]
    card_ = autopilot.list_card(many)
    shown, errors = cards.accept(card_)
    assert errors == [] and len(shown["rows"]) == cards.MAX_AUTOPILOT_ROWS == autopilot.MAX_ROWS
    assert "40 of 50" in shown["say"]


@pytest.mark.asyncio
async def test_the_word_shows_the_list_and_its_buttons_work_without_a_model(person, monkeypatch):
    d, kept = make()
    kept.add("watch", "The site", "x", check="exit 1", words="tell me when the site goes down")
    server, r, w = await _start(d)
    await _ask(w, "What are you watching?")
    c = await card(r)
    assert [x["title"] for x in c["rows"]] == ["The site"]
    assert await said(r) == (True, "1 thing runs on its own.")
    for action, state, text in (("pause", "gone", "Paused: The site."), ("resume", "active", "Resumed: The site.")):
        await _say(w, {"type": "card_action", "card": "autopilot", "row": "watch-the-site", "action": action})
        assert await said(r) == (True, text)
        drawn = (await _events_until(r, lambda m: m.get("type") == "card"))[-1]
        assert drawn["refresh"] and drawn["card"]["rows"][0]["state"] == state          # drawn again where it stands
    shown = []
    monkeypatch.setattr(d.launcher, "details", lambda argv, toggle=False: shown.append(argv[1:]))
    await _say(w, {"type": "card_action", "card": "autopilot", "row": "watch-the-site", "action": "open"})
    await _until(lambda: shown)
    assert shown == [["autopilot", "show", "watch-the-site"]]
    await _say(w, {"type": "card_action", "card": "autopilot", "row": "watch-the-site", "action": "stop"})
    assert await said(r) == (True, "Stopped watching: The site.")
    assert (await card(r))["rows"] == [] and kept.items() == []
    await _say(w, {"type": "card_action", "card": "autopilot", "row": "watch-the-site", "action": "stop"})
    assert await said(r) == (False, "That is not in Autopilot any more.")
    assert d.turns == 0
    await off(server, w)


@pytest.mark.asyncio
async def test_a_card_put_away_while_its_rows_are_read_stays_away(person):
    d, _ = make()
    drawn = []

    async def card_(c, refresh=False):
        drawn.append(refresh)
        d._open_card = c
        return True
    d.autopilot._card = card_
    await d.autopilot.show()
    rows = d.autopilot._rows

    def slow():
        d._open_card = None
        return rows()
    d.autopilot._rows = slow
    await d.autopilot.refresh()
    assert drawn == [False] and d._open_card is None


@pytest.mark.asyncio
async def test_a_job_that_starts_or_ends_changes_the_open_list(person):
    d, _ = make()
    jobs_ = []
    d.jobs.snapshot = lambda: {"type": "jobs", "jobs": list(jobs_)}
    server, r, w = await _start(d)
    await _ask(w, "autopilot")
    assert (await card(r))["rows"] == []
    jobs_.append({"id": "abc1", "title": "Ubuntu ISO", "kind": "job", "state": "running", "started": NOON, "pct": None})
    d._jobs_soon()
    assert [x["title"] for x in (await card(r))["rows"]] == ["Ubuntu ISO"]
    await off(server, w)


@pytest.mark.asyncio
async def test_the_buttons_are_the_persons(agent):
    d, kept = make()
    kept.add("watch", "The site", "x", check="exit 1")
    server, r, w = await _start(d)
    await _say(w, {"type": "card_action", "card": "autopilot", "row": "watch-the-site", "action": "stop"})
    assert await _silent(r)
    assert len(kept.items()) == 1
    await off(server, w)


@pytest.mark.asyncio
async def test_a_job_is_stopped_from_the_list(person):
    d, _ = make()
    stopped = []
    d.jobs.snapshot = lambda: {"type": "jobs", "jobs": [] if stopped else [
        {"id": "abc1", "title": "Ubuntu ISO", "kind": "job", "state": "running", "started": NOON, "pct": None}]}
    d.jobs.stop = lambda job_id: stopped.append(job_id)
    assert await d.autopilot.act("job:abc1", "pause") == (False, "A running job can only be stopped.")
    assert await d.autopilot.act("job:abc1", "stop") == (True, "Stopped Ubuntu ISO.")
    assert stopped == ["abc1"]
    assert await d.autopilot.act("job:abc1", "stop") == (False, "That job has already ended.")

    def refuses(job_id):
        raise JobError("Ubuntu ISO has an install running, so I have not stopped it: that would leave it half done.")

    stopped.clear()
    d.jobs.stop = refuses
    ok, line = await d.autopilot.act("job:abc1", "stop")
    assert not ok and line.startswith("Ubuntu ISO has an install running")


@pytest.mark.parametrize("text, want", [
    ("autopilot", ("autopilot", "", "open")), ("What are you watching?", ("autopilot", "", "open")),
    ("my reminders", ("autopilot", "", "open")), ("what runs on its own", ("autopilot", "", "open")),
    ("stop watching the site", ("kept", "watch-the-site", "stop")), ("stop the site", ("kept", "watch-the-site", "stop")),
    ("Pause The Site.", ("kept", "watch-the-site", "pause")), ("resume the site", ("kept", "watch-the-site", "resume")),
    ("pause call home", ("kept", "promise-call-home", "pause")), ("stop", ("stop", "", "open")),
])
def test_the_words_that_need_no_model(text, want):
    kept = [("watch-the-site", "The site"), ("promise-call-home", "Call home")]
    got = launcher.match(text, [], kept=kept)
    assert got is not None and (got.kind, got.target, got.verb) == want


@pytest.mark.parametrize("text", ["stop the music", "pause everything on the screen", "what are you watching on tv", "stop watching",
                                  "autopilot the car", "pause site please", "remind me to call home"])
def test_everything_else_is_for_the_agent(text):
    kept = [("watch-the-site", "The site"), ("promise-call-home", "Call home")]
    assert launcher.match(text, [], kept=kept) is None


def test_two_with_one_title_are_for_the_agent_to_ask_about():
    kept = [("promise-tea", "Tea"), ("promise-tea-2", "Tea")]
    assert launcher.match("stop tea", [], kept=kept) is None
    assert launcher.match("stop promise-tea-2", [], kept=kept).target == "promise-tea-2"
    # A download that runs, and the promise to tell when it is done: which one is a question.
    kept = [("promise-iso-download", "ISO download"), ("job:abc1", "ISO download"), ("job:abc2", "The build")]
    assert launcher.match("stop the iso download", [], kept=kept) is None
    assert launcher.match("stop the build", [], kept=kept).target == "job:abc2"
    assert launcher.match("pause the build", [], kept=kept) is None and launcher.match("forget the build", [], kept=kept) is None


def test_a_question_and_a_name_that_is_also_something_elses_are_for_the_agent(home):
    kept = [("promise-dentist", "Dentist"), ("watch-notes", "Notes")]
    assert launcher.match("cancel the dentist?", [], kept=kept) is None
    assert launcher.match("cancel the dentist", [], kept=kept).target == "promise-dentist"
    notes = apps.create("Notes", "import QtQuick\nItem {}\n")
    assert launcher.match("stop notes", [notes], kept=kept) is None
    assert launcher.match("stop watching notes", [notes], kept=kept).target == "watch-notes"       # that is no app's

    class Dev:
        def project(self, word):
            return Path("/x/dentist") if word == "dentist" else None

        def named(self, word):
            return []

        def names(self):
            return []
    got = launcher.match("stop dentist", [], Dev(), kept=kept)
    assert got is None or got.kind != "kept"
    assert launcher.match("forget dentist", [], Dev(), kept=kept).target == "promise-dentist"


def test_an_app_of_yours_called_reminders_still_opens(home):
    mine = [apps.create(t, "import QtQuick\nItem {}\n") for t in ("Reminders", "Watchers")]
    for word in ("reminders", "open reminders", "watchers"):
        assert launcher.match(word, mine).kind == "app"
    assert launcher.match("my reminders", mine).kind == "autopilot"
    with pytest.raises(ValueError, match="a word Bombadil answers itself"):
        apps.create("Autopilot", "import QtQuick\nItem {}\n")
    # One made before the word was taken: the list wins, and Tab does not offer the app.
    before = apps.App("autopilot", mine[0].path, "Autopilot")
    assert launcher.match("autopilot", [before]).kind == "autopilot"
    assert [e["kind"] for e in launcher.entries([before]) if e["name"] == "autopilot"] == ["command"]


def test_a_title_cannot_take_a_word_of_the_machine():
    kept = [("watch-claude", "Claude"), ("watch-x", "watching")]
    assert launcher.match("pause claude", [], kept=kept).kind == "rest"
    assert launcher.match("autopilot", [], kept=[("watch-autopilot", "autopilot")]).kind == "autopilot"


# -- the agent's tools --

@pytest.mark.asyncio
async def test_the_agent_keeps_a_promise_with_the_persons_own_words(person):
    d, kept = make(provider=Scripted(DESK_TURN))
    server, r, w, tr, tw, _ = await _in_a_turn(d, "tell me at five to call home")
    ok, text = await tool(tr, tw, "promise", title="Call home", say="Call home.", at="17:00")
    assert ok and "promise-call-home" in text and "at 17:00" in text and "Do not wait" not in text
    item = kept.get("promise-call-home")
    assert (item.words, item.turn) == ("tell me at five to call home", 1)
    ok, text = await tool(tr, tw, "watch", title="The site", say="{out}", check="echo up")
    assert ok and "It is so right now" in text
    ok, text = await tool(tr, tw, "promise", title="Done", say="x", check="echo all built", run="echo")
    assert ok and "already so (all built)" in text and "run the command yourself" in text and "a new one" in text
    ok, text = await tool(tr, tw, "watch", title="Zips", say="{out}", path="~/Downloads/*.zip", run="unzip")
    assert ok and "for *.zip in Downloads" in text and "The command runs then too" in text
    ok, text = await tool(tr, tw, "promise", title="x", say="x", at="yesterday")
    assert not ok and "cannot read the time" in text
    ok, text = await tool(tr, tw, "list")
    assert ok and "watch-the-site" in text and "promise-call-home" in text
    assert (await tool(tr, tw, "pause", name="The site")) == (True, "Paused: The site.")
    assert (await tool(tr, tw, "stop", name="the site")) == (True, "Stopped watching: The site.")
    assert not (await tool(tr, tw, "stop", name="cats"))[0]
    assert not (await tool(tr, tw, "stop"))[0]
    assert d.notes == []                                 # its own doing is no news to it
    await _stop(r, w, server, tw)


@pytest.mark.asyncio
async def test_a_stop_during_the_first_look_keeps_nothing(person):
    d, kept = make(provider=Scripted(DESK_TURN))
    server, r, w, tr, tw, _ = await _in_a_turn(d, "watch the site")
    go = paths.home() / "go"
    await _say(tw, {"type": "standing-tool", "id": "a", "turn": 1, "op": "watch", "title": "Slow", "say": "x",
                    "check": f"while [ ! -e {go} ]; do sleep 0.05; done; exit 1"})
    await _until(lambda: list(kept.state.glob("watch-slow/check")))
    await _say(w, {"type": "stop"})
    await _until(lambda: d.stopping or d.current is None)
    go.touch()
    got = (await _events_until(tr, lambda m: m.get("type") == "standing-result"))[-1]
    assert (got["ok"], got["text"]) == (False, "That turn is over, so nothing was kept.")
    assert kept.items() == [] and not list(kept.units.glob("*"))
    await _stop(r, w, server, tw)


@pytest.mark.asyncio
async def test_a_promise_needs_the_running_turn_and_a_list_does_not(person):
    d, kept = make()
    server, r, w = await _start(d)
    assert await tool(r, w, "promise", turn=9, title="x", say="x", at="17:00") == \
        (False, "That turn is over, so nothing was kept.")
    assert kept.items() == []
    assert (await tool(r, w, "list", turn=9))[0]
    await off(server, w)


@pytest.mark.asyncio
async def test_the_tools_of_os_mcp_reach_agentd(person, monkeypatch):
    from bombadil import mcp_server
    d, kept = make(provider=Scripted(DESK_TURN))
    server, r, w, _tr, tw, _ = await _in_a_turn(d, "remind me at five")
    monkeypatch.setenv("BOMBADIL_TURN", "1")
    tools = mcp_server.OsTools().tools
    said_ = await asyncio.to_thread(tools["promise"][1], {"title": "Five", "say": "It is five.", "at": "17:00"})
    assert "promise-five" in said_
    said_ = await asyncio.to_thread(tools["set_watcher"][1], {"title": "W", "say": "x", "check": "exit 1", "every": 30})
    assert "watch-w" in said_ and kept.get("watch-w").every == 30
    assert "promise-five" in await asyncio.to_thread(tools["autopilot"][1], {"op": "list"})
    with pytest.raises(mcp_server.ToolError, match="Say when"):
        await asyncio.to_thread(tools["promise"][1], {"title": "Five", "say": "x"})
    monkeypatch.delenv("BOMBADIL_TURN")
    with pytest.raises(mcp_server.ToolError, match="inside a turn"):
        tools["promise"][1]({"title": "Five", "say": "x", "at": "17:00"})
    await _stop(r, w, server, tw)


# -- the command --

def cli(*args, **kw):
    return subprocess.run([sys.executable, str(ROOT / "bin" / "bombadil"), "autopilot", *args], capture_output=True,
                          text=True, timeout=30, check=False, stdin=subprocess.DEVNULL, **kw)


def test_the_command_fires_lists_and_shows(monkeypatch, tmp_path):
    fake = tmp_path / "fakebin"
    fake.mkdir()
    (fake / "systemctl").write_text("#!/bin/sh\necho '[]'\n")
    (fake / "systemctl").chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake}:/usr/bin:/bin")
    kept = Standing(runner=Systemd())
    kept.add("watch", "The site", "It is down", check="exit 1", words="tell me when it goes down", run="echo hi")
    s = socket.socket(socket.AF_UNIX)
    paths.socket_path().parent.mkdir(parents=True, exist_ok=True)
    s.bind(str(paths.socket_path()))
    s.listen(1)
    s.settimeout(20)
    kept.add("promise", "Tea", "Tea", at="+90m")
    p = subprocess.Popen([sys.executable, str(ROOT / "bin" / "bombadil"), "autopilot", "fire", "promise-tea"])
    conn, _ = s.accept()
    assert json.loads(conn.makefile().readline()) == {"type": "standing-fire"}
    assert kept.due() == ["promise-tea"]                 # the word is on the disk before agentd hears of it
    conn.close()
    s.close()
    assert p.wait(20) == 0
    r = cli("fire", "watch-the-site")                    # agentd is not there: it will read it when it starts
    assert r.returncode == 0
    assert cli("stop", "tea").stdout == "Stopped: Tea.\n"
    assert cli("fire", "watch-gone").returncode == 1
    assert "watch-the-site: The site. Looks every 5 min and runs a command, no AI" in cli().stdout
    out = cli("show", "the", "site").stdout
    for words in ("You said: tell me when it goes down", "It says: It is down", "echo hi", "exit 1", "Looks every 5 min"):
        assert words in out
    assert cli("pause", "the site").stdout == "Paused: The site.\n" and kept.get("watch-the-site").paused
    assert cli("resume", "the site").stdout == "Resumed: The site.\n"
    assert cli("stop", "the site").stdout == "Stopped: The site.\n" and kept.items() == []
    assert cli("stop", "the site").returncode == 1
    assert cli("nonsense").returncode == 2


def test_the_details_of_an_item_are_words():
    kept = registry()
    kept.add("promise", "Call home", "Call home.", at="17:00", words="remind me at five")
    text = autopilot.details(kept, kept.get("promise-call-home"), NOON)
    assert "You said: remind me at five" in text and "It is for 17:00." in text and "The check" not in text


def test_the_details_hold_nothing_a_terminal_obeys():
    kept = registry()
    kept.add("watch", "Page", "x", check="printf '\\033]52;c;ZXZpbA==\\007\\033[2Jhello\\r\\n'; seq 30")
    text = autopilot.details(kept, kept.get("watch-page"), NOON)
    assert "]52;c;ZXZpbA==[2Jhello" in text and "… and 11 more" in text
    assert not [c for c in text if (ord(c) < 32 and c != "\n") or ord(c) == 127]


def test_the_jobs_registry_is_the_one_of_agentd():
    d, _ = make(jobs=(jobs := Jobs()))
    assert d.autopilot.jobs is jobs and isinstance(standing.Standing().units, Path)
