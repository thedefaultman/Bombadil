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
        least: !cardHost.shown ? 0 : cardHost.boxed ? cardHost.implicitHeight : cardHost.least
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


def full_day():
    events = [event(n, f"Design review {n}", at(9 + n), at(9 + n, 30)) for n in range(10)]
    tomorrow = [*events, event(20, "Roadmap review", at(9, 30, 1), at(10, 0, 1))]
    made = today.day_card(events, [calendar()], DAY, at(8, 55), LISBON, after=tomorrow)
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
def test_a_short_card_with_a_box_and_the_key_card_are_both_there(bar_at, make):
    bar = bar_at(768)
    bar.key()
    bar.card(make(thread=messages(2)) if make is message_card else make())
    bar.snap(make.__name__)
    assert bar.key_up() and bar.item("cardHost").property("shown")
    assert bar.taken() <= 768 + MARGIN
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


def test_the_bar_is_wired_this_way():
    shell = (SHELL / "shell.qml").read_text()
    assert re.search(r"CardRoom \{\s+id: cardRoom\s+stack: column; picture: cardHost; aside: recoveryCard\s+"
                     r"screenHeight: modelData.height\s+"
                     r"shrinks: !\(cardHost.item && cardHost.item.boxed\)\s+"
                     r"least: !\(cardHost.item && cardHost.item.shown\) \? 0\s+"
                     r": cardHost.item.boxed \? cardHost.item.implicitHeight : cardHost.item.least", shell)
    assert 'Binding { target: cardHost.item; property: "maxHeight"; value: cardRoom.most;' in shell
    assert "crowded: cardRoom.crowded" in shell
