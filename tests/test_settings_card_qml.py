"""The quick settings card, drawn against a real SettingsState in an offscreen window.

SettingsCard and SettingsState are plain Qt Quick (Quickshell only wraps them in shell.qml), so they load here without a
compositor, laid out the way the bar's column lays them out: a card of its own width, centred above a pill. Set
BOMBADIL_SCREENS=<dir> to save a picture of each section.
"""

import json
import os
import time
from pathlib import Path

import pytest
from qml_theme import THEME

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
QtCore = pytest.importorskip("PySide6.QtCore", exc_type=ImportError)
QtGui = pytest.importorskip("PySide6.QtGui", exc_type=ImportError)
QtQml = pytest.importorskip("PySide6.QtQml", exc_type=ImportError)
QtQuick = pytest.importorskip("PySide6.QtQuick", exc_type=ImportError)
QtTest = pytest.importorskip("PySide6.QtTest", exc_type=ImportError)

ROOT = Path(__file__).resolve().parents[1]
SHELL = ROOT / "shell"

HARNESS = """
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "%s"

Window {
    id: w
    width: 440; height: 720; visible: true
    color: "#3b4a5a"
    property var sent: []
    property bool active: true
    property bool talking: false
    property int closed: 0
    property int done: 0
    property int typed: 0
    property int updates: 0
    property int asked: 0
    function feed(line) { settingsState.handle(JSON.parse(line)) }
    function call(name, arg) { return arg === undefined ? settingsState[name]() : settingsState[name](arg) }
    function texts() {
        const out = []
        const walk = it => {
            if (!it.visible) return
            if (it.text !== undefined && it.font !== undefined)
                out.push({ text: String(it.text), family: it.font.family, format: it.textFormat === undefined ? -1 : it.textFormat,
                           name: it.objectName })
            for (let i = 0; i < it.children.length; i++) walk(it.children[i])
        }
        walk(card)
        return out
    }
    SettingsState {
        id: settingsState
        objectName: "settings"
        onOutgoing: msg => w.sent = w.sent.concat([msg])
        onDone: w.done += 1
        onRequested: w.asked += 1
    }
    ColumnLayout {
        anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 12 }
        spacing: 8
        SettingsCard {
            id: card
            settings: settingsState
            active: w.active
            talking: w.talking
            maxHeight: 560
            onClosed: w.closed += 1
            onTypingDone: { w.typed += 1; pill.forceActiveFocus() }     // as shell.qml: the pill has the keys again
            onShowUpdates: w.updates += 1
            Layout.fillWidth: false
            Layout.alignment: Qt.AlignHCenter
        }
        Rectangle {
            Layout.fillWidth: true; implicitHeight: 52; radius: 26; color: "#f01a1d21"
            TextField { id: pill; objectName: "input"; anchors.fill: parent; focus: true; background: null }
        }
    }
}
"""

WIFI = {"available": True, "device": "wlan0", "on": True, "hard": False, "connected": "Acme Office", "connecting": False,
        "wired": False, "networks": [
            {"ssid": "Acme Office", "signal": 82, "secure": True, "enterprise": False, "active": True, "known": True},
            {"ssid": "Acme Guest", "signal": 70, "secure": False, "enterprise": False, "active": False, "known": False},
            {"ssid": "<b>Cafe</b>", "signal": 40, "secure": True, "enterprise": False, "active": False, "known": False},
            {"ssid": "Campus", "signal": 30, "secure": True, "enterprise": True, "active": False, "known": False}]}
QUICK = {"wifi": {k: v for k, v in WIFI.items() if k != "networks"},
         "bluetooth": {"available": True, "on": True, "hard": False, "connected": ["MX Keys"]},
         "volume": {"available": True, "value": 40, "muted": False},
         "brightness": {"available": True, "value": 60},
         "battery": {"present": True, "percent": 81, "plugged": True, "text": "Charging, 40 min left"},
         "profile": {"available": True, "value": "balanced", "choices": ["power-saver", "balanced", "performance"]},
         "updates": "12 updates, 2 of them security fixes"}
SOUND = {"volume": {"available": True, "value": 40, "muted": False}, "mic": {"available": True, "value": 100, "muted": True},
         "sinks": [{"id": 50, "name": "Speakers", "default": True}, {"id": 61, "name": "Headset", "default": False}],
         "sources": [{"id": 51, "name": "Built-in microphone", "default": True},
                     {"id": 62, "name": "Headset microphone", "default": False}]}
DISPLAY = {"brightness": {"available": True, "value": 60},
           "screens": [{"name": "eDP-1", "title": "Built-in screen", "mode": "2880 × 1800", "hz": 90, "scale": 1.5,
                        "off": False, "scales": [1, 1.25, 1.5, 1.6, 2]},
                       {"name": "DP-1", "title": "ACME 4K", "mode": "3840 × 2160", "hz": 60, "scale": 1.75, "off": False,
                        "scales": [1, 1.25, 1.5, 1.75, 2]}]}
POWER = {"battery": QUICK["battery"], "profile": QUICK["profile"],
         "lid": {"available": True, "plugged": "awake", "battery": "sleep"},
         "idle": {"minutes": 20, "choices": [10, 20, 60, 0]}}
SECTIONS = {"quick": QUICK, "wifi": {"wifi": WIFI}, "sound": SOUND, "display": DISPLAY, "power": POWER}


def plain(v):
    return v.toVariant() if hasattr(v, "toVariant") else v


@pytest.fixture(scope="module")
def app():
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


class Card:
    def __init__(self, app, tmp_path):
        self.app = app
        self.warnings = []
        qml = tmp_path / "harness.qml"
        qml.write_text(HARNESS % SHELL.as_uri())
        self.engine = QtQml.QQmlApplicationEngine()
        self.engine.addImportPath(str(ROOT / "share" / "qml"))
        self.engine.warnings.connect(lambda ws: self.warnings.extend(w.toString() for w in ws))
        self.previous = QtCore.qInstallMessageHandler(
            lambda mode, ctx, msg: self.warnings.append(msg) if ".qml" in (ctx.file or "") or "Error" in msg else None)
        self.engine.load(QtCore.QUrl.fromLocalFile(str(qml)))
        assert self.engine.rootObjects(), self.warnings
        self.win = self.engine.rootObjects()[0]
        self.pump()

    def close(self):
        self.win.close()
        self.engine.deleteLater()
        self.pump()
        QtCore.qInstallMessageHandler(self.previous)

    def pump(self, seconds=0.05):
        end = time.monotonic() + seconds
        while True:
            self.app.processEvents()
            if time.monotonic() >= end:
                break
            time.sleep(0.01)

    def send(self, **ev):
        QtCore.QMetaObject.invokeMethod(self.win, "feed", QtCore.Q_ARG("QVariant", json.dumps(ev)))
        self.pump()

    def open(self, section="quick", **parts):
        """A word opens the card at `section`, and agentd answers with that section's parts."""
        self.send(type="settings", op="open", section=section)
        self.state(section, **(parts or SECTIONS[section]))
        self.pump(0.4)
        self.win.setProperty("sent", [])

    def state(self, section, **parts):
        self.send(type="settings", op="state", section=section, **parts)

    @property
    def sent(self):
        return [dict(m) for m in plain(self.win.property("sent"))]

    def take(self):
        out = self.sent
        self.win.setProperty("sent", [])
        return out

    def call(self, name, *args):
        """One of SettingsState's functions, with no turn of the event loop after it."""
        QtCore.QMetaObject.invokeMethod(self.win, "call", QtCore.Q_ARG("QVariant", name),
                                        *[QtCore.Q_ARG("QVariant", a) for a in args or [None]])

    def prop(self, name):
        return plain(self.win.findChild(QtCore.QObject, "settings").property(name))

    def items(self, name, root=None, visible_only=False):
        found, todo = [], [root or self.win.contentItem()]
        while todo:
            it = todo.pop()
            if it.objectName() == name and (it.isVisible() or not visible_only):
                found.append(it)
            todo.extend(it.childItems())
        return found

    def item(self, name):
        found = self.items(name, visible_only=True)
        assert len(found) == 1, f"{name}: {len(found)} shown"
        return found[0]

    def point(self, item, fx=0.5, fy=0.5):
        return item.mapToScene(QtCore.QPointF(item.width() * fx, item.height() * fy)).toPoint()

    def click(self, name_or_item, fx=0.5, fy=0.5):
        item = self.item(name_or_item) if isinstance(name_or_item, str) else name_or_item
        QtTest.QTest.mouseClick(self.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, self.point(item, fx, fy))
        self.pump()

    def texts(self):
        ret = QtCore.QMetaObject.invokeMethod(self.win, "texts", QtCore.Qt.DirectConnection, QtCore.Q_RETURN_ARG("QVariant"))
        return plain(ret)

    def said(self):
        return [t["text"] for t in self.texts()]

    def type(self, text):
        for ch in text:
            QtTest.QTest.keyClick(self.win, ch)
        self.pump()

    def key(self, key):
        QtTest.QTest.keyClick(self.win, key)
        self.pump()

    def snap(self, name):
        out = os.environ.get("BOMBADIL_SCREENS")
        if out:
            self.pump(0.4)
            Path(out).mkdir(parents=True, exist_ok=True)
            self.win.grabWindow().save(str(Path(out) / f"settings-{name}.png"))


@pytest.fixture
def card(app, tmp_path):
    c = Card(app, tmp_path)
    yield c
    c.close()


@pytest.mark.parametrize("section", list(SECTIONS))
def test_every_section_draws_with_no_warning_and_plain_text(card, section):
    card.open(section)
    card.snap(section)
    assert not card.warnings, card.warnings
    words = card.texts()
    assert words
    for t in words:
        assert t["family"] == THEME["fontFamily"], t
        # A network's name, a screen's model: whoever named them wrote them, so they are never read as markup.
        assert t["format"] in (-1, QtCore.Qt.PlainText.value), t
    assert card.item("settingsCard").height() <= 560 + 24


def test_a_card_that_is_closed_asks_for_nothing(card):
    card.pump(3.3)
    assert card.sent == []
    assert not card.items("settingsCard")[0].isVisible()


def test_an_open_card_asks_again_every_few_seconds_and_stops_when_closed(card):
    card.open("quick")
    card.pump(3.4)
    again = [m for m in card.take() if m["op"] == "get"]
    assert again and all(m["section"] == "quick" and m["scan"] is False for m in again)
    card.state("quick", **QUICK)
    card.send(type="settings", op="open", section="quick")   # (a second word: it stays)
    card.state("quick", **QUICK)
    card.click("settingsClose")
    assert card.prop("open") is True      # the harness has no shell: the x only says so
    assert card.win.property("closed") == 1


def test_a_word_opens_it_at_its_part_and_asks_the_shell_for_the_keyboard(card):
    card.send(type="settings", op="open", section="wifi")
    assert card.win.property("asked") == 1
    assert card.sent == [{"type": "settings", "op": "get", "section": "wifi", "scan": True}]
    card.state("wifi", wifi=WIFI)
    card.pump(0.4)
    assert "Connected to Acme Office" in card.said() and "<b>Cafe</b>" in card.said()


def test_a_tab_asks_for_its_own_part(card):
    card.open("quick")
    card.click("section-power")
    assert card.take()[-1] == {"type": "settings", "op": "get", "section": "power", "scan": False}


def test_the_tabs_stay_under_the_pointer_when_the_section_changes(card):
    card.open("quick")
    at = card.point(card.item("section-quick"))
    for section in ("power", "wifi", "display", "sound", "quick"):
        card.click(f"section-{section}")
        assert card.point(card.item("section-quick")) == at, section       # while the card changes its height
        card.state(section, **SECTIONS[section])
        card.pump(0.4)
        assert card.point(card.item("section-quick")) == at, section
    # They are at the foot, with the x beside them.
    scroll = card.item("settingsScroll")
    assert card.point(card.item("settingsClose")).y() > card.point(scroll, fy=1).y()


def test_the_switches_say_what_to_set(card):
    card.open("quick")
    card.click("quickWifiSwitch")
    assert card.take() == [{"type": "settings", "op": "set", "key": "wifi", "value": False, "section": "quick"}]
    assert card.item("quickWifiLine").property("text") == "Off"       # shown at once
    card.click("quickBluetoothSwitch")
    assert card.take()[0]["key"] == "bluetooth"


def test_a_refused_change_says_why(card):
    card.open("quick")
    card.click("quickWifiSwitch")
    card.state("quick", did="wifi", ok=False, text="A key or a switch on the computer keeps the Wi-Fi off.",
               wifi=QUICK["wifi"])
    assert card.item("settingsNote").property("text") == "A key or a switch on the computer keeps the Wi-Fi off."
    assert card.item("quickWifiLine").property("text") == "Connected to Acme Office"      # back to what it is


def test_a_press_on_the_volume_sets_it_and_an_old_answer_does_not_move_it(card):
    card.open("quick")
    level = card.item("volumeLevel")
    card.click(level, fx=0.99)
    sets = [m for m in card.take() if m["key"] == "volume"]
    assert sets and sets[-1]["value"] == 100
    assert level.property("value") == 100
    card.state("quick", volume={"available": True, "value": 40, "muted": False})    # a poll from before the set
    assert level.property("value") == 100
    for _ in sets:
        card.state("quick", did="volume", ok=True, text="", volume={"available": True, "value": 100, "muted": False})
    assert level.property("value") == 100
    card.state("quick", volume={"available": True, "value": 30, "muted": False})    # pressed on the keyboard since
    assert level.property("value") == 30


def test_a_get_sent_before_a_change_does_not_put_the_old_value_back(card):
    card.open("quick")
    card.call("refresh", False)          # the tick's get, on its way
    card.click("quickWifiSwitch")
    off = {**QUICK["wifi"], "on": False, "connected": ""}
    card.state("quick", did="wifi", ok=True, text="", wifi=off)
    card.state("quick", **QUICK)         # the get's answer, read before the switch
    assert card.item("quickWifiSwitch").property("on") is False
    assert card.prop("asked") is False and card.prop("stale") is False
    card.state("quick", **QUICK)         # only the one: what comes after is believed
    assert card.item("quickWifiSwitch").property("on") is True


def test_a_card_that_was_closed_drops_no_answer_when_it_is_up_again(card):
    card.open("quick")
    card.call("refresh", False)
    card.click("quickWifiSwitch")
    card.call("close")
    card.send(type="settings", op="open", section="quick")
    card.state("quick", **QUICK)
    assert card.prop("asked") is False and card.item("quickWifiSwitch").property("on") is True


def test_a_drag_sends_a_few_values_and_ends_at_the_hands(card):
    card.open("quick")
    level = card.item("volumeLevel")
    start, end = card.point(level, fx=0.1), card.point(level, fx=0.7)
    QtTest.QTest.mousePress(card.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, start)
    card.pump(0.1)
    for i in range(1, 11):
        QtTest.QTest.mouseMove(card.win, start + (end - start) * i / 10)
        card.pump(0.03)
    QtTest.QTest.mouseRelease(card.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, end)
    card.pump(0.3)
    values = [m["value"] for m in card.sent if m.get("key") == "volume"]
    assert 2 <= len(values) <= 8, values
    assert abs(values[-1] - 70) <= 3 and level.property("value") == values[-1]


def test_mute_and_the_choices_of_speaker(card):
    card.open("sound")
    card.click("muteWord")
    assert card.take()[0] == {"type": "settings", "op": "set", "key": "mute", "value": True, "section": "sound"}
    card.click("outputDevice-61")
    assert card.take()[0]["value"] == 61
    card.click("inputDevice-62")
    assert card.take()[0]["key"] == "input"


def test_a_network_with_a_password_is_asked_for_it_and_the_field_is_emptied(card):
    card.open("wifi")
    card.click("network-<b>Cafe</b>")
    card.pump(0.1)
    field = card.item("passwordField")
    assert field.property("activeFocus")
    card.type("short")
    assert field.property("displayText") != "short"                 # shown as dots, not as typed
    card.key(QtCore.Qt.Key_Return)
    assert card.item("settingsNote").property("text") == "A Wi-Fi password has 8 to 63 characters."
    assert [m for m in card.sent if m["op"] == "connect"] == []
    card.type("-enough-now")
    card.key(QtCore.Qt.Key_Return)
    sent = [m for m in card.take() if m["op"] == "connect"]
    assert sent == [{"type": "settings", "op": "connect", "ssid": "<b>Cafe</b>", "section": "wifi",
                     "password": "short-enough-now"}]
    assert field.property("text") == ""


def ask_for_the_password(card):
    card.open("wifi")
    card.click("network-<b>Cafe</b>")
    card.pump(0.1)
    assert card.item("passwordField").property("activeFocus")


def test_a_password_box_waits_for_a_take_to_end(card):
    card.open("wifi")
    card.win.setProperty("talking", True)
    card.click("network-<b>Cafe</b>")
    card.pump(0.1)
    assert card.items("passwordField", visible_only=True) == [] and card.prop("askFor") == ""
    assert card.item("settingsNote").property("text") == "Finish talking, then press it again."
    card.state("wifi", did="connect", ok=False, need_password=True, ssid="<b>Cafe</b>", text="It did not work.")
    card.pump(0.1)                                        # an answer that wants a password waits
    assert card.items("passwordField", visible_only=True) == [] and card.prop("askFor") == "<b>Cafe</b>"
    assert card.prop("typing") is False and card.items("input")[0].property("activeFocus")
    card.win.setProperty("talking", False)
    card.pump(0.1)
    assert card.item("passwordField").property("activeFocus") and card.prop("typing") is True
    card.call("close")
    card.pump(0.1)
    assert card.prop("typing") is False


def test_a_late_answer_on_another_tab_asks_for_no_password(card):
    card.open("wifi")
    card.click("section-sound")
    card.state("sound", did="connect", ok=False, need_password=True, ssid="<b>Cafe</b>", text="It did not work.")
    assert card.prop("askFor") == ""                      # (no box is showing, so nothing may bar talking)


def assert_the_next_line_is_the_pills(card):
    """What is typed after the password box went, with its Enter, is no password."""
    card.pump(0.1)
    pill = card.items("input")[0]
    assert pill.property("activeFocus")
    card.take()
    card.type("my next line")
    card.key(QtCore.Qt.Key_Return)
    assert [m for m in card.sent if m["op"] == "connect"] == []
    assert pill.property("text") == "my next line"


def test_after_a_join_the_hidden_password_box_has_no_keyboard(card):
    ask_for_the_password(card)
    card.type("long-enough-now")
    card.key(QtCore.Qt.Key_Return)
    card.state("wifi", did="connect", ok=True, need_password=False, ssid="<b>Cafe</b>", text="", wifi=WIFI)
    card.pump(0.1)
    assert card.items("passwordField", visible_only=True) == []
    assert card.win.property("typed") == 1
    assert_the_next_line_is_the_pills(card)


def test_another_tab_takes_the_keyboard_from_the_password_box(card):
    ask_for_the_password(card)
    card.type("half-typed")
    field = card.item("passwordField")
    card.click("section-quick")
    assert card.win.property("typed") == 1 and field.property("text") == ""
    assert_the_next_line_is_the_pills(card)


def test_wifi_switched_off_on_the_card_takes_the_keyboard_from_the_password_box(card):
    ask_for_the_password(card)
    card.type("half-typed")
    off = {**WIFI, "on": False, "connected": "", "networks": []}
    card.click("wifiSwitch")
    assert card.items("passwordField") == [] and card.win.property("typed") == 1
    assert_the_next_line_is_the_pills(card)
    # And no box is left over to hold the old list when the Wi-Fi is on again.
    card.state("wifi", did="wifi", ok=True, text="", wifi=off)
    card.state("wifi", wifi={**WIFI, "networks": WIFI["networks"][:1]})
    card.pump(0.1)
    assert card.prop("askFor") == "" and card.items("network-<b>Cafe</b>") == []


@pytest.mark.parametrize("answer, note", [
    ({"on": False, "hard": True, "connected": "", "networks": []}, "Wi-Fi is off. Esc closes the box."),
    ({"available": False, "why": "NetworkManager does not answer."}, ""),
])
def test_a_password_box_is_not_taken_from_under_the_hands(card, answer, note):
    # Taken away by the machine, the rest of the password would be typed into the pill, and Enter sends that.
    ask_for_the_password(card)
    card.type("half-")
    card.state("wifi", wifi={**WIFI, **answer} if answer.get("available", True) else answer)
    card.pump(0.1)
    field = card.item("passwordField")
    assert field.property("activeFocus") and field.property("text") == "half-" and card.win.property("typed") == 0
    assert card.prop("note") == note
    card.key(QtCore.Qt.Key_Escape)                        # the person puts it away, and the next answer is taken
    card.pump(0.1)
    assert card.items("passwordField", visible_only=True) == [] and card.win.property("typed") == 1
    card.state("wifi", wifi={**WIFI, "on": False, "connected": "", "networks": []})
    card.pump(0.1)
    assert card.items("network-<b>Cafe</b>") == []


def test_a_closed_card_does_not_give_the_keyboard_back_to_its_password_box(card):
    ask_for_the_password(card)
    field = card.item("passwordField")
    card.call("close")
    card.pump(0.4)
    card.send(type="settings", op="open", section="wifi")
    card.state("wifi", wifi=WIFI)
    card.pump(0.4)
    assert not field.property("activeFocus")
    assert_the_next_line_is_the_pills(card)


def test_a_box_with_the_keyboard_on_its_button_gives_it_back_too(card):
    ask_for_the_password(card)
    card.item("connect").forceActiveFocus()
    card.state("wifi", did="connect", ok=True, need_password=False, ssid="<b>Cafe</b>", text="", wifi=WIFI)
    assert_the_next_line_is_the_pills(card)


def test_a_box_that_is_gone_at_once_does_not_take_the_keyboard_after(card):
    card.open("wifi")
    card.call("askPassword", "<b>Cafe</b>")     # the box takes the keyboard a turn of the loop later,
    card.call("go", "quick")                    # and another tab is pressed before that
    assert_the_next_line_is_the_pills(card)


def test_the_list_does_not_move_under_a_password_being_typed(card):
    card.open("wifi")
    card.click("network-<b>Cafe</b>")
    card.pump(0.1)
    card.type("half-typed")
    moved = {**WIFI, "networks": list(reversed(WIFI["networks"]))}
    card.state("wifi", wifi=moved)
    assert card.item("passwordField").property("text") == "half-typed"


def test_esc_in_the_password_box_puts_only_the_box_away(card):
    card.open("wifi")
    card.click("network-<b>Cafe</b>")
    card.pump(0.1)
    card.key(QtCore.Qt.Key_Escape)
    assert card.win.property("typed") == 1 and card.win.property("closed") == 0
    assert card.items("passwordField", visible_only=True) == []
    assert card.prop("open") is True
    assert_the_next_line_is_the_pills(card)


@pytest.mark.parametrize("where", ["volumeLevel", "quickWifiSwitch", "power-lock"])
def test_esc_closes_the_card_when_the_keyboard_is_inside_it(card, where):
    card.open("quick")
    card.item(where).forceActiveFocus()
    card.key(QtCore.Qt.Key_Escape)
    assert card.win.property("closed") == 1


def test_a_kept_or_open_network_joins_at_once_and_an_enterprise_one_says_why_not(card):
    card.open("wifi")
    card.click("network-Acme Guest")
    assert card.take() == [{"type": "settings", "op": "connect", "ssid": "Acme Guest", "section": "wifi"}]
    card.state("wifi", did="connect", ok=False, need_password=False, ssid="Acme Guest", text="Could not connect.")
    card.click("network-Campus")
    assert card.take() == [] and "use the Wi-Fi settings" in card.item("settingsNote").property("text")


def test_an_answer_that_wants_a_password_opens_the_box(card):
    card.open("wifi")
    card.state("wifi", did="connect", ok=False, need_password=True, ssid="Acme Guest", text="That password did not work.")
    card.pump(0.1)
    assert card.item("passwordField").property("visible")


def test_a_press_joins_the_network_it_was_made_on_or_none(card):
    card.open("wifi")
    at = card.point(card.item("network-Acme Guest"))
    lobby = {"ssid": "Acme Lobby", "signal": 90, "secure": False, "enterprise": False, "active": False, "known": False}
    office, guest, cafe, _ = WIFI["networks"]
    QtTest.QTest.mousePress(card.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
    card.pump()
    card.state("wifi", wifi={**WIFI, "networks": [office, lobby, guest, cafe]})     # a new list, under the finger
    assert card.point(card.item("network-Acme Lobby")) == at
    QtTest.QTest.mouseRelease(card.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
    card.pump()
    assert card.take() == []
    card.click("network-Acme Lobby")        # a press on what is there now joins it
    assert card.take() == [{"type": "settings", "op": "connect", "ssid": "Acme Lobby", "section": "wifi"}]


def test_another_networks_answer_leaves_the_box_being_typed_in(card):
    ask_for_the_password(card)
    card.type("half-typed")
    moved = {**WIFI, "networks": list(reversed(WIFI["networks"]))}
    for ok, need in ((True, False), (False, True), (False, False)):
        card.state("wifi", did="connect", ssid="Acme Guest", ok=ok, need_password=need, text="Said.", wifi=moved)
        card.pump(0.1)
        assert card.prop("askFor") == "<b>Cafe</b>"
        field = card.item("passwordField")
        assert field.property("text") == "half-typed" and field.property("activeFocus")
    card.state("wifi", did="connect", ssid="<b>Cafe</b>", ok=True, need_password=False, text="", wifi=WIFI)
    assert card.prop("askFor") == ""        # its own answer does put it away


def test_another_networks_answer_leaves_the_one_being_joined(card):
    card.open("wifi")
    card.click("network-Acme Guest")
    card.state("wifi", did="connect", ssid="Acme Office", ok=True, need_password=False, text="", wifi=WIFI)
    assert card.prop("joining") == "Acme Guest" and "Connecting…" in card.said()
    card.state("wifi", did="connect", ssid="Acme Guest", ok=False, need_password=False, text="No.", wifi=WIFI)
    assert card.prop("joining") == "" and "Connecting…" not in card.said()


def test_the_network_in_use_can_be_disconnected_or_forgotten(card):
    card.open("wifi")
    card.click("network-Acme Office")
    card.click("forget")
    assert card.take()[0] == {"type": "settings", "op": "forget", "ssid": "Acme Office", "section": "wifi"}


def test_the_lid_and_the_idle_time_are_chosen(card):
    card.open("power")
    card.click("lid-plugged-sleep")
    assert card.take()[0]["key"] == "lid-plugged"
    card.click("lid-battery-awake")
    assert card.take()[0] == {"type": "settings", "op": "set", "key": "lid-battery", "value": "awake", "section": "power"}
    card.click("idle-0")
    assert card.take()[0] == {"type": "settings", "op": "set", "key": "idle-sleep", "value": 0, "section": "power"}


def test_a_scale_is_chosen_for_its_own_screen(card):
    card.open("display")
    card.click("scale-DP-1-2")
    assert card.take()[0] == {"type": "settings", "op": "set", "key": "scale", "value": 2, "section": "display",
                              "screen": "DP-1"}


def test_restart_takes_two_presses_and_lock_goes_at_once(card):
    card.open("quick")
    card.click("power-restart")
    assert card.take() == [] and card.item("power-restart").property("label") == "Restart now?"
    card.click("power-restart")
    assert card.take() == [{"type": "local", "action": "restart"}]
    assert card.win.property("done") == 1 and card.prop("open") is False
    card.open("quick")
    card.click("power-lock")
    assert card.take() == [{"type": "local", "action": "lock"}]


def test_devices_updates_and_the_terminal_end_the_card(card):
    card.open("quick")
    card.click("quickBluetoothMore")
    assert card.take() == [{"type": "local", "action": "bluetooth"}]
    card.open("quick")
    card.click("quickUpdatesShow")
    assert card.win.property("updates") == 1
    card.open("wifi")
    card.click("wifiTerminal")
    assert card.take() == [{"type": "settings", "op": "terminal", "section": "wifi"}]


def test_the_wifi_settings_close_the_card_only_once_they_are_open(card):
    card.open("wifi")
    card.click("wifiTerminal")
    assert card.prop("open") is True and card.win.property("done") == 0
    card.state("wifi", did="terminal", ok=False, text="No terminal could be opened.", wifi=WIFI)
    assert card.item("settingsNote").property("text") == "No terminal could be opened."
    assert card.prop("open") is True and card.win.property("done") == 0
    card.click("wifiTerminal")
    assert card.prop("note") == ""
    card.state("wifi", did="terminal", ok=True, text="", wifi=WIFI)
    assert card.prop("open") is False and card.win.property("done") == 1
    card.state("wifi", did="terminal", ok=True, text="", wifi=WIFI)      # (a card that is gone takes no keyboard)
    assert card.win.property("done") == 1


def test_the_parts_that_are_not_there_say_so(card):
    card.open("quick", wifi={"available": False, "why": "This computer has no Wi-Fi."},
              bluetooth={"available": False, "why": "This computer has no Bluetooth."},
              volume={"available": False, "why": "No sound output found."},
              brightness={"available": False, "why": "This screen has no brightness control here."},
              battery={"present": False, "plugged": True, "text": "No battery: this computer runs on mains power."},
              profile={"available": False, "why": "no"}, updates="")
    words = card.said()
    assert "This computer has no Wi-Fi." in words and "No sound output found." in words
    assert "No updates are waiting." in words and not any("Bluetooth" == w for w in words)
    assert not card.warnings, card.warnings


def test_nothing_is_said_that_agentd_has_not(card):
    card.send(type="settings", op="open", section="quick")
    card.pump(0.4)
    assert card.item("quickUpdates").property("text") == "…"
    card.state("quick", updates="")
    assert card.item("quickUpdates").property("text") == "No updates are waiting."
    card.send(type="settings", op="open", section="display")
    card.pump(0.4)
    assert "No screen settings here." not in card.said()
    card.state("display", screens=[])
    assert "No screen settings here." in card.said()
    assert not card.warnings, card.warnings


def test_a_dropped_agentd_is_not_waited_for(card):
    card.open("quick")
    card.click(card.item("volumeLevel"), fx=0.99)
    card.call("connect", "Acme Guest")
    card.call("refresh", True)
    card.call("set", "mute")            # (made with a get out)
    assert card.prop("inflight") and card.prop("joining") and card.prop("stale")
    card.call("lost")
    assert card.prop("inflight") == {} and card.prop("joining") == ""
    assert card.prop("asked") is False and card.prop("scanning") is False and card.prop("stale") is False
    card.state("quick", volume={"available": True, "value": 30, "muted": False})     # the new agentd's
    assert card.item("volumeLevel").property("value") == 30


def braced(code, marker):
    """The `{ ... }` that opens at or after `marker` in shell.qml, which needs Quickshell and cannot be loaded here:
    its handlers are run on their own, against stand-ins."""
    start = code.index("{", code.index(marker))
    depth = 0
    for i in range(start, len(code)):
        depth += {"{": 1, "}": -1}.get(code[i], 0)
        if depth == 0:
            return code[start:i + 1]
    raise AssertionError(marker)


def shell_qml():
    return (SHELL / "shell.qml").read_text(encoding="utf-8")


def run_js(app, stubs, body):
    """What `body` does: the names of the stand-ins' functions, in the order they were called."""
    engine = QtQml.QJSEngine()
    out = engine.evaluate("var log = []; function said(what) { return function () { log.push(what) } }\n"
                          + stubs + "\n;(function () " + body + ")(); log.join(',')")
    assert not out.isError(), out.toString()
    return out.toString().split(",") if out.toString() else []


@pytest.mark.parametrize("card_up, asked", [
    ("null", True),
    ("{ type: 'list', id: 'updates' }", False),     # it is up already: toggleUpdates would put it away
    ("{ type: 'list', id: 'holding' }", True),
])
def test_show_never_puts_the_updates_card_away(app, card_up, asked):
    stubs = f"""var settingsState = {{ close: said("close") }}, root = {{ release: said("release") }}
        var pillState = {{ card: {card_up}, toggleUpdates: said("toggle") }}"""
    did = run_js(app, stubs, braced(shell_qml(), "onShowUpdates:"))
    assert did == ["close", "release"] + (["toggle"] if asked else [])


@pytest.mark.parametrize("idle, up, away", [("true", "true", True), ("true", "false", False),
                                            ("false", "true", False)])
def test_nobody_there_puts_the_card_away(app, idle, up, away):
    stubs = f"""var isIdle = {idle}, settingsState = {{ open: {up}, close: said("close") }}
        var root = {{ release: said("release") }}, pillState = {{ presence: said("presence") }}"""
    did = run_js(app, stubs, braced(shell_qml(), "onIsIdleChanged:"))
    assert did == ["presence"] + (["close", "release"] if away else [])


@pytest.mark.parametrize("up", ["true", "false"])
def test_a_socket_that_drops_or_comes_back_forgets_what_was_out(app, up):
    stubs = f"""var connected = {up}, root = {{}}, deskState = {{ lost: said("desk") }}
        var pillState = {{ lost: said("pill") }}, devState = {{ lost: said("dev") }}
        var conversation = {{ lost: said("conversation") }}, settingsState = {{ lost: said("settings") }}
        var talkState = {{ lost: said("talk") }}"""
    assert "settings" in run_js(app, stubs, braced(shell_qml(), "onConnectionStateChanged:"))


@pytest.mark.parametrize("screen, did", [("eDP-1", ["ai", "commands", "loop", "widgets", "keyboard", "field"]),
                                         ("", ["ai", "commands", "loop", "widgets", "keyboard", "close"])])
def test_a_raised_card_leaves_the_keyboard_in_the_pills_field(app, screen, did):
    stubs = f"""var pillState = {{ closeAi: said("ai"), closeCommands: said("commands"), focusPill: said("field") }}
        var loopState = {{ closeCard: said("loop") }}, deskState = {{ closeWidgets: said("widgets") }}
        var settingsState = {{ close: said("close") }}
        var root = {{ summonedOn: "", takeKeyboard: function () {{ log.push("keyboard"); this.summonedOn = "{screen}" }} }}"""
    assert run_js(app, stubs, braced(shell_qml(), "function raiseSettings()")) == did


def test_a_press_on_the_clock_is_not_a_press_on_the_pill_as_well(app, tmp_path):
    # The two handlers as shell.qml has them: were both to fire, the pill would take the keyboard again as the
    # clock's press put the card away.
    code = shell_qml()
    pill = "TapHandler " + braced(code.split("id: pillBox", 1)[1], "TapHandler")
    head = code.split("id: clock", 1)[0]
    clock = "Text " + braced(code[head.rindex("Text {"):], "Text")
    qml = tmp_path / "clock.qml"
    qml.write_text("""
import QtQuick
import Bombadil as Kit
Window {
    id: root
    width: 200; height: 52; visible: true
    property var log: []
    function clockPressed() { log = log.concat(["clock"]) }
    Item { id: win; property bool capsule: false; function focusPill() { root.log = root.log.concat(["pill"]) } }
    Rectangle { anchors.fill: parent; PILL
        CLOCK
    }
}""".replace("PILL", pill).replace("CLOCK", clock))
    engine = QtQml.QQmlApplicationEngine()
    engine.addImportPath(str(ROOT / "share" / "qml"))
    engine.load(QtCore.QUrl.fromLocalFile(str(qml)))
    assert engine.rootObjects()
    win = engine.rootObjects()[0]

    def press(x, y):
        win.setProperty("log", [])
        QtTest.QTest.mouseClick(win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, QtCore.QPoint(x, y))
        app.processEvents()
        return plain(win.property("log"))

    try:
        app.processEvents()
        assert press(150, 30) == ["pill"]
        assert press(8, 6) == ["clock"]
    finally:
        win.close()
        engine.deleteLater()


def test_shell_qml_keeps_the_card_up_only_while_the_pill_holds_the_keyboard():
    code = (SHELL / "shell.qml").read_text(encoding="utf-8")
    assert 'onSummonedOnChanged: if (summonedOn === "") { deskState.closeWidgets(); settingsState.close() }' in code
    esc = code.split("Keys.onEscapePressed:", 1)[1].split("\n                                }", 1)[0]
    assert "settingsCard.shown" in esc
    # One card over the pill at a time: the AI card and the Widgets card put it away, and it puts them away.
    assert "loopState.closeCard(); settingsState.close() }" in code.split("onAiOpenChanged:", 1)[1].split("\n", 1)[0]
    raised = code.split("function raiseSettings()", 1)[1].split("function clockPressed", 1)[0]
    assert all(x in raised for x in ("pillState.closeAi()", "loopState.closeCard()", "deskState.closeWidgets()"))
    # The idle timer does not take the keyboard from under it, and its x gives the keyboard back.
    idle = code.split("id: idle", 1)[1].split("onOver", 1)[0]
    assert "!settingsCard.shown" in idle
    assert "onClosed: { settingsState.close(); root.release() }" in code
