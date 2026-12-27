"""Long work carried through (docs/design/acting-and-offering.md): the helpers and workflows the CLI is given, what is
read of them, and a turn that waits for work in the background."""

import json
import os

import pytest
from test_agentd import Scripted, _ask, _read_until, _start
from test_agentd_offers import no_machine_captures  # noqa: F401 - an autouse fixture

from bombadil import agentd, narrate, providers

FLAGS = "--system-prompt-snapshot off --append-subagent-system-prompt"
# What Claude Code writes on stderr when it stops work it waited too long for.
GIVEN_UP = ("Background tasks still running 4h after the last turn (workflow \"look\"); stopping them. Set "
            "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0 to wait indefinitely.")


def _cli(tmp_path, monkeypatch, refuse=()):
    """A made-up claude that knows every flag but `refuse`, and records how it was asked."""
    exe = tmp_path / "bin" / "claude"
    exe.parent.mkdir(exist_ok=True)
    asked = tmp_path / "asked"
    exe.write_text(f"""#!/bin/sh
echo "$*" >> {asked}
for a in "$@"; do
  case "$a" in
    {"|".join(refuse) or "--nothing"}) echo "error: unknown option '$a'" >&2; exit 1 ;;
  esac
done
echo "Input must be provided either through stdin or as a prompt argument" >&2
exit 1
""")
    exe.chmod(0o755)
    monkeypatch.setenv("PATH", f"{exe.parent}:{os.environ['PATH']}")
    monkeypatch.setattr(providers.Claude, "_unknown", {})
    return asked


def _command(tmp_path):
    return providers.Claude("/usr/bin/bombadil-os-mcp").command(providers.Turn("hi"), tmp_path)


def _value(cmd, flag):
    return cmd[cmd.index(flag) + 1]


def test_the_cli_is_given_helpers_with_bombadils_rules(tmp_path, monkeypatch):
    asked = _cli(tmp_path, monkeypatch)
    cmd = _command(tmp_path)
    assert _value(cmd, "--system-prompt-snapshot") == "off"
    assert _value(cmd, "--append-subagent-system-prompt") == providers.HELPER_PROMPT
    assert _value(cmd, "--append-system-prompt") == providers.system_prompt("claude", providers.CLAUDE_PROMPT)
    assert "Agent" not in _value(cmd, "--disallowedTools").split(",")
    _command(tmp_path)
    assert len(asked.read_text().splitlines()) == 1          # asked once of this CLI


def test_a_cli_that_cannot_give_helpers_the_rules_is_given_no_helpers(tmp_path, monkeypatch):
    _cli(tmp_path, monkeypatch, refuse=["--append-subagent-system-prompt"])
    cmd = _command(tmp_path)
    assert "--append-subagent-system-prompt" not in cmd and _value(cmd, "--system-prompt-snapshot") == "off"
    assert {"Agent", "Task", "Workflow"} <= set(_value(cmd, "--disallowedTools").split(","))
    said = _value(cmd, "--append-system-prompt")
    assert said == providers.system_prompt("claude", providers.CLAUDE_PROMPT_ALONE)
    assert "You have no helpers here" in said and "Workflow tool" not in said


def test_every_flag_the_cli_refuses_is_left_out(tmp_path, monkeypatch):
    _cli(tmp_path, monkeypatch, refuse=["--system-prompt-snapshot", "--append-subagent-system-prompt"])
    cmd = _command(tmp_path)
    assert not {"--system-prompt-snapshot", "--append-subagent-system-prompt"} & set(cmd)


def test_the_helpers_are_told_what_is_never_theirs():
    text = providers.HELPER_PROMPT
    for words in ("Never restart", "push, merge, publish", "never a script or the browser's debugging port",
                  "Never write over a document", "Never work around a refusal", "offer_actions",
                  "Reach mail only through the mail_* tools", "Make no timer or crontab", "no helpers of your own"):
        assert words in text, words
    assert text.isascii() and "\n" not in text


def test_a_turn_waits_hours_for_its_helpers_and_not_the_clis_ten_minutes(monkeypatch):
    monkeypatch.delenv("CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS", raising=False)
    env = providers.Claude("x").env()
    assert env["CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS"] == str(providers.BG_WAIT_CEILING * 1000)
    assert env["CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH"] == "1"      # a helper's helper would not be seen
    monkeypatch.setenv("CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS", "5000")
    assert "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS" not in providers.Claude("x").env()


def test_a_helpers_words_are_not_the_replys(tmp_path):
    p = providers.Claude("x")
    helper = {"type": "assistant", "parent_tool_use_id": "h1", "message": {"content": [
        {"type": "text", "text": "I looked at it."},
        {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}}]}}
    events = list(p.parse(json.dumps(helper)))
    assert [e["kind"] for e in events] == ["tool"] and events[0]["parent"] == "h1"


def test_what_runs_in_the_background_and_where_a_workflow_is_are_read():
    p = providers.Claude("x")

    def line(**m):
        return list(p.parse(json.dumps({"type": "system", **m})))

    assert line(subtype="background_tasks_changed", tasks=[{"task_id": "a"}, {"task_id": "b"}]) == [
        {"kind": "background", "ids": ["a", "b"]}]
    progress = [{"type": "workflow_phase", "title": "Look"},
                {"type": "workflow_agent", "label": "check-the_settings", "phaseTitle": "Look", "state": "done"},
                {"type": "workflow_agent", "label": "read the logs\u202e", "phaseTitle": "Look", "state": "progress"}]
    assert line(subtype="task_progress", workflow_progress=progress) == [
        {"kind": "workflow", "text": "Look: read the logs (1 of 2 done)"}]
    progress[2]["state"] = "done"
    assert line(subtype="task_progress", workflow_progress=progress) == []
    # A label that starts with its phase says it once.
    for phase, label, said in (("Check", "check:safety", "Check: safety"), ("Check", "check", "Check"),
                               ("Check", "checkup notes", "Check: checkup notes"),
                               ("Cross-check", "cross-check:disk", "Cross-check: disk")):
        one = [{"type": "workflow_agent", "label": label, "phaseTitle": phase, "state": "progress"}]
        assert line(subtype="task_progress", workflow_progress=one) == [{"kind": "workflow", "text": said}]
    assert line(subtype="task_progress") == []


def test_a_workflow_is_a_step_that_may_have_changed_things_and_read_outside():
    n = narrate.Narrator()
    line = n.on_event({"kind": "tool", "name": "Workflow", "input": {}, "id": "w1"})
    assert line["text"] == "Starting a workflow"
    n.on_event({"kind": "tool_result", "id": "w1"})
    assert n.done == ["Ran a workflow"]
    assert [r.outside for r in narrate.tool_reads("Workflow", {})] == [True]


def test_the_buttons_are_not_a_step():
    assert narrate.tool_step("mcp__bombadil-os__offer_actions", {"actions": ["Try again"]}) is None


def _lines(*steps):
    """A fake CLI that prints these, sleeping where a step is a number."""
    return ("import json, sys, time\nsys.stdin.read()\n"
            f"for s in {list(steps)!r}:\n"
            "    time.sleep(s) if isinstance(s, (int, float)) else print(json.dumps(s), flush=True)\n")


def _assistant(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


def _result(text, **more):
    return {"type": "result", "subtype": "success", "result": text, "session_id": "s1", **more}


def _bg(*ids):
    return {"type": "system", "subtype": "background_tasks_changed", "tasks": [{"task_id": i} for i in ids]}


async def _run(script, ask="do the long thing"):
    d = agentd.AgentD(Scripted(script), agentd._NoSnapshots())
    server, r, w = await _start(d)
    await _ask(w, ask)
    msgs = await _read_until(r, "turn_end")
    w.close()
    server.cancel()
    return d, msgs


@pytest.mark.asyncio
async def test_work_in_the_background_is_not_a_silent_provider(home, monkeypatch):
    monkeypatch.setattr(agentd, "NO_PROGRESS_SECS", 1.0)
    monkeypatch.setattr(agentd, "WATCHDOG_TICK", 0.1)
    _, msgs = await _run(_lines(_bg("a"), _assistant("Started."), _result("Started."), 2.5, _bg(),
                                _result("All done.")))
    steps = [m["text"] for m in msgs if m.get("kind") == "status" and m.get("source") == "step"]
    assert not [t for t in steps if "not answering" in t]
    assert msgs[-1]["kind"] == "turn_end" and "closing" not in msgs[-1]


@pytest.mark.asyncio
async def test_the_tokens_of_each_reply_add_up_and_the_cost_is_the_last(home):
    def usage(i, o, cost):
        return {"usage": {"input_tokens": i, "output_tokens": o}, "total_cost_usd": cost}

    await _run(_lines(_result("Started.", **usage(10, 3, 0.5)), _result("Done.", **usage(7, 2, 0.8))))
    rows = [json.loads(line) for line in agentd.paths.turns_log().read_text().splitlines()]
    assert rows[-1]["usage"]["input"] == 17 and rows[-1]["usage"]["output"] == 5 and rows[-1]["cost"] == 0.8


@pytest.mark.asyncio
async def test_a_turn_stopped_for_waiting_too_long_says_so(home):
    # As Claude Code 2.1.358 does it: the work is stopped, the reply then comes as a success, and only stderr says why.
    script = _lines(_bg("a"), _assistant("I'll report when it is done."), _bg(), _result("I'll report when done."))
    _, msgs = await _run(script + f"print({GIVEN_UP!r}, file=sys.stderr)\n")
    assert "did not finish" in msgs[-1]["closing"]


def test_only_the_clis_own_line_says_that_work_was_stopped():
    p = providers.Claude("x")
    assert p.cut_off_work(f"a warning\n{GIVEN_UP}\n")
    for other in ("", "Background tasks still running", "note: Background tasks still running x; stopping them"):
        assert not p.cut_off_work(other), other
    assert not providers.Codex("x").cut_off_work(GIVEN_UP)


@pytest.mark.asyncio
async def test_a_workflows_progress_leaves_a_running_step_on_the_line(home):
    def progress(label):
        return {"type": "system", "subtype": "task_progress",
                "workflow_progress": [{"type": "workflow_agent", "state": "progress", "label": label}]}

    step = {"type": "assistant", "message": {"content": [
        {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "rm -rf ./old"}}]}}
    done = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": ""}]}}
    _, msgs = await _run(_lines(_bg("w"), step, progress("apple"), done, progress("pear"), _bg(), _result("Done.")))
    said = [m["text"] for m in msgs if m.get("kind") == "status"]
    assert "pear" in said and "apple" not in said, said


@pytest.mark.asyncio
async def test_work_that_ends_in_time_says_nothing_of_it(home):
    _, msgs = await _run(_lines(_bg("a"), _result("Started."), 0.2, _bg(), _result("Done.")))
    assert "closing" not in msgs[-1]
