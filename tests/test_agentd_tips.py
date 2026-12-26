"""agentd's side of Tips: the card it tells every client, the shell's ops, the summon of a tip's button, and
what it counts as tried from its own events (the words sent, a launcher action, a tool, a job, a "!" command,
a stop).

The provider is the Fake echo or a Python one-liner standing in for the Claude CLI; Systemd and the sketch of
sysmap are fakes too. Nothing here calls a model, the network or a window. Tips is on in these tests (conftest
turns it off for every other test file, so no other client is sent a card)."""

import asyncio
import json
import time
from datetime import date

import pytest
from connect_agentd_stub import connect_paths, connect_service  # noqa: F401  (fixtures)
from test_agentd import (
    DESK_TURN,
    ONE_TURN,
    PLANNED,
    SLOW_INSTALL,
    Scripted,
    _ask,
    _client,
    _events_until,
    _heard,
    _read_until,
    _ready,
    _say,
    _start_job,
)
from test_agentd_connect import day_of_one_meeting
from test_jobs import Systemd

from bombadil import agentd, apps, paths, procs, providers, tips
from bombadil.jobs import Jobs
from bombadil.tips import Tip, Tips, read_table

TIP_DELAY = 0.4
PICTURE = {"card": {"type": "diagram", "text": "a picture"}}


@pytest.fixture(autouse=True)
def quiet_machine(monkeypatch):
    monkeypatch.setattr(agentd.sysmap, "snapshot", lambda *a, **k: {})
    monkeypatch.setattr(agentd, "TIPS_TURN_AFTER", TIP_DELAY)
    monkeypatch.setattr(tips, "has_bluetooth", lambda radios=None: False)   # (whatever runs the tests may have one)


class Day:
    """The clock tips.py counts days of use by, which the test moves."""

    def __init__(self, day=date(2026, 11, 9)):
        self.day = day

    def __call__(self):
        return self.day


class Installed(agentd._NoSnapshots):
    available = True        # an installed disk: restore points work, so "undo" is something to teach


class Turns(Scripted):
    """A provider whose turns run these scripts one after the other (the last one again and again)."""

    def __init__(self, *scripts):
        super().__init__(scripts[0])
        self.scripts, self.started = list(scripts), 0

    def for_turn(self):
        return self          # it counts the turns it has run, so agentd must not hand it a copy per turn

    def command(self, turn, workdir):
        self.script = self.scripts[min(self.started, len(self.scripts) - 1)]
        self.started += 1
        return super().command(turn, workdir)


def tips_on(day=None, **hooks):
    """Tips on the shipped table, its state file in the test's own state folder."""
    return Tips(clock=day or Day(), **hooks)


def machine(provider=None, tips=None, **kw):
    return agentd.AgentD(provider or providers.Fake("x"), agentd._NoSnapshots(), tips=tips or tips_on(), **kw)


def _card(m):
    return m.get("type") == "tips" and "card" in m


def _list(m):
    return m.get("type") == "tips" and "list" in m


def _done(m):
    return m.get("kind") == "local" and m.get("phase") == "done"


async def _connect(d):
    """A client past its greeting."""
    r, w = await _client(d.socket_path)
    for _ in range(3):
        await r.readline()   # status, entries, setup
    return r, w


async def _serve(d, state="ready"):
    server = asyncio.create_task(d.serve())
    await _ready(d, state)
    r, w = await _connect(d)
    return server, r, w, (await _events_until(r, _card))[-1]


async def _summoned(r):
    return (await _events_until(r, lambda m: m.get("type") == "summon"))[-1]


async def _tips_heard(r, seconds=0.5):
    return [m for m in await _heard(r, seconds) if m.get("type") == "tips"]


async def _eventually(check, seconds=5.0):
    end = asyncio.get_running_loop().time() + seconds
    while not check():
        assert asyncio.get_running_loop().time() < end, "it did not happen"
        await asyncio.sleep(0.02)


# -- what the shell is told --

@pytest.mark.asyncio
async def test_a_client_that_connects_is_told_the_card_once_and_the_others_nothing(home):
    d = machine()
    server, r, w, first = await _serve(d)
    assert first == {"type": "tips", "present": True, "card": {
        "id": "make-an-app", "line": "Say what you need. It gets made.", "words": "Make me a ticketing app",
        "marks": [], "why": "Start here · 1 of 6", "index": 1, "count": 6,
        "tip": d.tips.listed()[0].as_dict()}}
    assert first["card"]["tip"]["captions"] == ["You ask", "It builds", "You have it"]
    beats = first["card"]["tip"]["beats"]
    assert beats and beats == [dict(b) for b in d.tips.listed()[0].beats]     # the scene goes over the socket whole
    assert json.loads(json.dumps(beats)) == beats
    r2, w2 = await _connect(d)
    assert (await _events_until(r2, _card))[-1] == first
    assert await _tips_heard(r) == []          # nothing changed for the first one, so it is not told again
    json.loads(paths.tips_file().read_text())     # setup was ready: the first week began and is written
    assert d.tips.state.first_ready == "2026-11-09"
    w.close(), w2.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_card_follows_setup_never_shown_before_the_ai_is_ready_and_gone_when_it_signs_out(home):
    d = machine(chosen=False)
    server, r, w, first = await _serve(d, "choose")
    assert first == {"type": "tips", "present": False, "card": None}     # setup owns the screen
    assert d.tips.state.first_ready == ""
    d.chosen = True                            # the person picked an AI, and it came up signed in
    await d._set_access("ready")
    ready = (await _events_until(r, _card))[-1]
    assert ready["present"] is True and ready["card"]["id"] == "make-an-app" and d.tips.state.first_ready
    await d._set_access("signed_out")
    assert (await _events_until(r, _card))[-1] == {"type": "tips", "present": False, "card": None}
    await d._set_access("resting")             # resting is still an AI that works, so the card is back
    assert (await _events_until(r, _card))[-1]["present"] is True
    assert await _tips_heard(r) == []
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_turn_that_changes_nothing_the_card_says_sends_nothing(home):
    d = machine()
    server, r, w, _ = await _serve(d)
    await _ask(w, "tell me a joke")
    await _read_until(r, "turn_end")
    assert d.tips.state.days == ["2026-11-09"]       # it was a day of use, and the card is the same
    assert await _tips_heard(r, 1.0) == []
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_an_app_that_arrives_changes_the_list_and_not_the_card_so_nothing_is_sent(home, monkeypatch):
    d = machine(tips=tips_on())
    d.tips.tried(["make-an-app", "picture", "esc", "timer", "machine"])     # bang is what is left
    server, r, w, first = await _serve(d)
    assert first["card"]["id"] == "bang"
    assert [x["id"] for x in d.tips.listing()].count("open-app") == 0
    apps.create("Tickets", "import QtQuick\nItem {}\n")
    await d._tips_refresh()
    assert (await _tips_heard(r))[-1:] == []     # the card did not change: an app only changes the list
    assert "open-app" in [x["id"] for x in d.tips.listing()]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_an_app_that_arrives_is_seen_when_the_bar_is_told_of_it(home, monkeypatch):
    """Tips follows the apps as the pill's list does: the watcher that tells the bar tells Tips."""
    monkeypatch.setattr(agentd, "APPS_POLL", 0.05)
    d = machine()
    server, _, w, _ = await _serve(d)
    await asyncio.sleep(0.2)                                  # the watcher's first look is not news
    assert d.tips.facts.app == ""
    apps.create("Tickets", "import QtQuick\nItem {}\n")
    await _eventually(lambda: d.tips.facts.app == "Tickets")
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_turn_that_made_an_app_is_seen_when_it_ends_without_waiting_for_the_watcher(home):
    makes = ("import os, pathlib, sys\nsys.stdin.read()\n"
             "d = pathlib.Path(os.environ['BOMBADIL_APPS']) / 'notes'\nd.mkdir(parents=True)\n"
             "(d / 'main.qml').write_text('import QtQuick\\nItem {}\\n')\n"
             "(d / 'app.toml').write_text('title = \"Notes\"\\n')\n"
             "import json; print(json.dumps({'type': 'result', 'result': 'done'}), flush=True)\n")
    d = machine(provider=Scripted(makes))
    server, r, w, _ = await _serve(d)
    await _ask(w, "make me a notes app")
    await _read_until(r, "turn_end")
    await _eventually(lambda: d.tips.facts.app == "Notes", 2.0)     # the watcher looks every 3 s: this is not it
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_slow_look_never_tells_the_shell_what_was_true_before_the_ai_signed_out(home, monkeypatch):
    d = machine()
    d.chosen, d.access = True, "ready"
    d.tips.ready()
    told = []

    async def hear(msg):
        told.append(msg)
    monkeypatch.setattr(d, "broadcast", hear)
    real, slow_once = agentd.read_facts, {"slow": True}

    def slow(**kw):
        facts = real(**kw)
        if slow_once.pop("slow", False):
            time.sleep(0.4)                                   # the first look dawdles over the folders
        return facts
    monkeypatch.setattr(agentd, "read_facts", slow)
    a = asyncio.create_task(d._tips_refresh())
    await asyncio.sleep(0.1)
    d.access = "signed_out"                                   # and the AI signs out meanwhile
    b = asyncio.create_task(d._tips_refresh())
    await asyncio.gather(a, b)
    assert [m["present"] for m in told] == [False]            # it was never told the card was there
    assert d.tips.facts.ai == ""


@pytest.mark.asyncio
async def test_two_looks_at_once_leave_the_newer_one_standing(home, monkeypatch):
    d = machine()
    d.chosen, d.access = True, "ready"
    real, slow_once = agentd.read_facts, {"slow": True}

    def slow(**kw):
        facts = real(**kw)                                    # the folders as they are when it looks ...
        if slow_once.pop("slow", False):
            time.sleep(0.4)                                   # ... and a long while before it says so
        return facts
    monkeypatch.setattr(agentd, "read_facts", slow)
    a = asyncio.create_task(d._tips_refresh())
    await asyncio.sleep(0.1)
    apps.create("Tickets", "import QtQuick\nItem {}\n")
    b = asyncio.create_task(d._tips_refresh())
    await asyncio.gather(a, b)
    assert d.tips.facts.app == "Tickets"                      # the old look did not land on top of the new


@pytest.mark.asyncio
async def test_a_card_that_cannot_be_sent_costs_no_client_and_no_turn(home, capsys):
    """A row JSON cannot carry never gets past the loader; if one did, every client would still be served."""
    bad = Tip("dated", "start", 1, "Say it.", "Do it", needs=(), tried_when=("words",),
              captions=("a", "b", "c"), beats=({"hold": date(1979, 5, 27)},))
    d = machine(tips=Tips(rows=[bad], clock=Day()))
    server = asyncio.create_task(d.serve())
    await _ready(d)
    r, w = await _client(d.socket_path)
    await _ask(w, "tell me a joke")
    msgs = await _read_until(r, "turn_end")
    assert not [m for m in msgs if m.get("type") == "tips"]
    assert "agentd: tips: TypeError" in capsys.readouterr().err
    r2, w2 = await _client(d.socket_path)                    # and a second client is as well served
    await _ask(w2, "and another")
    await _read_until(r2, "turn_end")
    w.close(), w2.close()
    server.cancel()


# -- the shell's ops --

@pytest.mark.asyncio
async def test_the_arrows_turn_the_card_and_it_is_sent_only_when_it_moved(home):
    d = machine()
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "tips", "op": "turn", "dir": 1})
    second = (await _events_until(r, _card))[-1]
    assert second["card"]["id"] == "picture" and second["card"]["why"] == "Start here · 2 of 6"
    await _say(w, {"type": "tips", "op": "turn", "dir": -1})
    await _say(w, {"type": "tips", "op": "turn", "dir": -1})
    assert (await _events_until(r, _card))[-1]["card"]["id"] == "make-an-app"
    assert (await _events_until(r, _card))[-1]["card"]["id"] == "bang"
    for bad in (0, 3, "1", None, True):
        await _say(w, {"type": "tips", "op": "turn", "dir": bad})
    await _say(w, {"type": "tips", "op": "nothing"})
    assert await _tips_heard(r) == [] and d.tips.state.tried == []      # turning is not trying
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_open_keeps_the_tip_for_the_app_and_calls_the_hook_and_opens_no_window(home, monkeypatch):
    asked = []
    d = machine(tips=tips_on(on_open=lambda tip, play: asked.append((tip, play))))
    ran = []
    monkeypatch.setattr(d.launcher, "run", lambda action: ran.append(action) or (True, "x"))
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "tips", "op": "open", "id": "picture", "play": True})
    await _eventually(lambda: asked)
    assert asked == [("picture", True)] and json.loads(paths.tips_file().read_text())["open_on"] == "picture"
    await _say(w, {"type": "tips", "op": "open", "id": "", "play": False})
    await _say(w, {"type": "tips", "op": "open", "id": "undo"})            # not backed on the live USB
    await _say(w, {"type": "tips", "op": "open", "id": 4})
    await _eventually(lambda: len(asked) == 4)
    assert asked[1:] == [("", False)] * 3 and d.tips.state.open_on == ""
    assert ran == [] and await _tips_heard(r) == []
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_press_on_the_card_shows_the_tips_app_quietly_and_the_tip_waits_in_the_file(home, monkeypatch):
    """The default Tips has the hook that slides the app in. The app reads open_on from tips.json, so nothing about
    the tip goes through the launcher, and Tips says nothing: no line, no event, no local action."""
    monkeypatch.setenv("BOMBADIL_TIPS", "1")
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    shown = []
    monkeypatch.setattr(d.launcher, "open_tips", lambda: shown.append("tips"))
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "tips", "op": "open", "id": "picture", "play": True})
    await _eventually(lambda: shown)
    assert shown == ["tips"] and json.loads(paths.tips_file().read_text())["open_on"] == "picture"
    await _say(w, {"type": "tips", "op": "open", "id": "make-an-app", "play": False})
    await _say(w, {"type": "tips", "op": "open", "id": "", "play": False})       # "All tips": the app, wherever it was
    await _eventually(lambda: len(shown) == 3)
    heard = await _heard(r, 0.4)
    assert [m for m in heard if m.get("type") in ("event", "local", "summon") or "kind" in m] == []
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_app_says_opened_and_the_same_press_is_a_request_again(home, monkeypatch):
    monkeypatch.setenv("BOMBADIL_TIPS", "1")
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    shown = []
    monkeypatch.setattr(d.launcher, "open_tips", lambda: shown.append("tips"))
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "tips", "op": "open", "id": "bang", "play": True})
    await _eventually(lambda: d.tips.state.open_on == "bang")
    await _say(w, {"type": "tips", "op": "opened", "id": "picture"})             # not the request that was read
    await _say(w, {"type": "tips", "op": "opened", "id": 7})
    await _say(w, {"type": "tips", "op": "opened"})
    await _say(w, {"type": "tips", "op": "opened", "id": "bang"})
    await _eventually(lambda: d.tips.state.open_on == "")
    assert json.loads(paths.tips_file().read_text())["open_on"] == ""
    await _say(w, {"type": "tips", "op": "open", "id": "bang", "play": True})
    await _eventually(lambda: d.tips.state.open_on == "bang" and len(shown) == 2)
    assert json.loads(paths.tips_file().read_text())["open_on"] == "bang"
    assert await _tips_heard(r) == []                                             # none of it is for the shell
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_launcher_that_cannot_open_the_app_costs_agentd_nothing(home, monkeypatch, capsys):
    monkeypatch.setenv("BOMBADIL_TIPS", "1")
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())

    def broken():
        raise OSError("no runner")
    monkeypatch.setattr(d.launcher, "open_tips", broken)
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "tips", "op": "open", "id": "picture"})
    said = []
    await _eventually(lambda: said.append(capsys.readouterr().err) or any("OSError: no runner" in e for e in said))
    assert d.tips.state.open_on == "picture"
    await _say(w, {"type": "tips", "op": "list"})
    assert any(_list(m) for m in await _events_until(r, _list))                    # still answering
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_list_is_answered_on_that_connection_and_holds_what_this_machine_backs(home):
    d = machine()
    server, r, w, _ = await _serve(d)
    app_r, app_w = await _connect(d)
    await _events_until(app_r, _card)
    d.tips.tried(["picture"])
    await _say(app_w, {"type": "tips", "op": "list"})
    answer = (await _events_until(app_r, _list))[-1]
    ids = [t["id"] for t in answer["list"]]
    # The fake AI is on, nothing else: no app, no project, no installed disk, no card seen. The desk can keep a
    # widget, so that tip is here (the word "widgets" is a launcher word), and "today" is one too: with no calendar
    # connected it offers to connect one.
    assert ids == ["make-an-app", "picture", "esc", "timer", "machine", "bang",
                   "passwords",
                   "whyhere", "draw", "tell-me-when", "browser", "today", "note", "chat", "toolchain", "disk", "pause",
                   "keep", "why", "computer", "commands"]
    assert [t["tried"] for t in answer["list"]][:3] == [False, True, False]
    assert not any(t["new"] for t in answer["list"])
    pause = next(t for t in answer["list"] if t["id"] == "pause")
    assert pause["line"] == "Out of Fake? Your apps still work." and pause["words"] == "pause Fake"
    assert not [m for m in await _heard(r) if _list(m)]       # the card's client was not sent it
    app_w.close(), w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_ops_look_at_the_machine_first_so_a_new_app_is_not_waited_for(home):
    asked = []
    d = machine(tips=tips_on(on_open=lambda tip, play: asked.append((tip, play))))
    server, r, w, _ = await _serve(d)
    apps.create("Tickets", "import QtQuick\nItem {}\n")      # made a moment ago: the watcher has not looked
    await _say(w, {"type": "tips", "op": "open", "id": "open-app", "play": False})
    await _eventually(lambda: asked)
    assert asked == [("open-app", False)]                     # a tip the machine backs now, not as it was
    apps.create("Notes", "import QtQuick\nItem {}\n")
    await _say(w, {"type": "tips", "op": "list"})
    answer = (await _events_until(r, _list))[-1]
    assert next(t["words"] for t in answer["list"] if t["id"] == "open-app") == "Notes"
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_list_that_makes_a_tip_known_sends_the_card_it_now_allows(home):
    """A tip that came with an update waits in the app; once the app has listed it, it can be on the card."""
    old = [r for r in read_table() if r.id != "bang"]
    first = Tips(rows=old, clock=Day())
    first.ready()
    first.tried([r.id for r in old])
    d = machine()                                             # the new table, the same file
    server, r, w, hello = await _serve(d)
    assert hello == {"type": "tips", "present": False, "card": None}
    await _say(w, {"type": "tips", "op": "list"})
    heard = await _events_until(r, _card)
    assert next(m for m in heard if _list(m))["list"][5]["new"] is True
    assert heard[-1]["present"] is True and heard[-1]["card"]["id"] == "bang"
    w.close()
    server.cancel()


@pytest.mark.parametrize("snaps, offered", [(agentd._NoSnapshots, False), (Installed, True)])
@pytest.mark.asyncio
async def test_undo_is_a_tip_only_on_an_installed_disk(home, snaps, offered):
    d = agentd.AgentD(providers.Fake("x"), snaps(), tips=tips_on())
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "tips", "op": "list"})
    ids = [t["id"] for t in (await _events_until(r, _list))[-1]["list"]]
    assert ("undo" in ids) is offered
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_tips_button_summons_the_pill_with_tip_true_and_unedited_words_try_it(home):
    d = machine()
    server, r, w, _ = await _serve(d)
    other_r, other_w = await _connect(d)
    await _events_until(other_r, _card)
    await _say(other_w, {"type": "summon", "text": "Set a 25 minute timer", "tip": True, "id": "timer"})
    # (id: agentd's own count of the summons, which the bar answers; never the tip's id)
    assert await _summoned(r) == {"type": "summon", "id": 1, "text": "Set a 25 minute timer", "tip": True}
    await _ask(w, "Set a 25 minute timer for tea")                       # edited: the person's own ask
    await _read_until(r, "turn_end")
    assert d.tips.state.tried == []
    await _ask(w, "Set a 25 minute timer")
    await _read_until(r, "turn_end")
    assert d.tips.state.tried == ["timer"]
    await _say(other_w, {"type": "summon", "text": "About ~/a.pdf: "})    # the Brain's: no tip, as it was
    assert (await _summoned(r)) == {"type": "summon", "id": 2, "text": "About ~/a.pdf: "}
    await _say(other_w, {"type": "summon", "text": "x", "tip": "yes", "id": "bang"})   # only true is true
    assert (await _summoned(r)) == {"type": "summon", "id": 3, "text": "x"}
    await _say(other_w, {"type": "summon", "tip": True})
    assert (await _summoned(r)) == {"type": "summon", "id": 4, "tip": True}
    other_w.close(), w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_words_a_button_summoned_are_remembered_for_its_tip_and_only_a_tip_true_summon_is(home):
    """"zzz qqq" is nobody's own words: only the summon links it to a tip."""
    d = machine()
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "summon", "text": "zzz qqq", "tip": True, "id": "bang"})
    await _summoned(r)
    await _ask(w, "zzz qqq now")                                          # edited: the person's own ask
    await _read_until(r, "turn_end")
    assert d.tips.state.tried == []
    await _ask(w, "zzz qqq")
    await _read_until(r, "turn_end")
    assert d.tips.state.tried == ["bang"]
    for odd in ({"text": "aaa bbb", "id": "esc"}, {"text": "aaa bbb", "tip": "yes", "id": "esc"},
                {"text": "aaa bbb", "tip": True, "id": "no-such-tip"}):
        await _say(w, {"type": "summon", **odd})
        await _summoned(r)
        await _ask(w, "aaa bbb")
        await _read_until(r, "turn_end")
    assert d.tips.state.tried == ["bang"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_with_tips_off_nothing_is_sent_and_nothing_is_kept(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())      # conftest turns Tips off
    assert d.tips is None
    server = asyncio.create_task(d.serve())
    await _ready(d)
    r, w = await _connect(d)
    await _say(w, {"type": "tips", "op": "list"})
    await _say(w, {"type": "summon", "text": "hi", "tip": True, "id": "bang"})
    # (what agentd says to every client on connecting, the coding sessions among it, is not what this is about)
    # A window that asks for the list is answered, with nothing in it: it must not be left waiting on a socket.
    assert [m for m in await _heard(r) if m["type"] in ("summon", "tips")] == [
        {"type": "tips", "list": []}, {"type": "summon", "id": 1, "text": "hi", "tip": True}]
    await _ask(w, "tell me a joke")
    await _read_until(r, "turn_end")
    assert not paths.tips_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_default_tips_hear_of_the_desk_putting_them_away_and_keeping_them(home, monkeypatch):
    monkeypatch.setenv("BOMBADIL_TIPS", "1")
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    assert d.tips is not None and d.tips.hidden() is False and d.tips.kept() is False
    assert d.desk.apply("hide", "tips") == (True, "Put Tips away. Say tips to see them again.")
    assert d.tips.hidden() is True              # the desk's Tips widget put away is what Tips reads
    assert d.desk.apply("keep", "tips") == (True, "Tips stays on the desk.")      # and keeping it is the desk's too
    assert d.tips.kept() is True and d.tips.hidden() is False                  # (keeping brings it back from away)
    soon = []
    monkeypatch.setattr(d, "_tips_soon", lambda: soon.append(1))
    d._desk_dirty = True
    await d._desk_broadcast()                   # Tips put away is a change of what Tips shows
    d.desk.apply("hide", "machine")
    d._desk_dirty = True
    await d._desk_broadcast()
    assert soon == [1, 1]                       # and so is any other change of the desk: Tips looks again


@pytest.mark.asyncio
async def test_the_x_on_the_card_is_the_widgets_cards_off_and_says_the_way_back_on_the_line(home):
    d = machine()
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "desk", "op": "set", "widget": "tips", "state": "off"})
    done = (await _events_until(r, _done))[-1]
    assert done["text"] == "Put Tips away. Say tips to see them again." and done["ok"] is True
    assert done["action"] == "desk" and done["target"] == "tips"
    assert d.desk.hidden == {"alive", "tips"} and d.desk.kept == set()
    # the same sentence whoever puts it away, so the Widgets card's Off says it too
    assert d.desk.apply("show", "tips") == (True, "Put Tips on the desk.")
    await _say(w, {"type": "desk", "op": "set", "widget": "tips", "state": "off"})
    assert (await _events_until(r, _done))[-1]["text"] == "Put Tips away. Say tips to see them again."
    w.close()
    server.cancel()


def _week_over(day=date(2026, 11, 9)):
    """tips.json of a person whose first week is over: seven days of use, the Start-here tips tried."""
    rows = read_table()
    state = {"first_ready": "2026-11-01", "days": [f"2026-11-{n:02d}" for n in range(1, 8)],
             "tried": [t.id for t in rows if t.section == "start"], "known": [t.id for t in rows], "open_on": ""}
    paths.tips_file().parent.mkdir(parents=True, exist_ok=True)
    paths.tips_file().write_text(json.dumps(state))


async def _desk_said(w, r, **msg):
    """A desk op as the shell sends it: the sentence on the line, and the card messages agentd then sends (the
    desk's change is announced a moment later, so they are read for a while, in whatever order they come)."""
    await _say(w, {"type": "desk", **msg})
    heard = await _heard(r, 0.8)
    said = [m["text"] for m in heard if _done(m)]
    assert said, heard
    return said[-1], [m for m in heard if _card(m)]


@pytest.mark.asyncio
async def test_a_kept_tips_says_present_after_the_first_week_and_keeping_follows_the_desk(home, monkeypatch):
    """agentd's `tips` message and the desk agree: Tips kept is present whatever the first week says; no longer kept
    it is present only in the first week; put away it is never present."""
    monkeypatch.setenv("BOMBADIL_TIPS", "1")
    _week_over()
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server = asyncio.create_task(d.serve())
    await _ready(d)
    r, w = await _connect(d)
    assert (await _events_until(r, _card))[-1] == {"type": "tips", "present": False, "card": None}
    said, cards = await _desk_said(w, r, op="set", widget="tips", state="keep")
    assert said == "Tips stays on the desk." and len(cards) == 1
    # a kept Tips shows the first tip not tried, and every Start-here tip is tried: the first of Work's
    kept = cards[0]
    assert kept["present"] is True and kept["card"]["id"] not in d.tips.state.tried
    assert kept["card"]["why"].startswith("Work · 1 of ")
    # it turns through every tip whose button fits the card, Start here among them (the first week, only through
    # Start here), and round
    await _say(w, {"type": "tips", "op": "turn", "dir": -1})
    last = (await _events_until(r, _card))[-1]
    assert last["present"] is True and last["card"]["why"].startswith("Start here · 6 of 6")
    # no longer kept, in the words' own sentence: the week is over, so the card goes
    said, cards = await _desk_said(w, r, op="set", widget="tips", state="needed")
    assert said == "Tips is no longer kept. Say tips to open the app."
    assert cards == [{"type": "tips", "present": False, "card": None}]
    # keep, then the x: Off at once, and the card goes with it
    assert (await _desk_said(w, r, op="keep", widget="tips"))[1][-1]["present"] is True
    said, cards = await _desk_said(w, r, op="set", widget="tips", state="off")
    assert said == "Put Tips away. Say tips to see them again."
    assert cards == [{"type": "tips", "present": False, "card": None}]
    # and "keep" brings it back from away, for good
    said, cards = await _desk_said(w, r, op="keep", widget="tips")
    assert said == "Tips stays on the desk." and cards[-1]["present"] is True
    assert d.desk.hidden == {"alive"} and d.desk.kept == {"tips"}
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_tips_no_longer_kept_in_the_first_week_stays_and_a_kept_tips_survives_a_restart(home, monkeypatch):
    monkeypatch.setenv("BOMBADIL_TIPS", "1")
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server = asyncio.create_task(d.serve())
    await _ready(d)
    r, w = await _connect(d)
    first = (await _events_until(r, _card))[-1]
    assert first["present"] is True                              # the first week, nothing kept
    await _desk_said(w, r, op="keep", widget="tips")
    assert d.desk.kept == {"tips"} and "tips" in paths.desk_file().read_text()
    said, cards = await _desk_said(w, r, op="set", widget="tips", state="needed")
    assert said == "Tips is no longer kept. Say tips to open the app."
    assert d.tips.message()["present"] is True                   # still the first week: unkept is not away
    assert all(m["present"] is True for m in cards)
    await _desk_said(w, r, op="keep", widget="tips")
    w.close()
    server.cancel()
    again = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    assert again.desk.kept == {"tips"} and again.tips.kept() is True      # desk.toml is what a restart reads


# -- a day of use --

@pytest.mark.asyncio
async def test_a_day_of_use_is_a_day_the_person_typed_not_an_app_or_a_helper(home):
    day = Day()
    d = machine(tips=tips_on(day))
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "prompt", "text": "build it", "asked_by": "builder"})
    await _read_until(r, "turn_end")
    await _ask(w, "[from app notes] tidy this")
    await _read_until(r, "turn_end")
    assert d.tips.state.days == []
    await _ask(w, "desk")                                           # a launcher word is typed in the pill too
    await _events_until(r, _done)
    assert d.tips.state.days == ["2026-11-09"]
    day.day = date(2026, 11, 10)
    await _ask(w, "tell me a joke")
    await _read_until(r, "turn_end")
    assert d.tips.state.days == ["2026-11-09", "2026-11-10"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_prompt_from_a_process_inside_a_turn_is_not_the_person_typing(home, monkeypatch):
    monkeypatch.setattr(procs, "cgroup_of", lambda pid: None)      # no scope: the process tree marks the turn
    says = ("import json, os, socket, sys, time\nsys.stdin.read()\n"
            "s = socket.socket(socket.AF_UNIX)\ns.connect(os.environ['BOMBADIL_SOCKET'])\n"
            "s.sendall((json.dumps({'type': 'prompt', 'text': 'hello there'}) + '\\n').encode())\n"
            "time.sleep(0.4)\ns.close()\n"
            "print(json.dumps({'type': 'result', 'result': 'done'}), flush=True)\n")
    d = machine(provider=Turns(says, ONE_TURN))
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "prompt", "text": "go", "asked_by": "builder"})   # not the person's either
    await _read_until(r, "turn_end")
    await _read_until(r, "turn_end")                                         # the turn the agent's process asked for
    assert d.tips.state.days == []
    await _ask(w, "hello again")                                             # this process is not in a turn
    await _read_until(r, "turn_end")
    assert d.tips.state.days == ["2026-11-09"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_card_goes_with_the_seventh_day_of_use(home):
    day = Day()
    t = tips_on(day)
    for n in range(6):
        day.day = date(2026, 11, 1 + n)
        t.use()
    day.day = date(2026, 12, 1)
    d = machine(tips=t)
    server, r, w, first = await _serve(d)
    assert first["present"] is True
    await _ask(w, "tell me a joke")
    assert (await _events_until(r, _card))[-1] == {"type": "tips", "present": False, "card": None}
    w.close()
    server.cancel()


# -- what counts a tip as tried --

async def _typed(d, w, r, text):
    await _ask(w, text)
    await _events_until(r, _done)
    await asyncio.sleep(0.05)


@pytest.mark.asyncio
@pytest.mark.parametrize("typed, tried", [
    ("desk", ["desk"]), ("undo", ["undo"]), ("where did this come from", ["whyhere"]),
    ("how's the machine", ["machine"]), ("show machine", ["machine"]), ("hide machine", []),
    ("tickets", ["open-app"]), ("open tickets", ["open-app"]), ("close tickets", []),
    ("how am I connected", ["picture"]), ("where did my disk go", ["picture", "disk"]),
    ("widgets", ["keep"]), ("show my widgets", ["keep"]),
    ("this computer", ["computer", "picture"]), ("does my wifi work", ["picture"]),
    ("lock", ["lock"]), ("set a password", []), ("bluetooth", ["bluetooth"]),
    ("brain", []), ("history", []), ("tell me about desks", None)])
async def test_a_launcher_word_that_worked_tries_the_tip_it_is(home, monkeypatch, typed, tried):
    apps.create("Tickets", "import QtQuick\nItem {}\n")
    d = machine()
    monkeypatch.setattr(d.launcher, "run", lambda action: (True, "Done."))
    monkeypatch.setattr(agentd.sysmap, "capture", lambda *a, **k: PICTURE)
    server, r, w, _ = await _serve(d)
    if tried is None:                                  # not a launcher word: the model's turn, nothing tried
        await _ask(w, typed)
        await _read_until(r, "turn_end")
        tried = []
    else:
        await _typed(d, w, r, typed)
    assert sorted(d.tips.state.tried) == sorted(tried)
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_question_mark_on_the_pill_tries_the_tip_that_names_it(home):
    """"Press ? to see every word you can type." The press sends no words, so it has to count here."""
    d = machine()
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "commands"})
    await _events_until(r, lambda m: m.get("type") == "card")
    assert d.tips.state.tried == ["commands"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
@pytest.mark.parametrize("typed", ["today", "Today?", "my day", "calendar"])
async def test_the_day_drawn_by_the_word_tries_the_tip_that_teaches_it(home, connect, typed):
    """`local:messages:today` is what agentd's own `local` event leaves for the word (`_connect_word`), whichever of
    its words was typed, once the connection service has answered with a day and the card is up."""
    day_of_one_meeting(connect)
    d = machine()
    server, r, w, _ = await _serve(d)
    await _ask(w, typed)
    msgs = await _events_until(r, _done)
    assert msgs[-1]["action"] == "messages" and msgs[-1]["target"] == "today" and msgs[-1]["ok"] is True
    assert any(m.get("type") == "card" for m in msgs)
    await asyncio.sleep(0.05)
    assert d.tips.state.tried == ["today"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_word_for_the_day_with_no_calendar_offers_one_and_is_tried_only_by_the_tips_button(home, connect):
    """Nothing is connected: the word says so and asks which calendar to connect, which is not the day, so the word
    alone is no try. The tip's own button is, as for every tip: the person sent the words it put in the pill."""
    connect.answer("events", {"events": [], "more": False, "calendars": []})
    d = machine()
    server, r, w, _ = await _serve(d)
    await _ask(w, "today")
    msgs = await _events_until(r, _done)
    assert msgs[-1]["ok"] is False and msgs[-1]["text"] == "No calendar is connected yet."
    [asked] = [m for m in msgs if m.get("type") == "notice"]
    assert [a["label"] for a in asked["actions"]] == ["Google", "Outlook", "Another"]
    await asyncio.sleep(0.05)
    assert d.tips.state.tried == []
    await _say(w, {"type": "summon", "text": "today", "tip": True, "id": "today"})
    await _typed(d, w, r, "today")
    assert d.tips.state.tried == ["today"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_press_at_the_desk_is_not_the_word_desk_so_it_teaches_nothing(home):
    """The Tips card's x, a press on the Widgets card and its Reset send a desk op, which agentd answers on the line
    as it does a launcher word. Only the word `desk` is what the tip "Say desk to fold the cards" teaches: a person
    who pressed an x has not said it, and the app and a kept card would otherwise tick a tip they were never shown."""
    d = machine()
    server, r, w, _ = await _serve(d)
    for msg in ({"op": "set", "widget": "tips", "state": "off"}, {"op": "set", "widget": "machine", "state": "keep"},
                {"op": "keep", "widget": "watching"}, {"op": "reset"}):
        await _say(w, {"type": "desk", **msg})
        done = (await _events_until(r, _done))[-1]
        assert done["action"] == "desk", msg                      # it is still said on the line, as before
        await asyncio.sleep(0.05)
    assert d.tips.state.tried == []
    await _typed(d, w, r, "desk")                                 # the word is the word
    assert d.tips.state.tried == ["desk"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_launcher_word_that_failed_tries_nothing(home, monkeypatch):
    d = machine()
    monkeypatch.setattr(d.launcher, "run", lambda action: (False, "Could not."))
    server, r, w, _ = await _serve(d)
    await _typed(d, w, r, "desk")
    assert d.tips.state.tried == []
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_pausing_tries_the_tip_and_resuming_does_not(home):
    d = machine(provider=Scripted(ONE_TURN))
    server, r, w, _ = await _serve(d)
    await _typed(d, w, r, "resume claude")
    assert d.tips.state.tried == []
    await _typed(d, w, r, "pause claude")
    assert d.tips.state.tried == ["pause"]
    w.close()
    server.cancel()


def _tool_turn(error):
    return ("import json, sys\nsys.stdin.read()\n"
            "def out(o): print(json.dumps(o), flush=True)\n"
            "out({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 't1', 'name': "
            "'mcp__bombadil-os__create_app', 'input': {'title': 'Tickets', "
            "'qml': 'import QtQuick\\nItem {}\\n'}}]}})\n"
            "out({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 't1', "
            f"'content': 'ok', 'is_error': {error}}}]}}}})\n"
            "out({'type': 'result', 'result': 'done', 'session_id': 's1'})\n")


@pytest.mark.asyncio
@pytest.mark.parametrize("error, tried", [(False, ["make-an-app"]), (True, [])])
async def test_a_tool_the_turn_used_tries_the_tip_when_it_worked(home, error, tried):
    d = machine(provider=Scripted(_tool_turn(error)))
    server, r, w, _ = await _serve(d)
    await _ask(w, "I need to keep track of tickets")      # nothing like the tip's words
    await _read_until(r, "turn_end")
    assert d.tips.state.tried == tried
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_shell_command_tries_the_bang_tip(home):
    d = machine()
    server, r, w, _ = await _serve(d)
    await _ask(w, "!echo hello")
    await _read_until(r, "turn_end")
    assert d.tips.state.tried == ["bang"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_helpers_shell_command_is_not_the_person_typing_one(home):
    d = machine()
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "prompt", "text": "!echo hello", "asked_by": "builder"})
    await _read_until(r, "turn_end")
    assert d.tips.state.tried == [] and d.tips.state.days == []
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_turn_that_is_stopped_tries_esc_and_a_stop_with_nothing_running_does_not(home):
    d = machine(provider=Scripted(DESK_TURN))
    server, r, w, _, tool_w, _ = await _in_a_turn_with(d, "install docker and set it up")
    assert d.tips.state.tried == []
    await _say(w, {"type": "stop"})
    await _read_until(r, "turn_end")
    assert d.tips.state.tried == ["esc"]
    d.tips.state.tried.clear()
    await _typed(d, w, r, "stop")                               # the word, with nothing to stop
    assert d.tips.state.tried == []
    w.close(), tool_w.close()
    server.cancel()


@pytest.mark.asyncio
@pytest.mark.parametrize("how, tried", [
    ({"type": "stop"}, ["esc"]), ({"type": "cancel"}, ["esc"]), ("stop", ["esc"]), ("Stop it", None),
    ("undo", ["undo"]), ("restart", []), ("shutdown", []), ({"type": "setup_action", "id": "cancel"}, [])])
async def test_only_the_person_stopping_a_turn_is_the_esc_tip(home, monkeypatch, how, tried):
    """Undo, restart, shutdown and the setup card's cancel stop a turn too, and none of them is Esc."""
    d = machine(provider=Scripted(DESK_TURN))
    monkeypatch.setattr(d.launcher, "run", lambda action: (True, "Done."))      # restart and shutdown are not run
    server, r, w, _, tool_w, _ = await _in_a_turn_with(d, "install docker and set it up")
    if isinstance(how, dict):
        await _say(w, how)
    else:
        await _ask(w, how)
    if tried is None:                                       # "Stop it" is a sentence for the model, not the word
        await _say(w, {"type": "stop"})
        tried = ["esc"]
    if how in ("undo", "restart", "shutdown"):
        # These end the turn first and do their part after it: wait for that, however long the machine takes.
        await _events_until(r, lambda m: _done(m) and m.get("action") == how)
    else:
        await _read_until(r, "turn_end")
        await asyncio.sleep(0.1)
    assert d.tips.state.tried == tried
    w.close(), tool_w.close()
    server.cancel()



async def _in_a_turn_with(d, prompt):
    """The turn waits, and a second client stands in for its tools (as test_agentd's `_in_a_turn`)."""
    server, r, w, first = await _serve(d)
    tool_r, tool_w = await _connect(d)
    await _ask(w, prompt)
    await _events_until(r, lambda m: m.get("kind") == "text")
    return server, r, w, tool_r, tool_w, first


@pytest.mark.asyncio
@pytest.mark.parametrize("job, tried", [
    ({"kind": "timer", "seconds": 600, "title": "", "command": ""}, ["timer"]),
    ({"title": "Build", "command": "make"}, ["tests"]),
    ({"title": "Watch", "command": "true", "kind": "watch"}, [])])
async def test_a_job_the_turn_starts_tries_the_tip_for_that_kind(home, monkeypatch, job, tried):
    monkeypatch.setattr(agentd, "JOBS_POLL", 0.05)
    d = machine(provider=Scripted(DESK_TURN), stopper=procs.Stopper(grace=1.0), jobs=Jobs(runner=Systemd()))
    server, r, w, tool_r, tool_w, _ = await _in_a_turn_with(d, "keep an eye on it")
    await _say(tool_w, {"type": "job-tool", "id": "s", "turn": 1, "op": "start", **job})
    assert (await _events_until(tool_r, lambda m: m.get("type") == "job-result"))[-1]["ok"] is True
    assert d.tips.state.tried == tried
    await _say(w, {"type": "stop"})
    await _read_until(r, "turn_end")
    w.close(), tool_w.close()
    server.cancel()


# -- the desk card the tip about the desk waits for --

@pytest.mark.asyncio
async def test_a_plan_of_two_steps_is_a_card_seen(home):
    d = machine(provider=Scripted(PLANNED))
    server, r, w, _ = await _serve(d)
    assert d.tips.state.desk_seen is False and "desk" not in [t["id"] for t in d.tips.listing()]
    await _ask(w, "install ffmpeg and open the browser")
    # (the plan comes a step at a time, and one step is no card; it is told first, and the card is noted right after)
    await _events_until(r, lambda m: m.get("kind") == "plan" and len(m["steps"]) >= 2)
    async with asyncio.timeout(5):      # the plan is told first, and the card is noted right after it
        while not d.tips.state.desk_seen:
            await asyncio.sleep(0.01)
    assert "desk" in [t["id"] for t in d.tips.listing()]
    await _say(w, {"type": "stop"})
    await _read_until(r, "turn_end")
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_step_that_touches_the_system_is_a_card_seen(home):
    d = machine(provider=Scripted(SLOW_INSTALL), stopper=procs.Stopper(grace=1.0))
    server, r, w, _ = await _serve(d)
    await _ask(w, "install docker")
    assert d.tips.state.desk_seen is False
    await _events_until(r, lambda m: m.get("kind") == "status" and m.get("risk") == "system")
    assert d.tips.state.desk_seen is True                   # Now rises for it
    await _say(w, {"type": "stop"})
    await _read_until(r, "turn_end")
    w.close()
    server.cancel()


ONE_STEP = ("import json, sys\nsys.stdin.read()\n"
            "def out(o): print(json.dumps(o), flush=True)\n"
            "out({'type': 'assistant', 'message': {'content': [{'type': 'tool_use', 'id': 't1', 'name': 'TaskCreate',"
            " 'input': {'subject': 'Install ffmpeg', 'description': 'd'}}]}})\n"
            "out({'type': 'user', 'message': {'content': [{'type': 'tool_result', 'tool_use_id': 't1', 'content':"
            " 'Task #1 created successfully: Install ffmpeg'}]}})\n"
            "out({'type': 'result', 'result': 'done', 'session_id': 's1'})\n")


@pytest.mark.asyncio
async def test_a_plan_of_one_step_raises_no_card_so_it_is_not_one_seen(home):
    d = machine(provider=Scripted(ONE_STEP))
    server, r, w, _ = await _serve(d)
    await _ask(w, "install ffmpeg")
    msgs = await _read_until(r, "turn_end")
    assert {len(m["steps"]) for m in msgs if m.get("kind") == "plan"} == {1}      # (the plan, and again at the end)
    assert d.tips.state.desk_seen is False
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_machine_card_appearing_is_a_card_seen_and_not_appearing_is_not(home):
    d = machine()
    await d._vitals_send({"type": "vitals", "present": False, "rows": []})
    assert d.tips.state.desk_seen is False
    await d._vitals_send({"type": "vitals", "present": True, "rows": []})
    assert d.tips.state.desk_seen is True



@pytest.mark.asyncio
async def test_a_job_on_the_desk_is_a_card_seen_too(home, monkeypatch):
    monkeypatch.setattr(agentd, "JOBS_POLL", 0.05)
    d = machine(provider=Scripted(DESK_TURN), stopper=procs.Stopper(grace=1.0), jobs=Jobs(runner=Systemd()))
    server, r, w, tool_r, tool_w, _ = await _in_a_turn_with(d, "get me the ubuntu iso")
    assert d.tips.state.desk_seen is False
    await _start_job(tool_r, tool_w)
    await _eventually(lambda: d.tips.state.desk_seen)
    await _say(w, {"type": "stop"})
    await _read_until(r, "turn_end")
    w.close(), tool_w.close()
    server.cancel()


# -- the card turns after a turn that tried a tip --

@pytest.mark.asyncio
async def test_the_card_turns_a_while_after_a_turn_that_tried_a_tip_ends_and_not_before(home):
    d = machine()
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "summon", "text": "Make me a ticketing app", "tip": True, "id": "make-an-app"})
    await _ask(w, "Make me a ticketing app")
    await _read_until(r, "turn_end")
    ended = asyncio.get_running_loop().time()
    assert d.tips.state.tried == ["make-an-app"]
    turned = (await _events_until(r, _card, 5))[-1]
    assert asyncio.get_running_loop().time() - ended >= TIP_DELAY * 0.8
    assert turned["card"]["id"] == "picture" and turned["card"]["why"] == "Start here · 2 of 6"
    assert await _tips_heard(r, 1.0) == []
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_turn_that_tried_nothing_never_turns_the_card(home):
    d = machine()
    server, r, w, _ = await _serve(d)
    for text in ("tell me a joke", "and another"):
        await _ask(w, text)
        await _read_until(r, "turn_end")
    assert await _tips_heard(r, TIP_DELAY * 3) == []
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_card_waits_for_a_later_turn_that_begins_before_it_turns(home, monkeypatch):
    monkeypatch.setattr(agentd, "TIPS_TURN_AFTER", 0.6)
    slow = ("import json, sys, time\nsys.stdin.read()\ntime.sleep(1.2)\n"
            "print(json.dumps({'type': 'result', 'result': 'done', 'session_id': 's1'}), flush=True)\n")
    d = machine(provider=Scripted(slow))
    server, r, w, _ = await _serve(d)
    await _say(w, {"type": "summon", "text": "Make me a ticketing app", "tip": True, "id": "make-an-app"})
    await _ask(w, "Make me a ticketing app")
    await _read_until(r, "turn_end")
    await _ask(w, "and now something else")                 # begins before the card has turned
    during = await _read_until(r, "turn_end")
    assert not [m for m in during if m.get("type") == "tips"]
    assert (await _events_until(r, _card, 5))[-1]["card"]["id"] == "picture"      # after this turn, not in it
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_word_that_tried_the_tip_on_the_card_turns_the_card_after_it_with_no_turn(home, monkeypatch):
    t = tips_on()
    t.ready()
    t.tried(["make-an-app", "picture", "esc", "timer"])
    d = machine(tips=t)
    monkeypatch.setattr(d.launcher, "run", lambda action: (True, "Done."))
    server, r, w, first = await _serve(d)
    assert first["card"]["id"] == "machine" and first["card"]["why"] == "Start here · 5 of 6"
    await _ask(w, "how's the machine")
    assert [m for m in await _events_until(r, _done)][-1]["ok"] is True
    ended = asyncio.get_running_loop().time()
    turned = (await _events_until(r, _card, 5))[-1]
    assert asyncio.get_running_loop().time() - ended >= TIP_DELAY * 0.8
    assert turned["card"]["id"] == "bang" and turned["card"]["why"] == "Start here · 6 of 6"
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_word_that_tried_a_tip_not_on_the_card_leaves_the_card_where_it_is(home, monkeypatch):
    d = machine()
    monkeypatch.setattr(agentd.sysmap, "capture", lambda *a, **k: PICTURE)
    server, r, w, first = await _serve(d)
    assert first["card"]["id"] == "make-an-app"
    await _typed(d, w, r, "how am I connected")
    assert d.tips.state.tried == ["picture"]
    assert await _tips_heard(r, TIP_DELAY * 3) == []       # the card is the one it was: its tip was not tried
    w.close()
    server.cancel()
