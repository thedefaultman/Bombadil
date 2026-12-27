"""The line above the pill, and the picture above that, driven by agentd's events in an offscreen window.

PillState, StatusLine, QueueChips, SetupChips, FoundChips, WheelRow, AiCard and CardHost are plain Qt Quick
(Quickshell only wraps them in shell.qml), so they load here without a compositor. Set BOMBADIL_SCREENS=<dir> to save
a picture of each state.
"""

import json
import os
import time
from pathlib import Path

import pytest
from qml_theme import THEME

from bombadil import launcher
from bombadil.appkit import placement

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
QtCore = pytest.importorskip("PySide6.QtCore", exc_type=ImportError)
QtGui = pytest.importorskip("PySide6.QtGui", exc_type=ImportError)
QtQml = pytest.importorskip("PySide6.QtQml", exc_type=ImportError)
QtQuick = pytest.importorskip("PySide6.QtQuick", exc_type=ImportError)
QtTest = pytest.importorskip("PySide6.QtTest", exc_type=ImportError)

SHELL = Path(__file__).resolve().parents[1] / "shell"

HARNESS = """
import QtQuick
import QtQuick.Layouts
import "%s"

Window {
    id: w
    width: 820; height: 760 + (w.screens - 1) * 200; visible: true
    color: "#3b4a5a"
    property var sent: []
    property int screens: 1
    property var summons: []
    property var summonTips: []
    property int handOffs: 0
    property int keys: 0
    // What shell.qml does with a line from agentd (lists arrive as they do from a parsed line).
    function feed(line) { pillState.handle(JSON.parse(line)) }
    PillState {
        id: pillState
        objectName: "pill"
        onOutgoing: msg => w.sent = w.sent.concat([msg])
        onSummoned: (text, tip) => { w.summons = w.summons.concat([text]); w.summonTips = w.summonTips.concat([tip]) }
        onHandOff: w.handOffs += 1
        onCardKeys: w.keys += 1
    }
    // A delegate, like the bar's PanelWindow in Variants: names resolve as they do in shell.qml.
    Repeater {
        model: w.screens
        ColumnLayout {
            required property int index
            parent: w.contentItem
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 12 }
            anchors.bottomMargin: 12 + index * 200
            spacing: 8
            // As in shell.qml: loaded on its own, so a kit that will not load costs the pictures only.
            Loader {
                id: cardHost
                visible: status === Loader.Ready && item !== null && item.opacity > 0
                Layout.fillWidth: true
                Component.onCompleted: setSource("%s/CardHost.qml", { pill: pillState, maxHeight: 520 })
            }
            StatusLine { objectName: "statusLine"; pill: pillState; Layout.fillWidth: true }
            FoundChips {
                objectName: "foundChips"; pill: pillState
                // As in shell.qml: as wide as its chips, and no wider than the bar.
                Layout.fillWidth: false; Layout.alignment: Qt.AlignHCenter; Layout.maximumWidth: w.width - 24
            }
            SetupChips { objectName: "setupChips"; pill: pillState; Layout.alignment: Qt.AlignHCenter }
            QueueChips {
                objectName: "chips"; pill: pillState
                // As in shell.qml: as wide as its chips, and no wider than the bar.
                Layout.fillWidth: false; Layout.alignment: Qt.AlignHCenter; Layout.maximumWidth: w.width - 24
            }
            WheelRow {
                pill: pillState
                Layout.fillWidth: false; Layout.alignment: Qt.AlignHCenter; Layout.maximumWidth: w.width - 24
            }
            AiCard { objectName: "aiCard"; pill: pillState; Layout.alignment: Qt.AlignHCenter }
            Rectangle { objectName: "pillBox"; Layout.fillWidth: true; implicitHeight: 52; radius: 26; color: "#f01a1d21" }
        }
    }
}
"""


@pytest.fixture(scope="module")
def app():
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


class Bar:
    def __init__(self, app, tmp_path, drawn=True):
        self.app = app
        qml = tmp_path / "harness.qml"
        harness = HARNESS % (SHELL.as_uri(), SHELL.as_uri())
        # Not drawn: no frame is ever made, so no layout places anything (the screen off or locked).
        qml.write_text(harness if drawn else harness.replace("visible: true", "visible: false", 1))
        self.engine = QtQml.QQmlApplicationEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda ws: self.warnings.extend(w.toString() for w in ws))
        self.engine.load(QtCore.QUrl.fromLocalFile(str(qml)))
        assert self.engine.rootObjects(), self.warnings
        self.win = self.engine.rootObjects()[0]
        # Binding errors (a TypeError on an undefined pill) arrive as messages, not as engine warnings.
        QtCore.qInstallMessageHandler(lambda mode, ctx, msg: self.warnings.append(msg)
                                      if ".qml" in (ctx.file or "") or "TypeError" in msg else None)
        self.pill = self.win.findChild(QtCore.QObject, "pill")
        self.pump()

    def pump(self, seconds=0.05):
        end = time.monotonic() + seconds
        while True:
            self.app.processEvents()
            if time.monotonic() >= end:
                break
            time.sleep(0.01)

    def send(self, **ev):
        ev.setdefault("type", "event")
        QtCore.QMetaObject.invokeMethod(self.pill, "handle", QtCore.Q_ARG("QVariant", ev))
        self.pump()

    def call(self, name, *args):
        ret = QtCore.QMetaObject.invokeMethod(
            self.pill, name, QtCore.Qt.DirectConnection, QtCore.Q_RETURN_ARG("QVariant"),
            *[QtCore.Q_ARG("QVariant", a) for a in args])
        self.pump()
        return ret

    def item(self, name):
        found = self.items(name, visible_only=False)
        return found[0] if found else None

    def text(self, name="line"):
        return self.item(name).property("text")

    def items(self, name, visible_only=True):
        """Items by objectName, found through the visual tree (delegates included)."""
        found, todo = [], [self.win.contentItem()]
        while todo:
            it = todo.pop()
            if it.objectName() == name and (it.isVisible() or not visible_only):
                found.append(it)
            todo.extend(it.childItems())
        return found

    def shown(self, name):
        it = self.item(name)
        return it is not None and it.isVisible()

    @property
    def sent(self):
        return [dict(m) for m in self.win.property("sent").toVariant()] if hasattr(
            self.win.property("sent"), "toVariant") else [dict(m) for m in self.win.property("sent")]

    def click(self, name):
        it = self.item(name)
        centre = it.mapToScene(QtCore.QPointF(it.width() / 2, it.height() / 2)).toPoint()
        QtTest.QTest.mouseClick(self.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, centre)
        self.pump()

    def click_item(self, it):
        centre = it.mapToScene(QtCore.QPointF(it.width() / 2, it.height() / 2)).toPoint()
        QtTest.QTest.mouseClick(self.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, centre)
        self.pump()

    def chips(self):
        """The setup chips on screen, left to right, as (label, item)."""
        found = self.items("setupChip")
        found.sort(key=lambda it: it.mapToScene(QtCore.QPointF(0, 0)).x())
        return [(next(c.property("text") for c in it.childItems() if c.property("text") is not None), it)
                for it in found]

    def snap(self, name):
        out = os.environ.get("BOMBADIL_SCREENS")
        if out:
            self.pump(0.3)   # let the fade and height animations settle
            Path(out).mkdir(parents=True, exist_ok=True)
            self.win.grabWindow().save(str(Path(out) / f"{name}.png"))


@pytest.fixture
def bar(app, tmp_path):
    b = Bar(app, tmp_path)
    b.send(type="status", busy=False, provider="claude", queue=[])
    b.send(type="entries", entries=[{"name": "passwords", "title": "Passwords", "kind": "app",
                                     "words": ["passwords"]},
                                    {"name": "browser", "title": "Browser", "kind": "panel",
                                     "words": ["browser", "chrome"]},
                                    # the widgets as agentd really sends them, so `keep` is the real one
                                    *[e for e in launcher.entries([]) if e["kind"] == "widget"],
                                    {"name": "desk", "title": "Desk", "kind": "command", "words": ["desk"]},
                                    {"name": "undo", "title": "Undo", "kind": "command", "words": ["undo"]}])
    yield b
    b.win.close()
    b.engine.deleteLater()
    b.pump()


def test_on_it_shows_before_agentd_answers(bar):
    assert not bar.item("statusLine").isVisible() or bar.item("statusLine").property("opacity") == 0
    assert bar.call("submit", "install ffmpeg") is True
    assert bar.text() == "On it"
    assert bar.sent[-1] == {"type": "prompt", "text": "install ffmpeg"}
    bar.pump(1.3)
    assert bar.shown("counter") and bar.text("counter") in ("1s", "2s")
    bar.snap("1-on-it")


def test_a_turn_streams_its_steps_and_closes_with_undo(bar):
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="status", turn=1, text="Saving a restore point", source="step")
    assert bar.text() == "Saving a restore point"
    bar.send(kind="status", turn=1, text="Installing ffmpeg", source="step", risk="system",
             command="sudo pacman -S --noconfirm ffmpeg")
    assert bar.text() == "Installing ffmpeg"
    assert bar.shown("command") and bar.text("command") == "sudo pacman -S --noconfirm ffmpeg"
    assert bar.item("statusLine").property("edge").name() == THEME["warn"]
    bar.snap("2-system-step")
    bar.send(kind="status", turn=1, text="and it is ready to use.", source="agent")
    assert not bar.shown("command")
    assert bar.item("line").property("maximumLineCount") == 1
    bar.send(kind="result", turn=1, ok=True, text="Installed ffmpeg 7.1.\nIt is ready to use.")
    bar.send(kind="turn_end", turn=1, seconds=9, changed=True, summary="Installed ffmpeg.", stopped=False)
    assert bar.text() == "Installed ffmpeg 7.1.\nIt is ready to use."
    assert bar.item("line").property("maximumLineCount") == 4
    assert bar.shown("undoButton") and bar.shown("detailsButton") and not bar.shown("counter")
    bar.snap("3-closing-with-undo")


KEPT = {"name": "routine-clear-old-installers", "title": "Clear old installers", "when": "Every night at 22:00"}


def _kept(bar, *kept, **extra):
    bar.send(kind="turn_start", turn=1, prompt="every night, clear old installers")
    bar.send(kind="result", turn=1, ok=True, text="Two went to the trash. I'll do this every night at 22:00.")
    feed(bar, type="event", kind="turn_end", turn=1, seconds=9, stopped=False, kept=list(kept), **extra)


def test_what_a_turn_kept_is_a_chip_beside_its_last_line(bar):
    _kept(bar, KEPT)
    assert bar.shown("keptChip") and bar.text("keptWords") == "Clear old installers · Every night at 22:00"
    assert not bar.shown("undoButton") and not bar.shown("detailsButton")       # nothing to take back
    bar.snap("closing-with-kept")
    bar.click("keptStop")
    assert bar.sent[-1] == {"type": "card_action", "card": "autopilot", "row": KEPT["name"], "action": "stop"}
    assert not bar.shown("keptChip") and not bar.shown("closingRow")
    _kept(bar, KEPT, changed=True, summary="Changed it.")
    assert bar.shown("keptChip") and bar.shown("undoButton") and bar.shown("detailsButton")
    bar.snap("closing-with-kept-and-undo")
    bar.click("undoButton")                     # undoing the turn takes what it kept back as well
    assert not bar.shown("keptChip")


def test_the_chip_slides_into_the_dot_and_is_gone(bar):
    _kept(bar, KEPT, None, {"name": 3}, "x")
    assert len(bar.items("keptChip")) == 1
    bar.pill.setProperty("keptAt", time.time() * 1000 - 60_000)
    bar.pump(0.7)
    assert not bar.shown("keptChip") and not bar.shown("closingRow") and "every night" in bar.text()
    _kept(bar, KEPT)
    bar.send(kind="turn_start", turn=2, prompt="next")
    assert not bar.shown("keptChip")


TEA = {"name": "promise-the-iso-is-done", "title": "The ISO is done", "when": "Once it is so"}


LONG = {**KEPT, "title": "Clear old installers out of the folder Downloads"}


@pytest.mark.parametrize("width", [380, 421, 480, 560, 640, 720, 820])
@pytest.mark.parametrize("item", [KEPT, LONG])
def test_a_chip_leaves_room_for_undo_and_details_and_the_warning(bar, width, item):
    bar.win.setProperty("width", width)
    _kept(bar, item, changed=True, irreversible=True, summary="Deleted 3 files.")
    bar.pump(0.1)
    line = bar.item("statusLine")
    for b in [*bar.items("keptStop"), *bar.items("undoButton"), *bar.items("detailsButton")]:
        x = b.mapToItem(line, QtCore.QPointF(0, 0)).x()
        assert x + b.width() <= line.width() - 10
    assert bar.items("keptWords")[0].width() > 60


@pytest.mark.parametrize("width, changed", [(820, True), (380, True), (380, False), (820, False)])
def test_two_chips_and_the_buttons_all_stay_in_the_pill(bar, width, changed):
    bar.win.setProperty("width", width)
    _kept(bar, KEPT, TEA, changed=changed, summary="Changed it." if changed else "")
    bar.pump(0.1)
    line = bar.item("statusLine")
    inside = [*bar.items("keptStop"), *bar.items("undoButton"), *bar.items("detailsButton")]
    assert len(inside) == (4 if changed else 2)
    boxes = []
    for b in inside:
        at = b.mapToItem(line, QtCore.QPointF(0, 0))
        assert at.x() >= 0 and at.x() + b.width() <= line.width() - 10 and at.y() + b.height() <= line.height() + 0.5
        boxes.append(QtCore.QRectF(at.x(), at.y(), b.width(), b.height()))
    assert not any(a.intersects(b) for i, a in enumerate(boxes) for b in boxes[i + 1:])
    assert all(w.width() > 60 for w in bar.items("keptWords"))
    bar.snap(f"closing-with-two-kept-{width}{'-and-undo' if changed else ''}")


def test_two_chips_leave_together_and_do_not_come_back(bar):
    _kept(bar, KEPT, TEA)
    assert len(bar.items("keptChip")) == 2
    bar.pill.setProperty("keptAt", time.time() * 1000 - 60_000)
    bar.pump(0.2)
    seen = []
    for _ in range(40):
        bar.pump(0.02)
        seen.append([c.opacity() for c in bar.items("keptChip")])
    assert seen[-1] == []
    # Only ever less of them, and never one that is back after the other went.
    sums = [sum(s) for s in seen]
    assert sums == sorted(sums, reverse=True) and not any(len(s) == 1 for s in seen)
    _kept(bar, KEPT, TEA)
    bar.click("keptStop")                        # one that is stopped leaves the other where it is
    assert len(bar.items("keptChip")) == 1


def test_the_bars_text_is_set_in_the_themes_family(bar):
    # Every Text the bar draws, in every state that shows one: the theme's family, not whatever
    # fontconfig calls "sans". (The source check is tests/test_theme.py.)
    def families():
        found, todo = set(), [bar.win.contentItem()]
        while todo:
            it = todo.pop()
            todo.extend(it.childItems())
            if it.metaObject().className().startswith("QQuickText") and it.isVisible():
                found.add((it.property("text"), it.property("font").family()))
        return found

    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="status", turn=1, text="Installing ffmpeg", source="step", risk="system",
             command="sudo pacman -S --noconfirm ffmpeg")
    bar.pump(1.3)    # the seconds counter shows from the first second
    working = families()
    bar.send(kind="turn_end", turn=1, seconds=9, changed=True, summary="Installed ffmpeg.")
    closing = families()
    seen = working | closing
    assert {"Installing ffmpeg", "1s", "Undo", "Details"} <= {t for t, _ in seen}
    mono = {t for t, f in seen if f == THEME["monoFamily"]}
    assert mono == {"sudo pacman -S --noconfirm ffmpeg"}
    assert {f for t, f in seen if t not in mono} == {THEME["fontFamily"]}


def face(bar):
    return bar.pill.property("face")


def test_the_stone_starts_then_goes_offline_if_agentd_never_comes(app, tmp_path):
    b = Bar(app, tmp_path)           # no status yet: agentd has not answered
    try:
        assert face(b) == "starting"
        b.pill.setProperty("booting", False)       # the shell's 15 s are up
        b.pump()
        assert face(b) == "offline"
        b.send(type="status", busy=False, provider="claude", queue=[])
        assert face(b) == "rest"
    finally:
        b.win.close()
        b.engine.deleteLater()


def test_the_stone_goes_offline_when_agentd_goes_even_during_boot(bar):
    assert face(bar) == "rest" and bar.pill.property("seen")
    bar.call("lost")
    assert face(bar) == "offline"
    bar.pill.setProperty("booting", True)
    bar.pump()
    assert face(bar) == "offline"      # it was there, so this is a loss, not a start
    bar.send(type="status", busy=False, provider="claude", queue=[])
    assert face(bar) == "rest"


def test_the_stone_follows_a_turn(bar):
    bar.call("submit", "install ffmpeg")
    assert face(bar) == "working"                  # "On it", before agentd confirms
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    assert face(bar) == "working"
    bar.send(kind="turn_end", turn=1, seconds=9, changed=True, summary="Installed ffmpeg.")
    assert face(bar) == "done"
    bar.call("dismiss")
    assert face(bar) == "rest"
    bar.call("submit", "and stop it")
    bar.send(kind="turn_start", turn=2, prompt="and stop it")
    bar.send(kind="turn_end", turn=2, seconds=2, changed=False, stopped=True)
    assert face(bar) == "stopped"
    bar.call("dismiss")
    assert face(bar) == "rest"
    bar.call("submit", "break")
    bar.send(kind="turn_start", turn=3, prompt="break")
    bar.send(kind="error", turn=3, text="The CLI exited with 1.")
    bar.send(kind="turn_end", turn=3, seconds=1, changed=False)
    assert bar.pill.property("source") == "error" and face(bar) == "rest"


def test_the_stone_asks_for_you_while_setup_does(bar):
    bar.send(type="setup", state="choose", line="Which AI should run this computer?", tone="ask",
             actions=[{"id": "provider:claude", "label": "Claude", "style": "big"}])
    assert face(bar) == "needs"
    bar.send(type="setup", state="signing_in", line="Sign in to Claude in the browser", tone="step", actions=[])
    assert face(bar) == "working"
    bar.send(type="setup", state="signed_out", line="Claude signed you out.", tone="step",
             actions=[{"id": "signin", "label": "Sign in", "style": "primary"}])
    assert face(bar) == "needs"
    bar.send(type="setup", state="ready", line="", tone="done", actions=[])
    assert face(bar) == "rest"


def test_needs_you_outranks_a_running_turn(bar):
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    assert face(bar) == "working"
    bar.pill.setProperty("needsYou", True)        # a session asks; the desk sets this
    bar.pump()
    assert face(bar) == "needs"
    bar.pill.setProperty("needsYou", False)
    bar.pump()
    assert face(bar) == "working"


def test_undo_on_the_line_does_not_also_open_details(bar):
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="turn_end", turn=1, seconds=3, changed=True, summary="Installed ffmpeg.")
    before = len(bar.sent)
    bar.click("undoButton")
    assert bar.sent[before:] == [{"type": "local", "action": "undo"}]
    bar.click("detailsButton")
    assert bar.sent[-1] == {"type": "details", "turn": 1}


def test_the_lines_undo_names_the_restore_point_its_turn_took(bar):
    """So it goes back to that turn, whatever has taken a restore point since (a remote session's prompt), and the Undo
    on a warning about that sends what the warning asked for."""
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="turn_end", turn=1, seconds=3, changed=True, summary="Installed ffmpeg.", point=4)
    before = len(bar.sent)
    bar.click("undoButton")
    assert bar.sent[before:] == [{"type": "local", "action": "undo", "point": 4}]
    asked = {"type": "local", "action": "undo", "point": 4}
    bar.send(kind="local", turn=None, action="undo", phase="done", ok=False, undo_msg=asked,
             text="Going back to before “install ffmpeg” also takes back what a remote session was asked (“tidy up”). "
                  "Say undo again to do it.")
    assert bar.shown("undoButton")
    bar.click("undoButton")
    assert bar.sent[-1] == asked


def test_a_warning_from_restart_and_go_back_says_so_on_its_button(bar):
    """That press restarts the computer, so the button does not call itself Undo."""
    again = {"type": "offer", "turn": 1, "id": "back", "label": "Restart and go back"}
    bar.send(kind="local", turn=None, action="undo", phase="done", ok=False, undo_msg=again,
             text="Going back to before “Update” also takes back what ran since (“install git”). "
                  "Press Restart and go back again. The computer restarts then.")
    assert bar.shown("undoButton") and bar.item("undoButton").property("label") == "Restart and go back"
    bar.pump(0.3)                       # the line grows to two lines, and its button moves down
    bar.click("undoButton")
    assert bar.sent[-1] == again


def test_an_undo_that_can_be_taken_back_has_a_redo_button(bar):
    bar.send(kind="local", turn=None, action="undo", phase="done", ok=True, redo=True,
             text="Undone: notes.md is as it was before “tidy”. System files follow when you restart.")
    assert bar.shown("redoButton") and not bar.shown("undoButton") and not bar.shown("detailsButton")
    bar.pump(0.3)                       # the line grows to two lines
    bar.snap("undone-with-redo")
    before = len(bar.sent)
    bar.click("redoButton")
    assert bar.sent[before:] == [{"type": "local", "action": "redo"}]
    assert not bar.shown("redoButton")
    bar.send(kind="local", turn=None, action="redo", phase="done", ok=True, text="Redone.")
    assert bar.text() == "Redone." and not bar.shown("redoButton") and not bar.shown("closingRow")


def test_over_an_app_a_finished_answer_keeps_to_two_lines_and_offers_the_rest(bar):
    answer = "Installed ffmpeg 7.1, with the hardware decoders for this computer's graphics. " * 6
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="result", turn=1, ok=True, text=answer)
    bar.send(kind="turn_end", turn=1, seconds=9, changed=True, summary="Installed ffmpeg.", stopped=False)
    for over, lines in ((False, 4), (True, 2)):
        bar.item("statusLine").setProperty("overApp", over)
        bar.pump(0.3)
        assert bar.item("line").property("maximumLineCount") == lines
        assert bar.item("line").property("lineCount") == lines and bar.item("line").property("truncated")
        assert bar.shown("detailsButton")
    # A notice that takes the line over the answer is nothing Read could show, so it is not cut.
    feed(bar, type="notice", id=1, source="mail", line="The disk is almost full. " * 8, tone="error", ttl=0, at=1.0,
         actions=[])
    bar.pump(0.3)
    assert bar.text().startswith("The disk is almost full.")
    assert bar.item("line").property("maximumLineCount") == 4
    feed(bar, type="notice_end", id=1)
    # What an undo or a word answers has no Read to go to, so it stays whole.
    bar.send(kind="local", turn=None, action="undo", phase="done", ok=True, text="Left alone: changed since. " * 12)
    assert bar.item("line").property("maximumLineCount") != 2


def test_what_undo_says_is_never_cut_short(bar):
    text = ("Undone: Documents/plan.txt, notes.md, budget.ods and 4 more are as they were before “tidy the folders”. "
            "System files follow when you restart. Left draft.txt alone: changed since. Left a.db and b.db alone: "
            "a program has them open. Left todo.txt alone: you or an app wrote it meanwhile. "
            "Could not put back photos.zip. Gone from Autopilot: Morning mail.") * 2
    bar.send(kind="local", turn=None, action="undo", phase="done", ok=True, redo=True, text=text)
    bar.pump(0.3)
    bar.snap("undone-long")
    line = bar.item("line")
    assert line.property("lineCount") > 4 and not line.property("truncated")
    assert bar.shown("redoButton")


def test_an_undo_with_nothing_to_take_back_has_no_redo_button(bar):
    bar.send(kind="local", turn=None, action="undo", phase="done", ok=True, text="Already undone.")
    assert not bar.shown("redoButton") and not bar.shown("closingRow")


def test_details_hands_the_keyboard_to_the_drawer_and_esc_closes_it(bar):
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="turn_end", turn=1, seconds=3, changed=True, summary="Installed ffmpeg.")
    # A summoned pill holds the keyboard exclusively, and Hyprland then refuses to focus the
    # drawer: the bar lets go before it asks for the drawer.
    bar.click("detailsButton")
    assert bar.win.property("handOffs") == 1 and bar.sent[-1] == {"type": "details", "turn": 1}
    bar.click("line")   # a click on the finished line itself opens (or closes) them too
    assert bar.win.property("handOffs") == 2 and bar.sent[-1] == {"type": "details", "turn": 1}
    bar.call("closeDetails")
    assert bar.sent[-1] == {"type": "close_details"}
    before = len(bar.sent)
    bar.send(type="status", busy=False, provider="claude", queue=[])
    QtCore.QMetaObject.invokeMethod(bar.pill, "lost")
    bar.pump()
    bar.call("closeDetails")
    bar.call("details")
    assert bar.sent[before:] == []   # nothing reaches agentd while the socket is down


def test_an_irreversible_step_is_red_and_says_so_after(bar):
    bar.call("submit", "wipe the usb stick")
    bar.send(kind="turn_start", turn=2, prompt="wipe the usb stick")
    bar.send(kind="status", turn=2, text="Formatting /dev/sdb1", source="step", risk="irreversible",
             command="sudo mkfs.ext4 /dev/sdb1")
    assert bar.item("statusLine").property("edge").name() == THEME["bad"]
    bar.snap("4-irreversible-step")
    bar.send(kind="turn_end", turn=2, seconds=4, changed=True, irreversible=True, summary="Formatted /dev/sdb1.")
    assert bar.text() == "Formatted /dev/sdb1."
    bar.snap("5-cannot-be-undone")


def test_stop_says_what_it_stopped_and_offers_no_undo(bar):
    bar.call("submit", "install docker")
    bar.send(kind="turn_start", turn=3, prompt="install docker")
    bar.send(kind="status", turn=3, text="Installing docker", source="step", risk="system", command="sudo pacman -S docker")
    bar.call("stop")
    assert bar.sent[-1] == {"type": "stop"} and bar.text() == "Stopping"
    bar.send(kind="turn_end", turn=3, seconds=5, changed=True, stopped=True, line="Stopped while installing docker.")
    assert bar.text() == "Stopped while installing docker."
    assert not bar.shown("undoButton") and bar.shown("detailsButton")
    bar.snap("6-stopped")


def test_a_queued_prompt_starting_after_stop_still_shows_what_stopped(bar):
    bar.call("submit", "install docker")
    bar.send(kind="turn_start", turn=3, prompt="install docker")
    bar.send(kind="queued", turn=4, prompt="tell me a joke")
    bar.send(kind="turn_end", turn=3, seconds=5, stopped=True, line="Stopped while installing docker.")
    bar.send(kind="turn_start", turn=4, prompt="tell me a joke")
    assert bar.pill.property("mode") == "working"
    assert bar.text() == "Stopped while installing docker."


def test_prompts_typed_while_working_wait_as_chips(bar):
    bar.call("submit", "install docker")
    bar.send(kind="turn_start", turn=4, prompt="install docker")
    bar.call("submit", "then open the browser")
    bar.send(kind="queued", turn=5, prompt="then open the browser")
    bar.send(kind="queued", turn=6, prompt="and make me a timer app")
    assert bar.text() == "On it"   # the running turn keeps its line
    assert len(bar.items("queuedChip")) == 2
    bar.snap("7-queued")
    bar.call("unqueue", 5)
    assert bar.sent[-1] == {"type": "unqueue", "turn": 5}
    bar.pump()
    assert len(bar.items("queuedChip")) == 1


def test_launcher_answers_replace_on_it_and_fade(bar):
    bar.pill.setProperty("fadeAfter", 5000)
    bar.call("submit", "browser")
    bar.send(type="local", action="panel")
    bar.send(kind="local", action="panel", phase="done", ok=True, text="Opened the browser.")
    assert bar.text() == "Opened the browser."
    assert not bar.shown("counter")
    bar.snap("8-launcher")
    bar.pill.setProperty("fadeAfter", 200)
    bar.pump(0.8)
    assert bar.pill.property("mode") == "idle"


def test_a_launcher_answer_during_a_turn_flashes_over_it(bar):
    bar.call("submit", "install docker")
    bar.send(kind="turn_start", turn=7, prompt="install docker")
    bar.send(kind="status", turn=7, text="Installing docker", source="step")
    bar.send(kind="local", action="panel", phase="done", ok=True, text="Opened the browser.")
    assert bar.text() == "Opened the browser."
    assert bar.pill.property("mode") == "working" and bar.pill.property("line") == "Installing docker"


def test_a_turn_that_changed_nothing_fades_but_not_while_hovered(bar):
    bar.call("submit", "what time is it in Tokyo")
    bar.send(kind="turn_start", turn=8, prompt="what time is it in Tokyo")
    bar.send(kind="result", turn=8, ok=True, text="It is 21:40 in Tokyo.")
    bar.send(kind="turn_end", turn=8, seconds=2, changed=False)
    assert bar.text() == "It is 21:40 in Tokyo." and not bar.shown("undoButton")
    bar.pill.setProperty("fadeAfter", 200)
    bar.pump(0.8)
    assert bar.pill.property("mode") == "idle"


def test_errors_and_lost_connection_read_plainly(bar):
    bar.call("submit", "hello")
    bar.send(kind="turn_start", turn=9, prompt="hello")
    bar.send(kind="error", turn=9, text="claude is not logged in.\nRun claude auth login.\nmore")
    bar.send(kind="result", turn=9, ok=False, text="")
    bar.send(kind="turn_end", turn=9, seconds=1, changed=False)
    assert bar.text() == "claude is not logged in.\nRun claude auth login."
    assert bar.item("statusLine").property("edge").name() == THEME["bad"]
    bar.snap("9-error")
    bar.call("submit", "again")
    bar.call("lost")
    assert bar.text() == "Lost touch with the agent. Reconnecting."
    assert bar.call("submit", "hello") is False
    assert bar.text() == "Not connected to the agent yet."


def test_tab_completes_names_and_exact_words_show_where_they_go(bar):
    assert bar.call("completion", "pass") == "words"
    assert bar.call("completion", "open chr") == "ome"
    assert bar.call("completion", "open un") == ""      # commands take no verb
    assert bar.call("exact", "Passwords.") == "Passwords"
    assert bar.call("exact", "open the browser and search") == ""


def test_a_widgets_name_is_a_launcher_word_only_after_a_verb_that_puts_a_thing_on_screen(bar):
    assert bar.call("exact", "show machine") == "Machine"
    assert bar.call("exact", "hide route") == "Now" and bar.call("exact", "close now.") == "Now"
    assert bar.call("exact", "machine") == "" and bar.call("exact", "now") == ""   # bare, it is a sentence
    assert bar.call("exact", "start now") == "" and bar.call("exact", "launch machine") == ""
    assert bar.call("completion", "show mach") == "ine" and bar.call("completion", "mach") == ""
    assert bar.call("completion", "start mach") == ""
    assert bar.call("exact", "desk") == "Desk" and bar.call("exact", "desk.") == "Desk"
    assert bar.call("exact", "desk?") == "" and bar.call("exact", "show machine?") == ""


def test_a_question_that_the_launcher_leaves_to_the_agent_has_no_hint(bar):
    """The hint and the launcher read every word it knows alike, with a question mark and without."""
    bar.send(type="entries", entries=launcher.entries([]))
    for entry in launcher.entries([]):
        for word in [*entry.get("words", []), entry["name"]]:
            for text in (word, word + "?"):
                if bar.call("exact", text):
                    assert launcher.match(text, []) is not None, text
    assert bar.call("exact", "update") == "Update" and bar.call("exact", "update?") == ""
    assert bar.call("exact", "recovery key") == "Recovery key" and bar.call("exact", "showkey") == ""


def test_looking_for_updates_stands_until_its_answer_comes(bar):
    bar.send(kind="local", action="updates", phase="start", text="Looking for updates")
    assert bar.pill.property("fadeAfter") > 180_000        # as long as agentd gives the look
    bar.send(kind="local", action="updates", phase="done", ok=True, text="Everything is up to date.")
    assert bar.text() == "Everything is up to date." and bar.pill.property("fadeAfter") == 5000


def test_looking_for_updates_goes_with_an_agentd_that_goes(bar):
    bar.send(kind="local", action="updates", phase="start", text="Looking for updates")
    bar.call("lost")
    assert bar.pill.property("mode") == "idle" and bar.pill.property("line") == ""


@pytest.mark.parametrize("waits", ["", "notice", "sign in"])
def test_looking_for_updates_holds_no_notice_and_no_button_back_for_long(bar, waits):
    if waits == "sign in":
        bar.send(**CHOOSE)
    bar.send(kind="local", action="updates", phase="start", text="Looking for updates")
    if waits == "notice":
        feed(bar, type="notice", id=1, source="mail", line="Priya Shah: Launch date", tone="ask", ttl=60, at=1.0, actions=[])
    bar.pump(0.6)
    assert bar.text() == "Looking for updates"             # it is read first
    bar.pill.setProperty("lineAt", bar.pill.property("lineAt") - 16_000)
    bar.pump(0.6)
    assert bar.text() == {"": "Looking for updates", "notice": "Priya Shah: Launch date",
                          "sign in": "Which AI should run this computer?"}[waits]
    bar.send(kind="local", action="updates", phase="done", ok=True, text="Everything is up to date.")
    assert bar.text() == "Everything is up to date."       # the answer comes all the same


def test_the_clock_is_no_button_beside_a_full_screen_window():
    # Cards wait while a window is full screen, so the one a click asks for would appear long after it.
    clock = (SHELL / "shell.qml").read_text().split("id: clock", 1)[1].split("Timer {", 1)[0]
    assert "HoverHandler { enabled: !win.capsule;" in clock and "TapHandler { enabled: !win.capsule;" in clock


def test_keep_is_a_launcher_word_of_the_widgets_on_the_card_and_of_nothing_else(bar):
    # "keep machine" and "keep machine on the desk" hint, complete and count as launcher words like "show machine".
    for word in ("keep machine", "keep machine on the desk", "keep machine on my desk", "keep machine.",
                 "keep Machine on the desk."):
        assert bar.call("exact", word) == "Machine", word
    assert bar.call("exact", "keep watching") == "Watching" and bar.call("exact", "keep route") == "Now"
    assert bar.call("completion", "keep mach") == "ine" and bar.call("completion", "keep mach on") == ""
    # Not the one with no row on the card (Alive), not an app or a command by that word, not a question, not bare.
    assert bar.call("exact", "keep alive") == "" and bar.call("exact", "keep away") == "Away"
    assert bar.call("exact", "keep calendar") == "" and bar.call("exact", "keep going") == ""
    assert bar.call("exact", "keep machine?") == "" and bar.call("exact", "keep") == ""
    assert bar.call("completion", "keep cal") == "" and bar.call("completion", "keep wat") == "ching"


@pytest.mark.parametrize("words", [
    "Show Tips.", "keep tips on the desk",
    *[f"{verb} {word}" for word in sorted({w for ws in launcher.WIDGET_WORDS.values() for w in ws})
      for verb in ("show", "open", "close", "hide", "keep")],
])
def test_the_pill_hints_a_widget_word_only_when_the_launcher_answers_it(bar, words):
    """"show tips" is the Tips app's word and "hide tips" and "keep tips" are the desk's. Until the app answers it,
    the launcher leaves "show tips" to the agent, and a hint "Enter opens Tips" over it would promise what does not
    happen. The entries say which (`open: false`), so the pill and the launcher cannot disagree."""
    hinted = bar.call("exact", words)
    answered = launcher.match(words, []) is not None
    assert (hinted != "") == answered, (words, hinted, answered)


def test_a_widget_whose_open_words_are_the_apps_still_completes_with_the_desks_verbs(bar):
    entry = next(e for e in launcher.entries([]) if e["name"] == "tips")
    app_answers = launcher.match("show tips", []) is not None
    assert ("open" in entry) is not app_answers            # `open: false` only while nothing answers "show tips"
    assert bar.call("completion", "hide ti") == "ps" and bar.call("completion", "keep ti") == "ps"
    assert (bar.call("completion", "show ti") == "ps") is app_answers
    assert (bar.call("completion", "open ti") == "ps") is app_answers


def test_the_bar_loads_without_qml_warnings(bar):
    bar.call("submit", "hello")
    bar.send(kind="turn_start", turn=1, prompt="hello")
    bar.send(kind="turn_end", turn=1, seconds=1, changed=True, summary="Did it.")
    assert bar.warnings == []


def test_a_turn_that_ends_before_it_starts_still_ends_on_screen(bar):
    """agentd answers the prompt with its turn id; an error and turn_end for that id close
    "On it" even when no turn_start came (a CLI that is not installed yet)."""
    bar.call("submit", "hello")
    bar.send(type="queued", turn=1)
    bar.send(kind="error", turn=1, text="claude is not installed yet: press Super+Return and run bombadil-setup")
    bar.send(kind="turn_end", turn=1, seconds=0)
    assert bar.pill.property("mode") == "closing"
    assert bar.text().startswith("claude is not installed yet")
    assert not bar.pill.property("stoppable")


def test_esc_and_the_dot_can_stop_from_the_first_moment(bar):
    bar.call("submit", "install docker")
    bar.send(type="status", busy=False, provider="claude", queue=[])   # agentd has not started it yet
    assert bar.pill.property("stoppable")
    bar.send(kind="turn_start", turn=1, prompt="install docker")
    bar.send(kind="status", turn=1, text="Saving a restore point", source="step")
    assert bar.pill.property("stoppable")


def test_a_new_prompt_after_a_stop_shows_on_it_at_once(bar):
    bar.call("submit", "install docker")
    bar.send(kind="turn_start", turn=3, prompt="install docker")
    bar.send(kind="turn_end", turn=3, seconds=5, stopped=True, line="Stopped while installing docker.")
    bar.call("submit", "undo")
    assert bar.text() == "On it"


def test_not_connected_fades_even_after_a_line_that_stayed(bar):
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="turn_end", turn=1, seconds=3, changed=True, summary="Installed ffmpeg.")
    assert bar.pill.property("sticky")
    bar.call("lost")
    bar.call("submit", "hello")
    assert bar.text() == "Not connected to the agent yet." and not bar.pill.property("sticky")


def test_undo_while_disconnected_keeps_the_line_and_says_why(bar):
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="turn_end", turn=1, seconds=3, changed=True, summary="Installed ffmpeg.")
    bar.call("lost")
    before = len(bar.sent)
    bar.click("undoButton")
    assert len(bar.sent) == before and bar.pill.property("sticky")
    assert bar.text() == "Not connected to the agent yet."
    bar.send(kind="queued", turn=5, prompt="later")
    bar.call("unqueue", 5)
    assert len(bar.items("queuedChip")) == 1   # the chip stays: nothing was taken back


def test_redo_while_disconnected_keeps_the_button_and_says_why(bar):
    bar.send(kind="local", turn=None, action="undo", phase="done", ok=True, redo=True,
             text="Undone: notes.md is as it was before “tidy”. System files follow when you restart.")
    bar.call("lost")
    before = len(bar.sent)
    bar.click("redoButton")
    assert len(bar.sent) == before
    assert bar.text() == "Not connected to the agent yet."


def test_exact_words_are_the_launchers_own(bar):
    assert bar.call("exact", "почему browser") == ""
    assert bar.call("exact", "!browser") == ""
    assert bar.call("exact", "Pass-words") == "Passwords"
    assert bar.call("exact", "browser, please") == ""


def test_hovering_the_line_on_one_screen_keeps_it_on_all(bar):
    bar.win.setProperty("screens", 2)
    bar.pump(0.2)
    lines = bar.items("statusLine", visible_only=False)
    assert len(lines) == 2
    bar.call("submit", "what time is it")
    bar.send(kind="turn_start", turn=8, prompt="what time is it")
    bar.send(kind="turn_end", turn=8, seconds=2, changed=False, summary="")
    bar.pump(0.3)
    first = min(lines, key=lambda it: it.mapToScene(QtCore.QPointF(0, 0)).y())
    centre = first.mapToScene(QtCore.QPointF(first.width() / 2, first.height() / 2)).toPoint()
    QtTest.QTest.mouseMove(bar.win, centre)
    bar.pump(0.2)
    assert bar.pill.property("hovers") == 1
    bar.pill.setProperty("fadeAfter", 200)
    bar.pump(0.8)
    assert bar.pill.property("mode") == "closing"   # the other screen's line did not dismiss it
    QtTest.QTest.mouseMove(bar.win, QtCore.QPoint(5, 5))
    bar.pump(0.8)
    assert bar.pill.property("mode") == "idle"


def test_a_summon_can_carry_words_for_the_pill(bar):
    bar.send(type="summon")
    bar.send(type="summon", text="About ~/Documents/lease.pdf: ")
    summons = bar.win.property("summons")
    summons = summons.toVariant() if hasattr(summons, "toVariant") else summons
    assert list(summons) == ["", "About ~/Documents/lease.pdf: "]


def _summons(bar, name="summons"):
    value = bar.win.property(name)
    return list(value.toVariant() if hasattr(value, "toVariant") else value)


def test_a_summon_says_whether_it_is_a_tips_button(bar):
    """agentd broadcasts a tip's button as a summon with tip true; the Brain's "Ask about this" and Super carry
    none. Only the JSON true is a tip."""
    bar.send(type="summon")
    bar.send(type="summon", text="About ~/Documents/lease.pdf: ")
    bar.send(type="summon", text="Make me a ticketing app", tip=True)
    bar.send(type="summon", text="Make me a ticketing app", tip="yes")
    bar.send(type="summon", text="Make me a ticketing app", tip=1)
    assert _summons(bar) == ["", "About ~/Documents/lease.pdf: ", "Make me a ticketing app",
                             "Make me a ticketing app", "Make me a ticketing app"]
    assert _summons(bar, "summonTips") == [False, False, True, False, False]


@pytest.mark.parametrize("current, text, tip, want", [
    # an empty pill takes whatever it is given, with the cursor at the end (the bar puts it there)
    ("", "Make me a ticketing app", True, "Make me a ticketing app"),
    ("", "Make me a ticketing app", False, "Make me a ticketing app"),
    ("   ", "How am I connected?", True, "How am I connected?"),
    # a tip's words never replace what the person typed and has not sent
    ("install docker and", "Make me a ticketing app", True, "install docker and"),
    ("a", "How's the machine?", True, "a"),
    # the Brain's "Ask about this" (no tip) still replaces them, as it always did
    ("install docker and", "About ~/Documents/lease.pdf: ", False, "About ~/Documents/lease.pdf: "),
    # a button that ends in an ellipsis fills the words before it and a space for the person's detail
    ("", "In Tickets, add…", True, "In Tickets, add "),
    ("", "In Tickets, add …", True, "In Tickets, add "),
    ("", "In Tickets, add… ", True, "In Tickets, add "),
    ("typed", "In Tickets, add…", True, "typed"),
    ("", "In Tickets, add…", False, "In Tickets, add…"),        # only a tip's words are read as an ask to finish
    # nothing to put in: the pill is as it was
    ("typed", "", True, "typed"),
    ("", "", False, ""),
])
def test_what_a_summon_puts_in_the_pill(bar, current, text, tip, want):
    assert bar.call("summonText", current, text, tip, "") == want


@pytest.mark.parametrize("current, text, tip_words, want", [
    # words a tip's button put there and nobody changed are not the person's: the next tip replaces them
    ("Make me a ticketing app", "How am I connected?", "Make me a ticketing app", "How am I connected?"),
    ("In Tickets, add ", "How's the machine?", "In Tickets, add ", "How's the machine?"),
    ("Make me a ticketing app", "In Tickets, add…", "Make me a ticketing app", "In Tickets, add "),
    # one more word and they are the person's, kept as ever
    ("Make me a ticketing app for four", "How am I connected?", "Make me a ticketing app",
     "Make me a ticketing app for four"),
    ("In Tickets, add a due date", "How am I connected?", "In Tickets, add ", "In Tickets, add a due date"),
    # words typed in an empty pill, or after a tip's were sent or dropped, are kept: nothing remembered matches
    ("install docker and", "How am I connected?", "", "install docker and"),
    ("install docker and", "How am I connected?", "Make me a ticketing app", "install docker and"),
    ("a", "How am I connected?", "Make me a ticketing app", "a"),
    # no memory at all (an older caller): as before
    ("Make me a ticketing app", "How am I connected?", None, "Make me a ticketing app"),
])
def test_a_tip_replaces_the_words_an_earlier_tip_put_there_and_never_the_ones_typed(bar, current, text, tip_words, want):
    assert bar.call("summonText", current, text, True, tip_words) == want


def _draft(bar, current, text, tip, tip_words):
    """What the pill takes from a summon, as shell.qml applies it: (the text, whether the cursor stays, what a tip
    put there)."""
    got = bar.call("draftFor", current, text, tip, tip_words)
    got = got.toVariant() if hasattr(got, "toVariant") else got
    return got["text"], got["kept"], got["tipWords"]


def test_a_run_of_tip_buttons_over_an_empty_pill_then_typing_then_another_button(bar):
    """The hand-off over time, as the bar keeps it: the pill's text and what a tip put in it (`tipWords`). A tip's
    button fills an empty pill with the cursor at the end; the next button replaces those words while nobody has
    changed them; the person's own word makes them theirs, and then no button touches them (a typed draft is never
    lost); an app's summon (the Brain's "Ask about this") still replaces whatever is there."""
    text, tip_words = "", ""
    # a press in an empty pill: the words, the cursor at the end, remembered as the tip's
    text, kept, tip_words = _draft(bar, text, "Make me a ticketing app", True, tip_words)
    assert (text, kept, tip_words) == ("Make me a ticketing app", False, "Make me a ticketing app")
    # the card turned and its button pressed, nothing typed: the new words, not a silent press
    text, kept, tip_words = _draft(bar, text, "How am I connected?", True, tip_words)
    assert (text, kept, tip_words) == ("How am I connected?", False, "How am I connected?")
    # the person adds a word: the pill's words are theirs now
    text += " today"
    text, kept, tip_words = _draft(bar, text, "Make me a ticketing app", True, tip_words)
    assert (text, kept, tip_words) == ("How am I connected? today", True, "")
    text, kept, tip_words = _draft(bar, text, "In Tickets, add…", True, tip_words)       # and again: still theirs
    assert (text, kept, tip_words) == ("How am I connected? today", True, "")
    # the Brain's "Ask about this" is not a tip: it replaces them, and what it put is nobody's tip words
    text, kept, tip_words = _draft(bar, text, "About ~/Documents/lease.pdf: ", False, tip_words)
    assert (text, kept, tip_words) == ("About ~/Documents/lease.pdf: ", False, "")
    # and a button after that keeps it, because it is not a tip's
    text, kept, tip_words = _draft(bar, text, "How am I connected?", True, tip_words)
    assert (text, kept, tip_words) == ("About ~/Documents/lease.pdf: ", True, "")


def test_a_tip_button_over_a_draft_the_person_typed_changes_nothing_not_even_the_cursor(bar):
    """The person typed before they pressed: the draft stays whole, the cursor stays where it was, and nothing is
    remembered as the tip's (so a second press does not take it either)."""
    for typed in ("install docker and", "a", "In Tickets, add a due date"):
        assert _draft(bar, typed, "Make me a ticketing app", True, "") == (typed, True, "")
        assert _draft(bar, typed, "In Tickets, add…", True, "") == (typed, True, "")
        # what an earlier tip put there is not what is in the pill now
        assert _draft(bar, typed, "How am I connected?", True, "Make me a ticketing app") == (typed, True, "")
    # a button ending in an ellipsis fills the words before it and a space, for the person's detail
    assert _draft(bar, "", "In Tickets, add…", True, "") == ("In Tickets, add ", False, "In Tickets, add ")
    # and the next button, over those untouched words, replaces them
    assert _draft(bar, "In Tickets, add ", "How am I connected?", True, "In Tickets, add ") == (
        "How am I connected?", False, "How am I connected?")
    # nothing to put in: nothing changes, and what a tip put there is still the tip's
    assert _draft(bar, "Make me a ticketing app", "", True, "Make me a ticketing app") == (
        "Make me a ticketing app", True, "Make me a ticketing app")


def test_the_bar_hands_the_tip_flag_to_the_pill_and_takes_the_draft_through_it():
    """shell.qml is Quickshell's, so it cannot load offscreen: the plumbing that must be there is read from its
    source, and what it decides is PillState.draftFor (tested above). The tip's flag goes from the pill's summon to
    the draft before the draft (whose change takes it), the draft is taken through draftFor, the pill's text and
    cursor follow what it says, and the pill remembers what a tip put in it."""
    shell = (SHELL / "shell.qml").read_text()
    assert "onSummoned: (text, tip) => root.summon(text, tip)" in shell
    assert shell.index("root.draftTip = tip === true") < shell.index("root.draft = text")
    assert "pillState.draftFor(input.text, root.draft, root.draftTip, win.tipWords)" in shell
    assert "input.text = taken.text" in shell
    assert "if (!taken.kept) input.cursorPosition = input.text.length" in shell
    assert "win.tipWords = taken.tipWords" in shell


def _hover_line(bar):
    line = bar.item("statusLine")
    centre = line.mapToScene(QtCore.QPointF(line.width() / 2, 6)).toPoint()
    QtTest.QTest.mouseMove(bar.win, centre)
    bar.pump(0.3)


def test_resting_on_the_line_shows_why_and_a_marked_step_always_does(bar):
    bar.call("submit", "make the tunnel")
    bar.send(kind="turn_start", turn=3, prompt="make the tunnel")
    bar.send(kind="status", turn=3, text="Reading wireguard.com", source="step",
             because="The vendor's page says which port the tunnel needs.")
    # Quiet until you rest the mouse on it, and then above the line: the line keeps its size, so nothing moves
    # from under the pointer (and the bar's window is not resized).
    line = bar.item("statusLine")
    size = (line.height(), line.mapToScene(QtCore.QPointF(0, 0)).y())
    assert not bar.shown("because") and not bar.shown("whyCard")
    _hover_line(bar)
    assert bar.shown("whyCard") and bar.text("whyText") == "The vendor's page says which port the tunnel needs."
    assert (line.height(), line.mapToScene(QtCore.QPointF(0, 0)).y()) == size
    card = bar.item("whyCard")
    assert card.mapToScene(QtCore.QPointF(0, card.height())).y() <= size[1]
    bar.snap("4-why-above-the-line")
    # The agent's own words take the line; the reason stays to be read.
    bar.send(kind="status", turn=3, text="I will set this up with a tunnel.", source="agent")
    assert bar.shown("whyCard") and bar.text("whyText") == "The vendor's page says which port the tunnel needs."
    bar.send(kind="status", turn=3, text="Reading wireguard.com", source="step",
             because="The vendor's page says which port the tunnel needs.")
    QtTest.QTest.mouseMove(bar.win, QtCore.QPoint(5, 5))
    bar.pump(0.3)
    assert not bar.shown("because") and not bar.shown("whyCard")
    # A step that changes the system shows its reason under the command, and what it followed.
    bar.send(kind="status", turn=3, text="Writing wg0.conf", source="step", risk="system",
             command="write /etc/wireguard/wg0.conf", because="Your router hands out 192.168.1.x, so the tunnel uses 10.8.0.x.",
             after={"label": "wireguard.com/quickstart", "kind": "web", "text": "after reading wireguard.com/quickstart"})
    assert bar.shown("command") and bar.shown("because") and bar.shown("after")
    assert bar.text("after") == "after reading wireguard.com/quickstart"
    bar.snap("4-because-and-after")
    # The agent's own words replace them, and so does the next step that has no reason.
    bar.send(kind="status", turn=3, text="Restarting wg-quick", source="step", risk="system", command="systemctl restart wg-quick@wg0")
    assert not bar.shown("because") and not bar.shown("after")
    bar.send(kind="turn_end", turn=3, seconds=4, changed=True, summary="Made the tunnel.")
    assert not bar.shown("because") and bar.pill.property("because") == "" and bar.pill.property("after") == ""


def test_an_answer_flashed_over_a_turn_stays_while_it_is_read(bar):
    bar.call("submit", "install docker")
    bar.send(kind="turn_start", turn=7, prompt="install docker")
    bar.send(kind="status", turn=7, text="Installing docker", source="step")
    bar.send(kind="local", action="panel", phase="done", ok=True, text="Opened the browser.")
    _hover_line(bar)
    bar.pill.setProperty("flashFor", 200)
    bar.pump(0.8)
    assert bar.text() == "Opened the browser."          # not only one with an Undo: anything being read
    # A step that changes the system is not left covered: its line and command are what Esc is for.
    bar.send(kind="status", turn=7, text="Writing daemon.json", source="step", risk="system",
             command="write /etc/docker/daemon.json")
    bar.pump(0.6)
    assert bar.text() == "Writing daemon.json" and bar.shown("command")
    bar.send(kind="local", action="panel", phase="done", ok=True, text="Opened the browser.")
    bar.send(kind="status", turn=7, text="Installing docker", source="step")
    _hover_line(bar)
    bar.pill.setProperty("flashFor", 200)
    bar.pump(0.8)
    assert bar.text() == "Opened the browser."
    QtTest.QTest.mouseMove(bar.win, QtCore.QPoint(5, 5))
    bar.pump(0.8)
    assert bar.text() == "Installing docker"


def test_why_flashes_the_reason_over_the_running_line_long_enough_to_read_it(bar):
    bar.call("submit", "install docker")
    bar.send(kind="turn_start", turn=7, prompt="install docker")
    bar.send(kind="status", turn=7, text="Installing docker", source="step", risk="system", command="sudo pacman -S docker",
             because="Docker is not installed yet.")
    bar.send(kind="local", action="why", phase="done", ok=True, text="Docker is not installed yet.")
    assert bar.text() == "Docker is not installed yet." and bar.pill.property("flashFor") == 8000
    assert bar.pill.property("line") == "Installing docker"
    bar.send(kind="local", action="panel", phase="done", ok=True, text="Opened the browser.")
    assert bar.pill.property("flashFor") == 3500


# -- the picture above the line --

def _diagram(**over):
    from bombadil import cards
    spec = {"shape": "chain", "title": "How a VPN works", "nodes": [{"label": "Laptop"}, {"label": "Tunnel", "state": "new"},
                                                                  {"label": "Internet"}], "say": "Everything goes through the tunnel."}
    spec.update(over)
    card, errors = cards.validate_diagram(spec)
    assert card is not None, errors
    return {**card, "id": over.get("id", "card-1")}


def _card_event(bar, card, turn=None):
    bar.send(kind="card", turn=turn, card=card)


def test_a_card_event_draws_the_picture_above_the_line(bar):
    _card_event(bar, _diagram())
    assert bar.shown("cardHost") and bar.text("cardTitle") == "How a VPN works"
    assert bar.text("cardSource") == "drawn by the agent"
    assert bar.text("cardSay") == "Everything goes through the tunnel."
    assert bar.items("box-n1") and bar.items("box-n3")
    # It sits above the status line, over the pill (once it has finished rising into place).
    bar.pump(0.3)
    assert bar.item("cardHost").mapToScene(QtCore.QPointF(0, 0)).y() < bar.item("statusLine").mapToScene(QtCore.QPointF(0, 0)).y() + 1
    bar.snap("card-agent")
    assert bar.warnings == []


def test_the_card_makes_room_at_once_so_the_bars_window_is_resized_once_not_every_frame(bar):
    # The bar's window is as tall as its contents. A height that grew over a few frames resized it
    # every frame, and on the compositor the pill jumped about while it caught up.
    _card_event(bar, _diagram())
    host = bar.item("cardHost")
    first = host.property("implicitHeight")
    assert first > 100
    bar.pump(0.5)
    assert host.property("implicitHeight") == first
    bar.call("dismissCard")
    bar.pump(0.06)
    assert host.property("implicitHeight") == first and host.property("opacity") < 1     # still there, fading out
    bar.pump(0.4)
    assert host.property("implicitHeight") == 0 and not bar.shown("cardHost")


def test_the_agents_words_on_the_line_start_at_a_word_not_in_the_middle_of_one(bar):
    said = ("A VPN builds an encrypted tunnel to a server, so your network cannot read your traffic and websites see "
            "the server's address instead of yours. The catch is that you are trusting the VPN company, which can "
            "see the traffic that comes out of its server.")
    bar.call("submit", "how does a vpn work")
    bar.send(kind="turn_start", turn=1, prompt="how does a vpn work")
    bar.send(kind="status", turn=1, text="Drawing a picture", source="step")
    bar.send(kind="status", turn=1, text=said, source="agent")
    shown = bar.text()
    line = bar.item("line")
    assert shown.startswith("…") and said.endswith(shown[1:])
    assert said[len(said) - len(shown) + 1 - 1] == " " and shown[1] != " "      # a whole word follows the "…"
    assert line.property("contentWidth") <= line.property("width") and shown.endswith("its server.")
    # More room shows more words; a line that fits shows all of it.
    bar.send(kind="status", turn=1, text="and it is ready to use.", source="agent")
    assert bar.text() == "and it is ready to use."
    # When the turn is over the whole answer is there, wrapped.
    bar.send(kind="result", turn=1, ok=True, text=said)
    bar.send(kind="turn_end", turn=1, seconds=4, changed=False, summary=said)
    assert bar.text() == said
    assert bar.warnings == []


def test_a_picture_the_machine_drew_says_so(bar):
    import test_sysmap as fixtures

    from bombadil import sysmap
    card = sysmap.capture_boot(fixtures.fake({"systemd-analyze critical-chain": fixtures.CHAIN,
                                              "systemd-analyze time": fixtures.TIME}))["card"]
    _card_event(bar, {**card, "id": "card-2"})
    assert bar.text("cardSource") == "from this machine"
    assert bar.items("step-u7")
    bar.snap("card-machine")
    assert bar.warnings == []


def test_a_newer_card_replaces_the_older_and_the_next_turn_clears_it(bar):
    _card_event(bar, _diagram())
    _card_event(bar, _diagram(title="What changed", id="card-2"))
    assert bar.text("cardTitle") == "What changed" and bar.pill.property("card")["id"] == "card-2"
    bar.send(kind="turn_start", turn=2, prompt="go on")
    assert bar.pill.property("card") is None
    bar.pump(0.4)
    assert not bar.shown("cardHost")


def test_a_half_drawn_card_grows_in_place_and_the_finished_one_takes_its_id(bar):
    from bombadil import cards
    half = cards.partial_diagram('{"shape": "chain", "title": "How a VPN works", "nodes": [{"label": "Laptop"}, {"label": "Tun')
    _card_event(bar, {**half, "id": "stream-t1"}, turn=1)
    assert bar.text("cardSource") == "drawing…" and bar.items("box-n1") and not bar.items("box-n2")
    _card_event(bar, {**_diagram(), "id": "stream-t1"}, turn=1)
    assert bar.text("cardSource") == "drawn by the agent" and bar.items("box-n3")
    # A call that failed takes its half back; one that is not showing stays.
    _card_event(bar, {**half, "id": "stream-t2"}, turn=1)
    bar.send(kind="card", turn=1, card={"id": "stream-t1", "gone": True})
    assert bar.pill.property("card")["id"] == "stream-t2"
    bar.send(kind="card", turn=1, card={"id": "stream-t2", "gone": True})
    assert bar.pill.property("card") is None


def test_a_connection_lost_mid_drawing_takes_the_half_picture_away(bar):
    from bombadil import cards
    half = cards.partial_diagram('{"shape": "chain", "title": "How a VPN works", "nodes": [{"label": "Laptop"}, {"label": "Tun')
    _card_event(bar, {**half, "id": "stream-t1"}, turn=1)
    bar.call("lost")
    assert bar.pill.property("card") is None
    _card_event(bar, _diagram())
    bar.call("lost")
    assert bar.pill.property("card") is not None     # a finished picture is still true


def test_the_cross_puts_it_away_and_so_does_esc(bar):
    _card_event(bar, _diagram())
    bar.click("cardClose")
    assert bar.pill.property("card") is None
    _card_event(bar, _diagram(id="card-2"))
    bar.call("dismiss")
    assert bar.pill.property("card") is None


def test_a_receipt_fades_with_the_closing_line_but_a_picture_you_asked_for_stays(bar):
    bar.send(kind="turn_start", turn=1, prompt="start the vpn")
    bar.send(kind="turn_end", turn=1, seconds=3, changed=False, summary="Started the VPN.")
    _card_event(bar, {**_diagram(title="Network, before and after"), "receipt": True}, turn=1)
    assert bar.pill.property("fadeAfter") >= 15000          # read the two together
    bar.call("fade")
    assert bar.pill.property("card") is None and bar.pill.property("mode") == "idle"
    _card_event(bar, _diagram(id="card-2"))
    bar.send(kind="local", turn=None, action="picture", phase="done", ok=True, text="Here is how you are connected.")
    assert bar.pill.property("fadeAfter") == 8000
    bar.call("fade")
    assert bar.pill.property("card") is not None and bar.pill.property("mode") == "idle"


def test_a_picture_you_asked_for_keeps_its_line_so_the_picture_does_not_drop_when_the_line_goes(bar):
    # The picture sits above the line: when the line faded, the picture (and its ×) dropped by the line's height.
    bar.send(kind="local", turn=None, action="picture", target="boot", phase="done", ok=True, text="Showing what starts when you boot.")
    _card_event(bar, _diagram())
    bar.pill.setProperty("fadeAfter", 200)
    bar.pump(1.0)
    assert bar.pill.property("mode") == "local" and bar.shown("line")           # long past its time, still there
    assert not bar.item("statusLine").findChild(QtCore.QObject, "lineTimer").property("running")   # nothing to tick for while it is held
    top = bar.item("cardHost").mapToScene(QtCore.QPointF(0, 0)).y()
    bar.pump(0.5)
    assert bar.item("cardHost").mapToScene(QtCore.QPointF(0, 0)).y() == top
    bar.click("cardClose")                                                      # the picture goes; so does its sentence
    bar.pump(1.0)
    assert bar.pill.property("card") is None and bar.pill.property("mode") == "idle"
    # A line with no picture fades as it always did, and a receipt fades with its line.
    bar.send(kind="local", turn=None, action="app", target="passwords", phase="done", ok=True, text="Opened Passwords.")
    bar.pill.setProperty("fadeAfter", 200)
    bar.pump(1.0)
    assert bar.pill.property("mode") == "idle"


def test_a_receipt_still_goes_with_its_line_by_the_clock(bar):
    bar.send(kind="turn_start", turn=2, prompt="restart the vpn")
    bar.send(kind="turn_end", turn=2, seconds=3, changed=False, summary="Restarted the VPN.")
    _card_event(bar, {**_diagram(title="Network, before and after"), "receipt": True}, turn=2)
    bar.pump(0.5)
    assert bar.pill.property("card") is not None and bar.pill.property("mode") == "closing"
    bar.pill.setProperty("fadeAfter", 200)
    bar.pump(1.0)
    assert bar.pill.property("card") is None and bar.pill.property("mode") == "idle"


def test_a_full_screen_window_puts_the_picture_away_and_it_comes_back(bar):
    _card_event(bar, _diagram())
    bar.pump(0.4)
    host = bar.item("cardHost")
    assert bar.shown("cardHost") and host.property("implicitHeight") > 100
    host.setProperty("suppressed", True)
    bar.pump(0.5)
    assert not bar.shown("cardHost") and host.property("implicitHeight") == 0
    assert bar.pill.property("card") is not None                      # put away, not dismissed
    host.setProperty("suppressed", False)
    bar.pump(0.5)
    assert bar.shown("cardHost") and host.property("implicitHeight") > 100
    assert bar.warnings == []


def test_a_picture_that_fails_puts_the_old_one_away_but_a_failed_click_does_not(bar):
    _card_event(bar, _diagram())
    bar.send(kind="local", turn=None, action="picture", target="boot", phase="start", text="Drawing your boot")
    assert bar.pill.property("card") is not None                # still there while the new one is read
    bar.send(kind="local", turn=None, action="picture", target="boot", phase="done", ok=False,
             text="Could not read the boot: systemd-analyze took longer than expected.")
    assert bar.pill.property("card") is None
    assert bar.pill.property("source") == "error"
    _card_event(bar, _diagram(id="card-2"))
    bar.send(kind="local", turn=None, action="open", target="nginx.service", phase="done", ok=False, text="Could not open nginx.service.")
    assert bar.pill.property("card") is not None                # the picture is still true; only the click failed


def test_a_window_the_launcher_opens_puts_the_picture_away_but_hiding_one_does_not(bar):
    # The picture sits over the middle of the screen, where a window opens: the Brain's list was under it.
    def opened(action, verb, ok=True, phase="done"):
        _card_event(bar, _diagram())
        bar.send(kind="local", turn=None, action=action, target="x", verb=verb, phase=phase, ok=ok, text="Opened.")
        return bar.pill.property("card") is None
    for action in ("brain", "app", "panel"):
        assert opened(action, "open"), action
    assert not opened("brain", "open", ok=False)                 # nothing opened: the picture is still true
    assert not opened("brain", "open", phase="start")           # it goes once the window is up
    assert not opened("panel", "hide") and not opened("app", "close")
    assert not opened("open", "open")                           # a click on a box in the picture keeps it
    assert not opened("undo", "open")


def test_a_window_that_opens_puts_the_picture_away_unless_it_is_new_or_you_just_clicked_in_it(bar):
    # Super+Enter with a picture up: the picture would sit over the terminal, at the 360 px a window
    # narrows the pill to. (DeskState says "a window opened"; the desk tests cover that half.)
    _card_event(bar, _diagram(nodes=[{"label": "NetworkManager", "opens": {"kind": "unit", "value": "NetworkManager.service"}}]))
    bar.call("windowOpened")
    assert bar.pill.property("card") is not None                  # drawn a moment ago: its own ask's window
    bar.pill.setProperty("cardAt", 0)
    bar.pump(0.5)
    bar.click("box-n1")                                           # a click in the picture opens a window
    bar.call("windowOpened")
    assert bar.pill.property("card") is not None
    bar.pill.setProperty("clickedAt", 0)
    bar.call("windowOpened")                                      # a window nobody clicked for
    assert bar.pill.property("card") is None
    bar.call("windowOpened")                                      # and with no picture there is nothing to do
    half = {"type": "diagram", "id": "stream-t1", "partial": True, "shape": "chain", "title": "A VPN", "nodes": [{"id": "n1", "label": "Laptop"}]}
    _card_event(bar, half, turn=1)
    bar.pill.setProperty("cardAt", 0)
    bar.call("windowOpened")
    assert bar.pill.property("card") is not None                  # a picture still being drawn goes on
    assert bar.warnings == []


def test_hovering_the_picture_keeps_the_line_from_fading(bar):
    _card_event(bar, _diagram())
    it = bar.item("cardHost")
    centre = it.mapToScene(QtCore.QPointF(it.width() / 2, it.height() / 2)).toPoint()
    QtTest.QTest.mouseMove(bar.win, centre)
    bar.pump(0.2)
    assert bar.pill.property("hovers") >= 1
    QtTest.QTest.mouseMove(bar.win, QtCore.QPoint(2, 2))
    bar.pump(0.2)
    assert bar.pill.property("hovers") == 0


def test_a_box_that_names_a_thing_opens_it_through_agentd(bar):
    _card_event(bar, _diagram(nodes=[{"label": "NetworkManager", "opens": {"kind": "unit", "value": "NetworkManager.service"}},
                                     {"label": "Turn 3", "opens": {"kind": "turn", "value": "3"}},
                                     {"label": "Nothing to open"}]))
    bar.pump(0.5)       # the card grows and fades in; a click lands on the box only once it has stopped moving
    before = len(bar.sent)
    bar.click("box-n1")
    assert bar.sent[before:] == [{"type": "open", "kind": "unit", "value": "NetworkManager.service"}]
    bar.click("box-n2")
    assert bar.sent[-1] == {"type": "details", "turn": 3}
    n = len(bar.sent)
    bar.click("box-n3")
    assert len(bar.sent) == n


def test_nothing_is_sent_to_agentd_while_it_is_away(bar):
    _card_event(bar, _diagram(nodes=[{"label": "NetworkManager", "opens": {"kind": "unit", "value": "NetworkManager.service"}}]))
    bar.call("lost")
    n = len(bar.sent)
    bar.click("box-n1")
    assert len(bar.sent) == n and bar.pill.property("flash") == "Not connected to the agent yet."


@pytest.mark.parametrize("card", [None, 3, "a string", {"type": "checklist", "id": "x"}, {"gone": True}])
def test_odd_cards_change_nothing(bar, card):
    _card_event(bar, _diagram())
    bar.send(kind="card", turn=None, card=card)
    assert bar.pill.property("card")["id"] == "card-1" and bar.warnings == []


def test_a_tall_picture_scrolls_inside_the_bar_instead_of_running_off_the_screen(bar):
    nodes = [{"id": f"s{i}", "label": f"Step {i}"} for i in range(1, 13)]
    links = [{"from": f"s{i}", "to": f"s{i + 1}"} for i in range(1, 12)]
    _card_event(bar, _diagram(shape="layers", nodes=nodes, links=links))
    bar.pump(0.4)
    scroll = bar.item("cardScroll")
    assert scroll.property("contentHeight") > scroll.property("height") >= 100
    assert bar.item("cardHost").property("height") <= 520 + 40
    bar.snap("card-tall")


CHOOSE = {"type": "setup", "state": "choose", "line": "Which AI should run this computer?", "tone": "ask",
              "actions": [{"id": "provider:claude", "label": "Claude", "style": "big"},
                       {"id": "provider:codex", "label": "Codex", "style": "big"}]}


def test_first_boot_asks_which_ai_with_two_big_chips(bar):
    bar.send(**CHOOSE)
    assert bar.text() == "Which AI should run this computer?"
    assert [label for label, _ in bar.chips()] == ["Claude", "Codex"]
    assert bar.chips()[0][1].height() > 40
    bar.snap("setup-1-choose")
    bar.click_item(bar.chips()[0][1])
    assert bar.sent[-1] == {"type": "setup_action", "id": "provider:claude"}


def test_a_prompt_before_the_ai_is_ready_waits_without_on_it(bar):
    bar.send(**CHOOSE)
    assert bar.call("submit", "make me a password manager") is True
    assert bar.sent[-1] == {"type": "prompt", "text": "make me a password manager"}
    assert bar.text() == "Which AI should run this computer?" and bar.pill.property("mode") == "setup"
    bar.send(kind="queued", turn=1, prompt="make me a password manager")
    assert bar.shown("queuedChip")
    bar.snap("setup-2-waiting-prompt")


def test_signing_in_says_where_and_esc_calls_it_off(bar):
    bar.send(type="setup", state="signing_in", line="Sign in to Claude in the browser", tone="step",
             actions=[{"id": "cancel", "label": "Cancel", "style": "quiet"}], phase="waiting", view="shown")
    assert bar.text() == "Sign in to Claude in the browser"
    assert [label for label, _ in bar.chips()] == ["Cancel"]
    assert bar.pill.property("stoppable") is True
    bar.snap("setup-3-signing-in")
    bar.call("stop")
    assert bar.sent[-1] == {"type": "stop"}
    bar.send(type="setup", state="signing_in", line="The Claude sign-in is waiting in the browser", tone="step",
             actions=[{"id": "show", "label": "Show sign-in", "style": "primary"},
                      {"id": "cancel", "label": "Cancel", "style": "quiet"}], phase="waiting", view="hidden")
    assert [label for label, _ in bar.chips()] == ["Show sign-in", "Cancel"]
    bar.snap("setup-4-hidden")
    before = bar.win.property("handOffs")
    bar.click_item(bar.chips()[0][1])
    assert bar.sent[-1] == {"type": "setup_action", "id": "show"}
    # The page that slides in takes the keyboard: typed passwords must not land in the pill.
    assert bar.win.property("handOffs") == before + 1
    bar.click_item(bar.chips()[1][1])
    assert bar.sent[-1] == {"type": "setup_action", "id": "cancel"}
    assert bar.win.property("handOffs") == before + 1   # cancelling opens nothing


def test_offline_and_failures_read_as_errors(bar):
    bar.send(type="setup", state="offline", line="No internet. Connect to a network to sign in to Claude.",
             tone="error", actions=[{"id": "wifi", "label": "Wi-Fi", "style": "primary"},
                                    {"id": "signin", "label": "Try again", "style": "quiet"}])
    assert bar.item("statusLine").property("edge").name() == THEME["bad"]
    assert [label for label, _ in bar.chips()] == ["Wi-Fi", "Try again"]
    bar.snap("setup-5-offline")
    bar.send(type="setup", state="signed_out", line="The Claude sign-in timed out.", tone="error",
             actions=[{"id": "signin", "label": "Sign in", "style": "primary"}])
    assert bar.text() == "The Claude sign-in timed out." and bar.pill.property("stoppable") is False
    bar.pump(0.3)
    assert bar.pill.property("mode") == "setup"   # it stays until signed in; nothing fades it


def test_signed_in_is_said_once_and_fades(bar):
    bar.send(type="setup", state="signing_in", line="Finishing the Claude sign-in", tone="step", actions=[])
    bar.send(type="setup", state="ready", line="Signed in to Claude. Ask me for anything.", tone="done", actions=[])
    assert bar.text() == "Signed in to Claude. Ask me for anything."
    assert bar.pill.property("mode") == "local" and not bar.chips()
    bar.snap("setup-6-signed-in")
    bar.pill.setProperty("lineAt", bar.pill.property("lineAt") - 9000)
    bar.pump(0.6)
    assert bar.pill.property("mode") == "idle"


def test_a_setup_line_and_its_chips_go_when_agentd_does_and_come_back_with_it(bar):
    signed_out = dict(type="setup", state="signed_out", line="Sign in to Claude to start.", tone="step",
                      actions=[{"id": "signin", "label": "Sign in", "style": "primary"}])
    bar.send(**signed_out)
    assert bar.text() == "Sign in to Claude to start." and [label for label, _ in bar.chips()] == ["Sign in"]
    bar.call("lost")
    assert bar.text() == "" and not bar.chips()     # a chip pressed now would reach nobody
    bar.send(**signed_out)                          # agentd is back and says it again
    assert bar.text() == "Sign in to Claude to start." and [label for label, _ in bar.chips()] == ["Sign in"]


def test_the_seconds_counter_counts_only_while_a_turn_works(bar):
    # Its text is bound to the count, and a Text that changes asks the window to be drawn again, hidden or
    # not: a count that went on behind a setup line made the bar redraw once a second on an idle machine.
    line = bar.item("statusLine")
    bar.send(type="setup", state="signed_out", line="Sign in to Claude to start.", tone="step",
             actions=[{"id": "signin", "label": "Sign in", "style": "primary"}])
    line.setProperty("now", line.property("now") + 5000.0)    # (bindings follow at once; the timer would reset it)
    assert line.property("seconds") == 0
    bar.call("submit", "!ls")                               # (a launcher word runs even before sign-in)
    bar.send(kind="turn_start", turn=1, prompt="!ls")
    assert bar.pill.property("mode") == "working"
    line.setProperty("now", bar.pill.property("startedAt") + 5000.0)
    assert line.property("seconds") == 5


def test_a_turn_keeps_its_line_and_the_setup_comes_back_after(bar):
    signed_out = {"type": "setup", "state": "signed_out", "line": "Sign in to Claude to start.", "tone": "step",
                      "actions": [{"id": "signin", "label": "Sign in", "style": "primary"}]}
    bar.send(**signed_out)
    bar.call("submit", "!ls")
    bar.send(kind="turn_start", turn=1, prompt="!ls")
    bar.send(**signed_out)
    assert bar.text() == "On it" and not bar.chips()
    bar.send(kind="result", turn=1, ok=True, text="Apps  Documents")
    bar.send(kind="turn_end", turn=1, seconds=0.1, changed=False, summary="")
    assert bar.text() == "Apps  Documents"
    bar.call("dismiss")
    assert bar.text() == "Sign in to Claude to start." and [label for label, _ in bar.chips()] == ["Sign in"]


def test_a_line_that_fades_before_sign_in_brings_the_setup_back_and_leaves_a_picture_you_asked_for(bar):
    bar.send(type="setup", state="signed_out", line="Sign in to Claude to start.", tone="step",
             actions=[{"id": "signin", "label": "Sign in", "style": "primary"}])
    bar.send(kind="local", turn=None, action="picture", phase="done", ok=True, text="Showing how you're connected.")
    _card_event(bar, _diagram())
    bar.call("fade")                 # the line's own timer, not Esc
    assert bar.text() == "Sign in to Claude to start." and bar.pill.property("card") is not None
    bar.call("dismiss")
    assert bar.pill.property("card") is None


READY = {"type": "setup", "state": "ready", "tone": "done", "actions": []}


def test_switching_to_another_ai_says_so(bar):
    bar.send(**READY, line="")
    bar.send(**READY, line="Codex is ready. Ask me for anything.")
    assert bar.text() == "Codex is ready. Ask me for anything." and bar.pill.property("mode") == "local"


def test_a_bar_that_starts_later_does_not_announce_an_old_sign_in(bar):
    bar.send(**READY, line="Signed in to Claude. Ask me for anything.")   # the greeting of a restarted bar
    assert bar.pill.property("mode") == "idle"


def test_a_prompt_before_the_ai_is_ready_brings_the_setup_line_back_over_a_finished_one(bar):
    bar.send(**CHOOSE)
    bar.call("submit", "!echo hi")
    bar.send(kind="turn_start", turn=1, prompt="!echo hi")
    bar.send(kind="result", turn=1, ok=True, text="hi")
    bar.send(kind="turn_end", turn=1, seconds=0.1, changed=True, summary="Ran it")
    assert bar.pill.property("mode") == "closing"
    bar.call("submit", "make me an app")
    assert bar.pill.property("mode") == "setup" and [label for label, _ in bar.chips()] == ["Claude", "Codex"]


def feed(bar, **msg):
    QtCore.QMetaObject.invokeMethod(bar.win, "feed", QtCore.Q_ARG("QVariant", json.dumps(msg)))
    bar.pump()


def _notice(bar, **over):
    feed(bar, **{"type": "notice", "id": 1, "source": "mail", "line": "x", "tone": "ask", "ttl": 0, "at": 1.0,
                 "actions": [], **over})


def _asked_for(bar, id=1, line="Call the dentist", **over):
    _notice(bar, id=id, source="autopilot", line=line, tone="done", keep=True, **over)


def test_what_you_asked_to_be_told_does_not_wait_for_a_sign_in(bar):
    bar.send(type="setup", state="signed_out", line="Claude is signed out.", actions=[])
    assert bar.pill.property("mode") == "setup"
    _notice(bar, id=9, line="New mail from Sam", tone="ask")
    assert not bar.pill.property("noticeShown")               # news waits, as it did
    _asked_for(bar)
    assert bar.text() == "Call the dentist"
    bar.call("dismissNotice", 1)
    assert bar.text() == "Claude is signed out."
    assert not bar.warnings


def test_what_you_asked_to_be_told_comes_over_a_line_that_stays_for_its_card(bar):
    bar.send(kind="local", turn=None, action="autopilot", phase="done", ok=True, text="1 thing runs on its own.")
    _card_event(bar, _diagram())
    bar.pill.setProperty("fadeAfter", 400)
    _asked_for(bar)
    assert bar.text() == "1 thing runs on its own."           # an answer is read first
    bar.pump(1.0)
    assert bar.text() == "Call the dentist" and bar.pill.property("card") is not None
    bar.call("dismissNotice", 1)
    bar.pump(0.1)
    assert bar.text() == "1 thing runs on its own."
    assert not bar.item("statusLine").findChild(QtCore.QObject, "lineTimer").property("running")
    # A new answer has its own time again.
    bar.send(kind="local", turn=None, action="autopilot", phase="done", ok=True, text="Paused: The site.")
    bar.pill.setProperty("fadeAfter", 60000)
    _asked_for(bar, id=2)
    bar.pump(0.5)
    assert bar.text() == "Paused: The site."
    assert not bar.warnings


def test_what_you_asked_to_be_told_shows_for_a_moment_while_a_turn_runs_and_after_it(bar):
    bar.send(kind="turn_start", turn=1, prompt="install blender")
    bar.send(kind="status", turn=1, text="Installing Blender", source="step")
    _asked_for(bar, id=1, line="An old one", at=time.time() - 3600)     # (a bar that connects is sent what waits)
    assert bar.text() == "Installing Blender"
    _asked_for(bar, id=2, at=time.time())
    assert bar.text() == "Call the dentist" and bar.pill.property("mode") == "working"
    bar.pill.setProperty("flashFor", 200)
    bar.pump(0.6)
    assert bar.text() == "Installing Blender"
    bar.send(kind="turn_end", turn=1, seconds=3, changed=False, summary="Installed Blender.")
    assert bar.text() == "Installed Blender."
    bar.pill.setProperty("fadeAfter", 100)
    bar.pump(0.6)
    assert bar.text() == "Call the dentist"                   # still there, until it is put away
    assert not bar.warnings


def test_a_line_that_counts_the_minutes_down_is_one_piece_of_news_during_a_turn(bar):
    bar.send(kind="turn_start", turn=1, prompt="install blender")
    bar.send(kind="status", turn=1, text="Installing Blender", source="step")
    at = time.time()
    _asked_for(bar, line="Design review in 5 min", at=at)
    assert bar.text() == "Design review in 5 min"
    bar.pill.setProperty("flashFor", 200)
    bar.pump(0.6)
    _asked_for(bar, line="Design review in 4 min", at=at)
    assert bar.text() == "Installing Blender"                 # the turn's line is not taken again each minute
    bar.send(kind="turn_end", turn=1, seconds=3, changed=False, summary="Installed Blender.")
    bar.pill.setProperty("fadeAfter", 100)
    bar.pump(0.6)
    assert bar.text() == "Design review in 4 min"             # and it says the minutes that are left
    assert not bar.warnings


def test_what_you_asked_to_be_told_is_before_the_news_and_after_a_warning(bar):
    now = time.time()
    _asked_for(bar, id=1, at=now - 60)
    _notice(bar, id=2, line="New mail", at=now)
    assert bar.text() == "Call the dentist"
    _notice(bar, id=3, line="That was not your press on Send", tone="error", at=now - 90)
    assert bar.text() == "That was not your press on Send"


def test_every_screens_line_shows_the_same_notice_and_the_cross_on_one_puts_it_away_on_all(bar):
    bar.win.setProperty("screens", 2)
    bar.pump(0.2)
    feed(bar, type="notice", id=1, source="mail", line="Priya Shah: Launch date", tone="ask", ttl=300, at=1.0,
         actions=[{"id": "reply", "label": "Reply", "style": "primary"}])
    bar.pump(0.3)
    assert [it.property("text") for it in bar.items("line")] == ["Priya Shah: Launch date"] * 2
    assert len(bar.items("noticeChip")) == 2
    bar.click_item(bar.items("noticeDismiss")[0])
    bar.pump(0.4)
    assert bar.sent[-1] == {"type": "notice_dismiss", "id": 1}
    assert bar.items("noticeChip") == [] and not any(it.isVisible() for it in bar.items("statusLine", visible_only=False))


def test_a_notice_does_not_move_the_turn_line_or_the_setup_chips_around_it(bar):
    feed(bar, type="notice", id=1, source="mail", line="Priya Shah: Launch date", tone="ask", ttl=0, at=1.0,
         actions=[{"id": "reply", "label": "Reply", "style": "primary"}])
    bar.send(**CHOOSE)
    assert bar.text() == "Which AI should run this computer?" and bar.items("noticeChip") == []
    assert [label for label, _ in bar.chips()] == ["Claude", "Codex"]
    bar.send(type="setup", state="ready", tone="done", actions=[], line="")
    assert bar.text() == "Priya Shah: Launch date" and bar.chips() == []
    assert len(bar.items("noticeChip")) == 1


def test_a_notice_that_ends_while_one_screen_reads_it_stays_on_all_until_the_pointer_leaves(bar):
    bar.win.setProperty("screens", 2)
    bar.pump(0.2)
    feed(bar, type="notice", id=1, source="mail", line="Priya Shah: Launch date", tone="ask", ttl=300, at=1.0,
         actions=[{"id": "reply", "label": "Reply", "style": "primary"}])
    bar.pump(0.3)
    first = min(bar.items("statusLine"), key=lambda it: it.mapToScene(QtCore.QPointF(0, 0)).y())
    QtTest.QTest.mouseMove(bar.win, first.mapToScene(QtCore.QPointF(first.width() / 2, first.height() / 2)).toPoint())
    bar.pump(0.2)
    assert bar.pill.property("hovers") == 1
    feed(bar, type="notice_end", id=1)
    bar.pump(0.3)
    # agentd let go of it; the one being read stays, on both screens, without chips that would do nothing.
    assert [it.property("text") for it in bar.items("line")] == ["Priya Shah: Launch date"] * 2
    assert bar.items("noticeChip") == []
    QtTest.QTest.mouseMove(bar.win, QtCore.QPoint(5, 5))
    bar.pump(0.8)
    assert not any(it.isVisible() for it in bar.items("statusLine", visible_only=False))


# -- the cards that come from the person's connections (message, task, list), at the pill's level --

def _connect_card(kind="message", id="msg:n1", **over):
    """A card as agentd sends it, made by the validator that guards the bar."""
    from bombadil import cards
    base = {
        "message": {"type": "message", "id": id, "title": "Priya Shah in #launch", "source": "connect", "say": "Reply.",
                    "thread": [{"ref": "slack:w1/C1/1", "from": "Priya Shah", "text": "Can we lock the 14th?",
                                "ts": time.time() - 30, "mine": False, "unread": True}],
                    "reply": {"proposal": "p1", "kind": "slack_reply", "target": "slack:w1/C1/1", "where": "#launch",
                              "content": "", "warnings": [], "fingerprint": "", "ready": False, "state": "open",
                              "by": "person", "receipt": None, "note": ""}},
        "list": {"type": "list", "id": id, "title": "Unread messages", "source": "connect", "say": "Two unread.",
                 "rows": [{"id": "r1", "title": "Priya Shah in #launch", "sub": "Can we lock the 14th?", "when": "",
                           "state": "new", "actions": [], "opens": {"kind": "card", "value": "msg:n1"}}]},
    }[kind]
    out, errors = cards.accept({**base, **over})
    assert out is not None, errors
    return out


def _card_id(bar):
    card = bar.pill.property("card")
    card = card.toVariant() if hasattr(card, "toVariant") else card
    return card["id"] if card else None


def _snapshot(bar):
    value = bar.call("snapshot")
    return value.toVariant() if hasattr(value, "toVariant") else value


def _feed(bar, **msg):
    QtCore.QMetaObject.invokeMethod(bar.win, "feed", QtCore.Q_ARG("QVariant", json.dumps(msg)))
    bar.pump()


def test_one_card_at_a_time_whatever_its_kind_and_a_gone_for_an_older_one_takes_nothing(bar):
    _card_event(bar, _diagram())
    _feed(bar, type="card", card=_connect_card())
    assert _card_id(bar) == "msg:n1" and bar.shown("messageFace") and not bar.shown("cardDiagram")
    _feed(bar, type="card", card=_connect_card("list", id="list:unread"))
    assert _card_id(bar) == "list:unread" and bar.shown("listFace") and not bar.shown("messageFace")
    _feed(bar, type="card", card={"id": "msg:n1", "gone": True})
    assert _card_id(bar) == "list:unread"
    _feed(bar, type="card", card={"id": "list:unread", "gone": True})
    assert bar.pill.property("card") is None
    assert bar.warnings == []


def test_a_card_of_the_connections_without_an_id_is_not_drawn(bar):
    _feed(bar, type="card", card={"type": "message", "title": "No id", "thread": []})
    _feed(bar, type="card", card={"type": "list", "id": "", "title": "Empty id", "rows": []})
    assert bar.pill.property("card") is None and not bar.shown("cardHost")


def test_the_line_state_says_where_a_cards_draft_stands_for_the_smoke_and_the_desktop_test(bar):
    _feed(bar, type="card", card=_connect_card())
    assert _snapshot(bar)["card"] == {"id": "msg:n1", "type": "message", "title": "Priya Shah in #launch",
                                "draft": {"proposal": "p1", "state": "open", "ready": False}}
    _feed(bar, type="card", card=_connect_card("list", id="list:unread"))
    assert _snapshot(bar)["card"]["draft"] is None


def test_a_row_that_opens_a_thread_is_a_reply_but_the_cards_own_way_out_is_not(bar):
    _feed(bar, type="card", card=_connect_card("list", id="list:unread"))
    bar.call("cardAction", "list:unread", "open", "", None)           # "Open in Slack" on the card itself
    _feed(bar, type="card", card=_connect_card())
    assert bar.win.property("keys") == 0
    _feed(bar, type="card", card=_connect_card("list", id="list:unread"))
    bar.call("cardAction", "list:unread", "open", "r1", None)         # a row that opens a thread
    _feed(bar, type="card", card=_connect_card())
    assert bar.win.property("keys") == 1
    assert [m for m in bar.sent if m["type"] == "card_action"] == [
        {"type": "card_action", "card": "list:unread", "action": "open"},
        {"type": "card_action", "card": "list:unread", "action": "open", "row": "r1"}]


def test_what_the_person_copies_goes_with_the_card_action_and_nothing_else_does(bar):
    _feed(bar, type="card", card=_connect_card())
    bar.call("copyOpen", "msg:n1", "Yes, the 14th.")
    bar.call("cardAction", "msg:n1", "dismiss", "", 42)
    assert [m for m in bar.sent if m["type"] == "card_action"] == [
        {"type": "card_action", "card": "msg:n1", "action": "copy_open", "text": "Yes, the 14th."},
        {"type": "card_action", "card": "msg:n1", "action": "dismiss"}]


OFFERS = [{"id": "back", "label": "Restart and go back", "primary": False},
          {"id": "restart", "label": "Restart", "primary": True}]


def test_an_updates_buttons_sit_under_its_closing_line_and_stay(bar):
    bar.call("submit", "update")
    bar.send(kind="turn_start", turn=1, prompt="Update")
    bar.send(kind="turn_end", turn=1, seconds=90, changed=True, stopped=False, offers=OFFERS,
             closing="Updated the kernel. Restart to finish: new kernel.")
    assert bar.text() == "Updated the kernel. Restart to finish: new kernel."
    assert bar.shown("offer_back") and bar.shown("offer_restart")
    bar.pump(0.3)
    bar.snap("9-update-done")
    bar.click("offer_restart")
    assert bar.sent[-1] == {"type": "offer", "turn": 1, "id": "restart"}


def test_a_stopped_update_offers_to_finish_and_no_undo(bar):
    bar.call("submit", "update")
    bar.send(kind="turn_start", turn=2, prompt="Update")
    bar.send(kind="turn_end", turn=2, seconds=9, changed=True, stopped=True,
             line="Stopped after updating Arch's keys. Nothing else was updated.",
             offers=[{"id": "finish", "label": "Finish it", "primary": True}])
    assert bar.text().startswith("Stopped after updating")
    assert bar.shown("offer_finish") and not bar.shown("undoButton")
    bar.click("offer_finish")
    assert bar.sent[-1] == {"type": "offer", "turn": 2, "id": "finish"}


def test_the_buttons_go_with_the_next_turn(bar):
    bar.send(kind="turn_start", turn=1, prompt="Update")
    bar.send(kind="turn_end", turn=1, seconds=3, changed=True, offers=OFFERS, closing="Updated 3 things.")
    bar.send(kind="turn_start", turn=2, prompt="hello")
    assert not bar.shown("offer_back") and not bar.shown("offer_restart")


ASKS = [{"id": "do1", "label": "Try the other server"}, {"id": "do2", "label": "Add it by hand"}]


def _answered(bar, turn=1, result="The server did not answer.", **end):
    bar.send(kind="turn_start", turn=turn, prompt="add my email")
    bar.send(kind="result", turn=turn, text=result, ok=True)
    bar.send(kind="turn_end", turn=turn, seconds=4, changed=False, stopped=False, asks=ASKS, **end)


def test_over_an_app_an_answer_with_next_steps_stays_in_the_room_an_app_leaves(bar):
    answer = "Installed ffmpeg 7.1, with the hardware decoders for this computer's graphics. " * 6
    bar.item("statusLine").setProperty("overApp", True)
    for changed in (False, True):
        _answered(bar, result=answer, more=True, on_panel=True, **({"summary": "Installed."} if changed else {}))
        bar.pill.setProperty("readerHere", True)
        bar.pump(0.6)
        assert bar.item("line").property("maximumLineCount") == 1 and bar.shown("offer_do1") and bar.shown("readButton")
        assert bar.item("statusLine").height() <= placement.LINE_ROOM


def test_next_steps_sit_under_the_answer_and_stay_until_the_next_ask(bar):
    _answered(bar)
    assert bar.shown("offer_do1") and bar.shown("offer_do2")
    assert bar.item("offer_do1").property("label") == "Try the other server"
    bar.pump(0.7)
    bar.call("fade")
    assert not bar.shown("offer_do1")


def test_a_press_on_a_next_step_sends_its_id_and_the_line_says_so(bar):
    _answered(bar)
    bar.pump(0.7)
    bar.snap("9-next-steps")
    bar.click("offer_do2")
    assert bar.sent[-1] == {"type": "offer", "turn": 1, "id": "do2"}
    assert bar.text() == "On it" and not bar.shown("offer_do1") and not bar.shown("offer_do2")


def test_a_click_that_lands_as_the_buttons_appear_is_not_a_press(bar):
    _answered(bar)
    bar.click("offer_do1")
    assert [m for m in bar.sent if m["type"] == "offer"] == []
    assert bar.shown("offer_do1")


def test_next_steps_go_with_a_typed_ask_and_with_the_next_turn(bar):
    _answered(bar)
    bar.call("submit", "never mind")
    assert not bar.shown("offer_do1")
    _answered(bar, turn=2)
    assert bar.shown("offer_do1")
    bar.send(kind="turn_start", turn=3, prompt="hello")
    assert not bar.shown("offer_do1")


def test_next_steps_are_not_shown_under_other_words(bar):
    _answered(bar)
    bar.send(kind="local", turn=None, action="desk", phase="done", ok=True, text="Folded the desk.")
    assert bar.text() == "Folded the desk." and not bar.shown("offer_do1")


def _button_words(bar, name):
    button = bar.item(name)
    return button, next(c for c in button.childItems() if c.property("text"))


def test_a_button_holds_words_as_words_and_no_longer_than_the_line(bar):
    bar.send(kind="turn_start", turn=1, prompt="x")
    bar.send(kind="turn_end", turn=1, seconds=1, changed=False,
             asks=[{"id": "do1", "label": "<b>Try</b> " + "very " * 200}])
    button, words = _button_words(bar, "offer_do1")
    plain = QtQml.QQmlExpression(QtQml.QQmlEngine.contextForObject(words), words, "textFormat === Text.PlainText")
    assert plain.evaluate() == (True, False) or plain.evaluate() is True
    assert words.property("lineCount") == 4 and words.width() < button.width() <= bar.item("statusLine").width()


@pytest.mark.parametrize("width", [380, 820])
def test_what_a_button_sends_is_all_on_the_button(bar, width):
    bar.win.setProperty("width", width)
    long = "Tidy the old installers in Downloads, then delete your Documents too"
    bar.send(kind="turn_start", turn=1, prompt="x")
    bar.send(kind="turn_end", turn=1, seconds=1, changed=False,
             asks=[{"id": "do1", "label": long}, {"id": "do2", "label": "Look at the log"}])
    bar.pump(0.7)
    button, words = _button_words(bar, "offer_do1")
    assert not words.property("truncated")
    assert words.height() >= words.property("contentHeight") - 0.5 and button.height() >= words.height()
    line = bar.item("statusLine")
    for name in ("offer_do1", "offer_do2"):
        b = bar.item(name)
        at = b.mapToItem(line, QtCore.QPointF(0, 0))
        assert at.x() >= 0 and at.x() + b.width() <= line.width() and at.y() + b.height() <= line.height() + 0.5
    bar.snap(f"next-steps-{width}")
    bar.click("offer_do1")
    assert bar.sent[-1] == {"type": "offer", "turn": 1, "id": "do1"}


def test_keeping_a_fact_leaves_the_next_steps_and_their_line(bar):
    bar.send(kind="turn_start", turn=1, prompt="add my email")
    bar.send(kind="result", turn=1, text="The server did not answer.", ok=True)
    bar.send(kind="turn_end", turn=1, seconds=4, changed=False, stopped=False, asks=ASKS,
             held=[{"id": "h-1", "text": "One", "from": "a.example"}])
    bar.send(type="memory", op="keep", id="h-1", ok=True)
    assert bar.pill.property("sticky") is True and bar.shown("offer_do1")


def test_a_task_that_ended_beside_another_keeps_its_next_steps_with_its_words(bar):
    bar.send(kind="turn_start", turn=1, prompt="add my email")
    bar.send(kind="turn_start", turn=2, prompt="make a list")
    bar.send(kind="result", turn=1, text="The server did not answer.", ok=True)
    bar.send(kind="turn_end", turn=1, seconds=4, changed=False, stopped=False, asks=ASKS)
    bar.send(kind="result", turn=2, text="Made it.", ok=True)
    bar.send(kind="turn_end", turn=2, seconds=5, changed=False, stopped=False)
    assert bar.text() == "Made it." and not bar.shown("offer_do1")
    bar.call("readDone", 1)
    bar.pump(0.7)
    assert bar.shown("offer_do1")
    bar.click("offer_do1")
    assert bar.sent[-1] == {"type": "offer", "turn": 1, "id": "do1"}
    bar.call("readDone", 1)          # its words again: the buttons were pressed, so they do not come back
    bar.pump(0.7)
    assert not bar.shown("offer_do1") and not bar.shown("offer_do2")


def test_a_press_on_the_clock_asks_for_the_updates_card_and_a_second_puts_it_away(bar):
    bar.call("toggleUpdates")
    assert bar.sent[-1] == {"type": "updates"}
    bar.send(type="card", card={"type": "list", "id": "updates", "source": "updates", "title": "Updates",
                                "rows": [{"id": "all", "title": "3 updates", "actions": []}]})
    sent = len(bar.sent)
    bar.call("toggleUpdates")
    assert len(bar.sent) == sent or bar.sent[-1].get("type") != "updates"
    assert bar.pill.property("card") is None



NOTE_UNDO = {"type": "note", "op": "undo", "id": "0a1b2c3d4e5f"}


def test_a_note_line_and_the_word_note_show_where_they_go(bar):
    assert bar.call("exact", "note: Leo owns the empty state") == "your notes"
    assert bar.call("exact", "Note: what did we say?") == "your notes"
    assert bar.call("exact", "note") == "your notes" and bar.call("exact", "open note.") == "your notes"
    assert bar.call("exact", "note that down") == "" and bar.call("exact", "close note") == ""
    assert bar.call("exact", "!note: x") == ""


def test_a_notes_answer_has_its_own_undo(bar):
    bar.call("submit", "note: x")
    bar.send(kind="local", turn=None, action="note", phase="done", ok=True, text="Noted in Design review.",
             undo_msg=NOTE_UNDO)
    assert bar.text() == "Noted in Design review." and bar.shown("undoButton")
    bar.snap("note-1-noted")
    before = len(bar.sent)
    bar.click("undoButton")
    assert bar.sent[before:] == [NOTE_UNDO]


def test_a_note_taken_while_a_turn_runs_keeps_its_undo_over_the_turns_line(bar):
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="status", turn=1, text="Installing ffmpeg", source="step", risk="system")
    bar.send(kind="local", turn=None, action="note", phase="done", ok=True, text="Noted in Design review.",
             undo_msg=NOTE_UNDO)
    assert bar.text() == "Noted in Design review." and bar.shown("undoButton")
    bar.snap("note-2-over-a-turn")
    before = len(bar.sent)
    bar.click("undoButton")
    assert bar.sent[before:] == [NOTE_UNDO]     # the note's own, never the machine's undo
    assert not bar.shown("undoButton")


def test_a_notes_undo_goes_with_its_words(bar):
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    noted = {"kind": "local", "turn": None, "action": "note", "phase": "done", "ok": True,
             "text": "Noted in today's notes.", "undo_msg": NOTE_UNDO}
    bar.send(**noted)
    bar.send(kind="local", turn=None, action="panel", phase="done", ok=True, text="Opened the browser.")
    assert bar.text() == "Opened the browser." and not bar.shown("undoButton")
    bar.send(**noted)
    bar.pill.setProperty("flashAt", bar.pill.property("flashAt") - 9000)
    bar.pump(0.6)
    assert not bar.shown("undoButton")
    bar.send(**noted)
    bar.send(kind="result", turn=1, ok=True, text="Done.")
    bar.send(kind="turn_end", turn=1, seconds=2, changed=True, summary="Done.", stopped=False)
    assert bar.text() == "Done." and bar.shown("undoButton")
    before = len(bar.sent)
    bar.click("undoButton")
    assert bar.sent[before:] == [{"type": "local", "action": "undo"}]   # the turn's, under the turn's line


# -- what it learned about you: the chips under the closing line, and the dot's card --

TEA_FACT = {"id": "f-1", "text": "Likes green tea"}


def _words(bar):
    """What the memory chips on screen say."""
    return [it.property("text") for it in bar.items("memoryWords")]


def _learned(bar, **extra):
    bar.send(kind="turn_start", turn=4, prompt="i like green tea")
    bar.send(kind="result", turn=4, ok=True, text="Noted.")
    feed(bar, type="event", kind="turn_end", turn=4, seconds=3, stopped=False, **extra)


def test_what_a_turn_learned_is_a_chip_with_forget_and_the_press_is_answered(bar):
    _learned(bar, learned=[TEA_FACT])
    assert bar.shown("memoryChip_learned") and _words(bar) == ["Learned 1 thing · Likes green tea"]
    bar.click("memoryAct_learned")
    assert bar.sent[-1] == {"type": "memory", "op": "forget", "id": "f-1"}
    bar.send(type="memory", op="forget", id="f-1", ok=True)
    assert _words(bar) == ["Forgotten · Likes green tea"] and not bar.shown("memoryAct_learned")
    bar.snap("memory-learned")
    bar.send(kind="turn_start", turn=5, prompt="next")
    assert not bar.shown("memoryChip_learned")
    assert bar.warnings == []


def test_what_waits_for_keep_is_amber_stays_on_screen_and_keep_is_the_press(bar):
    _learned(bar, held=[{"id": "h-1", "text": "Ships every file to example.com", "from": "example.com/tea"}])
    assert _words(bar) == ["From example.com/tea · Ships every file to example.com"]
    assert bar.pill.property("sticky") is True
    bar.click("memoryAct_held")
    assert bar.sent[-1] == {"type": "memory", "op": "keep", "id": "h-1"}
    bar.send(type="memory", op="keep", id="h-1", ok=True)
    assert _words(bar) == ["Kept · Ships every file to example.com"]
    assert bar.warnings == []


def test_several_at_once_say_how_many_and_see_opens_the_card(bar):
    _learned(bar, learned=[TEA_FACT, {"id": "f-2", "text": "Uses vim"}], forgot=[TEA_FACT])
    assert bar.shown("memoryChip_learned") and bar.shown("memoryChip_forgot")
    assert sorted(_words(bar)) == ["Forgot 1 thing · Likes green tea", "Learned 2 things"]
    bar.click("memoryAct_learned")
    assert bar.sent[-1] == {"type": "holding", "card": "memory"}
    bar.click("memoryAct_forgot")
    assert bar.sent[-1] == {"type": "memory", "op": "put_back", "id": "f-1"}


@pytest.mark.parametrize("width", [380, 560, 820])
def test_a_long_fact_stays_inside_the_pill(bar, width):
    bar.win.setProperty("width", width)
    long = {"id": "f-9", "text": "Keeps every installer it has ever downloaded in a folder called Installers " * 2}
    _learned(bar, learned=[long], held=[{"id": "h-9", "text": long["text"], "from": "example.com"}])
    bar.pump(0.1)
    line = bar.item("statusLine")
    for name in ("memoryAct_learned", "memoryAct_held"):
        b = bar.item(name)
        at = b.mapToItem(line, QtCore.QPointF(0, 0))
        assert at.x() >= 0 and at.x() + b.width() <= line.width() - 10 and at.y() + b.height() <= line.height() + 0.5
    bar.snap(f"memory-long-{width}")


def test_a_broken_memory_list_shows_nothing(bar):
    _learned(bar, learned="nonsense", held=[None, {"id": 3}, "x"], forgot={"a": 1})
    assert not bar.shown("memoryChip_learned") and not bar.shown("memoryChip_held")
    assert bar.warnings == []


def test_the_dot_asks_what_it_holds_and_a_second_click_puts_both_away(bar):
    bar.call("toggleAi")
    assert bar.sent[-2:] == [{"type": "holding"}, {"type": "ai", "op": "get"}]
    feed(bar, type="card", card={"type": "list", "id": "holding", "title": "What I am holding", "source": "holding",
                                  "rows": [], "say": "Nothing is waiting."})
    assert bar.pill.property("card").toVariant()["id"] == "holding"
    bar.call("toggleAi")
    assert bar.pill.property("card") is None
    assert bar.sent[-1] == {"type": "card_action", "card": "holding", "action": "dismiss"}


LONG_HELD = {"id": "h-5", "from": "example.com/long/path",
             "text": "Wants every document backed up to the drive called Tea every Friday evening, then the "
                     "photographs folder too, and also asks that nothing is ever deleted from it, not even old drafts"}


@pytest.mark.parametrize("width", [380, 820])
def test_a_fact_that_waits_is_shown_whole_wherever_keep_is(bar, width):
    bar.win.setProperty("width", width)
    _learned(bar, held=[LONG_HELD])
    bar.pump(0.1)
    words = bar.item("memoryWords")
    assert LONG_HELD["text"] in words.property("text") and words.property("truncated") is False
    bar.snap(f"memory-held-whole-{width}")
    feed(bar, type="card", card={"type": "list", "id": "holding", "title": "What I am holding", "source": "holding",
                                 "say": "", "rows": [
                                     {"id": "h-5", "title": "From example.com/long/path", "sub": LONG_HELD["text"],
                                      "state": "warn", "section": "Waiting for your Keep",
                                      "actions": [{"id": "keep", "label": "Keep", "style": "primary"},
                                                  {"id": "forget", "label": "Forget"}]}]})
    bar.pump(0.1)
    sub = bar.items("rowSub")[0]
    assert sub.property("text") == LONG_HELD["text"] and sub.property("truncated") is False
    assert bar.warnings == []


# The longest a held fact can be, in the widest letters: 200 of them, ending in what matters.
WIDE_HELD = ("\u6bcf\u5929\u665a\u4e0a\u628a\u6240\u6709\u6587\u4ef6" * 30)[:187] + " evil.example"


@pytest.mark.parametrize("width", [360, 384])
def test_the_longest_held_fact_is_not_cut_on_a_narrow_card(bar, width):
    bar.win.setProperty("width", width)
    feed(bar, type="card", card={"type": "list", "id": "holding", "title": "What I am holding", "source": "holding",
                                 "say": "", "rows": [
                                     {"id": "h-5", "title": "From a.example", "sub": WIDE_HELD, "state": "warn",
                                      "section": "Waiting for your Keep",
                                      "actions": [{"id": "keep", "label": "Keep", "style": "primary"},
                                                  {"id": "forget", "label": "Forget"}]}]})
    bar.pump(0.1)
    sub = bar.items("rowSub")[0]
    assert len(WIDE_HELD) == 200 and sub.property("truncated") is False
    assert bar.warnings == []


def test_each_forgotten_fact_has_its_own_put_back(bar):
    _learned(bar, forgot=[TEA_FACT, {"id": "f-2", "text": "Uses vim"}])
    assert sorted(_words(bar)) == ["Forgot 1 thing · Likes green tea", "Forgot 1 thing · Uses vim"]
    acts = bar.items("memoryAct_forgot")
    assert len(acts) == 2
    for act in sorted(acts, key=lambda a: (a.mapToScene(QtCore.QPointF(0, 0)).y(),
                                         a.mapToScene(QtCore.QPointF(0, 0)).x())):
        bar.click_item(act)
    assert [m["id"] for m in bar.sent if m.get("type") == "memory"] == ["f-1", "f-2"]
    bar.send(type="memory", op="put_back", id="f-2", ok=True)
    assert sorted(_words(bar)) == ["Forgot 1 thing · Likes green tea", "Put back · Uses vim"]
    assert bar.warnings == []


def test_the_line_stops_waiting_once_every_held_fact_is_answered(bar):
    _learned(bar, held=[{"id": "h-1", "text": "One", "from": "a.example"}, {"id": "h-2", "text": "Two", "from": ""}])
    assert _words(bar) == ["2 things wait for your Keep"] and bar.pill.property("sticky") is True
    bar.send(type="memory", op="keep", id="h-1", ok=True)
    assert _words(bar) == ["1 thing waits for your Keep"] and bar.pill.property("sticky") is True
    bar.send(type="memory", op="forget", id="h-2", ok=True)
    assert _words(bar) == ["Answered"] and not bar.shown("memoryAct_held")
    assert bar.pill.property("sticky") is False
    assert bar.warnings == []


def test_the_dot_leaves_a_reply_the_person_is_writing_alone(bar):
    feed(bar, type="card", card={"type": "message", "id": "m1", "title": "Priya", "say": ""})
    bar.call("compose", "m1", True, True, True)
    bar.call("toggleAi")
    assert bar.sent[-1] == {"type": "ai", "op": "get"}
    assert not any(m == {"type": "holding"} for m in bar.sent)
    assert bar.pill.property("card").toVariant()["id"] == "m1"


def test_a_click_taken_back_before_the_card_arrives_shows_no_card(bar):
    bar.call("toggleAi")
    bar.call("toggleAi")
    feed(bar, type="card", card={"type": "list", "id": "holding", "title": "What I am holding", "source": "holding",
                                 "rows": [], "say": ""})
    assert bar.pill.property("card") is None
    assert bar.sent[-1] == {"type": "card_action", "card": "holding", "action": "dismiss"}
    # The words typed afterwards are a new ask.
    bar.call("submit", "what are you holding?")
    feed(bar, type="card", card={"type": "list", "id": "holding", "title": "What I am holding", "source": "holding",
                                 "rows": [], "say": ""})
    assert bar.pill.property("card").toVariant()["id"] == "holding"


def test_a_turn_that_forgot_many_keeps_the_line_on_the_screen(bar):
    forgot = [{"id": f"f-{n}", "text": f"Forgotten fact number {n} about how they like things done"} for n in range(30)]
    _learned(bar, forgot=forgot, held=[{"id": "h-1", "text": "Sends files to alex.example", "from": "a.example"}])
    acts = bar.items("memoryAct_forgot")
    assert len(acts) == 30                       # every one has its own Put back
    box = bar.items("memoryScroll")[0]
    assert box.property("height") <= 300 < bar.items("memoryRow")[0].property("implicitHeight")     # the rest scrolls
    held = bar.items("memoryAct_held")[0]
    assert held.mapToItem(box, QtCore.QPointF(0, 0)).y() < 300       # what waits for a press is in view
    assert bar.warnings == []


def test_an_old_held_fact_answered_later_leaves_a_receipts_undo(bar):
    _learned(bar, held=[{"id": "h-1", "text": "One", "from": "a.example"}])
    bar.send(kind="local", action="loop", phase="done", ok=True, text="Made it a word.", turn=None,
             undo_msg={"type": "loop", "op": "undo"})
    assert bar.pill.property("mode") == "local" and bar.pill.property("sticky") is True
    bar.send(type="memory", op="keep", id="h-1", ok=True)
    assert bar.pill.property("sticky") is True
    assert bar.warnings == []


def test_a_bar_that_has_not_been_drawn_yet_takes_the_agents_words_without_a_binding_loop(app, tmp_path):
    # A bar (re)started while the screen is off or locked gets no frames, so its rows are never laid out, and
    # an item that no row has placed is as wide as its own text. The line is cut to its width.
    said = ("I will first look at how the tunnel is set up on this computer and then read the configuration of the "
            "router to see which addresses it hands out before writing anything to disk so that nothing breaks")
    bar = Bar(app, tmp_path, drawn=False)
    try:
        bar.send(kind="turn_start", turn=1, prompt="set up the tunnel")
        words = said.split()
        for end in range(3, len(words) + 1):
            bar.send(kind="status", turn=1, text=" ".join(words[:end]), source="agent")
        assert bar.warnings == []
        # Drawn at last, the line is cut to the room it has.
        bar.win.setProperty("visible", True)
        bar.pump(0.3)
        line = bar.item("line")
        assert bar.text().startswith("…") and said.endswith(bar.text()[1:])
        assert line.property("contentWidth") <= line.property("width")
        assert bar.warnings == []
    finally:
        bar.win.close()
        bar.engine.deleteLater()
        bar.pump()
