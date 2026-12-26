"""The computer does not fall asleep under work: while a turn, a job or a coding session works, agentd holds systemd's
`sleep` inhibitor, and lets go when nothing does.

What holds what off (the other half is logind's, usr/lib/systemd/logind.conf.d/50-bombadil.conf):

- `sleep` keeps the machine from sleeping by itself (`bombadil-sleep --idle` and any program that asks nicely). It does
  not keep a closed laptop awake, and it does not stop a person: the power button and `bombadil-sleep` sleep anyway.
- `handle-lid-switch` keeps a closed lid from sleeping. It is held on external power only. Bombadil's own rule already
  says a plugged-in lid does not sleep, so this counts where a person's settings say it should: then a closed laptop
  still works to the end, and sleeps when the work does. On battery it sleeps in its bag either way, and unplugging a
  closed laptop puts it to sleep (logind looks at the lid again whenever an inhibitor goes, and at a change of power,
  usr/lib/udev/rules.d/80-bombadil-lid-power.rules).

The inhibitor is a `systemd-inhibit` that runs for as long as a pipe from agentd is open. However agentd ends, the
kernel closes the pipe, the child ends and the machine may sleep again: a crash never keeps a laptop awake in a bag.

Nothing runs at rest (docs/IDLE-COST.md): agentd calls `look()` when something may have begun or ended, and only while
the inhibitor is held is the power looked at every few seconds. On a machine without systemd-inhibit nothing happens.
"""

import asyncio
import os
import sys
import time
from pathlib import Path

POWER_POLL = 5.0          # seconds between looks at the power, while something works
TIMER_SOON = 3600         # a timer keeps the machine awake for its last hour only: nothing is at work before
TRIES = 3                 # a systemd-inhibit that is refused is not asked for ever
TAKE_SECONDS = 5.0        # how long one may need to say it holds
# Work often follows work: a waiting turn starts as one ends, a job as the turn that began it. With a closed lid a gap
# between them, however short, would put the machine to sleep.
LINGER = 2.0
SLEEP = "sleep"
SLEEP_AND_LID = "sleep:handle-lid-switch"


def _value(path: Path) -> str:
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def external_power(root: Path | None = None) -> bool:
    """Is the machine fed from outside? A machine without a battery always is. The same reading as read_power() in
    usr/bin/bombadil-sleep (tests/test_awake.py holds the two against each other)."""
    root = root or Path(os.environ.get("BOMBADIL_SYS") or "/sys")
    battery = adapter = charging = False
    try:
        supplies = sorted((root / "class/power_supply").iterdir())
    except OSError:
        supplies = []
    for supply in supplies:
        if _value(supply / "scope") == "Device":   # a mouse's battery, a phone on the cable
            continue
        kind = _value(supply / "type")
        if kind in ("Mains", "Wireless") or kind.startswith("USB"):
            adapter = True
            if _value(supply / "online") not in ("", "0"):
                return True
        elif kind == "Battery":
            battery = True
            charging = charging or _value(supply / "status") in ("Charging", "Full", "Not charging")
    # (Some machines do not list their adapter; then the battery says whether it is being fed.)
    return not battery or (charging and not adapter)


def battery_left(root: Path | None = None) -> int | None:
    """How full the batteries are together, in percent. None without one, or when none of them says."""
    root = root or Path(os.environ.get("BOMBADIL_SYS") or "/sys")
    now = full = 0.0
    levels = []
    try:
        supplies = sorted((root / "class/power_supply").iterdir())
    except OSError:
        return None
    for supply in supplies:
        if _value(supply / "type") != "Battery" or _value(supply / "scope") == "Device":
            continue
        try:
            levels.append(int(_value(supply / "capacity")))
        except ValueError:
            continue
        for kind in ("energy", "charge"):
            try:
                holds = float(_value(supply / f"{kind}_full"))
                now, full = now + float(_value(supply / f"{kind}_now")), full + holds
                break
            except ValueError:
                pass
    if not levels:
        return None
    # Two batteries of different sizes are one to the person, and to an install that has to end before both are empty.
    return round(100 * now / full) if len(levels) > 1 and full else round(sum(levels) / len(levels))


def jobs_work(rows: list[dict], now: float | None = None) -> bool:
    """Does one of these rows of the jobs table (jobs.py, `snapshot`) need the machine awake?"""
    now = time.time() if now is None else now
    return any(r["state"] == "running" and (r["kind"] != "timer" or (r["deadline"] or now) - now <= TIMER_SOON)
               for r in rows)


def sessions_work(sessions) -> bool:
    """Is a coding session (dev.py's Dev) at work? One that waits for its person, or has finished, is not."""
    with sessions.lock:
        return any(s.alive and s.state == "working" for s in sessions.sessions.values())


class Awake:
    """Holds sleep off while `busy()` is true. Everything here runs on agentd's event loop."""

    def __init__(self, busy, on: bool = True, poll: float = POWER_POLL, linger: float = LINGER):
        self._busy = busy
        self._on = on
        self._poll = poll
        self._linger = linger
        self._task: asyncio.Task | None = None
        self._changed = asyncio.Event()
        self._told = False

    def look(self) -> None:
        """Something may have begun or ended."""
        if not self._on:
            return
        if self._task is not None and not self._task.done():
            self._changed.set()
        elif self._busy():
            self._task = asyncio.create_task(self._hold())

    def close(self) -> None:
        """agentd is going: let go, and stay so, whatever still says that something changed."""
        self._on = False
        if self._task is not None:
            self._task.cancel()

    async def _hold(self) -> None:
        held, what, want, tries, due = None, "", SLEEP, 0, 0.0
        now = asyncio.get_running_loop().time
        rest = None     # when the work ended, while nothing has followed it
        try:
            while True:
                self._changed.clear()
                if self._busy():
                    rest = None
                    if now() >= due:
                        want = SLEEP_AND_LID if await asyncio.to_thread(external_power) else SLEEP
                        due = now() + self._poll
                    if (held is None or held.returncode is not None or want != what) and tries < TRIES:
                        try:
                            new = await self._take(want)
                        except FileNotFoundError:   # no systemd-inhibit here: this machine sleeps as it likes
                            self._on = False
                            return
                        except OSError:   # no memory for one more process, say: that passes
                            new = None
                        if new is None:
                            tries += 1
                        else:   # the new one holds before the old one goes: never a moment with neither
                            held, old, what = new, held, want
                            self._drop(old)
                elif rest is None:
                    rest = now()
                elif now() - rest >= self._linger:
                    return
                until = due if rest is None else rest + self._linger
                try:
                    await asyncio.wait_for(self._changed.wait(), max(0.01, until - now()))
                except TimeoutError:
                    pass
        finally:
            self._drop(held)

    async def _take(self, what: str):
        """A running systemd-inhibit that holds `what`, or None when it was refused."""
        proc = await asyncio.create_subprocess_exec(
            "systemd-inhibit", f"--what={what}", "--mode=block", "--who=Bombadil",
            "--why=A turn, a job or a coding session is working", "sh", "-c", "echo held; exec cat >/dev/null",
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            # It runs its command once it holds, so the word means it does.
            if (await asyncio.wait_for(proc.stdout.readline(), TAKE_SECONDS)).strip() == b"held":
                return proc
            why = (await asyncio.wait_for(proc.stderr.read(400), 1)).decode(errors="replace").strip()
        except TimeoutError:
            why = "systemd-inhibit does not answer"
        except BaseException:
            self._drop(proc)
            raise
        self._drop(proc)
        if not self._told:
            self._told = True
            print(f"agentd: cannot keep the machine awake while something works: {why}", file=sys.stderr, flush=True)
        return None

    @staticmethod
    def _drop(proc) -> None:
        if proc is not None:
            proc.stdin.close()   # its command reads the end of the pipe, and ends
