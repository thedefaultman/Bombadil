"""The reading panel (ConversationState, ReadingPanel) and Read on the finished line, driven by agentd's messages in an
offscreen window. Its surface (ReaderWindow.qml) needs Quickshell, so the desktop test covers that. Set
BOMBADIL_SCREENS=<dir> to save a picture of each state."""

import json
import os
import time
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from bombadil import blocks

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
    width: 1280; height: 800; visible: true
    color: "#101214"
    property var sent: []
    property var asked: []
    property int replies: 0
    property var reads: []
    property var menus: []
    function feed(line) { const ev = JSON.parse(line); pillState.handle(ev); conv.handle(ev) }
    ConversationState {
        id: conv
        objectName: "conv"
        onOutgoing: msg => w.sent = w.sent.concat([msg])
        onAsked: op => w.asked = w.asked.concat([op])
        onReplyWanted: w.replies += 1
    }
    PillState {
        id: pillState
        objectName: "pill"
        readerHere: true
        onOutgoing: msg => w.sent = w.sent.concat([msg])
        onReadWanted: (turn, steps) => w.reads = w.reads.concat([{ turn: turn, steps: steps }])
    }
    StatusLine { objectName: "statusLine"; pill: pillState; x: 12; width: 760; y: parent.height - height - 70 }
    ReadingPanel {
        objectName: "panel"; conv: conv; x: parent.width - width; width: 486; height: parent.height
        onMenuAsked: (rows, x, y) => w.menus = w.menus.concat([rows.map(r => r.text)])
    }
}
"""


@pytest.fixture(scope="module")
def app():
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


class Reader:
    def __init__(self, app, tmp_path):
        self.app = app
        qml = tmp_path / "reader.qml"
        qml.write_text(HARNESS % SHELL.as_uri())
        self.engine = QtQml.QQmlApplicationEngine()
        self.warnings = []
        self.engine.warnings.connect(lambda ws: self.warnings.extend(w.toString() for w in ws))
        QtCore.qInstallMessageHandler(lambda mode, ctx, msg: self.warnings.append(msg)
                                      if ".qml" in (ctx.file or "") or "TypeError" in msg else None)
        self.engine.load(QtCore.QUrl.fromLocalFile(str(qml)))
        assert self.engine.rootObjects(), self.warnings
        self.win = self.engine.rootObjects()[0]
        self.conv = self.win.findChild(QtCore.QObject, "conv")
        self.pill = self.win.findChild(QtCore.QObject, "pill")
        self.pump()

    def pump(self, seconds=0.05):
        end = time.monotonic() + seconds
        while True:
            self.app.processEvents()
            if time.monotonic() >= end:
                return
            time.sleep(0.01)

    def send(self, **ev):
        ev.setdefault("type", "event")
        QtCore.QMetaObject.invokeMethod(self.win, "feed", QtCore.Q_ARG("QVariant", json.dumps(ev)))
        self.pump()

    def call(self, obj, name, *args):
        ret = QtCore.QMetaObject.invokeMethod(obj, name, QtCore.Qt.DirectConnection,
                                              QtCore.Q_RETURN_ARG("QVariant"),
                                              *[QtCore.Q_ARG("QVariant", a) for a in args])
        self.pump()
        return ret

    def open(self, *entries, **more):
        self.call(self.conv, "show", "one", None, False)
        self.send(type="conversation", before="", entries=list(entries), more=more.get("more", False),
                  fresh_now=more.get("fresh_now", False))
        self.pump(0.2)

    def items(self, name, visible_only=True):
        found, todo = [], [self.win.contentItem()]
        while todo:
            it = todo.pop()
            if it.objectName() == name and (it.isVisible() or not visible_only):
                found.append(it)
            todo.extend(it.childItems())
        found.sort(key=lambda it: it.mapToScene(QtCore.QPointF(0, 0)).y())
        return found

    def texts(self, name, prop="text"):
        return [it.property(prop) for it in self.items(name)]

    @staticmethod
    def plain(item):
        """What a TextEdit shows, marks and tags taken off."""
        return QtCore.QMetaObject.invokeMethod(item, "getText", QtCore.Qt.DirectConnection,
                                               QtCore.Q_RETURN_ARG("QString"), QtCore.Q_ARG("int", 0),
                                               QtCore.Q_ARG("int", item.property("length")))

    def click(self, item):
        centre = item.mapToScene(QtCore.QPointF(item.width() / 2, item.height() / 2)).toPoint()
        QtTest.QTest.mouseClick(self.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, centre)
        self.pump()

    @property
    def sent(self):
        value = self.win.property("sent")
        return [dict(m) for m in (value.toVariant() if hasattr(value, "toVariant") else value)]

    def prop(self, obj, name):
        value = obj.property(name)
        return value.toVariant() if hasattr(value, "toVariant") else value

    def snap(self, name):
        out = os.environ.get("BOMBADIL_SCREENS")
        if out:
            self.pump(0.3)
            Path(out).mkdir(parents=True, exist_ok=True)
            self.win.grabWindow().save(str(Path(out) / f"{name}.png"))


@pytest.fixture
def reader(app, tmp_path):
    r = Reader(app, tmp_path)
    r.send(type="status", busy=False, provider="claude", queue=[])
    yield r
    r.win.close()
    r.engine.deleteLater()
    r.pump()


ANSWER = """Use a nightly timer. It also runs a backup that was missed while the laptop slept.

## Set it up
1. Plug in the backup disk. It mounts at `/run/media/alex/Backup`.
2. Save this as `~/bin/backup-photos.sh`:

```sh
#!/bin/sh
rsync -a --delete ~/Pictures/ /run/media/alex/Backup/Pictures/
```

| file | runs |
|------|------|
| backup-photos.sh | every night |

> Leave out `--delete` if the disk should keep everything.
"""


def noon(days_ago=0):
    """Noon on a day near today, so that a test run at midnight reads the same days."""
    day = datetime.now().astimezone().replace(hour=12, minute=0, second=0, microsecond=0) - timedelta(days=days_ago)
    return day.timestamp()


def entry(i, ask="how do I back up my photos every night?", reply=ANSWER, **more):
    return {"id": f"e{i}", "t": noon() + i, "ask": ask, "app": "", "blocks": blocks.parse(reply),
            "note": "", "failed": False, "model": "Opus", "seconds": 12, "fresh": False, "steps": True, **more}


def test_the_panel_draws_each_ask_and_its_whole_answer_and_no_quoted_html(reader):
    reader.open(entry(1, ask="why is my laptop warm?", reply="A tab was using one core. <img src=http://x/a.png>",
                      t=noon(1)),
                entry(2, fresh=True))
    assert reader.texts("ask") == ["why is my laptop warm?", "how do I back up my photos every night?"]
    assert reader.texts("day") == ["Yesterday", "Today"] and len(reader.items("fresh")) == 1
    words = reader.items("words")
    assert any("<img src=http://x/a.png>" in reader.plain(w) for w in words)
    assert all("<img" not in w.property("text") for w in words)          # escaped: drawn as characters
    assert len(reader.items("item")) == 2 and len(reader.items("table")) == 1
    assert [c.property("text") for c in reader.items("code")] == [
        "#!/bin/sh\nrsync -a --delete ~/Pictures/ /run/media/alex/Backup/Pictures/"]
    assert reader.texts("meta") == ["Opus · 12 s", "Opus · 12 s"]
    assert not reader.warnings, reader.warnings
    reader.snap("reader-answer")


def test_a_right_click_offers_to_copy_the_words_under_it(reader):
    reader.open(entry(1))
    [code] = reader.items("code")

    def right(item, dx=8, dy=8):
        at = item.mapToScene(QtCore.QPointF(dx, dy)).toPoint()
        QtTest.QTest.mouseClick(reader.win, QtCore.Qt.RightButton, QtCore.Qt.NoModifier, at)
        reader.pump()
        value = reader.win.property("menus")
        return list(value.toVariant() if hasattr(value, "toVariant") else value)

    [menu] = right(code)
    assert menu == ["#!/bin/sh\nrsync -a --delete ~/Pictures/ /run/media/alex/Backup/Pictures/"]
    assert len(right(reader.items("ask")[0])) == 2
    assert len(right(reader.items("copyAnswer")[0])) == 2          # a button's label is not words: no menu
    reader.click(reader.items("copyAnswer")[0])                    # and the left button still presses it
    assert reader.sent[-1] == {"type": "conversation_copy", "id": "e1"}


def test_copy_asks_agentd_for_the_answer_the_block_or_nothing_more(reader):
    reader.open(entry(1))
    reader.click(reader.items("copyAnswer")[0])
    assert reader.sent[-1] == {"type": "conversation_copy", "id": "e1"}
    reader.send(type="conversation_copied", id="e1", block=None, step=None, ok=True)
    assert reader.items("copyAnswer")[0].property("label") == "Copied"
    code = reader.items("copyCode")[0]
    reader.click(code)
    assert reader.sent[-1] == {"type": "conversation_copy", "id": "e1", "block": 4}
    reader.send(type="conversation_copied", id="e1", block=4, step=None, ok=False)
    assert reader.items("copyCode")[0].property("label") == "Could not copy"


def test_what_it_did_shows_each_step_and_copies_its_command(reader):
    reader.open(entry(1, reply="Done."))
    reader.click(reader.items("whatItDid")[0])
    assert reader.sent[-1] == {"type": "conversation_steps", "id": "e1"}
    reader.send(type="conversation_steps", id="e1", missing=False, irreversible=False,
                read=[{"label": "fstab", "outside": False, "origin": ""},
                      {"label": "a page", "outside": True, "origin": "example.com"}],
                steps=[{"words": "Looked at the disks", "command": "lsblk -o NAME", "risk": "", "why": "To find it",
                        "after": "", "output": "NAME\nsda", "outcome": ""},
                       {"words": "Removed a folder", "command": "rm -r x", "risk": "irreversible", "why": "",
                        "after": "after reading example.com", "output": "", "outcome": "failed (exit 1)"}])
    assert reader.texts("stepWords") == ["Looked at the disks", "Removed a folder  (cannot be undone)"]
    assert reader.texts("stepCommand") == ["lsblk -o NAME", "rm -r x"]
    assert not reader.items("stepOutput")
    reader.click(reader.items("showOutput")[0])
    assert reader.texts("stepOutput") == ["NAME\nsda"]
    reader.click(reader.items("copyCommand")[1])
    assert reader.sent[-1] == {"type": "conversation_copy", "id": "e1", "step": 1}
    reader.snap("reader-steps")
    reader.click(reader.items("whatItDid")[0])
    assert not reader.items("stepWords")
    assert not reader.warnings, reader.warnings


def test_the_running_turn_stands_at_the_foot_with_reply_and_stop(reader):
    reader.open(entry(1, reply="Done."))
    reader.send(kind="turn_start", turn=4, prompt="[Screen]\nx\n\nbuild me a habit tracker")
    reader.send(kind="status", turn=4, text="Writing the window", source="step")
    reader.send(kind="plan", turn=4, steps=[{"status": "completed"}, {"status": "in_progress"},
                                            {"status": "pending"}])
    assert reader.texts("taskAsk") == ["build me a habit tracker"]
    assert reader.texts("taskLine") == ["Writing the window"]
    reader.click(reader.items("stopTask")[0])
    assert reader.sent[-1] == {"type": "stop", "turn": 4}
    reader.click(reader.items("replyTask")[0])
    assert reader.prop(reader.conv, "replyTo") == {"label": "build me a habit tracker", "follows": 4}
    assert reader.call(reader.conv, "extra").toVariant() == {"follows": 4}
    assert reader.win.property("replies") == 1
    reader.snap("reader-running")
    reader.send(kind="turn_end", turn=4)
    assert not reader.items("taskAsk")


def test_reply_to_an_answer_points_the_pill_at_it(reader):
    reader.open(entry(1))
    reader.click(reader.items("replyEntry")[0])
    assert reader.prop(reader.conv, "replyTo") == {"label": "how do I back up my photos every night?", "about": "e1"}
    assert reader.call(reader.conv, "extra").toVariant() == {"about": "e1"}
    reader.call(reader.conv, "clearReply")
    assert reader.call(reader.conv, "extra").toVariant() == {}


def test_tasks_listed_by_status_each_get_a_card(reader):
    reader.open(entry(1, reply="Done."))
    reader.send(type="status", busy=True, turn=2, queue=[],
                tasks=[{"turn": 2, "prompt": "size my folders", "state": "running", "line": "Sizing"},
                       {"turn": 3, "prompt": "[from app notes] tidy", "state": "waiting"}])
    assert reader.texts("taskAsk") == ["size my folders", "tidy"]
    assert reader.texts("taskLine") == ["Sizing", "waiting"]


def test_older_pages_go_above_and_a_new_answer_keeps_them(reader):
    reader.open(entry(3, ask="three", reply="3"), more=True)
    reader.click(reader.items("showEarlier")[0])
    assert reader.sent[-1] == {"type": "conversation", "before": "e3"}
    reader.send(type="conversation", before="e3", entries=[entry(1, ask="one", reply="1")], more=False)
    assert reader.texts("ask") == ["one", "three"] and not reader.items("showEarlier")
    reader.send(type="conversation_changed", turn=9, id="e4")
    assert reader.sent[-1] == {"type": "conversation", "before": ""}
    reader.send(type="conversation", before="", entries=[entry(3, ask="three", reply="3"),
                                                        entry(4, ask="four", reply="4")], more=True)
    assert reader.texts("ask") == ["one", "three", "four"] and not reader.items("showEarlier")


def test_read_on_a_turn_opens_it_with_its_steps_when_asked(reader):
    reader.send(type="conversation_changed", turn=7, id="e2")
    reader.call(reader.conv, "show", "one", 7, True)
    reader.send(type="conversation", before="", entries=[entry(2), entry(3, reply="later")], more=False)
    assert reader.sent[-1] == {"type": "conversation_steps", "id": "e2"}
    assert reader.conv.property("target") == "e2"


def test_the_words_and_hide_reach_the_panel_and_esc_closes_it(reader):
    reader.send(type="reader", op="open")
    reader.send(type="reader", op="close")
    value = reader.win.property("asked")
    assert list(value.toVariant() if hasattr(value, "toVariant") else value) == ["open", "close"]
    reader.open(entry(1))
    panel = reader.win.findChild(QtCore.QObject, "panel")
    QtCore.QMetaObject.invokeMethod(panel, "forceActiveFocus")
    QtTest.QTest.keyClick(reader.win, QtCore.Qt.Key_Escape)
    reader.pump()
    assert reader.conv.property("open") is False
    reader.open(entry(1))
    reader.send(kind="local", action="hide", phase="done", ok=True, text="Put everything away.")
    assert reader.conv.property("open") is False


# -- the line --

LONG = "Use a nightly timer.\n\n1. Plug in the disk.\n2. Turn it on."


def _finished(reader, result, **end):
    reader.send(kind="turn_start", turn=1, prompt="how?")
    reader.send(kind="result", turn=1, ok=True, text=result)
    reader.send(kind="turn_end", turn=1, **{"on_panel": True, **end})
    reader.pump(0.1)


def _reads(reader):
    value = reader.win.property("reads")
    return [dict(r) for r in (value.toVariant() if hasattr(value, "toVariant") else value)]


def test_the_line_offers_read_when_there_is_more_and_stays_until_it_is_read(reader):
    _finished(reader, LONG, more=True, closing="Use a nightly timer.")
    assert reader.texts("line") == ["Use a nightly timer."]
    [button] = reader.items("readButton")
    reader.pill.setProperty("lineAt", 0)          # long past its time
    reader.pump(0.6)
    assert reader.items("readButton"), "it went before it was read"
    reader.snap("line-read")
    reader.click(button)
    QtTest.QTest.mouseMove(reader.win, QtCore.QPoint(5, 5))     # (a pointer resting on the line keeps it)
    reader.pump()
    reads = reader.win.property("reads")
    assert [dict(r) for r in (reads.toVariant() if hasattr(reads, "toVariant") else reads)] == [
        {"turn": 1, "steps": False}]
    assert not reader.items("readButton")
    reader.pill.setProperty("lineAt", 0)
    reader.pump(0.6)
    assert reader.pill.property("mode") == "idle"


def test_a_short_answer_has_no_read_and_its_click_opens_what_it_did(reader):
    _finished(reader, "Installed ffmpeg.")
    assert not reader.items("readButton") and not reader.items("closingRow")
    line = reader.win.findChild(QtCore.QObject, "statusLine")
    reader.click(line)
    reads = reader.win.property("reads")
    assert [dict(r) for r in (reads.toVariant() if hasattr(reads, "toVariant") else reads)] == [
        {"turn": 1, "steps": True}]
    assert not any(m.get("type") == "details" for m in reader.sent)


def test_a_line_too_long_to_show_offers_read_even_when_agentd_did_not_say_so(reader):
    _finished(reader, "word " * 200)
    assert reader.items("readButton")


def test_a_replys_about_goes_beside_plain_words_only(reader):
    reader.call(reader.pill, "send", "make it weekly", {"about": "e1"})
    assert reader.sent[-1] == {"type": "prompt", "text": "make it weekly", "about": "e1"}
    reader.send(type="entries", entries=[{"name": "chat", "title": "Chat", "kind": "command", "words": ["chat"]}])
    for text in ("chat", "!ls"):
        reader.call(reader.pill, "send", text, {"about": "e1"})
        assert reader.sent[-1] == {"type": "prompt", "text": text}
    reader.call(reader.pill, "submit", "plain")
    assert reader.sent[-1] == {"type": "prompt", "text": "plain"}


def test_the_panel_is_sized_to_the_screen_and_covers_on_a_narrow_one(reader):
    width = lambda w: reader.call(reader.conv, "widthFor", w)
    assert width(1280) == 486 and width(1920) == 520 and width(1100) == 418 and width(800) == 520
    assert reader.call(reader.conv, "narrow", 1000) is True and reader.call(reader.conv, "narrow", 1280) is False


def test_a_turn_that_is_not_on_the_panel_keeps_the_drawer(reader):
    """One that runs again, or a routine's: opening the panel on it would show another turn's steps."""
    _finished(reader, LONG, more=True, on_panel=False)
    assert not reader.items("readButton")
    reader.call(reader.pill, "details")
    assert _reads(reader) == [] and reader.sent[-1]["type"] == "details"


def test_under_a_full_screen_window_details_is_the_drawer_and_there_is_no_read(reader):
    reader.pill.setProperty("fullscreen", True)
    _finished(reader, LONG, more=True)
    assert not reader.items("readButton")
    reader.call(reader.pill, "details")
    assert _reads(reader) == [] and reader.sent[-1]["type"] == "details"
    reader.pill.setProperty("fullscreen", False)
    reader.pump()
    assert reader.items("readButton")


def test_the_streamed_line_takes_bold_marks_off_and_leaves_globs_alone(reader):
    line = reader.win.findChild(QtCore.QObject, "statusLine")
    newest = lambda text: reader.call(line, "newest", text, 100000)
    assert newest("## Done\nUse **a timer** and `rsync`.") == "Done Use a timer and rsync."
    assert newest("Looking in src/**/*.ts and **/node_modules.") == "Looking in src/**/*.ts and **/node_modules."
    assert newest("**/*.md, **/*.py") == "**/*.md, **/*.py"


def _long(i):
    return entry(i, ask=f"question {i}", reply="A paragraph of an answer.\n\n" * 14, steps=False)


def _place(reader, ask):
    """Where an entry's ask stands on screen."""
    [item] = [it for it in reader.items("ask") if it.property("text") == ask]
    return item.mapToScene(QtCore.QPointF(0, 0)).y()


def _flick(reader):
    [flick] = reader.items("readerFlick")
    return flick


def test_read_puts_the_turn_asked_for_at_the_top_although_newer_ones_follow(reader):
    reader.send(type="conversation_changed", turn=7, id="e2")
    reader.call(reader.conv, "show", "one", 7, False)
    reader.send(type="conversation", before="", entries=[_long(1), _long(2), _long(3), _long(4)], more=False)
    reader.pump(0.6)
    assert 0 < _place(reader, "question 2") < 140, _place(reader, "question 2")
    reader.send(type="conversation_changed", turn=8, id="e5")            # a later answer does not pull the view away
    reader.send(type="conversation", before="", entries=[_long(1), _long(2), _long(3), _long(4), _long(5)],
                more=False)
    reader.pump(0.3)
    assert 0 < _place(reader, "question 2") < 140


def test_a_later_page_keeps_what_was_selected_and_unfolded(reader):
    reader.open(entry(1))
    words = reader.items("words")[0]
    QtCore.QMetaObject.invokeMethod(words, "select", QtCore.Q_ARG("int", 0), QtCore.Q_ARG("int", 9))
    reader.click(reader.items("whatItDid")[0])
    reader.send(type="conversation_steps", id="e1", missing=False, irreversible=False, read=[],
                steps=[{"words": "Looked", "command": "ls", "risk": "", "why": "", "after": "", "output": "a b",
                        "outcome": ""}])
    reader.click(reader.items("showOutput")[0])
    reader.send(type="conversation", before="", entries=[entry(1), entry(2, ask="and weekly?", reply="Yes.")],
                more=False)
    assert reader.texts("ask") == ["how do I back up my photos every night?", "and weekly?"]
    assert reader.items("words")[0].property("selectedText") == "Use a nig"
    assert reader.texts("stepOutput") == ["a b"]


def test_show_earlier_keeps_the_entry_being_read_where_it_is(reader):
    reader.open(_long(3), _long(4), more=True)
    _flick(reader).setProperty("stick", False)
    _flick(reader).setProperty("contentY", 0)
    reader.pump(0.2)
    before = _place(reader, "question 3")
    reader.click(reader.items("showEarlier")[0])
    reader.send(type="conversation", before="e3", entries=[_long(1), _long(2)], more=False)
    reader.pump(0.6)
    assert reader.texts("ask") == [f"question {i}" for i in (1, 2, 3, 4)]
    # (The "Show earlier" button above it has gone, so it moves up by no more than that.)
    assert abs(_place(reader, "question 3") - before) < 60, (before, _place(reader, "question 3"))


def test_an_ask_of_your_own_brings_the_view_back_to_the_newest_end(reader):
    reader.open(_long(1), _long(2), _long(3))
    flick = _flick(reader)
    flick.setProperty("stick", False)
    flick.setProperty("contentY", 0)
    reader.pump()
    reader.send(kind="turn_start", turn=5, prompt="a helper's", asked_by="builder")
    reader.send(kind="turn_start", turn=6, prompt="one that waited its turn")
    assert flick.property("contentY") == 0
    reader.call(reader.conv, "sent", False)          # Enter in the pill
    reader.pump(0.2)
    assert flick.property("contentY") >= flick.property("contentHeight") - flick.height() - 1


@pytest.mark.parametrize("what", ["whatItDid", "showOutput"])
def test_unfolding_leaves_what_was_clicked_where_it_is(reader, what):
    reader.open(*[entry(i, ask=f"question {i}", reply="A short answer.\n\nAnd a second line.") for i in range(12)])
    steps = [{"words": f"Step {i}", "command": "ls", "risk": "", "why": "", "after": "", "output": "a\n" * 30,
              "outcome": ""} for i in range(12)]
    button = reader.items("whatItDid")[8]
    if what == "showOutput":
        reader.click(button)
        reader.send(type="conversation_steps", id="e8", missing=False, irreversible=False, read=[], steps=steps[:1])
        reader.pump(0.6)
        [button] = reader.items("showOutput")
    before = button.mapToScene(QtCore.QPointF(0, 0)).y()
    assert 0 < before < 800
    reader.click(button)
    if what == "whatItDid":
        reader.send(type="conversation_steps", id="e8", missing=False, irreversible=False, read=[], steps=steps)
    reader.pump(0.6)
    after = button.mapToScene(QtCore.QPointF(0, 0)).y()
    assert abs(after - before) < 4, (before, after)


def test_a_replys_tag_stays_until_a_turn_takes_the_words(reader):
    reader.open(entry(1))
    reader.click(reader.items("replyEntry")[0])
    reader.call(reader.conv, "sent", True)            # "mute": agentd answers it itself
    assert reader.prop(reader.conv, "replyTo") is not None
    reader.send(type="queued", turn=3)
    assert reader.prop(reader.conv, "replyTo") is None


def test_a_closed_panel_keeps_only_a_pages_worth(reader):
    reader.open(*[entry(i, ask=f"q{i}", reply="Done.") for i in range(70)])
    reader.call(reader.conv, "close")
    assert len(reader.prop(reader.conv, "entries")) == 30 and reader.conv.property("more") is True


def test_a_step_of_a_listed_task_is_written_on_its_own_card(reader):
    reader.open(entry(1, reply="Done."))
    reader.send(type="status", busy=True, turn=3, queue=[],
                tasks=[{"turn": 2, "prompt": "size my folders", "state": "running", "line": ""},
                       {"turn": 3, "prompt": "tidy", "state": "running", "line": ""}])
    reader.send(type="event", kind="status", turn=2, text="Sizing")
    assert reader.texts("taskLine") == ["Sizing", "On it"]


def _running(*turns, waiting=()):
    return ([{"turn": t, "prompt": f"task {t}", "state": "running", "line": ""} for t in turns]
            + [{"turn": t, "prompt": f"task {t}", "state": "waiting"} for t in waiting])


def _middle(reader, item):
    return item.mapToScene(QtCore.QPointF(item.width() / 2, item.height() / 2)).toPoint()


def test_a_press_on_a_card_is_not_lost_while_another_task_writes(reader):
    reader.open(entry(1, reply="Done."))
    reader.send(type="status", busy=True, turn=3, queue=[], tasks=_running(2, 3))
    at = _middle(reader, reader.items("stopTask")[0])
    QtTest.QTest.mousePress(reader.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
    reader.send(type="event", kind="status", turn=3, text="Writing")
    QtTest.QTest.mouseRelease(reader.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
    reader.pump()
    assert reader.sent[-1] == {"type": "stop", "turn": 2}


def test_a_press_just_after_the_cards_moved_does_nothing(reader):
    reader.open(entry(1, reply="Done."))
    reader.send(type="status", busy=True, turn=3, queue=[], tasks=_running(2, 3))
    reader.send(type="status", busy=True, turn=3, queue=[], tasks=_running(3))    # 2 ended: 3's card moved
    said = len(reader.sent)
    reader.click(reader.items("stopTask")[0])
    reader.click(reader.items("replyTask")[0])
    assert len(reader.sent) == said and reader.prop(reader.conv, "replyTo") is None
    reader.conv.setProperty("_movedAt", 0)                            # (half a second later)
    reader.click(reader.items("stopTask")[0])
    assert reader.sent[-1] == {"type": "stop", "turn": 3}


def test_a_long_queue_shows_two_waiting_cards_and_counts_the_rest(reader):
    reader.open(entry(1, reply="Done."))
    reader.send(type="status", busy=True, turn=2, queue=[], tasks=_running(2, waiting=range(3, 9)))
    assert reader.texts("taskAsk") == ["task 2", "task 3", "task 4"]
    assert reader.texts("moreWaiting") == ["and 4 more waiting"]
