"""bin/bombadil-promise-check: a turn that ends on "I'll let you know" with nothing kept is asked once to keep it."""

import json
import os
import runpy
import socket
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from bombadil import providers

HOOK = Path(__file__).resolve().parents[1] / "bin" / "bombadil-promise-check"
ns = runpy.run_path(str(HOOK), run_name="hook")


@pytest.mark.parametrize("text", [
    "It downloads now. I'll let you know when it is done.", "I’ll tell you as soon as the build ends.",
    "I will remind you at five.", "Sure, I'll also keep an eye on it.", "I'm going to check back in an hour.",
    "Started. I'll be watching for errors.", "We'll keep you posted.", "I'll notify you.", "You'll hear from me.",
    "I'll follow up once it has landed.", "I'll report back when it finishes.", "i'll ping you",
])
def test_words_that_promise(text):
    assert ns["promises"](text)


@pytest.mark.parametrize("text", [
    "Done. Let me know if you want another.", "I can't remind you, so I made no note.", "I won't be able to tell you when.",
    "It is installed. I'll tell you what it does: it plays music.", "The song is called “I'll let you know”.",
    "The script prints `I'll let you know`.", "```\nI'll remind you\n```", "> I'll keep an eye on it\n\nThat was the quote.",
    "I followed up on the mail you had.", "Your watcher tells you when a PDF lands.", "",
])
def test_words_that_do_not(text):
    assert not ns["promises"](text)


def run(event, env=None, raw=None):
    r = subprocess.run([sys.executable, str(HOOK)], input=raw if raw is not None else json.dumps(event), text=True,
                       capture_output=True, timeout=20, check=False,
                       env={**os.environ, "BOMBADIL_OS": "1", "BOMBADIL_TURN": "4", **(env or {})})
    assert r.returncode == 0 and r.stderr == ""
    return json.loads(r.stdout) if r.stdout else None


@pytest.fixture
def agentd(home):
    """Answers as agentd does, after its greeting. What it was asked is in the list."""
    path, asked = home / "a.sock", []
    s = socket.socket(socket.AF_UNIX)
    s.bind(str(path))
    s.listen()

    def serve(ok=False):
        def one():
            c, _ = s.accept()
            c.sendall(b'{"type": "status", "busy": true}\n{"type": "standing-result", "id": "of another", "ok": true}\n')
            asked.append(json.loads(c.makefile("rb").readline()))
            c.sendall((json.dumps({"type": "standing-result", "id": asked[-1]["id"], "ok": ok}) + "\n").encode())
            c.close()
        threading.Thread(target=one, daemon=True).start()
        return asked, {"BOMBADIL_SOCKET": str(path)}
    yield serve
    s.close()


SAYS = {"hook_event_name": "Stop", "stop_hook_active": False, "last_assistant_message": "I'll let you know when it is done."}


def test_a_promise_with_nothing_behind_it_is_asked_about(agentd):
    asked, env = agentd(ok=False)
    got = run(SAYS, env)
    assert got["decision"] == "block" and "Call promise, set_watcher or job" in got["reason"]
    assert (asked[0]["type"], asked[0]["op"], asked[0]["turn"]) == ("standing-tool", "followed", 4)


def test_one_that_was_kept_is_left_alone(agentd):
    _, env = agentd(ok=True)
    assert run(SAYS, env) is None


def test_it_never_holds_up_a_turn(home):
    """No agentd, asked once already, not the machine's own agent, no message, no JSON: the turn ends."""
    gone = {"BOMBADIL_SOCKET": str(home / "none")}
    assert run(SAYS, gone) is None
    assert run({**SAYS, "stop_hook_active": True}, gone) is None
    assert run(SAYS, {**gone, "BOMBADIL_OS": ""}) is None and run(SAYS, {**gone, "BOMBADIL_TURN": "x"}) is None
    assert run({**SAYS, "last_assistant_message": None}, gone) is None
    assert run([], gone) is None and run(None, gone, raw="{") is None


def test_both_clis_run_it_when_a_turn_ends(tmp_path):
    cmd = providers.Claude("/x/bombadil-os-mcp").command(providers.Turn("hi"), tmp_path)
    hook = json.loads(cmd[cmd.index("--settings") + 1])["hooks"]["Stop"][0]["hooks"][0]
    assert hook == {"type": "command", "command": str(HOOK), "timeout": 10}
    # Claude Code's own ways to come back end with the process, so the agent does not get them.
    assert {"ScheduleWakeup", "CronCreate", "Monitor"} <= set(cmd[cmd.index("--disallowedTools") + 1].split(","))
    import tomllib
    codex = tomllib.loads((HOOK.parents[1] / "packaging/bombadil/root/etc/codex/requirements.toml").read_text())
    [_, ours] = [h for block in codex["hooks"]["Stop"] for h in block["hooks"]]
    assert ours["command"] == "bombadil-promise-check" and "async" not in ours        # it has to be waited for
