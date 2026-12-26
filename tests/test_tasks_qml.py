"""Several tasks at once, on the pill (docs/design/several-tasks.md): the line is of one task, the others are
"also" chips, a task that ends while others run leaves a "done" chip, and Stop, Esc and new asks say which task
they mean. The harness is test_pill_qml's."""

import pytest
import test_pill_qml as base

QtCore = base.QtCore


@pytest.fixture(scope="module")
def app():
    return base.QtGui.QGuiApplication.instance() or base.QtGui.QGuiApplication([])


@pytest.fixture
def bar(app, tmp_path):
    b = base.Bar(app, tmp_path)
    b.send(type="status", busy=False, provider="claude", queue=[])
    yield b
    b.win.close()
    b.engine.deleteLater()
    b.pump()


def start(bar, turn, prompt):
    bar.send(kind="turn_start", turn=turn, prompt=prompt)


def step(bar, turn, text, risk=None, command=None):
    bar.send(kind="status", turn=turn, text=text, source="step", risk=risk, command=command)


def end(bar, turn, text="Made it.", **more):
    bar.send(kind="result", turn=turn, ok=True, text=text)
    bar.send(kind="turn_end", turn=turn, seconds=3, summary="", changed=more.pop("changed", False), **more)


def two(bar):
    start(bar, 1, "build me a photo tool")
    step(bar, 1, "Writing the tool")
    bar.pump(0.6)        # long enough on the line to be what a Stop means
    start(bar, 2, "why is the printer not there")
    step(bar, 2, "Looking at the printers")


def words(chip):
    texts = []
    todo = [chip]
    while todo:
        it = todo.pop(0)
        if isinstance(it.property("text"), str) and it.isVisible():
            texts.append(it.property("text"))
        todo.extend(it.childItems())
    return texts


def prop(bar, name):
    value = bar.pill.property(name)
    return value.toVariant() if hasattr(value, "toVariant") else value


def test_the_newer_task_takes_the_line_and_the_other_is_a_chip(bar):
    two(bar)
    assert prop(bar, "line") == "Looking at the printers" and prop(bar, "turn") == 2
    chips = bar.items("alsoChip")
    assert len(chips) == 1 and words(chips[0])[:2] == ["also", "build me a photo tool"]
    step(bar, 1, "Testing the tool")                  # the other's steps do not take the line
    assert prop(bar, "line") == "Looking at the printers"
    bar.call("stopTask", 1)
    assert bar.sent[-1] == {"type": "stop", "turn": 1}
    assert not bar.warnings, bar.warnings


def test_a_step_that_cannot_be_undone_keeps_the_line(bar):
    two(bar)
    step(bar, 1, "Removing the old kernels", risk="irreversible", command="sudo pacman -Rns linux-old")
    assert prop(bar, "turn") == 1 and prop(bar, "command") == "sudo pacman -Rns linux-old"
    step(bar, 2, "Printing a test page")
    assert prop(bar, "turn") == 1
    step(bar, 1, "Writing the tool")
    assert prop(bar, "turn") == 2 and prop(bar, "line") == "Printing a test page"


def test_a_task_that_ends_first_leaves_its_words_and_the_line_goes_on(bar):
    two(bar)
    bar.pump(0.2)        # seen on the line before it ends
    end(bar, 2, "The printer is off.")
    assert prop(bar, "mode") == "working" and prop(bar, "busy") is True
    assert prop(bar, "turn") == 1 and prop(bar, "line") == "Writing the tool"
    assert prop(bar, "flash") == "The printer is off."
    chips = bar.items("doneChip")
    assert len(chips) == 1 and words(chips[0])[:2] == ["done", "why is the printer not there"]
    # Esc puts those words away first: it stops nothing until it is pressed again.
    bar.call("onEsc")
    assert prop(bar, "flash") == "" and not any(m["type"] == "stop" for m in bar.sent)
    bar.call("onEsc")
    # Task 2 left the line a moment ago: a press then was meant for it, and must not reach task 1.
    assert bar.sent[-1] == {"type": "stop", "turn": 2}
    bar.pump(0.6)
    bar.call("onEsc")
    assert bar.sent[-1] == {"type": "stop"}
    bar.call("readDone", 2)
    assert prop(bar, "flash") == "The printer is off."
    bar.call("dismissDone", 2)
    assert not bar.items("doneChip")


def test_a_stop_and_a_new_ask_say_which_task_they_mean(bar):
    two(bar)
    bar.pump(0.6)
    bar.call("submit", "make it louder")
    assert bar.sent[-1] == {"type": "prompt", "text": "make it louder", "on": 2}
    bar.call("stop")
    assert bar.sent[-1] == {"type": "stop", "turn": 2}
    assert prop(bar, "line") == "Stopping"
    end(bar, 2, stopped=True)
    assert prop(bar, "turn") == 1 and prop(bar, "line") == "Writing the tool"
    bar.call("submit", "and one more")
    assert bar.sent[-1] == {"type": "prompt", "text": "and one more"}      # one runs: nothing to tell apart


def test_a_stop_means_the_task_that_was_read_not_one_that_just_arrived(bar):
    start(bar, 1, "build me a photo tool")
    bar.pump(0.6)
    start(bar, 2, "why is the printer not there")      # it takes the line under the finger
    bar.call("stop")
    assert bar.sent[-1] == {"type": "stop", "turn": 1}


def test_the_last_one_to_end_offers_undo_for_all_of_them(bar):
    two(bar)
    end(bar, 1, "Built it.", changed=True)
    end(bar, 2, stopped=True, changed=True, together=2)
    assert prop(bar, "mode") == "closing" and prop(bar, "together") is True
    assert bar.shown("undoButton")
    assert [words(c)[1] for c in bar.items("doneChip")] == ["build me a photo tool"]
    start(bar, 3, "something new")                     # a fresh start puts the old chips away
    assert not bar.items("doneChip") and not bar.items("alsoChip")


def test_a_chip_that_waits_for_a_task_can_be_run_now(bar):
    start(bar, 1, "build me a photo tool")
    bar.send(kind="queued", turn=2, prompt="then open it", wait="after “build me a photo tool”")
    bar.send(type="status", busy=True, turn=1, provider="claude",
             queue=[{"turn": 2, "prompt": "then open it", "wait": "after “build me a photo tool”", "now": True}])
    [chip] = bar.items("queuedChip")
    assert words(chip)[:3] == ["after “build me a photo tool”", "then open it", "run now"]
    bar.click_item(bar.items("chipAction")[0])
    assert bar.sent[-1] == {"type": "run_now", "turn": 2}
    assert not bar.warnings, bar.warnings


def test_a_bar_that_connects_in_the_middle_hears_of_every_task(bar):
    bar.send(type="status", busy=True, turn=2, provider="claude", queue=[], tasks=[
        {"turn": 1, "prompt": "build me a photo tool", "state": "running", "started": 1.0, "line": "Writing the tool"},
        {"turn": 2, "prompt": "why is the printer not there", "state": "running", "started": 2.0, "line": ""}])
    assert prop(bar, "mode") == "working" and prop(bar, "turn") == 2
    assert [words(c)[1] for c in bar.items("alsoChip")] == ["build me a photo tool"]


DESK = """
import QtQuick
import "%s"

QtObject {
    id: root
    property var sent: []
    property DeskState desk: DeskState { objectName: "desk"; onOutgoing: msg => root.sent = root.sent.concat([msg]) }
}
"""


def test_the_now_card_goes_on_with_a_task_that_still_runs(app, tmp_path):
    qml = tmp_path / "desk.qml"
    qml.write_text(DESK % base.SHELL.as_uri())
    engine = base.QtQml.QQmlApplicationEngine()
    engine.load(QtCore.QUrl.fromLocalFile(str(qml)))
    root = engine.rootObjects()[0]
    desk = root.findChild(QtCore.QObject, "desk")

    def send(**ev):
        ev.setdefault("type", "event")
        QtCore.QMetaObject.invokeMethod(desk, "handle", QtCore.Q_ARG("QVariant", ev))
        app.processEvents()
    send(kind="turn_start", turn=1, prompt="build me a photo tool")
    send(kind="turn_start", turn=2, prompt="why is the printer not there")
    assert desk.property("turn") == 2
    send(kind="turn_end", turn=2, seconds=3, changed=False)
    assert desk.property("turn") == 1 and desk.property("prompt") == "build me a photo tool"
    assert root.property("sent").toVariant()[-1] == {"type": "desk", "op": "get"}
    engine.deleteLater()
    app.processEvents()


def test_what_an_earlier_task_learned_and_left_running_is_said_with_the_closing_line(bar):
    two(bar)
    end(bar, 2, "Saved.", learned=[{"id": "f-1", "text": "Uses fish"}], held=[{"id": "h-1", "text": "x", "from": "a"}],
        kept=[{"name": "morning", "title": "Morning check"}])
    end(bar, 1, "Built it.", changed=True)
    assert [f["text"] for f in prop(bar, "learned")] == ["Uses fish"]
    assert [f["id"] for f in prop(bar, "held")] == ["h-1"]
    assert [k["name"] for k in prop(bar, "kept")] == ["morning"]


def test_a_finished_tasks_words_do_not_cover_the_closing_line_nor_a_red_step(bar):
    two(bar)
    end(bar, 2, "The printer is off.")
    end(bar, 1, "Built it.", changed=True)
    assert prop(bar, "flash") == "" and prop(bar, "line") == "Built it." and prop(bar, "sticky") is True
    bar.call("readDone", 2)                           # over the line, which keeps its Undo
    assert prop(bar, "flash") == "The printer is off." and prop(bar, "mode") == "closing"
    bar.call("dismiss")
    assert prop(bar, "flash") == "" and prop(bar, "line") == "Built it." and prop(bar, "sticky") is True


def test_a_red_step_puts_finished_words_away(bar):
    two(bar)
    end(bar, 2, "The printer is off.")
    step(bar, 1, "Removing the old kernel", risk="irreversible", command="sudo pacman -Rns linux-old")
    assert prop(bar, "flash") == ""


def test_the_chips_stay_within_the_bar(bar):
    bar.win.setProperty("width", 420)
    for turn, words_ in ((1, "build me a photo tool that sorts by date"), (2, "why is the printer not there"),
                         (3, "tidy the downloads folder please")):
        start(bar, turn, words_)
    bar.pump(0.6)
    chips = bar.items("chips")[0]
    assert chips.width() <= 420
    for chip in bar.items("alsoChip"):
        at = chip.mapToItem(chips, QtCore.QPointF(0, 0))
        assert at.x() >= 0 and at.x() + chip.width() <= chips.width() + 0.5


def test_a_stop_is_not_for_a_task_that_only_passed_over_the_line(bar):
    two(bar)
    bar.pump(0.6)
    end(bar, 2, "The printer is off.")            # the line falls to the first task ...
    start(bar, 3, "print a test page")            # ... and the next one has it at once
    bar.call("stop")
    assert bar.sent[-1] == {"type": "stop", "turn": 2}


def test_a_new_turn_puts_the_last_finished_words_away(bar):
    two(bar)
    end(bar, 2, "The printer is off.")
    end(bar, 1, "Built it.", changed=True)
    bar.call("readDone", 2)
    start(bar, 7, "the morning check")           # nobody typed it
    assert prop(bar, "flash") == ""
    bar.call("submit", "faster")
    assert bar.sent[-1] == {"type": "prompt", "text": "faster"}


def test_a_bar_that_connects_again_keeps_nothing_an_older_ask_left(bar):
    start(bar, 1, "remember that")
    end(bar, 1, "Saved.", held=[{"id": "h-1", "text": "x", "from": "a"}])
    bar.call("lost")                    # ... and the next ask starts while the bar is away
    bar.send(type="status", busy=True, turn=3, provider="claude", queue=[], tasks=[
        {"turn": 3, "prompt": "what is new", "state": "running", "started": 1.0, "line": ""}])
    end(bar, 3, "Nothing.")
    assert prop(bar, "held") == [] and prop(bar, "sticky") is False


def test_a_now_card_that_connects_in_the_middle_knows_every_task(app, tmp_path):
    qml = tmp_path / "desk.qml"
    qml.write_text(DESK % base.SHELL.as_uri())
    engine = base.QtQml.QQmlApplicationEngine()
    engine.load(QtCore.QUrl.fromLocalFile(str(qml)))
    root = engine.rootObjects()[0]
    desk = root.findChild(QtCore.QObject, "desk")

    def send(**ev):
        ev.setdefault("type", "event")
        QtCore.QMetaObject.invokeMethod(desk, "handle", QtCore.Q_ARG("QVariant", ev))
        app.processEvents()
    send(type="status", busy=True, turn=2, tasks=[
        {"turn": 1, "prompt": "build me a photo tool", "state": "running"},
        {"turn": 2, "prompt": "why is the printer not there", "state": "running"}])
    assert desk.property("turn") == 2 and desk.property("prompt") == "why is the printer not there"
    send(kind="turn_end", turn=2, seconds=3, changed=False)
    assert desk.property("turn") == 1 and desk.property("prompt") == "build me a photo tool"
    engine.deleteLater()
    app.processEvents()


def test_a_long_answer_that_ended_beside_another_is_read_from_its_chip(bar):
    two(bar)
    bar.pill.setProperty("readerHere", True)
    opened = []
    bar.pill.readWanted.connect(lambda turn, steps: opened.append((turn, steps)))
    answer = "To fix it, run this:\n\n```sh\nsudo systemctl restart cups\n```"
    end(bar, 2, answer, closing="To fix it, run this:", more=True, on_panel=True)
    bar.call("readDone", 2)
    assert opened == [(2, False)] and prop(bar, "flash") == "To fix it, run this:"
    bar.pump(6.5)                                      # the words from its end are long gone by now
    bar.call("readDone", 2)
    bar.call("submit", "actually try the other printer")
    assert bar.sent[-1] == {"type": "prompt", "text": "actually try the other printer", "on": 2}


def test_a_done_chip_shows_a_marked_answer_without_its_marks(bar):
    two(bar)
    bar.pill.setProperty("readerHere", True)
    opened = []
    bar.pill.readWanted.connect(lambda turn, steps: opened.append(turn))
    end(bar, 2, "The printer is **off**.", closing="The printer is off.", on_panel=True)
    bar.call("readDone", 2)
    assert prop(bar, "flash") == "The printer is off." and opened == []     # all of it is on the line
