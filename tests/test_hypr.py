import json
import os
import re
from pathlib import Path

import pytest

from bombadil import browser, hypr


@pytest.fixture(autouse=True)
def _isolated(home):
    """Nothing here may reach a real compositor (HYPRLAND_INSTANCE_SIGNATURE is cleared) or write
    the real runtime dir, where the slots handed out are kept."""


def _monitor(w=1600, h=900, reserved=(0, 0, 0, 64), scale=1, x=0, y=0, transform=0):
    return {"name": "DP-1", "focused": True, "width": w, "height": h, "scale": scale, "x": x, "y": y,
            "transform": transform, "reserved": list(reserved)}


def test_app_slots_start_centered_above_the_bar_and_step_down_and_right():
    assert hypr.app_slots(_monitor(1920, 1080)) == [(690, 178), (738, 226), (786, 274)]


def test_the_step_shows_the_heading_of_the_card_it_covers():
    # A card's title sits about 30 px under its top edge; the next card's edge must pass below it.
    steps = {b[1] - a[1] for slots in (hypr.app_slots(_monitor(1920, 1080)), hypr.app_slots(_monitor()))
             for a, b in zip(slots, slots[1:])}
    assert min(steps) >= 44


def test_a_short_screen_starts_the_cascade_above_center_before_the_steps_shrink():
    slots = hypr.app_slots(_monitor())   # 1600x900: 88 px of room, a full cascade needs 96
    assert slots == [(522, 80), (570, 128), (618, 176)]
    assert slots[-1][1] + 660 == 900 - 64


def test_the_steps_shrink_so_the_last_card_stays_above_the_bar():
    slots = hypr.app_slots(_monitor(1280, 800))
    assert slots[0] == (332, 0)
    assert slots[-1][1] + 660 <= 800 - 64
    assert slots[0] != slots[1] != slots[2]


def test_a_card_as_tall_as_the_room_has_one_slot_at_the_top():
    slots = hypr.app_slots(_monitor(1366, 700))
    assert slots == [(413, 0)] * 3


def test_app_slots_follow_scale_and_rotation():
    assert hypr.app_slots(_monitor(3200, 1800, scale=2)) == hypr.app_slots(_monitor(1600, 900))
    assert hypr.app_slots(_monitor(900, 1600, transform=1, reserved=(0, 0, 0, 64))) == hypr.app_slots(_monitor(1600, 900))


class Ipc(hypr.Hyprland):
    """Hyprland's IPC, answering from lists."""
    available = True

    def __init__(self, clients=(), monitors=None, reply="ok"):
        self._clients = list(clients)
        self._monitors = monitors if monitors is not None else [_monitor(1920, 1080)]
        self.reply = reply
        self.sent = []

    def request(self, command):
        self.sent.append(command)
        if command == "j/monitors":
            return json.dumps(self._monitors)
        if command == "j/clients":
            return json.dumps(self._clients)
        return self.reply


def _card(slot, name="passwords", floating=True):
    return {"class": f"bombadil-app-{name}", "floating": floating, "at": list(slot)}


def _rule(h):
    return [c for c in h.sent if c.startswith("eval ")]


def test_the_first_app_opens_centered_through_a_rule_named_for_it():
    h = Ipc()
    assert h.place_app("passwords") == "passwords opens at 690,178"
    assert _rule(h) == ['eval hl.window_rule({ name = "bombadil-app-passwords", '
                        'match = { class = "^(bombadil-app-passwords)$" }, move = { 690, 178 } })']


def test_the_next_app_takes_the_next_free_slot():
    h = Ipc(clients=[_card((690, 178))])
    assert h.place_app("memory-viewer") == "memory-viewer opens at 738,226"
    h = Ipc(clients=[_card((690, 178)), _card((738, 226), "memory-viewer")])
    assert h.place_app("smoke-test") == "smoke-test opens at 786,274"


def test_a_slot_freed_by_closing_an_app_is_used_again():
    h = Ipc(clients=[_card((738, 226), "memory-viewer")])
    assert h.place_app("notes") == "notes opens at 690,178"


def test_with_every_slot_taken_it_cycles_by_count():
    slots = hypr.app_slots(_monitor(1920, 1080))
    h = Ipc(clients=[_card(s, f"a{i}") for i, s in enumerate(slots)] + [_card((1, 1), "a9")])
    assert h.place_app("new") == f"new opens at {slots[4 % 3][0]},{slots[4 % 3][1]}"


def test_other_windows_and_tiled_apps_do_not_take_a_slot():
    h = Ipc(clients=[{"class": "foot", "floating": True, "at": [690, 178]}, _card((690, 178), floating=False)])
    assert h.place_app("passwords") == "passwords opens at 690,178"


def test_slots_are_in_the_focused_monitors_own_coordinates():
    second = _monitor(1920, 1080, x=1920)
    first = {**_monitor(1920, 1080), "focused": False}
    h = Ipc(clients=[_card((1920 + 690, 178))], monitors=[first, second])
    assert h.place_app("notes") == "notes opens at 738,226"


def test_it_never_raises_and_says_why_it_did_not_pick():
    assert hypr.Hyprland().place_app("passwords") == ""   # no Hyprland here
    assert "no spot picked" in Ipc(reply="error: bad").place_app("passwords")

    class Down(Ipc):
        def request(self, command):
            raise RuntimeError("Hyprland is not running")
    assert "no spot picked" in Down().place_app("passwords")
    assert "no spot picked" in Ipc(monitors=[]).place_app("passwords")


@pytest.mark.parametrize("name", ['a"b', "a b", "", "-x", "a\n"])
def test_a_name_that_is_not_an_app_name_never_reaches_lua(name):
    h = Ipc()
    assert h.place_app(name) == "" and h.sent == []


def test_two_apps_opened_a_moment_apart_do_not_share_a_slot():
    # A window takes seconds to map, so the second open sees no window of the first.
    h = Ipc()
    assert h.place_app("passwords") == "passwords opens at 690,178"
    assert h.place_app("memory-monitor") == "memory-monitor opens at 738,226"
    assert h.place_app("notes") == "notes opens at 786,274"


def test_the_same_app_asking_again_keeps_its_own_slot():
    h = Ipc()
    assert h.place_app("passwords") == h.place_app("passwords") == "passwords opens at 690,178"


def test_a_slot_handed_out_is_the_windows_once_it_maps_and_free_again_when_it_never_does(monkeypatch):
    import time
    from types import SimpleNamespace
    now = [1000.0]
    monkeypatch.setattr(hypr, "time", SimpleNamespace(time=lambda: now[0], sleep=time.sleep))
    h = Ipc()
    h.place_app("passwords")
    # Its window mapped where it was told: one slot taken, not counted twice.
    h._clients = [_card((690, 178))]
    assert h.place_app("memory-monitor") == "memory-monitor opens at 738,226"
    # memory-monitor never mapped: ten seconds later its slot is free again.
    now[0] += hypr.PENDING_SECS + 1
    assert h.place_app("notes") == "notes opens at 738,226"


def test_a_spot_that_was_not_set_is_not_held():
    h = Ipc(reply="error: bad")
    assert "no spot picked" in h.place_app("passwords")
    h.reply = "ok"
    assert h.place_app("memory-monitor") == "memory-monitor opens at 690,178"


def test_a_broken_placements_file_is_ignored(home):
    (home / "run").mkdir(parents=True, exist_ok=True)
    (home / "run" / "app-placements.json").write_text('[{"name": 3}, "x", {"name": "a", "t": "now", "at": []}]')
    assert Ipc().place_app("passwords") == "passwords opens at 690,178"


def test_the_browser_panel_does_not_offer_to_restore_pages_after_a_kill():
    from bombadil import browser
    assert "--hide-crash-restore-bubble" in browser.command()
    assert "--hide-crash-restore-bubble" in hypr.panel_command("browser")


class Terminals(Ipc):
    """Ipc that remembers the dispatchers, and a drawer showing on the focused monitor."""

    def __init__(self, showing="", **kw):
        super().__init__(monitors=[dict(_monitor(), specialWorkspace={"name": showing, "id": -98})], **kw)
        self.dispatched = []

    def dispatch(self, lua):
        self.dispatched.append(lua)
        return ""


def _spawned():
    calls = []

    def spawn(cmd, **kw):
        calls.append((cmd, kw))
    return calls, spawn


def test_a_terminal_opens_on_the_desktop_when_no_drawer_shows():
    calls, spawn = _spawned()
    h = Terminals()
    assert h.open_terminal(spawn) == "terminal opened"
    assert calls[0][0] == ["foot"] and calls[0][1]["start_new_session"] is True
    assert h.dispatched == []


@pytest.mark.parametrize("drawer", ["details", "files", "browser", "passwords"])
def test_a_drawer_that_shows_is_put_away_before_the_terminal_opens(drawer):
    calls, spawn = _spawned()
    h = Terminals(showing=f"special:{drawer}")
    assert h.open_terminal(spawn) == f"terminal opened, {drawer} put away"
    assert h.dispatched == [f'hl.dsp.workspace.toggle_special("{drawer}")']
    assert [c[0] for c in calls] == [["foot"]]


def test_the_terminal_does_not_carry_hyprlands_workspace_token(monkeypatch):
    # The Super+Return bind starts `bombadil terminal` with HL_INITIAL_WORKSPACE_TOKEN set to the drawer that
    # showed when the keys went down; a window started with it opens there for a few seconds, whatever was
    # put away since (seen in the VM: the drawer gone, the terminal on special:browser).
    monkeypatch.setenv("HL_INITIAL_WORKSPACE_TOKEN", "a-made-up-token")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    calls, spawn = _spawned()
    Terminals(showing="special:browser").open_terminal(spawn)
    env = calls[0][1]["env"]
    assert "HL_INITIAL_WORKSPACE_TOKEN" not in env
    assert env["WAYLAND_DISPLAY"] == "wayland-1"
    assert hypr.os.environ["HL_INITIAL_WORKSPACE_TOKEN"]    # the process's own environment is left alone


def test_the_terminal_drawer_is_left_showing_for_the_terminal_that_opens_in_it():
    calls, spawn = _spawned()
    h = Terminals(showing="special:terminal")
    assert h.open_terminal(spawn) == "terminal opened" and h.dispatched == []


def test_a_terminal_opens_whatever_goes_wrong_with_the_drawer():
    class Hung(Terminals):
        def request(self, command, timeout=10):
            raise TimeoutError("did not answer")

    class Refuses(Terminals):
        def dispatch(self, lua):
            raise RuntimeError("hyprctl dispatch: no")

    for h in (Hung(), Refuses(showing="special:details")):
        calls, spawn = _spawned()
        assert h.open_terminal(spawn).startswith("terminal opened, could not tell which drawer shows")
        assert [c[0] for c in calls] == [["foot"]]


def test_without_hyprland_the_terminal_still_opens():
    calls, spawn = _spawned()
    hypr.Hyprland().open_terminal(spawn)    # no HYPRLAND_INSTANCE_SIGNATURE in the test
    assert [c[0] for c in calls] == [["foot"]]


def test_a_calls_window_floats_on_the_desktop_and_the_panels_rules_leave_it_alone():
    lua = (Path(__file__).resolve().parents[1] / "share" / "hypr" / "bombadil.lua").read_text()
    rules = {re.search(r'name = "([^"]+)"', rule).group(1): rule
             for rule in re.findall(r"hl\.window_rule\(\{.*?\}\)", lua, re.DOTALL)}
    call = rules["bombadil-calls"]
    assert "float = true" in call and "center = true" in call and "size = " in call and "workspace" not in call
    opened = [browser.app_class(url) for url in (
        "https://meet.google.com/abc-defg-hij", "https://acme.zoom.us/j/9123456789?pwd=x",
        "https://meet.jit.si/Acme.v2", "https://teams.microsoft.com/l/meetup-join/19%3ameeting_YWJj%40thread.v2/0")]
    named = {name: re.compile(m.group(1)) for name, r in rules.items() if (m := re.search(r'class = "([^"]+)"', r))}
    for window in opened:
        assert [name for name, matches in named.items() if matches.search(window)] == ["bombadil-calls"], window
    for window in ("bombadil-browser", "bombadil-session-1", "bombadil-app-notes", "bombadil-terminal"):
        assert not named["bombadil-calls"].search(window)


PANEL_TITLES = ["Untitled - Chromium", "New Tab - Chromium", "Neuer Tab\u00a0– Chromium", "Nova guia: Chromium",
                "Nouvel onglet\u00a0– Chromium", "\u200fصفحة \"x\": إصدار Chromium", "„Naujas skirtukas“ – „Chromium“"]
PAGE_TITLES = ["Meet - abc-defg-hij", "localhost_/abc-defg-hij", "Design review | Microsoft Teams",
               "Chromium bugs, weekly"]


def test_a_browser_window_goes_to_the_panel_and_a_pages_floating_window_stays_with_the_call():
    lua = (Path(__file__).resolve().parents[1] / "share" / "hypr" / "bombadil.lua").read_text()
    rules = [rule for rule in re.findall(r"hl\.window_rule\(\{.*?\}\)", lua, re.DOTALL)
             if "^(bombadil-browser)$" in rule]

    def applied(title):     # as Hyprland matches: the whole title, and "negative:" turns a pattern round
        out = []
        for rule in rules:
            pattern = re.search(r'title = "([^"]+)"', rule).group(1)
            if bool(re.fullmatch(pattern.removeprefix("negative:"), title)) != pattern.startswith("negative:"):
                out.append(rule)
        assert len(out) == 1, title
        return out[0]

    for title in PANEL_TITLES:
        assert 'workspace = "special:browser silent"' in applied(title) and hypr.BROWSER_TITLE.fullmatch(title)
    for title in PAGE_TITLES:
        rule = applied(title)
        assert "float = true" in rule and "pin = true" in rule and "workspace" not in rule
        assert not hypr.BROWSER_TITLE.fullmatch(title)


@pytest.fixture
def started(monkeypatch):
    """What `panel` starts. Chromium runs already: a call was started with it."""
    commands = []
    monkeypatch.setattr(hypr, "_launching", lambda cmd: True)
    monkeypatch.setattr(hypr.shutil, "which", lambda name: name)
    monkeypatch.setattr(hypr.subprocess, "Popen", lambda cmd, **kw: commands.append(cmd))
    monkeypatch.setattr(hypr.Hyprland, "dispatch", lambda self, lua: "")
    return commands


CALL = {"class": "chrome-meet.google.com__abc-defg-hij-Default", "workspace": {"name": "1"}}


def test_the_browser_panel_opens_when_only_a_call_is_up_and_waits_when_chromium_is_still_starting(started):
    Ipc(clients=[CALL]).panel("browser", wait=0)
    assert started == [hypr.panel_command("browser")]
    started.clear()
    Ipc().panel("browser", wait=0)                                       # no window at all: it is on its way
    assert started == []


def test_the_browser_panel_only_waits_for_the_window_of_a_page_that_was_opened_during_a_call(started, monkeypatch):
    h = Ipc(clients=[CALL])
    monkeypatch.setattr(hypr.time, "sleep", lambda seconds: h._clients.append(
        {"class": "bombadil-browser", "title": "Example - Chromium", "workspace": {"name": "special:browser"}}))
    assert h.panel("browser", launch=False) == "panel browser shown" and started == []
    monkeypatch.setattr(hypr.shutil, "which", lambda name: None)         # and does not ask what it would start
    assert "still starting" in Ipc(clients=[CALL]).panel("browser", wait=0, launch=False) and started == []


@pytest.mark.parametrize("title", PAGE_TITLES)
def test_a_pages_floating_window_in_the_browser_panel_is_not_the_browser(started, title):
    small = {"class": "bombadil-browser", "title": title, "workspace": {"name": "special:browser"}}
    Ipc(clients=[CALL, small]).panel("browser", wait=0)
    assert started == [hypr.panel_command("browser")]


@pytest.mark.parametrize("title", [*PANEL_TITLES, "", None])
def test_a_window_of_the_browser_in_its_panel_is_enough(started, title):
    window = {"class": "bombadil-browser", "title": title, "workspace": {"name": "special:browser"}}
    assert Ipc(clients=[CALL, window]).panel("browser", wait=0) == "panel browser shown" and started == []


def _instance(base, name, pid, display="wayland-1"):
    folder = base / "hypr" / name
    folder.mkdir(parents=True)
    (folder / "hyprland.lock").write_text(f"{pid}\n{display}\n")
    (folder / ".socket.sock").write_text("")
    return folder


def test_after_a_crash_the_hyprland_that_came_back_is_the_one_talked_to(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "gone")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-1")
    _instance(tmp_path, "gone", 999999999)   # killed: its folder and socket are left behind
    _instance(tmp_path, "older", 999999998)
    # Nothing runs yet: the name this process was started with stands.
    assert hypr._socket_path() == tmp_path / "hypr/gone/.socket.sock"
    assert os.environ["HYPRLAND_INSTANCE_SIGNATURE"] == "gone"
    _instance(tmp_path, "back", os.getpid(), "wayland-2")
    assert hypr._socket_path() == tmp_path / "hypr/back/.socket.sock"
    # What is started from here on gets the new names, the AI's turns among them.
    assert os.environ["HYPRLAND_INSTANCE_SIGNATURE"] == "back" and os.environ["WAYLAND_DISPLAY"] == "wayland-2"
    assert hypr.events_path() == tmp_path / "hypr/back/.socket2.sock"


def test_a_hyprland_that_is_there_is_not_looked_past(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setenv("HYPRLAND_INSTANCE_SIGNATURE", "mine")
    _instance(tmp_path, "mine", os.getpid())
    _instance(tmp_path, "nested", os.getpid(), "wayland-5")
    assert hypr._socket_path() == tmp_path / "hypr/mine/.socket.sock"
