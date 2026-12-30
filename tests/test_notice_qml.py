"""Notices on the line above the pill, driven by agentd's messages in an offscreen window.

PillState, StatusLine and NoticeChips are plain Qt Quick (Quickshell only wraps them in shell.qml), so
they load here without a compositor. Messages go in as JSON text through a QML function that parses
them, as shell.qml does: a Python dict handed to a QML function would not carry its lists the way a
parsed line does. Set BOMBADIL_SCREENS=<dir> to save a picture of each state.
"""

import json
import os
import re
import time
from pathlib import Path

import pytest
from qml_theme import THEME
from test_today_qml import tab_of_the_shell

from bombadil import cards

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
    width: 820; height: 260; visible: true
    color: "#3b4a5a"
    property var sent: []
    property int handOffs: 0
    property int keys: 0
    // What shell.qml does with a line from agentd.
    function feed(line) { pillState.handle(JSON.parse(line)) }
    PillState {
        id: pillState
        objectName: "pill"
        onOutgoing: msg => w.sent = w.sent.concat([msg])
        onHandOff: w.handOffs += 1
        onCardKeys: w.keys += 1
    }
    // A delegate, like the bar's PanelWindow in Variants: names resolve as they do in shell.qml.
    Repeater {
        model: 1
        ColumnLayout {
            parent: w.contentItem
            anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 12 }
            spacing: 8
            StatusLine { objectName: "statusLine"; pill: pillState; Layout.fillWidth: true }
            SetupChips { objectName: "setupChips"; pill: pillState; Layout.alignment: Qt.AlignHCenter }
            QueueChips { objectName: "chips"; pill: pillState; Layout.alignment: Qt.AlignHCenter }
            Rectangle { Layout.fillWidth: true; implicitHeight: 52; radius: 26; color: "#f01a1d21" }
        }
    }
}
"""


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
        self.pill = self.win.findChild(QtCore.QObject, "pill")
        self.pump()

    def pump(self, seconds=0.05):
        end = time.monotonic() + seconds
        while True:
            self.app.processEvents()
            if time.monotonic() >= end:
                break
            time.sleep(0.01)

    def feed(self, **msg):
        QtCore.QMetaObject.invokeMethod(self.win, "feed", QtCore.Q_ARG("QVariant", json.dumps(msg)))
        self.pump()

    def notice(self, id, line, tone="ask", actions=(), ttl=0, at=None, source="mail"):
        self.feed(type="notice", id=id, source=source, line=line, tone=tone, actions=list(actions), ttl=ttl,
                  at=at if at is not None else 1000.0 + id)

    def call(self, name, *args):
        ret = QtCore.QMetaObject.invokeMethod(
            self.pill, name, QtCore.Qt.DirectConnection, QtCore.Q_RETURN_ARG("QVariant"),
            *[QtCore.Q_ARG("QVariant", a) for a in args])
        self.pump()
        return ret

    def send(self, **ev):
        """An event of the turn, as PillState.handle takes it (no lists in these)."""
        ev.setdefault("type", "event")
        QtCore.QMetaObject.invokeMethod(self.pill, "handle", QtCore.Q_ARG("QVariant", ev))
        self.pump()

    def items(self, name, visible_only=True):
        found, todo = [], [self.win.contentItem()]
        while todo:
            it = todo.pop()
            if it.objectName() == name and (it.isVisible() or not visible_only):
                found.append(it)
            todo.extend(it.childItems())
        return found

    def item(self, name):
        """The one on screen if any (the narrow line has a second, chips-only row), else any."""
        found = self.items(name) or self.items(name, visible_only=False)
        return found[0] if found else None

    def text(self, name="line"):
        return self.item(name).property("text")

    def chips(self):
        """The chips on screen, left to right, as (label, item)."""
        found = self.items("noticeChip")
        found.sort(key=lambda it: it.mapToScene(QtCore.QPointF(0, 0)).x())
        return [(next(c.property("text") for c in it.childItems() if c.property("text") is not None), it)
                for it in found]

    def labels(self):
        return [label for label, _ in self.chips()]

    def js(self, obj, name):
        value = obj.property(name)
        return value.toVariant() if hasattr(value, "toVariant") else value

    @property
    def sent(self):
        return [dict(m) for m in self.js(self.win, "sent")]

    @property
    def notices(self):
        return [dict(n) for n in self.js(self.pill, "notices")]

    def lines(self):
        return [n["line"] for n in self.notices]

    def centre(self, it):
        return it.mapToScene(QtCore.QPointF(it.width() / 2, it.height() / 2)).toPoint()

    def click_item(self, it):
        QtTest.QTest.mouseClick(self.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, self.centre(it))
        self.pump()

    def hover(self, it):
        QtTest.QTest.mouseMove(self.win, self.centre(it))
        self.pump(0.2)

    def away(self):
        QtTest.QTest.mouseMove(self.win, QtCore.QPoint(5, 5))
        self.pump(0.2)

    def snap(self, name):
        out = os.environ.get("BOMBADIL_SCREENS")
        if out:
            self.pump(0.3)
            Path(out).mkdir(parents=True, exist_ok=True)
            self.win.grabWindow().save(str(Path(out) / f"{name}.png"))


@pytest.fixture
def bar(app, tmp_path):
    b = Bar(app, tmp_path)
    b.send(type="status", busy=False, provider="claude", queue=[])
    yield b
    b.win.close()
    b.engine.deleteLater()
    b.pump()


REPLY = [{"id": "reply", "label": "Reply", "style": "primary"}, {"id": "open", "label": "Open", "style": "quiet"}]


def shown(bar):
    return bar.pill.property("noticeShown")


def test_a_notice_takes_the_idle_line_with_its_chips(bar):
    assert not shown(bar)
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY, ttl=300)
    assert shown(bar) and bar.text() == "Priya Shah: Launch date"
    assert bar.labels() == ["Reply", "Open"]
    assert bar.items("noticeMore") == []
    assert bar.item("statusLine").property("markEdge").name() == "#000000"   # news has no edge
    bar.snap("notice-1-new-mail")


def test_a_chip_sends_its_notice_and_its_own_id_and_lets_the_keyboard_go(bar):
    bar.notice(4, "Priya Shah: Launch date", actions=REPLY)
    bar.click_item(bar.chips()[0][1])
    assert presses(bar)[-1] == {"type": "notice_action", "id": 4, "action": "reply"}
    assert bar.win.property("handOffs") == 1   # the window Reply opens must be able to take the keyboard
    bar.click_item(bar.chips()[1][1])
    assert presses(bar)[-1] == {"type": "notice_action", "id": 4, "action": "open"}
    assert shown(bar)   # only agentd ends it: the answer to a chip may be a failure said on the notice itself


def test_the_primary_chip_is_orange_and_the_quiet_one_plain(bar):
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    bar.pump(0.4)   # the line fades in, and the border colour settles
    image = bar.win.grabWindow()

    def warmth(it):
        # The left edge of a chip is its border: orange is far redder than blue, grey is not.
        at = it.mapToScene(QtCore.QPointF(0, it.height() / 2)).toPoint()
        colours = [QtGui.QColor(image.pixel(at.x() + dx, at.y())) for dx in range(3)]
        return max(c.red() - c.blue() for c in colours)

    (_, primary), (_, quiet) = bar.chips()
    assert warmth(primary) > 100 and warmth(quiet) < 40


def test_the_cross_puts_it_away_and_tells_agentd(bar):
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    bar.click_item(bar.item("noticeDismiss"))
    assert presses(bar)[-1] == {"type": "notice_dismiss", "id": 1}
    assert bar.notices == [] and not shown(bar)
    bar.feed(type="notice_end", id=1)   # agentd's own word on it changes nothing more
    assert bar.notices == []


def test_the_newest_notice_is_first_and_the_others_wait_behind_a_count(bar):
    bar.notice(1, "Leo Park: Quick question")
    bar.notice(2, "Sam Cole: Pricing copy")
    bar.notice(3, "Priya Shah: Launch date")
    assert bar.text() == "Priya Shah: Launch date"
    assert bar.text("noticeMore") == "+2"
    bar.snap("notice-2-more-waiting")
    bar.feed(type="notice_end", id=3)
    assert bar.text() == "Sam Cole: Pricing copy" and bar.text("noticeMore") == "+1"
    bar.feed(type="notice_end", id=2)
    assert bar.text() == "Leo Park: Quick question" and bar.items("noticeMore") == []
    bar.feed(type="notice_end", id=1)
    bar.pump(0.4)   # it fades out
    assert not shown(bar) and not bar.item("statusLine").isVisible()


def test_a_warning_stays_ahead_of_news(bar):
    bar.notice(1, "I can't tell whether that went. Look in Sent before you press Send again.", tone="error")
    bar.notice(2, "Priya Shah: Launch date", actions=REPLY)
    bar.notice(3, "Leo Park: Quick question", actions=REPLY)
    assert bar.text().startswith("I can't tell") and bar.text("noticeMore") == "+2"
    assert bar.item("statusLine").property("markEdge").name() == THEME["bad"]
    assert bar.item("statusLine").property("errored") is True
    bar.snap("notice-3-warning")
    bar.notice(4, "That was not your press on Send.", tone="error")
    assert bar.text() == "That was not your press on Send."   # newest first among warnings
    assert bar.lines()[1].startswith("I can't tell")


MEETING = "Design review in 5 min · Meet"
JOIN = [{"id": "join", "label": "Join", "style": "primary"}, {"id": "brief", "label": "Brief me", "style": "quiet"}]
BROKEN = "I cannot check “The ISO is done”: command not found"
FIX = [{"id": "fix", "label": "Fix", "style": "primary"}, {"id": "stop", "label": "Stop", "style": "quiet"}]


def meeting(bar, id, line=MEETING, actions=JOIN, at=None):
    """The line before a meeting, as agenda.py posts it."""
    bar.feed(type="notice", id=id, source="calendar", line=line, tone="ask", actions=actions, ttl=900, keep=True,
             at=at if at is not None else 1000.0 + id)


def test_a_warning_that_was_read_gives_the_line_to_a_meeting_and_has_it_again_after(bar):
    bar.pill.setProperty("readFor", 300)
    bar.notice(1, BROKEN, tone="error", actions=FIX)
    bar.pump(0.8)
    assert bar.text() == BROKEN                                        # alone it stays, and nothing counts
    assert not bar.item("statusLine").findChild(QtCore.QObject, "lineTimer").property("running")
    meeting(bar, 2)
    assert bar.text() == MEETING and bar.labels() == ["Join", "Brief me"] and bar.text("noticeMore") == "+1"
    assert bar.item("statusLine").property("errored") is False
    bar.snap("notice-5-meeting-over-a-read-warning")
    meeting(bar, 2, "Design review in 4 min · Meet")
    assert bar.text() == "Design review in 4 min · Meet"               # (the minutes are no news to the order)
    bar.notice(3, "Priya Shah: Launch date", actions=REPLY)
    assert bar.lines() == ["Design review in 4 min · Meet", BROKEN, "Priya Shah: Launch date"]
    bar.feed(type="notice_end", id=2)
    assert bar.text() == BROKEN and bar.labels() == ["Fix", "Stop"]
    assert bar.item("statusLine").property("markEdge").name() == THEME["bad"] and bar.warnings == []


def test_a_new_warning_is_read_before_a_meeting_and_not_taken_from_under_the_pointer(bar):
    bar.pill.setProperty("readFor", 600)
    meeting(bar, 1)
    bar.notice(2, UNSURE, tone="error")
    assert bar.text() == UNSURE and bar.text("noticeMore") == "+1"     # what is new comes first
    bar.pump(0.3)
    assert bar.text() == UNSURE
    bar.hover(bar.item("statusLine"))
    bar.pump(1.0)
    assert bar.text() == UNSURE                                        # being read
    bar.away()
    bar.pump(0.3)
    assert bar.text() == MEETING and bar.labels() == ["Join", "Brief me"]
    # A pointer that was only left there does not keep the meeting from being seen.
    bar.notice(3, BROKEN, tone="error", actions=FIX)
    bar.pill.setProperty("hovers", 1)
    bar.pill.setProperty("readFor", 100)
    assert bar.text() == BROKEN
    bar.pump(1.0)
    assert bar.text() == MEETING
    bar.pill.setProperty("hovers", 0)
    bar.pill.setProperty("readFor", 600)
    bar.feed(type="notice_end", id=3)
    # The same warning with something new to say is new, and has its time again.
    bar.notice(2, "Nothing was sent.", tone="error", at=2000.0)
    assert bar.text() == "Nothing was sent."
    bar.pump(1.0)
    assert bar.text() == MEETING
    bar.click_item(bar.item("noticeDismiss"))
    assert bar.text() == "Nothing was sent." and bar.warnings == []


def test_a_warning_covered_by_a_turn_has_not_been_read(bar):
    bar.pill.setProperty("readFor", 500)
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.notice(1, UNSURE, tone="error")
    meeting(bar, 2)
    bar.pump(0.8)                                                      # the turn has the line all this time
    bar.send(kind="turn_end", turn=1, seconds=3, changed=False, summary="Installed ffmpeg.")
    assert bar.text() == UNSURE
    bar.pill.setProperty("fadeAfter", 100)
    bar.pump(1.0)
    assert bar.text() == MEETING and bar.pill.property("mode") == "idle"


def test_only_a_line_with_something_to_press_goes_before_a_warning_that_was_read(bar):
    bar.pill.setProperty("readFor", 200)
    bar.notice(1, UNSURE, tone="error")
    bar.pump(0.6)
    bar.feed(type="notice", id=2, source="autopilot", line="Call the dentist", tone="done", keep=True, at=1002.0)
    bar.notice(3, "Priya Shah: Launch date", actions=REPLY)
    assert bar.lines() == [UNSURE, "Call the dentist", "Priya Shah: Launch date"]
    # A second warning is read in its turn; the one that was read before it does not come between.
    meeting(bar, 4)
    bar.notice(5, "I could not make that draft.", tone="error")
    assert bar.text() == "I could not make that draft."
    bar.pump(0.6)
    assert bar.lines() == [MEETING, "I could not make that draft.", UNSURE, "Call the dentist",
                           "Priya Shah: Launch date"]


def test_a_changed_notice_keeps_its_id_and_moves_to_the_front(bar):
    bar.notice(1, "Reply to Priya is ready. Sending is yours.", actions=[{"id": "open", "label": "Open"}])
    bar.notice(2, "Leo Park: Quick question", actions=REPLY)
    assert bar.text() == "Leo Park: Quick question"
    bar.notice(1, "I could not make that draft.", tone="error", actions=[], at=2000.0)
    assert len(bar.notices) == 2
    assert bar.text() == "I could not make that draft." and bar.labels() == []
    assert bar.item("statusLine").property("errored") is True


def test_a_turn_line_wins_and_the_notice_comes_back_when_it_fades(bar):
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    assert bar.call("submit", "what time is it") is True
    bar.send(kind="turn_start", turn=1, prompt="what time is it")
    assert bar.text() == "On it" and not shown(bar) and bar.chips() == []
    bar.send(kind="result", turn=1, ok=True, text="It is 21:40 in Tokyo.")
    bar.send(kind="turn_end", turn=1, seconds=2, changed=False)
    assert bar.text() == "It is 21:40 in Tokyo." and not shown(bar) and bar.chips() == []
    bar.pill.setProperty("fadeAfter", 200)
    bar.pump(0.8)
    assert bar.pill.property("mode") == "idle" and shown(bar)
    assert bar.text() == "Priya Shah: Launch date" and bar.labels() == ["Reply", "Open"]


def test_a_notice_that_comes_while_a_turn_runs_waits_for_it(bar):
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="status", turn=1, text="Installing ffmpeg", source="step", risk="system", command="sudo pacman -S ffmpeg")
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    assert bar.text() == "Installing ffmpeg" and bar.chips() == []
    assert bar.item("statusLine").property("edge").name() == THEME["warn"]
    bar.send(kind="turn_end", turn=1, seconds=3, changed=False, summary="Installed ffmpeg.")
    bar.pill.setProperty("fadeAfter", 200)
    bar.pump(0.8)
    assert bar.text() == "Priya Shah: Launch date"


def test_an_answer_to_something_typed_covers_a_notice_for_a_moment(bar):
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    bar.call("submit", "browser")
    bar.send(kind="local", action="panel", phase="done", ok=True, text="Opened the browser.")
    assert bar.text() == "Opened the browser." and bar.chips() == []
    bar.pill.setProperty("fadeAfter", 200)
    bar.pump(0.8)
    assert bar.text() == "Priya Shah: Launch date"


WHICH = "Which calendar shall I connect?"
CANCEL = [{"id": "cancel", "label": "Cancel", "style": "quiet"}]
CALENDARS = [{"id": "google", "label": "Google", "style": "primary"}, {"id": "outlook", "label": "Outlook"},
             {"id": "link", "label": "Another"}]


def which(bar, id, at=None):
    bar.feed(type="notice", id=id, source="calendar", line=WHICH, tone="ask", keep=True, actions=CALENDARS, ttl=300,
             at=1000.0 + id if at is None else at)


@pytest.mark.parametrize("ok, says", [(False, "No calendar is connected yet."), (True, WHICH)])
def test_a_word_that_ends_in_a_question_shows_its_chips_at_once(bar, ok, says):
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    bar.call("submit", "today")
    bar.send(kind="local", action="messages", target="today", phase="start", text="Looking at the day.")
    which(bar, 2)
    assert not shown(bar)
    bar.send(kind="local", action="messages", target="today", phase="done", ok=ok, text=says, asks=2)
    assert bar.text() == WHICH and bar.labels() == ["Google", "Outlook", "Another"]
    # One that has gone meanwhile leaves the word its own line.
    bar.feed(type="notice_end", id=2)
    bar.call("submit", "today")
    bar.send(kind="local", action="messages", target="today", phase="done", ok=ok, text=says, asks=2)
    assert bar.text() == says and bar.chips() == [] and bar.warnings == []


def test_the_question_of_a_word_is_not_behind_an_older_card_nor_the_setup_line(bar):
    card, errors = cards.accept({"type": "list", "id": "list:connected", "title": "Connected here", "source": "connect",
                                 "rows": [{"id": "slack:w1", "title": "Slack", "state": "ok"}]})
    assert card is not None, errors
    done = dict(kind="local", phase="done", asks=2)
    bar.feed(type="card", card=card)
    which(bar, 2)
    bar.send(**done, action="connect", target="calendar", ok=True, text=WHICH)
    assert bar.pill.property("card") is not None and bar.labels() == ["Google", "Outlook", "Another"]
    bar.send(**done, action="messages", target="today", ok=False, text="No calendar is connected yet.")     # no day came in its place
    assert bar.pill.property("card") is None and bar.labels() == ["Google", "Outlook", "Another"]
    bar.feed(type="setup", state="signed_out", line="Claude signed you out.", tone="error",
             actions=[{"id": "signin", "label": "Sign in", "style": "primary"}])
    bar.send(**done, action="messages", target="today", ok=False, text="No calendar is connected yet.")
    assert bar.text() == WHICH and bar.pill.property("mode") == "setup"
    bar.feed(type="notice_end", id=2)
    assert bar.text() == "Claude signed you out." and bar.warnings == []


def test_the_question_of_a_word_is_read_over_a_running_turn_and_has_its_chips_when_it_ends(bar):
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="status", turn=1, text="Installing ffmpeg", source="step")
    done = dict(kind="local", action="messages", target="today", phase="done", ok=False, text="No calendar is connected yet.")
    bar.send(kind="local", action="messages", target="today", phase="start", text="Looking at the day.")
    which(bar, 2, at=time.time())
    bar.send(**done, asks=2)
    assert bar.text() == WHICH and not shown(bar)       # over the turn's line, and its own words do not take it away
    bar.send(kind="turn_end", turn=1, seconds=3, changed=False, summary="Installed ffmpeg.")
    bar.call("submit", "today")
    bar.send(**done, asks=2)
    assert shown(bar) and bar.labels() == ["Google", "Outlook", "Another"]
    bar.send(kind="turn_start", turn=2, prompt="hello")
    bar.send(**done)
    assert bar.text() == "No calendar is connected yet." and bar.warnings == []     # a word with no question says its own


RESTS = "Claude is at its limit until 15:00. Your apps and files still work."
FOUND = "Kept for 15:00. Found on this computer:"


def rests(bar, line=RESTS):
    """The AI is out of plan: its line comes for 12 s, and again when the pill is asked for."""
    bar.feed(type="setup", state="resting", provider="claude", line=line, tone="step", actions=[],
             rest={"provider": "claude", "why": "limit", "hint": "Open or find anything. Asks wait for 15:00.",
                   "wait": "15:00"})


def faded(bar):
    """The line on screen has had its time."""
    bar.pill.setProperty("lineAt", bar.pill.property("lineAt") - 20000)
    bar.pump(0.6)


def asked(bar, id=2):
    """The word `today` with no calendar connected, typed while the AI rests: it ends in the question which one."""
    bar.call("submit", "today")
    bar.send(kind="local", action="messages", target="today", phase="start", text="Looking at the day.")
    which(bar, id)
    bar.send(kind="local", action="messages", target="today", phase="done", ok=False,
             text="No calendar is connected yet.", asks=id)


@pytest.mark.parametrize("owed", ["after an answer", "after a turn that was cut off", "what was found"])
def test_the_question_of_a_word_comes_before_what_is_owed_while_the_ai_rests(bar, owed):
    bar.feed(type="entries", entries=[{"name": "today", "title": "Today", "kind": "command", "words": ["today"]}])
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    after = RESTS
    if owed == "after a turn that was cut off":
        bar.send(kind="turn_start", turn=1, prompt="make me a habit tracker")
        bar.send(kind="turn_end", turn=1, seconds=40, changed=True, requeued=True, line="Claude hit its limit partway.")
        rests(bar)
        assert bar.text() == "Claude hit its limit partway."
    else:
        rests(bar)
        faded(bar)
        bar.send(kind="local", action="messages", target="unread", phase="done", ok=True, text="Nothing unread right now.")
        bar.feed(type="summon")                                        # Super, while that is still read
        assert bar.text() == "Nothing unread right now."
    if owed == "what was found":
        after = FOUND
        bar.call("submit", "!ls")
        bar.send(kind="turn_start", turn=8, prompt="!ls")
        bar.feed(type="found", turn=7, line=FOUND, matches=[{"id": "1", "kind": "app", "label": "Passwords", "hint": "App"}])
        bar.send(kind="turn_end", turn=8, seconds=0.1, changed=False, summary="Listed.")
    asked(bar)
    assert bar.text() == WHICH and bar.labels() == ["Google", "Outlook", "Another"]
    faded(bar)
    assert bar.text() == WHICH                                         # for as long as it is asked
    bar.feed(type="notice_end", id=2)
    assert bar.text() == after and bar.pill.property("mode") == "resting"       # it comes then, and is not lost
    faded(bar)
    assert bar.text() == "Priya Shah: Launch date"                     # once
    assert bar.warnings == []


def test_what_a_press_on_the_question_brings_has_the_line_before_what_is_owed(bar):
    """The first step of the setup says what to do on the page that opens: "Claude is at its limit" is no answer to it."""
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    rests(bar)
    faded(bar)
    asked(bar)
    bar.feed(type="summon")
    bar.click_item(bar.chips()[0][1])
    assert presses(bar)[-1] == {"type": "notice_action", "id": 2, "action": "google"}
    bar.away()
    bar.feed(type="notice_end", id=2)                                  # (agentd ends the question first)
    assert bar.pill.property("mode") == "idle" and bar.text() == "Priya Shah: Launch date"
    bar.notice(3, "Setting up your calendar.", tone="step", actions=CANCEL, source="connect")
    faded(bar)
    assert bar.text() == "Setting up your calendar." and bar.labels() == ["Cancel"]
    # What is owed is not lost: it comes after the next line that goes, once.
    bar.send(kind="local", action="volume", phase="done", ok=True, text="The volume is 30.")
    faded(bar)
    assert bar.text() == RESTS
    faded(bar)
    assert bar.text() == "Setting up your calendar."
    # Another question, which goes without a press of the person's: now it is owed at once.
    which(bar, 4)
    bar.feed(type="summon")
    bar.feed(type="notice_end", id=4)
    assert bar.text() == RESTS and bar.warnings == []


def test_the_line_that_says_the_ai_rests_waits_while_a_question_is_on_the_line(bar):
    """However it comes: the AI begins to rest, says another hour, or what was found arrives late."""
    which(bar, 2)
    rests(bar)
    assert bar.text() == WHICH
    rests(bar, "Claude is at its limit until 16:00.")
    bar.feed(type="found", turn=7, line=FOUND, matches=[])
    assert bar.text() == WHICH
    # An ask that is typed is answered at once, as ever, and the question has the line again after it.
    bar.call("submit", "make me a habit tracker")
    assert bar.text() == "Claude is at its limit until 16:00."
    faded(bar)
    assert bar.text() == WHICH and shown(bar)
    bar.feed(type="notice_end", id=2)
    assert not shown(bar) and bar.pill.property("mode") == "idle"      # it was said meanwhile
    # A question that goes with its agentd leaves nothing to say over a bar that has lost it.
    which(bar, 3)
    bar.feed(type="summon")
    bar.call("lost")
    assert bar.pill.property("mode") == "idle" and bar.warnings == []


def test_the_line_that_says_the_ai_rests_waits_for_a_question_over_the_line_of_a_card(bar):
    """The words that came with a card stay for as long as it does, and what has something to press is on them."""
    card, errors = cards.accept({"type": "list", "id": "list:connected", "title": "Connected here", "source": "connect",
                                 "rows": [{"id": "slack:w1", "title": "Slack", "state": "ok"}]})
    assert card is not None, errors
    bar.feed(type="card", card=card)
    bar.send(kind="local", action="connections", phase="done", ok=True, text="Everything is connected.")
    which(bar, 2)
    faded(bar)
    assert bar.text() == WHICH and bar.pill.property("mode") == "local"
    rests(bar)
    assert bar.text() == WHICH and bar.labels() == ["Google", "Outlook", "Another"]
    bar.feed(type="notice_end", id=2)
    assert bar.text() == RESTS and bar.pill.property("mode") == "resting"       # it comes then, and is not lost
    # The setup line is of what the AI was before: that it rests has its place at once.
    which(bar, 3)
    bar.feed(type="setup", state="signed_out", line="Claude signed you out.", tone="error", actions=[])
    assert bar.text() == WHICH
    rests(bar, "Claude is at its limit until 16:00.")
    assert bar.text() == "Claude is at its limit until 16:00." and bar.warnings == []


def test_the_setup_line_has_the_line_until_the_machine_can_talk(bar):
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    bar.feed(type="setup", state="choose", line="Which AI should run this computer?", tone="ask",
             actions=[{"id": "provider:claude", "label": "Claude", "style": "big"}])
    assert bar.text() == "Which AI should run this computer?" and bar.chips() == []
    bar.feed(type="setup", state="ready", line="", tone="done", actions=[])
    assert bar.text() == "Priya Shah: Launch date" and bar.labels() == ["Reply", "Open"]


def test_a_notice_does_not_wear_the_last_turns_error_and_its_edge_is_its_own(bar):
    bar.call("submit", "hello")
    bar.send(kind="turn_start", turn=9, prompt="hello")
    bar.send(kind="error", turn=9, text="claude is not logged in.")
    bar.send(kind="result", turn=9, ok=False, text="")
    bar.send(kind="turn_end", turn=9, seconds=1, changed=False)
    assert bar.item("statusLine").property("markEdge").name() == THEME["bad"]
    bar.call("dismiss")
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    assert bar.pill.property("source") == "error"   # stale, and none of the notice's business
    assert bar.item("statusLine").property("errored") is False
    assert bar.item("statusLine").property("markEdge").name() == "#000000"


def test_a_line_that_ends_while_you_read_it_stays_without_its_chips_until_you_leave(bar):
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY, ttl=5)
    bar.hover(bar.item("statusLine"))
    assert bar.pill.property("hovers") == 1
    bar.feed(type="notice_end", id=1)
    assert bar.text() == "Priya Shah: Launch date" and bar.chips() == []   # agentd has let go of it
    assert [n["ended"] for n in bar.notices] == [True]
    bar.pump(0.6)
    assert shown(bar)
    bar.away()
    assert bar.notices == [] and not shown(bar)


def test_a_line_read_but_not_ended_is_left_alone_and_one_not_in_front_goes_at_once(bar):
    bar.notice(1, "Leo Park: Quick question", actions=REPLY)
    bar.notice(2, "Priya Shah: Launch date", actions=REPLY)
    bar.hover(bar.item("statusLine"))
    bar.feed(type="notice_end", id=1)   # behind the one on the line: nothing to keep
    assert bar.lines() == ["Priya Shah: Launch date"]
    bar.feed(type="notice_end", id=2)
    bar.notice(3, "Sam Cole: Pricing copy", actions=REPLY)   # news while the old line is kept: it takes over
    assert bar.lines() == ["Sam Cole: Pricing copy"] and bar.labels() == ["Reply", "Open"]
    bar.away()
    assert bar.lines() == ["Sam Cole: Pricing copy"]


def test_losing_agentd_drops_its_notices_and_the_new_one_sends_what_is_live(bar):
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    bar.notice(2, "Leo Park: Quick question", actions=REPLY)
    QtCore.QMetaObject.invokeMethod(bar.pill, "lost")
    bar.pump()
    assert bar.notices == [] and not shown(bar)
    before = len(bar.sent)
    bar.call("noticeAction", 2, "reply")
    bar.call("dismissNotice", 2)
    assert len(bar.sent) == before   # nothing reaches agentd while the socket is down
    bar.send(type="status", busy=False, provider="claude", queue=[])
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    assert bar.lines() == ["Priya Shah: Launch date"]


def test_a_press_goes_to_the_notice_it_was_drawn_for(bar):
    bar.notice(1, "Leo Park: Quick question", actions=REPLY)
    bar.notice(2, "Priya Shah: Launch date", actions=REPLY)
    bar.click_item(bar.chips()[0][1])
    assert presses(bar)[-1] == {"type": "notice_action", "id": 2, "action": "reply"}
    # Each chip carries its own notice's id, so a stale one could not be pressed for the newer.
    assert [a["notice"] for a in bar.notices[0]["actions"]] == [2, 2]
    assert [a["notice"] for a in bar.notices[1]["actions"]] == [1, 1]


def test_a_cross_pressed_as_a_newer_notice_arrives_puts_nothing_away(bar):
    bar.notice(1, "Leo Park: Quick question", actions=REPLY)
    cross = bar.item("noticeDismiss")
    where = bar.centre(cross)
    QtTest.QTest.mousePress(bar.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, where)
    bar.pump()
    bar.notice(2, "Priya Shah: Launch date", actions=REPLY)
    QtTest.QTest.mouseRelease(bar.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, where)
    bar.pump()
    assert not any(m["type"] == "notice_dismiss" for m in bar.sent)
    assert bar.lines() == ["Priya Shah: Launch date", "Leo Park: Quick question"]


def test_a_notice_is_plain_text_on_one_line_and_cut_at_a_sane_length(bar):
    bar.notice(1, "<b>Priya</b>\u202e\ngpj.exe\x00 <img src=x onerror=alert(1)>", actions=[
        {"id": "reply", "label": "Re\u202eply\n", "style": "weird"}])
    line = bar.notices[0]["line"]
    assert line == "<b>Priya</b> gpj.exe <img src=x onerror=alert(1)>"
    assert bar.text() == line   # markup stays what it is: the Text is PlainText, so tags are drawn, not obeyed
    assert bar.labels() == ["Re ply"] and bar.notices[0]["actions"][0]["style"] == "quiet"
    bar.notice(2, "x" * 1000)
    assert len(bar.notices[0]["line"]) == 400 and bar.notices[0]["line"].endswith("…")


def test_what_a_notice_may_carry_is_checked(bar):
    bar.feed(type="notice", id="x", line="not an id")
    bar.feed(type="notice", id=3)   # no words
    bar.feed(type="notice", id=4, line="Four chips", tone="shout", actions=[
        {"id": "a", "label": "A"}, {"label": "no id"}, {"id": "", "label": "empty id"}, {"id": "b", "label": ""},
        {"id": "c", "label": "C", "style": "primary"}, {"id": "d", "label": "D"}, {"id": "e", "label": "E"}])
    assert [n["id"] for n in bar.notices] == [4]
    assert bar.notices[0]["tone"] == "step"
    assert [a["id"] for a in bar.notices[0]["actions"]] == ["a", "c", "d"]   # three at most
    assert bar.labels() == ["A", "C", "D"]


def test_a_runaway_cannot_grow_the_stack_and_never_costs_a_warning(bar):
    bar.notice(1, "Look in Sent before you press Send again.", tone="error")
    for i in range(2, 40):
        bar.notice(i, f"Mail {i}")
    assert len(bar.notices) == 8
    assert bar.notices[0]["id"] == 1 and bar.text().startswith("Look in Sent")
    assert [n["id"] for n in bar.notices[1:]] == list(range(39, 32, -1))


def test_the_pill_says_what_the_line_shows(bar):
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    ret = QtCore.QMetaObject.invokeMethod(bar.pill, "snapshot", QtCore.Qt.DirectConnection,
                                          QtCore.Q_RETURN_ARG("QVariant"))
    state = ret.toVariant() if hasattr(ret, "toVariant") else ret
    assert state["noticeShown"] is True and state["mode"] == "idle"
    assert [n["line"] for n in state["notices"]] == ["Priya Shah: Launch date"]


def test_on_a_narrow_line_the_chips_go_under_the_words_and_still_answer(bar):
    bar.win.setWidth(400)   # a window shares the stage: the bar is as wide as the pill may be
    bar.pump()
    bar.notice(7, "Priya Shah: Launch date, and the plan for the week after", actions=REPLY)
    line = bar.item("statusLine")
    assert line.property("narrow") is True
    assert bar.items("noticeRow") and bar.labels() == ["Reply", "Open"]
    words, cross = bar.item("line"), bar.item("noticeDismiss")
    where = [it.mapToScene(QtCore.QPointF(0, 0)) for it in (words, cross)]
    for _, chip in bar.chips():
        at = chip.mapToScene(QtCore.QPointF(0, 0))
        assert at.y() >= where[0].y() + words.height() - 1   # under the words, not beside them
        assert at.x() + chip.width() <= line.mapToScene(QtCore.QPointF(line.width(), 0)).x()
    assert cross.isVisible() and where[1].y() < bar.chips()[0][1].mapToScene(QtCore.QPointF(0, 0)).y()
    bar.snap("notice-4-narrow")
    bar.pump(0.3)   # the line grows to take the second row; a chip outside it is clipped, not pressable
    bar.click_item(bar.chips()[0][1])
    assert presses(bar)[-1] == {"type": "notice_action", "id": 7, "action": "reply"}
    bar.notice(8, "Just so you know")   # no chips: no second row
    assert bar.chips() == [] and bar.items("noticeRow") == []
    bar.win.setWidth(820)
    bar.pump()
    bar.notice(9, "Priya Shah: Launch date", actions=REPLY)
    assert line.property("narrow") is False and bar.items("noticeRow") == []
    assert bar.labels() == ["Reply", "Open"]


UNSURE = "I can't tell whether that went. Look in Sent before you press Send again."
RECEIPT = "Sent to Priya from maya@acme.example · 09:08"


def changed_turn(bar):
    """A turn that changed something: its closing line stays, with Undo, until the next prompt."""
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="turn_end", turn=1, seconds=3, changed=True, summary="Installed ffmpeg.")
    assert bar.pill.property("sticky") and bar.text() == "Installed ffmpeg."


def test_a_warning_is_read_over_a_closing_line_that_would_stay_for_good(bar):
    changed_turn(bar)
    bar.pill.setProperty("fadeAfter", 100)
    bar.notice(1, UNSURE, tone="error", ttl=0)
    bar.notice(2, RECEIPT, tone="done", ttl=120)
    # Not after the line's 12 s: at once, since a sticky line never fades by itself.
    assert shown(bar) and bar.text() == UNSURE and bar.text("noticeMore") == "+1"
    assert bar.items("undoButton") == [] and bar.items("detailsButton") == []   # the notice has the line
    bar.click_item(bar.item("line"))
    assert not any(m["type"] == "details" for m in bar.sent)   # a tap on a warning is not a tap on the turn
    bar.away()   # a line under the pointer is kept; once it is gone, the finished line under the warning ages
    bar.pump(0.6)
    assert bar.pill.property("mode") == "idle" and shown(bar) and bar.text() == UNSURE
    bar.click_item(bar.item("noticeDismiss"))
    assert bar.text() == RECEIPT   # the receipt is next, not the Installed line that already went


def test_an_answer_to_what_a_turn_wants_to_keep_leaves_a_meetings_join_on_the_line(bar):
    held = {"id": "h-1", "text": "Likes green tea", "from": "a.example"}
    bar.send(kind="turn_start", turn=4, prompt="read that page")
    bar.send(kind="turn_end", turn=4, seconds=3, summary="Read it.", held=[held])
    bar.feed(type="card", card={"type": "list", "id": "holding", "title": "What I am holding", "source": "holding",
                                "say": "", "rows": [{"id": "h-1", "title": "From a.example", "sub": held["text"],
                                                     "actions": [{"id": "keep", "label": "Keep"}]}]})
    bar.pill.setProperty("fadeAfter", 200)
    meeting(bar, 1)
    bar.pump(0.8)                                                              # the closing line has its time first
    assert bar.pill.property("sticky") and bar.pill.property("lineRead")
    assert bar.text() == MEETING and bar.labels() == ["Join", "Brief me"]
    bar.feed(type="memory", op="keep", id="h-1", ok=True)                      # Keep, on the card's row
    assert bar.pill.property("sticky") is False
    assert bar.text() == MEETING and bar.labels() == ["Join", "Brief me"] and bar.warnings == []


def test_the_ten_percent_battery_line_leaves_a_finished_turn_its_answer_and_undo(bar):
    changed_turn(bar)
    bar.feed(type="notice", id=1, source="battery", line="Battery at 9%. Plug in the charger soon.", tone="step",
             keep=True, actions=[], ttl=0, at=1001.0)
    assert not shown(bar) and bar.text() == "Installed ffmpeg." and len(bar.items("undoButton")) == 1
    # The 5% one is a warning: it takes the line at once, as any warning does.
    bar.feed(type="notice", id=1, source="battery", line="Battery at 5%. Plug in now.", tone="error", keep=True,
             actions=[], ttl=0, at=1002.0)
    assert shown(bar) and bar.text() == "Battery at 5%. Plug in now."


def test_news_waits_behind_a_sticky_line_and_comes_when_it_gives_way(bar):
    changed_turn(bar)
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    assert not shown(bar) and bar.text() == "Installed ffmpeg." and bar.chips() == []
    bar.pill.setProperty("fadeAfter", 200)
    bar.pump(0.8)   # a sticky line with nothing waiting would stay; this one has something waiting
    assert bar.pill.property("mode") == "idle" and not bar.pill.property("sticky")
    assert shown(bar) and bar.text() == "Priya Shah: Launch date" and bar.labels() == ["Reply", "Open"]


def test_a_sticky_line_with_no_notice_waiting_stays_with_its_undo(bar):
    changed_turn(bar)
    bar.pill.setProperty("fadeAfter", 100)
    bar.pump(0.8)
    assert bar.pill.property("mode") == "closing" and bar.pill.property("sticky")
    assert len(bar.items("undoButton")) == 1


def test_a_warning_waits_for_a_running_turn_and_is_there_when_it_ends(bar):
    bar.call("submit", "install ffmpeg")
    bar.send(kind="turn_start", turn=1, prompt="install ffmpeg")
    bar.send(kind="status", turn=1, text="Installing ffmpeg", source="step", risk="system", command="sudo pacman -S ffmpeg")
    bar.notice(1, "That was not your press on Send.", tone="error")
    assert bar.text() == "Installing ffmpeg" and not shown(bar)   # the step with its command is not covered
    bar.send(kind="turn_end", turn=1, seconds=3, changed=True, summary="Installed ffmpeg.")
    assert shown(bar) and bar.text() == "That was not your press on Send."   # no wait for the line to fade


def test_a_warning_is_read_over_an_answer_and_over_the_setup_line_and_news_is_not(bar):
    bar.feed(type="setup", state="signed_out", line="Claude signed you out.", tone="error",
             actions=[{"id": "signin", "label": "Sign in", "style": "primary"}])
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    assert not shown(bar) and bar.text() == "Claude signed you out."   # news waits for the machine to be ready
    bar.notice(2, UNSURE, tone="error")
    assert bar.text() == UNSURE and bar.pill.property("mode") == "setup"
    bar.click_item(bar.item("noticeDismiss"))
    assert bar.text() == "Claude signed you out." and not shown(bar)
    bar.feed(type="setup", state="ready", line="", tone="done", actions=[])
    assert bar.text() == "Priya Shah: Launch date"
    bar.call("submit", "browser")
    bar.send(kind="local", action="panel", phase="done", ok=True, text="Opened the browser.")
    assert bar.pill.property("mode") == "local" and not shown(bar)
    bar.notice(3, UNSURE, tone="error")
    assert bar.text() == UNSURE and shown(bar)


def test_a_chip_the_person_pressed_is_gone_when_agentd_ends_it_though_the_pointer_is_on_it(bar):
    bar.notice(1, "Leo Park: Quick question", actions=REPLY)
    bar.notice(2, "Priya Shah: Launch date", actions=REPLY)
    reply = bar.chips()[0][1]
    bar.hover(reply)
    assert bar.pill.property("hovers") == 1
    bar.click_item(reply)
    assert presses(bar)[-1] == {"type": "notice_action", "id": 2, "action": "reply"}
    bar.feed(type="notice_end", id=2)   # agentd answered the press and ended it
    assert bar.lines() == ["Leo Park: Quick question"] and bar.labels() == ["Reply", "Open"]
    assert bar.pill.property("hovers") == 1   # still over the line, now the next one's
    # Only a press counts: the one nobody pressed is still kept while it is read.
    bar.feed(type="notice_end", id=1)
    assert [n["ended"] for n in bar.notices] == [True] and bar.labels() == []
    bar.away()
    assert bar.notices == []


def test_a_chip_pressed_before_a_change_is_not_remembered_for_the_changed_notice(bar):
    bar.notice(1, "Reply to Priya is ready. Sending is yours.", actions=REPLY)
    bar.hover(bar.chips()[0][1])
    bar.click_item(bar.chips()[0][1])
    bar.notice(1, "I could not make that draft.", tone="error", actions=[], at=2000.0)   # the press failed
    bar.feed(type="notice_end", id=1)   # later, by itself
    assert [n["ended"] for n in bar.notices] == [True]   # read until the pointer leaves, as any other
    bar.away()
    assert bar.notices == []


def test_the_pointer_over_anything_else_on_the_stage_keeps_an_ended_notice_too(bar):
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    bar.pill.setProperty("hovers", 1)   # what a picture above the line adds: the count is the stage's, not the line's
    bar.feed(type="notice_end", id=1)
    assert bar.lines() == ["Priya Shah: Launch date"] and bar.labels() == []
    bar.pill.setProperty("hovers", 0)
    bar.pump()
    assert bar.notices == []


def test_a_line_with_nothing_to_say_is_no_notice(bar):
    bar.feed(type="notice", id=1, line="  \u202e \n\t\u2066 ", tone="ask", actions=REPLY)
    bar.feed(type="notice", id=2, line="", tone="ask", actions=REPLY)
    bar.feed(type="notice", id=3, line=None, tone="ask", actions=REPLY)
    assert bar.notices == [] and not shown(bar)
    bar.notice(4, "Priya Shah: Launch date", actions=REPLY)
    bar.feed(type="notice", id=4, line="\u202e", tone="error", actions=[])   # a change that says nothing
    assert bar.lines() == ["Priya Shah: Launch date"]   # leaves what was said


def test_an_id_is_a_number_whichever_way_it_comes(bar):
    bar.feed(type="notice", id="5", line="Priya Shah: Launch date", tone="ask", actions=REPLY)
    assert [n["id"] for n in bar.notices] == [5]
    bar.feed(type="notice_end", id="5")
    assert bar.notices == []
    bar.notice(6, "Leo Park: Quick question")
    bar.feed(type="notice_end", id="not a number")
    bar.feed(type="notice_end")
    assert [n["id"] for n in bar.notices] == [6]


def test_the_shell_serves_the_line_to_the_smoke_and_takes_a_notice_by_ipc_only_for_a_test():
    shell = (SHELL / "shell.qml").read_text()
    # The VM smoke and the desktop test read the line through this; the offscreen harness has no Quickshell.
    assert re.search(r'target: "line"[^}]*function state\(\): string \{ return JSON.stringify\(pillState.snapshot\(\)\) \}', shell)
    # Anything of the person's, an agent's shell included, can call `desk inject`: it may not forge or end a notice.
    inject = shell[shell.index("function inject("):]
    inject = inject[:inject.index("\n        }\n") + 1]
    assert 'startsWith("notice")' in inject and 'Quickshell.env("BOMBADIL_BAR_INJECT") !== "1"' in inject
    assert inject.index("return") < inject.index("root.handle(message)")
    assert 'BOMBADIL_BAR_INJECT="1"' in (Path(__file__).parent / "desktop/driver.py").read_text()
    # And nothing on the image sets it.
    iso = SHELL.parent / "iso"
    assert [str(f) for f in iso.rglob("*") if f.is_file() and not f.is_symlink() and f.stat().st_size < 1 << 20
            and "BOMBADIL_BAR_INJECT" in f.read_text(errors="ignore")] == []


def test_the_bar_loads_without_qml_warnings(bar):
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY, ttl=300)
    bar.notice(2, "Sorry", tone="error")
    bar.click_item(bar.item("noticeDismiss"))
    bar.feed(type="notice_end", id=1)
    bar.call("submit", "hello")
    bar.send(kind="turn_start", turn=1, prompt="hello")
    bar.send(kind="turn_end", turn=1, seconds=1, changed=True, summary="Did it.")
    assert bar.warnings == []


# -- the keyboard: Tab in the pill's empty field goes to the chips of the notice on the line --

# What the bar has round the line: the real card above it, and the pill's field with the handlers of shell.qml, which
# needs Quickshell.
KEYS = """
import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Layouts
import "%%s"

Window {
    id: w
    width: 820; height: 720; visible: true
    color: "#3b4a5a"
    property var sent: []
    property int handOffs: 0
    property int typings: 0
    function feed(line) { pillState.handle(JSON.parse(line)) }
    PillState {
        id: pillState
        objectName: "pill"
        onOutgoing: msg => w.sent = w.sent.concat([msg])
        onHandOff: w.handOffs += 1
        onTyping: w.typings += 1
        onFocusPill: input.forceActiveFocus()
    }
    QtObject { id: devState; objectName: "sessions"; property var sessions: []; property int nexts: 0
               function next() { nexts += 1 } }
    QtObject { id: root; objectName: "root"; property int released: 0; function release() { released += 1 } }
    QtObject { id: win; objectName: "win"; property bool talking: false }    // (the bar's own: a take is on)
    QtObject { id: cardHost; property var item: host }
    ColumnLayout {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 12 }
        spacing: 8
        CardHost { id: host; pill: pillState; maxHeight: 420; Layout.fillWidth: true }
        StatusLine { id: statusLine; objectName: "statusLine"; pill: pillState; field: input; Layout.fillWidth: true }
        PersonaCard { pill: pillState; Layout.fillWidth: true }
        Rectangle {
            Layout.fillWidth: true; implicitHeight: 52; radius: 26; color: "#f01a1d21"
            TextField {
                id: input
                objectName: "pillField"
                anchors { fill: parent; margins: 8 }
                focus: true
                %s
            }
        }
    }
}
"""
TAB, BACK, ENTER, ESC, SPACE = (getattr(QtCore.Qt, f"Key_{k}") for k in ("Tab", "Backtab", "Return", "Escape", "Space"))


@pytest.fixture
def keyed(app, tmp_path, monkeypatch):
    monkeypatch.setitem(globals(), "HARNESS", KEYS % tab_of_the_shell())
    b = Bar(app, tmp_path)
    b.send(type="status", busy=False, provider="claude", queue=[])
    b.field = b.item("pillField")
    b.field.forceActiveFocus()
    yield b
    b.win.close()
    b.engine.deleteLater()
    b.pump()


@pytest.fixture
def levelled(app, tmp_path, monkeypatch):
    """The same with the level a key shows over the line (tests/test_level_qml.py), as shell.qml has it."""
    source = (KEYS % tab_of_the_shell()).replace(
        "    ColumnLayout {\n", "    LevelState { id: levelState; objectName: \"level\" }\n    ColumnLayout {\n", 1).replace(
        "pill: pillState; field: input;", "pill: pillState; field: input; level: levelState;")
    assert "level: levelState" in source and "LevelState {" in source
    monkeypatch.setitem(globals(), "HARNESS", source)
    b = Bar(app, tmp_path)
    b.send(type="status", busy=False, provider="claude", queue=[])
    b.field = b.item("pillField")
    b.field.forceActiveFocus()
    yield b
    b.win.close()
    b.engine.deleteLater()
    b.pump()


def level(bar):
    QtCore.QMetaObject.invokeMethod(bar.win.findChild(QtCore.QObject, "level"), "show", QtCore.Qt.DirectConnection,
                                    *[QtCore.Q_ARG("QVariant", a) for a in ("volume", 45, False, "")])
    bar.pump(0.1)
    assert bar.item("statusLine").property("levelTop") is True


def press(bar, *keys):
    for key in keys:
        QtTest.QTest.keyClick(bar.win, key)
        bar.pump(0.02)


def on(bar):
    """What has the keyboard: a chip by its label, a card's button by its own, else the item's name."""
    it = bar.win.activeFocusItem()
    if it is None:
        return None
    return next((label for label, chip in bar.chips() if chip == it), it.property("label") or it.objectName())


def presses(bar):
    return [m for m in bar.sent if m["type"].startswith("notice")]


def test_tab_stays_in_the_field_while_words_are_being_said(keyed):
    bar = keyed
    meeting(bar, 1)
    take = bar.win.findChild(QtCore.QObject, "win")
    take.setProperty("talking", True)
    press(bar, TAB)
    assert on(bar) == "pillField"
    press(bar, BACK)
    assert on(bar) == "pillField"
    take.setProperty("talking", False)
    press(bar, TAB)
    assert on(bar) == "Join" and bar.warnings == []


def test_tab_goes_over_the_chips_and_the_cross_and_back_to_the_pill(keyed):
    bar = keyed
    press(bar, TAB)
    assert on(bar) == "pillField"                                      # nothing on the line: nothing to go to
    meeting(bar, 1)
    seen = []
    for _ in range(5):
        press(bar, TAB)
        seen.append(on(bar))
    assert seen == ["Join", "Brief me", "noticeDismiss", "pillField", "Join"]
    assert bar.win.property("typings") == 5                            # (the bar's idle wait starts again at each)
    seen = []
    press(bar, TAB, TAB)
    for _ in range(3):
        press(bar, BACK)
        seen.append(on(bar))
    assert seen == ["Brief me", "Join", "pillField"]
    seen = []
    for _ in range(4):                                                 # and in from its other end
        press(bar, BACK)
        seen.append(on(bar))
    assert seen == ["noticeDismiss", "Brief me", "Join", "pillField"]
    assert presses(bar) == [] and bar.win.property("handOffs") == 0
    # Words that are typed stay the person's: Tab completes them, and Shift+Tab leaves them alone too.
    bar.field.setProperty("text", "zzz")
    press(bar, TAB, BACK)
    assert on(bar) == "pillField" and bar.field.property("text") == "zzz" and bar.warnings == []


def test_enter_and_space_press_the_chip_the_keyboard_is_on(keyed):
    bar = keyed
    meeting(bar, 4)
    press(bar, TAB, ENTER)
    assert presses(bar) == [{"type": "notice_action", "id": 4, "action": "join"}]
    assert bar.win.property("handOffs") == 1                           # the call's window can take the keyboard
    press(bar, TAB, SPACE)
    assert presses(bar)[1:] == [{"type": "notice_action", "id": 4, "action": "brief"}]
    press(bar, TAB, SPACE)                                             # the cross
    assert presses(bar)[2:] == [{"type": "notice_dismiss", "id": 4}]
    assert bar.notices == [] and on(bar) == "pillField" and bar.warnings == []


def test_the_chip_with_the_keyboard_has_the_ring_of_every_other_control(keyed):
    bar = keyed
    meeting(bar, 1)
    bar.pump(0.4)

    def rings():
        found = sorted(bar.items("keyRing"), key=lambda r: r.mapToScene(QtCore.QPointF(0, 0)).x())
        return [(QtQml.QQmlProperty(r, "border.width").read(), QtQml.QQmlProperty(r, "border.color").read().name())
                for r in found]
    assert [width for width, _ in rings()] == [0, 0, 0]
    press(bar, TAB)
    assert rings()[0] == (THEME["focusRing"], THEME["borderActive"]) and [w for w, _ in rings()[1:]] == [0, 0]
    line = bar.item("statusLine")
    for ring in bar.items("keyRing"):                                  # (the line cuts off what stands out of it)
        box = ring.mapRectToItem(line, QtCore.QRectF(0, 0, ring.width(), ring.height()))
        assert QtCore.QRectF(0, 0, line.width(), line.height()).contains(box)
    bar.snap("notice-6-join-has-the-keyboard")
    press(bar, TAB, TAB)
    assert [w for w, _ in rings()] == [0, 0, THEME["focusRing"]]
    bar.snap("notice-7-the-cross-has-the-keyboard")


def test_esc_on_a_chip_puts_the_notice_away_and_the_pill_has_the_keyboard(keyed):
    bar = keyed
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    meeting(bar, 2)
    for tabs in (1, 3):                                                # from a chip, and from the cross
        press(bar, *[TAB] * tabs)
        press(bar, ESC)
        assert on(bar) == "pillField"
    assert presses(bar) == [{"type": "notice_dismiss", "id": 2}, {"type": "notice_dismiss", "id": 1}]
    assert bar.notices == [] and bar.win.property("handOffs") == 0 and bar.warnings == []


def test_a_notice_that_goes_gives_the_keyboard_to_the_pill_and_never_to_the_next_ones_chip(keyed):
    bar = keyed
    bar.notice(1, "Priya Shah: Launch date", actions=REPLY)
    meeting(bar, 2)
    for tabs in (1, 3):
        press(bar, *[TAB] * tabs)
        assert on(bar) != "pillField"
        meeting(bar, 10 + tabs)                                        # a newer one takes the line
        assert on(bar) == "pillField"
        press(bar, ENTER, SPACE)                                       # what was meant for the one before
        assert bar.field.property("text") == " "
        bar.field.setProperty("text", "")
        press(bar, *[TAB] * tabs)
        bar.feed(type="notice_end", id=10 + tabs)                      # and agentd ends it
        assert on(bar) == "pillField"
    press(bar, TAB)
    bar.send(kind="turn_start", turn=1, prompt="from an app")          # a turn takes the line
    assert bar.chips() == [] and on(bar) == "pillField"
    assert presses(bar) == [] and bar.warnings == []


def test_the_minutes_that_count_down_leave_the_keyboard_where_it_is(keyed):
    bar = keyed
    meeting(bar, 1)
    press(bar, TAB, TAB)
    chip = bar.win.activeFocusItem()
    meeting(bar, 1, "Design review in 4 min · Meet", at=1001.0)
    assert bar.text() == "Design review in 4 min · Meet" and on(bar) == "Brief me" and bar.win.activeFocusItem() == chip
    # A chip that is there again has it too: a call was added, and Join came before Brief me.
    meeting(bar, 2, "Budget in 5 min", actions=JOIN[1:])
    press(bar, TAB)
    assert on(bar) == "Brief me"
    meeting(bar, 2, "Budget in 4 min · Meet", at=1002.0)
    assert bar.labels() == ["Join", "Brief me"] and on(bar) == "Brief me"
    meeting(bar, 2, "Budget in 3 min", actions=JOIN[:1], at=1002.0)
    assert bar.labels() == ["Join"] and on(bar) == "pillField" and bar.warnings == []


def test_a_warning_is_not_taken_from_under_the_keyboard(keyed):
    bar = keyed
    bar.pill.setProperty("readFor", 300)
    bar.notice(1, BROKEN, tone="error", actions=FIX)
    meeting(bar, 2)
    press(bar, TAB)
    bar.pump(0.8)
    assert bar.text() == BROKEN and on(bar) == "Fix"
    press(bar, BACK)
    bar.pump(0.4)
    assert bar.text() == MEETING and on(bar) == "pillField" and bar.warnings == []


def test_a_volume_key_leaves_the_keyboard_on_the_chip_it_is_on(levelled):
    """The sound is turned up, and then Enter is pressed on Join."""
    bar = levelled
    meeting(bar, 1)
    press(bar, TAB)
    level(bar)
    assert on(bar) == "Join" and bar.pill.property("noticeKeys") is True
    press(bar, ENTER)
    assert presses(bar) == [{"type": "notice_action", "id": 1, "action": "join"}]
    # From the field, which had it as the level came.
    bar.feed(type="notice_end", id=1)
    meeting(bar, 2)
    level(bar)
    press(bar, TAB, TAB)
    assert on(bar) == "Brief me"
    press(bar, BACK, BACK)
    assert on(bar) == "pillField" and bar.warnings == []


def test_a_warning_is_not_taken_from_under_the_keyboard_by_a_volume_key(levelled):
    bar = levelled
    bar.pill.setProperty("readFor", 400)
    bar.notice(1, BROKEN, tone="error", actions=FIX)
    meeting(bar, 2)
    press(bar, TAB)
    bar.pump(0.6)
    level(bar)
    assert bar.text() == BROKEN and on(bar) == "Fix"
    chip = dict(bar.chips())["Fix"]
    at = chip.mapToScene(QtCore.QPointF(chip.width() / 2, chip.height() / 2)).toPoint()
    QtTest.QTest.mouseClick(bar.win, QtCore.Qt.MouseButton.LeftButton, QtCore.Qt.KeyboardModifier.NoModifier, at)
    bar.pump(0.05)
    assert presses(bar) == [] and bar.warnings == []                   # and nobody presses what they cannot see


def test_a_notice_with_no_chips_has_its_cross_and_a_narrow_line_is_gone_through_alike(keyed):
    bar = keyed
    bar.notice(1, "Just so you know")
    press(bar, TAB)
    assert on(bar) == "noticeDismiss"
    press(bar, BACK)
    assert on(bar) == "pillField"
    bar.win.setWidth(400)
    meeting(bar, 2)
    bar.pump(0.3)
    assert bar.item("statusLine").property("narrow") is True
    seen = []
    for key in (TAB, TAB, TAB, BACK, TAB, TAB):
        press(bar, key)
        seen.append(on(bar))
    assert seen == ["Join", "Brief me", "noticeDismiss", "Brief me", "noticeDismiss", "pillField"]
    # Shift+Tab in the empty field goes in from the other end, however wide the line is.
    for width in (400, 820, 400):
        bar.win.setWidth(width)
        bar.pump(0.3)
        seen = []
        for _ in range(4):
            press(bar, BACK)
            seen.append(on(bar))
        assert seen == ["noticeDismiss", "Brief me", "Join", "pillField"]
        bar.field.forceActiveFocus()
    # The line turns narrow while its cross has the keyboard: that says nothing in the log, and the chips are still
    # on the way there from a card.
    bar.win.setWidth(820)
    bar.pump(0.3)
    press(bar, TAB, TAB, TAB)
    bar.win.setWidth(400)
    bar.pump(0.3)
    assert on(bar) == "noticeDismiss" and bar.warnings == []
    press(bar, TAB)
    assert on(bar) == "pillField" and bar.item("noticeDismiss").property("activeFocusOnTab") is False
    press(bar, TAB)
    bar.win.setWidth(820)                                              # the window beside it went: the chips move up
    bar.pump()
    assert bar.labels() == ["Join", "Brief me"] and on(bar) == "pillField" and bar.warnings == []


def test_a_list_card_comes_first_and_tab_goes_on_from_it_to_the_line(keyed):
    bar = keyed
    made, errors = cards.accept({"type": "list", "id": "list:connected", "title": "Connected here", "source": "connect",
                                 "rows": [{"id": "slack:w1", "title": "Slack", "state": "ok",
                                           "actions": [{"id": "disconnect", "label": "Disconnect"}]}]})
    assert made is not None, errors
    sessions, root = [bar.win.findChild(QtCore.QObject, n) for n in ("sessions", "root")]
    sessions.setProperty("sessions", [{"key": "a"}])
    meeting(bar, 1)
    bar.feed(type="card", card=made)
    for width in (820, 400):                                           # beside a window the line is narrow
        bar.win.setWidth(width)
        bar.pump(0.3)
        seen = []
        for _ in range(5):
            press(bar, TAB)
            seen.append(on(bar))
        assert seen == ["Disconnect", "Join", "Brief me", "noticeDismiss", "pillField"]
    press(bar, TAB, TAB, BACK)
    assert on(bar) == "Disconnect"                                     # and back the way it came
    bar.field.forceActiveFocus()
    bar.feed(type="card", card={"type": "list", "id": "list:connected", "gone": True})
    press(bar, TAB)
    assert on(bar) == "Join" and sessions.property("nexts") == 0       # the line, then the sessions
    press(bar, ESC, TAB)
    assert on(bar) == "pillField" and sessions.property("nexts") == 1 and root.property("released") == 1
    assert bar.warnings == []


def test_super_leaves_a_question_on_the_line_and_its_buttons_a_tab_away_while_the_ai_rests(keyed):
    bar = keyed
    rests(bar)
    faded(bar)
    asked(bar)
    for _ in range(2):
        bar.feed(type="summon")                                        # Super: the Enter gave the keyboard back
        assert bar.text() == WHICH and bar.labels() == ["Google", "Outlook", "Another"]
    press(bar, TAB)
    assert on(bar) == "Google"
    press(bar, ENTER)
    assert presses(bar) == [{"type": "notice_action", "id": 2, "action": "google"}]
    bar.feed(type="notice_end", id=2)
    bar.notice(4, "Setting up your calendar.", tone="step", actions=CANCEL, source="connect")
    assert bar.text() == "Setting up your calendar." and on(bar) == "pillField"
    bar.feed(type="notice_end", id=4)
    bar.feed(type="summon")
    assert bar.text() == RESTS and on(bar) == "pillField"              # why the AI does not answer, now that it is free
    faded(bar)
    # With news on the line, or with nothing, Super says it at once.
    bar.notice(3, "Priya Shah: Launch date", actions=REPLY)
    bar.feed(type="summon")
    assert bar.text() == RESTS and bar.warnings == []


def test_shift_tab_in_the_empty_field_goes_back_to_the_name_when_it_is_asked(keyed):
    bar = keyed
    meeting(bar, 1)
    bar.feed(type="persona_ask", line="What shall I call you?", name="", voice="merry", current=False,
             voices=[{"id": "merry", "name": "Merry", "card": "Hello{n}."}])
    for width in (820, 400):
        bar.win.setWidth(width)
        bar.pump(0.3)
        bar.field.forceActiveFocus()                                   # (Super on the name card: the keys go to the pill)
        press(bar, BACK)
        assert on(bar) == "nameField"                                  # it stands next to the field, before the line
    press(bar, ESC)
    bar.pump(0.4)
    bar.field.forceActiveFocus()
    press(bar, BACK)
    assert on(bar) == "noticeDismiss" and bar.warnings == []


def test_buttons_that_change_under_the_keyboard_leave_the_way_back_to_the_pill(keyed):
    bar = keyed
    bar.feed(type="card", card=reply_card())
    meeting(bar, 1)
    press(bar, TAB, TAB)
    assert on(bar) == "Brief me"
    meeting(bar, 1, "Design review in 4 min", actions=JOIN[1:])        # its call is gone, and Join with it
    assert on(bar) == "Brief me"
    press(bar, BACK)
    assert on(bar) == "pillField" and bar.warnings == []               # and not into the card above


def test_the_shell_gives_the_line_the_pills_field_and_asks_for_tab_only_when_it_goes_there():
    shell = (SHELL / "shell.qml").read_text()
    assert re.search(r"StatusLine \{\s*id: statusLine\s[^}]*\bfield: input\b", shell)
    # The empty pill says that Tab goes to a waiting session ("reviewer on Acme: run the migration?   ⇥") only while it
    # does: with a notice on the line it goes to that one's chips.
    assert re.search(r'devState\.line \+ \(pillState\.noticeShown \? "" : "   ⇥"\)', shell)


# -- Reply on a message or a notification: the card that comes of it takes the keyboard --

def reply_card(by="person", id="msg:n7"):
    """A message card with a box to reply in, as agentd sends it (made by the validator that guards the bar)."""
    card = {"type": "message", "id": id, "title": "Priya Shah in #launch", "source": "connect",
            "say": "Reply in #launch. Sending is yours.",
            "thread": [{"ref": "slack:w1/C1/1", "from": "Priya Shah", "text": "Can we lock the 14th?",
                        "ts": time.time() - 60, "mine": False, "unread": True}],
            "reply": {"proposal": "p1", "kind": "slack_reply", "target": "slack:w1/C1/1", "where": "#launch",
                      "content": "", "warnings": [], "fingerprint": "", "ready": False, "state": "open", "by": by,
                      "receipt": None, "note": ""}}
    out, errors = cards.accept(card)
    assert out is not None, errors
    return out


def keys(bar):
    return bar.win.property("keys")


@pytest.mark.parametrize("source", ["connect", "notify"])
def test_a_reply_chip_asks_for_the_keyboard_and_the_card_with_a_box_that_comes_takes_it(bar, source):
    bar.notice(3, "Priya Shah: Can we lock the 14th?", actions=REPLY, ttl=300, source=source)
    bar.click_item(bar.chips()[0][1])
    assert presses(bar)[-1] == {"type": "notice_action", "id": 3, "action": "reply"}
    assert keys(bar) == 0                                  # nothing yet: the card is not there
    bar.feed(type="card", card=reply_card())
    assert keys(bar) == 1
    bar.feed(type="card", card=reply_card())               # the same card again (a draft changed): once is enough
    assert keys(bar) == 1


def test_a_reply_that_goes_back_to_an_agents_draft_takes_the_keyboard_and_no_other_draft_does(bar):
    """A notice does not say which card its Reply will bring, but agentd ends it right after that card."""
    def reply(id):
        bar.notice(id, "Priya Shah in #launch: Can we lock the 14th?", actions=REPLY, ttl=60, source="connect")
        bar.click_item(bar.chips()[0][1])
    reply(3)
    bar.feed(type="card", card=reply_card(by="agent", id="msg:n8"))    # what a turn just drafted for somebody else
    bar.feed(type="desk", rail=[])
    assert keys(bar) == 0
    bar.feed(type="card", card=reply_card(by="agent"))
    bar.feed(type="notice_end", id=3)
    assert keys(bar) == 1
    # Not a draft that is up when the notice ends for another reason, nor one that comes with the end of another
    # notice, nor one that comes too late.
    reply(4)
    bar.feed(type="card", card=reply_card(by="agent", id="msg:n8"))
    bar.feed(type="desk", rail=[])
    bar.feed(type="notice_end", id=4)
    reply(5)
    bar.notice(6, "Priya Shah: Launch date", actions=REPLY)
    bar.feed(type="card", card=reply_card(by="agent", id="msg:n8"))
    bar.feed(type="notice_end", id=6)
    bar.pill.setProperty("_askedAt", bar.pill.property("_askedAt") - 9000)
    bar.feed(type="card", card=reply_card(by="agent"))
    bar.feed(type="notice_end", id=5)
    assert keys(bar) == 1 and bar.warnings == []


def test_a_card_an_agent_opened_does_not_take_the_keyboard(bar):
    bar.feed(type="card", card=reply_card())
    assert keys(bar) == 0
    bar.notice(4, "Priya Shah: Can we lock the 14th?", actions=REPLY, ttl=300, source="connect")
    bar.click_item(bar.chips()[1][1])                      # Open is not Reply
    bar.feed(type="card", card=reply_card(id="msg:n8"))
    assert keys(bar) == 0


def test_mails_reply_chip_opens_a_window_not_a_card_and_asks_for_no_keys(bar):
    bar.notice(5, "Priya Shah: Launch date", actions=REPLY, ttl=300, source="mail")
    bar.click_item(bar.chips()[0][1])
    bar.feed(type="card", card=reply_card())
    assert keys(bar) == 0


def test_a_card_that_comes_long_after_the_reply_takes_nothing(bar):
    bar.notice(6, "Priya Shah: Can we lock the 14th?", actions=REPLY, ttl=300, source="connect")
    bar.click_item(bar.chips()[0][1])
    bar.pill.setProperty("_askedAt", bar.pill.property("_askedAt") - 9000)      # the ask has lapsed (askGrace is 8 s)
    bar.feed(type="card", card=reply_card())
    assert keys(bar) == 0
