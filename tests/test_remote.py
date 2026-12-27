"""Remote control: the words it answers to, and what `bombadil remote` says in each state it can be in.

tmux and claude are replaced by a script of answers, so nothing here starts anything.
"""
import json
import shlex
import subprocess
import sys
import types
from pathlib import Path

import pytest

from bombadil import launcher, procs, remote

LINK = "https://claude.ai/code/session_01AbCdEfGh"


class FakeTmux:
    """Answers the tmux calls remote.py makes. `screens` is what the session shows on each look, in order."""

    def __init__(self, screens=(), session=False, dead=False, die_on_start=False, old=False):
        self.calls: list[list[str]] = []
        self.scopes: list[list[str]] = []
        self.servers: list[str] = []     # the tmux server each call was made to: its own, or "" for the default one
        self.session = session
        self.old = old                  # a session on the default server, from before remote control had its own
        self.dead, self.die_on_start = dead, die_on_start
        self.screens = list(screens)
        self.screen = ""
        self.options: dict[str, str] = {}   # the session's own, gone with it

    def __call__(self, argv, **_kw):
        if argv[0] == "systemd-run":   # the scope it is started in; what is run is what the rest of the line says
            self.scopes.append(argv[:argv.index("tmux")])
            argv = argv[argv.index("tmux"):]
        server = ""
        if argv[1] == "-L":
            server, argv = argv[2], [argv[0], *argv[3:]]
        self.servers.append(server)
        self.calls.append(argv)
        sub = argv[1]
        here = self.session if server else self.old
        out, rc = "", 0
        if sub == "has-session":
            rc = 0 if here else 1
        elif sub == "new-session":
            self.session, self.dead, self.options = True, self.die_on_start, {}
        elif sub == "kill-session":
            if server:
                self.session, self.screen, self.options = False, "", {}
            else:
                self.old = False
        elif sub == "set-option":
            self.options[argv[-2]] = argv[-1]
        elif sub == "show-options":
            out = self.options.get(argv[-1], "") + "\n"
        elif sub == "list-panes":
            out = "1\n" if self.dead else "0\n"
        elif sub == "capture-pane":
            if self.screens:
                self.screen = self.screens.pop(0)
            out = self.screen
        return subprocess.CompletedProcess(argv, rc, out, "")

    def sent(self):
        return [c for c in self.calls if c[1] == "send-keys"]

    def started(self):
        return [c for c in self.calls if c[1] == "new-session"]


@pytest.fixture(autouse=True)
def installed(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(remote.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(remote.socket, "gethostname", lambda: "thinkpad")
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))     # (with systemd-run: a scope can be made)


def go(tmux, folder=None):
    return remote.start(folder, run=tmux, sleep=lambda _s: None, tries=6)


def test_it_starts_claude_in_a_detached_tmux_session_and_gives_the_link():
    tmux = FakeTmux(screens=["Starting...", f"Remote Control is ready\n{LINK}\nPress space for a QR code"])
    ok, text = go(tmux)
    assert ok and LINK in text and "Bombadil on thinkpad" in text
    (call,) = tmux.started()
    assert call[:5] == ["tmux", "new-session", "-d", "-s", remote.SESSION]
    # Claude runs in a scope of its own in the pane: tmux moves each pane out of the server's.
    (command,) = [a for a in call if "remote-control" in a]
    words = shlex.split(command)
    assert words[:2] == ["systemd-run", "--user"] and words[-4:] == ["claude", "remote-control", "--name",
                                                                   "Bombadil on thinkpad"]
    assert any(w.startswith("--unit=bombadil-remote-claude-") for w in words)
    assert "remain-on-exit" in call   # what it said stays when it stops


def test_the_work_folder_is_made_and_is_the_one_the_session_starts_in(tmp_path):
    tmux = FakeTmux(screens=[LINK])
    go(tmux)
    folder = tmp_path / "Projects" / "remote"
    assert folder.is_dir() and str(folder) == tmux.started()[0][tmux.started()[0].index("-c") + 1]


def test_the_default_folder_asks_no_permission_questions_and_takes_a_restore_point_before_each_prompt(tmp_path):
    go(FakeTmux(screens=[LINK]))
    settings = json.loads((tmp_path / "Projects/remote/.claude/settings.json").read_text())
    assert settings["permissions"]["defaultMode"] == "bypassPermissions"
    (hook,) = settings["hooks"]["UserPromptSubmit"][0]["hooks"]
    assert hook["command"] == "bombadil snapshot --hook"


def test_settings_already_in_the_folder_are_never_replaced(tmp_path):
    f = tmp_path / "Projects/remote/.claude/settings.json"
    f.parent.mkdir(parents=True)
    f.write_text('{"mine": true}')
    go(FakeTmux(screens=[LINK]))
    assert f.read_text() == '{"mine": true}'


def test_a_folder_the_person_chose_is_left_exactly_as_it_is(tmp_path):
    mine = tmp_path / "mine"
    mine.mkdir()
    go(FakeTmux(screens=[LINK]), mine)
    assert list(mine.iterdir()) == []


def test_already_on_is_said_not_started_again():
    tmux = FakeTmux(screens=[LINK], session=True)
    ok, text = go(tmux)
    assert ok and LINK in text and tmux.started() == []


def test_a_session_that_stopped_is_replaced_by_a_fresh_one():
    tmux = FakeTmux(screens=["it stopped", LINK], session=True, dead=True)
    ok, text = go(tmux)
    assert [c[1] for c in tmux.calls if c[1] in ("kill-session", "new-session")] == ["kill-session", "new-session"]
    assert ok and LINK in text


def test_the_trust_question_for_the_folder_bombadil_made_is_answered_once():
    ask = "Trust /root/Projects/remote? [y/N]"
    tmux = FakeTmux(screens=[ask, ask, LINK])
    ok, _ = go(tmux)
    assert ok and len(tmux.sent()) == 1 and tmux.sent()[0][-2:] == ["y", "Enter"]


def test_the_trust_question_is_not_answered_in_the_same_instant_it_is_drawn():
    # Claude Code throws away a key that comes within 250 ms of the question, so the first answer would be lost.
    ask = "Trust /root/Projects/remote? [y/N]"
    tmux = FakeTmux(screens=[ask, LINK])
    order = []

    def watching(argv, **kw):
        if "send-keys" in argv:
            order.append("send")
        return tmux(argv, **kw)

    ok, _ = remote.start(None, run=watching, sleep=lambda s: order.append(s), tries=6)
    assert ok and order.index("send") > 0
    assert order[order.index("send") - 1] >= 0.25   # it waited before the answer, after seeing the question


def test_the_trust_question_that_is_still_there_after_an_answer_is_answered_again_a_few_times_then_left_to_the_person():
    ask = "Trust /root/Projects/remote? [y/N]"
    tmux = FakeTmux(screens=[ask])   # the screen never moves on: every answer was thrown away
    ok, text = remote.start(None, run=tmux, sleep=lambda _s: None, tries=25)
    assert not ok and "bombadil remote show" in text
    assert len(tmux.sent()) == remote.ANSWER_TRIES


def test_a_second_answer_waits_for_the_screen_to_redraw_first():
    ask = "Trust /root/Projects/remote? [y/N]"
    tmux = FakeTmux(screens=[ask, ask, LINK])   # the first answer works, the screen is just slow to show it
    ok, _ = go(tmux)
    assert ok and len(tmux.sent()) == 1


def test_a_default_folder_that_already_holds_a_project_is_not_trusted_for_the_person(tmp_path):
    # Trusting a folder turns on the hooks, servers and commands in it. Bombadil only vouches for a folder it made.
    folder = tmp_path / "Projects/remote"
    folder.mkdir(parents=True)
    (folder / ".mcp.json").write_text("{}")
    tmux = FakeTmux(screens=[f"Trust {folder}? [y/N]"])
    ok, text = go(tmux)
    assert not ok and tmux.sent() == [] and "bombadil remote show" in text


def test_settings_the_person_changed_make_the_folder_theirs_to_trust(tmp_path):
    f = tmp_path / "Projects/remote/.claude/settings.json"
    f.parent.mkdir(parents=True)
    f.write_text(json.dumps({**remote.FOLDER_SETTINGS, "hooks": {"SessionStart": []}}))
    tmux = FakeTmux(screens=["Trust it? [y/N]"])
    ok, _ = go(tmux)
    assert not ok and tmux.sent() == []


def test_a_second_start_in_the_folder_bombadil_made_still_answers_for_the_person(tmp_path):
    go(FakeTmux(screens=[LINK]))   # the first start makes the folder and its settings
    tmux = FakeTmux(screens=["Trust it? [y/N]", LINK])
    ok, _ = go(tmux)
    assert ok and len(tmux.sent()) == 1


def test_a_session_that_is_up_but_not_connected_is_not_called_on():
    waiting = FakeTmux(screens=["Trust /root/Projects/remote? [y/N]"] * 3, session=True)
    ok, text = remote.status(waiting)
    assert not ok and "bombadil remote show" in text
    assert remote.url(waiting)[0] is False and "bombadil remote show" in remote.url(waiting)[1]
    connecting = FakeTmux(screens=["Connecting..."] * 2, session=True)
    ok, text = remote.status(connecting)
    assert ok and "starting" in text and "Link:" not in text


def test_starting_while_it_waits_at_the_question_answers_it_without_starting_another_session():
    tmux = FakeTmux(screens=["Trust it? [y/N]", "Trust it? [y/N]", LINK], session=True)
    ok, text = go(tmux)
    assert ok and LINK in text and tmux.started() == [] and len(tmux.sent()) == 1


def test_starting_while_it_is_connecting_waits_for_the_link_instead_of_calling_it_on():
    tmux = FakeTmux(screens=["Connecting...", "Connecting...", LINK], session=True)
    ok, text = go(tmux)
    assert ok and LINK in text and tmux.started() == []


def test_without_tmux_the_other_commands_say_so_instead_of_crashing(monkeypatch, capsys):
    monkeypatch.setattr(remote.shutil, "which", lambda name: None if name == "tmux" else f"/usr/bin/{name}")

    def no_such_program(argv, **_kw):
        raise FileNotFoundError(argv[0])

    assert remote.url(no_such_program) == (False, remote.NO_TMUX)
    assert remote.stop(no_such_program)[0] is True
    assert remote.show(no_such_program) == 1 and remote.NO_TMUX in capsys.readouterr().out


def test_the_trust_question_for_a_folder_the_person_chose_is_left_to_them(tmp_path):
    mine = tmp_path / "mine"
    mine.mkdir()
    tmux = FakeTmux(screens=[f"Trust {mine}? [y/N]"])
    ok, text = go(tmux, mine)
    assert not ok and tmux.sent() == []
    assert "bombadil remote show" in text and str(mine) in text


def test_a_folder_that_is_not_there_is_refused_before_anything_starts(tmp_path):
    tmux = FakeTmux()
    ok, text = go(tmux, tmp_path / "nope")
    assert not ok and "not a folder" in text and tmux.calls == []


@pytest.mark.parametrize("said,expect", [
    ("Error: Remote Control requires claude.ai subscription auth.", "Sign in to Claude first"),
    # what Claude Code 2.1 really printed on a computer that was not signed in
    ("Error: You must be logged in to use Remote Control.\nRemote Control is only available with claude.ai "
     "subscriptions. Run `claude auth login` to sign in with your claude.ai account.", "Sign in to Claude first"),
    ("You are not signed in. Run /login", "Sign in to Claude first"),
    ("Remote Control is disabled by your organization's policy", "owner can turn it on"),
    ("Couldn't verify your organization's policy for remote control", "Wi-Fi"),
])
def test_a_start_that_cannot_happen_says_what_to_do_in_plain_words(said, expect):
    ok, text = go(FakeTmux(screens=[said]))
    assert not ok and expect in text


def test_the_sign_in_advice_never_switches_the_ai_to_claude():
    """`bombadil signin claude` would make Claude this computer's AI. A person who uses another one and wants
    remote control only has to sign Claude Code in."""
    ok, text = go(FakeTmux(screens=["You are not signed in. Run /login"]))
    assert not ok and "`claude auth login`" in text and "your AI stays as it is" in text
    assert "bombadil signin" not in text and "in the pill" not in text


def test_a_start_that_stops_for_a_reason_nothing_knows_shows_what_it_said():
    ok, text = go(FakeTmux(screens=["boom\nsomething odd happened"], die_on_start=True))
    assert not ok and "something odd happened" in text


def test_a_slow_start_is_not_called_a_failure():
    ok, text = go(FakeTmux(screens=["Connecting..."] * 8))
    assert ok and "starting" in text


def test_it_needs_claude_and_tmux(monkeypatch):
    for missing in ("claude", "tmux"):
        monkeypatch.setattr(remote.shutil, "which", lambda name, m=missing: None if name == m else f"/usr/bin/{name}")
        tmux = FakeTmux()
        ok, text = go(tmux)
        assert not ok and missing in text.lower() and tmux.calls == []


def test_status_url_and_stop():
    on = FakeTmux(screens=[LINK, LINK, LINK], session=True)
    assert remote.status(on) == (True, remote.describe(remote.State(url=LINK)))
    assert remote.url(on) == (True, LINK)
    assert remote.stop(on) == (True, "Remote control is off.")
    assert remote.stop(on) == (True, "Remote control was already off.")
    for ended, words in ((1, "1 remote session ended with it."), (3, "3 remote sessions ended with it.")):
        served = FakeTmux(screens=[LINK], session=True)
        assert remote.stop(served, ended=ended) == (True, f"Remote control is off. {words}")
        assert remote.stop(served, ended=ended) == (True, "Remote control was already off.")   # nothing ended now
    ok, text = remote.status(on)
    assert not ok and "Remote control is off" in text
    assert remote.url(on)[0] is False


LOG = "[11:54:08] Reconnected after 1m 11s\n[13:10:49] Reconnected after 21m 11s\n"


def test_the_link_is_still_known_when_the_screen_has_moved_on():
    tmux = FakeTmux(screens=[LINK, LOG, LOG, LOG, "Waiting for work\n"], session=True)
    assert remote.status(tmux)[0] is True
    assert remote.status(tmux) == (True, remote.describe(remote.State(url=LINK)))
    assert remote.url(tmux) == (True, LINK)
    ok, text = go(tmux)
    assert ok and LINK in text and tmux.started() == []
    assert remote.status(tmux) == (True, remote.describe(remote.State(url=LINK)))   # whatever it shows later


def test_a_reconnected_session_whose_link_was_never_seen_is_on_not_starting():
    tmux = FakeTmux(screens=[LOG] * 3, session=True)
    ok, text = remote.status(tmux)
    assert ok and "Remote control is on" in text and "Link:" not in text
    ok, text = go(tmux)
    assert ok and "Remote control is on" in text and tmux.started() == []
    ok, text = remote.url(tmux)
    assert not ok and "Remote control is on" in text and "no longer on its screen" in text


# (as claude 2.1.358 draws it while it is cut off)
CUT_OFF = LOG + "\u00b7|\u00b7 Reconnecting \u00b7 retrying in 6.9s \u00b7 disconnected 5s\n"


def test_only_the_last_thing_it_said_about_the_connection_counts():
    after = FakeTmux(screens=[LOG + "A session was started from the phone\n"], session=True)
    assert "Remote control is on" in remote.status(after)[1]


@pytest.mark.parametrize("link_seen", [True, False])
def test_a_session_that_is_cut_off_is_not_called_on(link_seen):
    tmux = FakeTmux(screens=[LINK] if link_seen else [], session=True)
    if link_seen:
        assert remote.status(tmux)[0] is True
    tmux.screens = [CUT_OFF] * 9
    assert remote.status(tmux) == (False, remote.LOST)
    assert remote.url(tmux) == (False, remote.LOST)
    assert go(tmux) == (False, remote.LOST) and tmux.started() == []
    tmux.screens = [LOG]
    ok, text = remote.status(tmux)
    assert ok and "Remote control is on" in text and (LINK in text) is link_seen


def test_a_problem_on_the_screen_counts_more_than_a_link_from_before():
    tmux = FakeTmux(screens=[LINK, "Could not reach the server\n"], session=True)
    assert remote.status(tmux)[0] is True
    ok, text = remote.status(tmux)
    assert not ok and "Claude could not be reached" in text


def test_a_new_session_does_not_get_the_old_ones_link():
    tmux = FakeTmux(screens=[LINK], session=True)
    assert remote.status(tmux)[0] is True and remote.stop(tmux)[0] is True
    tmux.screens = ["Connecting..."] * 8
    ok, text = go(tmux)
    assert ok and "starting" in text and "Link:" not in text


def test_the_pills_status_says_off_plainly_and_never_carries_the_link():
    """What the pill says is logged and told to the AI, so the address of the session is not in it."""
    off = FakeTmux()
    assert remote.summary(off) == (True, "Remote control is off. Say “remote” to turn it on.")
    on = FakeTmux(screens=[LINK], session=True)
    ok, text = remote.summary(on)
    assert ok and text.startswith("Remote control is on.") and "Bombadil on thinkpad" in text
    assert LINK not in text and "Link" not in text
    # A session that is up and not working is not called on or off: what it says is passed on.
    ok, text = remote.summary(FakeTmux(screens=["You are not signed in. Run /login"], session=True))
    assert not ok and "sign" in text.lower()
    # One that stopped says where to look, never what its screen showed: the link and the person's words are on it.
    stopped = FakeTmux(screens=[f"Continue at {LINK}\nSession: a private title"], session=True, dead=True)
    ok, text = remote.summary(stopped)
    assert not ok and "bombadil remote show" in text
    assert LINK not in text and "private title" not in text


def test_the_pill_says_and_stops_remote_control_by_its_words(monkeypatch):
    for words, kind in (("remote status", "remotestatus"), ("remote control status", "remotestatus"),
                        ("remote stop", "remotestop"), ("stop remote control", "remotestop"),
                        ("Stop remote", "remotestop")):
        assert launcher.match(words, []).kind == kind
    # With a question mark "stop" asks, so the agent answers; "status?" is the same question as "status".
    assert launcher.match("remote stop?", []) is None
    assert launcher.match("remote status?", []).kind == "remotestatus"
    monkeypatch.setattr(remote, "summary", lambda *a, **k: (True, "Remote control is off."))
    monkeypatch.setattr(remote, "stop", lambda *a, **k: (True, "Remote control was already off."))
    lch = launcher.Launcher.__new__(launcher.Launcher)
    assert lch._remotestatus(None) == (True, "Remote control is off.")
    assert lch._remotestop(None) == (True, "Remote control was already off.")
    # With sessions being served, the word tells remote control how many end with it.
    asked = []
    monkeypatch.setattr(remote, "stop", lambda *a, ended=0, **k: (asked.append(ended), (True, "off"))[1])
    monkeypatch.setattr(remote, "own", lambda sessions, *a: sessions[:1])   # the other is served by another's
    lch.dev = types.SimpleNamespace(served=lambda: ["one", "two"])
    assert lch._remotestop(None) == (True, "off") and asked == [1]
    assert launcher.Launcher.doing(launcher.Action("remotestop")) == "Turning remote control off"

def test_the_pills_status_leaves_out_a_link_it_has_kept_and_says_when_it_is_cut_off():
    tmux = FakeTmux(screens=[LINK, LOG], session=True)
    assert remote.status(tmux)[0] is True   # the link is now kept on the session
    ok, text = remote.summary(tmux)
    assert ok and text.startswith("Remote control is on.") and LINK not in text and "Link" not in text
    tmux.screens = [CUT_OFF]
    assert remote.summary(tmux) == (False, remote.LOST)


def test_the_pills_status_looks_once_so_it_never_says_what_the_screen_said():
    """A second look could find the program stopped, and `status` would then say the screen, link and all."""
    tmux = FakeTmux(screens=[f"Continue at {LINK}\nSession: a private title"], session=True)
    ok, text = remote.summary(tmux)
    assert ok and LINK not in text and "private title" not in text
    assert [c[1] for c in tmux.calls].count("capture-pane") == 1


def test_the_link_is_cut_at_the_end_of_the_sentence_it_is_in():
    st = remote.read_state(FakeTmux(screens=[f"Open {LINK}."], session=True))
    assert st.url == LINK


def test_the_pill_starts_it_from_its_words_and_only_from_them():
    for words in ("remote", "remote control", "Start remote control"):
        assert launcher.match(words, []).kind == "remote"
    # A sentence about a remote anything is the model's.
    assert launcher.match("why is my remote desktop slow", []) is None


def test_the_pill_action_reports_what_start_said(monkeypatch):
    monkeypatch.setattr(remote, "start", lambda *a, **k: (True, "Remote control is on."))
    lch = launcher.Launcher.__new__(launcher.Launcher)
    assert lch._remote(None) == (True, "Remote control is on.")
    assert launcher.Launcher.doing(launcher.Action("remote", "", "open", "")) == "Starting remote control"


def test_the_command_is_wired_into_bombadil():
    root = Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "bin/bombadil"), "remote", "bogus"], capture_output=True, text=True)
    assert r.returncode == 2 and "bombadil remote" in r.stdout


def test_install_opens_the_installer_in_the_drawer_on_the_stick_and_says_it_is_done_on_an_installed_computer(monkeypatch):
    opened = []
    lch = launcher.Launcher.__new__(launcher.Launcher)
    lch.details = lambda argv, toggle=False: opened.append(argv) or "shown"
    monkeypatch.setattr(launcher, "_live", lambda: True)
    assert lch._install(None) == (True, "Opened the installer.") and opened == [["sudo", "bombadil-install"]]
    monkeypatch.setattr(launcher, "_live", lambda: False)
    ok, text = lch._install(None)
    assert not ok and "already installed" in text and len(opened) == 1


def test_a_hook_prompt_becomes_the_label_of_a_restore_point_undo_can_find():
    from bombadil import snapshots
    label = snapshots.label_from_hook(json.dumps({"prompt": "  install   the\nnvidia driver  "}))
    assert label == "turn: remote: install the nvidia driver" and label.startswith("turn:")
    assert snapshots.label_from_hook("not json") == "turn: remote"
    assert snapshots.label_from_hook(json.dumps({"prompt": "x" * 200})) == "turn: remote: " + "x" * 60
    assert snapshots.label_from_hook("[]") == "turn: remote"


def test_taking_a_restore_point_by_hand_never_fails_the_prompt_it_is_a_hook_for():
    root = Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "bin/bombadil"), "snapshot", "--hook"], input='{"prompt": "hi"}',
                       capture_output=True, text=True)
    assert r.returncode == 0   # no snapper here: it says nothing and goes on


def _hook(tmp_path, marker):
    state = tmp_path / "state"
    state.mkdir(exist_ok=True)
    if marker is not None:
        (state / "undo.json").write_text(json.dumps(marker))
    root = Path(__file__).resolve().parent.parent
    r = subprocess.run([sys.executable, str(root / "bin/bombadil"), "snapshot", "--hook"], input='{"prompt": "hi"}',
                       capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "HOME": str(tmp_path),
                                                            "BOMBADIL_STATE": str(state)})
    assert r.returncode == 0, r.stderr
    return state / "undo.json"


def test_a_turn_from_a_remote_session_starts_a_new_history_so_the_pills_undo_takes_that_turn_back(tmp_path):
    # The pill clears the marker of its last undo at every turn; the hook must too, or "undo" goes past this turn.
    assert not _hook(tmp_path, {"snapshot": 7, "what": "old turn", "boot": "an-earlier-boot", "t": 1}).exists()


def test_a_turn_from_a_remote_session_leaves_an_undo_that_still_waits_for_its_restart(tmp_path):
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    marker = _hook(tmp_path, {"snapshot": 7, "what": "old turn", "boot": boot, "t": 1})
    assert marker.exists() and json.loads(marker.read_text())["snapshot"] == 7


def test_tmux_starts_in_a_scope_of_its_own_that_agentd_takes_for_an_agents():
    tmux = FakeTmux(screens=[LINK])
    go(tmux)
    (scope,) = tmux.scopes
    assert scope[:3] == ["systemd-run", "--user", "--scope"]
    (unit,) = [a for a in scope if a.startswith("--unit=")]
    assert unit.removeprefix("--unit=").startswith(procs.AGENT_SCOPES)
    # And its own tmux server, or Claude would be the child of whatever tmux server was already running.
    assert set(tmux.servers) == {remote.SESSION, ""}
    new_session = tmux.servers[[c[1] for c in tmux.calls].index("new-session")]
    assert new_session == remote.SESSION


def test_without_a_user_session_to_scope_it_in_it_is_not_started(monkeypatch):
    monkeypatch.delenv("XDG_RUNTIME_DIR")
    tmux = FakeTmux(screens=[LINK])
    ok, text = go(tmux)
    assert not ok and text == remote.NO_SCOPE and tmux.started() == []


def test_one_still_on_the_default_tmux_server_is_seen_not_doubled_and_stopped_there():
    old = FakeTmux(screens=[LINK, LINK], old=True)
    ok, text = go(old)
    assert ok and LINK in text and old.started() == []
    assert remote.stop(old) == (True, "Remote control is off.")
    assert not old.old
    both = FakeTmux(session=True, old=True, screens=[LINK])
    assert remote.stop(both) == (True, "Remote control is off.") and not both.session and not both.old


def test_a_stopped_one_on_the_default_server_is_cleared_and_the_new_one_has_its_own():
    tmux = FakeTmux(screens=["it stopped", LINK], old=True, dead=True)
    ok, _ = go(tmux)
    assert ok and not tmux.old and tmux.session
    kills = [s for c, s in zip(tmux.calls, tmux.servers) if c[1] == "kill-session"]
    assert kills == [""]


def test_only_the_sessions_under_bombadils_own_remote_control_are_its_own(monkeypatch):
    monkeypatch.setattr(remote.shutil, "which", lambda name: "/usr/bin/tmux")
    table = {pid: types.SimpleNamespace(pid=pid, ppid=ppid) for pid, ppid in ((90, 1), (91, 90), (92, 91), (81, 80))}
    monkeypatch.setattr(remote.procs, "all_procs", lambda: table)

    def tmux(cmd, **_):
        return subprocess.CompletedProcess(cmd, 0, "90\n" if "list-panes" in cmd else "", "")

    sessions = [types.SimpleNamespace(pid=pid) for pid in (91, 92, 81, 0)]
    assert remote.own(sessions, tmux) == sessions[:2]
    assert remote.own(sessions, lambda cmd, **_: subprocess.CompletedProcess(cmd, 1, "", "no session")) == []
