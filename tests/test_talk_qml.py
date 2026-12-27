"""Talking instead of typing in the bar, offscreen: TalkState's presses and takes, the mic in the pill and the
line above it. shell.qml hands what was heard to the pill's field (the headless desktop test drives that).
Set BOMBADIL_SCREENS=<dir> to save a picture of each state.
"""

import os
import re
from pathlib import Path

import pytest
import test_pill_qml
from qml_theme import THEME
from test_pill_qml import Bar
from test_settings_card_qml import braced, run_js

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
QtCore = pytest.importorskip("PySide6.QtCore", exc_type=ImportError)
QtGui = pytest.importorskip("PySide6.QtGui", exc_type=ImportError)
QtTest = pytest.importorskip("PySide6.QtTest", exc_type=ImportError)

ROOT = Path(__file__).resolve().parents[1]
SHELL = ROOT / "shell"

HARNESS = test_pill_qml.HARNESS.replace(
    "    // A delegate, like the bar's PanelWindow", """    property var heard: []
    property double now: 1000
    property int starts: 0
    TalkState {
        id: talkState
        objectName: "talk"
        clock: () => w.now
        onOutgoing: msg => w.sent = w.sent.concat([msg])
        onStarting: w.starts += 1
        onHeard: (words, send, line, screen, on) => w.heard = w.heard.concat([{ words: words, send: send, line: line,
                                                                               screen: screen, on: on }])
        onSaid: line => pillState.say(line)
    }
    function feedTalk(line) { talkState.handle(JSON.parse(line)) }
    function sendAimed(text, about) { pillState.sendAbout(text, null, about === 0 ? null : about) }   // 0: null
    LevelState { id: levelState; objectName: "level" }
    function volume(value) { levelState.show("volume", value, false, "") }
    // A delegate, like the bar's PanelWindow""").replace(
    'StatusLine { objectName: "statusLine"; pill: pillState; Layout.fillWidth: true }',
    'StatusLine { objectName: "statusLine"; pill: pillState; Layout.fillWidth: true; level: levelState\n'
    '                             talkLine: talkState.line; talkQuiet: talkState.state === "getting" }').replace(
    'Rectangle { objectName: "pillBox"; Layout.fillWidth: true; implicitHeight: 52; radius: 26; color: "#f01a1d21" }',
    'Rectangle { objectName: "pillBox"; Layout.fillWidth: true; implicitHeight: 52; radius: 26; color: "#f01a1d21"\n'
    '                MicButton { objectName: "mic"; talk: talkState; anchors.right: parent.right; '
    'anchors.rightMargin: 60; anchors.verticalCenter: parent.verticalCenter; visible: talkState.ready } }')


@pytest.fixture(scope="module")
def app():
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


class TalkBar(Bar):
    @property
    def talk(self):
        return self.win.findChild(QtCore.QObject, "talk")

    def tell(self, **ev):
        ev.setdefault("type", "talk")
        QtCore.QMetaObject.invokeMethod(self.win, "feedTalk", QtCore.Qt.DirectConnection,
                                        QtCore.Q_ARG("QVariant", __import__("json").dumps(ev)))
        self.pump()

    def act(self, name):
        got = QtCore.QMetaObject.invokeMethod(self.talk, name, QtCore.Qt.DirectConnection,
                                              QtCore.Q_RETURN_ARG("QVariant"))
        self.pump()
        return got

    def place(self, typed, words, send=True, line="", hidden=False, held=True):
        got = QtCore.QMetaObject.invokeMethod(self.talk, "place", QtCore.Qt.DirectConnection,
                                              QtCore.Q_RETURN_ARG("QVariant"),
                                              *(QtCore.Q_ARG("QVariant", a)
                                                for a in (typed, words, send, line, hidden, held)))
        got = got.toVariant() if hasattr(got, "toVariant") else got
        return got["text"], got["send"], got["say"]

    def later(self, ms):
        self.win.setProperty("now", self.win.property("now") + ms)

    def state(self):
        return self.talk.property("state")

    @property
    def heard(self):
        got = self.win.property("heard")
        return [dict(h) for h in (got.toVariant() if hasattr(got, "toVariant") else got)]

    def ops(self):
        return [m["op"] for m in self.sent if m.get("type") == "talk"]


@pytest.fixture
def bar(app, tmp_path, monkeypatch):
    monkeypatch.setattr(test_pill_qml, "HARNESS", HARNESS)
    b = TalkBar(app, tmp_path)
    b.send(type="status", busy=False, provider="claude", queue=[])
    yield b
    b.win.close()
    b.engine.deleteLater()
    b.pump()


def ready(bar):
    bar.tell(state="ready")


def test_the_mic_shows_once_the_daemon_can_hear(bar):
    assert not bar.shown("mic")
    bar.act("press")
    assert bar.ops() == [] and bar.state() == "off"      # an older daemon would not answer
    ready(bar)
    assert bar.shown("mic")
    assert bar.warnings == []


def test_a_press_held_and_let_go_is_one_take_that_is_sent(bar):
    ready(bar)
    bar.act("press")
    assert bar.ops() == ["start"] and bar.sent[-1]["n"] == 1 and bar.win.property("starts") == 1
    assert bar.state() == "listening"                        # before agentd has said anything
    assert bar.text("talkLine") == "Listening. Let go to send, Esc throws it away." and bar.shown("talkLine")
    bar.tell(state="listening", n=1, text="install ffm", level=0.6, latched=False)
    assert bar.talk.property("words") == "install ffm"
    bar.snap("talk-1-held")
    bar.later(900)
    bar.act("release")
    assert bar.ops() == ["start", "finish"] and bar.state() == "writing"
    assert bar.text("talkLine") == "Writing it down"
    bar.tell(state="listening", n=1, text="stale", level=0.1)     # a level on its way when the key came up
    assert bar.state() == "writing"
    bar.tell(state="heard", n=1, text="install ffmpeg", send=True, line="")
    assert bar.state() == "off" and bar.heard == [{"words": "install ffmpeg", "send": True, "line": "",
                                                   "screen": "", "on": None}]
    assert not bar.shown("talkLine")
    assert bar.warnings == []


def test_a_tap_goes_on_listening_until_the_next_press(bar):
    ready(bar)
    bar.act("press")
    bar.later(150)
    bar.act("release")
    assert bar.ops() == ["start", "latch"] and bar.state() == "listening" and bar.talk.property("latched")
    assert bar.text("talkLine") == "Listening. Press again to send, Esc throws it away."
    bar.later(3000)
    bar.act("press")
    assert bar.ops() == ["start", "latch", "finish"]
    bar.act("release")                                       # letting go of that press does nothing more
    assert bar.ops() == ["start", "latch", "finish"]


def test_a_key_that_repeats_while_held_does_not_end_the_take(bar):
    ready(bar)
    bar.act("press")
    bar.act("press")
    assert bar.ops() == ["start"] and bar.state() == "listening"


def test_esc_throws_it_away_even_when_the_words_are_already_on_their_way(bar):
    ready(bar)
    bar.act("press")
    bar.tell(state="listening", n=1, text="restart the", level=0.5)
    assert bar.act("cancel") is True
    assert bar.state() == "off" and bar.ops()[-1] == "cancel" and not bar.shown("talkLine")
    bar.tell(state="heard", n=1, text="restart the computer", send=True)
    assert bar.heard == []
    assert bar.act("cancel") is False                        # nothing to throw away


def test_the_words_of_a_take_go_even_when_the_next_has_begun(bar):
    ready(bar)
    bar.act("press")
    bar.later(900)
    bar.act("release")
    bar.act("press")
    assert bar.sent[-1] == {"type": "talk", "op": "start", "n": 2, "bare": False}
    bar.tell(state="heard", n=1, text="the first", send=True)
    assert bar.heard[-1]["words"] == "the first" and bar.state() == "listening"
    bar.tell(state="writing", n=1, text="stale")
    assert bar.state() == "listening" and bar.talk.property("words") == ""
    # An earlier take that came to nothing leaves this one on, and says why when this one ends.
    bar.tell(state="off", n=1, line="The words could not be written down.")
    assert bar.state() == "listening" and bar.shown("talkLine")
    bar.tell(state="heard", n=2, text="the second", send=True)
    assert bar.text("line") == "The words could not be written down."


def test_a_line_with_little_room_takes_the_newest_whole_words(bar):
    ready(bar)
    bar.act("press")
    bar.tell(state="listening", n=1, text="one two three", level=0.1)
    assert bar.talk.property("recent") == "one two three"
    bar.tell(state="listening", n=1, text="please " * 12 + "restart the web server", level=0.1)
    recent = bar.talk.property("recent")
    assert recent.startswith("…please ") and recent.endswith("restart the web server") and len(recent) <= 61


def test_the_words_go_back_to_the_pill_they_were_said_to(bar):
    ready(bar)
    bar.talk.setProperty("screen", "one")
    bar.act("press")
    bar.later(900)
    bar.act("release")
    bar.talk.setProperty("screen", "two")
    bar.act("press")
    bar.tell(state="heard", n=1, text="the first", send=True)
    bar.tell(state="heard", n=2, text="the second", send=True)
    assert [h["screen"] for h in bar.heard] == ["one", "two"]


def test_an_old_failure_is_not_said_over_words_that_wait(bar):
    ready(bar)
    bar.act("press")
    bar.later(900)
    bar.act("release")
    bar.act("press")
    bar.tell(state="off", n=1, line="I didn't hear anything.")
    # The bar finds typed words in the field and holds these back: that is what has to be said.
    assert bar.place("typed", "more words")[1] is False
    bar.tell(state="heard", n=2, text="more words", send=True)
    assert bar.text("line") != "I didn't hear anything."


def test_words_for_a_take_this_bar_never_began_are_nobodys(bar):
    ready(bar)
    bar.tell(state="heard", n=7, text="restart", send=True)
    assert bar.heard == [] and bar.state() == "off"


def test_what_came_to_nothing_is_said_on_the_line(bar):
    ready(bar)
    bar.act("press")
    bar.tell(state="off", n=1, line="I didn't hear anything.")
    assert bar.state() == "off" and bar.text("line") == "I didn't hear anything." and bar.shown("statusLine")
    bar.snap("talk-4-nothing")


def test_getting_the_model_says_how_far_it_is(bar):
    ready(bar)
    bar.act("press")
    bar.tell(state="getting", n=1, line="Getting the speech model, 83 MB, only this once: 40%")
    bar.act("release")                                       # let go: nothing to finish yet
    assert bar.ops() == ["start"]
    assert bar.text("talkLine").endswith("40%. Esc stops it.")
    assert bar.talk.property("busy") and not bar.talk.property("taking")     # the pill works as usual meanwhile
    bar.act("press")                                         # and a press while it comes says how far it is
    assert bar.ops() == ["start"] and bar.text("line").endswith("40%.")
    bar.snap("talk-3-getting")
    bar.tell(state="off", n=1, line="Ready. Hold Super+Space or press the mic, and talk.")
    assert bar.text("line").startswith("Ready.")


def test_getting_the_model_covers_nothing_the_line_has_to_say(bar):
    ready(bar)
    bar.send(kind="turn_start", turn=1, prompt="update")
    bar.act("press")
    bar.tell(state="getting", n=1, line="Getting the speech model, 83 MB, only this once: 1%")
    assert not bar.shown("talkLine")
    bar.act("cancel")
    assert bar.ops() == ["start", "cancel"] and bar.state() == "off"


def test_a_volume_level_gone_by_does_not_hide_the_take(bar):
    ready(bar)
    QtCore.QMetaObject.invokeMethod(bar.win, "volume", QtCore.Qt.DirectConnection, QtCore.Q_ARG("QVariant", 45))
    bar.pump()
    bar.win.findChild(QtCore.QObject, "level").setProperty("on", False)
    bar.pump()
    bar.act("press")
    assert bar.shown("talkLine")


def test_with_no_field_the_download_line_names_no_key(bar):
    ready(bar)
    bar.talk.setProperty("bare", True)
    bar.act("press")
    bar.tell(state="getting", n=1, line="Getting the speech model, 83 MB, only this once")
    assert bar.text("talkLine") == "Getting the speech model, 83 MB, only this once."


def test_with_no_field_the_line_names_the_key_that_throws_the_words_away(bar):
    ready(bar)
    bar.talk.setProperty("bare", True)
    bar.act("press")
    assert bar.sent[-1]["bare"] is True
    assert bar.text("talkLine") == "Listening. Let go to send, Super+Esc throws it away."


def test_said_words_are_sent_only_into_an_empty_field(bar):
    ready(bar)
    assert bar.place("", "open the browser") == ("open the browser", True, "")
    assert bar.place("", "Restart.", send=False, line="Press Enter to restart.") \
        == ("Restart.", False, "Press Enter to restart.")
    # Onto a draft, or onto words that were waiting: the whole line waits, so nothing rides along unseen.
    assert bar.place("Restart.", "open the browser") \
        == ("Restart. open the browser", False, "Press Enter to send.")
    assert bar.place("close ", "the window", send=True) == ("close the window", False, "Press Enter to send.")
    # The keyboard gone elsewhere is left there.
    assert bar.place("", "restart", send=False, line="Press Enter to restart.", held=False)[2] \
        == "Click the pill, then press Enter to restart."
    # Under a full-screen window there is no field: what would wait is not kept.
    assert bar.place("draft", "restart", send=False, hidden=True) \
        == ("draft", False, "Not sent. Leave full screen, then say it again.")
    assert bar.place("", "open the browser", hidden=True)[1] is True


def test_a_daemon_that_goes_takes_the_take_with_it(bar):
    ready(bar)
    bar.act("press")
    bar.act("lost")
    assert bar.state() == "off" and not bar.talk.property("ready") and not bar.shown("mic")


def test_the_take_is_drawn_over_the_line_and_the_line_comes_back(bar):
    ready(bar)
    bar.send(kind="turn_start", turn=1, prompt="update")
    bar.send(kind="status", turn=1, text="Installing ffmpeg", risk="system", command="pacman -S ffmpeg",
             source="step")
    bar.act("press")
    bar.pump(0.4)
    assert bar.shown("talkLine") and bar.item("line").parentItem().parentItem().opacity() == 0
    assert not bar.item("whyCard").isVisible()
    bar.snap("talk-2-over-a-turn")
    bar.act("cancel")
    bar.pump(0.4)
    assert not bar.shown("talkLine") and bar.text("line") == "Installing ffmpeg"
    assert bar.warnings == []


def test_the_mic_is_white_while_it_listens_and_grows_with_the_voice(bar):
    ready(bar)
    mic = bar.item("mic")
    assert mic.width() == 28
    bar.act("press")
    disc = next(c for c in mic.childItems() if c.property("radius") is not None and c.objectName() == "")
    assert disc.property("color").name() == THEME["fg"]
    ring = bar.items("micRing")[0]
    bar.tell(state="listening", n=1, text="", level=0.0, latched=False)
    bar.pump(0.3)
    small = ring.width()
    bar.tell(state="listening", n=1, text="", level=1.0, latched=False)
    bar.pump(0.3)
    assert ring.width() > small
    bar.snap("talk-5-loud")


def test_a_click_on_the_mic_is_a_tap(bar):
    ready(bar)
    bar.click("micArea")
    assert bar.ops() == ["start", "latch"]
    bar.click("micArea")
    assert bar.ops() == ["start", "latch", "finish"]
    assert bar.warnings == []


def test_a_take_is_about_the_task_that_was_on_the_line_when_it_began(bar):
    ready(bar)
    bar.talk.setProperty("aimAt", 1)            # (the shell asks PillState.aim as the take starts)
    bar.act("press")
    bar.talk.setProperty("aimAt", None)         # the line moved on under the take
    bar.later(900)
    bar.act("release")
    bar.tell(state="heard", n=1, text="only the ones from June", send=True, line="")
    assert bar.heard[0]["on"] == 1


def test_words_are_sent_about_the_task_they_were_aimed_at(bar):
    def send(text, aimed):
        QtCore.QMetaObject.invokeMethod(bar.win, "sendAimed", QtCore.Qt.DirectConnection,
                                        QtCore.Q_ARG("QVariant", text), QtCore.Q_ARG("QVariant", aimed))
        bar.pump()
        return [m for m in bar.sent if m.get("type") == "prompt"][-1]

    bar.send(kind="turn_start", turn=1, prompt="write a letter")
    bar.send(kind="turn_start", turn=2, prompt="download the photos")
    assert send("sign it from Alex", 1)["on"] == 1
    assert "on" not in send("and another thing", 0)


def test_a_step_that_cannot_be_undone_is_never_covered_by_a_take(bar):
    ready(bar)
    bar.send(kind="turn_start", turn=1, prompt="wipe it")
    bar.send(kind="status", turn=1, text="Erasing the disk", risk="irreversible", command="wipefs -a /dev/sdz",
             source="step")
    bar.act("press")
    bar.pump(0.4)
    assert not bar.shown("talkLine") and bar.item("line").parentItem().parentItem().opacity() == 1
    assert bar.shown("talkBeside") and bar.text("talkBeside").startswith("Listening.")
    assert bar.text("line") == "Erasing the disk"
    bar.snap("talk-6-under-a-warning")
    bar.act("cancel")
    bar.pump(0.4)
    assert not bar.shown("talkBeside") and bar.warnings == []


def test_the_lines_time_does_not_run_while_a_take_covers_it(bar):
    ready(bar)
    bar.send(kind="turn_start", turn=1, prompt="how much space is free")
    bar.send(kind="result", turn=1, ok=True, text="212 GB are free.")
    bar.send(kind="turn_end", turn=1, seconds=2, changed=False)
    bar.act("press")
    bar.pill.setProperty("lineAt", 0)
    bar.pump(0.8)
    assert bar.pill.property("lineAt") > 0 and bar.text("line") == "212 GB are free."
    bar.act("cancel")


def test_an_only_task_is_named_for_words_that_are_sent_later(bar):
    bar.send(kind="turn_start", turn=1, prompt="write a letter")
    assert bar.call("aim", True) == 1
    assert bar.call("aim", False) is None          # typed and sent at once: nothing to tell apart
    bar.send(kind="turn_end", turn=1, seconds=2, changed=False)
    assert bar.call("aim", True) is None           # over, and its words are its line: nothing is singled out


def test_passing_words_never_cover_a_step_that_cannot_be_undone(bar):
    ready(bar)
    bar.send(kind="turn_start", turn=1, prompt="wipe it")
    bar.send(kind="status", turn=1, text="Erasing the disk", risk="irreversible", command="wipefs -a /dev/sdz",
             source="step")
    bar.send(kind="local", action="why", phase="done", ok=True, text="The disk has to be empty first.")
    assert bar.text("line") == "Erasing the disk" and bar.shown("command")
    assert bar.shown("passing") and bar.text("passing") == "The disk has to be empty first."
    bar.act("press")                                                   # ... and both are read during a take
    assert bar.shown("passing") and bar.shown("talkBeside")
    bar.tell(state="off", n=1, line="I didn't hear anything.")
    assert bar.text("line") == "Erasing the disk" and bar.shown("command")
    assert bar.text("passing") == "I didn't hear anything." and not bar.shown("talkBeside") and bar.warnings == []


def test_a_notes_undo_stays_under_its_own_words_while_a_step_cannot_be_undone(bar):
    ready(bar)
    bar.send(kind="turn_start", turn=1, prompt="wipe it")
    bar.send(kind="status", turn=1, text="Erasing the disk", risk="irreversible", command="wipefs -a /dev/sdz",
             source="step")
    bar.send(kind="local", action="note", phase="done", ok=True, text="Noted in Inbox.",
             undo_msg={"type": "note", "op": "undo"})
    bar.act("press")
    bar.pump(0.4)
    line = bar.item("statusLine")
    top = lambda name: bar.item(name).mapToItem(line, QtCore.QPointF(0, 0)).y()
    assert bar.shown("undoButton") and bar.text("passing") == "Noted in Inbox."
    assert top("command") < top("passing") < top("undoButton") < top("talkBeside")
    assert line.property("tallest") >= line.property("implicitHeight")
    bar.snap("talk-7-a-note-under-a-warning")


def test_what_an_undo_would_take_is_read_whole_under_a_step_that_cannot_be_undone(bar):
    said = ("Going back to before “install ffmpeg” also takes back what a remote session was asked (“tidy the photos "
            "of last summer and sort them into one folder for every month”, then “write down which ones were left out "
            "and why”), the packages installed since (ffmpeg, git, python-requests, qalculate-qt and two more) and the "
            "settings changed since (NetworkManager, fstab and systemd). Say undo again to do it. That also stops what "
            "runs now.")
    bar.send(kind="turn_start", turn=1, prompt="wipe it")
    bar.send(kind="status", turn=1, text="Erasing the disk", risk="irreversible", command="wipefs -a /dev/sdz",
             source="step")
    bar.send(kind="local", action="undo", phase="done", ok=False, text=said,
             undo_msg={"type": "local", "action": "undo"})
    bar.pump(0.4)
    assert bar.shown("undoButton") and bar.text("passing") == said and bar.text("line") == "Erasing the disk"
    assert not bar.item("passing").property("truncated")      # (the button must not ask for what cannot be read)


def test_what_a_take_says_keeps_a_finished_tasks_words_and_what_the_next_ask_is_about(bar):
    bar.send(kind="turn_start", turn=1, prompt="how much space is free")
    bar.send(kind="turn_start", turn=2, prompt="download the photos")
    bar.send(kind="result", turn=1, ok=True, text="212 GB are free.")
    bar.send(kind="turn_end", turn=1, seconds=2, changed=False)
    bar.call("say", "I didn't hear anything.")
    bar.call("say", "Press Enter to send.")                            # (the newer sentence only, not both)
    assert bar.text("line") == "Press Enter to send.\n212 GB are free."
    assert bar.call("aim", False) == 1
    bar.send(kind="turn_end", turn=2, seconds=4, changed=False)        # the last one over: its line comes, but
    assert bar.text("line") == "Press Enter to send."                  # the sentence has its own time

def test_a_kept_chip_does_not_leave_while_a_take_covers_it(bar):
    ready(bar)
    bar.send(kind="turn_start", turn=1, prompt="clear them every night")
    bar.send(kind="turn_end", turn=1, seconds=2, changed=False,
             kept=[{"name": "n", "title": "Clear old installers", "when": "Every night at 22:00"}])
    bar.pill.setProperty("hovers", 0)
    assert bar.item("keptChip").property("held") is False
    bar.act("press")
    assert bar.item("keptChip").property("held") is True
    bar.act("cancel")
    assert bar.item("keptChip").property("held") is False


def test_a_take_does_not_start_while_a_password_box_is_open(bar):
    ready(bar)
    bar.talk.setProperty("barred", "Not listening while a password box is open.")
    bar.win.setProperty("sent", [])
    bar.act("press")
    bar.act("release")
    assert bar.talk.property("state") == "off" and bar.win.property("starts") == 0
    assert [m for m in bar.sent if m.get("type") == "talk"] == []
    assert bar.text("line") == "Not listening while a password box is open."
    bar.talk.setProperty("barred", "")
    bar.act("press")
    assert bar.talk.property("state") == "listening" and bar.win.property("starts") == 1


@pytest.mark.parametrize("typing, placed", [("true", False), ("false", True)])
def test_heard_words_leave_a_password_box_that_has_the_keys_alone(app, typing, placed):
    qml = (SHELL / "shell.qml").read_text()
    body = braced(qml, "function onHeard(words, send, line, screen, on)")
    stubs = f"""var settingsState = {{ typing: {typing} }}, screen = "A", words = "hello", send = true, line = "", on = null
        var win = {{ modelData: {{ name: "A" }}, capsule: false, summoned: true }}
        var root = {{ hasScreen: function () {{ return true }}, talkScreen: "A" }}
        var talkState = {{ place: function () {{ log.push("place"); return {{ text: words, send: false, say: "" }} }} }}
        var input = {{ text: "", forceActiveFocus: said("focus") }}, pillState = {{ say: said("say") }}"""
    did = run_js(app, stubs, body)
    assert did == (["place", "focus", "say"] if placed else ["say"])


def test_the_shell_hands_what_was_heard_to_the_pills_field():
    qml = (SHELL / "shell.qml").read_text()
    # What was heard goes where TalkState.place says, and on from there only when it says so.
    assert re.search(r"function onHeard\(words, send, line, screen, on\) \{.*?talkState\.place\(input\.text, words, send, "
                     r"line, win\.capsule, win\.summoned\).*?input\.text = to\.text.*?if \(to\.send\) \{ input\.enter\(on\)",
                     qml, re.DOTALL)
    # The words are about the task that was on the line before the take covered it.
    assert "talkState.aimAt = pillState.aim(true)" in qml and "pillState.sendAbout(text, conversation.extra(), aimed)" in qml
    # Esc throws the words away before it does anything else, and Enter while talking ends the take.
    escape = qml.index("Keys.onEscapePressed")
    assert qml.index("if (talkState.taking && talkState.cancel())", escape) < qml.index("widgetsCard.shown", escape)
    # A card that the next Esc puts away keeps the keyboard when the take goes, the card of commands too.
    assert re.search(r"talkState\.cancel\(\)\) \{\s*const under = [^}]*pillState\.commandsUp\s*"
                     r'if \(text === "" && !under\) root\.release\(\)', qml)
    # (and a card Esc reaches only after stopping a turn, when there is no turn to stop)
    assert "|| (!pillState.stoppable && (pillState.aiOpen || !!pillState.card))" in qml
    # Tab stays in the field while words are being said, so that Esc reaches the take.
    tab = qml.index("Keys.onTabPressed")
    assert qml.index("if (win.talking) return", tab) < qml.index("cardHost.item.focusFrom", tab)
    # The model's download is stopped by Esc only when there is nothing else to put away.
    assert qml.index('talkState.state === "getting") { talkState.cancel()', escape) > qml.index('text = ""', escape)
    assert re.search(r"onAccepted: \{[^}]*?if \(win\.talking\) talkState\.finish\(\)", qml, re.DOTALL)
    # The pill keeps the keyboard through a take, and an earlier take's words going do not give it back.
    assert re.search(r"running: win\.summoned .*&& !talkState\.taking", qml)
    # A password box and a take never share the keys: no take starts while one is open, and one that is asked
    # for during a take waits for it to end.
    assert re.search(r"barred: settingsState\.open && settingsState\.askFor !== \"\" && !talkState\.taking", qml)
    assert "talking: talkState.taking" in qml
    assert "if (!talkState.taking) root.release()" in qml
    assert "talk: talkState" in qml and "talkState.handle(ev)" in qml and "talkState.lost()" in qml
    # Nothing but agentd says what was said: an injected message would be sent as the person's.
    assert re.search(r'const agentdsOnly = .*ev\.type === "talk"', qml)
