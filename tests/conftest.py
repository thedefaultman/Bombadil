import functools
import os
from pathlib import Path

import pytest

# The shell's QML imports the app kit as the module "Bombadil", as apps do; bin/bombadil-shell puts
# share/qml on the import path for Quickshell, and this does it for the offscreen engines.
_QML = str(Path(__file__).resolve().parents[1] / "share" / "qml")
os.environ["QML2_IMPORT_PATH"] = _QML + os.pathsep + os.environ.get("QML2_IMPORT_PATH", "")


@pytest.fixture(autouse=True)
def no_vitals(monkeypatch):
    """agentd samples the real machine for the Machine card; a test that wants it passes `vitals=`."""
    monkeypatch.setenv("BOMBADIL_VITALS", "0")


@pytest.fixture(autouse=True)
def no_tips(monkeypatch):
    """agentd sends every client the Tips card on connect; a test that wants Tips passes `tips=`."""
    monkeypatch.setenv("BOMBADIL_TIPS", "0")


@pytest.fixture(autouse=True)
def no_timers_of_this_machine(monkeypatch):
    """The Autopilot list reads the machine's own timers, and "hold everything" stops them. A test that wants some passes
    an `Upkeep` with a stand-in for systemctl."""
    from bombadil import upkeep

    def none(argv, **kw):
        raise OSError("a test does not ask this machine")
    monkeypatch.setattr(upkeep.Upkeep, "__init__", functools.partialmethod(upkeep.Upkeep.__init__, runner=none,
                                                                           which=lambda name: None))


@pytest.fixture(autouse=True)
def not_this_desktops_bombadil(monkeypatch):
    """A terminal or a turn that Bombadil started carries the running desktop's own settings. A test that starts agentd
    with BOMBADIL_SOCKET still set aims at the running agent's socket: it is refused while that agent holds the lock,
    and where nothing holds it, it deletes what is at the path."""
    for name in ("BOMBADIL_SOCKET", "BOMBADIL_BRAIN_SOCKET", "BOMBADIL_MAIL_SOCKET", "BOMBADIL_BROWSERD_SOCKET",
                 "BOMBADIL_CONNECT_SOCKET", "BOMBADIL_TURN", "BOMBADIL_TURN_SNAPSHOT", "BOMBADIL_OS"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def not_this_machines_changes(tmp_path, monkeypatch):
    """What undo would take back with it is read from the system's own files (changes.py): a test has its own, not this
    machine's."""
    from bombadil import changes
    monkeypatch.setattr(changes, "ETC", tmp_path / "etc")
    monkeypatch.setattr(changes, "ROOT", tmp_path / "root")
    monkeypatch.setenv("BOMBADIL_PACMAN_LOG", str(tmp_path / "pacman.log"))
    monkeypatch.setenv("BOMBADIL_TRANSACTIONS", str(tmp_path / "transactions.log"))


@pytest.fixture(autouse=True)
def not_the_scope_of_whoever_runs_the_tests(monkeypatch):
    """A run that a turn of the agent's started by hand shares the turn's scope (`bombadil fix check` keeps its own apart).
    The tests must not read that scope as theirs: a test of Stop would end the turn, and a test of the person's press
    would take itself for the agent."""
    from bombadil import procs
    if (mine := procs.cgroup_of(os.getpid())) is not None:
        read = procs.cgroup_of
        monkeypatch.setattr(procs, "cgroup_of", lambda pid: None if (found := read(pid)) == mine else found)


@pytest.fixture(autouse=True)
def not_under_remote_control(monkeypatch):
    """The suite may be run from a remote control session (a phone, claude.ai/code), whose processes agentd takes for
    the agent's. Which client is the person is decided by the cgroup a test fakes, not by where the suite runs."""
    from bombadil import procs
    monkeypatch.setattr(procs, "under_remote_control", lambda pid: False)


@pytest.fixture
def home(tmp_path, monkeypatch):
    """Point every Bombadil path at a temp dir so tests never touch the real system."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("BOMBADIL_RUNTIME", str(tmp_path / "run"))
    monkeypatch.setenv("BOMBADIL_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("BOMBADIL_CONFIG", str(tmp_path / "config"))
    monkeypatch.setenv("BOMBADIL_APPS", str(tmp_path / "Apps"))
    # On an installed Bombadil, a test must not read the real disk's recovery key or the last way back.
    monkeypatch.setenv("BOMBADIL_RECOVERY_CARD", "0")
    monkeypatch.setenv("BOMBADIL_RECOVERY_ROOT", str(tmp_path / "recovery-root"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    # A machine that sets these has them point at the real home: the units a test makes would land among the person's own.
    monkeypatch.delenv("BOMBADIL_NOTES", raising=False)
    for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("HYPRLAND_INSTANCE_SIGNATURE", raising=False)
    # Where each AI keeps its own files: under the temp HOME, as a fresh machine would.
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    monkeypatch.delenv("CODEX_HOME", raising=False)
    return tmp_path
