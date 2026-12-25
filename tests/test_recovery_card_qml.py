"""The recovery key card above the pill, driven by agentd's messages in an offscreen window.

RecoveryCard and PillState are plain Qt Quick (shell.qml only wraps them in Quickshell types), so they load here
without a compositor. Set BOMBADIL_SCREENS=<dir> to save a picture of each state.
"""

import os
import shutil
import time
from pathlib import Path

import pytest

from bombadil.recovery_key import Paths, RecoveryKey

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
try:
    from PySide6 import QtCore, QtGui, QtQml, QtQuick, QtTest  # QtQuick gives the windows their type
except ImportError as e:
    QtCore = QtGui = QtQml = QtQuick = QtTest = None
    NO_QT = str(e)
else:
    NO_QT = ""

SHELL = Path(__file__).resolve().parents[1] / "shell"
KEY = "-".join(["cbdefghi", "jklnrtuv"] * 4)

HARNESS = """
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "%s"

Window {
    id: w
    width: 820; height: 520; visible: true
    color: "#3b4a5a"
    property var sent: []
    property bool here: true
    property bool suppressed: false
    PillState {
        id: pillState
        objectName: "pill"
        onOutgoing: msg => w.sent = w.sent.concat([msg])
    }
    ColumnLayout {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 12 }
        spacing: 8
        RecoveryCard {
            objectName: "recoveryCard"
            pill: pillState
            here: w.here
            suppressed: w.suppressed
            Layout.fillWidth: true
            Layout.maximumWidth: 560
            Layout.alignment: Qt.AlignHCenter
        }
        TextField { objectName: "pillInput"; Layout.fillWidth: true; focus: true }
    }
}
"""


def real_rows():
    """The squares of a real code, when qrencode is here; a made-up square otherwise."""
    if shutil.which("qrencode"):
        return RecoveryKey(Paths("/nonexistent")).qr(KEY)
    return ["1" * 29] * 29


@pytest.fixture(scope="module")
def app():
    if NO_QT:
        pytest.skip(NO_QT)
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

    def send(self, **ev):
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
        return sorted(found, key=lambda it: it.mapToScene(QtCore.QPointF(0, 0)).y())

    def item(self, name):
        found = self.items(name, visible_only=False)
        return found[0] if found else None

    @property
    def shown(self):
        return bool(self.item("recoveryCard").property("shown"))

    @property
    def sent(self):
        value = self.win.property("sent")
        return [dict(m) for m in (value.toVariant() if hasattr(value, "toVariant") else value)]

    def key(self, **over):
        self.send(**{"type": "recovery_key", "card": 7, "key": KEY, "qr": real_rows(), "again": False, **over})

    def click(self, name):
        it = self.item(name)
        self.pump(0.4)   # the card grows in
        centre = it.mapToScene(QtCore.QPointF(it.width() / 2, it.height() / 2)).toPoint()
        QtTest.QTest.mouseClick(self.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, centre)
        self.pump()

    def snap(self, name):
        out = os.environ.get("BOMBADIL_SCREENS")
        if out:
            self.pump(0.4)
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


def test_the_card_shows_the_key_in_four_lines_beside_its_code(bar):
    assert not bar.shown and not bar.item("recoveryCard").isVisible()
    bar.key()
    assert bar.shown and bar.item("keyTitle").property("text") == "Your recovery key"
    lines = [it.property("text") for it in bar.items("keyLine")]
    assert len(lines) == 4 and "".join(lines) == KEY   # as the password prompt takes it, hyphens and all
    assert bar.item("keyQr").isVisible() and bar.item("keyQr").width() >= 120
    bar.snap("recovery-key")
    assert bar.warnings == []


def test_a_new_key_says_that_the_old_one_no_longer_opens_the_disk(bar):
    bar.key(again=True)
    assert bar.item("keyTitle").property("text") == "Your new recovery key"
    assert "old one no longer opens" in bar.item("keyWhy").property("text")


def test_without_a_code_the_key_is_still_shown(bar):
    bar.key(qr=[])
    assert bar.shown and not bar.item("keyQr").isVisible() and len(bar.items("keyLine")) == 4


def test_the_two_buttons_tell_agentd_and_the_card_waits_for_its_answer(bar):
    bar.key()
    bar.click("keySaved")
    assert bar.sent[-1] == {"type": "recovery_saved", "card": 7} and bar.shown   # agentd takes it away
    bar.click("keyLater")
    assert bar.sent[-1] == {"type": "recovery_later", "card": 7}
    bar.send(type="recovery_key", key=None)
    assert not bar.shown


def test_a_problem_is_said_on_the_card(bar):
    bar.key(problem="Could not delete the saved copy. Try again.")
    assert bar.item("keyProblem").property("text").startswith("Could not delete")


def test_the_card_hides_while_a_turn_runs_so_no_screenshot_holds_the_key(bar):
    bar.key()
    bar.send(type="status", busy=True, provider="claude", queue=[], turn=1)
    assert not bar.shown
    bar.send(type="status", busy=False, provider="claude", queue=[])
    assert bar.shown


def test_the_card_waits_while_the_name_card_is_up_or_it_is_suppressed_or_elsewhere(bar):
    bar.key()
    bar.send(type="persona_ask", line="What should I call you?", name="", voice="merry", current=False, voices=[])
    assert not bar.shown
    bar.send(type="persona")
    assert bar.shown
    bar.win.setProperty("suppressed", True)
    bar.pump()
    assert not bar.shown
    bar.win.setProperty("suppressed", False)
    bar.win.setProperty("here", False)
    bar.pump()
    assert not bar.shown


def test_a_lost_socket_drops_the_card(bar):
    bar.key()
    QtCore.QMetaObject.invokeMethod(bar.pill, "lost")
    bar.pump()
    assert not bar.shown and bar.pill.property("recoveryKey") is None


def test_the_cards_buttons_take_no_keys_from_the_pill(bar):
    field = bar.item("pillInput")
    QtCore.QMetaObject.invokeMethod(field, "forceActiveFocus")
    bar.pump()
    bar.key()
    assert field.property("activeFocus")


def test_every_text_in_the_card_is_plain_text():
    src = (SHELL / "RecoveryCard.qml").read_text()
    assert src.count("Text {") == src.count("textFormat: Text.PlainText")


def test_shell_qml_places_the_card_and_keeps_its_clicks():
    shell = (SHELL / "shell.qml").read_text()
    assert "RecoveryCard {" in shell and "recoveryCard.visible ? recoveryCard : null" in shell
    assert "suppressed: win.capsule || widgetsCard.shown" in shell
    # Above the line, never between it and its choices: at the first start the line asks which AI to use.
    order = [shell.index(f"id: {name}\n") for name in ("cardHost", "recoveryCard", "statusLine", "setupChips", "chips")]
    assert order == sorted(order)


def test_the_code_on_the_card_is_the_one_agentd_sent_square_for_square(bar):
    rows = real_rows()
    bar.key(qr=rows)
    bar.pump(0.4)
    box = bar.item("keyQr")
    cell = box.property("cell")
    drawn = [["0"] * len(rows) for _ in rows]
    for sq in bar.items("keySquares"):
        x, y = round(sq.x() / cell) - 4, round(sq.y() / cell) - 4
        for i in range(round(sq.width() / cell)):
            drawn[y][x + i] = "1"
    assert ["".join(r) for r in drawn] == rows
    assert cell >= 3 and box.width() == cell * (len(rows) + 8)   # the white border a camera needs


def test_the_card_waits_while_the_browser_is_the_persons(bar):
    bar.key()
    bar.send(type="wheel", on=True, line="Yours: Send", host="example.com")
    assert not bar.shown                 # it would lie over the button that waits for their press
    bar.send(type="wheel", on=False, line="", host="")
    assert bar.shown
