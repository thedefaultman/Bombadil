"""The level a key changed (the sound, the screen's light), drawn over the line above the pill for a moment, offscreen.

LevelState and StatusLine are plain Qt Quick, so they load here without a compositor; shell.qml only hands them what
`bombadil-key` says through the IPC target "level". Set BOMBADIL_SCREENS=<dir> to save a picture of each state.
"""

import json
import os
import re
import time
from pathlib import Path

import pytest
import test_pill_qml
from qml_theme import THEME
from test_pill_qml import Bar

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
QtCore = pytest.importorskip("PySide6.QtCore", exc_type=ImportError)
QtGui = pytest.importorskip("PySide6.QtGui", exc_type=ImportError)
QtTest = pytest.importorskip("PySide6.QtTest", exc_type=ImportError)

ROOT = Path(__file__).resolve().parents[1]
SHELL = ROOT / "shell"
KEY = ROOT / "packaging" / "bombadil" / "root" / "usr" / "bin" / "bombadil-key"

# The pill's window, with the level on its first screen only, as shell.qml binds it.
HARNESS = test_pill_qml.HARNESS.replace(
    "    // A delegate, like the bar's PanelWindow",
    "    LevelState { id: levelState; objectName: \"level\" }\n    // A delegate, like the bar's PanelWindow").replace(
    'StatusLine { objectName: "statusLine"; pill: pillState; Layout.fillWidth: true }',
    'StatusLine { objectName: "statusLine"; pill: pillState; level: levelState; Layout.fillWidth: true\n'
    '                levelHere: levelState.screen === "" || levelState.screen === "S" + index }')


@pytest.fixture(scope="module")
def app():
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


class LevelBar(Bar):
    def level(self, kind, value=0, muted=False, screen="", pump=0.05):
        QtCore.QMetaObject.invokeMethod(
            self.win.findChild(QtCore.QObject, "level"), "show", QtCore.Qt.DirectConnection,
            *[QtCore.Q_ARG("QVariant", a) for a in (kind, value, muted, screen)])
        self.pump(pump)

    @property
    def state(self):
        return self.win.findChild(QtCore.QObject, "level")

    def content(self):
        """The line's own words (a level hides them by their row's opacity)."""
        it = self.item("line")
        while it.parentItem() is not self.item("statusLine"):
            it = it.parentItem()
        return it

    def rest(self):
        """Until the level is over (its own timer), whatever else goes on."""
        end = time.monotonic() + 8
        while self.state.property("on"):
            assert time.monotonic() < end, "the level never went"
            self.pump(0.05)
        self.pump(0.4)


@pytest.fixture
def bar(app, tmp_path, monkeypatch):
    monkeypatch.setattr(test_pill_qml, "HARNESS", HARNESS)
    b = LevelBar(app, tmp_path)
    b.send(type="status", busy=False, provider="claude", queue=[])
    yield b
    b.win.close()
    b.engine.deleteLater()
    b.pump()


def line_is_there(bar):
    return bar.item("statusLine").isVisible() and bar.item("statusLine").property("opacity") > 0


def test_the_harness_really_has_the_level(bar):
    assert "LevelState {" in HARNESS and "level: levelState" in HARNESS and bar.state is not None


def test_a_level_shows_its_word_percent_and_a_meter_as_long_as_the_value(bar):
    assert not line_is_there(bar)
    bar.level("volume", 45, pump=0.4)
    assert line_is_there(bar) and bar.shown("levelRow")
    assert bar.text("levelWords") == "Volume" and bar.text("levelPercent") == "45%"
    meter, fill = bar.item("levelMeter"), bar.item("levelFill")
    assert fill.width() == pytest.approx(meter.width() * 0.45, abs=1) and 100 < meter.width() <= 200
    assert fill.property("color").name() == THEME["accent"]
    bar.snap("level-1-volume")
    left = meter.x()
    bar.level("brightness", 100, pump=0.4)
    assert meter.x() == left        # the bar does not move when the word changes
    assert (bar.text("levelWords"), bar.text("levelPercent")) == ("Brightness", "100%")
    assert fill.width() == pytest.approx(meter.width(), abs=1)
    assert bar.warnings == []


def test_on_a_narrow_pill_the_meter_takes_the_room_there_is_and_nothing_is_cut(bar):
    bar.win.setProperty("width", 360 + 24)      # what a window beside it leaves (DeskState)
    bar.level("brightness", 100, pump=0.4)
    row, percent, meter = bar.item("levelRow"), bar.item("levelPercent"), bar.item("levelMeter")
    assert 150 < meter.width() <= 200
    assert percent.x() + percent.width() <= row.width() + 1 and percent.width() >= percent.property("implicitWidth")
    bar.snap("level-5-narrow")
    bar.level("no-brightness", pump=0.1)        # the longest words end in "…" at worst, inside the line
    assert bar.item("levelWords").width() <= row.width()


def test_sound_that_is_off_says_so_and_its_meter_is_grey(bar):
    bar.level("volume", 45, True, pump=0.3)
    assert bar.text("levelWords") == "Sound off" and bar.text("levelPercent") == "45%"
    assert bar.item("levelFill").property("color").name() == THEME["muted"]
    bar.snap("level-2-off")
    bar.level("volume", 50, False)
    assert bar.text("levelWords") == "Volume"
    assert bar.item("levelFill").property("color").name() == THEME["accent"]


def test_the_microphone_says_on_or_off_and_has_no_meter(bar):
    bar.level("mic", 80, True)
    assert bar.text("levelWords") == "Microphone off"
    assert not bar.shown("levelMeter") and not bar.shown("levelPercent")
    bar.level("mic", 80, False)
    assert bar.text("levelWords") == "Microphone on"


def test_a_level_goes_a_second_and_a_half_after_the_last_press(bar):
    start = time.monotonic()
    bar.level("volume", 10)
    for value in (20, 30, 40):      # a held key: each press starts the wait again
        bar.pump(0.6)
        assert bar.state.property("on") is True
        bar.level("volume", value)
    last = time.monotonic()
    assert last - start > 1.6       # longer than one level stays
    bar.rest()
    assert 1.4 <= time.monotonic() - last < 4
    assert not line_is_there(bar)


def test_words_stay_long_enough_to_read(bar):
    bar.level("screenshot")
    assert bar.text("levelWords") == "Saved a picture of the screen" and not bar.shown("levelMeter")
    bar.snap("level-3-picture")
    assert bar.state.property("stays") == 3500
    bar.level("volume", 5)
    assert bar.state.property("stays") == 1500


def test_a_working_turns_line_goes_on_under_a_level_and_is_back_after_it(bar):
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="status", turn=1, text="Saving a restore point", source="step")
    height = bar.item("statusLine").property("implicitHeight")
    bar.level("volume", 45)
    assert bar.shown("levelRow") and bar.content().opacity() == 0
    # The turn's own state is untouched, and what it does meanwhile is not lost.
    bar.send(kind="status", turn=1, text="Installing ffmpeg", source="step", risk="system",
             command="sudo pacman -S --noconfirm ffmpeg")
    assert bar.pill.property("mode") == "working" and bar.pill.property("flash") == ""
    bar.rest()
    assert not bar.shown("levelRow") and bar.content().opacity() == 1
    assert bar.text() == "Installing ffmpeg" and bar.text("command") == "sudo pacman -S --noconfirm ffmpeg"
    assert bar.item("statusLine").property("implicitHeight") >= height
    assert bar.item("statusLine").property("edge").name() == THEME["warn"]


def test_a_finished_line_keeps_its_height_and_its_undo_cannot_be_hit_through_the_level(bar):
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="result", turn=1, ok=True, text="Installed ffmpeg 7.1.\nIt is ready to use.")
    bar.send(kind="turn_end", turn=1, seconds=9, changed=True, summary="Installed ffmpeg.", stopped=False)
    bar.pump(0.4)
    height = bar.item("statusLine").height()
    bar.level("volume", 45, pump=0.3)
    bar.snap("level-4-over-a-finished-line")
    assert bar.item("statusLine").height() == height
    before = len(bar.sent)
    bar.click("undoButton")
    bar.click("line")               # (a click on a finished line opens its details)
    assert len(bar.sent) == before
    bar.rest()
    assert bar.shown("undoButton") and bar.content().opacity() == 1
    bar.click("undoButton")
    assert len(bar.sent) == before + 1


def test_a_notice_is_back_after_a_level_with_its_chips(bar):
    bar.win.metaObject().invokeMethod(bar.win, "feed", QtCore.Q_ARG("QVariant", json.dumps(
        {"type": "notice", "id": 1, "source": "mail", "line": "New mail from Alex", "tone": "step", "at": 1000,
         "actions": [{"id": "open", "label": "Open", "style": "primary"}], "ttl": 0})))
    bar.pump()
    assert bar.text() == "New mail from Alex" and bar.pill.property("noticeShown") is True
    bar.level("brightness", 60)
    assert bar.content().opacity() == 0 and bar.pill.property("noticeShown") is True
    bar.rest()
    assert bar.text() == "New mail from Alex" and bar.shown("noticeTail") and bar.content().opacity() == 1


def test_a_card_stays_where_it_is_under_a_level(bar):
    bar.send(type="card", card={"id": "c1", "type": "diagram", "shape": "chain", "title": "How it works",
                                "nodes": [{"id": "a", "label": "One"}, {"id": "b", "label": "Two"}], "links": []})
    card = bar.pill.property("card")
    bar.level("volume", 45)
    bar.rest()
    assert bar.pill.property("card") == card and bar.pill.property("card") is not None


def test_the_level_shows_on_the_screen_the_person_is_on_and_no_other(bar):
    bar.win.setProperty("screens", 2)
    bar.pump()
    bar.level("volume", 45, screen="S1", pump=0.3)
    by_row = {it.mapToScene(QtCore.QPointF(0, 0)).y(): it for it in bar.items("statusLine", visible_only=False)}
    lower, upper = by_row[max(by_row)], by_row[min(by_row)]
    assert upper.property("shown") is True and lower.property("shown") is False
    bar.level("volume", 45, screen="")
    assert lower.property("shown") is True


def test_only_the_names_it_knows_are_shown_so_no_program_can_write_on_the_line(bar):
    bar.level("Your mail is gone", 45)
    bar.level("toString", 45)
    assert bar.state.property("on") is False and not line_is_there(bar)
    bar.level("volume", 450)
    assert bar.text("levelPercent") == "100%"
    bar.level("volume", -3)
    assert bar.text("levelPercent") == "0%"


def test_nothing_runs_when_no_level_is_up(bar):
    """docs/IDLE-COST.md: no timer at rest, and a level by itself does not wake the line's own timer."""
    timers = [t for t in bar.state.children() if t.inherits("QQmlTimer")]
    assert len(timers) == 1 and timers[0].property("running") is False and timers[0].property("repeat") is False
    bar.level("volume", 45)
    assert timers[0].property("running") is True
    assert not bar.item("statusLine").findChild(QtCore.QObject, "lineTimer").property("running")
    bar.rest()
    assert timers[0].property("running") is False


def test_with_reduced_motion_the_meter_is_there_at_once(bar):
    theme = bar.engine.singletonInstance("Bombadil", "Theme")
    theme.setProperty("reducedMotion", True)
    try:
        bar.level("volume", 10, pump=0.1)
        QtCore.QMetaObject.invokeMethod(bar.state, "show", QtCore.Qt.DirectConnection,
                                        *[QtCore.Q_ARG("QVariant", a) for a in ("volume", 90, False, "")])
        assert bar.item("levelFill").width() == pytest.approx(bar.item("levelMeter").width() * 0.9, abs=1)
    finally:
        theme.setProperty("reducedMotion", False)


def test_the_bar_has_words_for_everything_the_keys_can_say():
    """The script passes a name; a name without words here would be a key that does nothing and says nothing."""
    script = KEY.read_text()
    said = set(re.findall(r"\b(?:show|sorry) ([a-z-]+)", "\n".join(
        ln for ln in script.splitlines() if not ln.lstrip().startswith("#"))))
    qml = (SHELL / "LevelState.qml").read_text()
    known = set(re.findall(r'"([a-z-]+)": "', qml)) | {"volume", "mic", "brightness"}
    assert {"volume", "mic", "brightness", "screenshot", "no-brightness", "no-password"} <= said
    assert said == known
    # The one sentence the lock's own command has too (bombadil-lock says it to a terminal).
    assert 'Set a password first: type \\"set a password\\".' in qml
    for words in re.findall(r'"[a-z-]+": "((?:[^"\\]|\\.)+)"', qml):
        assert "!" not in words and "please" not in words.lower() and " - " not in words, words


def test_the_shell_takes_the_level_through_ipc_for_the_focused_screen_and_takes_no_keyboard():
    shell = (SHELL / "shell.qml").read_text()
    block = shell[shell.index('target: "level"'):]
    block = block[:block.index("\n    }\n")]
    assert "function show(kind: string, value: int, muted: bool): void" in block
    assert "levelState.show(kind, value, muted, root.focusedScreen())" in block
    assert not re.search(r"summon|takeKeyboard|cardKeys", block)
    assert re.search(r"StatusLine \{[^}]*level: levelState", shell)
    # The script calls it by the same names, on the file the bar runs from.
    assert 'quickshell ipc -p "$bar" call -- level show "$1" "$value" "$muted"' in KEY.read_text()
    assert "bar=/usr/share/bombadil/shell/shell.qml" in KEY.read_text()


def test_the_state_the_desktop_tests_read_is_whole():
    shell = (SHELL / "shell.qml").read_text()
    names = re.search(r"JSON\.stringify\(\{ on: levelState\.on.*?\}\)", shell, re.DOTALL).group(0)
    assert json.loads(json.dumps(sorted(re.findall(r"(\w+): levelState\.", names)))) == [
        "kind", "muted", "on", "screen", "value", "words"]
