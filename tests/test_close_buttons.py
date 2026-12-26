"""The × on a window: which windows get one and where (shell/CloseTargets.js, run as the bar runs it), and that
the bar is wired to it (CloseButtons.qml needs Quickshell, so only its text is read)."""

import json
from pathlib import Path

import pytest

QtQml = pytest.importorskip("PySide6.QtQml")
from PySide6.QtCore import QCoreApplication

SHELL = Path(__file__).resolve().parent.parent / "shell"


@pytest.fixture(scope="module")
def targets():
    app = QCoreApplication.instance() or QCoreApplication([])
    engine = QtQml.QJSEngine()
    source = (SHELL / "CloseTargets.js").read_text().replace(".pragma library", "")
    assert not engine.evaluate(source, str(SHELL / "CloseTargets.js")).isError()

    def run(clients, monitors=None):
        value = engine.evaluate(f"JSON.stringify(targets({json.dumps(clients)}, {json.dumps(monitors or [MONITOR])}))")
        assert not value.isError(), value.toString()
        return json.loads(value.toString())

    run.engine = engine
    yield run
    del run.engine, app


@pytest.fixture(scope="module")
def tap(targets):
    engine = targets.engine

    def run(spot, now, last, asked_at):
        value = engine.evaluate(f"meant({json.dumps(spot)}, {now}, {json.dumps(last)}, {asked_at})")
        assert not value.isError(), value.toString()
        return value.toBool()

    return run


MONITOR = {"id": 0, "name": "DP-1", "x": 0, "y": 0, "activeWorkspace": {"id": 1},
           "specialWorkspace": {"name": ""}}


def window(address, cls="foot", at=(0, 0), size=(600, 400), *, monitor=0, workspace=1, name="1", floating=False,
           pinned=False, fullscreen=0, focus=1, hidden=False, mapped=True):
    return {"address": address, "class": cls, "at": list(at), "size": list(size), "monitor": monitor,
            "workspace": {"id": workspace, "name": name}, "floating": floating, "pinned": pinned,
            "fullscreen": fullscreen, "focusHistoryID": focus, "hidden": hidden, "mapped": mapped}


def addresses(found):
    return [t["address"] for t in found]


def test_each_terminal_gets_one_at_its_top_right(targets):
    found = targets([window("0x1", at=(10, 20), size=(620, 594)), window("0x2", at=(640, 20), size=(143, 290))])
    assert [(t["x"], t["y"]) for t in found] == [(10 + 620 - 42, 22), (640 + 143 - 42, 22)]
    assert found[0]["monitor"] == "DP-1" and found[0]["cls"] == "foot"


@pytest.mark.parametrize("cls,has", [
    ("foot", True), ("footclient", True), ("bombadil-terminal", True), ("bombadil-session-acme", True),
    ("bombadil-app-notes", False), ("org.gnome.Nautilus", False), ("bombadil-browser", False),
    ("bombadil-details", False), ("thunderbird", False), ("chrome-meet.example.com__-Default", False),
])
def test_only_windows_with_no_close_of_their_own(targets, cls, has):
    assert bool(targets([window("0x1", cls)])) is has


def test_a_window_elsewhere_hidden_or_too_small_has_none(targets):
    assert targets([window("0x1", workspace=2)]) == []
    assert targets([window("0x1", hidden=True)]) == []
    assert targets([window("0x1", mapped=False)]) == []
    assert targets([window("0x1", size=(30, 30))]) == []
    assert targets([window("0x1", monitor=1)]) == []


def test_a_drawer_takes_the_buttons_from_the_workspace_under_it(targets):
    monitor = {**MONITOR, "specialWorkspace": {"name": "special:terminal"}}
    under = window("0x1")
    drawer = window("0x2", "bombadil-terminal", workspace=-98, name="special:terminal")
    assert addresses(targets([under, drawer], [monitor])) == ["0x2"]


def test_a_pinned_window_covers_a_corner_in_a_drawer_too(targets):
    monitor = {**MONITOR, "specialWorkspace": {"name": "special:terminal"}}
    drawer = window("0x1", "bombadil-terminal", workspace=-98, name="special:terminal")
    corner = window("0x2", "bombadil-browser", at=(400, 0), size=(300, 300), floating=True, pinned=True)
    assert targets([drawer, corner], [monitor]) == []
    assert addresses(targets([drawer, {**corner, "at": [0, 300]}], [monitor])) == ["0x1"]
    assert addresses(targets([drawer, {**corner, "pinned": False}], [monitor])) == ["0x1"]


def test_a_floating_window_on_top_takes_the_corner(targets):
    under = window("0x1", at=(0, 0), size=(600, 400))
    over = window("0x2", "org.gnome.Nautilus", at=(400, 0), size=(300, 300), floating=True)
    assert targets([under, over]) == []
    elsewhere = window("0x3", "org.gnome.Nautilus", at=(0, 200), size=(100, 100), floating=True)
    assert addresses(targets([under, elsewhere])) == ["0x1"]
    # Between two floating windows the one used last is on top.
    first = window("0x4", at=(0, 0), size=(400, 400), floating=True, focus=0)
    second = window("0x5", at=(200, 0), size=(400, 400), floating=True, focus=1)
    assert addresses(targets([first, second])) == ["0x4", "0x5"]
    assert addresses(targets([{**first, "focusHistoryID": 1}, {**second, "focusHistoryID": 0}])) == ["0x5"]


def test_full_screen_has_none_and_maximized_keeps_only_its_own(targets):
    assert targets([window("0x1", fullscreen=2), window("0x2")]) == []
    assert addresses(targets([window("0x1", fullscreen=1), window("0x2")])) == ["0x1"]


def test_the_second_screen_is_placed_from_its_own_corner(targets):
    monitors = [MONITOR, {**MONITOR, "id": 1, "name": "HDMI-A-1", "x": 1280, "y": 0, "activeWorkspace": {"id": 2}}]
    found = targets([window("0x2", at=(1280, 0), monitor=1, workspace=2, name="2")], monitors)
    assert [(t["monitor"], t["x"]) for t in found] == [("HDMI-A-1", 600 - 42)]


def test_a_tap_is_not_an_answer_to_a_question_nobody_has_read(tap):
    first = {"address": "0x1", "monitor": "DP-1", "x": 558, "y": 2}
    none = {"address": "", "monitor": "", "x": 0, "y": 0, "at": 0}
    assert tap(first, 1000, none, 0)
    tapped = {**first, "at": 1000}
    assert tap(first, 1200, tapped, 0)                      # it has not asked: the same × may be tapped again
    assert not tap(first, 1500, tapped, 1200)               # asked 300 ms ago: a double tap, not an answer
    assert tap(first, 1900, tapped, 1200)


def test_a_double_tap_does_not_close_the_window_that_slid_into_place(tap):
    last = {"address": "0x1", "monitor": "DP-1", "x": 558, "y": 2, "at": 1000}
    slid = {"address": "0x2", "monitor": "DP-1", "x": 560, "y": 2}
    assert not tap(slid, 1300, last, 0)
    assert tap(slid, 1700, last, 0)
    assert tap({**slid, "x": 1200}, 1300, last, 0)          # another window's own ×, somewhere else
    assert tap({**slid, "monitor": "HDMI-A-1"}, 1300, last, 0)


def test_without_agentd_no_terminal_has_one(targets):
    spots = [{"address": "0x1", "cls": "foot"}, {"address": "0x2", "cls": "bombadil-session-acme"}]
    for connected, expected in ((True, ["0x1", "0x2"]), (False, ["0x2"])):
        value = targets.engine.evaluate(f"JSON.stringify(offered({json.dumps(spots)}, {json.dumps(connected)}))")
        assert not value.isError(), value.toString()
        assert addresses(json.loads(value.toString())) == expected


def test_none_shows_through_the_reading_panel(targets):
    spots = [{"address": "0x1", "monitor": "DP-1", "x": 100}, {"address": "0x2", "monitor": "DP-1", "x": 700},
             {"address": "0x3", "monitor": "HDMI-1", "x": 700}]
    for panel, expected in ((None, ["0x1", "0x2", "0x3"]), ({"screen": "DP-1", "left": 480}, ["0x1", "0x3"])):
        value = targets.engine.evaluate(f"JSON.stringify(uncovered({json.dumps(spots)}, {json.dumps(panel)}))")
        assert not value.isError(), value.toString()
        assert addresses(json.loads(value.toString())) == expected


def test_the_bar_has_the_buttons_and_gives_them_the_answers():
    shell = (SHELL / "shell.qml").read_text()
    assert "CloseButtons {" in shell and "onOutgoing: msg => root.write(msg)" in shell
    assert "closeButtons.handle(ev)" in shell
    assert "panel: reader.item" in shell
    buttons = (SHELL / "CloseButtons.qml").read_text()
    # A bare address would be ignored by Hyprland, which would then close the focused window.
    assert "hl.dsp.window.close({ window = \"address:' + address + '\" })" in buttons
    assert '"close_window"' in buttons
    # The rules tested above are the ones the bar uses.
    assert "Targets.offered(list, connected)" in buttons and "Targets.uncovered(" in buttons and "Targets.meant(spot, now, lastTap" in buttons
    # A window Hyprland closed stays off the list, whatever Quickshell's still says of it.
    assert 'event.name === "closewindow"' in buttons and "!gone[c.address]" in buttons
