"""The row above the pill while the browser is the person's, in an offscreen window.

While the machine's hands are on the browser the person can take it by moving, pressing or typing there, and
the machine hands it over by itself at a sign-in, or leaves a button that reaches other people to them. agentd
says so with one "wheel" message; the bar keeps "You have the browser" or "Yours: Send" on screen, with
Continue and Done, until agentd takes it back. PillState and WheelRow are plain Qt Quick, and the harness is
test_pill_qml's (the resting messages are test_rest_qml's). Set BOMBADIL_SCREENS=<dir> to save a picture of
each state.
"""

import re
import time
from pathlib import Path

import pytest
import test_pill_qml as base
import test_rest_qml as rested

from bombadil import cards, holding

QtCore, QtTest = base.QtCore, base.QtTest
SHELL = Path(__file__).resolve().parents[1] / "shell"

MINE = "You have the browser"
YOURS = "Yours: Send"
LONG = "Yours: Save the changes and tell everybody in the group about them"
CONTINUE = {"type": "prompt", "text": "continue"}
DONE = {"type": "wheel", "op": "done"}

feed, prop, long_ago = base.feed, rested.prop, rested.long_ago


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


def wheel(bar, line=MINE, on=True, host="example.com"):
    """agentd's word on whose the browser is."""
    feed(bar, type="wheel", on=on, line=line, host=host)


def off(bar):
    feed(bar, type="wheel", on=False, line="", host="")


def start(bar, turn=1, prompt="make me a token on example.com", **more):
    bar.send(kind="turn_start", turn=turn, prompt=prompt, **more)


def end(bar, turn=1, text="Sign in, then say continue.", changed=False, **more):
    bar.send(kind="result", turn=turn, ok=True, text=text)
    bar.send(kind="turn_end", turn=turn, seconds=9, changed=changed, summary="", **more)


def queue(bar, *asks, busy=True, turn=1):
    """agentd's status with these asks waiting, as (turn, prompt)."""
    feed(bar, type="status", busy=busy, turn=turn if busy else None, provider="claude",
         queue=[{"turn": t, "prompt": p} for t, p in asks])


def row(bar):
    """What the row says and the chips on it, left to right; None when there is no row."""
    if not bar.shown("wheelRow"):
        return None
    chips = [it for name in ("wheelContinue", "wheelDone") for it in bar.items(name)]
    chips.sort(key=lambda it: box(it).left())
    return bar.text("wheelLine"), [it.property("label") for it in chips]


def box(it):
    """Where an item is in the window."""
    return QtCore.QRectF(it.mapToScene(QtCore.QPointF(0, 0)), QtCore.QSizeF(it.width(), it.height()))


def edge(bar, name):
    """The colour of a chip's edge."""
    return base.QtQml.QQmlProperty(bar.item(name), "border.color").read().name()


def prompts(bar):
    return [m for m in bar.sent if m["type"] == "prompt"]


def later(bar):
    """The time a double click takes is over."""
    bar.pill.setProperty("_continuedAt", bar.pill.property("_continuedAt") - 1000)


BOTH = ["Continue", "Done"]


# -- on and off --

def test_there_is_no_row_until_agentd_says_the_browser_is_the_persons(bar):
    assert row(bar) is None
    wheel(bar)
    assert row(bar) == (MINE, BOTH)
    bar.snap("wheel-1-idle")
    off(bar)
    assert row(bar) is None
    assert bar.warnings == []


def test_a_button_that_waits_for_the_persons_press_is_named(bar):
    wheel(bar, YOURS)
    assert row(bar) == (YOURS, BOTH)
    wheel(bar)                         # they took the page instead: the same row says the new thing
    assert row(bar) == (MINE, BOTH)


def test_the_words_are_the_persons_white_and_only_the_way_back_is_orange(bar):
    wheel(bar)
    bar.pump(0.3)
    assert bar.item("wheelLine").property("color").name() == base.THEME["fg"]
    assert edge(bar, "wheelContinue") == base.THEME["accent"]
    assert edge(bar, "wheelDone") == base.THEME["border"]


@pytest.mark.parametrize("message", [
    {"type": "wheel"}, {"type": "wheel", "on": None, "line": MINE},
    {"type": "wheel", "on": "false", "line": MINE}, {"type": "wheel", "on": 1, "line": MINE},
    {"type": "wheel", "on": False, "line": MINE, "host": "example.com"}])
def test_only_a_plain_yes_puts_the_row_there(bar, message):
    feed(bar, **message)
    assert row(bar) is None
    wheel(bar)
    feed(bar, **message)
    assert row(bar) is None            # anything else takes it away: the bar claims nothing it is not sure of
    assert bar.warnings == []


def test_a_wheel_with_no_words_still_has_its_way_back(bar):
    for line in ("", None, " \u202e\n", 7):
        wheel(bar, line)
        said, chips = row(bar)
        assert said == ("7" if line == 7 else MINE) and chips == BOTH


def test_a_buttons_name_is_the_pages_words_and_stays_plain_text_on_one_line(bar):
    wheel(bar, "Yours: <b>Send</b>\n\u202eeverything\u2066\tnow " + "x" * 500, host="example.com\n")
    said, _ = row(bar)
    assert said.startswith("Yours: <b>Send</b> everything now xxx") and len(said) == 200
    line = bar.item("wheelLine")
    assert line.property("lineCount") == 1 and line.property("maximumLineCount") == 1
    assert prop(bar, "wheel")["host"] == "example.com"
    assert bar.item("wheelRow").height() == base.THEME["chipHeight"] + 10


# -- room --

def narrow(bar):
    """The bar beside a window: the pill is 360 wide there."""
    bar.win.setProperty("width", 384)
    bar.pump(0.1)


@pytest.mark.parametrize("line", [MINE, YOURS, LONG])
def test_both_chips_are_whole_in_a_pill_of_360_and_the_words_give_way(bar, line):
    narrow(bar)
    wheel(bar, line)
    bar.pump(0.1)
    frame, words = box(bar.item("wheelRow")), box(bar.item("wheelLine"))
    going, done = (box(bar.item(name)) for name in ("wheelContinue", "wheelDone"))
    assert frame.width() == 360 and frame.left() == box(bar.item("pillBox")).left() == 12
    for name in ("wheelContinue", "wheelDone"):
        chip = bar.item(name)
        assert chip.width() >= chip.property("implicitWidth") > 60
        assert chip.height() == base.THEME["chipHeight"]
        assert frame.contains(box(chip))
    assert frame.left() < words.left() and words.right() <= going.left() - 8
    assert going.right() == done.left() - 8 and done.right() == frame.right() - 5
    # What the person reads first survives the cut, and the two sentences of every day are not cut at all.
    assert bar.item("wheelLine").property("truncated") is (line == LONG)
    bar.snap({MINE: "wheel-2-narrow", YOURS: "wheel-3-narrow-yours", LONG: "wheel-4-narrow-long"}[line])
    assert bar.warnings == []


def test_a_long_name_is_whole_where_there_is_room_and_never_wider_than_the_bar(bar):
    wheel(bar, LONG)
    assert 360 < bar.item("wheelRow").width() < 796 and bar.item("wheelLine").property("truncated") is False
    wheel(bar, "Yours: " + "Save and tell everybody " * 8)
    frame = box(bar.item("wheelRow"))
    assert (frame.left(), frame.right()) == (12, 808) and bar.item("wheelLine").property("truncated") is True
    assert frame.contains(box(bar.item("wheelContinue"))) and frame.contains(box(bar.item("wheelDone")))


def test_the_chips_do_not_move_when_the_words_change_or_continue_goes(bar):
    wheel(bar)
    going, done = box(bar.item("wheelContinue")), box(bar.item("wheelDone"))
    wheel(bar, YOURS)
    assert (box(bar.item("wheelContinue")), box(bar.item("wheelDone"))) == (going, done)
    start(bar)                                      # a line over it
    queue(bar, (2, "continue"))                     # and a waiting chip
    assert row(bar) == (YOURS, ["Done"])
    assert box(bar.item("wheelDone")) == done
    assert box(bar.items("queuedChip")[0]).bottom() < box(bar.item("wheelRow")).top()


# -- Continue --

def test_continue_says_the_word_once_and_on_it_shows_at_once(bar):
    start(bar)
    wheel(bar)
    end(bar)
    bar.click("wheelContinue")
    assert bar.sent[-1] == CONTINUE and prompts(bar) == [CONTINUE]
    assert bar.text() == "On it" and row(bar) == (MINE, ["Done"])     # gone before agentd has said a word
    assert bar.win.property("handOffs") == 0        # nothing opens: whoever has the keyboard keeps it
    # agentd takes the ask, runs it, and says whose the browser is now.
    bar.send(type="queued", turn=2)
    queue(bar, (2, "continue"), busy=False)
    assert row(bar) == (MINE, ["Done"])
    start(bar, 2, "continue")
    assert row(bar) == (MINE, ["Done"])             # not back for the moment between the two messages
    off(bar)
    assert row(bar) is None and prompts(bar) == [CONTINUE]
    assert bar.warnings == []


def test_a_continue_pressed_while_the_turn_runs_waits_as_a_chip_and_comes_back_when_dropped(bar):
    start(bar)
    bar.send(kind="status", turn=1, text="Saving the notes", source="step")
    wheel(bar)
    bar.click("wheelContinue")
    assert bar.text() == "Saving the notes"         # the turn keeps its line
    assert row(bar) == (MINE, ["Done"])             # even before agentd has listed it
    bar.send(kind="queued", turn=2, prompt="continue")
    bar.pump(0.2)
    assert row(bar) == (MINE, ["Done"]) and len(bar.items("queuedChip")) == 1
    bar.snap("wheel-5-continue-waits")
    end(bar)                                        # the turn ends and the ask still waits: no second one
    assert row(bar) == (MINE, ["Done"])
    bar.call("unqueue", 2)
    assert row(bar) == (MINE, BOTH) and bar.sent[-1] == {"type": "unqueue", "turn": 2}
    bar.click("wheelContinue")                      # and it can be asked again
    assert prompts(bar) == [CONTINUE] * 2


def test_a_continue_somebody_typed_is_the_same_word(bar):
    start(bar)
    wheel(bar)
    for asked, gone in (("continue", True), (" Continue. ", True), ("continue the report", False),
                        ("[from app notes] continue", False), ("!continue", False)):
        queue(bar, (2, asked))
        assert row(bar) == (MINE, ["Done"] if gone else BOTH), asked


def test_a_double_click_on_continue_is_one_continue_and_never_done(bar):
    # A row wider than its least gets narrower when Continue goes, so Done comes to where the pointer is.
    wheel(bar, LONG)
    chip = bar.item("wheelContinue")
    at = chip.mapToScene(QtCore.QPointF(chip.width() - 8, chip.height() / 2)).toPoint()
    for _ in range(2):
        QtTest.QTest.mouseClick(bar.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
        bar.pump()
    assert box(bar.item("wheelDone")).contains(QtCore.QPointF(at))     # (it did come there)
    assert bar.sent[-1] == CONTINUE and DONE not in bar.sent and prompts(bar) == [CONTINUE]
    assert row(bar) == (LONG, ["Done"])
    later(bar)
    bar.click("wheelDone")             # a press of its own, a moment later, is one
    assert bar.sent[-1] == DONE and row(bar) is None


def test_a_clock_set_back_after_continue_does_not_leave_done_dead(bar):
    wheel(bar)
    bar.pill.setProperty("_continuedAt", (time.time() + 3600) * 1000)
    bar.click("wheelDone")
    assert bar.sent[-1] == DONE


def test_the_browser_taken_again_in_the_turn_that_went_on_can_be_given_back_again(bar):
    wheel(bar)
    bar.click("wheelContinue")
    bar.send(type="queued", turn=2)
    start(bar, 2, "continue")
    off(bar)
    wheel(bar)                         # the person moved onto the page again
    assert row(bar) == (MINE, BOTH)
    bar.click("wheelContinue")
    assert prompts(bar) == [CONTINUE] * 2 and row(bar) == (MINE, ["Done"])


def test_a_continue_whose_turn_ended_and_left_the_browser_the_persons_can_be_said_again(bar):
    wheel(bar)
    bar.click("wheelContinue")
    bar.send(type="queued", turn=2)
    start(bar, 2, "continue")
    assert row(bar) == (MINE, ["Done"])
    end(bar, 2)
    assert row(bar) == (MINE, BOTH)


def test_a_continue_the_limit_cut_off_waits_and_is_not_asked_for_twice(bar):
    wheel(bar)
    bar.click("wheelContinue")
    start(bar, 2, "continue")
    bar.send(kind="queued", turn=2, prompt="continue")
    bar.send(kind="turn_end", turn=2, seconds=4, changed=False, summary="", requeued=True,
             line="It carries on at 15:00.")
    assert row(bar) == (MINE, ["Done"])


@pytest.mark.parametrize("answer", [
    {"type": "local", "action": "open"},                        # an app of that name opened instead
    {"type": "event", "kind": "error", "text": "I could not take that."}])
def test_a_continue_agentd_never_queued_leaves_the_chip_to_press_again(bar, answer):
    wheel(bar)
    bar.click("wheelContinue")
    assert row(bar) == (MINE, ["Done"])
    feed(bar, **answer)
    assert row(bar) == (MINE, BOTH)


def test_a_coding_sessions_own_continue_is_not_the_persons(bar):
    # It leaves the browser with the person (agentd refuses it the browser), so theirs is still to be said.
    wheel(bar)
    start(bar, 2, "continue", asked_by="session")
    assert row(bar) == (MINE, BOTH)


def test_continue_while_the_ai_rests_waits_for_its_time(bar):
    wheel(bar)
    bar.send(**rested.LIMIT)
    assert row(bar) == (MINE, BOTH)
    bar.click("wheelContinue")
    assert prompts(bar) == [CONTINUE] and bar.text() == rested.LIMIT_LINE       # never "On it"
    rested.rest_status(bar, [{"turn": 2, "prompt": "continue", "wait": "15:00"}])
    assert row(bar) == (MINE, ["Done"])


# -- Done --

def test_done_tells_agentd_and_the_row_goes_at_the_press(bar):
    start(bar)
    wheel(bar, YOURS)
    end(bar)
    bar.click("wheelDone")
    assert bar.sent[-1] == DONE and prompts(bar) == []
    assert row(bar) is None
    assert bar.text() == "Sign in, then say continue."      # the turn's own line is not its business
    off(bar)                                                # agentd's answer changes nothing
    assert row(bar) is None and [m for m in bar.sent if m["type"] == "wheel"] == [DONE]
    assert bar.warnings == []


def test_a_press_on_the_words_brings_the_browser_back_and_changes_nothing_else(bar):
    """Details, or another panel, can stand in front of the button that the row speaks of."""
    wheel(bar, YOURS)
    bar.click("wheelLine")
    assert [m for m in bar.sent if m["type"] == "wheel"] == [{"type": "wheel", "op": "show"}] and prompts(bar) == []
    assert row(bar) == (YOURS, BOTH) and bar.warnings == []


def test_a_press_that_leaves_the_chip_is_no_press(bar):
    wheel(bar)
    chip = bar.item("wheelDone")
    inside = chip.mapToScene(QtCore.QPointF(chip.width() / 2, chip.height() / 2)).toPoint()
    QtTest.QTest.mousePress(bar.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, inside)
    outside = inside - QtCore.QPoint(0, 90)
    QtTest.QTest.mouseMove(bar.win, outside)
    QtTest.QTest.mouseRelease(bar.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, outside)
    bar.pump()
    assert row(bar) == (MINE, BOTH) and DONE not in bar.sent


def test_done_on_one_screen_takes_the_row_from_all(bar):
    bar.win.setProperty("screens", 2)
    bar.pump(0.2)
    wheel(bar)
    assert [it.property("text") for it in bar.items("wheelLine")] == [MINE] * 2
    bar.click_item(bar.items("wheelDone")[0])
    assert bar.items("wheelRow") == [] and [m for m in bar.sent if m["type"] == "wheel"] == [DONE]


# -- it lasts --

def test_the_row_stays_through_the_turn_its_ending_and_the_quiet_after(bar):
    start(bar)
    wheel(bar)
    assert row(bar) == (MINE, BOTH) and prop(bar, "mode") == "working"
    bar.send(kind="status", turn=1, text="Saving the notes", source="step")
    bar.send(kind="status", turn=1, text="Installing ffmpeg", source="step", risk="system",
             command="sudo pacman -S ffmpeg")
    assert row(bar) == (MINE, BOTH) and bar.text() == "Installing ffmpeg"    # the turn's line is the turn's
    bar.snap("wheel-6-working")
    end(bar)
    assert prop(bar, "mode") == "closing" and bar.text() == "Sign in, then say continue."
    assert row(bar) == (MINE, BOTH)
    bar.snap("wheel-7-closing")
    long_ago(bar)
    assert prop(bar, "mode") == "idle" and row(bar) == (MINE, BOTH)
    bar.pump(0.4)
    assert not bar.shown("statusLine")              # the row does not hold the line up


def test_a_notice_has_the_line_and_the_row_keeps_its_own_words(bar):
    wheel(bar, YOURS)
    feed(bar, type="notice", id=1, source="mail", line="Priya Shah: Launch date", tone="ask", ttl=300, at=1.0,
         actions=[{"id": "reply", "label": "Reply", "style": "primary"}])
    assert bar.text() == "Priya Shah: Launch date" and len(bar.items("noticeChip")) == 1
    assert row(bar) == (YOURS, BOTH)
    bar.snap("wheel-8-notice")
    feed(bar, type="notice", id=2, source="mail", line="That was not your press on Send.", tone="error",
         ttl=0, at=2.0)
    assert row(bar) == (YOURS, BOTH)


def test_every_other_line_leaves_the_row_alone(bar):
    wheel(bar)
    bar.send(kind="local", action="undo", phase="done", ok=True, text="Undone.")
    assert prop(bar, "mode") == "local" and row(bar) == (MINE, BOTH)
    bar.call("dismiss")                             # Esc is for the line, and Done for the browser
    assert prop(bar, "mode") == "idle" and row(bar) == (MINE, BOTH)
    bar.send(type="welcome", id=1, text="Good morning.")
    assert prop(bar, "mode") == "welcome" and row(bar) == (MINE, BOTH)
    bar.send(**base.CHOOSE)
    assert prop(bar, "mode") == "setup" and row(bar) == (MINE, BOTH)
    bar.send(**rested.PAUSED)
    assert prop(bar, "mode") == "resting" and row(bar) == (MINE, BOTH)
    assert bar.warnings == []


def test_a_turn_somebody_else_asked_for_does_not_end_it(bar):
    # agentd says when the wheel is taken back, and it does not for an app's ask or a coding session's.
    wheel(bar)
    start(bar, 5, "[from app notes] summarise this")
    assert row(bar) == (MINE, BOTH)
    bar.send(kind="turn_end", turn=5, seconds=3, changed=False, stopped=True)
    assert row(bar) == (MINE, BOTH)


def test_the_row_keeps_nothing_awake_while_the_pill_is_idle(bar):
    # Half an hour of it costs a frame when it comes and one when it goes (docs/IDLE-COST.md).
    wheel(bar)
    bar.pump(0.6)
    assert bar.item("statusLine").findChild(QtCore.QObject, "lineTimer").property("running") is False
    frames = []
    bar.win.frameSwapped.connect(lambda: frames.append(1))
    bar.pump(1.0)
    assert frames == []


# -- agentd away --

def test_a_lost_connection_takes_the_row_and_a_new_agentd_says_it_again(bar):
    start(bar)
    wheel(bar)
    bar.click("wheelContinue")                      # and what was asked of the old one is not waited for
    bar.call("lost")
    assert row(bar) is None and prop(bar, "wheel") == {"on": False, "line": "", "host": ""}
    bar.send(type="status", busy=False, provider="claude", queue=[])
    assert row(bar) is None                         # nothing said, nothing shown
    wheel(bar)                                      # the greeting of an agentd that knows it still holds
    assert row(bar) == (MINE, BOTH)
    assert bar.warnings == []


def test_nothing_is_sent_while_agentd_is_away_and_the_pill_says_so(bar):
    wheel(bar)
    bar.pill.setProperty("connected", False)
    sent = len(bar.sent)
    for name in ("wheelContinue", "wheelDone"):
        bar.pill.setProperty("flash", "")
        bar.click(name)
        assert bar.text() == "Not connected to the agent yet." and row(bar) == (MINE, BOTH), name
    assert len(bar.sent) == sent
    bar.pill.setProperty("connected", True)
    bar.click("wheelContinue")                      # the press that went nowhere does not count as one
    assert bar.sent[-1] == CONTINUE


def test_a_click_where_the_row_was_reaches_nothing_of_it(bar):
    wheel(bar)
    places = [box(bar.item(name)).center().toPoint() for name in ("wheelContinue", "wheelDone")]
    off(bar)
    sent = len(bar.sent)
    for at in places:
        QtTest.QTest.mouseClick(bar.win, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier, at)
    bar.pump()
    assert len(bar.sent) == sent


def test_the_line_state_says_whose_the_browser_is_for_the_smoke_and_the_desktop_test(bar):
    assert base._snapshot(bar)["wheel"] is None
    wheel(bar, YOURS)
    assert base._snapshot(bar)["wheel"] == {"line": YOURS, "host": "example.com", "continuing": False}
    bar.click("wheelContinue")
    assert base._snapshot(bar)["wheel"]["continuing"] is True


# -- the look --

def test_the_only_movement_is_a_chips_edge_and_reduced_motion_has_none(bar):
    theme = bar.engine.singletonInstance("Bombadil", "Theme")
    away = QtCore.QPoint(5, 5)
    wheel(bar)
    bar.pump(0.3)
    frame, over = box(bar.item("wheelRow")), box(bar.item("wheelContinue")).center().toPoint()
    assert bar.item("wheelRow").property("opacity") == 1
    QtTest.QTest.mouseMove(bar.win, away)
    QtTest.QTest.mouseMove(bar.win, over)
    bar.pump(0.5)
    assert edge(bar, "wheelContinue") == base.THEME["accentHover"] and box(bar.item("wheelRow")) == frame
    QtTest.QTest.mouseMove(bar.win, away)
    bar.pump(0.5)
    theme.setProperty("reducedMotion", True)
    try:
        for at, colour in ((over, "accentHover"), (away, "accent")):
            QtTest.QTest.mouseMove(bar.win, at)
            assert edge(bar, "wheelContinue") == base.THEME[colour]     # there already, with no time given
        off(bar)
        assert row(bar) is None
        wheel(bar)
        assert row(bar) == (MINE, BOTH) and box(bar.item("wheelRow")) == frame
    finally:
        theme.setProperty("reducedMotion", False)
    assert bar.warnings == []


# -- the shell --

def test_shell_qml_places_the_row_over_the_pill_and_lets_clicks_reach_it_only_while_it_is_there():
    # shell.qml needs Quickshell, so it cannot load here: its few lines are read instead.
    text = (SHELL / "shell.qml").read_text()
    block = re.sub(r"//[^\n]*", "", text.split("WheelRow {", 1)[1].split("\n                }\n", 1)[0])
    assert "pill: pillState" in block and "id: wheelRow" in block and "Layout.fillWidth: false" in block
    assert "Layout.alignment: Qt.AlignHCenter" in block
    assert "Layout.maximumWidth: Math.min(Math.max(360, win.pillMax), column.width)" in block
    # Its place is in the mask, or no click would reach it; and only while it is shown, or the page under it
    # would lose the clicks there for good (a hidden item keeps its last place).
    mask = text[text.index("mask: Region {"):text.index("// The card's box is to have the keyboard")]
    assert "Region { item: wheelRow.visible ? wheelRow : null }" in mask and text.count("item: wheelRow") == 1
    # The browser is not resized, and the page does not move, when the person takes it.
    zone = text[text.index("exclusiveZone:"):text.index("mask: Region {")]
    assert "wheelRow" not in zone
    # Under everything that comes and goes, so it is not moved from under the pointer.
    order = [re.search(rf"\n\s+{name} \{{\n\s+id: ", text).start()
             for name in ("StatusLine", "SetupChips", "QueueChips", "WheelRow")]
    assert order == sorted(order) and order[-1] < text.index("// Prompt bar")
    # A session's details come and go on a hover: they float over the column and can move nothing in it.
    assert re.search(r"\n\s+SessionPeek \{\n\s+id: ", text).start() > text.index("// Prompt bar")


def test_whose_the_browser_is_cannot_be_forged_through_the_bars_ipc():
    # Any process of the person's, an agent's shell included, can call `desk inject`.
    shell = (SHELL / "shell.qml").read_text()
    inject = shell[shell.index("function inject("):]
    inject = inject[:inject.index("\n        }\n")]
    gate = inject.index('if (agentdsOnly && Quickshell.env("BOMBADIL_BAR_INJECT") !== "1") return')
    assert 'ev.type === "wheel"' in inject[:gate] and gate < inject.index("root.handle(message)")


def test_the_keyboard_goes_back_before_the_browser_comes(bar):
    """The pill can have the keyboard (a tap on Super, a click on the dot): what is typed next is for the page."""
    wheel(bar)
    bar.click("wheelLine")
    assert bar.win.property("handOffs") == 1 and bar.sent[-1] == {"type": "wheel", "op": "show"}


@pytest.mark.parametrize("dot", [True, False])
def test_the_holding_cards_browser_row_gives_the_keyboard_back_and_does_not_cover_the_page(bar, dot):
    wheel(bar, YOURS)
    if dot:
        bar.call("toggleAi")
    card = holding.card(holding.rows(browser={"line": YOURS, "host": "example.com"}))
    feed(bar, type="card", card=cards.accept(card)[0])
    bar.pump(0.4)
    bar.click_item(min(bar.items("listRow"), key=lambda it: box(it).top()))
    pressed = {"type": "card_action", "card": "holding", "action": "open", "row": "browser"}
    assert pressed in bar.sent and bar.win.property("handOffs") == 1
    assert prop(bar, "card") is None and prop(bar, "aiOpen") is False and row(bar) == (YOURS, BOTH)
    assert bar.warnings == []
