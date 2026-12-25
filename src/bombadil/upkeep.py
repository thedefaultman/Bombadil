"""What runs on a timer and is not Bombadil's own: the machine's care, and anything else.

Nothing runs unseen, so the Autopilot list ends with these. The machine's care is every timer of the system (the disk
is told what is free, old restore points go) and the few of the person's own session that came with a package; what
one does is said in plain words where we know it. Anything else is a timer or a crontab somebody made by hand, or an
installer left behind.

systemd is the only record: a paused one is a masked unit, which holds over a restart and says so itself. Holding
everything stops the system's timers without masking them, so that each comes back as it was. Over a restart they are
held by a drop-in of the package for every timer (packaging/bombadil, timer.d/50-bombadil-hold.conf): none starts
while held.json (standing.py) is there. Where that is not installed, agentd stops them again when it starts.

The system's units are changed with sudo, which the agent and Bombadil have without a password on a Bombadil machine.
"""

import json
import re
import shlex
import shutil
import subprocess
from collections.abc import Iterable
from typing import NamedTuple

from .jobs import CALL_TIMEOUT, _said, _why

# What the units of a Bombadil machine do, in a person's words.
WORDS = {
    "fstrim.timer": "Tell the disk what is free",
    "snapper-cleanup.timer": "Clear old restore points",
    "snapper-timeline.timer": "Take a restore point every hour",
    "btrfs-scrub@-.timer": "Check the disk for damage",
    "smartd.service": "Watch the health of the disks",
    "systemd-tmpfiles-clean.timer": "Clear old temporary files",
    "archlinux-keyring-wkd-sync.timer": "Keep the keys of packages fresh",
    "shadow.timer": "Check the list of users",
    "man-db.timer": "Sort the manual pages",
    "logrotate.timer": "Put old logs away",
    "bombadil-updates-check.timer": "Look for updates",
}
ALWAYS = ("smartd.service",)       # care that is a service and not a timer
_UNIT = re.compile(r"[A-Za-z0-9:_.@\\][A-Za-z0-9:_.@\\-]{0,180}\.(?:timer|service)")
_PACKAGED = ("/usr/lib/", "/lib/")
_BY_HAND = "/etc/"                 # where somebody's own units of the system are, and changed copies of a package's
_PASSING = "/run/systemd/transient/"       # made by systemd-run: stopping one is the end of it
KINDS = ("care", "sys", "unit")    # the machine's care, the system's others, the person's session


class UpkeepError(Exception):
    """A change to a unit that did not work, as one plain sentence."""


class Unit(NamedTuple):
    """One thing on a timer that is not Bombadil's."""
    id: str                      # "care:fstrim.timer", "sys:backup.timer", "unit:backup.timer" or "cron"
    title: str
    care: bool                   # came with a package, so it can be paused; else somebody's, which can be stopped
    next: float | None = None
    last: float | None = None
    paused: bool = False
    lines: int = 0               # of a crontab
    held: bool = False           # stopped for as long as everything is held


def _time(value) -> float | None:
    return value / 1e6 if isinstance(value, (int, float)) and not isinstance(value, bool) and value else None


def is_unit(uid: str) -> bool:
    """Is this the name of a row of these?"""
    return uid == "cron" or uid.startswith(tuple(f"{k}:" for k in KINDS))


def words_of(unit: str) -> str:
    """What it does, or its name with systemd's escapes read: "btrfs-scrub@mnt-my\\x2ddisk" is of "mnt-my-disk"."""
    def read(m: re.Match) -> str:                 # (a letter such as ö is two escapes)
        text = bytes.fromhex(m[0].replace("\\x", "")).decode(errors="replace")
        return "".join(c if c.isprintable() and c != "\ufffd" else "?" for c in text)
    return WORDS.get(unit) or re.sub(r"(?:\\x[0-9a-f]{2})+", read, unit.removesuffix(".timer").removesuffix(".service"))


class Upkeep:
    """`runner` is subprocess.run, or a test's stand-in."""

    def __init__(self, runner=subprocess.run, which=shutil.which):
        self._run, self._which = runner, which

    def _call(self, *argv: str) -> tuple[bool, str, str]:
        try:
            r = self._run(list(argv), capture_output=True, text=True, timeout=CALL_TIMEOUT, check=False,
                          stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as e:
            return False, "", _why(e)
        return r.returncode == 0, str(r.stdout or ""), "" if r.returncode == 0 else _said(r)

    def _json(self, *argv: str) -> list[dict]:
        _, out, _ = self._call(*argv)
        try:
            got = json.loads(out or "[]")
        except ValueError:
            return []
        return [x for x in got if isinstance(x, dict)] if isinstance(got, list) else []

    # -- reading --

    def units(self, held: Iterable[str] = ()) -> list[Unit]:
        """Blocking: asks systemd, and the crontab. What cannot be asked is left out. `held` are the system's timers
        that were stopped while everything is held: systemd does not count them any more, and they stay in the list."""
        return [*self._system(held), *self._session(), *self._cron()]

    def _system(self, held: Iterable[str] = ()) -> list[Unit]:
        masked = self._masked("systemctl", *ALWAYS)
        running, held = self._running("systemctl"), [u for u in held if _UNIT.fullmatch(u)]
        asleep = [u for u in held if u not in running and u not in masked]
        found = []
        for u, where in self._where(("systemctl",), [*running, *asleep]).items():
            care = not where.startswith((_BY_HAND, _PASSING))
            found.append(Unit(f"{'care' if care else 'sys'}:{u}", words_of(u) if care or u in WORDS else u, care,
                              *running.get(u, (None, None)), held=u in asleep))
        for name in ALWAYS:
            ok, _, _ = self._call("systemctl", "is-active", "--quiet", name)
            if ok:
                found.append(Unit(f"care:{name}", words_of(name), True))
        found += [Unit(f"care:{u}", words_of(u), True, paused=True) for u in masked]
        return sorted(found, key=lambda u: (u.title not in WORDS.values(), u.title.lower()))

    def _running(self, *systemctl: str) -> dict[str, tuple[float | None, float | None]]:
        """The timers that are on: when each is next and was last. One whose service runs at this moment has no next
        time, so the units say which there are, and the list of timers only when."""
        times = {str(r.get("unit")): (_time(r.get("next")), _time(r.get("last")))
                 for r in self._json(*systemctl, "list-timers", "--all", "-o", "json")}
        return {str(r["unit"]): times.get(str(r["unit"]), (None, None))
                for r in self._json(*systemctl, "list-units", "--type=timer", "--state=active", "-o", "json")
                if _UNIT.fullmatch(str(r.get("unit")))}

    def _show(self, systemctl: tuple[str, ...], units: list[str], *keys: str) -> dict[str, dict[str, str]]:
        """These properties of each unit, {} for one that systemd says nothing about."""
        found: dict[str, dict[str, str]] = {u: {} for u in units}
        if units:
            _, out, _ = self._call(*systemctl, "show", *(x for k in ("Id", *keys) for x in ("-p", k)), "--", *units)
            for block in out.split("\n\n"):
                got = dict(line.partition("=")[::2] for line in block.splitlines())
                if got.get("Id") in found:
                    found[got["Id"]] = got
        return found

    def _where(self, systemctl: tuple[str, ...], units: list[str]) -> dict[str, str]:
        """Where the file of each unit is, "" when it is not known."""
        return {u: got.get("FragmentPath", "") for u, got in self._show(systemctl, units, "FragmentPath").items()}

    def _masked(self, *argv: str) -> list[str]:
        """The timers (and the services named) that are paused: systemctl, its options, the services."""
        return [str(r["unit_file"]) for r in self._json(argv[0], *(a for a in argv[1:] if a.startswith("-")),
                                                        "list-unit-files", "--state=masked", "-o", "json", "*.timer",
                                                        *(a for a in argv[1:] if not a.startswith("-")))
                if _UNIT.fullmatch(str(r.get("unit_file"))) and r.get("state") == "masked"]

    def _session(self) -> list[Unit]:
        paused = [Unit(f"unit:{u}", words_of(u), True, paused=True) for u in self._masked("systemctl", "--user")]
        rows = {u: times for u, times in self._running("systemctl", "--user").items() if not u.startswith("bombadil-")}
        where = self._where(("systemctl", "--user"), list(rows))
        return [Unit(f"unit:{u}", words_of(u) if packaged else u, packaged, *times)
                for u, times in rows.items() for packaged in [where[u].startswith(_PACKAGED)]] + paused

    def _cron(self) -> list[Unit]:
        if not self._which("crontab"):
            return []
        ok, out, _ = self._call("crontab", "-l")
        lines = [x for x in out.splitlines() if x.strip() and not x.lstrip().startswith("#")
                 and not re.match(r"\s*\w+\s*=", x)] if ok else []
        return [Unit("cron", "crontab", False, lines=len(lines))] if lines else []

    def details(self, uid: str) -> str:
        """What one of them is, for the drawer: its unit files as systemd has them, or the crontab. As they are, so
        they may hold what a terminal obeys."""
        kind, _, unit = uid.partition(":")
        if kind == "cron":
            _, out, why = self._call("crontab", "-l")
            return f"crontab\n\n{out or why}\n\nIt is changed with crontab -e."
        if kind not in KINDS or not _UNIT.fullmatch(unit):
            return "That is not in Autopilot any more."
        user = ("--user",) if kind == "unit" else ()
        _, out, why = self._call("systemctl", *user, "cat", unit, unit.removesuffix(".timer") + ".service")
        return f"{words_of(unit)}\n\n{out or why}"

    # -- changing --

    def act(self, uid: str, verb: str) -> str:
        """Pause, resume or stop one of them; what was done, in a sentence. Raises UpkeepError."""
        kind, _, unit = uid.partition(":")
        if kind == "cron":
            raise UpkeepError("The crontab is changed with crontab -e.")
        if kind not in KINDS or not _UNIT.fullmatch(unit):
            raise UpkeepError("That is not in Autopilot any more.")
        title, by = words_of(unit), "systemctl --user" if kind == "unit" else "sudo systemctl"
        systemctl = ("systemctl", "--user") if kind == "unit" else ("sudo", "-n", "systemctl")
        if verb in ("pause", "resume") and kind != "sys":    # (systemd says so itself of one in the home folder)
            self._change(title, *systemctl, "mask" if verb == "pause" else "unmask",
                         *(("--now",) if verb == "pause" else ()), "--", unit)
            if verb == "resume":
                self._change(title, *systemctl, "start", "--", unit)
            return f"{'Paused' if verb == 'pause' else 'Resumed'}: {title}."
        if kind == "care" or verb != "stop":
            raise UpkeepError(f"“{title}” is the machine's own care. It can be paused." if kind == "care" else
                              f"“{title}” is not Bombadil's and can only be stopped.")
        # (One that systemd-run made has nothing to disable, and says so: stopping it is all there is.)
        ok, _, _ = self._call(*systemctl, "disable", "--", unit)
        self._change(title, *systemctl, "stop", "--", unit)
        return f"Stopped {unit}." + (f" `{by} enable --now {shlex.quote(unit)}` brings it back." if ok else "")

    def _change(self, title: str, *argv: str) -> None:
        ok, _, why = self._call(*argv)
        if not ok:
            raise UpkeepError(f"Could not change “{title}”: {why}.")

    def to_hold(self) -> list[str]:
        """The system's timers that are on and that a hold stops for a while. Not one that systemd-run made: stopping
        it is the end of it, and what it was for would never happen."""
        ok, _, why = self._call("systemctl", "list-units", "--type=timer", "--state=active", "-o", "json")
        if not ok:
            raise UpkeepError(f"Could not ask for the machine's care: {why}.")
        where = self._where(("systemctl",), list(self._running("systemctl")))
        return [u for u, path in where.items() if not path.startswith(_PASSING)]

    def hold(self, units: Iterable[str]) -> None:
        """Stop these for a while, those that are on."""
        on = self._running("systemctl")
        units = [u for u in units if u in on]
        if units:
            self._change("the machine's care", "sudo", "-n", "systemctl", "stop", "--", *units)

    def _at_start(self) -> list[str]:
        """The timers that start with the computer."""
        _, out, _ = self._call("systemctl", "show", "-p", "Wants", "--value", "timers.target")
        try:
            return [u for u in shlex.split(out) if u.endswith(".timer")]
        except ValueError:
            return []

    def release(self, units: Iterable[str] | None) -> None:
        """Start these again, and any that was switched on while everything was held: the drop-in kept it from
        starting, and systemctl does not say so. None: nobody knows which were on, so all that start with the computer.
        One that is on, or was paused or taken away meanwhile, is left as it is. systemd starts none of several when
        one of them cannot be, so then each is started by itself, and those that would not are said."""
        at_start = self._at_start()
        asked = [u for u in dict.fromkeys([*(at_start if units is None else units), *at_start]) if _UNIT.fullmatch(u)]
        state = self._show(("systemctl",), asked, "LoadState", "ActiveState", "ConditionResult",
                           "ConditionTimestampMonotonic")
        wanted = asked if units is None else {*units}

        def waits(u: str) -> bool:
            s = state[u]
            if s.get("LoadState") in ("masked", "not-found") or s.get("ActiveState") == "active":
                return False
            return u in wanted or (s.get("ConditionResult") == "no"
                                   and s.get("ConditionTimestampMonotonic", "0") not in ("", "0"))
        start, failed = ("sudo", "-n", "systemctl", "start", "--"), []
        units = [u for u in asked if waits(u)]
        if not units or self._call(*start, *units)[0]:
            return
        for u in units:
            ok, _, why = self._call(*start, u)
            if not ok:
                failed.append((u, why))
        if failed:
            raise UpkeepError(f"Could not start {', '.join(f'“{words_of(u)}”' for u, _ in failed)} again: "
                              f"{failed[0][1]}. It starts by itself when the computer does.")
