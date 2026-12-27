import json
import os
import subprocess
import time
import tomllib
from pathlib import Path

import fake_sys
import pytest
from mail_stub import mail_service  # noqa: F401 - the `mail` fixture

from bombadil import apps, desk, hardware, launcher, paths, snapshots
from bombadil.brain import client as brain_client
from bombadil.loop import words

def _drop_app_called_mail():
    """An app of the person's own called mail, put in ~/Apps by hand: apps.create refuses the name."""
    d = apps.own_dir("mail")
    d.mkdir(parents=True)
    (d / "main.qml").write_text("import QtQuick\nItem {}\n")
    (d / "app.toml").write_text('title = "Mail"\n')



def _apps(home):
    apps.create("Passwords", "import QtQuick\nItem {}\n")
    apps.create("Memory Viewer", "import QtQuick\nItem {}\n")
    return apps.list_apps()


@pytest.mark.parametrize("text, kind, target, verb", [
    ("browser", "panel", "browser", "open"),
    ("Chrome", "panel", "browser", "open"),
    ("open the browser", "panel", "browser", "open"),
    ("internet", "panel", "browser", "open"),
    ("terminal", "panel", "terminal", "open"),
    ("files", "panel", "files", "open"),
    ("hide browser", "panel", "browser", "hide"),
    ("close the terminal", "panel", "terminal", "close"),
    ("passwords", "app", "passwords", "open"),
    ("Passwords.", "app", "passwords", "open"),
    ("open memory viewer", "app", "memory-viewer", "open"),
    ("memory-viewer", "app", "memory-viewer", "open"),
    ("quit passwords", "app", "passwords", "close"),
    ("undo", "undo", "", "open"),
    ("Undo that", "undo", "", "open"),
    ("stop", "stop", "", "open"),
    ("history", "history", "", "open"),
    ("wifi", "wifi", "", "open"),
    ("open wi-fi", "wifi", "", "open"),
    ("battery", "battery", "", "open"),
    ("remote", "remote", "", "open"),
    ("install", "install", "", "open"),
    ("Install on this computer", "install", "", "open"),
    ("Start remote control", "remote", "", "open"),
    ("shut down", "shutdown", "", "open"),
    ("lock", "lock", "", "open"),
    ("Sleep.", "sleep", "", "open"),
    ("go to sleep", "sleep", "", "open"),
    ("suspend", "sleep", "", "open"),
    ("Bluetooth", "bluetooth", "", "open"),
    ("open bluetooth", "bluetooth", "", "open"),
    ("turn Wi-Fi on", "wifi_on", "", "open"),
    ("Turn on wifi.", "wifi_on", "", "open"),
    ("turn Bluetooth on", "bluetooth_on", "", "open"),
    ("set a password", "password", "", "open"),
    ("Change my password.", "password", "", "open"),
    ("brighter", "brightness_up", "", "open"),
    ("brightness down", "brightness_down", "", "open"),
    ("dimmer", "brightness_down", "", "open"),
    ("power saver", "power_saver", "", "open"),
    ("save battery", "power_saver", "", "open"),
    ("balanced", "power_balanced", "", "open"),
    ("full power", "power_full", "", "open"),
    ("performance", "power_full", "", "open"),
    ("volume up", "volume_up", "", "open"),
    ("Louder!", "volume_up", "", "open"),
    ("turn the volume down", "volume_down", "", "open"),
    ("quieter", "volume_down", "", "open"),
    ("mute", "mute", "", "open"),
    ("unmute", "unmute", "", "open"),
    ("use opus", "model", "opus", "open"),
    ("recovery key", "showkey", "", "open"),
    ("Show my recovery key.", "showkey", "", "open"),
    ("new recovery key", "newkey", "", "open"),
    ("make a new recovery key", "newkey", "", "open"),
    ("Use Sonnet.", "model", "sonnet", "open"),
    ("switch to opus", "model", "opus", "open"),
    ("desk", "desk", "", "open"),
    ("Desk.", "desk", "", "open"),
    ("show machine", "widget", "machine", "open"),
    ("Show the Machine", "widget", "machine", "open"),
    ("open alive", "widget", "alive", "open"),
    ("bring up watching", "widget", "watching", "open"),
    ("show now", "widget", "now", "open"),
    ("show the route", "widget", "now", "open"),
    ("show needs you", "widget", "needs", "open"),
    ("show while you were away", "widget", "away", "open"),
    ("hide machine", "widget", "machine", "hide"),
    ("hide now.", "widget", "now", "hide"),
    ("hide needs you", "widget", "needs", "hide"),
    ("put away alive", "widget", "alive", "hide"),
    ("put watching away", "widget", "watching", "hide"),
    ("put the machine away", "widget", "machine", "hide"),
    ("close watching", "widget", "watching", "close"),
])
def test_exact_words_open_locally(home, text, kind, target, verb):
    a = launcher.match(text, _apps(home))
    assert a is not None and (a.kind, a.target, a.verb) == (kind, target, verb)


@pytest.mark.parametrize("text", [
    "open the browser and search for flights", "make me a password manager", "undo the docker install",
    "pass", "!ls", "", "what is using my memory", "start docker", "the wifi is slow",
    # A sentence in another script keeps its one launcher word only in ASCII; it is still a sentence.
    "Как сделать restart?", "shutdownしないで", "不要 undo", "为什么 browser 很慢", "почему wifi не работает?",
    "¿restart?", "电脑 restart 以后很慢", "turn off", "restart?", "open the browser, please",
    "use opus to write me a poem", "what is opus", "opus", "sonnet", "use the sonnet app",
    "the volume is too low", "volume up a bit more please", "mute the video", "play something louder",
    "show performance", "open performance", "show power saver",
    "sleep?", "performance?", "balanced?", "lock?", "brighter?", "set a password?", "turn wifi on?", "new recovery key?", "make the pill brighter", "make it darker", "how do I set a password",
    "set a password on the zip file", "password", "bluetooth headphones do not connect", "full power to the engines",
    "save battery when I am away", "install the NVIDIA driver", "install the Wi-Fi driver",
    "turn wifi off", "turn on the lights", "turn wifi on at eight",
    # "!" always means a shell command, even before a launcher word.
    "!shutdown", "!restart", "!undo", "!files", " !history",
    # The desk word is exact; a sentence with it in is for the agent.
    "what is on my desk?", "show me the desk", "hide the desk", "clean my desk", "desk please",
    # A question asks; it does not tell, so it is the agent's to answer, for the desk as for restart.
    "desk?", "show machine?", "hide now?", "open alive ?",
    # A widget's name needs one of the verbs that put a thing on the screen: bare it is a word,
    # and with other verbs it is a sentence.
    "now", "away", "machine", "alive", "watching", "needs you", "the machine", "route",
    "start now", "run now", "exit now", "quit machine", "kill machine", "launch alive", "go to away",
    "show me machine", "hide machine now", "put watching on the right", "put watching away please",
    "put away", "make a widget", "show my batch on the desk", "hide the machine widget",
])
def test_everything_else_goes_to_the_agent(home, text):
    assert launcher.match(text, _apps(home)) is None


def test_an_app_you_made_wins_over_a_utility_word(home):
    apps.create("Sound", "import QtQuick\nItem {}\n")
    assert launcher.match("sound").kind == "app"
    assert launcher.match("undo").kind == "undo"   # core commands always mean the same thing


def test_entries_for_completion(home):
    e = launcher.entries(_apps(home))
    assert e[0]["kind"] == "app"
    names = [x["name"] for x in e]
    assert "browser" in names and "undo" in names
    assert "shutdown" not in names and "restart" not in names   # never one Tab away


def test_the_desk_and_its_widgets_are_in_the_names_the_pill_completes(home):
    e = launcher.entries([])
    kinds = [x["kind"] for x in e]
    rank = {"app": 0, "panel": 1, "widget": 2, "command": 3}
    assert kinds == sorted(kinds, key=rank.get)   # apps, then panels, widgets and commands
    widgets = {x["name"]: x for x in e if x["kind"] == "widget"}
    assert list(widgets) == ["now", "watching", "alive", "needs", "away", "machine", "tips"]
    assert widgets["needs"] == {"name": "needs", "title": "Needs you", "kind": "widget",
                                "words": ["needs", "needs you"], "keep": True}
    assert "while you were away" in widgets["away"]["words"] and "route" in widgets["now"]["words"]
    assert {"name": "desk", "title": "Desk", "kind": "command", "words": ["desk"]} in e


def test_an_app_you_named_like_a_widget_still_opens_and_the_desk_word_is_never_shadowed(home):
    apps.create("Now", "import QtQuick\nItem {}\n")
    apps.create("Desk", "import QtQuick\nItem {}\n")
    for text, verb in (("now", "open"), ("show now", "open"), ("hide now", "hide"), ("close now", "close")):
        a = launcher.match(text)
        assert (a.kind, a.target, a.verb) == ("app", "now", verb)
    assert launcher.match("put now away") is None            # no such form for apps: the agent's
    assert launcher.match("show machine").kind == "widget"   # the app does not take the others
    assert launcher.match("desk").kind == "desk"
    assert launcher.match("open desk").kind == "app"         # a verb and a name is the app's to answer


class Snaps(snapshots.Snapshots):
    def __init__(self, n):
        self.n = n
        self.rolled = []

    @property
    def available(self):
        return True

    def list(self, limit=20):
        for i in range(1, self.n + 1):
            snapshots.note_end(i, time.time())        # as agentd does when a turn is over
        return [snapshots.Snapshot(i, f"turn:{i}: prompt {i}") for i in range(1, self.n + 1)]

    def rollback(self, number):
        self.rolled.append(number)
        return True


def test_undo_goes_back_one_turn_at_a_time_until_a_new_turn(home, monkeypatch):
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-1")
    s = Snaps(3)
    lx = launcher.Launcher(snaps=s)
    ok, text = lx.run(launcher.Action("undo"))
    assert ok and s.rolled == [3]
    assert "“prompt 3”" in text and "restart" in text and "home folder" in text
    lx.run(launcher.Action("undo"))
    assert s.rolled == [3, 2]
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-2")   # the restart applied it
    lx.clear_undo()                   # agentd does this when a new turn starts
    s.n = 4
    lx.run(launcher.Action("undo"))
    assert s.rolled == [3, 2, 4]


def test_a_turn_before_the_restart_does_not_bring_back_what_was_undone(home, monkeypatch):
    """Until the restart applies an undo, the running root still has the undone change; the
    next turn's restore point has it too, and rolling back to that would restore it."""
    monkeypatch.setattr(launcher, "_boot_id", lambda: "boot-1")
    s = Snaps(2)
    lx = launcher.Launcher(snaps=s)
    lx.run(launcher.Action("undo"))            # undo turn 2, "prompt 2"
    lx.clear_undo()                            # turn 3 starts in the same boot
    s.n = 3
    ok, text = lx.run(launcher.Action("undo"))
    assert ok and s.rolled == [2]              # nothing new: the restart already covers turn 3
    assert "Already undone" in text and "“prompt 2”" in text
    lx.run(launcher.Action("undo"))            # asked again: one turn further back
    assert s.rolled == [2, 1]


def test_undo_without_restore_points_says_so(home):
    lx = launcher.Launcher(snaps=snapshots.Snapshots(configs_dir=home / "nope"))
    ok, text = lx.run(launcher.Action("undo"))
    assert not ok and "restore points" in text
    ok, text = launcher.Launcher(snaps=Snaps(0)).run(launcher.Action("undo"))
    assert not ok and text == "Nothing to undo yet."


class FakeHypr:
    def __init__(self):
        self.calls = []
        self.placed = []
        self.available = True

    def place_app(self, name):
        self.placed.append(name)
        return ""

    def panel(self, name, show=True):
        self.calls.append(("panel", name, show))
        return f"panel {name} shown"

    def dispatch(self, lua):
        self.calls.append(("dispatch", lua))
        return "ok"

    def request(self, cmd):
        return json.dumps([{"name": "DP-1", "focused": True, "specialWorkspace": {"name": "special:browser"}},
                           {"name": "DP-2", "focused": False, "specialWorkspace": {"name": ""}}])

    def clients(self):
        return []


def test_panels_open_and_hide_through_hyprland(home):
    h = FakeHypr()
    lx = launcher.Launcher(hyprland=h, snaps=Snaps(0))
    assert lx.run(launcher.match("chrome", [])) == (True, "Opened the browser.")
    assert lx.run(launcher.match("hide files", [])) == (True, "Put Files away.")
    assert lx.run(launcher.Action("hide")) == (True, "Put everything away.")
    assert h.calls == [("panel", "browser", True), ("panel", "files", False),
                       ("dispatch", 'hl.dsp.workspace.toggle_special("browser")')]


def test_an_open_app_comes_forward_instead_of_starting_twice(home, monkeypatch):
    _apps(home)
    h = FakeHypr()
    started = []
    monkeypatch.setattr(launcher, "_placement", lambda: None)
    monkeypatch.setattr(launcher.apps, "run", lambda name: started.append(name))
    lx = launcher.Launcher(hyprland=h, snaps=Snaps(0))
    monkeypatch.setattr(launcher, "_app_running", lambda name: False)
    assert lx.run(launcher.match("passwords")) == (True, "Opened Passwords.")
    monkeypatch.setattr(launcher, "_app_running", lambda name: True)
    lx.run(launcher.match("passwords"))
    assert started == ["passwords"]
    assert h.calls == [("dispatch", 'hl.dsp.focus({ window = "class:^(bombadil-app-passwords)$" })')]
    assert h.placed == ["passwords"]   # only the open that starts it picks a spot; the re-open just focuses


def test_failures_are_one_plain_line(home):
    class Broken(FakeHypr):
        def panel(self, name, show=True):
            raise RuntimeError("chromium is not installed")
    ok, text = launcher.Launcher(hyprland=Broken(), snaps=Snaps(0)).run(launcher.match("browser", []))
    assert not ok and text == "Could not open the browser: chromium is not installed"
    assert "\n" not in text


def test_a_failed_command_says_why_in_its_own_words(home):
    import subprocess

    def fail(argv, **k):
        raise subprocess.CalledProcessError(1, argv, output=b"", stderr=b"warning: x\nsudo: a password is required\n")
    ok, text = launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0), runner=fail).run(launcher.Action("restart"))
    assert (ok, text) == (False, "Could not restart: sudo: a password is required")


def test_a_folder_that_is_not_an_app_is_skipped(home):
    _apps(home)
    (home / "Apps" / "passwords.bak").mkdir()
    (home / "Apps" / "passwords.bak" / "main.qml").write_text("Item {}")
    (home / "Apps" / "notes").mkdir()
    (home / "Apps" / "notes" / "main.qml").write_text("Item {}")
    (home / "Apps" / "notes" / "app.toml").write_text('title = "\\ud83c"\n')   # not valid TOML
    names = [a.name for a in launcher.known_apps()]
    assert names == ["memory-viewer", "notes", "passwords"]
    assert launcher.match("stop").kind == "stop"
    assert launcher.match("notes").target == "notes"
    assert [e["name"] for e in launcher.entries()][:3] == names


def test_an_app_title_in_any_script_still_opens(home):
    apps.create("Café", "import QtQuick\nItem {}\n")
    a = launcher.match("café")
    assert a is not None and a.kind == "app" and a.target == "caf"
    assert launcher.match("open Café").verb == "open"


class Foot:
    """A drawer's foot process: `pid`, and poll() says whether it has exited."""
    def __init__(self, pid, exited=None):
        self.pid, self.exited = pid, exited

    def poll(self):
        return self.exited


class Ran:
    def __init__(self, returncode):
        self.returncode = returncode


def _drawer(monkeypatch, h, foot=None, open_=False):
    """A Launcher whose drawer is foot (pid 4242), and whether pgrep finds one open."""
    spawned, ran = [], []
    monkeypatch.setattr(launcher.shutil, "which", lambda b: f"/usr/bin/{b}")

    def runner(argv, **k):
        ran.append(argv)
        return Ran(0 if open_ or argv[0] == "pkill" else 1)

    def spawn(argv, **k):
        spawned.append(argv)
        return foot or Foot(4242)

    return launcher.Launcher(hyprland=h, snaps=Snaps(0), runner=runner, spawn=spawn), spawned, ran


class MappingHypr(FakeHypr):
    """Hyprland whose clients list shows the drawer's window only after a few asks, as a
    window maps a moment after its process starts."""
    def __init__(self, after=3):
        super().__init__()
        self.asks, self.after = 0, after

    def clients(self):
        self.asks += 1
        return [{"class": "bombadil-details", "pid": 4242}] if self.asks > self.after else []


def test_details_drawer_runs_in_foot_and_slides_in_with_the_keyboard(home, monkeypatch):
    h = MappingHypr()
    lx, spawned, ran = _drawer(monkeypatch, h)
    assert lx.details(["bombadil", "watch"]) == "shown"
    # (a viewer closes at any key: a right-click there does not paste, or it would close it)
    assert spawned == [["/usr/bin/foot", "--app-id=bombadil-details", "--title=Details",
                        "-o", "mouse-bindings.clipboard-paste=none", "bombadil", "watch"]]
    assert ran == [["pkill", "-f", "--", "--app-id=bombadil-details"]]
    # Its rule is silent and showing the workspace before the window maps leaves the keyboard
    # on the bar: wait for the window, then focus it, which shows the drawer with the keyboard.
    assert h.asks == 4
    assert h.calls == [("dispatch", 'hl.dsp.focus({ window = "pid:4242" })')]
    assert lx.details(["nmtui", "connect"]) == "shown"     # (a program that is typed into keeps the paste)
    assert "mouse-bindings.clipboard-paste=none" not in spawned[-1]
    log = home / "job.log"                                  # (a job's output, which closes at any key too)
    log.write_text("done\n")
    assert lx.details(["bash", "-c", "tail -- \"$1\"; read -rsn1", "bash", str(log), "Backup"]) == "shown"
    assert "mouse-bindings.clipboard-paste=none" in spawned[-1]


def test_details_again_closes_the_drawer_it_shows(home, monkeypatch):
    h = MappingHypr(after=0)
    lx, spawned, ran = _drawer(monkeypatch, h, open_=True)
    lx.details(["bombadil", "watch", "--file", "/t/1.jsonl", "--follow"], toggle=True)
    ran.clear()
    # The turn ended meanwhile, so the second click has no --follow: still the same drawer.
    assert lx.details(["bombadil", "watch", "--file", "/t/1.jsonl"], toggle=True) == "hidden"
    assert ran == [["pgrep", "-f", "--", "--app-id=bombadil-details"], ["pkill", "-f", "--", "--app-id=bombadil-details"]]
    assert len(spawned) == 1
    # Another turn's details, or the history, replace what the drawer shows instead.
    assert lx.details(["bombadil", "watch", "--file", "/t/2.jsonl"], toggle=True) == "shown"
    assert lx.details(["bombadil", "history"], toggle=True) == "shown"
    assert len(spawned) == 3


def test_details_again_opens_it_when_a_key_closed_it_meanwhile(home, monkeypatch):
    lx, spawned, _ = _drawer(monkeypatch, MappingHypr(after=0), open_=False)
    lx.details(["bombadil", "watch"], toggle=True)
    assert lx.details(["bombadil", "watch"], toggle=True) == "shown"   # pgrep finds none open
    assert len(spawned) == 2


def test_close_details_puts_the_drawer_away(home, monkeypatch):
    lx, _, ran = _drawer(monkeypatch, MappingHypr(after=0))
    lx.details(["bombadil", "watch"])
    ran.clear()
    assert lx.close_details() is True
    assert ran == [["pkill", "-f", "--", "--app-id=bombadil-details"]]
    assert lx.details(["bombadil", "watch"], toggle=True) == "shown"   # nothing to toggle off now


FOOT = ["foot", "--app-id=bombadil-details", "--title=Details"]


def _drawers_running(tmp_path, monkeypatch, *processes):
    """A made-up /proc: (pid, parent, argv) for each process."""
    proc = tmp_path / "proc"
    for pid, ppid, argv in processes:
        d = proc / str(pid)
        d.mkdir(parents=True)
        fields = ["S", str(ppid), str(pid), "0", "0", "-1"] + ["0"] * 13 + ["100"]
        (d / "stat").write_text(f"{pid} ({argv[0]}) " + " ".join(fields))
        (d / "cmdline").write_bytes(b"\0".join(a.encode() for a in argv) + b"\0")
        (d / "status").write_text("Uid:\t1000\t1000\t1000\t1000\n")
    proc.mkdir(exist_ok=True)
    monkeypatch.setattr(launcher.procs, "PROC", proc)


INSTALLER = [(4000, 1, [*FOOT, "sudo", "bombadil-install"]), (4001, 4000, ["sudo", "bombadil-install"]),
             (4002, 4001, ["bash", "/usr/bin/bombadil-install"])]


class DetailsUp(FakeHypr):
    """The details drawer is on the screen."""
    def request(self, cmd):
        assert cmd == "j/monitors"
        return json.dumps([{"name": "DP-1", "focused": True, "specialWorkspace": {"name": "special:details"}}])


def test_putting_the_drawer_away_never_closes_the_installer(home, monkeypatch, tmp_path):
    h = DetailsUp()
    lx, _, ran = _drawer(monkeypatch, h)
    _drawers_running(tmp_path, monkeypatch, *INSTALLER, (5000, 1, [*FOOT, "bombadil", "history"]))
    assert lx.close_details() is True
    assert ran == [["kill", "5000"]] and lx.kept_install   # the other viewer goes, the installer's terminal stays
    assert h.calls == [("dispatch", 'hl.dsp.workspace.toggle_special("details")')]
    # Already put away: nothing is toggled back, and the line does not say it again.
    h2 = FakeHypr()
    lx, _, ran = _drawer(monkeypatch, h2)
    assert lx.close_details() is True and ran == [["kill", "5000"]] and not lx.kept_install and h2.calls == []


def test_the_installer_started_in_the_drawer_is_kept_before_the_script_has_begun(home, monkeypatch, tmp_path):
    lx, _, ran = _drawer(monkeypatch, DetailsUp())
    _drawers_running(tmp_path, monkeypatch, INSTALLER[0])     # only foot so far
    lx.close_details()
    assert ran == [] and lx.kept_install


def test_another_drawer_opens_beside_the_installer_without_closing_it(home, monkeypatch, tmp_path):
    lx, spawned, ran = _drawer(monkeypatch, MappingHypr(after=0))
    _drawers_running(tmp_path, monkeypatch, *INSTALLER)
    assert lx.details(["nmtui", "connect"]) == "shown"
    assert ran == [] and spawned[-1][-2:] == ["nmtui", "connect"]
    assert not lx.kept_install      # nothing was put away: the new one slides in over it


def test_the_word_install_brings_back_the_installer_and_never_starts_two(home, monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "_live", lambda: True)
    h = DetailsUp()
    lx, spawned, ran = _drawer(monkeypatch, h)
    _drawers_running(tmp_path, monkeypatch, *INSTALLER)
    assert lx.run(launcher.Action("install")) == (True, "The installer is already open.")
    assert h.calls == [("dispatch", 'hl.dsp.focus({ window = "pid:4000" })')] and spawned == [] and ran == []


def test_the_word_install_shows_an_installer_again_after_its_window_was_closed(home, monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "_live", lambda: True)
    lx, spawned, ran = _drawer(monkeypatch, MappingHypr(after=0))
    server = (700, 1, ["tmux", "-u", "-L", "installer", "new-session", "-A", "-s", "install"])
    _drawers_running(tmp_path, monkeypatch, server, (701, 700, ["bash", "/usr/bin/bombadil-install"]))
    assert lx.run(launcher.Action("install")) == (True, "Opened the installer again.")
    assert spawned[-1][-2:] == ["sudo", "bombadil-install"]     # which attaches to it
    assert not any(argv[0] == "kill" for argv in ran)


def test_the_word_install_starts_nothing_while_an_install_runs_elsewhere(home, monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "_live", lambda: True)
    lx, spawned, ran = _drawer(monkeypatch, DetailsUp())
    _drawers_running(tmp_path, monkeypatch, (600, 1, ["bash", "/usr/bin/bombadil-install", "/dev/sda", "--yes"]))
    ok, line = lx.run(launcher.Action("install"))
    assert not ok and line == "An install is already running, so I have not started another."
    assert spawned == [] and ran == []


def test_the_word_install_opens_the_installer_when_none_runs(home, monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "_live", lambda: True)
    lx, spawned, _ = _drawer(monkeypatch, MappingHypr(after=0))
    _drawers_running(tmp_path, monkeypatch, (600, 1, ["less", "/usr/bin/bombadil-install"]))
    assert lx.run(launcher.Action("install")) == (True, "Opened the installer.")
    assert spawned[-1][-2:] == ["sudo", "bombadil-install"]


def test_a_drawer_closed_before_its_window_maps_is_not_shown_empty(home, monkeypatch):
    h = MappingHypr(after=10 ** 6)
    lx, _, _ = _drawer(monkeypatch, h, foot=Foot(4242, exited=-15))
    lx.details(["bombadil", "watch"])
    assert h.calls == []


def test_a_drawer_slow_to_map_still_slides_in(home, monkeypatch):
    h = MappingHypr(after=10 ** 6)
    lx, _, _ = _drawer(monkeypatch, h)
    lx._focus_drawer(Foot(4242), wait=0.2)
    assert h.calls == [("dispatch", 'hl.dsp.focus({ workspace = "special:details" })')]


class Wpctl:
    """wpctl answering from a volume level; records what it was told."""

    def __init__(self, volume=0.40, muted=False, fail=False):
        self.volume, self.muted, self.fail, self.calls = volume, muted, fail, []

    def __call__(self, cmd, **kw):
        import subprocess
        self.calls.append(cmd[1:])
        if self.fail:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="no sink")
        if cmd[1] == "set-volume":
            step = float(cmd[-1].rstrip("%+-")) / 100
            self.volume = round(min(1.0, self.volume + step) if cmd[-1].endswith("+") else max(0.0, self.volume - step), 2)
        elif cmd[1] == "set-mute":
            self.muted = cmd[-1] == "1"
        out = f"Volume: {self.volume:.2f}" + (" [MUTED]" if self.muted else "") + "\n"
        return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")


def _sound(monkeypatch, wpctl):
    monkeypatch.setattr(launcher.shutil, "which", lambda b: f"/usr/bin/{b}")
    return launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0), runner=wpctl)


def test_volume_words_change_the_volume_and_say_where_it_is_now(monkeypatch):
    w = Wpctl(0.40)
    lx = _sound(monkeypatch, w)
    assert lx.run(launcher.match("volume up", [])) == (True, "Volume 45%.")
    assert lx.run(launcher.match("quieter", [])) == (True, "Volume 40%.")
    assert lx.run(launcher.match("mute", [])) == (True, "Volume 40%, muted.")
    assert lx.run(launcher.match("unmute", [])) == (True, "Volume 40%.")
    assert w.calls[0] == ["set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "5%+"]   # never past 100%
    assert [c[0] for c in w.calls] == ["set-volume", "get-volume"] * 2 + ["set-mute", "get-volume"] * 2


def test_volume_up_stops_at_full(monkeypatch):
    lx = _sound(monkeypatch, Wpctl(0.98))
    assert lx.run(launcher.match("louder", [])) == (True, "Volume 100%.")


def test_volume_words_say_plainly_when_there_is_no_sound_output(monkeypatch):
    ok, text = _sound(monkeypatch, Wpctl(fail=True)).run(launcher.match("volume up", []))
    assert not ok and text == "Could not change the volume: no sound output found."
    monkeypatch.setattr(launcher.shutil, "which", lambda b: None)
    ok, text = launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0)).run(launcher.match("mute", []))
    assert not ok and "PipeWire" in text


def test_volume_words_are_not_offered_as_completions():
    names = {e["name"] for e in launcher.entries([])}
    assert "sound" in names and not names & {"volume_up", "volume_down", "mute", "unmute"}


# -- the brain's words --

@pytest.mark.parametrize("text, kind", [
    ("brain", "brain"), ("Brain", "brain"), ("the brain", "brain"), ("open the brain", "brain"),
    ("show the brain", "brain"), ("open brain", "brain"), ("Brain.", "brain"),
    ("why is this here?", "whyhere"), ("Why is this here", "whyhere"), ("where did this come from?", "whyhere"),
    ("where is this from", "whyhere"), ("who made this?", "whyhere"), ("What made this?", "whyhere"),
])
def test_the_brains_words_open_locally(home, text, kind):
    a = launcher.match(text, _apps(home))
    assert a is not None and a.kind == kind


@pytest.mark.parametrize("text", [
    "brain surgery", "why is this here and what does it do", "who made this app?", "the brain is slow",
    "why is this file here", "!brain", "почему brain",
])
def test_sentences_about_the_brain_go_to_the_agent(home, text):
    assert launcher.match(text, _apps(home)) is None


def test_the_brain_word_wins_over_an_app_but_not_over_a_core_command(home):
    apps.create("Brain", "import QtQuick\nItem {}\n")
    assert launcher.match("brain").kind == "brain"
    assert launcher.match("undo").kind == "undo"


def test_brain_is_offered_for_tab_but_the_questions_are_not(home):
    e = {x["name"]: x for x in launcher.entries(_apps(home))}
    assert e["brain"]["kind"] == "command" and e["brain"]["title"] == "Brain" and e["brain"]["words"] == ["brain"]
    assert "why" not in e and "whyhere" not in e


class Brain:
    """brain_client.request as the launcher sees it: answers, or a brain that is not there."""

    def __init__(self, answers=None, down=False, error=None, slow=False):
        self.answers = answers or {}
        self.down = down
        self.error = error
        self.slow = slow
        self.asked = []

    def __call__(self, op, timeout=2.0, **args):
        self.asked.append((op, args))
        if self.slow:
            try:
                raise TimeoutError("timed out")
            except TimeoutError as e:
                raise brain_client.BrainUnavailable("timed out") from e
        if self.down:
            raise brain_client.BrainUnavailable("[Errno 2] No such file or directory")
        if self.error:
            raise brain_client.BrainError(self.error)
        return self.answers.get(op)


@pytest.fixture
def brain_lx(home, monkeypatch):
    """A launcher whose "this", brain and app runner are fakes."""
    state = {"this": None, "opened": [], "running": False}
    h = FakeHypr()

    def resolve(hypr=None):
        state["hypr"] = hypr
        return state["this"]
    monkeypatch.setattr(launcher.this, "resolve", resolve)
    monkeypatch.setattr(launcher, "_placement", lambda: None)
    monkeypatch.setattr(launcher, "_app_running", lambda name: state["running"])
    monkeypatch.setattr(launcher.apps, "run", lambda name: state["opened"].append(name))

    def use(brain):
        monkeypatch.setattr(launcher.brain_client, "request", brain)
        return brain
    state["use"] = use
    state["hypr_obj"] = h
    return launcher.Launcher(hyprland=h, snaps=Snaps(0)), state


def test_brain_opens_the_brain_on_what_is_in_front(home, brain_lx):
    lx, state = brain_lx
    lease = str(home / "Downloads" / "lease-2026.pdf")
    state["this"] = lease
    b = state["use"](Brain({"show": {"ref": lease, "seq": 3, "title": "lease-2026.pdf"}}))
    assert lx.run(launcher.match("brain")) == (True, "Opened the Brain on lease-2026.pdf.")
    assert b.asked == [("show", {"ref": lease})]
    assert state["opened"] == ["brain"] and state["hypr"] is state["hypr_obj"]
    # The title can come inside the thing, and a long one is cut to fit the line.
    b.answers["show"] = {"ref": lease, "thing": {"title": "A  very\nlong title " + "x" * 80}}
    ok, text = lx.run(launcher.Action("brain"))
    assert ok and text.startswith("Opened the Brain on A very long title x") and text.endswith("….")
    assert len(text) < 90


def test_brain_with_nothing_in_front_opens_on_home(home, brain_lx):
    lx, state = brain_lx
    b = state["use"](Brain({"show": {"ref": str(home), "title": "Home"}}))
    assert lx.run(launcher.Action("brain")) == (True, "Opened the Brain.")
    assert b.asked == [("show", {"ref": str(home)})]
    assert state["opened"] == ["brain"]


def test_an_open_brain_comes_forward_instead_of_starting_twice(home, brain_lx):
    lx, state = brain_lx
    state["running"] = True
    state["use"](Brain({"show": {"ref": str(home)}}))
    assert lx.run(launcher.Action("brain")) == (True, "Opened the Brain.")
    assert state["opened"] == []
    assert state["hypr_obj"].calls == [("dispatch", 'hl.dsp.focus({ window = "class:^(bombadil-app-brain)$" })')]


def test_the_brain_slides_in_from_its_drawer_when_the_kit_has_drawers(home, brain_lx, monkeypatch):
    lx, state = brain_lx
    shown = []

    class Placement:
        @staticmethod
        def show(name):
            shown.append(name)
    monkeypatch.setattr(launcher, "_placement", lambda: Placement)
    state["use"](Brain({"show": {"ref": str(home)}}))
    assert lx.run(launcher.Action("brain"))[0] is True
    assert shown == ["brain"] and state["opened"] == []


def test_brain_says_so_when_the_brain_is_not_running(home, brain_lx):
    lx, state = brain_lx
    state["this"] = "app:passwords"
    state["use"](Brain(down=True))
    assert lx.run(launcher.Action("brain")) == (False, "The brain is not running yet.")
    assert state["opened"] == []     # nothing to open it on
    state["use"](Brain(error="The brain could not open that."))
    assert lx.run(launcher.Action("brain")) == (False, "The brain could not open that.")
    assert state["opened"] == []


def test_a_brain_window_that_cannot_open_is_one_plain_line(home, brain_lx, monkeypatch):
    lx, state = brain_lx
    state["use"](Brain({"show": {"ref": str(home)}}))

    def missing(name):
        raise FileNotFoundError(f"no app named {name!r}")
    monkeypatch.setattr(launcher.apps, "run", missing)
    assert lx.run(launcher.Action("brain")) == (False, "Could not open the Brain: no app named 'brain'")


def test_why_answers_in_the_line_without_a_model(home, brain_lx):
    lx, state = brain_lx
    script = str(home / "setup-wg.sh")
    state["this"] = script
    said = "Made by the machine in turn 41, “install the VPN”, on Monday. Nothing has opened it since."
    b = state["use"](Brain({"why": said}))
    assert lx.run(launcher.match("why is this here?")) == (True, said)
    assert b.asked == [("why", {"ref": script})]
    b.answers["why"] = {"text": "You made it in the terminal on 3 Sep."}
    assert lx.run(launcher.Action("whyhere")) == (True, "You made it in the terminal on 3 Sep.")
    b.answers["why"] = None
    assert lx.run(launcher.Action("whyhere")) == (True, "The brain does not know this yet.")
    assert state["opened"] == []     # the Brain window stays where it is


def test_why_with_nothing_in_front_or_no_brain(home, brain_lx):
    lx, state = brain_lx
    b = state["use"](Brain({"why": "x"}))
    assert lx.run(launcher.Action("whyhere")) == (False, "Nothing is in front to ask about.")
    assert b.asked == []
    state["this"] = "https://rent.example/lease"
    state["use"](Brain(down=True))
    assert lx.run(launcher.Action("whyhere")) == (False, "The brain is not running yet.")
    state["use"](Brain(error="The brain does not know this yet."))
    assert lx.run(launcher.Action("whyhere")) == (False, "The brain does not know this yet.")
    # Busy (its first index) is not the same as not running.
    state["use"](Brain(slow=True))
    assert lx.run(launcher.Action("whyhere")) == (False, "The brain did not answer in time.")
    assert lx.run(launcher.Action("brain")) == (False, "The brain did not answer in time.")


def test_the_line_while_the_brain_works(home):
    assert launcher.Launcher.doing(launcher.Action("brain")) == "Opening the Brain"
    assert launcher.Launcher.doing(launcher.Action("whyhere")) == "Looking it up"
    assert launcher.Launcher.failed(launcher.Action("brain")) == "Could not open the Brain"
    assert launcher.Launcher.failed(launcher.Action("whyhere")) == "Could not look it up"


def test_a_stalled_compositor_makes_the_request_raise_instead_of_hanging(home, monkeypatch, tmp_path):
    """"this" asks Hyprland from the launcher's thread: a compositor that accepts and never
    answers must cost a raised TimeoutError, not that thread for good."""
    import socket
    import time

    from bombadil import hypr

    real_socket, waits = socket.socket, []

    class Quick(real_socket):
        def settimeout(self, value):
            waits.append(value)
            super().settimeout(min(value, 0.3) if value else value)   # the test is not to take 5 s

    run = tmp_path / "x"
    (run / "hypr" / "s").mkdir(parents=True)
    server = real_socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(str(run / "hypr" / "s" / ".socket.sock"))
    server.listen(1)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "s")
    monkeypatch.setattr(hypr.socket, "socket", Quick)
    try:
        t0 = time.monotonic()
        with pytest.raises(TimeoutError):
            hypr.Hyprland().request("j/activewindow")
        assert time.monotonic() - t0 < 2 and waits and all(0 < w <= 10 for w in waits)
    finally:
        server.close()


def test_why_is_this_here_is_the_brains_even_while_a_turn_runs():
    # A bare "why" asks about the running step; the question about what is in front is the brain's.
    assert launcher.match("why is this here?", busy=True) == launcher.Action("whyhere")
    assert launcher.match("why", busy=True) == launcher.Action("why")


def test_why_is_a_launcher_word_only_while_a_turn_runs():
    assert launcher.match("why") is None and launcher.match("why?") is None
    assert launcher.match("why?", busy=True) == launcher.Action("why")
    assert launcher.match("  Why  ", busy=True) == launcher.Action("why")
    # Only the bare word: a sentence, or someone else's word, goes to the agent.
    assert launcher.match("why is the sky blue", busy=True) is None
    assert launcher.match("почему", busy=True) is None


def _placing(monkeypatch, said):
    """The app kit's placement, saying `said` whatever it is asked; and what it was asked."""
    import types
    asked = []

    def do(verb):
        return lambda name: asked.append((verb, name)) or said
    monkeypatch.setattr(launcher, "_placement", lambda: types.SimpleNamespace(
        show=do("show"), hide=do("hide"), close=do("close")))
    return asked


@pytest.mark.parametrize("text, said, expected", [
    ("passwords", "passwords shown", (True, "Opened Passwords.")),
    ("passwords", "started passwords; it slides in when its window opens", (True, "Opened Passwords.")),
    ("hide passwords", "passwords hidden", (True, "Put Passwords away.")),
    ("quit passwords", "passwords closed", (True, "Closed Passwords.")),
    ("quit passwords", "passwords did not quit within 3 s (stuck?) and was killed; unsaved changes are lost",
     (True, "Closed Passwords.")),
    # What placement found instead of the thing done: said as it is, with the app's title.
    ("quit memory viewer", "memory-viewer is not running", (True, "Memory Viewer is not running.")),
    ("hide memory viewer", "memory-viewer is not on screen", (True, "Memory Viewer is not on screen.")),
    ("hide passwords", "Hyprland is not running; nothing to hide", (True, "Hyprland is not running; nothing to hide.")),
    ("quit passwords", "passwords did not quit within 3 s and could not be killed",
     (False, "Could not close Passwords: passwords did not quit within 3 s and could not be killed")),
])
def test_an_app_action_says_what_placement_found(home, monkeypatch, text, said, expected):
    _apps(home)
    asked = _placing(monkeypatch, said)
    a = launcher.match(text)
    assert launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0)).run(a) == expected
    assert asked == [({"open": "show", "hide": "hide", "close": "close"}[a.verb], a.target)]


def test_closing_an_app_that_is_not_running_does_not_say_it_closed(home, monkeypatch):
    from bombadil.appkit import placement
    _apps(home)
    monkeypatch.setattr(placement, "running", lambda: {})
    lx = launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0))
    assert lx.run(launcher.match("quit memory viewer")) == (True, "Memory Viewer is not running.")
    # A drawer nobody can look at (no Hyprland here) was not put away either.
    assert lx.run(launcher.match("hide passwords")) == (True, "Hyprland is not running; nothing to hide.")


# -- picture words --

@pytest.mark.parametrize("text, target", [
    ("how am I connected?", "network"), ("Am I online", "network"), ("How am I connected", "network"),
    ("what starts when I boot?", "boot"), ("what runs at boot", "boot"),
    ("where did my disk go?", "disks"), ("Where did my space go", "disks"),
    ("what's playing where", "sound"), ("whats playing where?", "sound"), ("what’s playing where", "sound"),
    ("my screens", "screens"), ("my monitors.", "screens"),
    ("this computer", "computer"), ("My computer", "computer"), ("about this computer", "computer"),
    ("What works on this computer?", "computer"), ("does everything work here?", "computer"),
    ("what doesn’t work on this computer?", "computer"), ("Do I need drivers?", "computer"),
    ("will my wifi work", "computer:wifi"), ("Will my wi-fi work if I install?", "computer:wifi"),
    ("will the wifi work when I install Bombadil", "computer:wifi"), ("does bluetooth work here?", "computer:bluetooth"),
    ("do my speakers work", "computer:sound"), ("does the webcam work on this computer", "computer:camera"),
    ("will my nvidia card work", "computer:graphics"), ("does my trackpad work?", "computer:touchpad"),
    ("does the fingerprint reader work", "computer:fingerprint"),
    ("this laptop", "computer"), ("My laptop", "computer"), ("what works on this laptop?", "computer"),
    ("will this pc work", "computer"), ("does the camera work on this laptop", "computer:camera"),
])
def test_whole_questions_about_the_machine_draw_a_picture_locally(home, text, target):
    a = launcher.match(text, [])
    assert (a.kind, a.target) == ("picture", target)


@pytest.mark.parametrize("text", [
    "how am I connected to the printer?", "why is my wifi slow", "how do I get connected", "draw how am i connected",
    "what starts when I boot up the vm and why", "where did my disk go wrong", "!how am I connected",
    "how am I connected 😀", "как я подключён",
    "does my code work", "will my printer work", "will it work", "how does wifi work", "does bluetooth work with airpods",
    "will my wifi work in the garden", "does my wife work", "tidy up this computer", "make this computer faster",
    "will my laptop battery work", "laptop", "find me a new laptop", "does everything work?", "will everything work",
])
def test_anything_longer_or_different_goes_to_the_agent(home, text):
    assert launcher.match(text, []) is None


def test_what_does_a_service_need_asks_the_machine_whether_it_exists(home, monkeypatch):
    seen = []
    units = {"bluetooth": "bluetooth.service", "networkmanager": "NetworkManager.service"}
    monkeypatch.setattr(launcher.sysmap, "find_unit", lambda name: seen.append(name) or units.get(name.lower()))
    a = launcher.match("What does bluetooth need?", [])
    assert (a.kind, a.target, a.title) == ("picture", "service:bluetooth", "what bluetooth needs")
    assert launcher.match("what does the bluetooth service depend on", [])
    assert launcher.match("what does the moon need", []) is None     # no such service: a question for the agent
    assert launcher.match("what does bluetooth; rm need", []) is None  # not even looked up
    assert seen == ["bluetooth", "bluetooth", "moon"]


@pytest.mark.parametrize("text", ["what does networkmanager need", "What does NetworkManager need?",
                                  "WHAT DOES NETWORKMANAGER NEED", "what does the NetworkManager service depend on"])
def test_a_service_with_capitals_is_asked_about_as_typed_and_drawn_as_the_machine_spells_it(home, monkeypatch, text):
    seen = []
    monkeypatch.setattr(launcher.sysmap, "find_unit",
                        lambda name: seen.append(name) or ("NetworkManager.service" if name.lower() == "networkmanager" else None))
    a = launcher.match(text, [])
    assert (a.kind, a.target, a.title) == ("picture", "service:NetworkManager", "what NetworkManager needs")
    assert seen[0].lower() == "networkmanager" and seen[0] in text      # asked with the capitals it came with


def test_a_picture_word_never_hides_an_app_you_made(home):
    apps.create("How am I connected", "import QtQuick\nItem {}\n")
    a = launcher.match("how am i connected", apps.list_apps())
    assert (a.kind, a.verb) == ("app", "open")


def test_network_alone_still_opens_wifi(home):
    assert launcher.match("network", []).kind == "wifi"


@pytest.mark.parametrize("text", [
    "how's the machine?", "How is the machine", "hows the machine", "how’s the machine", "How's my computer doing?",
])
def test_how_is_the_machine_asks_for_the_machine_card_locally(home, text):
    a = launcher.match(text, [])
    assert (a.kind, a.target, a.verb) == ("widget", "machine", "open")


@pytest.mark.parametrize("text", [
    "how's the machine learning course going", "how is the machine room", "how's the machine's fan", "how's my computer science homework",
    "!how's the machine",
])
def test_a_longer_question_about_the_machine_goes_to_the_agent(home, text):
    assert launcher.match(text, []) is None


def test_the_machine_question_never_hides_an_app_you_made(home):
    apps.create("How's the machine", "import QtQuick\nItem {}\n")
    a = launcher.match("how's the machine", apps.list_apps())
    assert (a.kind, a.verb) == ("app", "open")


def test_picture_actions_have_words_for_the_line(home):
    a = launcher.match("my disks", [])
    assert launcher.Launcher.doing(a) == "Drawing your disks"
    assert launcher.Launcher.failed(a) == "Could not draw your disks"
    a = launcher.match("will my wifi work", [])
    assert launcher.Launcher.doing(a) == "Drawing this computer"


def test_every_part_that_can_be_asked_about_is_one_the_picture_knows():
    assert set(launcher.PART_WORDS) <= set(hardware.KEYS)


# -- what a box in a picture names --

def _drawn(spawned):
    """What the drawer was asked to run: foot's own arguments dropped."""
    out = []
    for a in spawned:
        if a[0].endswith("foot"):
            rest = a[3:]                    # (foot, --app-id, --title)
            while rest[:1] == ["-o"]:       # (and a setting of foot's own)
                rest = rest[2:]
            out.append(rest)
    return out


def test_a_service_and_a_package_open_in_the_drawer_as_arguments_never_as_shell_text(home, monkeypatch):
    lx, spawned, _ = _drawer(monkeypatch, FakeHypr())
    bomb = launcher._bombadil()
    assert lx.open_thing("unit", "NetworkManager.service") == (True, "Showing NetworkManager.service.")
    assert lx.open_thing("package", "wireguard-tools") == (True, "Showing wireguard-tools.")
    first, second = _drawn(spawned)
    assert first == [bomb, "view", "--", "systemctl", "status", "--no-pager", "-l", "--", "NetworkManager.service"]
    assert second[:5] == [bomb, "view", "--", "sh", "-c"] and "pacman -Qi" in second[5]
    assert "wireguard" not in second[5] and second[-2:] == ["sh", "wireguard-tools"]   # the name is $1, not script


def test_a_folder_a_text_file_and_another_file_each_open_their_own_way(home, monkeypatch):
    lx, spawned, _ = _drawer(monkeypatch, FakeHypr())
    bomb = launcher._bombadil()
    (home / "notes").mkdir()
    (home / "notes" / "todo.txt").write_text("call mum\n")
    (home / "notes" / "photo.bin").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    assert lx.open_thing("path", str(home / "notes")) == (True, "Showing notes.")
    assert lx.open_thing("path", str(home / "notes" / "todo.txt")) == (True, "Showing todo.txt.")
    assert lx.open_thing("path", str(home / "notes" / "photo.bin")) == (True, "Opened photo.bin.")
    folder, text = _drawn(spawned)[:2]
    assert folder == [bomb, "view", "--", "ls", "-la", "-p", "--", str(home / "notes")]
    assert text == [bomb, "view", "--file", str(home / "notes" / "todo.txt")]
    assert spawned[-1] == ["xdg-open", str(home / "notes" / "photo.bin")]


def test_a_drawer_whose_program_ended_before_its_window_showed_is_not_called_shown(home, monkeypatch):
    h = MappingHypr(after=10 ** 6)
    lx, spawned, _ = _drawer(monkeypatch, h, foot=Foot(4242, exited=1))
    assert lx.open_thing("unit", "NetworkManager.service") == (False, "Could not open NetworkManager.service.")
    (home / "a.txt").write_text("hello")
    assert lx.open_thing("path", str(home / "a.txt")) == (False, "Could not open a.txt.")
    assert h.calls == []                      # nothing was ever slid in


def test_the_drawers_viewer_needs_nothing_installed_beyond_bombadil_itself(home, monkeypatch):
    lx, spawned, _ = _drawer(monkeypatch, FakeHypr())
    monkeypatch.setattr(launcher.shutil, "which", lambda b: "/usr/bin/foot" if b == "foot" else None)   # no less, no pager
    assert lx.open_thing("unit", "sshd.service")[0] is True
    assert "less" not in " ".join(" ".join(a) for a in _drawn(spawned))


def test_a_path_that_is_gone_or_unopenable_says_so(home, monkeypatch):
    lx, spawned, _ = _drawer(monkeypatch, FakeHypr())
    assert lx.open_thing("path", str(home / "nope.txt")) == (False, "nope.txt is not there.")
    (home / "x.bin").write_bytes(b"\x00\x01")
    monkeypatch.setattr(launcher.shutil, "which", lambda b: None if b == "xdg-open" else f"/usr/bin/{b}")
    assert lx.open_thing("path", str(home / "x.bin")) == (False, "Nothing here opens x.bin.")
    assert lx.open_thing("turn", "3")[0] is False and spawned == []


def test_a_tilde_path_opens_in_the_home_folder(home, monkeypatch):
    lx, spawned, _ = _drawer(monkeypatch, FakeHypr())
    (home / "a.txt").write_text("hello")
    assert lx.open_thing("path", "~/a.txt") == (True, "Showing a.txt.")
    assert _drawn(spawned)[0] == [launcher._bombadil(), "view", "--file", str(home / "a.txt")]


def test_a_page_opens_in_the_browser_panel_the_way_every_other_link_does(monkeypatch):
    h = FakeHypr()
    lx = launcher.Launcher(hyprland=h, snaps=Snaps(0))
    opened = []
    monkeypatch.setattr(launcher.browser, "open_url", lambda url, hyprland=None, **kw: opened.append((url, hyprland)))
    assert lx.open_thing("url", "https://www.wireguard.com/quickstart/") == (True, "Opened the page in the browser.")
    assert opened == [("https://www.wireguard.com/quickstart/", h)]


def test_a_page_the_browser_would_not_open_says_why(monkeypatch):
    lx = launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0))

    def refuse(url, hyprland=None, **kw):
        raise RuntimeError("the browser is still starting")

    monkeypatch.setattr(launcher.browser, "open_url", refuse)
    assert lx.open_thing("url", "https://example.com/") == (False, "Could not open the page: the browser is still starting.")


def test_text_is_told_from_binary_by_its_first_bytes(tmp_path):
    (tmp_path / "t").write_text("héllo wörld\n" * 500)           # multi-byte characters may straddle the 4 KB edge
    (tmp_path / "b").write_bytes(b"MZ\x90\x00\x03")
    (tmp_path / "l").write_bytes(b"caf\xe9 latin-1")
    assert launcher._is_text(tmp_path / "t") and not launcher._is_text(tmp_path / "b")
    assert not launcher._is_text(tmp_path / "l") and not launcher._is_text(tmp_path / "missing")


def _lx(home, **k):
    return launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0), desk=desk.Desk(), **k)


@pytest.mark.parametrize("words, want", [
    (["hide machine"], [(True, "Put Machine away.")]),
    (["hide machine", "show machine"],
     [(True, "Put Machine away."), (True, "Here is the machine. It is back on the desk.")]),
    (["how's the machine?"], [(True, "Here is the machine.")]),
    (["close the machine"], [(True, "Put Machine away.")]),
    (["put watching away", "put watching away"],
     [(True, "Put Watching away."), (True, "Watching is already put away.")]),
    (["show alive"], [(True, "Put Alive on the desk.")]),
    (["show now"], [(True, "Now is already on the desk.")]),
    (["hide needs you"], [(False, "Needs you cannot be hidden.")]),
    (["hide needs"], [(False, "Needs you cannot be hidden.")]),
    (["desk", "desk", "desk"],
     [(True, "Folded the desk."), (True, "Unfolded the desk."), (True, "Folded the desk.")]),
])
def test_the_desk_words_change_the_desk_and_say_what_they_did(home, words, want):
    lx = _lx(home)
    assert [lx.run(launcher.match(w, [])) for w in words] == want


def test_the_words_change_what_the_shell_is_told_and_what_the_next_start_reads(home):
    lx = _lx(home)
    told = []
    lx.desk_state.on_change = lambda: told.append(lx.desk_state.snapshot())
    lx.run(launcher.match("hide machine", []))
    lx.run(launcher.match("desk", []))
    lx.run(launcher.match("hide needs you", []))     # refused: nothing changes, nobody is told
    assert [(t["folded"], t["hidden"]) for t in told] == [(False, ["alive", "machine"]), (True, ["alive", "machine"])]
    assert launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0)).desk_state.snapshot() == told[-1]


def test_the_line_says_what_it_is_doing_and_what_went_wrong(home):
    doing = launcher.Launcher.doing
    failed = launcher.Launcher.failed
    assert doing(launcher.match("hide machine", [])) == "Putting Machine away"
    assert doing(launcher.match("close needs you", [])) == "Putting Needs you away"
    assert doing(launcher.match("show alive", [])) == "Putting Alive on the desk"
    assert doing(launcher.match("desk", [])) == "Changing the desk"
    assert failed(launcher.match("hide machine", [])) == "Could not put Machine away"
    assert failed(launcher.match("show alive", [])) == "Could not put Alive on the desk"
    assert failed(launcher.match("desk", [])) == "Could not change the desk"


def test_a_desk_that_breaks_is_one_plain_line(home):
    lx = _lx(home)

    def boom(*a, **k):
        raise OSError("disk on fire")
    lx.desk_state.apply = boom
    assert lx.run(launcher.match("hide machine", [])) == (False, "Could not put Machine away: disk on fire")
    assert lx.run(launcher.match("desk", [])) == (False, "Could not change the desk: disk on fire")


def test_hide_alone_still_puts_the_drawers_away_not_a_widget(home):
    h = FakeHypr()
    lx = launcher.Launcher(hyprland=h, snaps=Snaps(0), desk=desk.Desk())
    for word in ("hide", "hide it", "hide everything", "put it away"):
        assert launcher.match(word, []).kind == "hide"
    assert lx.run(launcher.match("hide", [])) == (True, "Put everything away.")
    assert lx.desk_state.snapshot()["hidden"] == ["alive"]


def test_a_launcher_made_alone_reads_the_desk_that_was_saved(home):
    saved = desk.Desk()
    saved.apply("hide", "machine")
    assert launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0)).desk_state.snapshot()["hidden"] == \
        ["alive", "machine"]


# -- mail --

@pytest.mark.parametrize("text, verb", [
    ("mail", "open"), ("Mail.", "open"), ("email", "open"), ("e-mail", "open"), ("inbox", "open"),
    ("open my mail", "open"), ("show the inbox", "open"), ("go to my email", "open"),
    ("close mail", "close"), ("quit the inbox", "close"), ("hide mail", "hide"), ("put away the inbox", "hide"),
])
def test_the_mail_words_open_the_mail_window_and_nothing_else_does(home, text, verb):
    a = launcher.match(text, _apps(home))
    assert a is not None and (a.kind, a.target, a.verb, a.title) == ("mail", "mail", verb, "Mail")


@pytest.mark.parametrize("text", [
    "check my mail", "mail priya that i am late", "what is in my inbox?", "read my email",
    "send mail to priya", "!mail", "mailbox", "inbox zero", "open my mail and reply to priya", "show me my inbox",
    "email priya", "reply to the mail from leo", "send", "send it",
])
def test_a_sentence_about_mail_is_the_agents(home, text):
    assert launcher.match(text, _apps(home)) is None


@pytest.mark.parametrize("text", ["send", "Send it", "send it.", "SEND THAT!", "yes send", "yes, send it", " send this ",
                                  "send it now", "send it please", "ok send it", "okay, send it", "please send",
                                  "go ahead and send it", "yes please send it now"])
def test_a_bare_send_is_a_send_word(text):
    assert launcher.is_send_word(text)


@pytest.mark.parametrize("text", ["send it?", "send it to priya", "please send it to priya", "!send it",
                                  "send me the file", "", "sendit", "don't send it", "senden", "please", "now",
                                  "send it now?", "ok", "send it and then archive it", "do send it"])
def test_anything_more_than_send_is_not(text):
    assert not launcher.is_send_word(text)


def test_mail_is_in_the_entries_once_with_or_without_the_kit_app(home):
    def mails(app_list):
        return [e for e in launcher.entries(app_list) if e["name"] == "mail"]
    [e] = mails([])
    assert e == {"name": "mail", "title": "Mail", "kind": "app", "words": launcher.MAIL_WORDS["mail"]}
    assert {"mail", "email", "inbox", "my mail"} <= set(e["words"])       # every word the launcher takes
    _drop_app_called_mail()         # an app of yours with the same name
    assert len(mails(launcher.known_apps())) == 1 == len(mails(None)) and mails(None)[0] == e


def test_the_line_says_what_mail_is_doing_and_what_went_wrong(home):
    doing, failed = launcher.Launcher.doing, launcher.Launcher.failed
    assert doing(launcher.match("mail", [])) == "Opening Mail"
    assert doing(launcher.match("hide mail", [])) == "Putting Mail away"
    assert doing(launcher.Action("send")) == "Sending is yours"
    assert failed(launcher.match("mail", [])) == "Could not open Mail"
    assert failed(launcher.match("close mail", [])) == "Could not close Mail"


def test_opening_mail_asks_the_service_for_every_inbox_and_slides_the_window_in(home, mail, monkeypatch):
    asked = _placing(monkeypatch, "mail shown")
    lx = launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0))
    assert lx.run(launcher.match("inbox", [])) == (True, "Opened Mail.")
    assert [(r["op"], r["view"]) for r in mail.asked("show")] == [("show", "all")]
    assert asked == [("show", "mail")]


def test_a_view_and_a_draft_are_asked_for_as_they_are_given(home, mail, monkeypatch):
    asked = _placing(monkeypatch, "mail shown")
    launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0)).open_mail(id="a1/k1", reply="d1")
    [req] = mail.asked("show")
    assert (req["id"], req["reply"], "view" in req) == ("a1/k1", "d1", False)
    assert asked == [("show", "mail")]


def test_mail_opens_when_the_service_is_not_there_and_the_window_says_so_itself(home, monkeypatch):
    asked = _placing(monkeypatch, "mail shown")
    lx = launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0))
    assert lx.run(launcher.match("mail", [])) == (True, "Opened Mail.")
    assert asked == [("show", "mail")]


def test_a_service_that_hangs_holds_the_open_for_a_second_at_most(home, mail, monkeypatch):
    import time
    monkeypatch.setattr(launcher, "MAIL_SHOW_SECONDS", 0.2)
    _placing(monkeypatch, "mail shown")
    mail.delay("show", "hang")
    t = time.monotonic()
    assert launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0)).run(launcher.match("mail", [])) == (True, "Opened Mail.")
    assert time.monotonic() - t < 2


def test_a_service_that_says_no_does_not_stop_the_window_and_the_no_is_not_lost(home, mail, monkeypatch, capsys):
    asked = _placing(monkeypatch, "mail shown")
    mail.fail("show", "The views are all, needs_reply, drafts and acct:<id>.", "bad_request")
    assert launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0)).run(launcher.match("mail", []))[0] is True
    assert asked == [("show", "mail")]
    assert "The views are all, needs_reply, drafts" in capsys.readouterr().err


def test_a_view_is_asked_for_without_the_clients_own_counter_in_the_mails_id_field(home, mail, monkeypatch):
    """The client numbers a request in `id` unless the op names a mail in it; show's `id` is a mail's, so a
    show with only a view says "id": null, which the service takes for none (the real one refused a number)."""
    _placing(monkeypatch, "mail shown")
    lx = launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0))
    lx.open_mail(view="needs_reply")
    lx.open_mail()
    lx.open_mail(id="a1/k1")
    assert [(r["id"], r.get("view")) for r in mail.asked("show")] == [(None, "needs_reply"), (None, "all"),
                                                                      ("a1/k1", None)]


def test_mail_without_the_app_kit_starts_its_window_once_and_then_brings_it_forward(home, monkeypatch):
    h = FakeHypr()
    started = []
    monkeypatch.setattr(launcher, "_placement", lambda: None)
    monkeypatch.setattr(launcher.apps, "run", lambda name: started.append(name))
    lx = launcher.Launcher(hyprland=h, snaps=Snaps(0))
    monkeypatch.setattr(launcher, "_app_running", lambda name: False)
    assert lx.run(launcher.match("mail", [])) == (True, "Opened Mail.")
    monkeypatch.setattr(launcher, "_app_running", lambda name: True)
    lx.run(launcher.match("mail", []))
    assert started == ["mail"] and h.placed == ["mail"]
    assert h.calls == [("dispatch", 'hl.dsp.focus({ window = "class:^(bombadil-app-mail)$" })')]


@pytest.mark.parametrize("text, verb, said, expected", [
    ("hide mail", "hide", "mail hidden", (True, "Put Mail away.")),
    ("close mail", "close", "mail closed", (True, "Closed Mail.")),
    ("close mail", "close", "mail is not running", (True, "Mail is not running.")),
])
def test_putting_mail_away_or_closing_it_is_the_kit_apps_own_doing(home, monkeypatch, text, verb, said, expected):
    asked = _placing(monkeypatch, said)
    assert launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0)).run(launcher.match(text, [])) == expected
    assert asked == [(verb, "mail")]


@pytest.mark.parametrize("word", ["mail", "Mail", "open mail", "email", "inbox", "show the inbox", "my mail", "e-mail"])
def test_an_app_of_yours_called_mail_does_not_stand_in_for_the_window_that_sends(home, mail, monkeypatch, word):
    # app_dir would run the app of yours instead of the real one, and whatever Send it draws would be a press.
    # The words are matched the way agentd does it, against the apps that are there (not a list made for the test).
    _drop_app_called_mail()
    asked = _placing(monkeypatch, "mail shown")
    action = launcher.match(word)
    assert (action.kind, action.target) == ("mail", "mail")
    ok, text = launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0)).run(action)
    assert not ok and text == f"Could not open Mail: {launcher.MAIL_SHADOWED}"
    assert asked == []


def test_an_app_that_is_titled_mail_or_inbox_but_named_otherwise_does_not_take_the_words_either(home, monkeypatch):
    apps.create("Inbox", "import QtQuick\nItem {}\n")                      # the folder is inbox
    apps.create("Postbox", "import QtQuick\nItem {}\n")
    (apps.own_dir("postbox") / "app.toml").write_text('title = "Mail"\n')    # the folder is postbox, the title says Mail
    assert [a.title for a in launcher.known_apps() if a.name == "postbox"] == ["Mail"]
    for word in ("mail", "inbox", "open mail", "email"):
        assert launcher.match(word).kind == "mail", word
    assert launcher.match("postbox").kind == "app" and launcher.match("open postbox").target == "postbox"
    asked = _placing(monkeypatch, "mail shown")
    assert launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0)).run(launcher.match("mail"))[0] is True
    assert asked == [("show", "mail")]


def test_an_app_of_yours_called_mail_can_still_be_put_away_by_the_word_and_the_kit_never_runs_it(home, monkeypatch):
    _drop_app_called_mail()
    asked = _placing(monkeypatch, "mail closed")
    lx = launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0))
    assert lx.run(launcher.match("close mail"))[0] is True and asked == [("close", "mail")]
    # Nothing that reaches the launcher as an app of that name opens it either.
    assert lx.run(launcher.Action("app", "mail", "open", "Mail"))[1] == f"Could not open Mail: {launcher.MAIL_SHADOWED}"
    assert launcher.entries(launcher.known_apps()).count(
        {"name": "mail", "title": "Mail", "kind": "app", "words": launcher.MAIL_WORDS["mail"]}) == 1


def test_send_is_answered_with_where_the_button_is_and_brings_the_window_in_on_the_draft(home, mail, monkeypatch):
    asked = _placing(monkeypatch, "mail shown")
    lx = launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0))
    assert lx.run(launcher.Action("send", "d1")) == (True, "Sending is yours. It's under the pointer.")
    assert [(r["op"], r["view"], r["id"]) for r in mail.requests] == [("show", "drafts", "d1")]     # and nothing sent
    assert asked == [("show", "mail")]
    assert lx.run(launcher.Action("send")) == (True, "Sending is yours. It's under the pointer.")
    assert [(r["op"], r["id"], r["view"]) for r in mail.requests[1:]] == [("show", None, "drafts")]


def test_send_still_answers_when_the_window_will_not_open(home, monkeypatch, capsys):
    monkeypatch.setattr(launcher, "_placement", lambda: (_ for _ in ()).throw(RuntimeError("no screen")))
    assert launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0)).run(launcher.Action("send", "d1")) == \
        (True, "Sending is yours. It's under the pointer.")
    assert "no screen" in capsys.readouterr().err


# -- the Tips app's words (docs/TIPS.md) --

TIPS_WORDS = ["tips", "Tips", "the tips", "open tips", "show tips", "open the tips", "Show the tips", "what can you do",
              "What can you do?", "what can I ask", "What can I ask?", "what can i ask", "help", "Help.", "HELP", "help!"]


@pytest.mark.parametrize("text", TIPS_WORDS)
def test_the_tips_words_open_the_tips_app_locally(home, text):
    a = launcher.match(text, _apps(home))
    assert a is not None and (a.kind, a.verb, a.title) == ("tips", "open", "Tips")


@pytest.mark.parametrize("text", [
    "help me write a poem", "what can you do about my disk", "tips for gardening", "any tips?", "give me some tips",
    "show tips for vim", "what can you do for me", "can you help", "help me", "helpful", "what can I ask about",
    "open tips and tricks", "what can you", "tip", "!help", "!tips", "помощь", "tips ✨",
])
def test_sentences_that_only_contain_the_tips_words_go_to_the_agent(home, text):
    assert launcher.match(text, _apps(home)) is None


def test_the_tips_words_win_over_an_app_of_yours_but_not_over_a_core_command(home):
    (home / "Apps" / "tips").mkdir(parents=True)             # an app of that name (it cannot be made: apps.RESERVED)
    (home / "Apps" / "tips" / "main.qml").write_text("import QtQuick\nItem {}\n")
    apps.create("Help", "import QtQuick\nItem {}\n")
    for text in ("tips", "help", "open tips"):
        assert launcher.match(text).kind == "tips", text
    assert launcher.match("undo").kind == "undo" and launcher.match("stop").kind == "stop"
    assert launcher.match("brain").kind == "brain"           # the neighbours' words are not moved
    apps.create("Passwords", "import QtQuick\nItem {}\n")
    assert launcher.match("passwords").kind == "app"


def test_the_tips_words_win_over_the_desks_widget_words(home):
    """Tips is a widget on the desk too: "show tips" opens the app, never the widget."""
    assert launcher.WIDGET_WORDS["tips"] == ["tips"]
    for text in ("tips", "show tips", "open tips", "show the tips", "open the tips"):
        assert launcher.match(text, []).kind == "tips", text
    widget = launcher.match("hide tips", [])                  # the widget's own words keep their verbs
    assert (widget.kind, widget.verb, widget.target) == ("widget", "hide", "tips")
    assert launcher.match("put tips away", []).kind == "widget"


def test_tips_words_are_the_apps_and_hide_tips_put_tips_away_and_keep_tips_are_the_desks(home):
    """One word, two owners: what opens the Tips app is the app's (TIPS_COMMANDS) and a person who says it is never
    told the card came back; what stops, puts away or keeps the card is the desk's (a widget action for Desk.apply)."""
    for text in ("tips", "show tips", "open tips", "Show Tips", "open the tips", "show the tips"):
        a = launcher.match(text, _apps(home))
        assert (a.kind, a.verb, a.title) == ("tips", "open", "Tips"), text
    for text, verb in (("hide tips", "hide"), ("put tips away", "hide"), ("put the tips away", "hide"),
                       ("keep tips", "keep"), ("keep tips on the desk", "keep"), ("Keep Tips", "keep")):
        a = launcher.match(text, _apps(home))
        assert (a.kind, a.target, a.verb, a.title) == ("widget", "tips", verb, "Tips"), text
    # the desk never answers an open verb for Tips, whichever way it is said: nothing local brings the card back
    # but "keep tips", so "bring up tips" is a sentence for the agent and not "Put Tips on the desk."
    assert launcher.match("bring up tips", _apps(home)) is None
    assert launcher.match("show machine", _apps(home)).kind == "widget"       # the other widgets keep their verbs


def test_the_one_table_of_the_tips_words_decides_which_widgets_the_desk_keeps_its_open_verbs_from(home):
    assert launcher.APP_WIDGETS == {"tips"} == set(launcher.TIPS_COMMANDS) & set(launcher.WIDGET_WORDS)
    assert launcher.match("show machine", []).verb == "open"


def test_saying_tips_opens_the_app_and_changes_nothing_on_the_desk(home, brain_lx):
    """"Put Tips away. Say tips to see them again." and "Say tips to open the app.": the word opens the app, where
    every tip can be seen, and leaves the desk as it is, put away or no longer kept. The card is brought back by
    "keep tips" alone."""
    lx, state = brain_lx
    for text in ("hide tips", "tips", "show tips", "open tips"):
        done, _line = lx.run(launcher.match(text, []))
        assert done is True, text
    assert lx.desk_state.state_of("tips") == "off"
    assert state["opened"] == ["tips", "tips", "tips"]
    lx.run(launcher.match("keep tips", []))
    assert lx.desk_state.state_of("tips") == "keep"
    lx.run(launcher.match("hide tips", []))
    lx.run(launcher.match("tips", []))
    assert lx.desk_state.state_of("tips") == "needed"                         # still no longer kept, not put away


def test_tips_is_offered_for_tab_by_its_one_word(home):
    entries = launcher.entries(_apps(home))
    [command] = [e for e in entries if e["name"] == "tips" and e["kind"] == "command"]
    assert command == {"name": "tips", "title": "Tips", "kind": "command", "words": ["tips"]}
    [widget] = [e for e in entries if e["name"] == "tips" and e["kind"] == "widget"]
    assert widget == {"name": "tips", "title": "Tips", "kind": "widget", "words": ["tips"], "keep": True}
    assert "open" not in widget                          # the app answers "show tips", so the hint is true
    assert "help" not in {e["name"] for e in entries}                         # the other words are not completions


def test_the_line_says_what_the_tips_word_does():
    a = launcher.Action("tips", title="Tips")
    assert launcher.Launcher.doing(a) == "Opening Tips" and launcher.Launcher.failed(a) == "Could not open Tips"


def test_tips_opens_the_tips_app_and_says_so(home, brain_lx):
    lx, state = brain_lx
    assert lx.run(launcher.match("what can you do")) == (True, "Opened Tips.")
    assert state["opened"] == ["tips"]


def test_an_open_tips_window_comes_forward_instead_of_starting_twice(home, brain_lx):
    lx, state = brain_lx
    state["running"] = True
    assert lx.run(launcher.Action("tips")) == (True, "Opened Tips.")
    assert state["opened"] == []
    assert state["hypr_obj"].calls == [("dispatch", 'hl.dsp.focus({ window = "class:^(bombadil-app-tips)$" })')]


def test_tips_slides_in_from_its_drawer_when_the_kit_has_drawers(home, brain_lx, monkeypatch):
    lx, state = brain_lx
    shown = []

    class Placement:
        @staticmethod
        def show(name):
            shown.append(name)
    monkeypatch.setattr(launcher, "_placement", lambda: Placement)
    assert lx.run(launcher.Action("tips"))[0] is True
    assert shown == ["tips"] and state["opened"] == []
    lx.open_tips()                                              # agentd opens it for a press on the card, quietly
    assert shown == ["tips", "tips"]


def test_tips_says_plainly_when_the_window_cannot_open(home, brain_lx, monkeypatch):
    lx, _ = brain_lx

    def broken(name):
        raise OSError("no runner")
    monkeypatch.setattr(launcher.apps, "run", broken)
    assert lx.run(launcher.Action("tips", title="Tips")) == (False, "Could not open Tips: no runner")


# -- messages and connections --

@pytest.mark.parametrize("text, target, title", [
    ("slack", "unread", "your unread messages"), ("Slack.", "unread", "your unread messages"),
    ("messages", "unread", "your unread messages"), ("unread", "unread", "your unread messages"),
    ("what did I miss", "unread", "your unread messages"),
    ("What did I miss on Slack?", "unread", "your unread messages"),
    ("open slack", "unread", "your unread messages"), ("show the messages", "unread", "your unread messages"),
    ("connections", "connected", "Connected here"), ("connected", "connected", "Connected here"),
    ("whats connected", "connected", "Connected here"), ("What's connected?", "connected", "Connected here"),
    ("what’s connected", "connected", "Connected here"), ("what is connected", "connected", "Connected here"),
    ("show connections", "connected", "Connected here"), ("go to the connections", "connected", "Connected here"),
    ("today", "today", "today"), ("Today.", "today", "today"), ("show today", "today", "today"),
    ("my day", "today", "today"), ("what's on today?", "today", "today"), ("What do I have today?", "today", "today"),
    ("open my calendar", "today", "today"), ("calendar", "today", "today"), ("open the calendar", "today", "today"),
])
def test_the_words_for_messages_and_connections_open_their_cards(home, text, target, title):
    a = launcher.match(text, _apps(home))
    assert a is not None and (a.kind, a.target, a.verb, a.title) == ("messages", target, "open", title)
    assert launcher.match(text, _apps(home), busy=True) == a          # a turn running does not change it


@pytest.mark.parametrize("service, title", [("slack", "Slack"), ("linear", "Linear"), ("notion", "Notion"),
                                            ("jira", "Jira"), ("todoist", "Todoist"), ("clickup", "ClickUp")])
def test_connect_and_a_service_starts_its_setup(home, service, title):
    for text in (f"connect {service}", f"Connect {service.upper()}.", f"  connect   {service}  "):
        a = launcher.match(text, _apps(home))
        assert a is not None and (a.kind, a.target, a.verb, a.title) == ("connect", service, "open", title), text


@pytest.mark.parametrize("text", [
    "connect", "connect to wifi", "connect to slack", "connect slack to the launch channel", "connect the linear",
    "connect linear please", "connect nothing", "connect a service", "connect bluetooth", "connected to what",
    "what is connected to my wifi", "slack priya that i am late", "check slack", "my messages", "unread messages",
    "show me my messages", "what did i miss on twitter", "what did i miss yesterday", "message priya",
    "close messages", "hide slack", "quit connections", "slack!!!1", "!slack", "slack ☕", "connection",
    "reconnect slack", "disconnect slack", "disconnect",
])
def test_a_sentence_about_messages_or_connections_is_the_agents(home, text):
    a = launcher.match(text, _apps(home))
    assert a is None or a.kind not in ("messages", "connect"), text


@pytest.mark.parametrize("text, provider", [
    ("connect calendar", ""), ("Connect my calendar.", ""), ("connect a calendar", ""),
    ("connect google calendar", "google"), ("connect my Google calendar", "google"),
    ("connect outlook", "outlook"), ("connect outlook calendar", "outlook")])
def test_connect_calendar_starts_its_setup_on_the_service_it_names(home, text, provider):
    a = launcher.match(text, _apps(home))
    assert a is not None
    assert (a.kind, a.target, a.verb, a.title, a.tool) == ("connect", "calendar", "open", "your calendar", provider)


@pytest.mark.parametrize("text", [
    "what is on today in berlin", "today is my birthday", "my day off", "add a meeting to my calendar",
    "what do i have today after three", "calendar for october", "close today", "connect the calendar to my phone",
    "disconnect calendar", "what do i have tomorrow"])
def test_a_sentence_about_the_day_is_the_agents(home, text):
    a = launcher.match(text, _apps(home))
    assert a is None or a.kind not in ("messages", "connect"), text


def test_an_app_of_yours_called_calendar_opens_with_its_own_name_and_the_day_keeps_its_words(home):
    mine = [*_apps(home), apps.App("calendar", home / "Calendar.qml", "Calendar")]
    a = launcher.match("calendar", mine)
    assert (a.kind, a.target) == ("app", "calendar")
    assert launcher.match("today", mine).target == launcher.match("my calendar", mine).target == "today"


def _every_other_word():
    tables = [launcher.PANEL_WORDS, launcher.WIDGET_WORDS, launcher.CORE_COMMANDS, launcher.BRAIN_COMMANDS,
              launcher.UTILITY_COMMANDS, launcher.MAIL_WORDS, launcher.PROVIDER_WORDS, launcher.REST_TARGETS,
              launcher.MODEL_WORDS, launcher.PICTURE_PHRASES, launcher.WIDGET_QUESTIONS]
    words = {launcher.normalize(w) for table in tables for ws in table.values() for w in ws}
    words |= {launcher.normalize(w) for w in (*launcher.SIGNIN_WORDS, *launcher.SEND_WORDS, *launcher.WHY_WORDS)}
    words |= {p.name for p in apps.builtin_dir().iterdir() if p.is_dir()}
    return words


def test_no_word_for_messages_or_connections_is_another_words_or_a_built_in_apps():
    mine = {launcher.normalize(w) for ws in launcher.CONNECT_VIEWS.values() for w in ws}
    mine |= {f"{launcher.CONNECT_VERB} {service}" for service in launcher.SERVICES}
    assert mine and not mine & _every_other_word()
    assert len({launcher.normalize(w) for ws in launcher.CONNECT_VIEWS.values() for w in ws}) == sum(
        len(ws) for ws in launcher.CONNECT_VIEWS.values())            # and no word in both views


def test_a_planner_of_yours_opens_by_its_name_and_today_is_always_the_card():
    mine = [apps.App("my-day", Path("MyDay.qml"), "My Day"), apps.App("my-calendar", Path("MyCal.qml"), "My Calendar")]
    for typed, name in [("my day", "my-day"), ("open my day", "my-day"), ("My-Day", "my-day"),
                        ("my calendar", "my-calendar"), ("open my calendar", "my-calendar")]:
        found = launcher.match(typed, mine)
        assert (found.kind, found.target) == ("app", name), typed
    assert launcher.match("today", mine).target == launcher.match("what's on today", mine).target == "today"
    assert launcher.match("my day", []).target == "today"


def test_no_other_word_is_taken_for_one_of_them(home):
    for word in sorted(_every_other_word() - {launcher.CALENDAR}):      # "calendar" is the day's card on purpose
        a = launcher.match(word, [])
        assert a is None or a.kind not in ("messages", "connect"), word


def _app_from_before(title: str) -> None:
    """An app of yours that was made before these words were the pill's own: `apps.create` refuses the name now."""
    apps.create("Older", "import QtQuick\nItem {}\n")
    apps.own_dir("older").rename(apps.own_dir(apps.slug(title)))


@pytest.mark.parametrize("title", ["Slack", "Messages", "Connections", "Unread"])
def test_an_app_of_yours_with_such_a_name_does_not_stand_in_front_of_the_word(home, title):
    _app_from_before(title)
    app_list = apps.list_apps()
    a = launcher.match(title.lower(), app_list)
    assert a is not None and a.kind == "messages"
    assert launcher.match(f"open {title.lower()}", app_list).kind == "messages"
    assert [e["kind"] for e in launcher.entries(app_list) if e["name"] == title.lower()] in ([], ["command"])
    assert all(e["name"] != title.lower() or e["kind"] == "command" for e in launcher.entries(app_list))


def test_messages_and_connections_are_offered_for_tab_once_each_as_commands(home):
    _app_from_before("Messages")                                       # yours, with the word's own name
    entries = launcher.entries(apps.list_apps())
    for name, title in (("messages", "Messages"), ("connections", "Connections")):
        [e] = [e for e in entries if e["name"] == name]
        assert e == {"name": name, "title": title, "kind": "command", "words": [name]}
    # no name is offered twice, except Tips, which is both the desk's widget (its verbs) and the app's command (the
    # bare word): the pill takes the widget only after a verb and the command only without one
    assert len({(e["name"], e["kind"]) for e in entries}) == len(entries)
    assert sorted(e["kind"] for e in entries if e["name"] == "tips") == ["command", "widget"]
    assert len({e["name"] for e in entries if e["name"] != "tips"}) == len(entries) - 2


def test_the_line_says_what_the_connection_words_are_doing_and_what_went_wrong(home):
    doing, failed = launcher.Launcher.doing, launcher.Launcher.failed
    unread, connected = launcher.match("slack", []), launcher.match("connections", [])
    setup = launcher.match("connect linear", [])
    assert doing(unread) == "Looking at your messages" and doing(connected) == "Opening Connected here"
    assert doing(setup) == "Setting up Linear"
    assert failed(unread) == "Could not read your messages" and failed(connected) == "Could not open what is connected"
    assert failed(setup) == "Could not set up Linear"


def test_a_connection_word_is_not_run_by_the_launcher_but_left_for_agentd(home):
    """The cards and the setup are agentd's (the connection service is asked from there, never from a thread of the
    launcher's), so the launcher refuses to run one rather than doing something else."""
    lx = launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0))
    ok, text = lx.run(launcher.match("slack", []))
    assert ok is False and text


# -- lock, sleep, the password, Bluetooth, the screen's light and the power --

class Tools:
    """The commands these words run: what each was called with, and an answer for it (a number is an exit code)."""

    def __init__(self, **answers):
        self.answers, self.calls = answers, []

    def __call__(self, argv, **kw):
        self.calls.append(argv)
        answer = self.answers.get(argv[0].replace("-", "_"), 0)
        if answer is None:
            raise FileNotFoundError(argv[0])
        if callable(answer):
            answer = answer(argv)
        code, out, err = answer if isinstance(answer, tuple) else (answer, "", "")
        return subprocess.CompletedProcess(argv, code, stdout=out, stderr=err)


def _with(monkeypatch, missing=(), **answers):
    monkeypatch.setattr(launcher.shutil, "which", lambda b: None if b in missing else f"/usr/bin/{b}")
    tools = Tools(**answers)
    return launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0), runner=tools), tools


def _say(lx, text):
    return lx.run(launcher.match(text, []))


def test_lock_is_bombadil_locks_to_do_and_its_reason_is_the_answer(home, monkeypatch):
    lx, tools = _with(monkeypatch)
    assert _say(lx, "lock") == (True, "Locked.")
    assert tools.calls == [["bombadil-lock"]]
    no_password = 'Set a password first: type "set a password".'
    lx, _ = _with(monkeypatch, bombadil_lock=(3, no_password + "\n", ""))
    assert _say(lx, "lock") == (False, no_password)
    lx, _ = _with(monkeypatch, bombadil_lock=(4, "The screen cannot be locked: the program hyprlock is missing.\n", ""))
    assert _say(lx, "lock") == (False, "The screen cannot be locked: the program hyprlock is missing.")
    lx, _ = _with(monkeypatch, bombadil_lock=1)
    assert _say(lx, "lock") == (False, "The screen is not locked.")
    lx, _ = _with(monkeypatch, bombadil_lock=None)
    assert _say(lx, "lock") == (False, "Nothing can lock the screen yet: bombadil-lock is not installed.")


def test_the_sentence_that_sends_you_to_the_password_word_names_a_word_that_works():
    script = Path(__file__).resolve().parents[1] / "packaging/bombadil/root/usr/bin/bombadil-lock"
    assert 'type "set a password"' in script.read_text()
    assert launcher.match("set a password", []).kind == "password"


def test_sleep_is_now_and_says_when_it_did_not(home, monkeypatch):
    lx, tools = _with(monkeypatch)
    assert _say(lx, "go to sleep") == (True, "Going to sleep.")
    assert tools.calls == [["bombadil-sleep"]]
    lx, _ = _with(monkeypatch, bombadil_sleep=(1, "This computer did not go to sleep.\n", "Refused"))
    assert _say(lx, "sleep") == (False, "This computer did not go to sleep.")
    lx, _ = _with(monkeypatch, bombadil_sleep=None)
    assert _say(lx, "sleep")[0] is False


def test_an_app_called_sleep_opens_by_its_verb_and_performance_by_its_name(home):
    apps.create("Sleep", "import QtQuick\nItem {}\n")
    apps.create("Performance", "import QtQuick\nItem {}\n")
    assert launcher.match("sleep").kind == "sleep"          # as lock: it always means the same thing
    assert launcher.match("open sleep").kind == "app"
    assert launcher.match("performance").kind == "app"


def test_words_that_act_are_not_offered_for_tab_and_words_that_open_something_are():
    names = {e["name"] for e in launcher.entries([])}
    assert "bluetooth" in names
    assert not names & {"sleep", "lock", "password", "brightness_up", "brightness_down", "power_saver", "power_balanced",
                        "power_full", "wifi_on", "bluetooth_on"}


def test_every_new_word_has_words_for_the_line():
    for kind in ("sleep", "bluetooth", "password", "brightness_up", "brightness_down", "power_saver", "power_balanced",
                 "power_full", "wifi_on", "bluetooth_on"):
        action = launcher.Action(kind)
        assert launcher.Launcher.doing(action) != "On it", kind
        assert launcher.Launcher.failed(action) != "That did not work", kind
        assert callable(getattr(launcher.Launcher, f"_{kind}")), kind


# The password.

def _password_drawer(monkeypatch, home, encrypted=None):
    lx, spawned, _ = _drawer(monkeypatch, MappingHypr(after=0))
    record = home / "install.json"
    monkeypatch.setenv("BOMBADIL_INSTALL_RECORD", str(record))
    if encrypted is not None:
        record.write_text(json.dumps({"encrypted": encrypted}))
    return lx, spawned


def test_the_password_is_typed_into_passwd_and_nowhere_else(home, monkeypatch):
    lx, spawned = _password_drawer(monkeypatch, home, encrypted=False)
    assert _say(lx, "set a password") == (True, "Opened the password.")
    [argv] = spawned
    assert argv[3:5] == ["sh", "-c"] and "passwd" in argv[5] and "sudo" not in argv[5]
    assert "lock screen" in argv[7] and "disk" not in " ".join(argv)


def test_an_encrypted_disk_keeps_its_own_password_and_the_words_say_so(home, monkeypatch):
    lx, spawned = _password_drawer(monkeypatch, home, encrypted=True)
    keeps = "The disk keeps its own password, the one you type when the computer starts."
    assert _say(lx, "change my password") == (True, f"Opened the password. {keeps}")
    assert keeps in spawned[0][7]


def test_no_record_of_the_install_claims_nothing_about_the_disk(home, monkeypatch):
    for text in (None, "", "[]", "{not json"):
        lx, _ = _password_drawer(monkeypatch, home)
        if text is not None:
            (home / "install.json").write_text(text)
        assert _say(lx, "set a password") == (True, "Opened the password.")


def _run_passwd(tmp_path, results: list[int]) -> tuple[str, int]:
    """The drawer's script with a passwd that ends as told: (what it printed, how often it asked)."""
    asked = tmp_path / "asked"
    asked.write_text("")
    fake = tmp_path / "bin/passwd"
    fake.parent.mkdir(exist_ok=True)
    codes = " ".join(map(str, results))
    fake.write_text(f'#!/bin/sh\necho x >>{asked}\nset -- {codes}\nshift $(($(wc -l <{asked}) - 1))\nexit "$1"\n')
    fake.chmod(0o755)
    r = subprocess.run(["sh", "-c", launcher._PASSWD, "sh", "The words before.", "It is set."], input="\n", text=True,
                       capture_output=True, check=True, env={**os.environ, "PATH": f"{fake.parent}:{os.environ['PATH']}"})
    assert r.stderr == ""
    return r.stdout, len(asked.read_text().split())


def test_a_password_mistyped_once_is_asked_again(tmp_path):
    out, asked = _run_passwd(tmp_path, [10, 0])
    assert asked == 2
    assert out.startswith("The words before.\n") and "It is set." in out and "Press Enter" in out
    out, asked = _run_passwd(tmp_path, [10, 10, 10, 0])
    assert asked == 3 and "It is set." not in out


# Bluetooth.

def test_bluetooth_opens_its_settings_as_wifi_does(home, monkeypatch, tmp_path):
    monkeypatch.setenv("BOMBADIL_SYS", str(fake_sys.intel(tmp_path).root))
    lx, spawned, _ = _drawer(monkeypatch, MappingHypr(after=0))
    assert _say(lx, "bluetooth") == (True, "Opened Bluetooth.")
    assert spawned[0][-2:] == ["bluetui", "--ascii"]        # the image has no font with its icons
    lx, _, _ = _drawer(monkeypatch, MappingHypr(after=10 ** 6), foot=Foot(4242, exited=1))
    assert _say(lx, "bluetooth") == (False, "Bluetooth did not open: its service is not running.")
    lx, _ = _with(monkeypatch, missing=("bluetui",))
    assert _say(lx, "bluetooth") == (False, "Bluetooth settings need bluetui, which is not installed.")


def test_bluetooth_says_plainly_when_there_is_none_or_it_is_off(home, monkeypatch, tmp_path):
    lx, spawned, _ = _drawer(monkeypatch, MappingHypr(after=0))
    monkeypatch.setenv("BOMBADIL_SYS", str(fake_sys.vm(tmp_path / "vm").root))
    assert _say(lx, "bluetooth") == (True, "This computer has no Bluetooth.")
    s = fake_sys.intel(tmp_path / "laptop")
    s.rfkill("bluetooth", hard=1)
    monkeypatch.setenv("BOMBADIL_SYS", str(s.root))
    assert _say(lx, "bluetooth") == (False, "Bluetooth is switched off by a key or switch on the laptop.")
    assert spawned == []


# A radio that is off, and the Wi-Fi that has no driver.

def _radio_off(tmp_path, monkeypatch, kind, hard=0):
    s = fake_sys.intel(tmp_path)
    for old in (s.root / "class/rfkill").iterdir():
        old.unlink()
    s.rfkill(kind, soft=1, hard=hard)
    monkeypatch.setenv("BOMBADIL_SYS", str(s.root))
    return s


@pytest.mark.parametrize("word, kind, argv, opened", [
    ("wifi", "wlan", ["nmcli", "radio", "wifi", "on"], (True, "Opened Wi-Fi.")),
    ("bluetooth", "bluetooth", ["rfkill", "unblock", "bluetooth"], (True, "Opened Bluetooth."))])
def test_a_radio_that_is_off_names_the_words_that_switch_it_on_and_they_do(home, monkeypatch, tmp_path, word, kind,
                                                                          argv, opened):
    s = _radio_off(tmp_path, monkeypatch, kind)
    lx, spawned, ran = _drawer(monkeypatch, MappingHypr(after=0))
    ok, why = _say(lx, word)
    assert not ok and "is switched off: say “turn " in why and spawned == [] and ran == []

    def run(asked, **_kw):
        ran.append(asked)
        if asked == argv:
            (s.root / "class/rfkill/rfkill0/soft").write_text("0\n")
        return Ran(0 if asked == argv else 1)

    monkeypatch.setattr(lx, "_run", run)
    assert _say(lx, why.partition("“")[2].partition("”")[0]) == opened      # the very words, with nobody online to ask
    # Bluetooth opens bluetui in the drawer; Wi-Fi is the card above the pill (agentd), with no program of its own.
    assert ran[0] == argv and len(spawned) == (1 if word == "bluetooth" else 0)


def test_an_adapter_that_is_switched_off_comes_on_though_the_chip_inside_waits_for_its_driver(home, monkeypatch, tmp_path):
    s = fake_sys.macbook_bcm4360(tmp_path)
    s.wlan(s.usb("1-3", 0x0BDA, 0xC811, "802.11ac NIC", ((0xFF, 0xFF, 0xFF, "rtw_8821cu"),)) / "1-3:1.0", "wlan1")
    s.rfkill("wlan", soft=1)
    monkeypatch.setenv("BOMBADIL_SYS", str(s.root))
    lx, _, ran = _drawer(monkeypatch, MappingHypr(after=0))

    def run(asked, **_kw):
        ran.append(asked)
        (s.root / "class/rfkill/rfkill0/soft").write_text("0\n")
        return Ran(0)

    monkeypatch.setattr(lx, "_run", run)
    assert _say(lx, "turn wifi on") == (True, "Opened Wi-Fi.")
    assert ran[0] == ["nmcli", "radio", "wifi", "on"]


def test_a_radio_a_switch_holds_off_or_that_is_not_there_is_not_switched_on(home, monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "RADIO_WAIT", 60.0)       # and nobody waits for it
    _radio_off(tmp_path / "switch", monkeypatch, "wlan", hard=1)
    lx, tools = _with(monkeypatch)
    assert _say(lx, "turn wifi on") == (False, "The Wi-Fi is switched off by a key or switch on the laptop.")
    monkeypatch.setenv("BOMBADIL_SYS", str(fake_sys.vm(tmp_path / "vm").root))
    assert _say(lx, "turn bluetooth on") == (True, "This computer has no Bluetooth.")
    assert tools.calls == []


def test_a_chip_that_is_unplugged_while_it_is_off_gets_a_moment_to_come_back(home, monkeypatch, tmp_path):
    s = fake_sys.macbook_bcm4350(tmp_path)      # (its tree has no Bluetooth chip)
    s.rfkill("bluetooth", soft=1)
    monkeypatch.setenv("BOMBADIL_SYS", str(s.root))
    lx, spawned, _ = _drawer(monkeypatch, MappingHypr(after=0))

    def unblock(_argv, **_kw):
        (s.root / "class/rfkill/rfkill0/soft").write_text("0\n")
        return Ran(0)

    monkeypatch.setattr(lx, "_run", unblock)
    waits = []

    def moment(seconds):
        waits.append(seconds)
        if len(waits) == 3:
            s.bluetooth(0x0A5C, 0x21E6)

    monkeypatch.setattr(launcher.time, "sleep", moment)
    assert _say(lx, "turn bluetooth on") == (True, "Opened Bluetooth.")
    assert len(waits) == 3 and len(spawned) == 1


def test_a_radio_that_does_not_come_on_says_so(home, monkeypatch, tmp_path):
    monkeypatch.setattr(launcher, "RADIO_WAIT", 0.0)
    _radio_off(tmp_path, monkeypatch, "wlan")
    assert _say(_with(monkeypatch, nmcli=1)[0], "turn wifi on") == (False, "Could not turn the Wi-Fi on.")
    assert _say(_with(monkeypatch)[0], "turn wifi on") == (False, "The Wi-Fi is switched off: say “turn Wi-Fi on”.")


def test_wifi_that_cannot_work_says_why_and_not_an_empty_list(home, monkeypatch, tmp_path):
    lx, spawned, _ = _drawer(monkeypatch, MappingHypr(after=0))
    s = fake_sys.macbook_bcm4360(tmp_path / "mac").live()
    monkeypatch.setenv("BOMBADIL_SYS", str(s.root))
    assert _say(lx, "wifi") == (False, "The Wi-Fi needs its driver: say install.")
    assert spawned == []
    s.wlan(s.usb("1-3", 0x0BDA, 0xC811, "802.11ac NIC", ((0xFF, 0xFF, 0xFF, "rtw_8821cu"),)) / "1-3:1.0", "wlan1")
    assert _say(lx, "wifi") == (True, "Opened Wi-Fi.")      # an adapter in the USB port
    monkeypatch.setenv("BOMBADIL_SYS", str(fake_sys.vm(tmp_path / "vm").root))
    assert _say(lx, "network") == (True, "Opened Wi-Fi.")   # no Wi-Fi at all: the card says a cable is there
    assert spawned == []                                    # the card is the panel; nmtui only from its own button


def test_the_cards_wifi_settings_button_opens_nmtui_in_the_drawer(home, monkeypatch):
    lx, spawned, _ = _drawer(monkeypatch, MappingHypr(after=0))
    assert lx.wifi_terminal() == (True, "Opened the Wi-Fi settings.")
    assert spawned[-1][-1:] == ["nmtui"]
    monkeypatch.setattr(launcher.shutil, "which", lambda b: None if b == "nmtui" else f"/usr/bin/{b}")
    assert lx.wifi_terminal() == (False, "Wi-Fi settings need NetworkManager, which is not installed.")


@pytest.mark.parametrize("word, kind", [("settings", "settings"), ("quick settings", "settings"),
                                        ("display", "display"), ("screen settings", "display"), ("power", "power_settings"),
                                        ("sleep settings", "power_settings")])
def test_the_words_for_the_quick_settings_card(home, word, kind):
    assert launcher.match(word, []).kind == kind
    assert launcher.Launcher.doing(launcher.match(word, [])) != "On it"


# The screen's light.

def _light(tmp_path, now, most=1000, name="intel_backlight", kind="raw", s=None):
    s = s or fake_sys.Sys(tmp_path)
    s.cls("backlight", name, type=kind, max_brightness=most, brightness=now)
    return s


def test_brighter_and_dimmer_step_the_screens_light_and_never_to_zero(home, monkeypatch, tmp_path):
    s = _light(tmp_path, 500)
    monkeypatch.setenv("BOMBADIL_SYS", str(s.root))

    def step(argv):
        (s.root / "class/backlight/intel_backlight/brightness").write_text("600" if argv[-1].endswith("+") else "10")
        return 0

    lx, tools = _with(monkeypatch, brightnessctl=step)
    assert _say(lx, "brightness") == (True, "Brightness 76%.")
    assert _say(lx, "brighter") == (True, "Brightness 82%.")
    assert _say(lx, "dim the screen") == (True, "Brightness 1%.")
    assert tools.calls == [["brightnessctl", "-q", "-c", "backlight", "-d", "intel_backlight", "-e4", "-n10", "set", "5%+"],
                           ["brightnessctl", "-q", "-c", "backlight", "-d", "intel_backlight", "-e4", "-n10", "set", "5%-"]]


def test_the_light_is_the_one_the_brightness_keys_take_and_the_number_is_theirs(home, monkeypatch, tmp_path):
    """bombadil-key says how bright it is on the bar, and the pill in its line: one measure, one light."""
    s = _light(tmp_path, 9000, most=19393, name="amdgpu_bl1")
    _light(tmp_path, 1, most=15, name="acpi_video0", kind="firmware", s=s)
    monkeypatch.setenv("BOMBADIL_SYS", str(s.root))
    told, took = tmp_path / "told", tmp_path / "took"
    for name, does in (("quickshell", f'echo "$@" >>{told}'), ("brightnessctl", f'echo "$@" >>{took}')):
        fake = tmp_path / "bin" / name
        fake.parent.mkdir(exist_ok=True)
        fake.write_text(f"#!/bin/sh\n{does}\n")
        fake.chmod(0o755)
    key = Path(__file__).resolve().parents[1] / "packaging/bombadil/root/usr/bin/bombadil-key"
    env = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "XDG_RUNTIME_DIR": str(tmp_path)}
    light = s.root / "class/backlight/acpi_video0"
    for most, now in ((15, 7), (19393, 9000), (19393, 193), (255, 255), (7, 1), (96000, 48000), (1, 1)):
        (light / "max_brightness").write_text(f"{most}\n")
        (light / "brightness").write_text(f"{now}\n")
        subprocess.run(["bash", str(key), "brightness-up"], env=env, check=True, timeout=20)
        keys_say = told.read_text().splitlines()[-1].split()[-2]
        lx, tools = _with(monkeypatch)
        assert _say(lx, "brighter") == (True, f"Brightness {keys_say}%."), (most, now)
        assert " ".join(tools.calls[0][1:]) == took.read_text().splitlines()[-1]


def test_the_light_of_the_screen_that_is_on(home, monkeypatch, tmp_path):
    s = fake_sys.Sys(tmp_path)
    for name, enabled, now in (("card0-eDP-1", "disabled", 10), ("card1-eDP-2", "enabled", 1000)):
        screen = s.write(s.root / "devices" / name, enabled=enabled)
        s.cls("backlight", f"light{now}", screen, type="raw", max_brightness=1000, brightness=now)
    monkeypatch.setenv("BOMBADIL_SYS", str(s.root))
    assert _say(_with(monkeypatch)[0], "brightness") == (True, "Brightness 100%.")


def test_a_screen_without_a_light_of_its_own_and_a_change_that_fails(home, monkeypatch, tmp_path):
    monkeypatch.setenv("BOMBADIL_SYS", str(fake_sys.Sys(tmp_path / "desktop").root))
    lx, tools = _with(monkeypatch)
    assert _say(lx, "brightness") == (True, "This screen has no brightness control here.")
    assert _say(lx, "brighter") == (False, "This screen has no brightness control here.")
    assert tools.calls == []
    monkeypatch.setenv("BOMBADIL_SYS", str(_light(tmp_path / "laptop", 500).root))
    assert _say(_with(monkeypatch, brightnessctl=1)[0], "dimmer") == (False, "Could not change the brightness.")
    assert "brightnessctl" in _say(_with(monkeypatch, missing=("brightnessctl",))[0], "dimmer")[1]


# The power.

def test_the_power_words_set_the_profile(home, monkeypatch):
    lx, tools = _with(monkeypatch)
    assert _say(lx, "power saver") == (True, "The power is set to power saver.")
    assert _say(lx, "balanced") == (True, "The power is set to balanced.")
    assert _say(lx, "full power") == (True, "The power is set to full power.")
    assert [c[1:] for c in tools.calls] == [["set", "power-saver"], ["set", "balanced"], ["set", "performance"]]


def test_a_profile_this_computer_does_not_have(home, monkeypatch):
    # As powerprofilesctl says it: the choices are the profiles of this computer, and none when nothing answers.
    error = "powerprofilesctl set: error: argument profile: invalid choice: 'performance' (choose from {})\n"
    lx, _ = _with(monkeypatch, powerprofilesctl=(2, "", error.format("'power-saver', 'balanced'")))
    assert _say(lx, "performance") == (False, "This computer has no full power setting.")
    lx, _ = _with(monkeypatch, powerprofilesctl=(2, "", error.format("")))
    assert _say(lx, "performance") == (False, "Could not change the power: power-profiles-daemon does not answer.")
    lx, _ = _with(monkeypatch, missing=("powerprofilesctl",))
    assert _say(lx, "performance") == (False, "Power settings need power-profiles-daemon, which is not installed.")


def _bat(s, name="BAT0", **files):
    s.cls("power_supply", name, type="Battery", **files)
    return s


@pytest.mark.parametrize("files, said", [
    ({"capacity": 80, "status": "Discharging", "energy_now": 40_000_000, "energy_full": 50_000_000, "power_now": 12_000_000},
     "Battery 80%, about 3 h 20 min left."),
    ({"capacity": 80, "status": "Charging", "energy_now": 40_000_000, "energy_full": 50_000_000, "power_now": 40_000_000},
     "Battery 80%, charging, full in about 15 min."),
    ({"capacity": 50, "status": "Discharging", "charge_now": 2_000_000, "charge_full": 4_000_000, "current_now": 1_000_000},
     "Battery 50%, about 2 h left."),
    ({"capacity": 50, "status": "Discharging", "charge_now": 2_000_000, "charge_full": 4_000_000, "current_now": -500_000},
     "Battery 50%, about 4 h left."),
    ({"capacity": 97, "status": "Discharging", "energy_now": 48_000_000, "energy_full": 50_000_000, "power_now": 1},
     "Battery 97%."),                                    # just unplugged: no figure anybody would believe
    ({"capacity": 97, "status": "Discharging"}, "Battery 97%."),
    ({"capacity": 100, "status": "Full"}, "Battery 100%, full."),
    ({"capacity": 80, "status": "Not charging"}, "Battery 80%, plugged in."),
])
def test_the_battery_says_the_time_left_when_it_is_known(home, monkeypatch, tmp_path, files, said):
    monkeypatch.setenv("BOMBADIL_SYS", str(_bat(fake_sys.Sys(tmp_path), **files).root))
    assert _say(_with(monkeypatch, missing=("powerprofilesctl",))[0], "battery") == (True, said)


def test_the_battery_says_the_power_profile(home, monkeypatch, tmp_path):
    s = fake_sys.Sys(tmp_path)
    monkeypatch.setenv("BOMBADIL_SYS", str(s.root))
    lx, tools = _with(monkeypatch, powerprofilesctl=(0, "power-saver\n", ""))
    assert _say(lx, "battery") == (True, "No battery: this computer runs on mains power. The power is set to power saver.")
    _bat(s, capacity=42, status="Discharging")
    assert _say(lx, "battery") == (True, "Battery 42%. The power is set to power saver.")
    assert all(c == ["powerprofilesctl", "get"] for c in tools.calls)       # it reads, and changes nothing
    lx, _ = _with(monkeypatch, powerprofilesctl=1)
    assert _say(lx, "battery") == (True, "Battery 42%.")


def test_two_batteries_are_one_to_the_person_and_a_mouses_is_not_the_computers(home, monkeypatch, tmp_path):
    s = _bat(fake_sys.Sys(tmp_path), capacity=100, status="Not charging", energy_now=20_000_000, energy_full=20_000_000,
             power_now=0)
    _bat(s, "BAT1", capacity=50, status="Discharging", energy_now=20_000_000, energy_full=40_000_000, power_now=10_000_000)
    _bat(s, "hidpp_battery_0", capacity=5, status="Discharging", scope="Device")
    s.cls("power_supply", "BAT9", type="Mains", online=1)
    monkeypatch.setenv("BOMBADIL_SYS", str(s.root))
    lx, _ = _with(monkeypatch, missing=("powerprofilesctl",))
    assert _say(lx, "battery") == (True, "Battery 67%, about 4 h left.")


def test_a_battery_that_is_not_called_bat(home, monkeypatch, tmp_path):
    monkeypatch.setenv("BOMBADIL_SYS", str(_bat(fake_sys.Sys(tmp_path), "CMB1", capacity=55, status="Discharging").root))
    assert _say(_with(monkeypatch, missing=("powerprofilesctl",))[0], "battery") == (True, "Battery 55%.")


# -- words Bombadil made (words.toml) --

def _words(*rows):
    """Write words.toml by hand: (phrase, kind, name[, away]) rows, some of which add() would
    refuse (a name an app took later), because the launcher must cope with whatever is in the file."""
    text = "".join(
        f'[[word]]\nphrase = {json.dumps(r[0], ensure_ascii=False)}\n'
        f'opens = {{ kind = "{r[1]}", name = "{r[2]}" }}\naway = {"true" if len(r) > 3 and r[3] else "false"}\n\n'
        for r in rows)
    paths.words_file().parent.mkdir(parents=True, exist_ok=True)
    paths.words_file().write_text(text)
    words._cache = None


def test_a_word_opens_what_it_was_made_for(home):
    _words(("show me my passwords", "app", "passwords"), ("show my stuff", "panel", "files"))
    apps_ = _apps(home)
    a = launcher.match("show me my passwords", apps_)
    assert a == launcher.Action("app", "passwords", "open", "Passwords", word="show me my passwords")
    assert launcher.match("show my stuff", apps_) == launcher.Action("panel", "files", "open", "Files", word="show my stuff")
    assert launcher.match("passwords", apps_).word == "" and launcher.Action("app").word == ""


@pytest.mark.parametrize("text", [
    "show me my passwords", "Show Me My Passwords", "show me my passwords.", " SHOW  me   my passwords!! ",
    "show me my passwords?", "open show me my passwords", "launch show me my passwords",
    "go to show me my passwords",
])
def test_a_word_matches_its_phrase_exactly_and_after_an_opening_verb(home, text):
    _words(("show me my passwords", "app", "passwords"))
    a = launcher.match(text, _apps(home))
    assert a is not None and (a.kind, a.target, a.verb, a.word) == ("app", "passwords", "open", "show me my passwords")


@pytest.mark.parametrize("text", [
    "show me my passwords please", "show me my password", "please show me my passwords", "my passwords",
    "show me my passwords and my files", "show me my passwords, then lock", "show me my passwords\nmake it big",
    "close show me my passwords", "hide show me my passwords", "what do show me my passwords mean",
    "!show me my passwords", " !show me my passwords", "", "show me",
])
def test_a_word_is_never_a_guess(home, text):
    _words(("show me my passwords", "app", "passwords"))
    assert launcher.match(text, _apps(home)) is None


def test_a_word_in_another_script_matches_only_as_a_whole(home):
    _words(("мои пароли", "app", "passwords"), ("café", "app", "passwords"))
    apps_ = _apps(home)
    assert launcher.match("Мои пароли!", apps_).word == "мои пароли"
    assert launcher.match("open café", apps_).word == "café"
    for text in ("открой мои пароли", "¿мои пароли", "мои пароли и файлы", "мои пароли?!?x"):
        assert launcher.match(text, apps_) is None


def test_nothing_starting_with_a_bang_is_ever_a_word(home):
    _words(("ls", "app", "passwords"), ("list all", "app", "passwords"))
    apps_ = _apps(home)
    assert launcher.match("ls", apps_).word == "ls"
    for text in ("!ls", "! ls", "!list all", "  !ls"):
        assert launcher.match(text, apps_) is None


def test_a_word_never_beats_anything_the_machine_already_has(home):
    """Hand-written rows for every kind of name: each still means what it always meant."""
    apps_ = _apps(home)
    _words(("passwords", "app", "memory-viewer"), ("open passwords", "app", "memory-viewer"),
           ("browser", "app", "passwords"), ("chrome", "panel", "files"), ("the terminal", "app", "passwords"),
           ("undo", "app", "passwords"), ("stop it", "app", "passwords"), ("history", "panel", "files"),
           ("wifi", "app", "passwords"), ("sound", "panel", "files"), ("battery", "app", "passwords"),
           ("noticed", "app", "passwords"), ("hide noticed", "app", "passwords"),
           ("show noticed", "app", "passwords"), ("memory viewer", "app", "passwords"))
    want = {"passwords": ("app", "passwords"), "open passwords": ("app", "passwords"),
            "browser": ("panel", "browser"), "chrome": ("panel", "browser"), "the terminal": ("panel", "terminal"),
            "undo": ("undo", ""), "stop it": ("stop", ""), "history": ("history", ""), "wifi": ("wifi", ""),
            "sound": ("sound", ""), "battery": ("battery", ""), "noticed": ("noticed", "open"),
            "hide noticed": ("noticed", "hide"), "show noticed": ("noticed", "open"),
            "memory viewer": ("app", "memory-viewer")}
    for text, (kind, target) in want.items():
        a = launcher.match(text, apps_)
        assert (a.kind, a.target, a.word) == (kind, target, ""), text


def test_a_word_gives_way_to_an_app_made_later(home):
    _words(("notes", "app", "passwords"))
    a = launcher.match("notes", _apps(home))
    assert (a.target, a.word) == ("passwords", "notes")
    apps.create("Notes", "import QtQuick\nItem {}\n")
    a = launcher.match("notes")
    assert (a.target, a.word) == ("notes", "")


def test_a_word_whose_app_is_gone_or_which_is_put_away_matches_nothing(home):
    _words(("my ghost", "app", "ghost"), ("my panel", "panel", "chromium"), ("my passwords", "app", "passwords", True))
    apps_ = _apps(home)
    for text in ("my ghost", "open my ghost", "my panel", "my passwords", "show my passwords"):
        assert launcher.match(text, apps_) is None
    apps.create("Ghost", "import QtQuick\nItem {}\n")
    assert launcher.match("my ghost").target == "ghost"          # the app came back: so does the word
    words.bring_back("my passwords")
    assert launcher.match("my passwords", apps_).word == "my passwords"


def test_a_word_made_by_add_works_and_undoes(home):
    apps_ = _apps(home)
    assert launcher.match("show me my passwords", apps_) is None
    words.add("show me my passwords", {"kind": "app", "name": "passwords"}, group="g-1")
    assert launcher.match("show me my passwords", apps_).target == "passwords"
    words.put_away("show me my passwords")
    assert launcher.match("show me my passwords", apps_) is None
    words.bring_back("show me my passwords")
    words.remove("show me my passwords")
    assert launcher.match("show me my passwords", apps_) is None


def test_match_leaves_words_out_when_asked_and_means_says_what_is_taken(home):
    _words(("show me my passwords", "app", "passwords"))
    apps_ = _apps(home)
    assert launcher.match("show me my passwords", apps_, use_words=False) is None
    assert launcher.means("show me my passwords", apps_) == ""          # a word is not a name the machine has
    assert launcher.means("my reminders", apps_) == "a command"         # Autopilot answers it
    assert [launcher.means(t, apps_) for t in ("passwords", "Chrome", "undo", "noticed", "wifi", "!ls", "")] == [
        "an app", "a panel", "a command", "a command", "a utility word", "", ""]


def test_a_broken_words_file_costs_the_launcher_nothing(home, capsys):
    paths.words_file().parent.mkdir(parents=True)
    paths.words_file().write_text('[[word]\nphrase = "x')
    apps_ = _apps(home)
    assert launcher.match("what is using my memory", apps_) is None
    assert launcher.match("passwords", apps_).kind == "app" and launcher.match("undo", apps_).kind == "undo"
    assert capsys.readouterr().err.count("does not parse") == 1


def test_every_enter_reads_the_words_file_at_most_once_while_it_is_unchanged(home, monkeypatch):
    _words(("show me my passwords", "app", "passwords"))
    apps_ = _apps(home)
    parses = []
    real = tomllib.loads
    monkeypatch.setattr(words.tomllib, "loads", lambda text: parses.append(1) or real(text))
    for _ in range(50):
        assert launcher.match("what is eating my memory", apps_) is None
        assert launcher.match("show me my passwords", apps_) is not None
    assert len(parses) == 1


def test_a_word_runs_like_the_app_it_opens(home, monkeypatch):
    _words(("show me my passwords", "app", "passwords"))
    _apps(home)
    started = []
    monkeypatch.setattr(launcher, "_placement", lambda: None)
    monkeypatch.setattr(launcher, "_app_running", lambda name: False)
    monkeypatch.setattr(launcher.apps, "run", lambda name: started.append(name))
    lx = launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0))
    action = launcher.match("show me my passwords")
    assert lx.doing(action) == "Opening Passwords" and lx.failed(action) == "Could not open Passwords"
    assert lx.run(action) == (True, "Opened Passwords.") and started == ["passwords"]


# -- "noticed": the widget's name --

@pytest.mark.parametrize("text, verb", [
    ("noticed", "open"), ("Noticed", "open"), ("Noticed.", "open"), ("  noticed  ", "open"),
    ("open noticed", "open"), ("show noticed", "open"), ("Show Noticed!", "open"), ("launch noticed", "open"),
    ("open the noticed", "open"), ("hide noticed", "hide"), ("Hide Noticed", "hide"), ("put away noticed", "hide"),
])
def test_the_noticed_words(home, text, verb):
    a = launcher.match(text, _apps(home))
    # The verb rides in target too, so whichever the loop service reads is right.
    assert a == launcher.Action("noticed", verb, verb, "Noticed")


@pytest.mark.parametrize("text", [
    "noticed this", "what have you noticed", "noticed stuff", "is noticed open", "close noticed", "quit noticed",
    "hide noticed and show passwords", "show me noticed", "unnoticed", "not noticed", "¿noticed", "почему noticed",
    "!noticed", "!hide noticed", " !show noticed", "noticed 2", "hide everything noticed", "no ticed", "no-ticed",
])
def test_anything_else_with_noticed_in_it_goes_to_the_agent(home, text):
    assert launcher.match(text, _apps(home)) is None


def test_an_app_called_noticed_keeps_the_name(home):
    apps.create("Noticed", "import QtQuick\nItem {}\n")
    for text, verb in (("noticed", "open"), ("show noticed", "open"), ("hide noticed", "hide"),
                       ("close noticed", "close")):
        a = launcher.match(text)
        assert (a.kind, a.target, a.verb) == ("app", "noticed", verb), text
    assert [e["kind"] for e in launcher.entries() if e["name"] == "noticed"] == ["app"]


def test_noticed_is_a_name_tab_completes(home):
    (e,) = [e for e in launcher.entries(_apps(home)) if e["name"] == "noticed"]
    assert e == {"name": "noticed", "title": "Noticed", "kind": "command", "words": ["noticed"]}
    assert launcher.entries(_apps(home))[-1] == e


def test_noticed_has_its_own_sentences_and_is_not_run_by_the_launcher(home):
    lx = launcher.Launcher(hyprland=FakeHypr(), snaps=Snaps(0))
    opening, hiding = launcher.match("noticed", []), launcher.match("hide noticed", [])
    assert (lx.doing(opening), lx.doing(hiding)) == ("Opening Noticed", "Hiding Noticed")
    assert (lx.failed(opening), lx.failed(hiding)) == ("Could not open Noticed", "Could not hide Noticed")
    # agentd hands these to the loop service; if one gets here, nothing is running to do it.
    assert lx.run(opening) == (False, "Noticed is not running.")
    assert lx.run(hiding) == (False, "Noticed is not running.")


@pytest.mark.parametrize("title, name", [("Chat", "chat"), ("Conversation", "conversation")])
def test_an_app_of_yours_called_what_the_reading_panel_is_keeps_its_name(home, title, name):
    other = "conversation" if name == "chat" else "chat"
    assert launcher.match(name, []).kind == "chat"
    _app_from_before(title)                              # apps.create refuses the name now (apps.CLAIMED)
    app_list = apps.list_apps()
    for text, verb in ((name, "open"), (f"open {name}", "open"), (f"show the {name}", "open"), (f"close {name}", "close")):
        a = launcher.match(text, app_list)
        assert (a.kind, a.target, a.verb) == ("app", name, verb), text
    assert launcher.match(other, app_list).kind == "chat"              # the other word still opens the panel
    entries = launcher.entries(app_list)
    assert [e["kind"] for e in entries if e["name"] == name] == ["app"]


@pytest.mark.parametrize("text, kind, target", [
    ("use fable", "model", "fable"), ("switch to haiku", "model", "haiku"), ("use claude opus", "model", "opus"),
    ("back to sonnet", "model", "sonnet"), ("effort high", "effort", "high"), ("High effort!", "effort", "high"),
    ("set the effort to x-high", "effort", "xhigh"), ("extra high effort", "effort", "xhigh"),
    ("effort default", "effort", "default"), ("max effort", "effort", "max"),
    ("model", "modelcard", ""), ("which model?", "modelcard", ""), ("change model", "modelcard", ""),
    ("effort", "modelcard", ""),
])
def test_the_model_and_effort_words(text, kind, target):
    action = launcher.match(text, [])
    assert (action.kind, action.target) == (kind, target)


@pytest.mark.parametrize("text", ["haiku please", "fable please", "think harder", "use a high effort model",
                                  "which model is best for coding?", "model the data", "no effort"])
def test_a_sentence_about_models_or_effort_is_for_the_agent(text):
    assert launcher.match(text, []) is None


def test_an_app_called_model_still_opens(home):
    app = apps.App("model", paths.apps_dir() / "model", "Model")
    assert launcher.match("model", [app]).kind == "app"
    assert not [e for e in launcher.entries([app]) if e["name"] == "modelcard"]


def test_the_pill_completes_the_model_and_effort_words():
    entries = {e["name"]: e for e in launcher.entries([])}
    assert entries["model:opus"] == {"name": "model:opus", "title": "Use Opus", "kind": "command",
                                     "words": ["use opus"], "also": ["bombadil model opus"]}
    assert entries["effort:high"]["words"] == ["effort high"] and entries["effort:high"]["title"] == "High effort"
    assert entries["modelcard"]["words"] == ["model"]


# -- the words for the card of commands, and what a terminal calls them --

@pytest.mark.parametrize("text", ["?", " ? ", "commands", "Commands", "all commands", "what can I type?",
                                  "What can I say", "bombadil help", "bombadil commands", "bombadil commands?"])
def test_the_words_that_list_every_command(home, text):
    assert launcher.match(text, []).kind == "commands"


@pytest.mark.parametrize("text", ["??", "? why", "what commands does git have", "commands for ffmpeg",
                                  "bombadil", "bombadil restart", "bombadil shut down", "bombadil make me an app",
                                  "bombadil remote stop?", "bombadil is great", "bombadil ask hello",
                                  "bombadil remote?", "bombadil undo?", "bombadil redo?", "bombadil stop?",
                                  "bombadil signin?", "bombadil provider codex?", "bombadil model opus?"])
def test_only_those_spellings_are_the_launchers(home, text):
    assert launcher.match(text, []) is None


def test_bombadil_before_a_terminal_command_does_what_the_word_does(home):
    assert launcher.match("bombadil remote", []).kind == "remote"
    assert launcher.match("Bombadil remote status", []).kind == "remotestatus"
    assert launcher.match("bombadil undo", []).kind == "undo"
    from bombadil import dev
    assert launcher.match("bombadil dev list", [], dev.Dev()).kind == "sessions"


def test_an_app_of_yours_called_commands_opens_and_a_project_does_not(home):
    (home / "Projects" / "commands").mkdir(parents=True)
    from bombadil import dev
    assert launcher.match("commands", [], dev.Dev()).kind == "commands"
    apps.create("Commands", "import QtQuick\nItem {}\n")
    assert launcher.match("commands").kind == "app"
    assert launcher.match("?").kind == "commands"            # the "?" is never anyone's app


def test_tab_completes_commands_and_the_hint_knows_the_terminals_spellings(home):
    entries = launcher.entries([])
    mine = {e["name"]: e for e in entries}
    assert mine["commands"]["words"] == ["commands"]
    assert "bombadil commands" in mine["commands"]["also"] and "what can i type" in mine["commands"]["also"]
    spellings = [(a, e) for e in entries for a in e.get("also", [])]
    for spelled, entry in spellings:
        assert launcher.match(spelled, []) == launcher.match(entry["words"][0], []), spelled
    assert not any(w.startswith("bombadil") for e in entries for w in e["words"])   # Tab never completes to one


def test_the_line_says_what_the_command_words_do():
    for kind, doing in (("commands", "Listing the commands"), ("remotestatus", "Looking at remote control")):
        assert launcher.Launcher.doing(launcher.Action(kind)) == doing
