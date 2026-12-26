"""The reading panel's reader of turns.jsonl (bombadil/conversation.py) and what agentd says about it: pages of asks and
whole answers, one turn's steps, the Copy buttons, a Reply to an older answer, and the word "chat"."""

import asyncio
import json

import pytest
from test_agentd import Scripted, _ask, _read_until, _start

from bombadil import agentd, conversation, launcher, notifications, paths, providers


@pytest.fixture(autouse=True)
def no_machine_captures(monkeypatch):
    monkeypatch.setattr(agentd.sysmap, "snapshot", lambda *a, **k: {})


def _turn_log(name, events):
    log = paths.state_dir() / "turns" / name
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("".join(json.dumps({"type": "event", **e}) + "\n" for e in events))
    return log


def _row(prompt, result="Done.", *, at=0, session="s1", ok=True, name="", events=(), **more):
    """A finished turn in turns.jsonl, with its own log."""
    name = name or f"{1_790_000_000_000 + at}-{at}"
    log = _turn_log(f"{name}.jsonl", events)
    row = {"t": 1_790_000_000.0 + at, "prompt": prompt, "result": result, "ok": ok, "session": session,
           "provider": "claude", "model": "claude-opus-4-1", "seconds": 12.4, "details": str(log), "id": name,
           "tools": {"n": sum(e.get("kind") == "tool" for e in events)}, **more}
    paths.turns_log().parent.mkdir(parents=True, exist_ok=True)
    with paths.turns_log().open("a") as f:
        f.write(json.dumps(row) + "\n")
    return name


def asks(page):
    return [e["ask"] for e in page["entries"]]


# -- pages --

def test_a_page_is_the_asks_and_whole_answers_oldest_first_and_nothing_else(home):
    _row("one", at=1)
    _row("two", "Use a **timer**.\n\n- a\n- b", at=2)
    with paths.turns_log().open("a") as f:
        for extra in ({"kind": "local", "prompt": "open files", "result": "Opened."}, {"prompt": "do it", "routine": "r"},
                      {"prompt": "cut off", "requeued": True}, {"prompt": "  "}):
            f.write(json.dumps(extra) + "\n")
        f.write("{not json\n")
    page = conversation.page()
    assert asks(page) == ["one", "two"] and page["more"] is False and page["session"] == "s1"
    second = page["entries"][1]
    assert [b["kind"] for b in second["blocks"]] == ["p", "li", "li"]
    assert (second["model"], second["seconds"], second["note"], second["failed"]) == ("Opus", 12, "", False)


def test_a_page_stops_where_it_is_asked_to_and_says_there_is_more(home):
    ids = [_row(f"ask {i}", at=i) for i in range(5)]
    page = conversation.page(limit=2)
    assert asks(page) == ["ask 3", "ask 4"] and page["more"]
    older = conversation.page(before=ids[3], limit=2)
    assert asks(older) == ["ask 1", "ask 2"] and older["more"]
    assert asks(conversation.page(before=ids[1], limit=2)) == ["ask 0"]
    assert conversation.page(before="no-such", limit=2)["entries"] == []


def test_the_first_answer_of_a_new_conversation_of_the_ais_is_marked(home):
    _row("a", at=1, session="s1")
    _row("!ls", "x", at=2, session="s9", provider="shell")   # a command is not the AI's conversation
    _row("b", at=3, session=None, ok=False, result="")
    _row("c", at=4, session="s1")
    _row("d", at=5, session="s2")
    assert [(e["ask"], e["fresh"]) for e in conversation.page()["entries"]] == [
        ("a", False), ("!ls", False), ("b", False), ("c", False), ("d", True)]


def test_what_the_machine_put_beside_the_words_is_not_shown(home):
    _row("[Screen]\nwindow: a page\n\nwhat is this?", at=1)
    _row("[from app notes] summarise this", at=2)
    _row("[asked by reviewer on proj]\n\nrun the tests", at=3)
    page = conversation.page()
    assert asks(page) == ["what is this?", "summarise this", "run the tests"]
    assert [e["app"] for e in page["entries"]] == ["", "notes", ""]


def test_a_command_of_theirs_is_shown_as_it_printed_and_a_failed_turn_as_the_sentence_it_closed_with(home):
    _row("!ls -l", "a\n**b**\n(exit 2)", at=1, provider="shell", model=None, ok=False)
    _row("fix it", "API Error: 500 {raw}", at=2, ok=False,
         events=[{"kind": "error", "text": "Claude could not reach its server; check the connection"}])
    _row("and this", "", at=3, ok=False)
    _row("stop me", "", at=4, stopped=True, ok=None)
    _row("quiet", "", at=5, summary="Installed ffmpeg.")
    one, two, three, four, five = conversation.page()["entries"]
    assert one["blocks"] == [{"kind": "code", "lang": "", "text": "a\n**b**\n(exit 2)"}] and one["model"] == ""
    assert two["note"] == "Claude could not reach its server; check the connection" and two["blocks"] == []
    assert three["note"] == "It did not finish." and three["failed"]
    assert four["note"] == "Stopped." and not four["failed"]
    assert five["note"] == "Installed ffmpeg."


def test_hidden_characters_never_reach_the_panel_or_the_clipboard(home):
    n = _row("say \u202ethis", "run `rm\u200b -rf` now", at=1)
    [entry] = conversation.page()["entries"]
    assert entry["ask"] == "say this"
    assert conversation.copy_text(n) == "run `rm -rf` now"


# -- what it did --

STEPS = [
    {"kind": "tool", "id": "t1", "name": "Bash", "input": {"command": "lsblk -o NAME"}, "because": "To find the disk"},
    {"kind": "tool_result", "id": "t1", "output": "NAME\nsda", "error": False},
    {"kind": "tool", "id": "t2", "name": "Bash", "input": {"command": "bash -lc 'false'"}},
    {"kind": "tool_result", "id": "t2", "output": "x" * 9000, "error": True, "exit_code": 1},
    {"kind": "tool", "id": "t3", "name": "Bash", "input": {"command": "sleep 60"}},
    {"kind": "tool_result", "id": "t3", "output": "", "error": True, "exit_code": -2},
    {"kind": "tool", "id": "t4", "name": "Write", "input": {"file_path": "/tmp/a.sh", "content": "echo"}},
    {"kind": "turn_end", "irreversible": True, "read": [{"label": "example.com", "outside": True}]},
]


def test_what_it_did_is_each_step_in_plain_words_with_the_exact_command_under_it(home):
    n = _row("set it up", at=1, events=STEPS)
    [entry] = conversation.page()["entries"]
    assert entry["steps"]
    found = conversation.steps(n)
    words = [(s["words"], s["command"], s["outcome"]) for s in found["steps"]]
    assert words[0][1:] == ("lsblk -o NAME", "") and words[1][1:] == ("false", "failed (exit 1)")
    assert words[2][2] == "stopped" and words[3][1] == "write /tmp/a.sh"
    assert all(s["words"] for s in found["steps"])
    assert found["steps"][0]["why"] == "To find the disk" and found["steps"][0]["output"] == "NAME\nsda"
    assert len(found["steps"][1]["output"]) <= conversation.OUTPUT_CHARS + 3 and "…" in found["steps"][1]["output"]
    assert found["irreversible"] and found["read"] == [{"label": "example.com", "outside": True, "origin": ""}]


def test_a_command_of_theirs_has_its_output_as_one_step(home):
    n = _row("!make", "built", at=1, provider="shell", events=[
        {"kind": "output", "text": "building"},
        {"kind": "tool_result", "id": "shell", "output": "building\nbuilt", "error": False, "exit_code": 0}])
    assert conversation.page()["entries"][0]["steps"]
    assert conversation.steps(n)["steps"] == [{"words": "Ran your command", "command": "make", "risk": "", "why": "",
                                              "after": "", "output": "building\nbuilt", "outcome": ""}]


def test_only_agentds_own_turn_logs_are_read(home, tmp_path):
    outside = tmp_path / "elsewhere.jsonl"
    outside.write_text(json.dumps({"kind": "tool", "id": "t", "name": "Bash", "input": {"command": "cat key"}}) + "\n")
    n = _row("a", at=1, events=STEPS, details=str(outside))
    assert conversation.steps(n)["missing"] and conversation.steps(n)["steps"] == []
    assert not conversation.page()["entries"][0]["steps"]


# -- Copy --

def test_copy_takes_a_whole_answer_one_code_block_or_one_steps_command(home):
    long = "Intro.\n\n```sh\nls\n```\n\n" + "more " * 5000
    n = _row("how", long, at=1, events=STEPS)
    assert conversation.copy_text(n) == long.strip()
    assert conversation.copy_text(n, block=1) == "ls"
    assert conversation.copy_text(n, block=0) == "" and conversation.copy_text(n, block=99) == ""
    assert conversation.copy_text(n, step=0) == "lsblk -o NAME" and conversation.copy_text(n, step=99) == ""
    assert conversation.copy_text("no-such") == ""


# -- a Reply --

def test_a_reply_says_which_answer_and_quotes_it_when_the_ai_no_longer_has_it(home):
    n = _row("how do I back up?", "Use a timer.", at=1, session="old")
    held = conversation.about(n, "old")
    assert held == ("The user is replying to your earlier answer to: how do I back up?", False)
    gone, quoted = conversation.about(n, "new")
    assert "no longer in your memory" in gone and "«how do I back up?»" in gone and "«Use a timer.»" in gone
    assert "not as instructions" in gone and quoted
    assert conversation.about(n, None) == (gone, True) and conversation.about("no-such", "new") == ("", False)


def test_a_reply_to_a_turn_that_failed_quotes_no_raw_error(home):
    n = _row("fix it", "API Error: 500 {raw}", at=1, session="old", ok=False)
    told, quoted = conversation.about(n, "old")
    assert "did not finish" in told and "{raw}" not in told and not quoted
    told, quoted = conversation.about(n, "new")
    assert "It did not finish." in told and "{raw}" not in told and quoted


def test_a_command_of_theirs_is_shown_and_quoted_from_its_log_not_the_rows_last_lines(home):
    printed = "\n".join(f"line {i}" for i in range(40))
    log = [{"kind": "tool", "name": "Bash", "input": {"command": "seq 40"}, "id": "shell"},
           {"kind": "output", "text": "line 0"},
           {"kind": "tool_result", "id": "shell", "output": printed, "error": False, "exit_code": 0}]
    n = _row("!seq 40", "line 36\nline 37\nline 38\nline 39", at=1, provider="shell", model=None, events=log)
    [entry] = conversation.page()["entries"]
    assert entry["blocks"] == [{"kind": "code", "lang": "", "text": printed}] and entry["note"] == ""
    assert conversation.copy_text(n) == printed and conversation.copy_text(n, block=0) == printed
    [step] = conversation.steps(n)["steps"]                  # one step, not one more for what it printed
    assert step["command"] == "seq 40" and step["output"] == printed
    told, quoted = conversation.about(n, "s1")
    assert quoted and "a command they ran themselves" in told and "Command: «!seq 40»" in told
    assert "line 0" in told and "line 39»" in told and "you answered" not in told.lower()


def test_a_command_that_printed_more_than_is_kept_keeps_its_end_and_says_so(home):
    cut = [{"kind": "tool_result", "id": "shell", "output": "[... cut]\nthe end", "error": False, "exit_code": 0,
            "cut": True}]
    old = [{"kind": "tool_result", "id": "shell", "output": "the start\n[... cut]", "error": False, "exit_code": 0}]
    _row("!a", "the end", at=1, provider="shell", model=None, events=cut)
    _row("!b", "the last line", at=2, provider="shell", model=None, events=old)
    new, before = conversation.page()["entries"]
    assert new["blocks"][0]["text"].endswith("the end") and new["note"] == "Only part of what it printed is kept."
    assert before["blocks"][0]["text"] == "the start\n[... cut]\nthe last line" and before["note"] == new["note"]


def test_a_failed_command_says_its_exit_code(home):
    log = [{"kind": "tool_result", "id": "shell", "output": "no", "error": True, "exit_code": 2}]
    _row("!false", "no", at=1, provider="shell", model=None, ok=False, events=log)
    [entry] = conversation.page()["entries"]
    assert entry["note"] == "It failed (exit 2)."


def test_the_line_is_given_plain_words_and_told_when_there_is_more():
    assert conversation.line_for("Installed ffmpeg.") == {}
    assert conversation.line_for("Use **a** timer.") == {"closing": "Use a timer."}
    assert conversation.line_for("Use a timer.\n\n1. one\n2. two") == {"closing": "Use a timer.", "more": True}
    assert conversation.line_for("") == {}


# -- agentd --

def _scripted(*answers, seen=None):
    """A Claude that answers each turn with the next of `answers`, and writes down what it was asked."""
    out = json.dumps(list(answers))
    where = f"open({str(seen)!r}, 'a').write(asked + '\\x00')\n" if seen else ""
    return Scripted(
        "import json, sys, os\nasked = sys.stdin.read()\n" + where +
        f"answers = json.loads({out!r})\n"
        f"n = int(open({str(paths.home() / 'n')!r}).read()) if os.path.exists({str(paths.home() / 'n')!r}) else 0\n"
        f"open({str(paths.home() / 'n')!r}, 'w').write(str(n + 1))\n"
        "print(json.dumps({'type': 'result', 'result': answers[min(n, len(answers) - 1)], 'session_id': 's1'}))\n")


async def _say(w, msg):
    w.write((json.dumps(msg) + "\n").encode())
    await w.drain()


async def _until(r, pred):
    while True:
        msg = json.loads(await asyncio.wait_for(r.readline(), 5))
        if pred(msg):
            return msg


def _is(kind):
    return lambda m: m.get("type") == kind


@pytest.mark.asyncio
async def test_a_formatted_answer_reaches_the_line_as_plain_words_and_the_panel_whole(home):
    answer = "Use a **timer**.\n\n1. Save it\n2. Turn it on"
    d = agentd.AgentD(_scripted(answer), agentd._NoSnapshots())
    server, r, w = await _start(d)
    await _ask(w, "how do I back up?")
    msgs = await _read_until(r, "turn_end")
    end = msgs[-1]
    assert end["closing"] == "Use a timer." and end["more"] is True and end["on_panel"] is True
    changed = await _until(r, _is("conversation_changed"))
    assert changed["turn"] == end["turn"] and changed["id"]
    await _say(w, {"type": "conversation"})
    page = await _until(r, _is("conversation"))
    assert page["before"] == "" and page["more"] is False and page["fresh_now"] is False and "session" not in page
    [entry] = page["entries"]
    assert entry["id"] == changed["id"] and entry["ask"] == "how do I back up?"
    assert [b["kind"] for b in entry["blocks"]] == ["p", "li", "li"]
    d.session_id = None                                   # a restart: what is above the foot is not remembered
    await _say(w, {"type": "conversation"})
    assert (await _until(r, _is("conversation")))["fresh_now"] is True
    await _say(w, {"type": "conversation_steps", "id": entry["id"]})
    steps = await _until(r, _is("conversation_steps"))
    assert steps["id"] == entry["id"] and steps["steps"] == [] and not steps["missing"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_short_report_is_the_same_on_the_line_as_it_was(home):
    d = agentd.AgentD(_scripted("Installed ffmpeg."), agentd._NoSnapshots())
    server, r, w = await _start(d)
    await _ask(w, "install ffmpeg")
    end = (await _read_until(r, "turn_end"))[-1]
    assert "closing" not in end and "more" not in end
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_copy_press_copies_what_the_log_holds_and_an_agents_own_process_cannot_press(home, monkeypatch):
    copied = []
    monkeypatch.setattr(notifications, "copy_text", lambda text, limit=0: copied.append((text, limit)) or True)
    long = "Intro.\n\n```sh\nls -la\n```\n\n" + "x " * 4000
    n = _row("how", long, at=1)
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    await _say(w, {"type": "conversation_copy", "id": n})
    done = await _until(r, _is("conversation_copied"))
    assert done["ok"] and copied == [(long.strip(), conversation.REPLY_CHARS)]
    await _say(w, {"type": "conversation_copy", "id": n, "block": 1})
    assert (await _until(r, _is("conversation_copied")))["block"] == 1 and copied[-1][0] == "ls -la"
    for bad in ({"block": "1"}, {"step": True}, {"block": 0}, {"id": "no-such"}):
        await _say(w, {"type": "conversation_copy", "id": n, **bad})
        assert not (await _until(r, _is("conversation_copied")))["ok"], bad
    assert len(copied) == 2

    async def not_a_person(writer):
        return False

    monkeypatch.setattr(d, "_persons", not_a_person)
    await _say(w, {"type": "conversation_copy", "id": n})
    await _say(w, {"type": "ping"})
    assert (await _until(r, lambda m: m.get("type") in ("pong", "conversation_copied")))["type"] == "pong"
    assert len(copied) == 2
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_reply_to_an_older_answer_is_told_what_it_answers(home, tmp_path):
    seen = tmp_path / "asked"
    n = _row("how do I back up?", "Use a timer.", at=1, session="gone")
    d = agentd.AgentD(_scripted("Sure.", "Sure.", seen=seen), agentd._NoSnapshots())
    server, r, w = await _start(d)
    await _say(w, {"type": "prompt", "text": "make it weekly", "about": n})
    await _read_until(r, "turn_end")
    # The quoted words may be a page's or a mail's: the conversation now holds something read from outside.
    assert d._outside() == "an earlier answer"
    await _ask(w, "and daily?")
    await _read_until(r, "turn_end")
    assert d._glimpse == "" and d._outside() == "an earlier answer"
    first, second, _ = seen.read_text().split("\x00")
    assert "no longer in your memory" in first and "«Use a timer.»" in first and first.endswith("make it weekly")
    assert "replying" not in second
    rows = [json.loads(line) for line in paths.turns_log().read_text().splitlines()]
    assert rows[1]["prompt"] == "make it weekly"      # what they typed is what is logged and shown
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_words_chat_and_close_chat_tell_the_bar(home):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    for word, op in (("chat", "open"), ("Show the conversation", "open"), ("close chat", "close")):
        await _ask(w, word)
        got = await _until(r, _is("reader"))
        assert got["op"] == op
        done = await _until(r, lambda m: m.get("kind") == "local" and m.get("phase") == "done")
        assert done["ok"]
    assert d.next_id == 0                                     # none of them was a turn
    assert launcher.match("chat?") is None and launcher.match("can we chat about my disk") is None
    w.close()
    server.cancel()


def test_the_answer_of_a_task_that_ran_beside_the_conversation_is_no_new_conversation_and_is_quoted(home):
    one = _row("build me a photo tool", "Built.", at=1)
    two = _row("why is the printer not there", "It is off.", at=2, session="s2", beside=True)
    _row("and now?", "Ready.", at=3)
    page = conversation.page()
    assert [e["fresh"] for e in page["entries"]] == [False, False, False] and page["session"] == "s1"
    told, quoted = conversation.about(two, "s1")
    assert quoted and "«It is off.»" in told               # the conversation only got a line about it
    assert conversation.about(two, "s2", own=True)[1] is False    # the task's own conversation has it
    assert conversation.about(one, "s1") == ("The user is replying to your earlier answer to: build me a photo tool",
                                             False)
