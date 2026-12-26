"""The model and effort on the AI card, in an offscreen window, and the chip that opens it.

PillState and AiCard are plain Qt Quick (the harness is test_pill_qml's). The chip is in shell.qml, which needs
Quickshell, so its few lines are read instead. Set BOMBADIL_SCREENS=<dir> to save a picture of each state.
"""

from pathlib import Path

import pytest
import test_pill_qml as base

from bombadil import models

SHELL = Path(__file__).resolve().parents[1] / "shell"
ROWS = [{"name": "claude", "title": "Claude", "state": "ready", "text": "ready", "on": True,
         "enabled": True, "current": True},
        {"name": "codex", "title": "Codex", "state": "signed_out", "text": "not signed in", "on": False,
         "enabled": False, "current": False}]


def info(**over):
    """What agentd sends as the "model" message (AgentD._model_msg)."""
    choices, efforts = models.options()
    return {"type": "model", "provider": "claude", "chosen": True, "name": "Sonnet", "effort_word": "",
            "model": "sonnet", "effort": "default", "models": choices, "efforts": efforts, "answered": "", **over}


@pytest.fixture(scope="module")
def app():
    return base.QtGui.QGuiApplication.instance() or base.QtGui.QGuiApplication([])


@pytest.fixture
def bar(app, tmp_path):
    b = base.Bar(app, tmp_path)
    b.send(type="status", busy=False, provider="claude", queue=[])
    b.send(type="entries", entries=[])
    b.send(**info())
    yield b
    b.win.close()
    b.engine.deleteLater()
    b.pump()


def prop(bar, name):
    v = bar.pill.property(name)
    return v.toVariant() if hasattr(v, "toVariant") else v


def open_card(bar, how="toggleModel", rows=ROWS):
    bar.call(how)
    bar.send(type="ai", rows=rows)
    bar.pump(0.5)


def part(bar, key, ident):
    found = bar.items(f"{key}Part-{ident}")
    assert found, f"no {ident} on the card"
    return found[0]


def test_the_chip_opens_the_card_with_the_choices_and_nothing_else(bar):
    bar.call("toggleModel")
    assert bar.sent[-1] == {"type": "ai", "op": "get"} and prop(bar, "aiOpen") is True
    assert not [m for m in bar.sent if m["type"] == "holding"]       # the stone asks for that, not the chip
    bar.send(type="ai", rows=ROWS)
    bar.pump(0.5)
    assert bar.shown("modelChoices")
    assert [part(bar, "model", m).property("current") for m in ("fable", "opus", "sonnet", "haiku")] == [
        False, False, True, False]
    assert [part(bar, "effort", e).property("current") for e in ("default", "low", "max")] == [True, False, False]
    bar.snap("model-1-card")
    bar.call("toggleModel")
    assert prop(bar, "aiOpen") is False
    assert bar.warnings == []


def test_a_press_asks_agentd_and_the_card_follows_what_it_says(bar):
    open_card(bar)
    before = len(bar.sent)
    bar.click_item(part(bar, "model", "sonnet"))                     # what is chosen already
    assert len(bar.sent) == before
    bar.click_item(part(bar, "model", "opus"))
    assert bar.sent[-1] == {"type": "model", "op": "set", "model": "opus"}
    assert part(bar, "model", "sonnet").property("current") is True  # not until agentd says so
    bar.click_item(part(bar, "effort", "high"))
    assert bar.sent[-1] == {"type": "model", "op": "set", "effort": "high"}
    bar.send(**info(model="opus", name="Opus", effort="high", effort_word="high"))
    bar.pump(0.3)
    assert part(bar, "model", "opus").property("current") and part(bar, "effort", "high").property("current")
    assert (prop(bar, "modelName"), prop(bar, "modelEffort")) == ("Opus", "high")
    bar.snap("model-2-opus-high")


def test_the_line_under_the_parts_says_what_the_chosen_model_is_for(bar):
    open_card(bar)
    assert bar.text("modelHint") == models.HINTS["sonnet"]
    bar.send(**info(model="haiku"))
    assert bar.text("modelHint") == models.HINTS["haiku"]


def test_a_card_opened_for_the_model_stays_while_a_turn_works(bar):
    bar.call("submit", "what time is it")
    assert prop(bar, "stoppable") is True
    open_card(bar)
    assert prop(bar, "aiOpen") is True and prop(bar, "modelCardUp") is True and bar.shown("modelChoices")
    assert "keeps what it started with" in bar.text("modelNote")
    bar.send(kind="turn_start", turn=1, prompt="what time is it")
    assert prop(bar, "aiOpen") is True
    bar.click_item(part(bar, "model", "opus"))
    assert bar.sent[-1] == {"type": "model", "op": "set", "model": "opus"}
    bar.snap("model-3-during-a-turn")


def test_a_card_opened_by_the_stone_still_goes_when_a_turn_starts(bar):
    open_card(bar, "toggleAi")
    assert prop(bar, "modelCardUp") is False
    bar.call("submit", "what time is it")
    assert prop(bar, "aiOpen") is False


def test_the_word_model_puts_the_card_up_and_asks_for_the_keyboard(bar):
    asked = []
    bar.pill.modelRequested.connect(lambda: asked.append(True))
    bar.send(**info(open=True))
    bar.send(type="ai", rows=ROWS)
    bar.pump(0.5)
    assert asked == [True] and prop(bar, "modelCardUp") is True and bar.shown("modelChoices")


def test_the_last_answer_is_named_when_nothing_runs(bar):
    bar.send(**info(answered="Sonnet 5.6"))
    open_card(bar)
    assert bar.text("modelNote") == "The last answer came from Sonnet 5.6."


def test_codex_has_no_model_or_effort_to_choose(bar):
    bar.send(**info(provider="codex", name="Codex", model="", effort="", models=[], efforts=[]))
    open_card(bar)
    assert bar.shown("aiCard") and not bar.shown("modelChoices")
    assert prop(bar, "modelName") == "Codex"


def test_a_refused_choice_is_said(bar):
    bar.send(**info(reply=True, ok=False, text="I don't know that model or effort."))
    assert prop(bar, "flash") == "I don't know that model or effort."


def test_offline_the_chip_and_the_parts_send_nothing(bar):
    open_card(bar)
    bar.call("lost")
    before = len(bar.sent)
    bar.call("toggleModel")
    bar.call("choose", "model", "opus")
    assert len(bar.sent) == before and prop(bar, "aiOpen") is False


def test_shell_qml_wires_the_chip_and_puts_the_model_card_away_before_it_stops_a_turn():
    text = (SHELL / "shell.qml").read_text()
    chip = text.split("ModelChip {", 1)[1].split("}", 1)[0]
    assert "pill: pillState" in chip and "!win.capsule" in chip and 'pillState.modelName !== ""' in chip
    assert 'launcherHint.target === ""' in chip                     # never beside the "↵ …" hint
    assert "onTapped: chip.pill.toggleModel()" in (SHELL / "ModelChip.qml").read_text()
    esc = text.index("if (pillState.modelCardUp) { pillState.closeAi()")
    assert text.index("if (widgetsCard.shown)") < esc < text.index("if (pillState.stoppable) pillState.onEsc()")
    wired = text.split("function onModelRequested()", 1)[1].split("}", 1)[0]
    assert "root.takeKeyboard()" in wired


CHIP = """
import QtQuick
import QtQuick.Window
import Bombadil as Kit
import "%s"

Window {
    id: win
    width: 320; height: 60; visible: true
    color: Kit.Theme.glassPill
    property var sent: []
    PillState { id: pill; objectName: "pill"; connected: true; onOutgoing: msg => win.sent = win.sent.concat([msg]) }
    ModelChip { anchors.centerIn: parent; pill: pill; wide: %s }
}
"""


@pytest.mark.parametrize("wide, said", [("true", "Opus · x-high"), ("false", "Opus")])
def test_the_chip_names_the_model_and_the_effort_where_there_is_room(app, tmp_path, wide, said):
    qml = tmp_path / "chip.qml"
    qml.write_text(CHIP % (SHELL.as_uri(), wide))
    engine = base.QtQml.QQmlApplicationEngine()
    engine.load(base.QtCore.QUrl.fromLocalFile(str(qml)))
    win = engine.rootObjects()[0]
    pill = win.findChild(base.QtCore.QObject, "pill")
    base.QtCore.QMetaObject.invokeMethod(pill, "handle", base.QtCore.Q_ARG(
        "QVariant", info(model="opus", name="Opus", effort="xhigh", effort_word="x-high")))
    app.processEvents()
    chip = next(i for i in win.contentItem().childItems() if i.objectName() == "modelChip")
    assert chip.property("text") == said
    win.close()
    engine.deleteLater()
    app.processEvents()
