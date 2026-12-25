"""The card above the line and the recovery key card on a short screen (shell/CardRoom.qml, CardHost.qml,
RecoveryCard.qml), stacked as shell.qml stacks them in an offscreen window as tall as the screen.

shell.qml itself needs Quickshell, so the column here repeats its wiring and the last test reads shell.qml for it.
Set BOMBADIL_SCREENS=<dir> to save a picture of each state. The people and calendars are invented.
"""

import json
import os
import re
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

from test_connect_cards_qml import NOW, STUBS, list_card, message_card, reply_block, task_card  # noqa: E402
from test_today import DAY, LISBON, at, calendar, event  # noqa: E402

from bombadil import cards, today  # noqa: E402

SHELL = Path(__file__).resolve().parents[1] / "shell"
KEY = "-".join(["cbdefghi", "jklnrtuv"] * 4)
MARGIN = 12      # the column's own margin: what is over the screen's height by less is not seen

HARNESS = """
import QtQuick
import QtQuick.Layouts
import "%s"

Window {
    id: w
    width: 1366; height: %d; visible: true; color: "#3b4a5a"
    function feed(line) { pillState.handle(JSON.parse(line)) }
    PillState { id: pillState; objectName: "pill" }
    CardRoom {
        id: cardRoom
        objectName: "cardRoom"
        stack: column; picture: cardHost; aside: recoveryCard
        screenHeight: w.height
        shrinks: !cardHost.boxed
        least: cardHost.shown || cardHost.opacity > 0 ? cardHost.least : 0
    }
    ColumnLayout {
        id: column
        objectName: "column"
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 12 }
        spacing: 8
        CardHost {
            id: cardHost
            objectName: "cardHost"
            pill: pillState; maxHeight: cardRoom.most
            Layout.fillWidth: true; Layout.maximumWidth: 560; Layout.alignment: Qt.AlignHCenter
        }
        RecoveryCard {
            id: recoveryCard
            objectName: "recoveryCard"
            pill: pillState; crowded: cardRoom.crowded
            Layout.fillWidth: true; Layout.maximumWidth: 560; Layout.alignment: Qt.AlignHCenter
        }
        StatusLine { pill: pillState; Layout.fillWidth: true; Layout.maximumWidth: 420; Layout.alignment: Qt.AlignHCenter }
        Rectangle { Layout.fillWidth: true; implicitHeight: 56; radius: 28; color: "#f01a1d21" }
    }
}
"""


@pytest.fixture(scope="module")
def app():
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


class Bar:
    def __init__(self, app, tmp_path, height):
        self.app, self.height = app, height
        qml = tmp_path / "harness.qml"
        qml.write_text(HARNESS % (SHELL.as_uri(), height))
        self.engine = QtQml.QQmlApplicationEngine()
        self.engine.addImportPath(str(STUBS))
        self.warnings = []
        self.engine.warnings.connect(lambda ws: self.warnings.extend(w.toString() for w in ws))
        self.engine.load(QtCore.QUrl.fromLocalFile(str(qml)))
        assert self.engine.rootObjects(), self.warnings
        self.win = self.engine.rootObjects()[0]
        self.pump(0.1)
        self.feed(type="status", busy=False, provider="claude", queue=[])

    def pump(self, seconds=0.5):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.app.processEvents()
            time.sleep(0.01)

    def feed(self, **message):
        self.win.metaObject().invokeMethod(self.win, "feed", QtCore.Q_ARG("QVariant", json.dumps(message)))
        self.pump()

    def item(self, name):
        return self.win.findChild(QtCore.QObject, name)

    def key_up(self):
        return self.item("recoveryCard").property("shown")

    def key(self):
        self.feed(type="recovery_key", card=1, key=KEY, qr=["1" * 29] * 29, again=False)

    def meeting(self):
        self.feed(type="notice", id=2, source="calendar", line="Design review with the whole team in 5 min · Meet",
                  tone="ask", ttl=900, keep=True, at=1.0,
                  actions=[{"id": "join", "label": "Join", "style": "primary"},
                           {"id": "brief", "label": "Brief me", "style": "quiet"}])

    def card(self, card):
        self.feed(type="card", card=card)

    def close_card(self):
        self.item("pill").metaObject().invokeMethod(self.item("pill"), "dismissCard")
        self.pump()

    def taken(self):
        """How tall the bar's window would be."""
        return self.item("column").property("implicitHeight") + 24

    def snap(self, name):
        folder = os.environ.get("BOMBADIL_SCREENS")
        if folder:
            self.win.grabWindow().save(str(Path(folder) / f"card-room-{name}-{self.height}.png"))


@pytest.fixture
def bar_at(app, tmp_path):
    bars = []

    def make(height):
        bars.append(Bar(app, tmp_path, height))
        return bars[-1]
    yield make
    for b in bars:
        b.win.close()
        b.engine.deleteLater()
        b.pump(0.05)


def full_day(now=None):
    events = [event(n, f"Design review {n}", at(9 + n), at(9 + n, 30)) for n in range(10)]
    tomorrow = [*events, event(20, "Roadmap review", at(9, 30, 1), at(10, 0, 1))]
    made = today.day_card(events, [calendar()], DAY, now or at(8, 55), LISBON, after=tomorrow)
    out, errors = cards.accept(made)
    assert out is not None and out.get("foot"), errors
    return out


def test_on_a_768_screen_the_day_and_the_key_card_are_both_there(bar_at):
    bar = bar_at(768)
    bar.key()
    bar.meeting()
    bar.card(full_day())
    bar.snap("today-and-key")
    assert bar.key_up() and bar.item("cardHost").property("shown")
    assert bar.taken() <= 768 + MARGIN
    assert bar.item("cardHost").property("maxHeight") < 461     # the day scrolls in what the key card leaves
    assert bar.warnings == []


def test_without_the_key_card_the_day_has_its_six_tenths(bar_at):
    bar = bar_at(768)
    bar.meeting()
    bar.card(full_day())
    assert bar.item("cardHost").property("maxHeight") == 461
    bar.key()
    assert bar.item("cardHost").property("maxHeight") < 461
    bar.feed(type="recovery_key", key=None)     # "I saved it"
    assert bar.item("cardHost").property("maxHeight") == 461
    assert bar.warnings == []


@pytest.mark.parametrize("height", [720, 600])
def test_on_a_screen_too_short_for_both_the_key_card_waits(bar_at, height):
    bar = bar_at(height)
    bar.key()
    assert bar.key_up()
    bar.meeting()
    bar.card(full_day())
    bar.snap("today-alone")
    assert not bar.key_up() and bar.item("cardHost").property("shown")
    assert bar.item("cardHost").property("maxHeight") == round(height * 0.6)
    assert bar.taken() <= height + MARGIN
    bar.close_card()
    assert bar.key_up()
    assert bar.warnings == []


def messages(n, words=1):
    return [{"ref": f"slack:w1/C1/1700000000.0001{i:02}", "from": "Priya Shah", "text": "Can we lock the 14th? " * words,
             "ts": NOW - 600 + i, "mine": False, "unread": False} for i in range(n)]


@pytest.mark.parametrize("make", [message_card, task_card])
def test_on_a_tall_enough_screen_a_card_with_a_box_and_the_key_card_are_both_there(bar_at, make):
    bar = bar_at(1440)
    bar.key()
    bar.meeting()
    bar.card(make())
    bar.snap(make.__name__)
    assert bar.key_up() and bar.item("cardHost").property("shown")
    assert bar.taken() <= 1440 + MARGIN
    assert bar.warnings == []


@pytest.mark.parametrize("height", [768, 1080])
@pytest.mark.parametrize("make", [message_card, task_card])
def test_the_key_card_waits_for_a_card_with_a_box_however_small(bar_at, make, height):
    bar = bar_at(height)
    bar.key()
    bar.card(make())
    assert not bar.key_up() and bar.item("cardHost").property("shown")
    bar.close_card()
    assert bar.key_up()
    assert bar.warnings == []


@pytest.mark.parametrize("make", [message_card, task_card])
def test_a_card_with_a_box_is_never_made_smaller_and_the_key_card_waits(bar_at, make):
    bar = bar_at(768)
    bar.key()
    bar.meeting()
    draft = " ".join(["The 14th works for us, and legal has signed it off."] * 8)
    long = make(thread=messages(6, 6), reply=reply_block(proposal="p9", content=draft, warnings=["tainted"], by="agent")) \
        if make is message_card else make(status="Waiting on Marcus Webb for the last two numbers. " * 3)
    bar.card(long)
    bar.snap(f"long-{make.__name__}")
    assert not bar.key_up() and bar.item("cardHost").property("maxHeight") == 461    # its six tenths, as ever
    assert bar.taken() <= 768 + MARGIN
    bar.close_card()
    assert bar.key_up()
    assert bar.warnings == []


def test_a_small_picture_or_a_short_list_leaves_the_key_card_be(bar_at):
    bar = bar_at(720)
    bar.key()
    bar.meeting()
    spec = {"shape": "chain", "title": "How a VPN works", "say": "Everything goes through the tunnel.",
            "nodes": [{"label": "Laptop"}, {"label": "Tunnel"}, {"label": "Internet"}]}
    picture, errors = cards.validate_diagram(spec)
    assert picture is not None, errors
    bar.card({**picture, "id": "card-1"})
    bar.snap("small-picture")
    assert bar.key_up() and bar.item("cardHost").property("shown") and bar.taken() <= 720 + MARGIN
    bar.card(list_card())
    assert bar.key_up() and bar.item("cardHost").property("shown") and bar.taken() <= 720 + MARGIN
    assert bar.warnings == []


def test_on_a_tall_screen_nothing_is_taken_from_either(bar_at):
    bar = bar_at(1440)
    bar.key()
    bar.meeting()
    bar.card(full_day())
    assert bar.key_up() and bar.item("cardHost").property("maxHeight") == 864
    assert bar.warnings == []


def items(bar, name):
    """The items of this name, from the top of the window down."""
    found, todo = [], [bar.win.contentItem()]
    while todo:
        it = todo.pop()
        if it.objectName() == name and it.isVisible():
            found.append(it)
        todo.extend(it.childItems())
    return sorted(found, key=lambda it: it.mapToScene(QtCore.QPointF(0, 0)).y())


def in_view(row):
    """Whether all of the row is inside the part of its list that shows."""
    view = row.parentItem()
    while view.property("contentY") is None:     # (up to the list's Flickable)
        view = view.parentItem()
    top = row.mapToItem(view, QtCore.QPointF(0, 0)).y()
    return -1 <= top and top + row.height() <= view.height() + 1


def unread(count):
    rows = [{"id": f"msg:r{n}", "title": f"Priya Shah in #launch-{n}", "sub": "Can we lock the 14th?", "when": "11:04",
             "state": "new", "actions": [], "opens": {"kind": "card", "value": f"msg:r{n}"}} for n in range(count)]
    return list_card(rows=rows)


def test_the_row_with_the_keyboard_stays_in_view_when_the_list_gets_shorter(bar_at):
    bar = bar_at(768)
    bar.card(unread(12))
    last = [row for row in items(bar, "listRow") if in_view(row)][-1]
    last.forceActiveFocus()
    bar.pump()
    before = bar.item("cardHost").property("maxHeight")
    bar.key()
    assert bar.key_up() and bar.item("cardHost").property("maxHeight") < before
    assert last.hasActiveFocus() and in_view(last)
    bar.meeting()                       # the line grows too
    assert last.hasActiveFocus() and in_view(last)
    assert bar.warnings == []


def test_a_list_scrolled_by_hand_past_the_keyboard_s_row_is_left_where_it_is(bar_at):
    bar = bar_at(768)
    bar.card(unread(12))
    rows = items(bar, "listRow")
    rows[0].forceActiveFocus()
    bar.pump()
    view = rows[0].parentItem()
    while view.property("contentY") is None:
        view = view.parentItem()
    middle = view.mapToScene(QtCore.QPointF(view.width() / 2, view.height() / 2))
    wheel = QtGui.QWheelEvent(middle, bar.win.mapToGlobal(middle), QtCore.QPoint(), QtCore.QPoint(0, -360),
                              QtCore.Qt.NoButton, QtCore.Qt.NoModifier, QtCore.Qt.NoScrollPhase, False)
    QtGui.QGuiApplication.sendEvent(bar.win, wheel)
    bar.pump(1.0)
    at = view.property("contentY")
    assert at > 0 and rows[0].hasActiveFocus()
    bar.meeting()
    bar.key()
    assert view.property("contentY") == pytest.approx(at, abs=1)
    assert bar.warnings == []


def test_a_day_nobody_has_scrolled_still_shows_what_is_next_when_it_gets_shorter(bar_at):
    bar = bar_at(768)
    bar.card(full_day(at(17, 45)))

    def next_row():
        title = next(t for t in items(bar, "rowTitle") if t.property("text") == "Design review 9")
        row = title.parentItem()
        while row.objectName() != "listRow":
            row = row.parentItem()
        return row
    assert in_view(next_row())
    bar.key()
    assert bar.key_up() and in_view(next_row())
    bar.feed(type="recovery_key", key=None)
    assert in_view(next_row())
    assert bar.warnings == []


@pytest.mark.parametrize("make", [lambda: unread(12), full_day])
def test_a_list_that_scrolls_takes_all_it_is_given(bar_at, make):
    bar = bar_at(768)
    bar.meeting()
    bar.card(make())
    host = bar.item("cardHost")
    assert host.property("implicitHeight") == pytest.approx(host.property("maxHeight"), abs=1)
    bar.key()
    assert bar.key_up() and host.property("implicitHeight") == pytest.approx(host.property("maxHeight"), abs=1)
    assert bar.warnings == []


def asked(bar):
    bar.feed(type="event", kind="local", action="showkey", phase="done", ok=True,
             text="Your recovery key is on the card.")


def test_asked_for_by_words_the_key_card_takes_the_place_of_the_card_above_the_line(bar_at):
    bar = bar_at(600)
    bar.key()
    bar.card(full_day())
    assert not bar.key_up()
    asked(bar)
    assert bar.key_up() and not bar.item("cardHost").property("shown")
    assert bar.warnings == []


def test_asked_for_by_words_a_box_the_person_is_in_stays(bar_at):
    bar = bar_at(600)
    bar.key()
    bar.card(message_card())
    into_the_box(bar)
    write_lines(bar, 1)
    asked(bar)
    assert bar.item("cardHost").property("shown") and not bar.key_up()
    bar.close_card()
    assert bar.key_up()
    assert bar.warnings == []


def test_asked_for_by_words_a_draft_only_the_agent_wrote_makes_way(bar_at):
    bar = bar_at(600)
    bar.key()
    bar.card(message_card(reply=reply_block(by="agent", content="Yes, the 14th works.")))
    asked(bar)
    assert bar.key_up() and not bar.item("cardHost").property("shown")
    assert bar.warnings == []


def test_the_key_card_comes_back_once_a_closing_card_is_gone(bar_at):
    bar = bar_at(768)
    bar.key()
    bar.meeting()
    bar.card(message_card(thread=messages(6, 6)))
    assert not bar.key_up()
    bar.item("pill").metaObject().invokeMethod(bar.item("pill"), "dismissCard")
    seen, end = [], time.monotonic() + 0.8
    while time.monotonic() < end:
        bar.app.processEvents()
        seen.append((bar.item("cardHost").property("opacity"), bar.key_up(), bar.taken()))
        time.sleep(0.005)
    assert any(0 < faded < 1 for faded, _, _ in seen)
    assert not any(up for faded, up, _ in seen if faded > 0)
    assert max(tall for _, _, tall in seen) <= 768 + MARGIN
    assert bar.key_up()
    assert bar.warnings == []


def write_lines(bar, count):
    for n in range(count):
        for ch in "yes":
            QtTest.QTest.keyClick(bar.win, ch)
        QtTest.QTest.keyClick(bar.win, QtCore.Qt.Key_Return)
    bar.pump()


def into_the_box(bar):
    host = bar.item("cardHost")
    host.metaObject().invokeMethod(host, "focusBox")
    bar.pump()


@pytest.mark.parametrize("height", [768, 1080, 1440])
@pytest.mark.parametrize("make", [message_card, task_card])
def test_nothing_moves_as_a_box_is_gone_into_written_in_and_sent(bar_at, make, height):
    bar = bar_at(height)
    bar.key()
    bar.card(make())
    was = bar.key_up()

    def the_box():
        boxes = items(bar, "replyBox" if make is message_card else "fieldBox")
        return next((b for b in boxes if b.property("activeFocus")), boxes[0])

    def foot():
        box = the_box()
        return box.mapToScene(QtCore.QPointF(0, box.height())).y()
    before = bar.item("cardHost").mapToScene(QtCore.QPointF(0, 0)).y()
    into_the_box(bar)
    assert bar.key_up() == was and bar.item("cardHost").mapToScene(QtCore.QPointF(0, 0)).y() == before
    box, at_first = the_box(), foot()
    short = box.height()
    for _ in range(9):
        write_lines(bar, 1)
        assert bar.key_up() == was and foot() == at_first and bar.taken() <= height + MARGIN
    if box.property("multiline"):
        assert box.height() > short
    box.setProperty("readOnly", True)    # what a send does to it
    bar.pump()
    assert bar.key_up() == was and foot() == at_first
    # The line comes and goes under the card (a receipt, a meeting): the card moves by the line's own height, as
    # the column always did, and the key card stays as it was.
    for _ in range(2):
        before = foot()
        bar.meeting()
        assert bar.key_up() == was and before - foot() < 120
        bar.feed(type="notice_end", id=2)
        assert bar.key_up() == was and foot() == before
    assert bar.warnings == []


def test_the_bar_is_wired_this_way():
    shell = (SHELL / "shell.qml").read_text()
    assert re.search(r"CardRoom \{\s+id: cardRoom\s+stack: column; picture: cardHost; aside: recoveryCard\s+"
                     r"screenHeight: modelData.height\s+"
                     r"shrinks: !\(cardHost.item && cardHost.item.boxed\)\s+"
                     r"(//[^\n]*\s+)?"
                     r"least: cardHost.item && \(cardHost.item.shown \|\| cardHost.item.opacity > 0\) "
                     r"\? cardHost.item.least : 0", shell)
    assert 'Binding { target: cardHost.item; property: "maxHeight"; value: cardRoom.most;' in shell
    assert "crowded: cardRoom.crowded" in shell
