"""A charger that drops for a moment does not put a closed laptop to sleep (src/bombadil/lid_grace.py): the rule on its
own, then the program against a made-up udevadm, busctl and systemd-inhibit that are really run."""

import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import fake_sys
import pytest

from bombadil import lid_grace

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "bin" / "bombadil-lid-grace"
UNIT = ROOT / "packaging/bombadil/root/usr/lib/systemd/system/bombadil-lid-grace.service"


class Hold:
    def __init__(self, log, what):
        self.what, self.ended = {lid_grace.LID: "lid", lid_grace.SLEEP: "sleep"}[what], None
        log.append(f"take {self.what}")

    def poll(self):
        return self.ended


class World:
    def __init__(self):
        self.power, self.wanted, self.now, self.log = True, True, 1000.0, []
        self.grace = lid_grace.Grace(on_power=lambda: self.power, wanted=lambda: self.wanted,
                                     take=lambda what: Hold(self.log, what),
                                     drop=lambda hold: self.log.append(f"drop {hold.what}"),
                                     seconds=60.0, clock=lambda: self.now)


def test_the_lid_is_held_on_external_power_and_let_go_only_once_it_has_been_gone_a_minute():
    w = World()
    assert w.grace.look() is None and w.log == ["take lid"]
    w.power = False
    assert w.grace.look() == 60.0 and w.log == ["take lid", "take sleep"]
    w.now += 30
    assert w.grace.look() == 30.0 and len(w.log) == 2        # (a battery's own events do not restart the minute)
    w.now += 30
    gone = ["take lid", "take sleep", "drop sleep", "drop lid"]      # (sleep first: the lid's release sleeps at once)
    assert w.grace.look() is None and w.log == gone
    assert w.grace.look() is None and w.log == gone           # on battery nothing is taken again
    w.power = True
    w.grace.look()
    assert w.log == [*gone, "take lid"]


def test_a_charger_that_comes_back_starts_the_minute_anew():
    w = World()
    w.grace.look()
    for _ in range(5):              # a plug that blinks: never a full minute gone, so never let go
        w.power = False
        w.grace.look()
        w.now += 50
        w.power = True
        assert w.grace.look() is None
    w.log.clear()
    w.power = False
    assert w.grace.look() == 60.0 and w.log == ["take sleep"]


def test_sleep_is_held_only_while_the_power_is_gone():
    """hypridle asks every minute whether an unused computer on battery may sleep: not while a charger blinks."""
    w = World()
    w.grace.look()
    w.power = False
    w.grace.look()
    assert w.log == ["take lid", "take sleep"]
    w.power = True
    w.grace.look()
    assert w.log == ["take lid", "take sleep", "drop sleep"] and w.grace.held is not None


def test_a_start_on_battery_holds_nothing():
    w = World()
    w.power = False
    assert w.grace.look() is None and w.log == []


def test_a_plugged_in_lid_that_is_meant_to_sleep_is_not_held_off():
    w = World()
    w.wanted = False
    w.grace.look()
    assert w.log == []
    w.wanted = True
    w.grace.look()
    w.wanted = False           # chosen on the settings card, which reloads logind and so this
    assert w.grace.look() is None and w.log == ["take lid", "drop lid"]


def test_a_moment_in_which_logind_does_not_say_changes_nothing():
    w = World()
    w.wanted = None
    w.grace.look()
    assert w.log == []
    w.wanted = True
    w.grace.look()
    w.wanted, w.power = None, False
    assert w.grace.look() == 60.0 and w.log == ["take lid", "take sleep"]     # the grace runs, and the hold stays for it


def test_a_hold_that_ended_by_itself_is_taken_again():
    w = World()
    w.grace.look()
    w.grace.held.ended = 1
    w.grace.look()
    assert w.log == ["take lid", "drop lid", "take lid"]


@pytest.mark.parametrize("rules, keeps", [
    ({"HandleLidSwitchExternalPower": "ignore", "HandleLidSwitch": "suspend"}, True),
    ({"HandleLidSwitchExternalPower": "lock"}, False),      # a hold would keep logind from locking
    ({"HandleLidSwitchExternalPower": "suspend", "HandleLidSwitch": "ignore"}, False),
    ({"HandleLidSwitchExternalPower": "", "HandleLidSwitch": "ignore"}, True),     # logind then takes this one
    ({"HandleLidSwitchExternalPower": "", "HandleLidSwitch": "suspend"}, False),
    ({"HandleLidSwitchExternalPower": "ignore", "Docked": "false", "HandleLidSwitchDocked": "suspend"}, True),
    ({"HandleLidSwitchExternalPower": "ignore", "Docked": "true", "HandleLidSwitchDocked": "ignore"}, True),
    ({"HandleLidSwitchExternalPower": "ignore", "Docked": "true", "HandleLidSwitchDocked": "suspend"}, False),
    ({"HandleLidSwitchExternalPower": "ignore", "Docked": "true"}, None),
    ({}, None)])
def test_the_rule_logind_would_follow_on_a_charger_is_asked_of_it(rules, keeps):
    assert lid_grace.plugged_lid_keeps_awake(lambda name: rules.get(name, "")) is keeps


def test_only_a_computer_with_a_battery_of_its_own_is_watched(tmp_path):
    vm = fake_sys.vm(tmp_path / "vm")
    assert lid_grace.has_battery(vm.root) is False
    vm.cls("power_supply", "hidpp_battery_0", type="Battery", scope="Device", capacity=50)     # a mouse's
    assert lid_grace.has_battery(vm.root) is False
    vm.cls("power_supply", "BAT0", type="Battery", capacity=50)
    assert lid_grace.has_battery(vm.root) is True


def test_the_unit_follows_a_reload_and_a_restart_of_logind_and_is_turned_on():
    unit = UNIT.read_text()
    assert "ReloadPropagatedFrom=systemd-logind.service" in unit and "After=systemd-logind.service" in unit
    assert "PartOf=systemd-logind.service" in unit      # (a restarted logind keeps the holds it had)
    assert "ExecReload=/bin/kill -HUP $MAINPID" in unit and "ExecStart=/usr/bin/bombadil-lid-grace" in unit
    assert "PrivateNetwork" not in unit          # (udev's netlink does not reach a private network)
    listed = (ROOT / "packaging/bombadil/root/usr/share/bombadil/enable.system").read_text().split()
    assert "bombadil-lid-grace.service" in listed


# -- the program, with made-up tools -----------------------------------------------------------------------------------

def test_the_holds_name_what_logind_calls_them():
    for what in (lid_grace.LID, lid_grace.SLEEP):
        assert f"--what={what}" in lid_grace.hold_command(what) and "--mode=block" in lid_grace.hold_command(what)
    assert (lid_grace.LID, lid_grace.SLEEP) == ("handle-lid-switch", "sleep")


def test_the_screens_are_watched_as_well_as_the_power():
    assert "--subsystem-match=power_supply" in lid_grace.WATCH and "--subsystem-match=drm" in lid_grace.WATCH


INHIBIT = """#!/bin/bash
while [[ $1 == --* ]]; do [[ $1 == --what=* ]] && what=${1#--what=}; shift; done
: >"$FAKE/held/$what"
"$@"
rm -f "$FAKE/held/$what"
"""
UDEVADM = """#!/bin/bash
exec tail -n 0 -f "$FAKE/events"
"""
BUSCTL = """#!/bin/bash
cat "$FAKE/${!#}" 2>/dev/null || exit 1
"""


def until(what, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if what():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def machine(tmp_path):
    fake = tmp_path / "fake"
    (fake / "held").mkdir(parents=True)
    (fake / "events").write_text("")
    (fake / "HandleLidSwitchExternalPower").write_text('s "ignore"\n')
    tools = tmp_path / "tools"
    tools.mkdir()
    for name, body in (("systemd-inhibit", INHIBIT), ("udevadm", UDEVADM), ("busctl", BUSCTL)):
        (tools / name).write_text(body)
        (tools / name).chmod(0o755)
    laptop = fake_sys.intel(tmp_path / "laptop")
    mains = laptop.cls("power_supply", "AC", type="Mains", online=1)
    env = {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}", "FAKE": str(fake), "BOMBADIL_SYS": str(laptop.root),
           "BOMBADIL_LID_GRACE": "1.5"}
    running = []

    def start():
        p = subprocess.Popen([sys.executable, str(PROGRAM)], env=env, start_new_session=True,
                             stderr=subprocess.PIPE, text=True)
        running.append(p)
        return p

    class Machine:
        held = fake / "held" / "handle-lid-switch"
        awake = fake / "held" / "sleep"

        def plug(self, on: bool):
            (mains / "online").write_text("1\n" if on else "0\n")
            self.changed()

        def changed(self):
            with (fake / "events").open("a") as f:
                f.write("UDEV  [1.0] change   /devices/AC (power_supply)\n")

        def rule(self, value: str):
            (fake / "HandleLidSwitchExternalPower").write_text(f's "{value}"\n')

    m = Machine()
    m.start = start
    yield m
    for p in running:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.wait(5)


def test_the_program_holds_over_a_blink_and_lets_go_after_the_grace(machine):
    machine.start()
    assert until(machine.held.exists)
    time.sleep(0.5)                 # (tail has to be following before the first event)
    assert not machine.awake.exists()
    machine.plug(False)
    assert until(machine.awake.exists, 1.0)          # nothing may put it to sleep while the charger blinks
    machine.plug(True)              # back within the grace
    assert until(lambda: not machine.awake.exists(), 5)
    time.sleep(2.0)
    assert machine.held.exists()
    machine.plug(False)
    time.sleep(0.5)
    assert machine.held.exists()
    assert until(lambda: not machine.held.exists(), 5) and not machine.awake.exists()
    machine.plug(True)
    assert until(machine.held.exists)


def test_a_reload_reads_the_rule_again(machine):
    p = machine.start()
    assert until(machine.held.exists)
    machine.rule("suspend")
    p.send_signal(signal.SIGHUP)
    assert until(lambda: not machine.held.exists(), 5)
    machine.rule("ignore")
    p.send_signal(signal.SIGHUP)
    assert until(machine.held.exists)


def test_the_hold_ends_with_the_program(machine):
    p = machine.start()
    assert until(machine.held.exists)
    p.kill()                        # only the program: its hold reads the end of its input
    p.wait(5)
    assert until(lambda: not machine.held.exists(), 5)


def settling(tmp_path, body: str) -> dict:
    """An environment whose udevadm runs `body` and says what it was asked."""
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "udevadm").write_text(f'#!/bin/bash\necho "$*" >>"{tmp_path}/asked"\n{body}\n')
    (tools / "udevadm").chmod(0o755)
    return {**os.environ, "PATH": f"{tools}:{os.environ['PATH']}"}


def test_a_computer_with_no_battery_is_left_alone(tmp_path):
    vm = fake_sys.vm(tmp_path / "vm")
    env = {**settling(tmp_path, "exit 0"), "BOMBADIL_SYS": str(vm.root)}
    r = subprocess.run([sys.executable, str(PROGRAM)], env=env, capture_output=True, text=True, timeout=20, check=False)
    assert r.returncode == 0 and r.stderr == ""
    assert (tmp_path / "asked").read_text() == "settle --timeout=30\n"


def test_a_battery_that_comes_late_in_a_start_is_still_watched(tmp_path, monkeypatch):
    vm = fake_sys.vm(tmp_path / "vm")
    # the driver finishes loading while the start waits for it
    late = f'mkdir -p "{vm.root}/class/power_supply/BAT0"; echo Battery >"{vm.root}/class/power_supply/BAT0/type"'
    monkeypatch.setattr(os, "environ", {**settling(tmp_path, late), "BOMBADIL_SYS": str(vm.root)})
    monkeypatch.setattr(lid_grace, "watch", lambda grace: 7)
    assert lid_grace.main() == 7
