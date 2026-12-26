"""The card "What you can type" in the bar: the list face with `layout: "words"` (shell/ListFace.qml, CardHost.qml),
driven by agentd's messages in an offscreen window, and what the pill does about it (shell/PillState.qml). The "?" on
the pill and the order of Esc are in shell.qml, which needs Quickshell, so those lines are read instead.

The card is made by commands.py and checked by cards.py, so what is drawn is what agentd would send. Set
BOMBADIL_SCREENS=<dir> to save a picture.
"""

import pytest
from qml_theme import THEME
from test_connect_cards_qml import SHELL, Bar, QtCore, QtGui

from bombadil import cards, commands, dev, launcher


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


@pytest.fixture
def made(home):
    card, _fills = commands.card([], dev.Dev(), live=False)
    out, errors = cards.accept(card)
    assert out is not None, errors
    return out


def show(bar, card):
    """Give the bar the card and wait until it is drawn: a hundred rows take longer than one turn of the loop."""
    bar.card(card)
    bar.wait(lambda: bar.shown("listFace") and bar.items("listRow"))


def rows_of(bar):
    return sorted(bar.items("listRow"), key=lambda r: bar.where(r)[1])


def inside(row, name):
    found, todo = [], [row]
    while todo:
        it = todo.pop()
        if it.objectName() == name and it.isVisible():
            found.append(it)
        todo.extend(it.childItems())
    return found


def test_a_word_and_what_it_does_share_a_line_with_no_mark(bar, made):
    show(bar, made)
    bar.snap("commands")
    assert bar.shown("listFace") and bar.text("cardTitle") == "What you can type"
    assert bar.host.property("preferredWidth") == 560
    assert not bar.shown("stateMark") and not bar.shown("stateDot") and not bar.shown("rowSub")
    first = rows_of(bar)[0]
    (title,), (does,) = inside(first, "rowTitle"), inside(first, "rowDoes")
    assert title.property("text") == "running" and does.property("text").startswith("Windows and programs")
    assert bar.where(does)[0] > bar.where(title)[0] + title.property("contentWidth")
    assert abs(bar.where(does)[1] - bar.where(title)[1]) < title.height()
    assert bar.texts("rowSection")[:3] == ["See what is going on", "Stop and undo", "From your phone"]
    assert bar.text("listFoot") == commands.FOOT
    assert bar.warnings == []


def test_a_terminal_command_is_in_the_terminals_type_and_cannot_be_pressed(bar, made):
    show(bar, made)
    by_title = {}
    for row in bar.items("listRow"):
        (title,) = inside(row, "rowTitle")
        by_title[title.property("text")] = (row, title)
    mono = THEME.get("monoFamily")
    row, title = by_title["bombadil doctor"]
    assert title.property("font").family() == mono and row.property("openable") is False
    row, title = by_title["running"]
    assert title.property("font").family() != mono and row.property("openable") is True


def test_a_press_asks_agentd_for_the_words(bar, made):
    show(bar, made)
    bar.click(rows_of(bar)[0])
    assert bar.win.property("sent").toVariant()[-1] == {"type": "card_action", "card": "commands", "row": "c1",
                                                        "action": "open"}


def test_typing_puts_the_card_away_and_the_question_mark_brings_and_takes_it(bar, made):
    show(bar, made)
    assert bar.pill.property("commandsUp") is True
    bar.call("closeCommands")
    assert bar.pill.property("commandsUp") is False
    assert bar.win.property("sent").toVariant()[-1] == {"type": "card_action", "card": "commands", "action": "dismiss"}
    bar.call("toggleCommands")
    assert bar.win.property("sent").toVariant()[-1] == {"type": "commands"}
    show(bar, made)
    bar.call("toggleCommands")
    assert bar.pill.property("commandsUp") is False


def test_esc_in_the_card_puts_it_away(bar, made):
    show(bar, made)
    assert bar.host.property("visible")
    QtCore.QMetaObject.invokeMethod(bar.host, "focusBox", QtCore.Qt.DirectConnection,
                                    QtCore.Q_RETURN_ARG("QVariant"))
    bar.pump()
    bar.key(QtCore.Qt.Key_Escape)
    assert bar.pill.property("commandsUp") is False


def test_tab_reaches_every_line_so_the_keyboard_can_scroll_to_the_last(bar, made):
    """What only a terminal does is at the end and cannot be pressed: it takes the keyboard anyway."""
    show(bar, made)
    rows = bar.items("listRow")
    assert rows and all(row.property("activeFocusOnTab") for row in rows)


def test_the_card_goes_with_the_agent(bar, made):
    """A new agentd does not know what the rows put in the pill, so a card left up would do nothing when pressed."""
    show(bar, made)
    bar.call("lost")
    assert bar.pill.property("commandsUp") is False


def test_closing_leaves_another_card_alone(bar, made):
    day = dict(made, id="running", source="running", title="Running")
    show(bar, day)
    before = bar.win.property("sent").toVariant()
    bar.call("closeCommands")
    assert bar.win.property("sent").toVariant() == before


def test_the_pill_knows_the_words_so_an_ask_never_waits_on_the_ai(bar, home):
    bar.send(type="entries", entries=launcher.entries([]))
    for text in ("?", "commands", "bombadil commands", "what can i type", "bombadil remote"):
        assert bar.call("exact", text) != "", text
    assert bar.call("exact", "bombadil make me an app") == ""
    # The hint says a line opens here only when Enter does that: a terminal's spelling as it is written, and no
    # question about one.
    for text in ("bombadil sign in", "bombadil-undo", "bombadil remotestatus", "bombadil remote?", "bombadil undo?"):
        assert bar.call("exact", text) == "" and launcher.match(text, []) is None, text
    for text in ("bombadil remote status?", "bombadil commands?", "Bombadil  Undo"):
        assert bar.call("exact", text) != "" and launcher.match(text, []) is not None, text
    assert bar.call("completion", "bombadil r") in ("", None)        # Tab never completes to a terminal's spelling


def test_the_bar_puts_the_card_away_when_typed_in_and_on_esc_before_it_stops_anything():
    shell = (SHELL / "shell.qml").read_text()
    button = shell.split('objectName: "commandsButton"', 1)[1].split("// A click:", 1)[0]
    assert "pillState.toggleCommands()" in button and 'input.text === ""' in button
    assert "!win.capsule" in button and 'Accessible.name: "What you can type"' in button
    # A tap reaches the pill's own handler too, which takes the keyboard (Esc and typing then work), and the card
    # takes the place of the Widgets card and a kept Noticed card, which would hide it.
    assert "gesturePolicy" not in button
    assert "deskState.closeWidgets(); loopState.closeCard()" in button
    assert 'if (text !== "") pillState.closeCommands()' in shell
    esc = shell.index("else if (pillState.commandsUp) { pillState.closeCommands(); root.release() }")
    assert shell.index("if (widgetsCard.shown)") < esc < shell.index("if (pillState.stoppable) pillState.onEsc()")
