"""A wait that matters goes by the time and not by Qt's count of frames (shell/Wait.qml), and a window with nothing new
to show is not drawn again because something moves in another one (bin/bombadil-shell leaves Qt its own clock).

Qt's own animation driver counts each frame of an animation as one refresh of the screen. One slow frame (the bar still
starting, a screen that was off) leaves its count behind the clock, and when the last animation ends the difference is
given to every running QML Timer at once. In a VM the pill's 20 second hold on the keyboard ended 2 seconds after a tap
on Super, so the words typed next went to the window underneath. Wait looks at the time when it rings.

Qt's other driver, QSG_USE_SIMPLE_ANIMATION_DRIVER=1, goes by the clock, and the bar ran with it for a day: it asks
every window of the program for a new frame at each step of any animation, the full-screen wallpaper included, and the
VM's idle check found the bar and Hyprland at three cores with nothing on the screen (docs/IDLE-COST.md).

These start real scenes with a drawing thread, as Quickshell has, through the launcher.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtQuick", exc_type=ImportError)

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "bin/bombadil-shell"

START = f'''
import sys, time
from PySide6 import QtCore, QtGui, QtQml, QtQuick
app = QtGui.QGuiApplication([])
engine = QtQml.QQmlApplicationEngine()
def load(qml):
    engine.loadData(qml.encode(), QtCore.QUrl.fromLocalFile("{ROOT}/shell/scene.qml"))
    return engine.rootObjects()[0]
def run(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents(QtCore.QEventLoop.AllEvents, 10)
        time.sleep(0.013)      # a screen's own pace; with no screen to wait for Qt would draw as fast as it can
MOVING = "Rectangle {{ width: 9; height: 9; NumberAnimation on x {{ to: 90; duration: 500; loops: Animation.Infinite; running: w.moving }} }}"
'''

WAITS = START + '''
w = load("""
import QtQuick
Window {
    id: w; visible: true; width: 100; height: 100
    property bool moving: true
    property bool hold: false
    property int asked: 1500
    property real began: 0
    property real timer: -1
    property real wait: -1
    property int rang: 0
    """ + MOVING + """
    Timer { interval: 200; repeat: true; running: true }    // the bar always has a shorter one beside it
    onHoldChanged: began = Date.now()
    Timer { interval: w.asked; running: w.hold; onTriggered: w.timer = Date.now() - w.began }
    Wait { id: it; objectName: "wait"; wait: w.asked; running: w.hold; onOver: { w.wait = Date.now() - w.began; w.rang++ } }
}""")
def slow_frame_then_hold():
    w.setProperty("moving", True)
    run(0.3)
    time.sleep(1.2)                # one slow frame
    run(0.2)
    w.setProperty("hold", True)
    run(0.2)
    w.setProperty("moving", False) # the last animation ends
def until_it_rings(rang):
    end = time.monotonic() + 8
    while w.property("rang") < rang and time.monotonic() < end:
        run(0.05)
slow_frame_then_hold()
until_it_rings(1)
first = w.property("wait")
run(0.5)
print(round(w.property("timer")), round(first), w.property("rang"), end=" ")
# A wait that was cut short begins whole the next time, and a new length begins it again.
w.setProperty("hold", False); w.setProperty("hold", True); run(0.8); w.setProperty("hold", False); run(1.2)
print(w.property("rang"), end=" ")
slow_frame_then_hold()
run(0.6)
w.setProperty("asked", 1800)
until_it_rings(2)
print(round(w.property("wait")), w.property("rang"))
'''

WINDOWS = START + '''
w = load("""
import QtQuick
Window {
    id: w; visible: true; width: 100; height: 100
    property bool moving: true
    property int frames: 0
    property int stillFrames: 0
    onFrameSwapped: frames++
    """ + MOVING + """
    // The wallpaper: a window of its own, with nothing in it that moves.
    Window { visible: true; width: 200; height: 200; color: "green"; onFrameSwapped: w.stillFrames++ }
}""")
run(1.0)
moved, still = w.property("frames"), w.property("stillFrames")
run(1.5)
print(w.property("frames") - moved, w.property("stillFrames") - still)
'''


def through_the_launcher(tmp_path, scene: str, **given) -> tuple[str, list[int]]:
    """What the launcher says about Qt's clock, and the numbers a scene started in Quickshell's place prints."""
    (tmp_path / "scene.py").write_text(scene)
    stub = tmp_path / "quickshell"
    stub.write_text(f'#!/bin/sh\necho "driver=$QSG_USE_SIMPLE_ANIMATION_DRIVER"\nexec "{sys.executable}" "{tmp_path}/scene.py"\n')
    stub.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("QSG_", "QT_"))}
    env |= {"PATH": f"{tmp_path}{os.pathsep}{env['PATH']}", "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "rhi",
            "QSG_RHI_BACKEND": "null", "QSG_RENDER_LOOP": "threaded", **given}
    out = subprocess.run([str(LAUNCHER)], env=env, capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    driver, *numbers = out.stdout.split()
    return driver, [int(n) for n in numbers]


def test_a_wait_lasts_its_whole_time_after_a_slow_frame_and_rings_once(tmp_path):
    _, (timer, wait, rang, after_a_cut_one, longer, rang_again) = through_the_launcher(tmp_path, WAITS)
    assert timer < 1000, "a plain Timer jumps here; if it no longer does, Wait has nothing left to do"
    assert 1450 <= wait <= 2500 and rang == 1
    assert after_a_cut_one == 1
    # 800 ms into the second one the length changed: it began again, so it took both.
    assert longer >= 2400 and rang_again == 2


def test_a_still_window_is_not_drawn_again_while_another_one_moves(tmp_path):
    driver, (moving, still) = through_the_launcher(tmp_path, WINDOWS)
    assert driver == "driver=", "the launcher must leave Qt its own clock (the reason is at the top of this file)"
    assert moving > 20 and still <= 3


def test_the_other_clock_would_draw_it_with_every_step(tmp_path):
    # What the test above is for: it can see the fault.
    _, (moving, still) = through_the_launcher(tmp_path, WINDOWS, QSG_USE_SIMPLE_ANIMATION_DRIVER="1")
    assert moving > 20 and still > 20


def test_the_waits_that_matter_in_the_bar_go_by_the_time():
    shell = (ROOT / "shell/shell.qml").read_text()
    idle = shell[shell.index("give the keyboard back to the windows"):][:900]
    assert "id: idle" in idle and "wait: pillState.composing" in idle and "onOver: root.release()" in idle
    assert "Wait { id: armTimer; wait: draft.armDelay;" in (ROOT / "shell/Draft.qml").read_text()
    assert "property Wait _end: Wait {" in (ROOT / "shell/LevelState.qml").read_text()
