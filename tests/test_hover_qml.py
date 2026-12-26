"""A hover never resizes the bar's window (docs/architecture/shell.md).

BarHeight is plain Qt Quick; shell.qml, which wraps it in a PanelWindow, needs Quickshell, so what it
says there is read as text. The parts that show things on hover are tested with their own harnesses
(test_sessions_qml, test_pill_qml, test_loop_qml), and on a real compositor by tests/desktop.
"""

import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
QtCore = pytest.importorskip("PySide6.QtCore", exc_type=ImportError)
QtGui = pytest.importorskip("PySide6.QtGui", exc_type=ImportError)
QtQml = pytest.importorskip("PySide6.QtQml", exc_type=ImportError)

SHELL = Path(__file__).resolve().parents[1] / "shell"


@pytest.fixture(scope="module")
def app():
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


@pytest.fixture
def height(app):
    engine = QtQml.QQmlEngine()
    component = QtQml.QQmlComponent(engine, QtCore.QUrl.fromLocalFile(str(SHELL / "BarHeight.qml")))
    item = component.create()
    assert item is not None, component.errorString()
    yield item
    item.deleteLater()
    engine.deleteLater()
    app.processEvents()


def test_the_window_follows_what_the_bar_needs(height):
    for wanted in (76, 320, 76):
        height.setProperty("wanted", wanted)
        assert height.property("value") == wanted


def test_the_window_gets_no_shorter_under_the_pointer(height):
    height.setProperty("wanted", 320)
    height.setProperty("holds", True)
    height.setProperty("wanted", 76)          # a line fades above what is being read
    assert height.property("value") == 320
    height.setProperty("wanted", 400)         # it may still grow: what is new must show
    assert height.property("value") == 400
    height.setProperty("wanted", 120)
    height.setProperty("holds", False)        # the pointer left: now it may
    assert height.property("value") == 120


def test_the_bars_window_keeps_room_for_what_a_hover_shows():
    shell = (SHELL / "shell.qml").read_text()
    assert "implicitHeight: barHeight.value" in shell
    assert re.search(r"BarHeight \{\s+id: barHeight\s+holds: barHover\.hovered", shell)
    wanted = shell[shell.index("wanted: Math.max("):].split("}", 1)[0]
    for room in ("win.sessionRoom", "win.turnRoom", "noticedChip.reach", "noticedCard.reach", "noticedCard.room"):
        assert room in wanted
    # What floats takes the pointer too, or moving onto it would leave the bar.
    mask = shell[shell.index("mask: Region {"):shell.index("// The card's box is to have the keyboard")]
    assert "Region { item: sessionPeek.visible ? sessionPeek : null }" in mask
    assert "Region { item: noticedCard.bridge }" in mask
