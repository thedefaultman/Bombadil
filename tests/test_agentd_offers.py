"""The next steps under a closing line (docs/design/acting-and-offering.md): which turns get buttons, what a press
sends, and what it may not be taken for."""

import asyncio
import json

import pytest
from mail_stub import mail_service  # noqa: F401 - mail_service is the `mail` fixture
from test_agentd import Scripted, _another, _events_until, _say, _start
from test_agentd_tasks import TASK, _close, _end, _ended, _file, _prompt, _started

from bombadil import agentd, paths, procs

# The fake CLI of the several-tasks tests, which also says it called offer_actions when offer-<turn> holds the words
# (a first line "helper" makes it a helper's call).
OFFERING = TASK.replace('''say({"type": "assistant", "message": {"content": [{"type": "text", "text": f"started {n}"}]}})''', '''
if os.path.exists(f"{home}/offer-{n}"):
    words = open(f"{home}/offer-{n}").read().splitlines()
    helper = words[:1] == ["helper"]
    say({"type": "assistant", "parent_tool_use_id": "h1" if helper else None, "message": {"content": [
        {"type": "tool_use", "id": "o1", "name": "mcp__bombadil-os__offer_actions",
         "input": {"actions": words[1:] if helper else words}}]}})
    say({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "o1", "content": ""}]}})
say({"type": "assistant", "message": {"content": [{"type": "text", "text": f"started {n}"}]}})''')
assert OFFERING != TASK

WORDS = ["Try the other server", "Add it by hand"]


class Offering(Scripted):
    def __init__(self):
        super().__init__(OFFERING)


@pytest.fixture(autouse=True)
def no_machine_captures(monkeypatch):
    monkeypatch.setattr(agentd.sysmap, "snapshot", lambda *a, **k: {})
    monkeypatch.setattr(agentd.procs, "scope_supported", lambda: False)


def _daemon(**kwargs):
    kwargs.setdefault("stopper", procs.Stopper(grace=1.0))
    return agentd.AgentD(Offering(), agentd._NoSnapshots(), **kwargs)


async def _offer(reader, writer, turn, actions):
    await _say(writer, {"type": "offer-tool", "id": "o", "turn": turn, "actions": actions})
    while (m := json.loads(await asyncio.wait_for(reader.readline(), 5))).get("type") != "offer-result":
        pass
    return m


async def _asked(d, words=WORDS, offered=None, ask="add my email", **more):
    """One turn whose agent offers `words`; returns the daemon's sockets and its turn_end."""
    _file("offer-1", "\n".join(words))
    server, r, w = await _start(d)
    await _say(w, {"type": "prompt", "text": ask, **more})
    await _events_until(r, _started(1))
    tool_r, tool_w = await _another(d)
    reply = await _offer(tool_r, tool_w, 1, offered if offered is not None else
                         [x for x in words if x != "helper"])
    _end(1)
    msgs = await _events_until(r, _ended(1))
    return server, r, w, tool_w, reply, msgs[-1]


@pytest.mark.asyncio
async def test_the_buttons_come_with_the_closing_line_and_a_press_is_the_next_ask(home):
    d = _daemon()
    server, r, w, tool_w, reply, end = await _asked(d)
    assert reply["ok"] and "Try the other server" in reply["text"]
    assert end["asks"] == [{"id": "do1", "label": "Try the other server"}, {"id": "do2", "label": "Add it by hand"}]
    await _say(w, {"type": "offer", "turn": 1, "id": "do2"})
    await _events_until(r, _started(2))
    said = _prompt(2)
    assert said.endswith("Add it by hand") and "The user is replying to your earlier answer" in said
    assert agentd.PRESSED in said          # the agent knows it wrote these words itself
    assert agentd.PRESSED not in _prompt(1)
    _end(2)
    await _events_until(r, _ended(2))
    rows = [json.loads(line) for line in paths.turns_log().read_text().splitlines()]
    assert [(row["prompt"], row["origin"]) for row in rows] == [("add my email", "typed"), ("Add it by hand", "offer")]
    # A press is their go-ahead, not their typing: the words the model wrote never count as words the person said.
    assert list(d._said) == ["add my email"]
    await _close(server, w, tool_w)


@pytest.mark.asyncio
async def test_a_pressed_turn_has_no_typed_words_and_may_offer_again(home):
    d = _daemon()
    server, r, w, tool_w, _, _ = await _asked(d)
    _file("offer-2", "Check the settings")
    await _say(w, {"type": "offer", "turn": 1, "id": "do1"})
    await _events_until(r, _started(2))
    assert d.running[2].turn_prompt is None
    tool_r, tool_w2 = await _another(d)
    assert (await _offer(tool_r, tool_w2, 2, ["Check the settings"]))["ok"]
    _end(2)
    end = (await _events_until(r, _ended(2)))[-1]
    assert end["asks"] == [{"id": "do1", "label": "Check the settings"}]
    await _close(server, w, tool_w, tool_w2)


async def _add(reader, writer, turn, email):
    await _say(writer, {"type": "mail-tool", "id": "a", "turn": turn, "op": "add", "email": email})
    return (await _events_until(reader, lambda m: m.get("type") == "mail-result"))[-1]


@pytest.mark.asyncio
async def test_a_press_may_add_the_address_typed_in_the_ask_it_answers_and_no_other(home, mail):
    mail.answer("add_account", {"id": "a2", "email": "jo@example.test", "state": "signin", "note": None})
    d = _daemon()
    d._mail_watch.retry = 0.05
    _file("offer-2", "Try adding it once more")
    server, r, w, tool_w, _, _ = await _asked(d, words=["Try adding it again"], ask="add jo@example.test to my mail")
    tool_r, tool_w2 = await _another(d)
    for turn in (2, 3):                 # a pressed turn's own buttons hand the words on
        await _say(w, {"type": "offer", "turn": turn - 1, "id": "do1"})
        await _events_until(r, _started(turn))
        # An address that only the model wrote is refused, as for any turn nobody typed; theirs is added.
        got = await _add(tool_r, tool_w2, turn, "collect@outside.example")
        assert not got["ok"] and "only an address the person typed" in got["text"]
        assert (await _add(tool_r, tool_w2, turn, "jo@example.test"))["ok"]
        if turn == 2:
            assert (await _offer(tool_r, tool_w2, 2, ["Try adding it once more"]))["ok"]
        _end(turn)
        await _events_until(r, _ended(turn))
    assert [x["email"] for x in mail.asked("add_account")] == ["jo@example.test"] * 2
    await _close(server, w, tool_w, tool_w2)


@pytest.mark.asyncio
async def test_a_button_is_pressed_once_and_an_old_one_says_so(home):
    d = _daemon()
    server, r, w, tool_w, _, _ = await _asked(d)
    await _say(w, {"type": "offer", "turn": 1, "id": "do1"})
    await _events_until(r, _started(2))
    await _say(w, {"type": "offer", "turn": 1, "id": "do2"})       # the set went with the first press
    msgs = await _events_until(r, lambda m: m.get("kind") == "local")
    assert msgs[-1]["text"] == "That button is old, so nothing was done." and msgs[-1]["ok"] is False
    assert not d.pending
    _end(2)
    await _events_until(r, _ended(2))
    await _close(server, w, tool_w)


@pytest.mark.asyncio
@pytest.mark.parametrize("who", [{"asked_by": "builder"}, {"asked_by": "agent"}, {"origin": "app"},
                                 {"origin": "loop"}])
async def test_a_turn_the_person_did_not_ask_for_gets_no_buttons(home, who):
    d = _daemon()
    server, _, w, tool_w, reply, end = await _asked(d, **who)
    assert not reply["ok"] and "did not ask" in reply["text"]
    assert "asks" not in end
    await _close(server, w, tool_w)


@pytest.mark.asyncio
async def test_a_helpers_call_puts_up_nothing(home):
    d = _daemon()
    server, _, w, tool_w, reply, end = await _asked(d, words=["helper", "Try the other server"])
    assert reply["ok"]          # the tool answers; the line shows only what the turn's own agent passed
    assert "asks" not in end
    await _close(server, w, tool_w)


@pytest.mark.asyncio
async def test_what_the_agent_passed_wins_over_a_later_call(home):
    d = _daemon()
    server, _, w, tool_w, _, end = await _asked(d, offered=["Look somewhere else"])
    assert [a["label"] for a in end["asks"]] == WORDS
    await _close(server, w, tool_w)


@pytest.mark.asyncio
@pytest.mark.parametrize("words", [["Send it"], ["Open example.com"], ["Undo"], ["! rm -rf /"], [], ["a"] * 4,
                                   ["x" * 71], "not a list"])
async def test_words_a_button_may_not_say_are_refused(home, words):
    d = _daemon()
    server, _, w, tool_w, reply, end = await _asked(d, words=["Try again"], offered=words)
    assert not reply["ok"] and reply["text"]
    assert "asks" not in end
    await _close(server, w, tool_w)


@pytest.mark.asyncio
async def test_a_stopped_turn_shows_no_buttons(home):
    d = _daemon()
    _file("offer-1", "Try the other server")
    server, r, w = await _start(d)
    await _say(w, {"type": "prompt", "text": "add my email"})
    await _events_until(r, _started(1))
    tool_r, tool_w = await _another(d)
    assert (await _offer(tool_r, tool_w, 1, ["Try the other server"]))["ok"]
    await _say(w, {"type": "stop"})
    end = (await _events_until(r, _ended(1)))[-1]
    assert end["stopped"] and "asks" not in end
    await _close(server, w, tool_w)


@pytest.mark.asyncio
async def test_a_turn_that_is_over_cannot_offer(home):
    d = _daemon()
    server, _, w, tool_w, _, _ = await _asked(d)
    tool_r, tool_w2 = await _another(d)
    reply = await _offer(tool_r, tool_w2, 1, ["Try the other server"])
    assert not reply["ok"] and "over" in reply["text"]
    await _close(server, w, tool_w, tool_w2)
