"""What the Codex adapter does that Claude Code's does not need: the settings of the machine's own turns, asking the
installed CLI what it knows, and reading `codex exec --json`. The line shapes are the ones Codex 0.180.0 printed against
a scripted API (docs/architecture/agentd.md, "What differs under Codex")."""

import json

import pytest
from test_agentd import ScriptedCodex, _ask, _read_until, _start

from bombadil import agentd, providers


@pytest.fixture
def codex(home, monkeypatch):
    """A Codex adapter on a machine with no Codex CLI and no Codex config."""
    monkeypatch.delenv("CODEX_HOME", raising=False)
    monkeypatch.delenv("CODEX_API_KEY", raising=False)
    monkeypatch.setenv("PATH", str(home / "no-such-dir"))
    monkeypatch.setattr(providers.Codex, "_unknown", {})
    return providers.Codex("/usr/bin/bombadil-os-mcp")


def config(home, text):
    (home / ".codex").mkdir(exist_ok=True)
    (home / ".codex" / "config.toml").write_text(text)


def overrides(cmd) -> list[str]:
    return [cmd[i + 1] for i, x in enumerate(cmd) if x == "-c"]


def read(provider, *lines) -> list[dict]:
    return [ev for line in lines for ev in provider.parse(json.dumps(line))]


def done(kind, **fields):
    return {"type": "item.completed", "item": {"id": fields.pop("id", "i1"), "type": kind, **fields}}


def began(kind, **fields):
    return {"type": "item.started", "item": {"id": fields.pop("id", "i1"), "type": kind, **fields}}


# -- the command --

@pytest.mark.parametrize("session", [None, "t1"])
def test_every_turn_of_the_machines_own_has_only_bombadils_tools(codex, home, session):
    config(home, '[mcp_servers.mine]\ncommand = "x"\n[mcp_servers."bombadil-os"]\ncommand = "old"\n')
    cmd = codex.command(providers.Turn("hi", session_id=session), home / "work")
    set_ = overrides(cmd)
    for wanted in providers.CODEX_SETTINGS:
        assert wanted in set_
    assert "mcp_servers.bombadil-os.required=true" in set_
    assert "mcp_servers.mine.enabled=false" in set_
    assert "mcp_servers.bombadil-os.enabled=false" not in set_
    assert cmd[cmd.index("--reasoning-summary") + 1] == "auto"
    # No helper agents, said once: a resumed conversation keeps it and `resume` does not take the flag.
    assert ("--no-subagents" in cmd) is (session is None)


def test_a_broken_codex_config_stops_nothing(codex, home):
    config(home, "this is not toml [")
    set_ = overrides(codex.command(providers.Turn("hi"), home / "work"))
    assert [o for o in set_ if o.startswith("mcp_servers.") and o.endswith(".enabled=false")] == []


def test_what_the_os_tools_need_reaches_them(codex, home):
    cmd = codex.command(providers.Turn("hi"), home / "work")
    names = json.loads(next(o for o in overrides(cmd) if o.startswith("mcp_servers.bombadil-os.env_vars=")).split("=", 1)[1])
    assert {"BOMBADIL_PROVIDER", "BOMBADIL_REDUCE_MOTION", "XDG_CURRENT_DESKTOP", "BROWSER"} <= set(names)


def fake_cli(home, monkeypatch, unknown=(), help_="--reasoning-summary --no-subagents --ephemeral"):
    """A `codex` that refuses the settings in `unknown` the way 0.180.0 refuses a key it does not know."""
    bin_ = home / "bin"
    bin_.mkdir()
    refuse = "".join(
        f'case "$*" in *"-c {key}="*) echo "Error: unknown configuration field \\`{key}\\` for -c/--config" >&2; '
        f"exit 1;; esac\n" for key in unknown)
    script = bin_ / "codex"
    script.write_text("#!/bin/sh\n"
                      f'echo "$*" >> "{home}/asked"\n'
                      f'case "$*" in "exec --help") echo "{help_}"; exit 0;; esac\n'
                      f"{refuse}echo 'Not logged in' >&2; exit 1\n")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:/usr/bin:/bin")
    return script


def test_a_key_a_later_codex_dropped_is_left_out_and_asked_about_once(codex, home, monkeypatch):
    fake_cli(home, monkeypatch, unknown=("features.sleep_tool", "features.goals"), help_="--reasoning-summary")
    cmd = codex.command(providers.Turn("hi"), home / "work")
    set_ = overrides(cmd)
    assert not any(o.startswith(("features.sleep_tool=", "features.goals=")) for o in set_)
    assert "features.apps=false" in set_ and "mcp_servers.bombadil-os.required=true" in set_
    assert "--no-subagents" not in cmd and "--reasoning-summary" in cmd   # a flag it does not list goes too
    asked = (home / "asked").read_text().count("\n")
    codex.command(providers.Turn("again"), home / "work")
    assert (home / "asked").read_text().count("\n") == asked


def test_the_one_line_about_a_file_can_do_nothing_and_keeps_nothing(codex, home):
    cmd = codex.describe_command("small-model")
    assert cmd[cmd.index("--sandbox") + 1] == "read-only"
    assert "--ephemeral" in cmd and "--ignore-user-config" in cmd and cmd[cmd.index("--web-search") + 1] == "disabled"
    assert "features.shell_tool=false" in overrides(cmd) and "features.apps=false" in overrides(cmd)
    assert cmd[cmd.index("--model") + 1] == "small-model" and cmd[-1] == "-"


# -- the stream --

def test_a_tool_that_raised_is_a_failed_step(codex):
    ev = read(codex, done("mcp_tool_call", server="bombadil-os", tool="desk", status="failed", error=None,
                          result={"content": [{"type": "text", "text": "no such card"}]}))
    assert ev[0] == {"kind": "tool_result", "id": "i1", "output": "no such card", "error": True}


def test_a_scripts_steps_keep_the_sentence_said_before_it(codex):
    ev = read(codex, began("tool_call", id="x", tool="exec"),
              began("command_execution", id="a", command="ls"), done("command_execution", id="a", exit_code=0),
              began("command_execution", id="b", command="df"), done("command_execution", id="b", exit_code=0))
    assert "message_start" not in [e["kind"] for e in ev]
    assert [e["kind"] for e in read(codex, done("tool_call", id="x", tool="exec"))] == ["message_start"]


def test_what_it_said_while_still_working_stays_in_the_reply(codex):
    ev = read(codex, done("agent_message", text="Which disk?"),
              done("tool_call", tool="send_message_to_user_async"),
              done("agent_message", text="All done."), {"type": "turn.completed"})
    assert ev[-1] == {"kind": "result", "ok": True, "text": "Which disk?\n\nAll done."}


def test_a_page_it_opened_is_named_as_a_page(codex):
    ev = read(codex, done("web_search", query="q", action={"type": "open_page", "url": "https://example.org/a"}),
              done("web_search", query="rust 1.90", action={"type": "search"}))
    assert [(e["name"], e["input"]) for e in ev] == [
        ("WebFetch", {"url": "https://example.org/a"}), ("WebSearch", {"query": "rust 1.90"})]


def test_making_a_picture_is_a_step(codex):
    ev = read(codex, began("tool_call", id="g", tool="image_generation"),
              done("tool_call", id="g", tool="image_generation"))
    assert [e["kind"] for e in ev] == ["tool", "tool_result", "message_start"]
    assert ev[0]["name"] == "ImageGen"


def test_looking_at_a_picture_is_a_step(codex):
    ev = read(codex, began("tool_call", id="v", tool="view_image"), done("tool_call", id="v", tool="view_image"))
    assert [e["kind"] for e in ev] == ["tool", "tool_result", "message_start"]
    assert ev[0]["name"] == "ViewImage"


def test_what_its_commands_print_is_what_the_turn_read(home):
    (home / "notes.txt").write_text("x")
    files = agentd.TurnFiles(home, shell_reads=True)
    for n, command in enumerate(("/bin/bash -lc 'sed -n 1,20p notes.txt'", "/bin/bash -lc 'cat elsewhere.txt'")):
        files.on_event({"kind": "tool", "name": "Bash", "input": {"command": command}, "id": f"c{n}"})
        files.on_event({"kind": "tool_result", "id": f"c{n}", "error": False})
    # The second ran in a folder the stream does not name: a file that is not there is left out.
    assert files.row() == {"wrote": [], "read": [str(home / "notes.txt")]}
    claude = agentd.TurnFiles(home)
    claude.on_event({"kind": "tool", "name": "Bash", "input": {"command": "cat notes.txt"}, "id": "c"})
    assert claude.row()["read"] == []   # Claude Code reads with its Read tool


def test_an_item_nobody_reads_is_drift(codex):
    ev = read(codex, began("hologram"))
    assert ev == [{"kind": "meta", "drift": "item:hologram"}]


@pytest.mark.parametrize("message, busy, network", [
    ("Reconnecting... 1/5 (stream disconnected before completion)", False, False),
    ("Reconnecting... 2/5 (exceeded retry limit, last status: 503 Service Unavailable)", True, False),
    ("Reconnecting... waiting for network (error sending request)", False, True),
])
def test_its_notices_about_retrying_are_never_the_agents_words(codex, message, busy, network):
    line = {"type": "error", "message": message}
    assert read(codex, line) == [{"kind": "retry", "busy": busy, "network": network}]
    assert not codex.is_progress(json.dumps(line))
    assert list(codex.finish()) == []


def test_an_error_nothing_repeats_is_reported_at_the_end(codex):
    body = json.dumps({"error": {"message": "The model is not available.", "type": "invalid_request_error"}})
    assert read(codex, {"type": "error", "message": body}) == []
    assert list(codex.finish()) == [{"kind": "error", "text": "The model is not available."}]


def test_an_error_the_turn_reports_is_said_once_and_in_words(codex):
    body = json.dumps({"detail": "The model is not available on this plan."})
    ev = read(codex, {"type": "error", "message": body}, {"type": "turn.failed", "error": {"message": body}})
    assert ev == [{"kind": "result", "ok": False, "text": "The model is not available on this plan."}]
    assert list(codex.finish()) == []


def test_usage_is_this_turns_not_the_conversations(codex, home):
    def turn(session, total):
        codex.command(providers.Turn("x", session_id=session), home / "work")
        ev = read(codex, {"type": "thread.started", "thread_id": session or "t1"},
                  {"type": "turn.completed", "usage": total})
        return next((e.get("usage") for e in ev if e["kind"] == "meta"), None)

    first = {"input_tokens": 100, "cached_input_tokens": 40, "cache_write_input_tokens": 10, "output_tokens": 7}
    assert turn(None, first) == {"input": 50, "output": 7, "cache_read": 40, "cache_write": 10}
    second = {"input_tokens": 220, "cached_input_tokens": 80, "cache_write_input_tokens": 10, "output_tokens": 20}
    assert turn("t1", second) == {"input": 80, "output": 13, "cache_read": 40, "cache_write": 0}
    # A conversation this machine has no total for: nothing is better than the whole of it as one turn's.
    assert turn("elsewhere", second) is None


def test_a_lost_conversation_is_known_by_its_own_words(codex):
    said = "Error: thread/resume: thread/resume failed: no rollout found for thread id 019a (code -32600)"
    assert codex.session_gone(said) and codex.plain_error(said) == "Codex no longer has the previous conversation"
    assert not codex.session_gone("no rollout budget") and not providers.Claude("x").session_gone(said)
    assert codex.plain_error("Error: required MCP servers failed to initialize: bombadil-os: oh") == (
        "the OS tools did not start (bombadil-os)")


def test_signed_out_is_read_from_stderr_too(codex):
    assert codex.signed_out("Error: Not logged in. Run `codex login` or set CODEX_API_KEY.")


def test_who_is_signed_in_without_a_stored_login(codex, home, monkeypatch):
    monkeypatch.setenv("CODEX_API_KEY", "k")
    assert codex.signed_in() is True
    monkeypatch.delenv("CODEX_API_KEY")
    fake_cli(home, monkeypatch)
    assert codex.signed_in() is False
    config(home, 'model_provider = "local"\n')   # its own provider: there is no login to look for
    assert codex.signed_in() is None


# -- in the daemon --

def codex_script(*lines, then=""):
    printed = "".join(f"print({json.dumps(json.dumps(line))}, flush=True)\n" for line in lines)
    return f"import sys, time\nsys.stdin.read()\n{printed}{then}"


@pytest.mark.asyncio
async def test_a_turn_with_no_network_is_ended(home, monkeypatch):
    monkeypatch.setattr(agentd, "NO_PROGRESS_SECS", 0.5)
    monkeypatch.setattr(agentd, "WATCHDOG_TICK", 0.1)
    monkeypatch.setattr(ScriptedCodex, "offline_limit", 2.0)
    waiting = {"type": "error", "message": "Reconnecting... waiting for network (error sending request)"}
    script = codex_script({"type": "thread.started", "thread_id": "t1"}, waiting, then="time.sleep(60)\n")
    d = agentd.AgentD(ScriptedCodex(script), agentd._NoSnapshots())
    server, r, w = await _start(d)
    await _ask(w, "hello")
    msgs = await _read_until(r, "turn_end")
    assert [m["text"] for m in msgs if m.get("kind") == "error"] == [
        "Codex could not reach its server; check the connection"]
    assert not msgs[-1]["stopped"]
    assert any(m.get("source") == "step" and m.get("text") == "Codex is not answering; check the connection"
               for m in msgs)
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_network_that_comes_back_is_not_ended(home, monkeypatch):
    monkeypatch.setattr(agentd, "WATCHDOG_TICK", 0.1)
    monkeypatch.setattr(ScriptedCodex, "offline_limit", 1.0)
    waiting = {"type": "error", "message": "Reconnecting... waiting for network (error sending request)"}
    back = done("agent_message", text="Done.")
    script = codex_script(waiting, back, then=f"time.sleep(2)\nprint({json.dumps(json.dumps({'type': 'turn.completed'}))})\n")
    d = agentd.AgentD(ScriptedCodex(script), agentd._NoSnapshots())
    server, r, w = await _start(d)
    await _ask(w, "hello")
    msgs = await _read_until(r, "turn_end")
    assert not [m for m in msgs if m.get("kind") == "error"]
    assert next(m for m in msgs if m.get("kind") == "result")["ok"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_conversation_codex_no_longer_has_is_forgotten(home):
    gone = "Error: thread/resume failed: no rollout found for thread id 019a"
    script = f"import sys\nsys.stdin.read()\nprint({gone!r}, file=sys.stderr)\nsys.exit(1)\n"
    d = agentd.AgentD(ScriptedCodex(script), agentd._NoSnapshots())
    server, r, w = await _start(d)
    d.session_id = "019a"
    await _ask(w, "hello")
    msgs = await _read_until(r, "turn_end")
    said = [m["text"] for m in msgs if m.get("kind") == "error"]
    assert said == ["Codex no longer has the previous conversation (the previous conversation is gone; "
                    "the next prompt starts a new one)"]
    assert d.session_id is None
    w.close()
    server.cancel()


def test_the_offline_wait_is_only_codexs(codex):
    assert codex.offline_limit == 180.0 and providers.Claude("x").offline_limit is None
