"""Choosing Claude's model and effort: the daemon's side (the "model" message, the words, what is kept).

The pill's side is test_model_qml.py, the config file's test_config.py.
"""

import asyncio
import json
import time
from pathlib import Path

import pytest
from test_agentd import ONE_TURN, Spy, _ask, _client, _local_text, _read_until, _ready, _start

from bombadil import agentd, config, paths, providers, rest


@pytest.fixture(autouse=True)
def no_machine_captures(monkeypatch):
    monkeypatch.setattr(agentd.sysmap, "snapshot", lambda *a, **k: {})


class Picky(Spy):
    """A Claude whose 'CLI' records the model and effort each turn is started with."""

    def __init__(self, script=ONE_TURN, model="sonnet"):
        super().__init__(script, model=model)
        self.efforts = []

    def command(self, turn, workdir):
        self.efforts.append(self.effort)
        return super().command(turn, workdir)


def configured(text='provider = "claude"\n'):
    path = config.user_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


async def _send(w, msg):
    w.write((json.dumps(msg) + "\n").encode())
    await w.drain()


async def _heard(r, pred):
    while True:
        msg = json.loads(await asyncio.wait_for(r.readline(), 5))
        if pred(msg):
            return msg


async def _set(r, w, **choice):
    await _send(w, {"type": "model", "op": "set", **choice})
    return await _heard(r, lambda m: m.get("type") == "model" and m.get("reply"))


def rows():
    return [json.loads(line) for line in paths.turns_log().read_text().splitlines()]


async def _ended(d):
    """The row of a turn is written after its turn_end."""
    for _ in range(200):
        if d.current is None:
            return
        await asyncio.sleep(0.02)


@pytest.mark.asyncio
async def test_a_bar_hears_what_is_chosen_and_every_bar_hears_a_change(home):
    d = agentd.AgentD(Picky(), agentd._NoSnapshots())
    server, r, w = await _start(d)
    r2, w2 = await _client(d.socket_path)
    await _send(w2, {"type": "bar", "idle": False})
    first = await _heard(r2, lambda m: m.get("type") == "model")
    assert (first["provider"], first["chosen"], first["name"], first["model"], first["effort"]) == (
        "claude", True, "Sonnet", "sonnet", "default")
    assert [m["id"] for m in first["models"]] == ["fable", "opus", "sonnet", "haiku"]
    assert [e["id"] for e in first["efforts"]] == ["default", "low", "medium", "high", "xhigh", "max"]
    got = await _set(r, w, model="opus")
    assert got["ok"] and got["text"] == 'Using Opus from the next message. Say "use sonnet" to go back.'
    seen = await _heard(r2, lambda m: m.get("type") == "model" and m["model"] == "opus")
    assert seen["name"] == "Opus"
    got = await _set(r, w, effort="high")
    assert got["ok"] and got["text"] == 'High effort from the next message. Say "effort default" to go back.'
    assert (await _heard(r2, lambda m: m.get("type") == "model" and m["effort"] == "high"))["effort_word"] == "high"
    w.close()
    w2.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_choice_runs_the_next_turns_and_is_kept_in_the_config(home):
    configured()
    p = Picky()
    d = agentd.AgentD(p, agentd._NoSnapshots())
    server, r, w = await _start(d)
    await _set(r, w, model="fable")
    ok, text = await _local_text(r, w, "extra high effort")
    assert ok and text.startswith("X-high effort from the next message.")
    await _ask(w, "a hard one")
    await _read_until(r, "turn_end")
    await _ended(d)
    assert (p.models, p.efforts) == (["fable"], ["xhigh"])
    cfg = config.load()
    assert (cfg.model_for("claude"), cfg.effort_for("claude")) == ("fable", "xhigh")
    assert (rows()[-1]["model"], rows()[-1]["effort"]) == ("fable", "xhigh")
    await _set(r, w, effort="default")
    await _ask(w, "an easy one")
    await _read_until(r, "turn_end")
    await _ended(d)
    assert p.efforts[-1] is None and "effort" not in rows()[-1]
    assert config.load().effort_for("claude") is None
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_row_of_a_turn_says_what_it_started_with_whatever_is_chosen_meanwhile(home):
    slow = "import sys, time\nsys.stdin.read()\ntime.sleep(1.5)\n" + ONE_TURN.split("sys.stdin.read()", 1)[1]
    d = agentd.AgentD(Picky(slow), agentd._NoSnapshots())
    server, r, w = await _start(d)
    await _ask(w, "slow one")
    await _read_until(r, "turn_start")
    for _ in range(200):
        if d.proc is not None:
            break
        await asyncio.sleep(0.02)
    await _set(r, w, model="opus", effort="max")
    await _read_until(r, "turn_end")
    await _ended(d)
    assert rows()[-1]["model"] == "sonnet" and "effort" not in rows()[-1]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_choice_made_by_hand_in_the_file_is_taken_at_the_next_turn(home):
    path = configured()
    p = Picky()
    d = agentd.AgentD(p, agentd._NoSnapshots())
    server, r, w = await _start(d)
    await asyncio.sleep(0.02)   # (the file's time must differ)
    path.write_text('provider = "claude"\n[models]\nclaude = "haiku"\n[effort]\nclaude = "low"\n')
    await _ask(w, "hello")
    await _read_until(r, "turn_end")
    assert (p.models, p.efforts) == (["haiku"], ["low"])
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_an_unknown_choice_is_refused(home):
    d = agentd.AgentD(Picky(), agentd._NoSnapshots())
    server, r, w = await _start(d)
    for bad in ({"model": "gpt-9"}, {"effort": "extreme"}, {}):
        got = await _set(r, w, **bad)
        assert not got["ok"] and got["model"] == "sonnet" and got["effort"] == "default"
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_codex_and_the_others_have_nothing_to_choose(home):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    ok, text = await _local_text(r, w, "effort high")
    assert not ok and text == "Effort is a Claude setting; this machine is set to use Fake."
    ok, text = await _local_text(r, w, "model")
    assert ok and text == "This machine uses Fake. The choice of model and effort is for Claude."
    got = await _heard(r, lambda m: m.get("type") == "model" and m.get("open"))
    assert got["models"] == [] and got["name"] == "Fake"
    assert d.provider.effort is None
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_word_model_says_what_answers_and_opens_the_card(home):
    d = agentd.AgentD(Picky(), agentd._NoSnapshots())
    server, r, w = await _start(d)
    ok, text = await _local_text(r, w, "which model?")
    assert ok and text == "Claude uses Sonnet, with default effort."
    assert (await _heard(r, lambda m: m.get("type") == "model" and m.get("open")))["model"] == "sonnet"
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_agent_changes_it_only_inside_a_turn_the_person_asked_for(home, monkeypatch):
    configured()
    d = agentd.AgentD(Picky(), agentd._NoSnapshots())
    server, r, w = await _start(d)

    async def not_the_person(writer):
        return False
    monkeypatch.setattr(d, "_persons", not_the_person)

    async def may(origin="typed", asked_by=None, routine=False, running=True, of_turn=True):
        d.current = 7 if running else None
        d._facts = agentd._Facts("log", 7, 0.0, origin, asked_by)
        d._routines = {7: object()} if routine else {}
        with monkeypatch.context() as m:
            m.setattr(agentd, "_peer_pid", lambda writer: 4242)
            m.setattr(d, "_of_turn", lambda pid: of_turn and pid == 4242)
            try:
                return await d._may_pick(None)
            finally:
                d.current, d._routines = None, {}

    assert await may("typed") and await may("cli") and await may("button")
    assert not await may(running=False)                 # something a turn left running
    assert not await may(of_turn=False)                 # the same, while the person's next turn runs
    assert not await may("routine", routine=True)
    assert not await may("app") and not await may("session", asked_by="claude web")
    assert not await may("loop")
    got = await _set(r, w, model="fable")
    assert not got["ok"] and got["model"] == "sonnet"
    # The words are held to the same rule as the message: nothing is chosen, and nothing is written.
    for words in ("use fable", "effort max"):
        await _ask(w, words)
        refused = await _heard(r, lambda m: m.get("kind") == "error")
        assert refused["text"] == agentd.MAY_NOT_PICK
    assert (d.provider.model, d.provider.effort) == ("sonnet", None)
    cfg = config.load()
    assert (cfg.model_for("claude"), cfg.effort_for("claude")) == ("sonnet", None)
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_process_is_of_the_turn_by_its_scope_or_without_one_by_the_process_tree(home, monkeypatch):
    d = agentd.AgentD(Picky(), agentd._NoSnapshots())
    scopes = {1: Path("/sys/fs/cgroup/x/bombadil-turn-9-7-1.scope"), 2: Path("/sys/fs/cgroup/x/bombadil-job-3.scope")}
    monkeypatch.setattr(agentd.procs, "cgroup_of", scopes.get)
    d._unit = "bombadil-turn-9-7-1"
    assert d._of_turn(1) and not d._of_turn(2) and not d._of_turn(3)
    d._unit = None
    monkeypatch.setattr(d, "_in_turn", lambda pid: pid == 3)
    assert d._of_turn(3) and not d._of_turn(1)


@pytest.mark.asyncio
async def test_resume_does_not_bring_back_the_limit_of_a_model_that_is_not_chosen(home):
    rest.set_limit("claude", rest.Limit("limit", "seven_day_opus", time.time() + 3600))
    d = agentd.AgentD(Picky(model="sonnet"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    ok, _ = await _local_text(r, w, "pause claude")
    assert ok and d.access == "resting"
    ok, text = await _local_text(r, w, "resume claude")
    assert ok and text == "Claude is back." and d.access == "ready"
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_choosing_the_model_that_is_at_its_limit_says_so(home):
    rest.set_limit("claude", rest.Limit("limit", "seven_day_opus", time.time() + 3600))
    d = agentd.AgentD(Picky(model="sonnet"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    got = await _set(r, w, model="opus")
    assert got["ok"] and d.access == "resting"
    assert got["text"].startswith("Claude is at its Opus limit") and 'Say "use sonnet" to go on now.' in got["text"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_choice_the_file_cannot_take_says_it_will_not_outlive_a_restart(home):
    path = configured('provider = "claude"\nmodels.claude = "sonnet"\n')   # valid, and not editable safely
    d = agentd.AgentD(Picky(), agentd._NoSnapshots())
    server, r, w = await _start(d)
    ok, text = await _local_text(r, w, "use opus")
    assert ok and text.endswith("I couldn't write it to config.toml, so it holds only until the computer restarts.")
    assert d.provider.model == "opus" and path.read_text().endswith('models.claude = "sonnet"\n')
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_pick_does_not_lose_an_edit_made_by_hand_since_the_last_turn(home):
    path = configured()
    d = agentd.AgentD(Picky(), agentd._NoSnapshots())
    server, r, w = await _start(d)
    await asyncio.sleep(0.02)   # (the file's time must differ)
    path.write_text('provider = "claude"\n[effort]\nclaude = "low"\n')
    ok, text = await _local_text(r, w, "model")
    assert ok and text == "Claude uses Sonnet, with low effort."
    await _set(r, w, model="opus")
    cfg = config.load()
    assert (cfg.model_for("claude"), cfg.effort_for("claude")) == ("opus", "low")
    assert (d.provider.model, d.provider.effort) == ("opus", "low")
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_hand_edit_off_the_limited_model_ends_the_rest(home):
    path = configured('provider = "claude"\n[models]\nclaude = "opus"\n')
    rest.set_limit("claude", rest.Limit("limit", "seven_day_opus", time.time() + 3600))
    d = agentd.AgentD(Picky(model="opus"), agentd._NoSnapshots())
    server, r, w = await _start(d, "resting")
    await asyncio.sleep(0.02)   # (the file's time must differ)
    path.write_text('provider = "claude"\n[models]\nclaude = "sonnet"\n')
    ok, text = await _local_text(r, w, "model")
    assert ok and text == "Claude uses Sonnet, with default effort." and d.access == "ready"
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_chip_and_the_line_name_the_version_once_an_answer_has(home):
    script = (
        "import json, sys\nsys.stdin.read()\n"
        "print(json.dumps({'type': 'system', 'subtype': 'init', 'session_id': 's1', 'model': 'claude-fable-5-2',\n"
        "                  'mcp_servers': [{'name': 'bombadil-os', 'status': 'connected'}]}), flush=True)\n"
        "print(json.dumps({'type': 'system', 'subtype': 'model_fallback', 'fallback_model': 'claude-fable-5-1',\n"
        "                  'content': 'Switched to Fable 5.1 because Fable 5.2 is not available'}), flush=True)\n"
        "print(json.dumps({'type': 'result', 'result': 'done', 'session_id': 's1'}), flush=True)\n"
    )
    d = agentd.AgentD(Picky(script, model="fable"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    assert d._model_msg()["name"] == "Fable"
    await _ask(w, "hello")
    seen = await _read_until(r, "turn_end")
    await _ended(d)
    # The person hears, in the CLI's words, that another model answered, and the row and the chip name that one.
    assert any(m.get("kind") == "status" and m.get("text") == "Switched to Fable 5.1 because Fable 5.2 is not available"
               for m in seen)
    assert rows()[-1]["model"] == "claude-fable-5-1"
    assert d._model_msg()["name"] == "Fable 5.1"
    ok, text = await _local_text(r, w, "model")
    assert ok and text == "Claude uses Fable 5.1, with default effort."
    await _set(r, w, model="opus")
    assert d._model_msg()["name"] == "Opus"                          # an answer of another family names nothing
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_choosing_another_model_goes_on_past_one_models_weekly_limit(home):
    rest.set_limit("claude", rest.Limit("limit", "seven_day_opus", time.time() + 3600))
    p = Picky(model="opus")
    d = agentd.AgentD(p, agentd._NoSnapshots())
    server, r, w = await _start(d, "resting")
    got = await _set(r, w, model="sonnet")
    assert got["ok"] and d.access == "ready"
    assert rest.current("claude").kind == "seven_day_opus"            # still on file, with its time
    await _ask(w, "hello")
    await _read_until(r, "turn_end")
    assert p.models == ["sonnet"]
    await _ended(d)
    await _set(r, w, model="opus")
    assert d.access == "resting"                                     # without asking the account again
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_limit_of_the_whole_plan_holds_whatever_is_chosen(home):
    rest.set_limit("claude", rest.Limit("limit", "seven_day", time.time() + 3600))
    d = agentd.AgentD(Picky(model="opus"), agentd._NoSnapshots())
    server, r, w = await _start(d, "resting")
    await _set(r, w, model="sonnet")
    assert d.access == "resting"
    w.close()
    server.cancel()


@pytest.mark.parametrize("model, result, text, said", [
    ("fable", {"api_error": "model_requires_usage_credits"}, "Usage credits required", True),
    ("opus", {}, "There's an issue with the selected model (opus). It may not exist.", True),
    ("sonnet", {"api_error": "model_requires_usage_credits"}, "Usage credits required", False),
    ("opus", {}, "API Error: 500", False),
])
def test_a_model_that_cannot_be_had_says_how_to_go_back(home, model, result, text, said):
    d = agentd.AgentD(Picky(model=model), agentd._NoSnapshots())
    d._turn_provider = d.provider
    assert d._way_back(result, text) == (' Say "use sonnet" to go back.' if said else "")


@pytest.mark.asyncio
async def test_a_choice_made_before_an_ai_is_picked_does_not_pick_one(home):
    d = agentd.AgentD(Picky(), agentd._NoSnapshots(), chosen=False)
    server = asyncio.create_task(d.serve())
    await _ready(d, "choose")
    r, w = await _client(d.socket_path)
    await _local_text(r, w, "use opus")
    assert not config.user_config_path().exists() and d.provider.model == "opus"
    assert d._model_msg()["name"] == ""                              # no chip before there is an AI
    w.close()
    server.cancel()
