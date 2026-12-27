"""PillKeys: the global shortcuts that give the pill the keyboard, with Quickshell's GlobalShortcut stood in for.

Quickshell is not here (and Hyprland would be the one to fire a shortcut), so Quickshell.Hyprland is a
directory with the one type PillKeys uses, declared as Quickshell does: appid and name, and two signals
that carry nothing. The real PillKeys and PillState load as shell.qml loads them.
"""

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
QtCore = pytest.importorskip("PySide6.QtCore", exc_type=ImportError)
QtGui = pytest.importorskip("PySide6.QtGui", exc_type=ImportError)
QtQml = pytest.importorskip("PySide6.QtQml", exc_type=ImportError)

SHELL = Path(__file__).resolve().parents[1] / "shell"

GLOBAL_SHORTCUT = """
import QtQuick
QtObject {
    property string appid: "quickshell"
    property string name
    property string description
    signal pressed()
    signal released()
}
"""

HARNESS = """
import QtQuick
import "%s"

Window {
    id: w
    property bool hyprland: true
    property var summons: []
    property double now: 1000   // the time the keys go by
    property var order: []
    // What shell.qml does: summoned goes on to the screen's pill (root.summon).
    // (Not "pill": inside PillKeys { pill: ... } that name is its own property.)
    PillState { id: pillState; onSummoned: text => { w.summons = w.summons.concat([text]); w.order = w.order.concat(["pill"]) } }
    // What the bar's own checks are told first (LoopState.summonedHere), so that the keyboard has a summon to answer.
    QtObject { id: loopStandIn; function summonedHere() { w.order = w.order.concat(["told"]) } }
    Loader { id: keys; active: w.hyprland; sourceComponent: PillKeys { pill: pillState; loop: loopStandIn; clock: () => w.now } }
    // The shortcuts the bar registered, as [appid:name].
    function shortcuts() { return keys.item ? [keys.item.tap, keys.item.key, keys.item.talkKey] : [] }
    function registered() { return shortcuts().map(s => s.appid + ":" + s.name) }
    // What Hyprland does when a bind that names one fires: the edge it sends is the bind's.
    function fire(shortcut, edge) {
        for (const s of shortcuts()) if (s.appid + ":" + s.name === shortcut) s[edge]()
    }
}
"""


@pytest.fixture(scope="module")
def app():
    return QtGui.QGuiApplication.instance() or QtGui.QGuiApplication([])


class Keys:
    def __init__(self, tmp_path, hyprland=True):
        stub = tmp_path / "qml" / "Quickshell" / "Hyprland"
        stub.mkdir(parents=True)
        (stub / "qmldir").write_text("module Quickshell.Hyprland\nGlobalShortcut 1.0 GlobalShortcut.qml\n")
        (stub / "GlobalShortcut.qml").write_text(GLOBAL_SHORTCUT)
        (tmp_path / "harness.qml").write_text(HARNESS % SHELL.as_uri())
        self.engine = QtQml.QQmlApplicationEngine()
        self.engine.addImportPath(str(tmp_path / "qml"))
        self.warnings = []
        self.engine.warnings.connect(lambda ws: self.warnings.extend(w.toString() for w in ws))
        self.engine.setInitialProperties({"hyprland": hyprland})
        self.engine.load(QtCore.QUrl.fromLocalFile(str(tmp_path / "harness.qml")))
        assert self.engine.rootObjects(), self.warnings
        self.win = self.engine.rootObjects()[0]

    def call(self, name, *args):
        got = QtCore.QMetaObject.invokeMethod(
            self.win, name, QtCore.Qt.DirectConnection, QtCore.Q_RETURN_ARG("QVariant"),
            *[QtCore.Q_ARG("QVariant", a) for a in args])
        return got.toVariant() if hasattr(got, "toVariant") else got

    def fire(self, shortcut, edge):
        self.call("fire", shortcut, edge)

    @property
    def registered(self):
        return list(self.call("registered"))

    @property
    def summons(self):
        got = self.win.property("summons")
        return list(got.toVariant() if hasattr(got, "toVariant") else got)


@pytest.fixture
def keys(app, tmp_path):
    k = Keys(tmp_path)
    yield k
    assert k.warnings == []
    k.win.close()
    k.engine.deleteLater()


def test_the_bar_registers_the_shortcuts_the_binds_name(keys):
    assert sorted(keys.registered) == ["bombadil:pill-press", "bombadil:pill-release", "bombadil:talk"]


def test_a_tap_summons_the_pill_when_super_is_let_go_and_not_before(keys):
    keys.fire("bombadil:pill-release", "pressed")
    assert keys.summons == []
    keys.fire("bombadil:pill-release", "released")
    assert keys.summons == [""]


def test_alt_space_summons_the_pill_when_it_goes_down_and_not_a_second_time_when_it_comes_up(keys):
    # Hyprland sends the press, and the release of the same key after it.
    keys.fire("bombadil:pill-press", "pressed")
    keys.fire("bombadil:pill-press", "released")
    assert keys.summons == [""]


def test_the_bars_checks_hear_of_each_key_before_the_pill_is_summoned(keys):
    keys.fire("bombadil:pill-release", "released")
    keys.win.setProperty("now", keys.win.property("now") + 500)
    keys.fire("bombadil:pill-press", "pressed")
    got = keys.win.property("order")
    assert list(got.toVariant() if hasattr(got, "toVariant") else got) == ["told", "pill", "told", "pill"]


def test_each_tap_is_one_summon_the_bar_toggles(keys):
    for _ in range(3):
        keys.fire("bombadil:pill-release", "released")
        keys.win.setProperty("now", keys.win.property("now") + 500)
    assert keys.summons == ["", "", ""]


def test_taps_that_arrive_together_after_a_busy_moment_are_one_and_the_second_does_not_undo_the_first(keys):
    # What a VM showed while the bar was still starting: two taps, 3 seconds apart, reached it 21 ms apart.
    for ms in (0, 21, 25):
        keys.win.setProperty("now", 1000 + ms)
        keys.fire("bombadil:pill-release", "released")
    keys.win.setProperty("now", 1100)
    keys.fire("bombadil:pill-press", "pressed")   # (Alt+Space tried as well)
    assert keys.summons == [""]
    # The next one, once things have settled, gives the keyboard back as ever.
    keys.win.setProperty("now", 1600)
    keys.fire("bombadil:pill-release", "released")
    assert keys.summons == ["", ""]


def test_a_clock_that_was_set_back_does_not_make_the_keys_deaf(keys):
    keys.fire("bombadil:pill-release", "released")
    keys.win.setProperty("now", -5_000_000)   # the network said what time it is
    keys.fire("bombadil:pill-release", "released")
    assert keys.summons == ["", ""]


def test_there_are_no_shortcuts_where_there_is_no_hyprland(app, tmp_path):
    k = Keys(tmp_path, hyprland=False)
    try:
        assert k.registered == [] and k.warnings == []
    finally:
        k.win.close()
        k.engine.deleteLater()
