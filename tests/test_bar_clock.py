"""The bar's timers go by the clock, not by Qt's count of frames (bin/bombadil-shell, QSG_USE_SIMPLE_ANIMATION_DRIVER).

Qt's own driver counts each frame of an animation as one refresh of the screen. One slow frame (the bar still starting, a
screen that was off) leaves its count behind the clock, and when the last animation ends the difference is given to
every running QML Timer at once. In a VM the pill's 20 second hold on the keyboard ended 2 seconds after a tap on Super,
so the words typed next went to the window underneath. This starts a real scene with a drawing thread, as Quickshell
has, through the launcher.
"""

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6.QtQuick", exc_type=ImportError)

LAUNCHER = Path(__file__).resolve().parents[1] / "bin/bombadil-shell"

SCENE = '''
import sys, time
from PySide6 import QtCore, QtGui, QtQml, QtQuick
app = QtGui.QGuiApplication([])
engine = QtQml.QQmlApplicationEngine()
engine.loadData(b"""
import QtQuick
Window {
    id: w; visible: true; width: 100; height: 100
    property bool moving: true
    property bool hold: false
    property real began: 0
    property real took: -1
    Rectangle { width: 9; height: 9; NumberAnimation on x { to: 90; duration: 500; loops: Animation.Infinite; running: w.moving } }
    Timer { interval: 200; repeat: true; running: true }    // the bar always has a shorter one beside it
    onHoldChanged: began = Date.now()
    Timer { interval: 1500; running: w.hold; onTriggered: w.took = Date.now() - w.began }
}""")
w = engine.rootObjects()[0]
def run(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents(QtCore.QEventLoop.AllEvents, 10)
        time.sleep(0.013)      # a screen's own pace; with no screen to wait for Qt would draw as fast as it can
run(0.3)
time.sleep(1.2)                # one slow frame
run(0.2)
w.setProperty("hold", True)
run(0.2)
w.setProperty("moving", False) # the last animation ends
end = time.monotonic() + 6
while w.property("took") < 0 and time.monotonic() < end:
    run(0.05)
print(round(w.property("took")))
'''


def hold_through_the_launcher(tmp_path, **given) -> tuple[int, str]:
    """How long a timer of 1500 ms ran, in ms, in a scene the launcher started in Quickshell's place."""
    (tmp_path / "scene.py").write_text(SCENE)
    stub = tmp_path / "quickshell"
    stub.write_text(f'#!/bin/sh\necho "$QSG_USE_SIMPLE_ANIMATION_DRIVER"\nexec "{sys.executable}" "{tmp_path}/scene.py"\n')
    stub.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("QSG_", "QT_"))}
    env |= {"PATH": f"{tmp_path}{os.pathsep}{env['PATH']}", "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "rhi",
            "QSG_RHI_BACKEND": "null", "QSG_RENDER_LOOP": "threaded", **given}
    out = subprocess.run([str(LAUNCHER)], env=env, capture_output=True, text=True, timeout=60, check=True)
    driver, took = out.stdout.split()
    return int(took), driver


def test_a_timer_of_the_bar_runs_its_whole_time_after_a_slow_frame(tmp_path):
    # With Qt's own driver (QSG_USE_SIMPLE_ANIMATION_DRIVER=0) this scene gives 420 ms.
    took, driver = hold_through_the_launcher(tmp_path)
    assert driver == "1" and took >= 1400


def test_a_person_who_chose_the_driver_keeps_their_choice(tmp_path):
    assert hold_through_the_launcher(tmp_path, QSG_USE_SIMPLE_ANIMATION_DRIVER="0")[1] == "0"
