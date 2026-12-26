"""What the Codex adapter does that Claude Code's does not need: the settings of the machine's own turns, asking the
installed CLI what it knows, and reading `codex exec --json`. The line shapes are the ones Codex 0.180.0 printed against
a scripted API (docs/architecture/agentd.md, "What differs under Codex")."""

import asyncio
import json

import pytest
from test_agentd import RecordingFiles, RecordingSnaps, ScriptedCodex, _ask, _read_until, _start

from bombadil import agentd, providers
from bombadil.loop import refine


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

# Written out, so that a setting dropped from the adapter is noticed here.
FENCE = ("features.apps=false", "features.plugins=false", "features.goals=false", "features.sleep_tool=false",
         "features.memories=false", "features.multi_agent=false", "features.multi_agent_v2=false",
         'features.code_mode.direct_only_tool_namespaces=["mcp__bombadil_os"]', "tool_output_token_limit=25000",
         "tools.update_plan.enabled=true", "features.unified_exec_tty=false", "features.omit_skill_descriptions=false",
         "tools.experimental_request_user_input.enabled=false", "analytics.enabled=false",
         "mcp_servers.bombadil-os.required=true")


@pytest.mark.parametrize("session", [None, "t1"])
def test_every_turn_of_the_machines_own_has_only_bombadils_tools(codex, home, session):
    config(home, '[mcp_servers.mine]\ncommand = "x"\n[mcp_servers."my.mail@x/y"]\ncommand = "y"\n'
                 '[mcp_servers."bombadil-os"]\ncommand = "old"\n')
    cmd = codex.command(providers.Turn("hi", session_id=session), home / "work")
    set_ = overrides(cmd)
    assert set(FENCE) <= set(set_)
    # One table, so that a name with a dot is named too, ahead of the keys for Bombadil's own, which it would replace.
    off = 'mcp_servers={"mine"={enabled=false},"my.mail@x/y"={enabled=false}}'
    assert set_.index(off) < set_.index(next(o for o in set_ if o.startswith("mcp_servers.bombadil-os.command=")))
    assert cmd[cmd.index("--reasoning-summary") + 1] == "auto"
    # No helper agents, said once: a resumed conversation keeps it and `resume` does not take the flag.
    assert ("--no-subagents" in cmd) is (session is None)


def listing(home, monkeypatch, out="", err="", code=0):
    """A `codex` that answers `mcp list --json` so, asked with plugins off."""
    script = fake_cli(home, monkeypatch)
    answer = (f'case "$*" in *"-c features.plugins=false"*"mcp list --json") echo \'{out}\'; echo \'{err}\' >&2; '
              f'exit {code};; esac\n')
    script.write_text(script.read_text().replace('case "$*" in "exec --help")', answer + 'case "$*" in "exec --help")'))


# A config Codex reads and Python does not: it starts with a BOM, or uses a newer TOML.
NEWER_TOML = '[mcp_servers.mine]\ncommand = "x"\nenv = { A = "1",\n B = "2", }\n'


@pytest.mark.parametrize("text", ['\ufeff[mcp_servers.mine]\ncommand = "x"\n', NEWER_TOML])
def test_a_config_only_codex_can_read_still_has_its_servers_switched_off(codex, home, monkeypatch, text):
    listing(home, monkeypatch, out=json.dumps([{"name": "mine", "enabled": True}]))
    config(home, text)
    assert 'mcp_servers={"mine"={enabled=false}}' in overrides(codex.command(providers.Turn("hi"), home / "work"))


def test_servers_that_cannot_be_named_stop_the_run_instead_of_joining_it(codex, home, monkeypatch):
    listing(home, monkeypatch, err="Error loading configuration: invalid transport", code=1)
    config(home, "this is not toml [")
    for build in (lambda: codex.command(providers.Turn("hi"), home / "work"), codex.describe_command):
        with pytest.raises(providers.CannotStart, match="could not be listed, to switch them off. Error loading"):
            build()


def test_a_listing_that_never_answers_stops_the_run(codex, home, monkeypatch):
    config(home, NEWER_TOML)
    monkeypatch.setattr(codex, "_status", lambda argv, timeout=60: None)
    with pytest.raises(providers.CannotStart, match="could not be listed"):
        codex.command(providers.Turn("hi"), home / "work")


def test_a_key_under_any_server_name_is_left_out(codex, home, monkeypatch):
    bin_ = home / "bin"
    bin_.mkdir()
    (bin_ / "codex").write_text('#!/bin/sh\ncase "$*" in *"-c mcp_servers.bombadil-os.required="*) '
                                "echo 'Error: unknown configuration field `mcp_servers.*.required` for -c/--config.' >&2;"
                                " exit 1;; esac\nexit 0\n")
    (bin_ / "codex").chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}:/usr/bin:/bin")
    set_ = overrides(codex.command(providers.Turn("hi"), home / "work"))
    assert not any(".required=" in o for o in set_) and any(o.startswith("mcp_servers.bombadil-os.command=") for o in set_)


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
    assert {"features.shell_tool=false", "features.view_image=false", "features.goals=false", "features.apps=false",
            "features.plugins=false", "features.memories=false", "features.sleep_tool=false",
            "features.image_generation=false", "features.multi_agent=false", "features.multi_agent_v2=false",
            "skills.include_instructions=false", "analytics.enabled=false"} <= set(overrides(cmd))
    assert cmd[cmd.index("--model") + 1] == "small-model" and cmd[-1] == "-"


@pytest.mark.parametrize("own", ['model_provider = "local"\n', 'openai_base_url = "http://127.0.0.1:1/v1"\n',
                                 '\ufeffmodel_provider = "local"\n'])
def test_the_description_of_a_file_goes_where_the_persons_config_sends_requests(codex, home, own):
    config(home, own + '[mcp_servers.mine]\ncommand = "x"\n')
    cmd = codex.describe_command()
    # Without the config the file's text would go to OpenAI instead: it is kept, with its servers switched off.
    assert "--ignore-user-config" not in cmd
    assert 'mcp_servers={"mine"={enabled=false}}' in overrides(cmd)
    assert cmd[cmd.index("--sandbox") + 1] == "read-only" and "features.shell_tool=false" in overrides(cmd)


def test_a_config_that_cannot_be_read_is_not_ignored_for_a_description(codex, home, monkeypatch):
    listing(home, monkeypatch, out="[]")
    config(home, "x = { a = 1,\n b = 2, }\n")                  # Codex takes this; where it sends requests is unknown
    assert "--ignore-user-config" not in codex.describe_command()


def test_a_description_gets_no_server_of_theirs_under_any_name(codex, home):
    # Under Bombadil's own name too: a turn replaces that one with its own, a description defines none.
    config(home, 'model_provider = "local"\n[mcp_servers."bombadil-os"]\ncommand = "old"\n')
    assert 'mcp_servers={"bombadil-os"={enabled=false}}' in overrides(codex.describe_command())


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


def test_what_the_promise_check_says_to_go_on_is_an_item_that_is_known(codex):
    """Codex 0.180.0 prints a hook_prompt item, without its words, when a Stop hook keeps the turn going."""
    assert read(codex, began("hook_prompt"), done("hook_prompt")) == []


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
    config(home, 'model_provider = "local"\n')   # its own provider needs no login
    assert codex.signed_in() is None
    (home / "bin" / "codex").write_text("#!/bin/sh\necho 'Logged in using ChatGPT'\nexit 0\n")
    # A stored login counts whatever the provider: `codex login`, which deletes it, must not be started over it.
    assert codex.signed_in() is True


# -- in the daemon --

def codex_script(*lines, then=""):
    printed = "".join(f"print({json.dumps(json.dumps(line))}, flush=True)\n" for line in lines)
    return f"import sys, time\nsys.stdin.read()\n{printed}{then}"


WAITING = {"type": "error", "message": "Reconnecting... waiting for network (error sending request)"}
AGAIN = f"for _ in range(100):\n    time.sleep(0.2)\n    print({json.dumps(json.dumps(WAITING))}, flush=True)\n"
FINISH = f"print({json.dumps(json.dumps({'type': 'turn.completed'}))}, flush=True)\n"


async def _turn(home, monkeypatch, script, limit=1.5, gap=None):
    monkeypatch.setattr(agentd, "WATCHDOG_TICK", 0.1)
    monkeypatch.setattr(ScriptedCodex, "offline_limit", limit)
    if gap is not None:
        monkeypatch.setattr(agentd, "OFFLINE_GAP", gap)
    d = agentd.AgentD(ScriptedCodex(script), agentd._NoSnapshots())
    server, r, w = await _start(d)
    await _ask(w, "hello")
    msgs = await _read_until(r, "turn_end")
    w.close()
    server.cancel()
    return msgs


def errors(msgs):
    return [m["text"] for m in msgs if m.get("kind") == "error"]


PLAN = began("todo_list", items=[{"text": "Look", "completed": False}])
SERVER = began("command_execution", command="npm run dev")


@pytest.mark.asyncio
@pytest.mark.parametrize("before, said_while_waiting", [
    ([], True),
    ([PLAN], True),                 # a plan is not a step that stays running
    ([SERVER], False),              # its command may still be at work: nothing is claimed about the connection
    ([PLAN, SERVER], False),
])
async def test_a_turn_that_only_waits_for_the_network_is_ended(home, monkeypatch, before, said_while_waiting):
    # Also with a command it left running: the CLI says it is offline, whatever that command does.
    monkeypatch.setattr(agentd, "NO_PROGRESS_SECS", 0.5)
    script = codex_script({"type": "thread.started", "thread_id": "t1"}, *before, WAITING, then=AGAIN)
    msgs = await _turn(home, monkeypatch, script)
    assert errors(msgs) == ["Codex could not reach its server; check the connection"]
    assert not msgs[-1]["stopped"]
    assert said_while_waiting == any(
        m.get("source") == "step" and m.get("text") == "Codex is not answering; check the connection" for m in msgs)


@pytest.mark.asyncio
async def test_a_network_that_comes_back_without_a_word_is_not_cut_off(home, monkeypatch):
    # Codex prints nothing when it reconnects, and the model may think for longer than the limit before it does.
    script = codex_script(WAITING, then=f"time.sleep(2.5)\n{FINISH}")
    msgs = await _turn(home, monkeypatch, script, limit=1.0)
    assert not errors(msgs) and next(m for m in msgs if m.get("kind") == "result")["ok"]


@pytest.mark.asyncio
async def test_a_later_short_drop_is_counted_from_its_own_start(home, monkeypatch):
    line = json.dumps(json.dumps(WAITING))
    script = codex_script(WAITING, then=f"time.sleep(2)\nprint({line}, flush=True)\ntime.sleep(0.2)\n{FINISH}")
    msgs = await _turn(home, monkeypatch, script, limit=1.0, gap=1.0)
    assert not errors(msgs)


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
    assert said == [("Codex no longer has the previous conversation (the previous conversation is gone; "
                     "the next prompt starts a new one)")]
    assert d.session_id is None
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_no_sign_in_starts_by_itself_over_a_login_that_is_still_stored(home, monkeypatch):
    started = []

    async def start_signin(self, *a, **k):
        started.append(1)

    monkeypatch.setattr(agentd.AgentD, "start_signin", start_signin)
    monkeypatch.setattr(ScriptedCodex, "signed_in", lambda self: True)   # one refused request, a login still there
    refused = {"type": "error", "message": "unexpected status 401 Unauthorized: nope"}
    msgs = await _turn(home, monkeypatch, codex_script(refused, then="time.sleep(30)\n"))
    assert errors(msgs) == ["Codex signed you out."]
    await asyncio.sleep(0.5)
    assert started == []


@pytest.mark.asyncio
async def test_a_turn_that_cannot_be_started_says_why_in_the_line(home, monkeypatch):
    def refuse(self, turn, workdir):
        raise providers.CannotStart("Codex did not start: no.")

    monkeypatch.setattr(ScriptedCodex, "command", refuse)
    msgs = await _turn(home, monkeypatch, "")
    assert errors(msgs) == ["Codex did not start: no."] and msgs[-1]["kind"] == "turn_end"


def test_a_one_shot_that_cannot_be_built_is_no_answer(codex, monkeypatch):
    def refuse(self, model=None):
        raise providers.CannotStart("no")

    monkeypatch.setattr(providers.Codex, "describe_command", refuse)
    assert refine.run("codex", "name this", runner=None) is None


def test_the_gap_that_means_it_got_through_outlasts_the_longest_wait_between_two_notices():
    assert agentd.OFFLINE_GAP > 127 + 63        # a connection attempt into dropped packets, then the longest pause


def test_the_offline_wait_is_only_codexs(codex):
    assert codex.offline_limit == 180.0 and providers.Claude("x").offline_limit is None


@pytest.mark.asyncio
async def test_a_turn_ended_for_the_network_takes_the_second_restore_point_after_its_processes(home, monkeypatch):
    """As after Stop: what is still being ended could write after it, and "undo" would leave that."""
    snaps = RecordingSnaps()
    end = agentd.AgentD._stop_proc

    async def slow(self, proc, unit):
        await end(self, proc, unit)
        await asyncio.sleep(0.5)        # something it left behind is still being ended
        snaps.log.append(("ended",))

    monkeypatch.setattr(agentd.AgentD, "_stop_proc", slow)
    monkeypatch.setattr(agentd, "WATCHDOG_TICK", 0.1)
    monkeypatch.setattr(ScriptedCodex, "offline_limit", 1.0)
    script = codex_script(WAITING, then=AGAIN)
    d = agentd.AgentD(ScriptedCodex(script), snaps, files=RecordingFiles(snaps.log))
    server, r, w = await _start(d)
    await _ask(w, "hello")
    await _read_until(r, "turn_end")
    assert snaps.log == [("create", 1), ("pre", 101, 1), ("ended",), ("post", 101)]
    w.close()
    server.cancel()


@pytest.mark.asyncio
@pytest.mark.parametrize("command, marked", [
    ("rm -r build", True),                  # in a folder of its own, which the stream does not name
    ("rm -r ~/Documents/old", False),       # restore points of /home hold it
    ("cd ~/Documents && rm -r old", False),
])
async def test_what_codex_deletes_by_a_name_of_its_folder_is_not_taken_to_come_back(home, command, marked):
    snaps = RecordingSnaps()
    ran = [began("command_execution", command=command), {"type": "turn.completed"}]
    d = agentd.AgentD(ScriptedCodex(codex_script(*ran)), snaps, files=RecordingFiles(snaps.log))
    server, r, w = await _start(d)
    await _ask(w, "tidy up")
    msgs = await _read_until(r, "turn_end")
    assert msgs[-1]["irreversible"] is marked
    w.close()
    server.cancel()
