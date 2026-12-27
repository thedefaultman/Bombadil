"""A charger that drops for a moment does not put a closed laptop to sleep.

logind sleeps a closed laptop as soon as it learns that external power is gone (usr/lib/udev/rules.d/80-bombadil-lid-power.rules
has it look at once), so a loose plug or a charger that blinks ends every connection to the machine. This service
(usr/lib/systemd/system/bombadil-lid-grace.service) holds logind's handle-lid-switch inhibitor while the computer is on
external power and a plugged-in closed lid is meant to keep it awake, and lets go only when the power has been gone for
GRACE seconds. Letting go makes logind look at the lid again, so an unplugged closed laptop still goes to sleep.

The hold has to be there before the plug comes out: logind looks at a closed lid after anything it hears, and a hold
taken once the power has gone could come too late. It holds off every rule for the lid, so it is taken only while the
rule logind would follow is to ignore a closed lid.

While the power is gone it holds sleep off too. hypridle asks every minute whether an unused computer on battery may
sleep (`bombadil-sleep --due`), and a closed laptop on its charger may have been waiting at that question for hours: one
ask that fell into a blink would put it to sleep.

Nothing is polled: `udevadm monitor` says when the power supply or a screen changes, a reload says the lid's rules
changed, a restart of logind restarts this, and the only timer runs while a charger is gone. If this program ends, the
holds end with it and the lid does what logind.conf says.
"""

import os
import select
import signal
import subprocess
import sys
import time
from pathlib import Path

from . import awake

GRACE = 60.0              # how long a charger may be gone before a closed lid is looked at again
TAKE_SECONDS = 5.0        # how long the hold may take to say it holds
SETTLE_SECONDS = 30       # how long a start waits for the computer's drivers before believing it has no battery
LID, SLEEP = "handle-lid-switch", "sleep"      # what logind calls the two things held
MANAGER = ["busctl", "get-property", "org.freedesktop.login1", "/org/freedesktop/login1",
           "org.freedesktop.login1.Manager"]
# (drm: a screen that comes or goes docks or undocks the computer, which changes the lid's rule)
WATCH = ["udevadm", "monitor", "--udev", "--subsystem-match=power_supply", "--subsystem-match=drm"]


def _say(text: str) -> None:
    print(f"bombadil-lid-grace: {text}", file=sys.stderr, flush=True)


def has_battery(root: Path | None = None) -> bool:
    """Only a computer with a battery of its own can lose its charger."""
    root = root or Path(os.environ.get("BOMBADIL_SYS") or "/sys")
    try:
        supplies = list((root / "class/power_supply").iterdir())
    except OSError:
        return False
    return any(awake._value(s / "type") == "Battery" and awake._value(s / "scope") != "Device" for s in supplies)


def lid_setting(name: str) -> str:
    """One of logind's lid rules as it has it now ("" when it does not say)."""
    try:
        r = subprocess.run([*MANAGER, name], capture_output=True, text=True, timeout=5, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    words = r.stdout.split()
    return words[1].strip('"') if r.returncode == 0 and len(words) == 2 else ""


def plugged_lid_keeps_awake(read=lid_setting) -> bool | None:
    """Whether logind, as its rules are now, ignores a closed lid on external power. A person may have chosen sleep or
    lock for that lid, or for a docked one while it is docked: then nothing is held off, or logind would not do what
    they chose. None when logind does not say, so that a moment of that changes nothing."""
    rule = read("HandleLidSwitchExternalPower") or read("HandleLidSwitch")
    if rule != "ignore":
        return False if rule else None
    if read("Docked") != "true":
        return True
    docked = read("HandleLidSwitchDocked")
    return docked == "ignore" if docked else None


def hold_command(what: str) -> list[str]:
    # It runs its command once it holds, so the word means it does; the hold ends when its input closes.
    return ["systemd-inhibit", f"--what={what}", "--mode=block", "--who=Bombadil",
            "--why=A charger that drops for a moment does not put a closed laptop to sleep",
            "sh", "-c", "echo held; exec cat >/dev/null"]


def take_hold(what: str):
    """A running systemd-inhibit that holds `what`, or None when it was refused."""
    try:
        proc = subprocess.Popen(hold_command(what), stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0)
    except OSError as e:
        _say(f"cannot hold {what}: {e}")
        return None
    ready, _, _ = select.select([proc.stdout], [], [], TAKE_SECONDS)
    if ready and proc.stdout.readline().strip() == b"held":
        return proc
    _say(f"cannot hold {what}: systemd-inhibit was refused or does not answer")
    drop_hold(proc)
    return None


def drop_hold(proc) -> None:
    try:
        proc.stdin.close()
        proc.wait(timeout=TAKE_SECONDS)
    except (OSError, subprocess.TimeoutExpired):
        proc.kill()
    proc.stdout.close()


class Grace:
    """Whether to hold the lid. look() is called at every change and says when to be called again (None: at the next
    change only)."""

    def __init__(self, on_power=awake.external_power, wanted=plugged_lid_keeps_awake, take=take_hold, drop=drop_hold,
                 seconds: float = GRACE, clock=time.monotonic):
        self._on_power, self._wanted, self._take, self._drop = on_power, wanted, take, drop
        self._seconds, self._clock = seconds, clock
        self.held = None                     # the lid
        self.awake = None                    # sleep, while the power is gone
        self._gone: float | None = None      # when the power went, while the lid is held

    def look(self) -> float | None:
        if self.held is not None and self.held.poll() is not None:     # the hold's process ended by itself
            self._release()
        wanted = self._wanted()
        if wanted is False:
            self._release()
            return None
        if self._on_power():
            self._back()
            if self.held is None and wanted:
                self.held = self._take(LID)
            return None
        if self.held is None:          # on battery with nothing held: logind does what its rules say
            return None
        if self._gone is None:
            self._gone = self._clock()
            self.awake = self._take(SLEEP)
        left = self._gone + self._seconds - self._clock()
        if left > 0:
            return left
        self._release()
        return None

    def _back(self) -> None:
        """The power is here, or nothing is held any more: sleep is nobody's business of this."""
        self._gone = None
        if self.awake is not None:
            proc, self.awake = self.awake, None
            self._drop(proc)

    def _release(self) -> None:
        self._back()
        if self.held is not None:
            proc, self.held = self.held, None
            self._drop(proc)


def watch(grace: Grace) -> int:
    """Look at every change of the power supply, and at a reload, for as long as udevadm says them."""
    events = subprocess.Popen(WATCH, stdout=subprocess.PIPE, bufsize=0)
    wake, woken = os.pipe()
    os.set_blocking(woken, False)
    signal.set_wakeup_fd(woken)
    signal.signal(signal.SIGHUP, lambda *_: None)       # a reload: the signal alone wakes the wait below
    while True:
        wait = grace.look()
        ready, _, _ = select.select([events.stdout, wake], [], [], wait)
        if events.stdout in ready and not os.read(events.stdout.fileno(), 65536):
            _say("udevadm monitor ended")
            return 1            # systemd starts it again
        if wake in ready:
            os.read(wake, 512)


def settle() -> None:
    """Wait for the drivers that are still loading: some laptops' batteries come late in a start."""
    try:
        subprocess.run(["udevadm", "settle", f"--timeout={SETTLE_SECONDS}"], capture_output=True, check=False,
                       timeout=SETTLE_SECONDS + 10)
    except (OSError, subprocess.TimeoutExpired):
        pass


def main() -> int:
    if not has_battery():
        settle()
        if not has_battery():
            return 0
    try:
        seconds = float(os.environ.get("BOMBADIL_LID_GRACE") or GRACE)
    except ValueError:
        seconds = GRACE
    try:
        return watch(Grace(seconds=seconds))
    except OSError as e:
        _say(str(e))
        return 1
