"""The hands in the browser through a real agentd: the tools in the turn that is running, the line above the pill, the
row "You have the browser" and its Done, what the next turn is told, Stop, and what is written down.

The browser service is tests/browserd_stub.py on the real socket, so none of this needs a browser. What the broker
answers in each case is in tests/test_browser_tools.py; here it is that agentd asks it the right things at the right
time.
"""

import asyncio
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

from bombadil import agentd, paths, procs
from bombadil.browserd import tools as browser_tools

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
async def test_the_hands_keep_off_the_browser_while_slack_is_being_connected(browserd):
    async with Bar() as bar:
        await bar.ask("open example.com")
        bar.d.connect_says._flows["slack"] = object()
        assert await bar.tool("open", url="https://example.com/") == (False, browser_tools.BUSY)
        bar.d.connect_says._flows.pop("slack")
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
        await bar.ask("look at this page, then open notes")

        async def calls(tool, **given):
            name = {"kind": "tool", "name": f"mcp__bombadil-os__{tool}", "input": given, "id": tool}
            await bar.d._on_event(name, None, {}, None, False)
            await bar.d._on_event({"kind": "tool_result", "id": tool, "output": "ok", "error": False}, None, {}, None, False)
        for tool, given in (("open_app", {"name": "notes"}), ("show_panel", {"name": "terminal"})):
            assert (await bar.tool("look"))[0]
            await calls(tool, **given)
            browserd.sets(holder="person", why="hidden")
            await until(lambda: browserd.hand is None)
        assert bar.said(type="wheel") == [] and (await bar.tool("look"))[0]
        bar.d.hands._hid_until = 0.0                                # a while later
        await calls("show_panel", name="browser")                   # its own panel in front is not in its way
        browserd.sets(holder="person", why="hidden")
        assert await bar.hears(lambda m: m.get("type") == "wheel") == ROW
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
            "t5": "[page not kept]"}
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


# -- the end of agentd --

DAEMON = """
import sys
sys.path[:0] = {paths!r}
from bombadil import agentd, providers
from test_agentd import Scripted
providers.get = lambda name, model=None: Scripted({script!r})
sys.exit(agentd.main([]))
"""


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["machine", "person", "acting"])
async def test_agentd_exits_on_sigterm_with_a_watch_open_and_lets_go_of_the_page(browserd, home, state):
    """The watch is a call that is open for twenty seconds at a time. An agentd that waited for it would be killed by
    systemd, and the page would keep its frame until the hand's lease ran out."""
    here = Path(__file__).resolve().parent
    code = DAEMON.format(paths=[str(here), str(here.parent / "src")], script=WAITS)
    env = {**os.environ, "BOMBADIL_PROVIDER": "claude"}
    proc = subprocess.Popen(  # noqa: ASYNC220 - it only starts it
        [sys.executable, "-c", code], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    try:
        sock = home / "run" / "agentd.sock"
        await until(sock.exists, 20)
        r, w = await _client(sock)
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
