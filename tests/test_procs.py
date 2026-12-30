import os
import signal
import subprocess
import sys
import textwrap
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bombadil import procs, remote

REMOTE = procs.under_remote_control      # conftest stands in for it; the tests here are of the real one

TREE = textwrap.dedent("""
    import os, signal, subprocess, sys, time
    sleep = [sys.executable, "-c", "import time; time.sleep(60)"]
    kids = [
        subprocess.Popen(sleep + ["worker"]),
        # a daemon that left its session and process group, like sudo with a pty does
        subprocess.Popen(sleep + ["daemon"], start_new_session=True),
        # a window the turn opened: it must survive Stop
        subprocess.Popen(sleep + ["--class=bombadil-browser"]),
        # something that ignores SIGINT and SIGTERM
        subprocess.Popen([sys.executable, "-c",
                          "import signal, time; signal.signal(signal.SIGINT, signal.SIG_IGN); "
                          "signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)", "stubborn"]),
    ]
    print(" ".join(str(k.pid) for k in kids), flush=True)
    time.sleep(60)
""")


def _alive(pid):
    p = procs.read(pid)
    return p is not None and not procs._zombie(pid)


def test_stop_ends_the_whole_turn_but_not_the_windows_it_opened():
    root = subprocess.Popen([sys.executable, "-c", TREE], stdout=subprocess.PIPE, text=True)
    worker, daemon, window, stubborn = map(int, root.stdout.readline().split())
    time.sleep(0.3)
    try:
        members = procs.Stopper().members(root.pid)
        assert {root.pid, worker, daemon, stubborn} <= set(members)
        assert window not in members
        out = procs.Stopper(grace=1.0).stop(root.pid)
        root.wait(timeout=5)
        time.sleep(0.2)
        assert not any(_alive(p) for p in (worker, daemon, stubborn))
        assert _alive(window)
        assert out["killed"] >= 1   # the stubborn one needed SIGKILL
    finally:
        for pid in (worker, daemon, window, stubborn):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        root.kill()


def test_root_commands_under_sudo_are_left_to_sudo_on_sigint(monkeypatch):
    """sudo relays SIGINT to its command; signalling both would interrupt pacman twice."""
    table = {
        10: procs.Proc(10, 1, 1000, 5, "claude", "claude\0-p"),
        11: procs.Proc(11, 10, 1000, 6, "sudo", "sudo\0pacman\0-S\0docker"),
        12: procs.Proc(12, 11, 0, 7, "pacman", "pacman\0-S\0docker"),
        13: procs.Proc(13, 1, 0, 8, "pacman", "pacman\0-S\0orphan"),   # its sudo is gone
    }
    sent, sudo_calls = [], []
    monkeypatch.setattr(procs, "read", lambda pid: table.get(pid))

    def kill(pid, sig):
        if table[pid].uid == 0:
            raise PermissionError
        sent.append((pid, sig))

    monkeypatch.setattr(procs.os, "kill", kill)
    s = procs.Stopper(runner=lambda argv, **k: sudo_calls.append(argv))
    s._signal(table, signal.SIGINT, relayed=True)
    assert sent == [(10, signal.SIGINT), (11, signal.SIGINT)]
    assert sudo_calls == [["sudo", "-n", "kill", "-INT", "--", "13"]]
    sent.clear()
    sudo_calls.clear()
    s._signal(table, signal.SIGKILL)
    assert sudo_calls == [["sudo", "-n", "kill", "-KILL", "--", "12", "13"]]


def test_a_reused_pid_is_never_signalled(monkeypatch):
    old = procs.Proc(20, 1, 1000, 5, "sleep", "sleep 60")
    monkeypatch.setattr(procs, "read", lambda pid: procs.Proc(20, 1, 1000, 999, "bash", "bash"))
    monkeypatch.setattr(procs.os, "kill", lambda *a: (_ for _ in ()).throw(AssertionError("signalled")))
    procs.Stopper()._signal({20: old}, signal.SIGKILL)


def test_windows_are_recognised_by_their_arguments():
    assert procs._is_window("chromium\0--ozone-platform=wayland\0--class=bombadil-browser")
    assert procs._is_window("/usr/bin/python3\0/usr/share/bombadil/bin/bombadil-app\0run\0passwords")
    assert procs._is_window("bombadil-app\0run\0passwords")
    assert procs._is_window("foot\0--app-id=bombadil-terminal")
    assert not procs._is_window("sh\0-c\0chromium --class=bombadil-browser; sleep 1")
    assert not procs._is_window("bombadil-app\0check\0passwords")


def test_scope_command(monkeypatch):
    monkeypatch.setattr(procs, "_scope_ok", True)
    assert procs.in_scope(["claude", "-p"], "bombadil-turn-1") == [
        "systemd-run", "--user", "--scope", "--quiet", "--collect", "--expand-environment=no",
        "--unit=bombadil-turn-1", "--", "claude", "-p"]
    monkeypatch.setattr(procs, "_scope_ok", False)
    assert procs.in_scope(["claude"], "x") == ["claude"]


def test_pacman_lock_is_removed_only_when_nobody_holds_it(monkeypatch, tmp_path):
    lock = tmp_path / "db.lck"
    lock.write_text("")
    monkeypatch.setattr(procs, "PACMAN_LOCK", lock)
    calls = []
    s = procs.Stopper(runner=lambda argv, **k: calls.append(argv))
    monkeypatch.setattr(procs, "all_procs", lambda: {1: procs.Proc(1, 0, 0, 1, "pacman", "pacman -S x")})
    monkeypatch.setattr(procs.time, "sleep", lambda s: None)
    s._unlock_pacman()
    assert calls == []
    monkeypatch.setattr(procs, "all_procs", lambda: {})
    s._unlock_pacman()
    assert calls == [["sudo", "-n", "rm", "-f", str(lock)]]


def _pids_running(marker):
    return [p.pid for p in procs.all_procs().values() if marker in p.cmdline and not procs._zombie(p.pid)]


@pytest.mark.parametrize("new_session", [True, False])
def test_what_a_dead_root_left_behind_is_still_stopped(new_session):
    """A job the turn put in the background outlives its root; Stop must still reach what
    that job starts after the first signal (`sleep 31.4159` here), with or without a scope."""
    root = subprocess.Popen(["sh", "-c", "sh -c 'sleep 1; sleep 31.4159; true' >/dev/null 2>&1 & sleep 30"],
                            start_new_session=new_session)
    # Reaped at once, as asyncio's child watcher does: its orphans are reparented.
    threading.Thread(target=root.wait, daemon=True).start()
    time.sleep(0.3)
    try:
        procs.Stopper(grace=1.5).stop(root.pid)
        time.sleep(0.2)
        assert _pids_running("31.4159") == []
    finally:
        for pid in _pids_running("31.4159"):
            os.kill(pid, signal.SIGKILL)


FAKE_PACMAN = textwrap.dedent("""
    import signal, sys, time
    log = sys.argv[1]
    def note(s):
        open(log, "a").write(f"{s} {time.time()}\\n")
    def on_int(*_):
        note("pacman-int")
        time.sleep(1.2)       # finishing the package it was extracting
        note("pacman-done")
        sys.exit(130)
    signal.signal(signal.SIGINT, on_int)
    signal.signal(signal.SIGTERM, lambda *_: note("pacman-term"))
    time.sleep(60)
""")
FAKE_CLI = textwrap.dedent("""
    import signal, subprocess, sys, time
    log, pacman, script = sys.argv[1:4]
    def on_int(*_):
        open(log, "a").write(f"cli-int {time.time()}\\n")
        sys.exit(130)
    signal.signal(signal.SIGINT, on_int)
    subprocess.Popen([pacman, "-c", script, log])
    time.sleep(60)
""")


def test_stop_lets_pacman_finish_its_package_before_the_rest_stops(tmp_path):
    pacman = tmp_path / "pacman"     # a python named pacman, so its comm is "pacman"
    pacman.symlink_to(sys.executable)
    log = tmp_path / "log"
    root = subprocess.Popen([sys.executable, "-c", FAKE_CLI, str(log), str(pacman), FAKE_PACMAN])
    try:
        for _ in range(50):
            if any(p.comm == "pacman" for p in procs.Stopper().members(root.pid).values()):
                break
            time.sleep(0.05)
        said = []
        out = procs.Stopper(grace=0.5).stop(root.pid, notify=said.append)
        root.wait(timeout=5)
        events = dict(line.split() for line in log.read_text().splitlines())
        assert said == ["Stopping after this package"]
        assert "pacman-term" not in events
        # The CLI was frozen while pacman finished, and only interrupted after it.
        assert float(events["cli-int"]) >= float(events["pacman-done"])
        assert out["waited"] >= 1.0
    finally:
        root.kill()


@pytest.mark.parametrize("where, agent", [
    ("user.slice/user-1000.slice/user@1000.service/app.slice/bombadil-turn-1-2-3.scope", True),
    # a coding session is an agent's hands as much as a turn is: what only the person does is refused to it
    ("user.slice/user-1000.slice/user@1000.service/bombadil-dev-acme.slice/bombadil-dev-acme-main-ab12cd.scope", True),
    # and so are what an agent left to run on its own: a job, a timer's command, the check of a promise or a watcher
    ("user.slice/user-1000.slice/user@1000.service/app.slice/bombadil-job-3f9a01.service", True),
    ("user.slice/user-1000.slice/user@1000.service/app.slice/bombadil-timer-3f9a01.service", True),
    ("user.slice/user-1000.slice/user@1000.service/app.slice/bombadil-promise-tea.service", True),
    ("user.slice/user-1000.slice/user@1000.service/app.slice/bombadil-watch-new-pdfs-first.service", True),
    ("user.slice/user-1000.slice/user@1000.service/app.slice/bombadil-remote-812-1798000000000.scope", True),
    ("user.slice/user-1000.slice/user@1000.service/app.slice/app-foot-4242.scope", False),
    ("user.slice/user-1000.slice/user@1000.service/bombadil-shell.service", False),
    ("user.slice/user-1000.slice/user@1000.service/bombadil-dev-acme.slice/bombadil-viewer.scope", False),
])
def test_a_process_in_a_turn_or_a_coding_session_is_the_agents(tmp_path, monkeypatch, where, agent):
    proc, root = tmp_path / "proc", tmp_path / "cg"
    (proc / "77").mkdir(parents=True)
    (proc / "77" / "cgroup").write_text(f"0::/{where}\n")
    monkeypatch.setattr(procs, "PROC", proc)
    monkeypatch.setattr(procs, "CGROUP_ROOT", root)
    assert (procs.cgroup_of(77) is not None) is agent
    assert procs.in_turn_scope(77) is agent
    if agent:
        assert procs.cgroup_of(77) == root / where
    with pytest.raises(OSError):   # a process whose cgroup cannot be read is not told apart, and in_turn_scope says so
        procs.in_turn_scope(78)


@pytest.mark.parametrize("cgroup, tmux, remote_one", [
    # A program that detached from a pane on the remote control's tmux server: no parent and no scope says so.
    ("app.slice/tmux-spawn-6c1e.scope", "/run/user/1000/tmux-1000/bombadil-remote,4242,0", True),
    ("app.slice/tmux-spawn-6c1e.scope", "/run/user/1000/tmux-1000/default,4242,0", False),     # a tmux of the person's
    ("app.slice/app-foot-4242.scope", "/run/user/1000/tmux-1000/bombadil-remote,4242,0", False),   # a TMUX passed on
    ("app.slice/tmux-spawn-6c1e.scope", "", False),
])
def test_a_program_left_behind_by_a_pane_of_the_remote_control_is_still_its(tmp_path, monkeypatch, cgroup, tmux,
                                                                           remote_one):
    proc = tmp_path / "proc"
    (proc / "77").mkdir(parents=True)
    (proc / "77" / "cgroup").write_text(f"0::/user.slice/user-1000.slice/user@1000.service/{cgroup}\n")
    (proc / "77" / "environ").write_bytes(b"HOME=/home/user\0" + (f"TMUX={tmux}".encode() + b"\0" if tmux else b""))
    monkeypatch.setattr(procs, "PROC", proc)
    assert REMOTE(77) is remote_one      # (its parents cannot be read here, which by itself says nothing)


def test_the_remote_controls_tmux_server_has_one_name():
    assert procs.REMOTE_TMUX == remote.SESSION


@pytest.mark.parametrize("cmdline, log_lines, at, expected", [
    # pacman has said it is running and begun a transaction since it started: it is changing the system
    ("pacman\0-Syu\0--noconfirm", ["[PACMAN] Running 'pacman -Syu'", "[ALPM] transaction started"], 1, True),
    # still only syncing and downloading: nothing is changed yet, so stopping is safe
    ("pacman\0-Syu", ["[PACMAN] Running 'pacman -Syu'", "[PACMAN] synchronizing package lists"], 1, False),
    # a download-only run never installs, whatever the log says
    ("pacman\0-Suw\0--noconfirm", ["[PACMAN] Running 'pacman -Suw'", "[ALPM] transaction started"], 1, False),
    ("pacman\0-S\0--downloadonly\0x", ["[PACMAN] Running 'pacman -S x'", "[ALPM] transaction started"], 1, False),
    # the last lines are an earlier run's: this pacman has not written yet
    ("pacman\0-S\0x", ["[PACMAN] Running 'pacman -S y'", "[ALPM] transaction started"], -3600, False),
])
def test_an_install_is_told_apart_by_pacmans_own_log(monkeypatch, tmp_path, cmdline, log_lines, at, expected):
    started = 1_800_000_000.0
    monkeypatch.setattr(procs, "started_at", lambda p: started)
    stamp = datetime.fromtimestamp(started + at, UTC).strftime("%Y-%m-%dT%H:%M:%S+0000")
    log = tmp_path / "pacman.log"
    log.write_text("".join(f"[{stamp}] {line}\n" for line in log_lines))
    pacman = procs.Proc(10, 1, 0, 1, "pacman", cmdline)
    assert procs.installing([pacman], log) is expected
    assert procs.installing([], log) is False
    assert procs.installing([pacman], tmp_path / "no-such-log") is False



INSTALLING_PACMAN = textwrap.dedent("""
    import signal, sys, time
    log, events, name = sys.argv[1:4]
    def note(s):
        open(events, "a").write(f"{name}-{s}\\n")
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: note("signalled"))
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S+0000", time.gmtime())
    open(log, "a").write(f"[{stamp}] [PACMAN] Running 'pacman -Syu'\\n[{stamp}] [ALPM] transaction started\\n")
    note("started")
    time.sleep(1.0)
    note("done")
""")


def test_a_long_transaction_is_still_an_install(monkeypatch, tmp_path):
    """Thousands of lines after "Running": the line is far behind the end of the log, and pacman is still at it."""
    started = 1_800_000_000.0
    monkeypatch.setattr(procs, "started_at", lambda p: started)
    stamp = datetime.fromtimestamp(started + 1, UTC).strftime("%Y-%m-%dT%H:%M:%S+0000")
    log = tmp_path / "pacman.log"
    log.write_text(f"[{stamp}] [PACMAN] Running 'pacman -Syu'\n"
                   + "".join(f"[{stamp}] [ALPM] upgraded package-{n} (1.0-1 -> 1.0-2)\n" for n in range(3000)))
    pacman = procs.Proc(10, 1, 0, 1, "pacman", "pacman\0-Syu")
    assert log.stat().st_size > 3 * 65536
    assert procs.installing([pacman], log) is True
    # Rotated away mid-run: transaction lines written since it started are taken for its own.
    log.write_text(f"[{stamp}] [ALPM] upgraded package-1 (1.0-1 -> 1.0-2)\n")
    assert procs.installing([pacman], log) is True
    # A download beside an install does not hide the install.
    log.write_text(f"[{stamp}] [PACMAN] Running 'pacman -Syu'\n[{stamp}] [ALPM] transaction started\n")
    download = procs.Proc(11, 1, 0, 1, "pacman", "pacman\0-Suw")
    assert procs.installing([download, pacman], log) is True


def test_a_second_pacman_that_was_refused_the_lock_does_not_hide_the_install(monkeypatch, tmp_path):
    """Two tasks at once: the second one's pacman writes its "Running" line and gives up at the lock, under the
    lines of the one that is installing."""
    started = 1_800_000_000.0
    monkeypatch.setattr(procs, "started_at", lambda p: started)

    def stamp(at):
        return datetime.fromtimestamp(started + at, UTC).strftime("%Y-%m-%dT%H:%M:%S+0000")
    earlier = f"[{stamp(-3600)}] [PACMAN] Running 'pacman -S y'\n[{stamp(-3600)}] [ALPM] transaction started\n"
    ours = f"[{stamp(1)}] [PACMAN] Running 'pacman -S linux'\n"
    refused = f"[{stamp(60)}] [PACMAN] Running 'pacman -S cups'\n"
    log = tmp_path / "pacman.log"
    pacman = procs.Proc(10, 1, 0, 1, "pacman", "pacman\0-S\0linux")
    log.write_text(earlier + ours + f"[{stamp(2)}] [ALPM] transaction started\n" + refused)
    assert procs.installing([pacman], log) is True
    # ... and neither line makes an install of a run that has not begun one, whatever an earlier run did
    log.write_text(earlier + ours + refused)
    assert procs.installing([pacman], log) is False


def _events(path, want, seconds=5.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if path.exists() and want in path.read_text().split():
            return True
        time.sleep(0.05)
    return False


@pytest.mark.parametrize("shell", ["sh", "bash"])
def test_stop_holds_the_shell_so_the_next_command_never_starts(monkeypatch, tmp_path, shell):
    """"pacman -Syu && reboot": the install finishes, and what the line would run next does not. (bash goes on after a
    SIGINT when the command it waited for ended well, so the shell is killed.)"""
    pacman = tmp_path / "pacman"
    pacman.symlink_to(sys.executable)
    script, log, events = tmp_path / "pacman.py", tmp_path / "pacman.log", tmp_path / "events"
    script.write_text(INSTALLING_PACMAN)
    monkeypatch.setattr(procs, "PACMAN_LOG", log)
    one = f"{pacman} {script} {log} {events}"
    root = subprocess.Popen([shell, "-c", f"{one} first && touch {tmp_path}/after && {one} second"],
                            start_new_session=True)
    threading.Thread(target=root.wait, daemon=True).start()
    try:
        assert _events(events, "first-started")
        said = []
        procs.Stopper(grace=0.5).stop(root.pid, notify=said.append)
        time.sleep(0.5)
        assert said == ["Finishing the install first"]
        assert events.read_text().split() == ["first-started", "first-done"]
        assert not (tmp_path / "after").exists()
    finally:
        for pid in _pids_running(str(script)):
            os.kill(pid, signal.SIGKILL)


def test_stop_waits_for_the_next_install_too_and_never_signals_it(monkeypatch, tmp_path):
    """A program that is not a shell starts a second install as the first ends: that one is waited for as well."""
    pacman = tmp_path / "pacman"
    pacman.symlink_to(sys.executable)
    script, log, events = tmp_path / "pacman.py", tmp_path / "pacman.log", tmp_path / "events"
    script.write_text(INSTALLING_PACMAN)
    monkeypatch.setattr(procs, "PACMAN_LOG", log)
    runs = f"[{str(pacman)!r}, {str(script)!r}, {str(log)!r}, {str(events)!r}]"
    cli = f"import subprocess\nfor n in ('first', 'second'):\n    subprocess.run({runs} + [n])\n"
    root = subprocess.Popen([sys.executable, "-c", cli], start_new_session=True)
    threading.Thread(target=root.wait, daemon=True).start()
    try:
        assert _events(events, "first-started")
        procs.Stopper(grace=0.5).stop(root.pid)
        assert _events(events, "second-done") or "second-started" not in events.read_text()
        assert "signalled" not in events.read_text()
    finally:
        for pid in _pids_running(str(script)):
            os.kill(pid, signal.SIGKILL)


@pytest.mark.parametrize("cmdline, is_it", [
    ("bash /usr/bin/bombadil-install", True),
    ("bash -e /usr/bin/bombadil-install /dev/sda --yes", True),
    ("/usr/bin/bombadil-install --plan /tmp/p.json", True),
    ("sudo bombadil-install", True),
    ("less /usr/bin/bombadil-install", False),
    ("grep -n bombadil-install /var/log/x", False),
    ("foot --app-id=bombadil-details sudo bombadil-install", False),   # the terminal is not the script
    ("bash -c echo", False),
])
def test_the_installer_is_told_apart_from_what_only_names_it(cmdline, is_it):
    p = procs.Proc(10, 1, 0, 1, "bash", cmdline.replace(" ", "\0"))
    assert bool(procs.system_installers({10: p})) is is_it


def test_the_installer_is_writing_while_it_holds_shutdown_off():
    def table(cmdline):
        return {10: procs.Proc(10, 1, 0, 1, "x", "\0".join(cmdline))}
    held = ["systemd-inhibit", "--what=sleep:shutdown", "--who=Bombadil", f"--why={procs.INSTALL_REASON}", "cat"]
    assert procs.installer_is_writing(table(held)) is True
    assert procs.installer_is_writing(table(["systemd-inhibit", "--why=Installing an update", "cat"])) is False
    assert procs.installer_is_writing(table(["echo", f"--why={procs.INSTALL_REASON}"])) is False


# A stand-in for bombadil-install: it holds "shutdown" while it writes, the way the script holds systemd-inhibit,
# and notes what happened to it.
FAKE_SYSTEM_INSTALLER = textwrap.dedent("""\
    events=$1
    sh "$(dirname "$0")/systemd-inhibit" "--why=Bombadil is being installed" & hold=$!
    trap 'echo signalled >>"$events"; exit 130' INT TERM
    echo started >>"$events"
    sleep 1
    echo done >>"$events"
    kill $hold
""")
FAKE_HOLD = "while :; do sleep 0.1; done\n"


def _system_installer(tmp_path, *, holds=True):
    script = tmp_path / "bombadil-install"
    script.write_text(FAKE_SYSTEM_INSTALLER if holds else FAKE_SYSTEM_INSTALLER.replace(
        'sh "$(dirname "$0")/systemd-inhibit"', "sh -c 'sleep 30' x"))
    (tmp_path / "systemd-inhibit").write_text(FAKE_HOLD)
    return script, tmp_path / "events"


@pytest.mark.parametrize("shell", ["sh", "bash"])
def test_stop_waits_for_a_system_install_and_what_would_run_after_it_never_starts(tmp_path, shell):
    """"sudo bombadil-install /dev/sda && reboot" from a turn: the install finishes, and the reboot does not."""
    script, events = _system_installer(tmp_path)
    root = subprocess.Popen([shell, "-c", f"sh {script} {events} && touch {tmp_path}/after"], start_new_session=True)
    threading.Thread(target=root.wait, daemon=True).start()
    try:
        assert _events(events, "started")
        said = []
        out = procs.Stopper(grace=0.5).stop(root.pid, notify=said.append)
        time.sleep(0.5)
        assert said == ["Finishing the install first"]
        assert events.read_text().split() == ["started", "done"]     # never signalled, and it got to its end
        assert not (tmp_path / "after").exists()
        assert out["waited"] >= 0.5
    finally:
        for pid in _pids_running(str(tmp_path)):
            os.kill(pid, signal.SIGKILL)


def test_an_installer_that_has_not_written_yet_is_stopped_like_anything_else(tmp_path):
    script, events = _system_installer(tmp_path, holds=False)
    root = subprocess.Popen(["sh", "-c", f"sh {script} {events}"], start_new_session=True)
    threading.Thread(target=root.wait, daemon=True).start()
    try:
        assert _events(events, "started")
        said = []
        procs.Stopper(grace=0.5).stop(root.pid, notify=said.append)
        time.sleep(1.2)
        assert said == []
        assert events.read_text().split() == ["started", "signalled"]
    finally:
        for pid in _pids_running(str(tmp_path)):
            os.kill(pid, signal.SIGKILL)


def test_an_installer_in_its_own_session_is_told_apart_from_one_run_elsewhere():
    table = {
        700: procs.Proc(700, 1, 0, 1, "tmux: server", "tmux\0-u\0-L\0installer\0new-session"),
        701: procs.Proc(701, 700, 0, 2, "bash", "bash\0/usr/bin/bombadil-install"),
        800: procs.Proc(800, 1, 0, 3, "bash", "bash\0/usr/bin/bombadil-install"),
        900: procs.Proc(900, 1, 0, 4, "tmux: server", "tmux\0-L\0remote\0new-session"),
        901: procs.Proc(901, 900, 0, 5, "bash", "bash\0/usr/bin/bombadil-install"),
    }
    assert procs.in_install_session({701}, table) and procs.in_install_session({800, 701}, table)
    assert not procs.in_install_session({800}, table) and not procs.in_install_session({901}, table)
    assert not procs.in_install_session(set(), table) and not procs.in_install_session({999}, table)


@pytest.mark.parametrize("comm, argv, runs", [
    ("pacman", ["pacman", "-S", "x"], True),
    ("sudo", ["sudo", "-E", "pacman", "-Syu"], True),
    ("bash", ["bash", "/usr/bin/pacstrap", "/mnt", "base"], True),
    ("bash", ["/bin/bash", "/usr/bin/bombadil-install"], True),
    ("sudo", ["sudo", "bombadil-install"], True),
    # Programs that only name one: ending a session with a manual page or an editor open ends no install.
    ("man", ["man", "pacman"], False),
    ("nano", ["nano", "packaging/bombadil/root/usr/bin/bombadil-install"], False),
    ("less", ["less", "/usr/bin/bombadil-install"], False),
    ("git", ["git", "log", "bombadil-install"], False),
    ("bash", ["bash"], False),
])
def test_only_an_install_itself_keeps_a_unit_from_being_stopped(comm, argv, runs):
    assert procs.runs_install(procs.Proc(10, 1, 1000, 5, comm, "\0".join(argv))) is runs


def test_what_a_remote_control_runs_is_the_agents_whatever_scope_it_is_in(monkeypatch):
    table = {pid: procs.Proc(pid, ppid, 1000, 0, "x", "\0".join(argv)) for pid, ppid, argv in (
        (1, 0, ["/sbin/init"]),
        (90, 1, ["claude", "remote-control", "--name", "Bombadil on box"]),
        (91, 90, ["claude", "--sdk-url", "x"]),
        (92, 91, ["bash", "-c", "bombadil ask hi"]),
        (60, 1, ["node", "/usr/bin/claude", "remote-control"]),
        (61, 60, ["sh"]),
        (80, 1, ["foot"]),
        (81, 80, ["bash"]),
        (82, 81, ["grep", "remote-control", "claude.log"]),   # names it, is not it
        (83, 80, ["claude", "--model", "opus"]))}             # an agent in a terminal, not served to another device
    monkeypatch.setattr(procs, "read", lambda pid, root=None: table.get(pid))
    assert all(REMOTE(pid) for pid in (90, 91, 92, 60, 61))
    assert not any(REMOTE(pid) for pid in (1, 80, 81, 82, 83, 4242))


def test_what_the_remote_controls_tmux_server_starts_is_the_agents(monkeypatch):
    """tmux puts each pane in a scope of its own; the server stays in the one that start() made."""
    table = {pid: procs.Proc(pid, ppid, 1000, 0, "x", "\0".join(argv)) for pid, ppid, argv in (
        (1, 0, ["/sbin/init"]),
        (30, 1, ["tmux", "-L", "bombadil-remote", "new-session"]),
        (31, 30, ["bash"]),                  # a window the agent opened on that server
        (32, 31, ["bombadil", "undo"]),
        (40, 1, ["tmux"]),                   # the person's own tmux
        (41, 40, ["bash"]))}
    scopes = {30: Path("/sys/fs/cgroup/app.slice/bombadil-remote-7-8.scope")}
    monkeypatch.setattr(procs, "read", lambda pid, root=None: table.get(pid))
    monkeypatch.setattr(procs, "cgroup_of", lambda pid: scopes.get(pid))
    assert all(REMOTE(pid) for pid in (30, 31, 32))
    assert not any(REMOTE(pid) for pid in (1, 40, 41))
