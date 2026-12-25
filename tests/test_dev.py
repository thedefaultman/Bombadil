"""Coding sessions: names, the registry, the hooks' states and the one line in the pill."""

import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from payload import PAYLOAD

from bombadil import dev, launcher, paths

ROOT = Path(__file__).resolve().parents[1]


class FakeZellij:
    """Stands in for subprocess.run: records every command; zellij sessions start and end."""

    def __init__(self):
        self.calls = []
        self.running = set()
        self.envs = []

    def __call__(self, argv, **kw):
        argv = list(argv)
        self.calls.append(argv)
        if argv[0] == "git":
            return subprocess.run(argv, **{k: v for k, v in kw.items() if k != "timeout"})
        z = next((i for i, a in enumerate(argv) if a.endswith("zellij")), None)
        out = ""
        if z is not None:
            rest = argv[z + 1:]
            if rest[:1] == ["list-sessions"]:
                out = "\n".join(sorted(self.running))
            elif "--create-background" in rest:
                self.running.add(rest[rest.index("--create-background") + 1])
                self.envs.append(kw.get("env") or {})
            elif rest[:1] == ["kill-session"]:
                self.running.discard(rest[1])
            elif rest[:1] == ["-s"] and rest[2:4] == ["action", "list-panes"]:
                # zellij's default layout: its link plugin, the two bars and the tool's pane.
                out = json.dumps([{"id": 0, "is_plugin": True, "plugin_url": "zellij:link"},
                                  {"id": 1, "is_plugin": True, "plugin_url": "tab-bar"},
                                  {"id": 2, "is_plugin": True, "plugin_url": "status-bar"},
                                  {"id": 0, "is_plugin": False, "plugin_url": None}])
        return subprocess.CompletedProcess(argv, 1 if argv[0] == "pgrep" else 0, out, "")

    def started(self):
        return [c for c in self.calls if "--create-background" in c]


class Spawns(list):
    def __call__(self, argv, **kw):
        self.append(list(argv))


@pytest.fixture
def projects(home, monkeypatch):
    root = home / "Projects"
    for name in ("myapp", "Bombadil", "notes"):
        (root / name).mkdir(parents=True)
    for name in ("myapp", "Bombadil"):
        subprocess.run(["git", "init", "-q", "-b", "main", str(root / name)], check=True)
        subprocess.run(["git", "-C", str(root / name), "-c", "user.email=a@b", "-c", "user.name=a", "commit", "-q",
                        "--allow-empty", "-m", "first"], check=True)
    monkeypatch.setenv("BOMBADIL_NO_SCOPE", "1")
    monkeypatch.setattr(dev.procs, "_scope_ok", None)
    return root


def _dev(clock=None):
    z, spawns = FakeZellij(), Spawns()
    d = dev.Dev(runner=z, spawn=spawns, clock=clock or time.time)
    d.hypr = type("NoHypr", (), {"available": False})()
    return d, z, spawns


# -- words --

def test_launcher_forms_name_projects_and_sessions(projects):
    d, _, _ = _dev()
    a = launcher.match("claude myapp", [], d)
    assert (a.kind, a.verb, a.tool, a.target, a.role, a.title) == \
        ("session", "start", "claude", "myapp", "claude", "claude on Myapp")
    a = launcher.match("Codex bombadil reviewer", [], d)
    assert (a.kind, a.tool, a.target, a.role, a.title) == ("session", "codex", "Bombadil", "reviewer",
                                                         "reviewer on Bombadil")
    assert launcher.match("shell notes", [], d).tool == "shell"
    a = launcher.match("myapp", [], d)
    assert (a.kind, a.target) == ("project", "myapp")
    assert launcher.match("what's running?", [], d).kind == "sessions"
    # Not ours: a project that is not there, a sentence, the tool's name alone.
    for text in ("claude nothere", "claude what is this", "claude", "codex", "end", "reviewer"):
        assert launcher.match(text, [], d) is None, text
    # Without sessions (tests, a client that has none) nothing changes.
    assert launcher.match("claude myapp", []) is None
    # Core words still win.
    assert launcher.match("undo", [], d).kind == "undo"


def test_a_named_session_comes_back_by_its_name(projects):
    d, _, _ = _dev()
    ok, line = d.open("claude", "bombadil", "reviewer")
    assert ok and line == "Started reviewer on Bombadil.", line
    a = launcher.match("reviewer", [], d)
    assert (a.kind, a.verb, a.target) == ("session", "open", "bombadil/reviewer")
    assert launcher.match("switch to reviewer", [], d).target == "bombadil/reviewer"
    assert launcher.match("reviewer on bombadil", [], d).target == "bombadil/reviewer"
    a = launcher.match("end reviewer", [], d)
    assert (a.kind, a.target) == ("end", "bombadil/reviewer")
    # The same role on two projects: say which.
    d.open("claude", "myapp", "reviewer")
    a = launcher.match("reviewer", [], d)
    assert a.kind == "choose" and a.title == "reviewer is on Myapp and Bombadil"
    assert launcher.match("reviewer myapp", [], d).target == "myapp/reviewer"
    names = {e["name"]: e for e in launcher.entries([], d)}
    assert names["myapp"]["kind"] == "project" and "claude myapp" in names
    assert names["bombadil/reviewer"]["words"] == ["reviewer"]


def test_end_names_sessions_a_role_cannot(projects):
    d, z, _ = _dev()
    run = launcher.Launcher(sessions=d, runner=z, spawn=Spawns())
    # A project with nothing on it; a session that is not running.
    assert run.run(launcher.match("end myapp", [], d)) == (False, "Nothing runs on Myapp.")
    assert run.run(launcher.match("end claude myapp", [], d)) == (False, "Claude on Myapp is not running.")
    d.open("claude", "myapp")
    a = launcher.match("end claude myapp", [], d)
    assert (a.kind, a.target) == ("end", "myapp/claude")
    # The project's name ends its one session...
    a = launcher.match("end myapp", [], d)
    assert (a.kind, a.target) == ("end", "myapp/claude")
    # ...and with two, asks which.
    d.open("codex", "myapp", "reviewer")
    a = launcher.match("end myapp", [], d)
    assert a.kind == "choose"
    assert run.run(a) == (False, "Myapp runs reviewer and claude: say which, as in “end reviewer myapp”.")
    assert run.run(launcher.match("end codex myapp reviewer", [], d)) == (True, "Ended reviewer on Myapp. Its copy is kept.")
    assert run.run(launcher.match("end myapp", [], d)) == (True, "Ended claude on Myapp.")
    assert run.run(launcher.match("end claude myapp", [], d)) == (False, "Claude on Myapp is not running.")
    # A role on two projects: the choice keeps the verb.
    d.open("claude", "myapp", "builder")
    d.open("claude", "bombadil", "builder")
    a = launcher.match("end builder", [], d)
    assert run.run(a) == (False, "Builder is on Bombadil and Myapp: say which, as in “end builder bombadil”.")


# -- starting, bringing back, ending --

def test_first_session_takes_the_checkout_and_the_next_one_a_copy(projects):
    d, z, spawns = _dev()
    ok, line = d.open("claude", "myapp")
    assert ok and line == "Started claude on Myapp."
    first = d.sessions["myapp/claude"]
    assert first.folder == str(projects / "myapp") and not first.copy
    # Only the tool shows: zellij's tab and status bars are closed, its link plugin kept.
    closed = [c[-1] for c in z.calls if "close-pane" in c]
    assert closed == ["plugin_1", "plugin_2"]
    cmd = z.started()[0]
    assert cmd[-6:] == ["--close-on-exit", "--", dev.bombadil_bin(), "dev", "run", "myapp/claude"]
    assert cmd[cmd.index("--create-background") + 1] == "bombadil-myapp-claude"
    env = z.envs[0]
    assert env["BOMBADIL_SESSION"] == "1" and env["BOMBADIL_DEV_ID"] == "myapp/claude"
    assert "BOMBADIL_OS" not in env
    # The viewer: foot on the zellij session, with an app id the window rules and focus use.
    assert spawns[0][0] == "foot" and "--app-id=bombadil-session-myapp-claude" in spawns[0]
    assert spawns[0][-2:] == ["attach", "bombadil-myapp-claude"]

    ok, line = d.open("codex", "myapp", "api")
    assert line == "Started api on Myapp in its own copy."
    api = d.sessions["myapp/api"]
    assert api.copy and api.folder == str(projects / ".work" / "myapp" / "api")
    assert (Path(api.folder) / ".git").exists()
    branch = subprocess.run(["git", "-C", api.folder, "branch", "--show-current"], capture_output=True, text=True)
    assert branch.stdout.strip() == "bombadil/api"
    # A shell never takes the checkout or a copy.
    d.open("shell", "myapp")
    assert d.sessions["myapp/shell"].folder == str(projects / "myapp")
    # A folder that is no git repository: the second session shares it and the line says so.
    d.open("claude", "notes")
    assert d.open("codex", "notes", "b")[1] == "Started b on Notes in the same folder, which is not a git repository."


def test_typing_the_same_name_brings_it_back_and_never_starts_two(projects):
    d, z, spawns = _dev()
    d.open("claude", "myapp")
    assert d.open("claude", "myapp") == (True, "Back to claude on Myapp.")
    assert len(z.started()) == 1 and len(spawns) == 2   # a second viewer, no second session
    ok, line = d.open("codex", "myapp", "claude")
    assert not ok and "is a Claude session" in line


def test_end_kills_the_session_and_keeps_its_copy(projects):
    d, z, _ = _dev()
    d.open("claude", "bombadil")
    d.open("claude", "bombadil", "builder")
    ok, line = d.end(d.sessions["bombadil/builder"])
    assert ok and line == "Ended builder on Bombadil. Its copy is kept."
    assert ["kill-session", "bombadil-bombadil-builder"] in [c[-2:] for c in z.calls if c[0].endswith("zellij")]
    assert Path(d.sessions["bombadil/builder"].folder).is_dir()
    assert d.snapshot()["sessions"][-1]["key"] == "bombadil/claude"   # ended ones are not shown
    # Starting it again reuses its copy, with a new conversation.
    old = d.sessions["bombadil/builder"].conversation
    assert d.open("claude", "bombadil", "builder")[1] == "Started builder on Bombadil in its own copy."
    assert d.sessions["bombadil/builder"].conversation != old


def test_after_a_restart_sessions_are_asleep_and_resume_by_id(projects, monkeypatch):
    d, z, _ = _dev()
    d.open("claude", "myapp")
    conv = d.sessions["myapp/claude"].conversation
    monkeypatch.setattr(dev, "boot_id", lambda: "another-boot")
    d2, z2, _ = _dev()
    s = d2.sessions["myapp/claude"]
    assert (s.alive, s.state, s.last) == (False, "asleep", "Stopped by a restart")
    assert d2.snapshot()["sessions"][0]["state"] == "asleep"
    assert d2.open("claude", "myapp") == (True, "Resumed claude on Myapp.")
    assert z2.started()[0][-1] == "--resume" and d2.sessions["myapp/claude"].conversation == conv


def test_agentd_restarting_keeps_running_sessions(projects):
    d, z, _ = _dev()
    d.open("claude", "myapp")
    d2 = dev.Dev(runner=z, spawn=Spawns())
    d2.hypr = d.hypr
    d2.check()
    assert d2.sessions["myapp/claude"].alive
    z.running.clear()   # its zellij went away without a word
    d2.sessions["myapp/claude"].since -= 60
    d2.check()
    s = d2.sessions["myapp/claude"]
    assert (s.alive, s.state, s.last) == (False, "failed", "Stopped unexpectedly")


def test_a_registry_that_is_not_a_registry_starts_with_none(projects):
    """agentd builds a Dev when it starts: a registry file that is unreadable, not JSON, or nested past the
    parser's depth must leave an empty one, never stop agentd from starting."""
    registry = dev.Dev.registry()
    registry.parent.mkdir(parents=True, exist_ok=True)
    for text in ("{not json", "[" * 200000 + "]" * 200000, ""):
        registry.write_text(text)
        assert dev.Dev(runner=FakeZellij(), spawn=Spawns()).sessions == {}


def test_a_zellij_that_cannot_be_asked_is_never_taken_for_gone(projects):
    d, z, _ = _dev()
    d.open("claude", "myapp")
    d.sessions["myapp/claude"].since -= 60
    d._run = lambda argv, **kw: subprocess.CompletedProcess(argv, 1, "", "zellij: broken")
    d.check()
    assert d.sessions["myapp/claude"].alive


# -- what the hooks say --

def _sig(d, event, **kw):
    m = {"type": "dev-signal", "tool": "claude", "event": event, "dev_id": "bombadil/reviewer",
         "session_id": "c0ffee", **kw}
    return d.signal(m)


def test_hooks_move_a_session_through_its_states(projects):
    d, _, _ = _dev()
    d.open("claude", "bombadil", "reviewer")
    s = d.sessions["bombadil/reviewer"]
    _sig(d, "SessionStart", session_id="new-id")
    assert s.conversation == "new-id" and s.state == "idle"
    _sig(d, "UserPromptSubmit", text="fix the flaky test")
    assert s.state == "working" and s.lines[-1] == "› fix the flaky test"
    _sig(d, "PreToolUse", tool_name="AskUserQuestion",
         tool_input={"questions": [{"question": "Run the migration on the local database?"}]})
    assert s.state == "asked" and s.last == "Run the migration on the local database?"
    assert d.line() == "reviewer on Bombadil: Run the migration on the local database?"
    _sig(d, "PostToolUse", tool_name="AskUserQuestion")
    assert s.state == "working" and d.line() == ""
    _sig(d, "PermissionRequest", tool_name="Bash", tool_input={"command": "npm test", "description": "Run the tests"})
    assert s.last == "Run the tests?"
    _sig(d, "PostToolUse", tool_name="Bash")
    _sig(d, "Stop", text="Fixed the race in snapper.\n\nDetails follow.")
    assert (s.state, s.unseen) == ("done", True)
    assert d.line() == "reviewer on Bombadil finished: Fixed the race in snapper."
    # Looking at it is what makes it seen.
    d.focused("bombadil-session-bombadil-reviewer")
    assert (s.state, s.unseen) == ("idle", False) and d.line() == ""
    # The session in front never announces itself.
    _sig(d, "UserPromptSubmit", text="and the docs")
    _sig(d, "Stop", text="Done.")
    assert s.state == "idle" and d.line() == ""
    _sig(d, "UserPromptSubmit", text="again")
    _sig(d, "StopFailure", text="API Error: overloaded")
    assert s.state == "failed"
    _sig(d, "UserPromptSubmit", text="retry")
    assert s.state == "working"
    _sig(d, "Notification", notification_type="idle_prompt", text="Claude is waiting for your input")
    assert s.state == "idle"   # Esc has no hook; the idle notice ends the moving dot


def test_several_waiting_merge_into_one_line_and_tab_walks_them(projects):
    t = [1000.0]
    d, z, spawns = _dev(clock=lambda: t[0])
    for role in ("api", "reviewer"):
        d.open("claude", "bombadil", role)
    t[0] += 10
    d.signal({"event": "Stop", "dev_id": "bombadil/api", "text": "Done."})
    t[0] += 10
    d.signal({"event": "PermissionRequest", "dev_id": "bombadil/reviewer", "tool_name": "Bash",
              "tool_input": {"command": "rm -rf build"}})
    assert d.line() == "reviewer and api are waiting"   # a question comes before a finished turn
    assert d.snapshot()["attention"] == ["bombadil/reviewer", "bombadil/api"]
    before = len(spawns)
    assert d.next() == (True, "Back to reviewer on Bombadil.")
    assert d.front == "bombadil/reviewer" and len(spawns) == before + 1
    assert d.line() == "api on Bombadil finished: Done."
    assert d.next() == (True, "Back to api on Bombadil.")
    # reviewer still asks (its dot stays lit), but you have seen it: the walk ends.
    assert d.sessions["bombadil/reviewer"].state == "asked"
    assert d.line() == "" and d.next() == (True, "Nothing needs you.")
    # A new question from it is news again.
    d.signal({"event": "PermissionRequest", "dev_id": "bombadil/reviewer", "tool_name": "Bash",
              "tool_input": {"command": "git push", "description": "Push the branch"}})
    assert d.line() == "reviewer on Bombadil: Push the branch?"


def test_bringing_a_session_back_by_name_is_looking_at_it(projects):
    d, _, _ = _dev()
    d.open("claude", "bombadil", "api")
    d.signal({"event": "Stop", "dev_id": "bombadil/api", "text": "Done."})
    assert d.line() == "api on Bombadil finished: Done."
    # No focus event arrives (another compositor, a missed event): typing its name is enough.
    assert d.open("claude", "bombadil", "api") == (True, "Back to api on Bombadil.")
    s = d.sessions["bombadil/api"]
    assert (s.state, s.unseen, d.front) == ("idle", False, "bombadil/api") and d.line() == ""


def test_a_tool_that_crashes_turns_red_and_resumes_by_its_name(projects):
    d, z, _ = _dev()
    d.open("claude", "bombadil", "builder")
    s = d.sessions["bombadil/builder"]
    d.signal({"event": "exit", "dev_id": "bombadil/builder", "code": 1, "text": "/tmp/last", "run": s.run})
    assert (s.alive, s.state, s.unseen, s.why) == (False, "failed", True, "/tmp/last")
    assert d.line() == "builder on Bombadil stopped: Claude stopped unexpectedly (exit 1)"
    assert d.next()[1].endswith("Type its name to resume it.")
    assert d.line() == ""
    z.running.discard(s.zellij)   # the wrapper ends its zellij session
    assert d.bring(s) == (True, "Resumed builder on Bombadil.")
    # An exit from an earlier run of the same name is not this run's.
    d.signal({"event": "exit", "dev_id": "bombadil/builder", "code": 0, "run": "an-earlier-run"})
    assert s.alive
    d.signal({"event": "exit", "dev_id": "bombadil/builder", "code": 0, "run": s.run})
    assert (s.alive, s.state) == (False, "ended")


def test_sessions_started_by_hand_are_listed_as_yours(projects):
    d, _, _ = _dev()
    me = os.getpid()
    d.signal({"event": "SessionStart", "tool": "claude", "session_id": "abc", "cwd": str(projects / "myapp" / "src"),
              "pid": me, "pid_start": dev._pid_start(me)})
    s = d.sessions["yours/abc"]
    assert s.yours and s.project == "myapp" and s.title == "claude on Myapp"
    d.signal({"event": "UserPromptSubmit", "session_id": "abc", "text": "hi"})
    assert s.state == "working"
    assert launcher.match("claude myapp", [], d).verb == "start"   # never taken over
    d.signal({"event": "SessionEnd", "session_id": "abc"})
    assert "yours/abc" not in d.sessions
    # One that died without saying goodbye goes with its process.
    d.signal({"event": "SessionStart", "tool": "codex", "session_id": "gone", "cwd": str(projects / ".work" / "Bombadil"
                                                                                       / "kit"), "pid": 999999})
    assert d.sessions["yours/gone"].project == "Bombadil"
    d.check()
    assert "yours/gone" not in d.sessions


def test_the_registry_is_what_the_wrapper_and_the_list_read(projects):
    d, _, _ = _dev()
    d.open("claude", "myapp")
    data = json.loads(dev.Dev.registry().read_text())
    assert data["sessions"][0]["tool"] == "claude"
    s = dev.Session.from_dict(data["sessions"][0])
    argv = dev.command_for(s, resume=False)
    assert argv[-4:] == ["--session-id", s.conversation, "-n", "claude on Myapp"]
    assert dev.command_for(s, resume=True)[-4:-2] == ["--resume", s.conversation]
    s.tool, s.conversation = "codex", "t-1"
    assert dev.command_for(s, resume=True)[-4:] == ["codex", "--no-daemon", "resume", "t-1"]
    assert any("claude on Myapp" in line for line in d.listing())


def test_the_wrapper_reports_how_its_tool_ended(projects, tmp_path, monkeypatch):
    d, _, _ = _dev()
    d.open("shell", "myapp")
    d.open("claude", "myapp")
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "claude").write_text("#!/bin/sh\nexit 3\n")
    (fake / "claude").chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake}:{os.environ['PATH']}")
    monkeypatch.setenv("SHELL", "/bin/true")
    monkeypatch.delenv("ZELLIJ_SESSION_NAME", raising=False)
    which = shutil.which
    monkeypatch.setattr(dev.shutil, "which", lambda name: None if name == "mise" else which(name))
    got = []
    assert dev.run("myapp/claude", report=got.append) == 3
    assert got[0]["event"] == "exit" and got[0]["code"] == 3 and got[0]["dev_id"] == "myapp/claude"
    got.clear()
    assert dev.run("myapp/shell", report=got.append) == 0
    assert got[0]["code"] == 0
    assert dev.run("myapp/nothing", report=got.append) == 2


# -- bombadil-signal --

def _signal(args, payload, env=None):
    e = {k: v for k, v in os.environ.items() if not k.startswith("BOMBADIL_")}
    e.update(env or {})
    return subprocess.run([sys.executable, str(ROOT / "bin" / "bombadil-signal"), *args], input=payload, env=e,
                          capture_output=True, text=True, timeout=10)


def test_the_hook_program_spools_when_agentd_is_away_and_skips_the_machine(home):
    env = {"BOMBADIL_STATE": str(home / "state"), "BOMBADIL_RUNTIME": str(home / "run"),
           "BOMBADIL_DEV_ID": "myapp/claude", "CLAUDE_PID": str(os.getpid())}
    long = "x" * 5000
    payload = json.dumps({"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": "/w", "tool_name": "Bash",
                          "tool_input": {"command": long, "description": "Run it", "content": long}})
    r = _signal(["claude"], payload, env)
    assert r.returncode == 0 and r.stdout == "" and r.stderr == ""
    msgs = dev.take_spool()
    assert len(msgs) == 1 and dev.take_spool() == []
    m = msgs[0]
    assert (m["event"], m["dev_id"], m["pid"]) == ("PreToolUse", "myapp/claude", os.getpid())
    assert m["tool_input"] == {"description": "Run it", "command": "x" * 300}   # trimmed, no file bodies
    # The machine's own agent is not a coding session.
    _signal(["claude"], payload, {**env, "BOMBADIL_OS": "1"})
    assert dev.take_spool() == []
    # Garbage in never fails the tool.
    assert _signal(["claude"], "{not json", env).returncode == 0
    # Codex's notify passes its JSON as an argument.
    note = json.dumps({"type": "agent-turn-complete", "thread-id": "t-9", "cwd": "/w",
                       "last-assistant-message": "All green."})
    _signal(["codex-notify", note], "", env)
    m = dev.take_spool()[0]
    assert (m["tool"], m["event"], m["session_id"], m["text"]) == ("codex", "agent-turn-complete", "t-9", "All green.")


def test_managed_hooks_cover_the_events_the_dots_need():
    claude = json.loads((PAYLOAD / "etc/claude-code/managed-settings.d/50-bombadil.json").read_text())
    hooks = claude["hooks"]
    for ev in ("SessionStart", "SessionEnd", "UserPromptSubmit", "PermissionRequest", "PostToolUse", "Stop",
               "StopFailure", "Notification"):
        assert hooks[ev][0]["hooks"][0]["command"] == "bombadil-signal claude", ev
        assert hooks[ev][0]["hooks"][0]["async"] is True
    assert hooks["PreToolUse"][0]["matcher"] == "AskUserQuestion"
    import tomllib
    codex = tomllib.loads((PAYLOAD / "etc/codex/requirements.toml").read_text())
    for ev in ("SessionStart", "UserPromptSubmit", "PermissionRequest", "PostToolUse", "Stop", "Interrupt",
               "SessionEnd"):
        assert codex["hooks"][ev][0]["hooks"][0]["command"] == "bombadil-signal codex", ev
    system = tomllib.loads((PAYLOAD / "etc/codex/config.toml").read_text())
    assert system["notify"] == ["bombadil-signal", "codex-notify"]
    assert system["check_for_update_on_startup"] is False and system["tui"]["notification_method"] == "osc9"
    assert not (PAYLOAD / "etc/skel/.codex").exists()   # a skel copy is never updated on an install


def test_paths_default_to_the_projects_folder(home):
    assert paths.projects_dir() == home / "Projects"
    assert dev.share_file("zellij/config.kdl").exists()


# -- what a launch must not hold up --

def _within(seconds, fn):
    """Run `fn` in a thread; True when it returned in time."""
    t = threading.Thread(target=fn, daemon=True)
    t.start()
    t.join(seconds)
    return not t.is_alive()


def test_a_slow_launch_never_stalls_what_agentd_asks_meanwhile(projects):
    now = [1_000_000.0]
    d, z, _ = _dev(clock=lambda: now[0])
    gate, inside = threading.Event(), threading.Event()
    answered = []

    def runner(argv, **kw):
        if "--create-background" in argv:
            inside.set()
            assert gate.wait(20)
        return z(argv, **kw)

    d._run = runner
    launch = threading.Thread(target=lambda: answered.append(d.open("claude", "myapp")), daemon=True)
    launch.start()
    try:
        assert inside.wait(10)
        # zellij has not listed it yet and the watcher would call it gone after this long: not while it starts.
        now[0] += dev.PENDING_SECONDS * 3
        seen = []

        def asks():
            seen.append([e["name"] for e in d.names()])
            seen.append(d.snapshot())
            d.check()
            d.focused("somewhere-else")
            seen.append(d.named("reviewer"))
            seen.append(d.on_project(Path(d.project("myapp"))))
            seen.append(d.attention())

        assert _within(5, asks), "a launch holds the registry's lock"
        snap = seen[1]
        assert [(x["project"], x["alive"]) for x in snap["sessions"]] == [("myapp", True)]
    finally:
        gate.set()
        launch.join(20)
    assert answered and answered[0][0] and d.sessions["myapp/claude"].alive


def test_ending_a_session_waits_for_its_own_launch(projects):
    d, z, _ = _dev()
    gate, inside = threading.Event(), threading.Event()
    order = []

    def runner(argv, **kw):
        if "--create-background" in argv:
            inside.set()
            assert gate.wait(20)
        return z(argv, **kw)

    d._run = runner
    launch = threading.Thread(target=lambda: order.append(("started", d.open("shell", "myapp")[0])), daemon=True)
    launch.start()
    assert inside.wait(10)
    s = d.sessions["myapp/shell"]
    ender = threading.Thread(target=lambda: order.append(("ended", d.end(s)[0])), daemon=True)
    ender.start()
    time.sleep(0.2)
    assert order == []          # the end is queued behind the launch, not racing it
    gate.set()
    launch.join(20)
    ender.join(20)
    assert order == [("started", True), ("ended", True)] and d.sessions["myapp/shell"].state == "ended"


def test_a_restart_asks_which_window_is_in_front(projects):
    d, _, _ = _dev()
    d.open("shell", "myapp")
    s = d.sessions["myapp/shell"]

    class Asked:
        available = False

        def __init__(self, text):
            self.text = text

        def request(self, command):
            assert command == "j/activewindow"
            return self.text

    d.front = None
    d.hypr = Asked(json.dumps({"class": s.app_id}))
    d.look_at_front()
    assert d.front == s.key
    d.hypr = Asked("{}")            # no window in front, or a compositor that says nothing: nothing changes
    d.look_at_front()
    d.hypr = Asked("not json")
    d.look_at_front()
    assert d.front == s.key


def _slow_agentd(path, hold):
    """A socket that takes the line and is slow to say goodbye."""
    srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    srv.bind(str(path))
    srv.listen(1)
    got = []

    def serve():
        conn, _ = srv.accept()
        with conn:
            data = b""
            while chunk := conn.recv(65536):
                data += chunk
            got.append(data)
            time.sleep(hold)
        srv.close()

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    return t, got


def test_a_line_agentd_took_but_was_slow_to_answer_is_not_spooled_too(home, monkeypatch):
    sock = home / "slow.sock"
    monkeypatch.setenv("BOMBADIL_SOCKET", str(sock))
    t, got = _slow_agentd(sock, hold=1.6)
    dev.send_signal({"type": "dev-signal", "event": "Stop"})
    t.join(5)
    assert got and b'"Stop"' in got[0]
    assert not dev.spool().exists()
    # And with nobody there at all it is kept for when agentd starts.
    monkeypatch.setenv("BOMBADIL_SOCKET", str(home / "nobody.sock"))
    dev.send_signal({"type": "dev-signal", "event": "Stop"})
    assert [m["event"] for m in dev.take_spool()] == ["Stop"]


def test_the_hook_program_does_not_spool_a_line_agentd_already_has(home):
    sock = home / "slow-hook.sock"
    t, got = _slow_agentd(sock, hold=1.6)
    env = {"BOMBADIL_STATE": str(home / "state"), "BOMBADIL_SOCKET": str(sock), "CLAUDE_PID": str(os.getpid())}
    payload = json.dumps({"hook_event_name": "Stop", "session_id": "s1", "cwd": "/w"})
    assert _signal(["claude"], payload, env).returncode == 0
    t.join(5)
    assert got and b'"Stop"' in got[0]
    assert not (home / "state" / "dev" / "signals.jsonl").exists()


def test_bombadils_own_words_are_never_shadowed_by_a_project_of_the_same_name(projects):
    for name in ("mail", "opus", "terminal", "brain", "tips", "help", "today", "slack", "calendar"):
        (projects / name).mkdir()
    d, _, _ = _dev()
    for text in ("mail", "open mail", "inbox"):
        assert launcher.match(text, [], d).kind == "mail", text
    a = launcher.match("switch to opus", [], d)
    assert (a.kind, a.target) == ("model", "opus")
    assert launcher.match("terminal", [], d).kind == "panel"
    assert [launcher.match(text, [], d).target for text in ("today", "show today", "slack")] == ["today", "today", "unread"]
    assert [launcher.match(text, [], d).target for text in ("calendar", "open the calendar")] == ["today", "today"]
    assert launcher.match("open the brain", [], d).kind == "brain"
    for text in ("tips", "help", "open tips", "show tips"):
        assert launcher.match(text, [], d).kind == "tips", text
    # The project is still there, by its tool.
    a = launcher.match("claude mail", [], d)
    assert (a.kind, a.tool, a.target) == ("session", "claude", "mail")
    assert launcher.match("claude tips", [], d).kind == "session"
    # And a project that is no word of ours is named plainly, as before.
    assert launcher.match("myapp", [], d).kind == "project"
