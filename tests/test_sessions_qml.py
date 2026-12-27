"""The dots beside the pill and the peek, driven by agentd's "dev" messages offscreen.

DevState, SessionChips and SessionPeek are plain Qt Quick, like the rest of the bar's parts.
Set BOMBADIL_SCREENS=<dir> to save a picture of each state.
"""

import os
import time
from pathlib import Path

import pytest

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
    width: 900; height: 260; visible: true
    color: "#3b4a5a"
    property var sent: []
    DevState {
        id: devState
        objectName: "dev"
        onOutgoing: msg => w.sent = w.sent.concat([msg])
    }
    // A delegate, like the bar's PanelWindow in Variants, with the parts placed as shell.qml places them: the
    // chips in a row of the column, the peek over the column.
    Repeater {
        model: 1
        Item {
            parent: w.contentItem
            anchors.fill: parent
            ColumnLayout {
                id: column
                objectName: "column"
                anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 12 }
                spacing: 8
                // Something that can be pressed, above the chips as the line's buttons are.
                Rectangle {
                    Layout.fillWidth: true
                    implicitHeight: 80
                    color: "#2a2f36"
                    TapHandler { onTapped: w.sent = w.sent.concat([{ type: "under" }]) }
                }
                Item {
                    id: sessionRow
                    visible: devState.sessions.length > 0
                    Layout.fillWidth: true
                    implicitHeight: sessionChips.implicitHeight
                    SessionChips { id: sessionChips; objectName: "chips"; dev: devState; x: 14; width: implicitWidth; height: implicitHeight }
                }
                Rectangle { Layout.fillWidth: true; implicitHeight: 52; radius: 26; color: "#f01a1d21" }
            }
            SessionPeek { dev: devState; chips: sessionChips; row: sessionRow; stack: column }
        }
    }
}
"""


def _s(key, state="idle", **kw):
    project, role = key.split("/")
    title = kw.pop("projectTitle", project.capitalize())
    base = {"key": key, "project": project, "projectTitle": title, "role": role, "tool": "claude",
            "toolTitle": "Claude", "title": f"{role} on {title}", "state": state, "alive": True, "unseen": False,
            "yours": False, "copy": False, "since": 0, "last": "", "lines": []}
    base.update(kw)
    return base


@pytest.fixture(scope="module")
def app():
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


class Bar:
    def __init__(self, app, tmp_path):
        self.app = app
        qml = tmp_path / "harness.qml"
        qml.write_text(HARNESS % SHELL.as_uri())
        self.engine = QtQml.QQmlApplicationEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda ws: self.warnings.extend(w.toString() for w in ws))
        self.engine.load(QtCore.QUrl.fromLocalFile(str(qml)))
        assert self.engine.rootObjects(), self.warnings
        self.win = self.engine.rootObjects()[0]
        QtCore.qInstallMessageHandler(lambda mode, ctx, msg: self.warnings.append(msg)
                                      if ".qml" in (ctx.file or "") or "TypeError" in msg else None)
        self.dev = self.win.findChild(QtCore.QObject, "dev")
        self.pump()

    def pump(self, seconds=0.05):
        end = time.monotonic() + seconds
        while True:
            self.app.processEvents()
            if time.monotonic() >= end:
                break
            time.sleep(0.01)

    def send(self, sessions, attention=(), line="", front=""):
        ev = {"type": "dev", "sessions": sessions, "attention": list(attention), "line": line, "front": front}
        QtCore.QMetaObject.invokeMethod(self.dev, "handle", QtCore.Q_ARG("QVariant", ev))
        self.pump()

    def items(self, name, visible_only=True):
        found, todo = [], [self.win.contentItem()]
        while todo:
            it = todo.pop()
            if it.objectName() == name and (it.isVisible() or not visible_only):
                found.append(it)
            todo.extend(it.childItems())
        return found

    def dots(self):
        return sorted((str(d.property("key")), str(d.property("look"))) for d in self.items("sessionDot"))

    def hover(self, item):
        centre = item.mapToScene(QtCore.QPointF(item.width() / 2, item.height() / 2)).toPoint()
        # From somewhere else: an earlier test may have left the pointer on that very spot, and a move to where
        # it already is enters nothing.
        QtTest.QTest.mouseMove(self.win, QtCore.QPoint(centre.x(), 2))
        QtTest.QTest.mouseMove(self.win, centre)
        self.pump()

    def move(self, x, y):
        QtTest.QTest.mouseMove(self.win, QtCore.QPoint(int(x), int(y)))
        self.pump()

    def leave(self):
        self.move(850, 20)

    def box(self, item):
        p = item.mapToScene(QtCore.QPointF(0, 0))
        return p.x(), p.y(), p.x() + item.width(), p.y() + item.height()

    def column_height(self):
        return self.items("column")[0].height()

    def click(self, item):
        centre = item.mapToScene(QtCore.QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QtTest.QTest.mouseClick(self.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, centre)
        self.pump()

    @property
    def sent(self):
        v = self.win.property("sent")
        return [dict(m) for m in (v.toVariant() if hasattr(v, "toVariant") else v)]

    def snap(self, name):
        out = os.environ.get("BOMBADIL_SCREENS")
        if out:
            self.pump(0.3)
            Path(out).mkdir(parents=True, exist_ok=True)
            self.win.grabWindow().save(str(Path(out) / f"{name}.png"))


@pytest.fixture
def bar(app, tmp_path):
    b = Bar(app, tmp_path)
    yield b
    b.engine.deleteLater()


def test_no_sessions_no_chips(bar):
    bar.send([])
    assert not bar.items("projectChip") and not bar.items("sessionDot")
    assert not bar.warnings


def test_a_chip_per_project_and_a_dot_per_session(bar):
    bar.send([_s("bombadil/builder", "working"), _s("bombadil/reviewer", "asked", unseen=True, last="Run it?"),
              _s("bombadil/kit", "failed", alive=False, unseen=True), _s("myapp/api", "done", unseen=True),
              _s("myapp/claude", "asleep", alive=False)],
             attention=["bombadil/reviewer", "myapp/api", "bombadil/kit"], line="reviewer, api and kit are waiting")
    assert len(bar.items("projectChip")) == 2
    assert bar.dots() == [("bombadil/builder", "working"), ("bombadil/kit", "failed"), ("bombadil/reviewer", "turn"),
                          ("myapp/api", "turn"), ("myapp/claude", "asleep")]
    bar.snap("dots-two-projects")
    assert not bar.warnings


def test_hovering_a_dot_peeks_and_clicking_brings_it_back(bar):
    bar.send([_s("bombadil/reviewer", "asked", unseen=True, last="Run the migration?",
                 lines=["› fix the flaky test", "? Run the migration?"])])
    dot = bar.items("sessionDot")[0]
    bar.hover(dot)
    assert bar.items("sessionPeek")
    title = bar.items("peekTitle")[0].property("text")
    state = bar.items("peekState")[0].property("text")
    lines = bar.items("peekLines")[0].property("text")
    assert (title, state) == ("reviewer on Bombadil", "Claude · waiting for you")
    assert lines == "› fix the flaky test\n? Run the migration?"
    bar.snap("peek")
    bar.click(dot)
    assert bar.sent[-1] == {"type": "dev", "action": "open", "key": "bombadil/reviewer"}
    bar.leave()
    assert bar.items("sessionPeek")             # a hand that slips off the edge comes back to it
    bar.pump(0.4)
    assert not bar.items("sessionPeek")


def test_a_remote_sessions_peek_says_remote_control_and_not_yours(bar):
    bar.send([_s("yours/abc", "working", projectTitle="Remote control", title="Remote session", yours=True,
                 remote=True, lines=["› set up the build"])])
    bar.hover(bar.items("sessionDot")[0])
    assert bar.items("peekTitle")[0].property("text") == "Remote session"
    assert bar.items("peekState")[0].property("text") == "Claude · working · remote control"
    bar.leave()
    bar.pump(0.4)


def test_a_red_dot_that_stopped_shows_why_first(bar):
    bar.send([_s("bombadil/kit", "failed", alive=False, unseen=True, last="Claude stopped unexpectedly (exit 1)")])
    bar.click(bar.items("sessionDot")[0])
    assert bar.sent[-1] == {"type": "dev", "action": "why", "key": "bombadil/kit"}


def test_yours_are_rings_and_more_than_three_projects_fold(bar):
    many = [_s(f"p{i}/claude", "idle") for i in range(4)] + [_s("p1/mine", "working", yours=True)]
    bar.send(many, attention=["p0/claude"])
    assert len(bar.items("projectChip")) == 0
    fold = bar.items("foldChip")
    assert fold and "4 projects · 1 waiting" in [t.property("text") for t in fold[0].childItems()]
    bar.snap("folded")
    bar.click(fold[0])
    assert len(bar.items("projectChip")) == 4
    assert ("p1/mine", "working") in bar.dots()
    bar.snap("unfolded")
    bar.send(many[:2])
    assert not bar.dev.property("expanded")   # back under the fold limit: the next fold starts closed


def test_the_line_and_next(bar):
    bar.send([_s("bombadil/reviewer", "asked", unseen=True)], attention=["bombadil/reviewer"],
             line="reviewer on Bombadil: run the migration?")
    assert bar.dev.property("line") == "reviewer on Bombadil: run the migration?"
    QtCore.QMetaObject.invokeMethod(bar.dev, "next")
    bar.pump()
    assert bar.sent[-1] == {"type": "dev", "action": "next"}
    QtCore.QMetaObject.invokeMethod(bar.dev, "lost")
    bar.pump()
    assert bar.dev.property("line") == "" and bar.items("sessionDot")   # the dots stay


# -- the details stay put (shell.qml keeps the bar's window one height; nothing here may move under the pointer) --

def test_showing_the_details_moves_nothing(bar):
    bar.send([_s("remote/claude", "working", yours=True, lines=["› set up the build", "✓ Installed the toolchain"])])
    before, chips = bar.column_height(), bar.box(bar.items("chips")[0])
    bar.hover(bar.items("sessionDot")[0])
    bar.pump(0.3)
    assert bar.items("sessionPeek")
    assert bar.column_height() == before and bar.box(bar.items("chips")[0]) == chips
    peek, row = bar.box(bar.items("sessionPeek")[0]), bar.box(bar.items("projectChip")[0])
    assert peek[3] <= row[1] and abs(peek[0] - row[0]) < 1   # over its own chip, left edge on left edge
    bar.snap("peek-over-chip")


def test_the_whole_chip_shows_the_session_that_most_wants_a_look(bar):
    bar.send([_s("bombadil/builder", "working"), _s("bombadil/reviewer", "asked", unseen=True, last="Run it?")],
             attention=["bombadil/reviewer"])
    chip = bar.box(bar.items("projectChip")[0])
    bar.move(chip[0] + 8, (chip[1] + chip[3]) / 2)          # the project's name
    assert bar.items("peekTitle")[0].property("text") == "reviewer on Bombadil"
    bar.hover(next(d for d in bar.items("sessionDot") if d.property("key") == "bombadil/builder"))
    assert bar.items("peekTitle")[0].property("text") == "builder on Bombadil"
    bar.move(chip[0] + 8, (chip[1] + chip[3]) / 2)          # back to the name: the one that was up stays
    assert bar.items("peekTitle")[0].property("text") == "builder on Bombadil"
    bar.move(chip[0] + 8, chip[1] + 1)                      # the chip's edge too, not only its 10 px dots
    assert bar.items("sessionPeek")


def test_the_pointer_can_go_up_onto_the_details(bar):
    bar.send([_s("remote/claude", "idle", lines=["› one", "✓ two"])])
    bar.hover(bar.items("sessionDot")[0])
    peek = bar.box(bar.items("sessionPeek")[0])
    chip = bar.box(bar.items("projectChip")[0])
    bar.move(chip[0] + 30, (peek[3] + chip[1]) / 2)         # in the gap
    bar.move(chip[0] + 30, peek[3] - 10)                    # on the details
    bar.pump(0.6)
    assert bar.items("sessionPeek")
    bar.leave()
    bar.pump(0.4)
    assert not bar.items("sessionPeek")


def test_a_session_that_reports_while_it_is_read_keeps_its_dot_and_its_details(bar):
    bar.send([_s("remote/claude", "working", lines=["› one"])])
    dot = bar.items("sessionDot")[0]
    bar.hover(dot)
    bar.send([_s("remote/claude", "working", lines=["› one", "✓ two", "› three"], since=5)])
    bar.pump(0.3)
    assert bar.items("sessionDot")[0] == dot               # not made again: it goes on pulsing where it was
    assert bar.items("peekLines")[0].property("text") == "› one\n✓ two\n› three"
    bar.leave()
    bar.pump(0.4)
    assert not bar.items("sessionPeek")                     # and nothing is left up with no pointer on it


def test_the_room_the_bar_keeps_is_enough_for_the_longest_details(bar):
    long = "a long line that wraps and wraps " * 20
    bar.send([_s("remote/claude", "asked", lines=[long] * 6, last=long, toolTitle="Claude " * 6)])
    bar.hover(bar.items("sessionDot")[0])
    peek = bar.items("sessionPeek")[0]
    assert peek.property("tallest") >= peek.height() > 0


def test_a_press_on_the_details_does_not_reach_what_they_cover(bar):
    bar.send([_s("remote/claude", "idle", lines=["› one", "✓ two"])])
    bar.hover(bar.items("sessionDot")[0])
    x0, _, _, y1 = bar.box(bar.items("sessionPeek")[0])
    bar.move(x0 + 30, y1 - 6)
    QtTest.QTest.mouseClick(bar.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(int(x0) + 30, int(y1) - 6))
    bar.pump(0.1)
    assert bar.items("sessionPeek") and not [m for m in bar.sent if m.get("type") == "under"]
    bar.leave()
    bar.pump(0.4)
    QtTest.QTest.mouseClick(bar.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(int(x0) + 30, int(y1) - 6))
    bar.pump(0.1)
    assert [m for m in bar.sent if m.get("type") == "under"]     # (there was something there to press)


def test_the_details_get_no_smaller_while_they_are_read(bar):
    long = "a long line that wraps and wraps " * 4
    bar.send([_s("remote/claude", "working", lines=[long, long, long])])
    bar.hover(bar.items("sessionDot")[0])
    peek = bar.items("sessionPeek")[0]
    x0, y0, _, _ = bar.box(peek)
    bar.move(x0 + 30, y0 + 6)                                    # near its top edge
    bar.send([_s("remote/claude", "working", lines=["› short"], since=5)])
    bar.pump(0.5)
    assert bar.items("sessionPeek") and bar.box(peek)[1] == y0
    bar.leave()
    bar.pump(0.4)
    bar.hover(bar.items("sessionDot")[0])
    assert bar.box(bar.items("sessionPeek")[0])[1] > y0          # its own size again once left


def test_a_dot_that_stops_working_takes_the_brightness_of_what_it_is_now(bar):
    for states in (("working", "done", "asleep"), ("working", "asleep", "asked"), ("working", "failed")):
        for state in states:
            bar.send([_s("remote/claude", state, alive=state != "asleep")])
        disc = bar.items("sessionDisc")[0]
        assert abs(disc.property("opacity") - (0.7 if states[-1] == "asleep" else 1)) < 0.01, states
