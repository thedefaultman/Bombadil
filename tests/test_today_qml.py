"""The day's card in the bar: the list face with `layout: "day"` (shell/ListFace.qml, CardHost.qml), driven by agentd's
messages in an offscreen window, as the other cards of connections are (test_connect_cards_qml.py, whose bar this uses).

The card is made by today.py and checked by cards.py, so what is drawn here is what agentd would send. Set
BOMBADIL_SCREENS=<dir> to save a picture of each state. The people, places and calendars are invented.
"""

import json
import re

import pytest
import test_connect_cards_qml
from qml_theme import THEME
from test_connect_cards_qml import SHELL, Bar, QtCore, QtGui, QtQml, flickable, list_card
from test_today import DAY, DECK, LISBON, MAYA, ONE, REVIEW, ROADMAP, at, calendar, event, whole

from bombadil import cards, holding, today


@pytest.fixture(scope="module")
def app():
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


@pytest.fixture
def bar(app, tmp_path):
    b = Bar(app, tmp_path)
    yield b
    b.win.close()
    b.engine.deleteLater()
    b.pump()


def day_card(events=MAYA, now=None, after=MAYA, calendars=None):
    made = today.day_card(events, calendars or [calendar()], DAY, at(8, 55) if now is None else now, LISBON, after=after)
    out, errors = cards.accept(made)
    assert out is not None, errors
    return out


def rows_of(bar):
    return sorted(bar.items("listRow"), key=lambda r: bar.where(r)[1])


def inside(row, name):
    """The visible items called `name` inside a row."""
    found, todo = [], [row]
    while todo:
        it = todo.pop()
        if it.objectName() == name and it.isVisible():
            found.append(it)
        todo.extend(it.childItems())
    return found


def spoken(item):
    return QtQml.QQmlProperty(item, "Accessible.name", QtQml.qmlContext(item)).read()


def colour(item, name="color"):
    return item.property(name).name()


def test_the_day_is_drawn_as_it_was_designed(bar):
    bar.card(day_card())
    bar.snap("today")
    assert bar.shown("listFace") and bar.text("cardTitle") == "Today · Tue 30 Sep" and bar.text("cardSource") == "Calendar"
    assert bar.text("cardUnder") == "From your calendar · as of 08:51" and not bar.shown("cardSay")
    assert bar.texts("rowTime") == ["10:00", "10:50", "13:00", "14:00", "15:30", "17:00"]
    assert bar.texts("rowTitle") == ["Design review", "Free until 13:00", "1:1 with Leo", "Free until 15:30",
                                     "Pricing sync", "Q4 deck to Priya"]
    assert bar.texts("rowSub") == ["Meet · Priya, Leo and 4 more", "Meet", "Room 4B and Meet · 5 people", "due · Work"]
    assert bar.text("listFoot") == "Tomorrow starts at 09:30 with Roadmap review"
    joins = sorted(bar.items("rowAction"), key=lambda b: bar.where(b)[1])
    assert [(b.property("label"), b.property("tone")) for b in joins] == [("Join", "primary"), ("Join", "quiet"), ("Join", "quiet")]
    assert not bar.shown("stateMark") and not bar.shown("stateDot") and not bar.shown("rowWhen")
    assert bar.host.property("preferredWidth") == 560
    assert bar.warnings == []


def test_the_times_line_up_under_the_title_and_each_stands_on_its_titles_line(bar):
    bar.card(day_card([*MAYA, whole(6, "Offsite"), event(7, "Study block", at(15), at(17))], at(10, 20)))
    times, titles = bar.items("rowTime"), bar.items("rowTitle")
    left = {round(bar.where(t)[0], 2) for t in times}
    assert left == {round(bar.where(bar.item("cardTitle"))[0], 2)} == {round(bar.where(bar.item("listFoot"))[0], 2)}
    assert len({round(bar.where(t)[0], 2) for t in titles}) == 1
    for row in rows_of(bar):
        [when], [title] = inside(row, "rowTime"), inside(row, "rowTitle")
        assert abs(bar.where(when)[1] + when.property("baselineOffset")
                   - bar.where(title)[1] - title.property("baselineOffset")) <= 1
        assert bar.where(when)[0] + when.width() < bar.where(title)[0] - 6       # "all day" fits beside its bar
        assert when.property("font").family() == THEME["monoFamily"]
    right = {round(bar.where(b)[0] + b.width(), 2) for b in bar.items("rowAction")}
    assert len(right) == 1 and abs(right.pop() - bar.where(bar.item("cardClose"))[0] - bar.item("cardClose").width()) <= 2


def test_what_is_due_at_midnight_is_the_last_time_of_the_day_and_as_wide_as_any_other(bar):
    report = event(6, "Lab report 3", at(0, 0, 1), due=True, calendar="Moodle")
    bar.card(day_card([*MAYA, report], at(18)))
    bar.snap("today-due-at-midnight")
    assert bar.texts("rowTime")[-1] == "24:00" and bar.texts("rowTitle")[-1] == "Lab report 3"
    assert len({round(t.width(), 2) for t in bar.items("rowTime")}) == 1
    assert colour(inside(rows_of(bar)[-1], "rowBar")[0]) == THEME["bad"]
    assert bar.warnings == []


def test_each_state_is_a_shape_and_words_and_never_only_a_colour(bar):
    clash = [event(6, "Café shift", at(17), at(20)), event(7, "Study block", at(19), at(21))]
    past = event(8, "Standup", at(9, 15), at(9, 30))
    bar.card(day_card([past, REVIEW, DECK, *clash], at(10, 20)))
    bar.snap("today-states")
    of = {inside(r, "rowTitle")[0].property("text"): r for r in rows_of(bar)}

    def look(title):
        row = of[title]
        bars = [colour(b) for b in inside(row, "rowBar")]
        marks = [(m.property("name"), colour(m)) for m in inside(row, "clashMark")]
        subs = [s.property("text") for s in inside(row, "rowSub")]
        return bars, marks, subs[0] if subs else "", colour(inside(row, "rowTitle")[0])
    assert look("Design review") == ([THEME["fg"]], [], "now, until 10:50 · Meet · Priya, Leo and 4 more", THEME["fg"])
    assert look("Q4 deck to Priya") == ([THEME["bad"]], [], "due · Work", THEME["fg"])
    triangle = [("alert-triangle", THEME["warn"])]
    assert look("Café shift") == ([], triangle, "Clash: Study block until 21:00", THEME["fg"])
    assert look("Study block") == ([], triangle, "Clash: Café shift until 20:00", THEME["fg"])
    assert look("Standup") == ([], [], "ended 09:30", THEME["muted"])
    assert look("Free until 17:00") == ([], [], "", THEME["muted"])
    times = {r: colour(inside(row, "rowTime")[0]) for r, row in of.items()}
    assert times.pop("Design review") == THEME["fg"] and set(times.values()) == {THEME["muted"]}
    # The triangle has its own room: the words begin after it, on its line.
    [mark], [sub] = inside(of["Café shift"], "clashMark"), inside(of["Café shift"], "rowSub")
    assert sub.property("leftPadding") >= mark.width() + 4 and abs(mark.y() + mark.height() / 2 - sub.height() / 2) <= 1
    assert bar.warnings == []


def test_orange_is_the_one_join_to_press_and_nothing_else_on_the_card(bar):
    standup = event(9, "Launch standup", at(10, 5), at(10, 40), call=ONE["call"], guests=5)
    bar.card(day_card([REVIEW, standup, DECK], at(10, 20)))
    bar.snap("today-two-on")
    assert len(bar.items("rowBar")) == 1 and len(bar.items("clashMark")) == 2                # (two at once are a clash)
    bar.card(day_card([REVIEW, {**standup, "free": True}, DECK], at(10, 20)))
    assert [colour(b) for b in sorted(bar.items("rowBar"), key=lambda b: bar.where(b)[1])] == [
        THEME["fg"], THEME["fg"], THEME["bad"]]
    orange, todo = [], [bar.host]
    while todo:
        it = todo.pop()
        todo.extend(it.childItems())
        edge = QtQml.QQmlProperty(it, "border.color", QtQml.qmlContext(it))
        inks = [it.property("color")]
        if edge.isValid() and QtQml.QQmlProperty(it, "border.width", QtQml.qmlContext(it)).read() > 0:
            inks.append(edge.read())
        if it.isVisible() and THEME["accent"] in [c.name() for c in inks if isinstance(c, QtGui.QColor)]:
            orange.append(it)
    [face] = orange
    assert face.objectName() == "buttonFace" and face.parentItem().property("tone") == "primary"
    assert bar.warnings == []


def test_join_asks_agentd_for_the_call_and_a_click_on_the_row_opens_the_events_page(bar):
    bar.card(day_card())
    bar.forget()
    first = rows_of(bar)[0]
    bar.click(inside(first, "rowAction")[0])
    assert bar.sent == [{"type": "card_action", "card": "list:today", "row": REVIEW["ref"], "action": "join"}]
    bar.forget()
    bar.click(inside(first, "rowTitle")[0])
    assert bar.sent == [{"type": "open", "kind": "url", "value": "https://calendar.example.com/event/1"}]
    bar.forget()
    bar.click(rows_of(bar)[1])                                    # a free stretch is not a thing to open
    assert bar.sent == []


def test_the_keyboard_goes_from_a_meeting_to_its_join_and_past_what_is_only_free(bar):
    bar.card(day_card())
    first = rows_of(bar)[0]
    first.forceActiveFocus()
    bar.forget()
    bar.key(QtCore.Qt.Key_Return)
    assert [m["type"] for m in bar.sent] == ["open"]
    bar.forget()
    bar.key(QtCore.Qt.Key_Tab)
    bar.key(QtCore.Qt.Key_Space)
    assert [(m.get("action"), m.get("row")) for m in bar.sent] == [("join", REVIEW["ref"])]
    bar.key(QtCore.Qt.Key_Tab)
    assert bar.win.activeFocusItem() == rows_of(bar)[2]           # 1:1 with Leo: the free stretch between is passed
    bar.key(QtCore.Qt.Key_Escape)
    assert bar.card_now() is None


def focus(bar):
    """What has the keyboard: the row it is in and "row", or its button's label; else the item's own name."""
    it = bar.win.activeFocusItem()
    if it is None or it.objectName() not in ("listRow", "rowAction"):
        return it.objectName() if it is not None else None
    [row] = [r for r in rows_of(bar) if it == r or it in inside(r, "rowAction")]
    return inside(row, "rowTitle")[0].property("text"), "row" if it == row else it.property("label")


def in_view(bar, it, flick):
    top = bar.where(flick)[1]
    return top - 0.5 <= bar.where(it)[1] and bar.where(it)[1] + it.height() <= top + flick.height() + 0.5


def full(now):
    """Twelve hours with a call in each: more than fit."""
    return day_card([event(20 + n, f"Hour {n}", at(8 + n), at(8 + n, 45), guests=3, call=ONE["call"])
                     for n in range(12)], now, after=[ROADMAP])


def test_the_row_the_keyboard_is_on_is_always_in_view(bar):
    bar.card(full(at(7)))
    flick = flickable(bar.item("listFace"))
    rows_of(bar)[0].forceActiveFocus()
    walked = [focus(bar)]
    for _ in range(23):
        bar.key(QtCore.Qt.Key_Tab)
        walked.append(focus(bar))
        assert in_view(bar, bar.win.activeFocusItem(), flick), walked[-1]
    bar.snap("today-keyboard-end")
    assert walked == [(f"Hour {n}", what) for n in range(12) for what in ("row", "Join")]
    assert flick.property("contentY") > 0
    for _ in range(23):
        bar.key(QtCore.Qt.Key_Backtab)
        assert in_view(bar, bar.win.activeFocusItem(), flick)
    assert focus(bar) == ("Hour 0", "row") and flick.property("contentY") == 0
    assert bar.win.property("typings") >= 47                     # moving about is no pause: the bar keeps the keyboard
    # A plain list that is longer than its card does the same.
    rows = [{**list_card()["rows"][0], "id": f"r{n}", "title": f"Row {n}"} for n in range(12)]
    bar.card(list_card(rows=rows))
    rows_of(bar)[0].forceActiveFocus()
    for _ in range(11):
        bar.key(QtCore.Qt.Key_Tab)
    assert focus(bar) == ("Row 11", "row") and in_view(bar, bar.win.activeFocusItem(), flick)
    assert bar.warnings == []


def test_what_was_due_this_morning_does_not_hold_a_long_day_at_its_top(bar):
    made = full(at(17, 10))
    quiz = {"id": "calendar:c1/00000000000000ee", "title": "Quiz 3", "sub": "was due", "when": "08:00", "state": "bad",
            "actions": [], "opens": None}
    bar.card({**made, "rows": [quiz, *made["rows"]]})
    flick = flickable(bar.item("listFace"))
    [now] = [r for r in rows_of(bar) if inside(r, "rowBar") and inside(r, "rowTitle")[0].property("text") != "Quiz 3"]
    assert flick.property("contentY") > 0 and in_view(bar, now, flick)
    bar.feed(type="card", card={"type": "list", "id": "list:today", "gone": True})
    late = {**quiz, "when": "23:00", "id": "calendar:c1/00000000000000ef"}
    over = [{**r, "state": "gone"} for r in made["rows"]]
    bar.card({**made, "rows": [*over, late]})                    # but it is where the day is, once all else is over
    assert in_view(bar, rows_of(bar)[-1], flick) and bar.warnings == []


def test_a_day_that_is_drawn_again_keeps_the_keyboard_where_it_was(bar):
    bar.card(day_card([REVIEW, ONE], at(9, 56)))
    inside(rows_of(bar)[0], "rowAction")[0].forceActiveFocus()
    bar.card(day_card([REVIEW, ONE], at(10)))                    # the meeting begins, and its row is another one
    assert "now, until 10:50" in bar.texts("rowSub")[0] and focus(bar) == ("Design review", "Join")
    bar.forget()
    bar.key(QtCore.Qt.Key_Return)
    assert [(m["action"], m["row"]) for m in bar.sent_of("card_action")] == [("join", REVIEW["ref"])]
    # One comes in above it: the same meeting has the keyboard, not the same place.
    early = event(8, "Standup", at(9), at(9, 30), call=ONE["call"])
    bar.card(day_card([early, REVIEW, ONE], at(10)))
    assert focus(bar) == ("Design review", "Join")
    # It is over and has no Join any more: its row has the keyboard, and never another meeting's Join.
    bar.card(day_card([early, REVIEW, ONE], at(10, 50)))
    assert focus(bar) == ("Design review", "row")
    bar.forget()
    bar.key(QtCore.Qt.Key_Return)
    assert bar.sent == [{"type": "open", "kind": "url", "value": REVIEW["url"]}]
    # It is gone from the calendar: Enter does nothing, and Esc still closes the card.
    bar.card(day_card([early, ONE], at(10, 50)))
    bar.forget()
    bar.key(QtCore.Qt.Key_Return)
    assert bar.sent == []
    bar.key(QtCore.Qt.Key_Escape)
    assert bar.card_now() is None and bar.warnings == []


def test_the_next_day_or_another_list_in_its_place_does_not_get_a_key_meant_for_the_one_before(bar):
    handed = 0
    rows = list_card()["rows"]
    disconnect = next(r for r in rows if r.get("actions"))
    for other in (day_card([ONE], at(9) + 86400), list_card(rows=[disconnect])):
        bar.card(day_card([REVIEW, ONE], at(9, 56)))
        inside(rows_of(bar)[0], "rowAction")[0].forceActiveFocus()
        bar.forget()
        bar.card(other)
        handed += 1
        assert bar.win.property("handOffs") == handed            # the keyboard is with the windows again
        bar.key(QtCore.Qt.Key_Return)
        assert bar.sent_of("card_action") == [] and bar.warnings == []


def test_a_day_that_is_drawn_again_does_not_take_the_keyboard_it_did_not_have(bar):
    bar.card(day_card([REVIEW, ONE], at(9, 56)))
    inside(rows_of(bar)[0], "rowAction")[0].forceActiveFocus()
    bar.item("cardClose").forceActiveFocus()
    bar.card(day_card([REVIEW, ONE], at(10)))
    assert focus(bar) == "cardClose"


def test_a_day_that_is_drawn_again_stays_where_the_person_scrolled_to(bar):
    bar.card(full(at(7)))
    flick = flickable(bar.item("listFace"))

    def where():
        return flick.property("contentY")
    # Left alone it goes on with the day.
    bar.card(full(at(10, 10)))
    ten = where()
    bar.card(full(at(11, 10)))
    eleven = where()
    [now] = [r for r in rows_of(bar) if inside(r, "rowBar")]
    assert inside(now, "rowTitle")[0].property("text") == "Hour 3" and in_view(bar, now, flick) and eleven > ten > 0
    # With the keyboard in it, it does not move under the person.
    rows_of(bar)[4].forceActiveFocus()
    bar.card(full(at(12, 10)))
    assert where() == eleven and focus(bar) == ("Hour 4", "row")
    bar.item("cardClose").forceActiveFocus()
    # Once the person has moved it, it is where they left it, however often it is drawn again.
    flick.setProperty("contentY", 40.0)
    for hour in (12, 13, 14):
        bar.card(full(at(hour, 10)))
        assert where() == 40
    # So it is with the keyboard on a row, also when agentd sends two in one breath.
    flick.setProperty("contentY", 100.0)
    rows_of(bar)[5].forceActiveFocus()
    for hour in (15, 16):
        QtCore.QMetaObject.invokeMethod(bar.win, "feed", QtCore.Q_ARG(
            "QVariant", json.dumps({"type": "card", "card": full(at(hour, 10))})))
    bar.pump()
    assert where() == 100 and focus(bar) == ("Hour 5", "row")
    # Another day, and one that was put away and comes back, start where a day starts.
    tomorrow = {**full(at(7)), "title": "Tomorrow · Wed 1 Oct"}
    bar.card(tomorrow)
    assert where() == 0
    for again, start in ((tomorrow, 0), (full(at(10, 10)), ten), (full(at(11, 10)), eleven)):
        flick.setProperty("contentY", 140.0)
        bar.feed(type="card", card={"type": "list", "id": "list:today", "gone": True})
        assert bar.card_now() is None and where() == 140
        bar.card(again)
        assert where() == start
    assert bar.warnings == []


def test_the_row_the_keyboard_is_on_stays_in_view_when_others_come_in_above_it(bar):
    def day(first):
        return day_card([event(n, f"Block {n}", at(8 + n), at(9 + n), call=ONE["call"]) for n in range(first, 12)], at(7))
    bar.card(day(4))
    flick = flickable(bar.item("listFace"))
    inside(rows_of(bar)[-1], "rowAction")[0].forceActiveFocus()
    assert flick.property("contentY") == 0
    bar.card(day(0))
    assert focus(bar) == ("Block 11", "Join") and in_view(bar, bar.win.activeFocusItem(), flick)
    assert flick.property("contentY") > 0 and bar.warnings == []


def test_a_plain_list_that_is_drawn_again_keeps_the_keyboard_and_its_place(bar):
    row = list_card()["rows"][1]
    rows = [{**row, "id": f"conn:tool:{n}", "title": f"Tool {n}"} for n in range(12)]
    bar.card(list_card(rows=rows))
    flick = flickable(bar.item("listFace"))
    inside(rows_of(bar)[11], "rowAction")[0].forceActiveFocus()
    end = flick.property("contentY")
    bar.card(list_card(rows=[{**rows[0], "sub": "Reads nothing any more.", "state": "gone"}, *rows[1:]]))
    assert focus(bar) == ("Tool 11", "Disconnect") and flick.property("contentY") == end > 0
    # The button that was pressed gave way to another, which has the keyboard now, and shows it (Pause and Resume in
    # Autopilot). A row that has none left has it itself.
    connect = {"id": "connect", "label": "Connect", "style": "quiet"}
    bar.card(list_card(rows=[*rows[:11], {**rows[11], "actions": [connect]}]))
    assert focus(bar) == ("Tool 11", "Connect")
    bar.card(list_card(rows=[*rows[:11], {**rows[11], "actions": []}]))
    assert focus(bar) == ("Tool 11", "row") and bar.warnings == []


# The pill's field and the line above the real card, with the handler for Tab as it stands in shell.qml, which needs
# Quickshell.
PILL = """
    QtObject { id: devState; objectName: "sessions"; property var sessions: []; property int nexts: 0
               function next() { nexts += 1 } }
    QtObject { id: root; objectName: "root"; property int released: 0; function release() { released += 1 } }
    QtObject { id: win; property bool talking: false }    // (the bar's own: a take is on)
    QtObject { id: cardHost; property var item: host }
    StatusLine {
        id: statusLine
        objectName: "statusLine"
        pill: pillState
        field: input
        anchors { top: input.bottom; left: parent.left; right: parent.right }
    }
    TextField {
        id: input
        objectName: "pillField"
        anchors { top: parent.top; left: parent.left; right: parent.right }
        focus: true
        %s
    }
}
"""


def tab_of_the_shell():
    """What Tab and Shift+Tab do in the pill's field."""
    source = (SHELL / "shell.qml").read_text()

    def handler(head):
        start = source.index(head)
        depth = 0
        for end in range(start, len(source)):
            depth += {"{": 1, "}": -1}.get(source[end], 0)
            if source[end] == "}" and depth == 0:
                return source[start:end + 1]
        raise AssertionError("the handler has no end")
    return "\n".join(handler(head) for head in ("Keys.onTabPressed: {", "Keys.onBacktabPressed: event => {"))


@pytest.fixture
def pilled(app, tmp_path, monkeypatch):
    whole = test_connect_cards_qml.HARNESS.rstrip().removesuffix("}") + PILL % tab_of_the_shell()
    monkeypatch.setattr(test_connect_cards_qml, "HARNESS",
                        whole.replace("import QtQuick\n", "import QtQuick\nimport QtQuick.Controls.Basic\n", 1))
    b = Bar(app, tmp_path)
    b.field = b.item("pillField")
    b.field.forceActiveFocus()
    yield b
    b.win.close()
    b.engine.deleteLater()
    b.pump()


def test_tab_in_an_empty_pill_goes_to_the_join_to_press_and_shift_tab_comes_back(pilled):
    bar, Tab, Back = pilled, QtCore.Qt.Key_Tab, QtCore.Qt.Key_Backtab
    past = event(8, "Standup", at(9, 15), at(9, 30))
    bar.card(day_card([past, REVIEW, ONE, DECK], at(10, 55)))
    bar.key(Tab)
    assert focus(bar) == ("1:1 with Leo", "Join")                # the orange one, and not the first
    bar.snap("today-tab")
    bar.key(Back)
    assert focus(bar) == "pillField"
    # Drawn again meanwhile, the way back is still one key.
    bar.key(Tab)
    bar.card(day_card([past, REVIEW, ONE, DECK], at(13)))
    assert focus(bar) == ("1:1 with Leo", "Join")
    bar.key(Back)
    assert focus(bar) == "pillField"
    # Once the person goes on in the card, Shift+Tab goes one back in the card.
    bar.key(Tab)
    bar.key(Tab)
    assert focus(bar) == ("Q4 deck to Priya", "row")
    bar.key(Back)
    bar.key(Back)
    assert focus(bar) == ("1:1 with Leo", "row")
    bar.key(Tab)
    bar.forget()
    bar.key(QtCore.Qt.Key_Return)
    assert [(m["action"], m["row"]) for m in bar.sent] == [("join", ONE["ref"])]
    assert bar.win.property("handOffs") == 1                     # the call's window can take the keyboard
    assert bar.warnings == []


def test_tab_goes_to_the_first_row_that_opens_something_when_there_is_no_join_to_press(pilled):
    bar = pilled
    past = event(8, "Standup", at(9, 15), at(9, 30))
    no_page = event(9, "Dentist", at(12), at(13), url=None)
    bar.card(day_card([past, no_page, DECK], at(10)))
    bar.key(QtCore.Qt.Key_Tab)
    assert focus(bar) == ("Q4 deck to Priya", "row")
    bar.forget()
    bar.key(QtCore.Qt.Key_Return)
    assert bar.sent == [{"type": "open", "kind": "url", "value": DECK["url"]}]
    assert bar.win.property("handOffs") == 1
    bar.field.forceActiveFocus()
    bar.card(day_card([past], at(10)))                           # all there is, over or not
    bar.key(QtCore.Qt.Key_Tab)
    assert focus(bar) == ("Standup", "row")
    # Esc on the card closes it and gives the keyboard back, as it does in the empty pill.
    bar.key(QtCore.Qt.Key_Escape)
    assert bar.card_now() is None and bar.win.property("handOffs") == 2
    # So does a card that goes on its own, which leaves nothing there to press.
    gone = {"type": "list", "id": "list:today", "gone": True}
    bar.field.forceActiveFocus()
    bar.card(day_card())
    bar.key(QtCore.Qt.Key_Tab)
    bar.feed(type="card", card=gone)
    assert bar.card_now() is None and bar.win.property("handOffs") == 3
    bar.field.forceActiveFocus()
    bar.card(day_card())
    bar.feed(type="card", card=gone)                             # (the keyboard was in the pill, and stays there)
    assert focus(bar) == "pillField" and bar.win.property("handOffs") == 3
    # Any list does the same, and a card opened from it keeps the keyboard here (it may have a box).
    bar.field.forceActiveFocus()
    bar.card(list_card())
    bar.key(QtCore.Qt.Key_Tab)
    assert focus(bar) == ("Priya Shah in #launch", "row")
    bar.forget()
    bar.key(QtCore.Qt.Key_Return)
    assert [m["action"] for m in bar.sent] == ["open"] and bar.win.property("handOffs") == 3
    assert bar.warnings == []


def holding_card():
    """What Bombadil is holding: a coding session that wants an answer (holding.py)."""
    out, errors = cards.accept(holding.card(holding.rows(
        sessions=[{"key": "fix", "title": "fix the flaky test", "sub": "Which branch?"}])))
    assert out is not None, errors
    return out


def test_enter_on_a_sessions_row_gives_its_window_the_keyboard(pilled):
    bar = pilled
    bar.card(holding_card())
    bar.key(QtCore.Qt.Key_Tab)
    assert focus(bar) == ("fix the flaky test", "row")
    bar.forget()
    bar.key(QtCore.Qt.Key_Return)
    assert bar.sent == [{"type": "card_action", "card": "holding", "action": "open", "row": "dev:fix"}]
    assert bar.win.property("handOffs") == 1 and bar.warnings == []


def test_esc_in_the_holding_cards_rows_puts_the_ai_card_away_with_it(pilled):
    bar = pilled
    bar.feed(type="status", busy=False, provider="claude", queue=[])
    QtCore.QMetaObject.invokeMethod(bar.pill, "toggleAi")
    bar.feed(type="card", card=holding_card())
    assert bar.pill.property("aiOpen") is True and bar.card_now()["id"] == "holding"
    bar.key(QtCore.Qt.Key_Tab)
    assert focus(bar) == ("fix the flaky test", "row")
    bar.key(QtCore.Qt.Key_Escape)
    assert bar.card_now() is None and bar.pill.property("aiOpen") is False
    assert bar.win.property("handOffs") == 1 and bar.warnings == []


def test_tab_in_the_pill_keeps_what_it_meant(pilled):
    bar, Tab = pilled, QtCore.Qt.Key_Tab
    bar.feed(type="entries", entries=[
        {"kind": "panel", "name": "passwords", "title": "Passwords", "words": ["passwords"]}])
    bar.key(Tab)                                                 # no card: nothing
    assert focus(bar) == "pillField" and bar.field.property("text") == ""
    bar.card(day_card())
    bar.type("pass")
    bar.key(Tab)                                                 # a name to complete
    assert focus(bar) == "pillField" and bar.field.property("text") == "passwords"
    bar.field.setProperty("text", "zzz")
    bar.key(Tab)                                                 # words, and nothing to complete
    assert focus(bar) == "pillField" and bar.field.property("text") == "zzz"
    bar.field.setProperty("text", "")
    sessions, root = (bar.win.findChild(QtCore.QObject, n) for n in ("sessions", "root"))
    sessions.setProperty("sessions", [{"key": "a"}])
    bar.key(Tab)                                                 # a coding session is on screen, and the card is nearer
    assert focus(bar) == ("Design review", "Join") and sessions.property("nexts") == 0
    bar.key(QtCore.Qt.Key_Backtab)
    bar.feed(type="card", card={"type": "list", "id": "list:today", "gone": True})
    bar.key(Tab)
    assert focus(bar) == "pillField" and sessions.property("nexts") == 1 and root.property("released") == 1
    sessions.setProperty("sessions", [])
    # A card with nothing in it to open, one that is out of sight, and one that is no list are not gone into.
    bar.card(day_card([], after=[ROADMAP]))
    bar.key(Tab)
    assert focus(bar) == "pillField"
    bar.card(day_card())
    bar.host.setProperty("suppressed", True)
    bar.key(Tab)
    assert focus(bar) == "pillField"
    bar.host.setProperty("suppressed", False)
    bar.card(test_connect_cards_qml.message_card())
    bar.key(Tab)
    assert focus(bar) == "pillField"
    bar.card(day_card())
    bar.key(Tab)
    assert focus(bar) == ("Design review", "Join") and bar.warnings == []


def test_a_calendar_with_no_time_and_a_page_to_open_is_a_row_like_the_others(bar):
    page = "https://calendar.example.com/calendar/view/day"
    made = day_card([REVIEW, DECK])
    made["rows"].append({"id": "page:calendar:c2", "title": "Outlook", "sub": "Hides its link. Open its page.",
                         "when": "", "state": "gone", "actions": [], "opens": {"kind": "url", "value": page}})
    bar.card(made)
    bar.snap("today-page")
    row = rows_of(bar)[-1]
    [title] = inside(row, "rowTitle")
    assert bar.where(title)[0] == bar.where(bar.item("cardTitle"))[0]            # it stands where the times do
    assert not inside(row, "rowTime") and not inside(row, "rowBar")
    assert spoken(row) == "Outlook, Hides its link. Open its page."
    row.forceActiveFocus()
    bar.forget()
    bar.key(QtCore.Qt.Key_Return)
    assert bar.sent == [{"type": "open", "kind": "url", "value": page}] and bar.warnings == []


def test_what_is_read_aloud_begins_with_the_time(bar):
    bar.card(day_card([REVIEW, DECK, whole(6, "Offsite")], at(10, 20)))
    assert [spoken(r) for r in rows_of(bar)] == [
        "all day, Offsite", "10:00, Design review, now, until 10:50 · Meet · Priya, Leo and 4 more",
        "17:00, Q4 deck to Priya, due · Work"]
    assert spoken(bar.item("rowAction")) == "Join Design review, 10:00"
    assert spoken(bar.host).startswith("Today · Tue 30 Sep\nFrom your calendar · as of 08:51\nall day Offsite")
    bar.card(list_card())
    assert spoken(rows_of(bar)[0]) == "Priya Shah in #launch, Can we lock the 14th?, 11:04"
    assert spoken(bar.item("rowAction")) == "Disconnect"


def test_a_full_day_starts_at_now_and_keeps_its_title_and_its_foot_in_view(bar):
    hours = [event(20 + n, f"Hour {n}", at(8 + n), at(8 + n, 45), guests=3) for n in range(12)]
    bar.card(day_card(hours, at(14, 10), after=[ROADMAP]))
    flick = flickable(bar.item("listFace"))
    bar.wait(lambda: flick.property("contentY") > 0)
    bar.snap("today-full")
    assert bar.host.property("height") <= 560 + 28 and flick.property("contentHeight") > flick.property("height")
    now = next(r for r in rows_of(bar) if inside(r, "rowBar"))
    top, foot = bar.where(flick)[1], bar.item("listFoot")
    assert top <= bar.where(now)[1] < top + flick.height() / 2                      # what is on is in the upper half
    assert top + flick.height() <= bar.where(foot)[1]
    assert bar.where(foot)[1] + foot.height() < bar.where(bar.host)[1] + bar.host.height()
    # The same day seen in the morning starts at its top.
    bar.card(day_card(hours, at(7), after=[ROADMAP]))
    bar.wait(lambda: flick.property("contentY") == 0)
    # And one that takes the place of another card starts at now too.
    bar.card(list_card())
    bar.card(day_card(hours, at(14, 10), after=[ROADMAP]))
    flick = flickable(bar.item("listFace"))
    bar.wait(lambda: flick.property("contentY") > 0)
    # A long list after it starts at its top.
    bar.card(list_card(rows=[{**list_card()["rows"][0], "id": f"r{n}"} for n in range(12)]))
    bar.wait(lambda: flick.property("contentY") == 0)
    assert bar.warnings == []


def test_a_day_with_nothing_is_one_quiet_line_under_the_title(bar):
    bar.card(day_card([], after=[ROADMAP]))
    bar.snap("today-empty")
    assert bar.texts("rowTitle") == ["Nothing on your calendar"] and not bar.shown("rowTime")
    assert bar.where(bar.item("rowTitle"))[0] == bar.where(bar.item("cardTitle"))[0]
    assert bar.shown("listFoot") and not bar.shown("rowAction")


def test_a_long_title_and_a_long_line_stay_inside_the_card_beside_the_button(bar):
    long = {**REVIEW, "title": "Quarterly business review with the whole partner team and everyone in finance and legal",
            "place": "Lisbon headquarters, floor 3, Room 4B", "answer": "waiting"}
    bar.card(day_card([long]))
    bar.snap("today-long")
    [title], [sub], [join] = bar.items("rowTitle"), bar.items("rowSub"), bar.items("rowAction")
    assert title.property("lineCount") == 1 and title.property("truncated") is True and sub.property("lineCount") <= 2
    for it in (title, sub):
        assert bar.where(it)[0] + it.width() <= bar.where(join)[0]


def test_one_face_draws_a_day_and_then_a_plain_list_as_it_always_was(bar):
    bar.card(day_card())
    bar.card(list_card())
    assert bar.host.property("preferredWidth") == 480 and bar.text("cardSource") == "Connections"
    assert len(bar.items("stateDot")) == 1 and len(bar.items("stateMark")) == 1 and bar.texts("rowWhen") == ["11:04"]
    for name in ("rowTime", "rowBar", "clashMark", "dayLine", "cardUnder", "listFoot"):
        assert not bar.shown(name), name
    assert bar.text("cardSay") == "2 unread messages, newest first."
    bar.card(list_card(foot="and 3 more in Slack"))
    assert bar.text("listFoot") == "and 3 more in Slack" and bar.shown("cardSay")
    assert bar.where(bar.item("listFoot"))[1] < bar.where(bar.item("cardSay"))[1]
    bar.card(day_card())
    assert bar.texts("rowTime")[0] == "10:00" and not bar.shown("stateDot") and not bar.shown("cardSay")
    assert bar.warnings == []


def test_the_face_has_no_timer_and_moves_nothing():
    source = (SHELL / "ListFace.qml").read_text()
    assert not re.search(r"\bTimer\b|Animation|Behavior on|Transition", source)
