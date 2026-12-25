"""What the machine does on its own: promises, watchers and routines, each one a systemd user unit.

A promise ("tell me when the ISO is done", "remind me at five") speaks once and is gone. A watcher ("tell me
whenever a PDF lands in Downloads") stays and speaks each time. A routine ("every night, clear old installers out of
Downloads") does something at its time; agentd runs it as a turn (routines.py). All are plain unit files in the person's own
~/.config/systemd/user, so systemd runs them, they are there after a restart, and nothing in Bombadil has to
stay awake for them:

    bombadil-<kind>-<slug>.service     what happens: the check, then `bombadil autopilot fire <kind>-<slug>`
    bombadil-<kind>-<slug>.timer       when: at a time, or every so often
    bombadil-<kind>-<slug>.path        when: something changes in a folder, or a file does

The unit files are the registry. The [X-Bombadil] section of the .service holds the words a person reads (systemd
ignores X- sections), so there is no second list to disagree with what really runs. Beside them, one folder per
item in ~/.local/state/bombadil/standing/ keeps what the units themselves cannot:

    check        the script that looks (none for a plain time)
    work/        where it runs, so that a file it writes there is never taken for one of these
    was, said    what it found the last time, so a watcher speaks when something becomes so and not all the time
    fails        how often in a row the check could not look, and since when; `broken` when the user is to be told
    looked       when the last look was that could (its time), for the ones that look seldom
    due          it has come true and agentd has not read it yet
    run          the command that starts when it comes true, exactly as it was given; for a routine, what it does
    asked        (a routine) somebody asked for it now, so it does not wait until the person is away
    paused       the person paused it
    half         its units are being written and systemd has not taken them yet: `schedule` hands them on again
    last.json    when it last spoke; for a routine, how its last run went and how many in a row have failed

A check is a script and never the AI. `bin/bombadil-check` runs it as the unit's ExecCondition, so a check that
finds nothing costs one small process. When it finds something it leaves `due` in the folder, and ExecStart wakes
agentd, which reads the folders once more whenever it starts: what came true while agentd was not there is said
when it is.

This module makes, reads and removes these files, and knows what a row means. autopilot.py says the lines and
draws the list; agentd carries the messages. Every method takes the lock, since agentd calls them from worker
threads. A slug is made here from the title and checked before any path or unit name is built from it, and
nothing a person or a page wrote reaches a unit file except on one line of its own with its escapes in it.
"""

import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import zlib
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import NamedTuple

from . import paths, plaintext
from .jobs import CALL_TIMEOUT, _said, _why, span

KINDS = ("promise", "watch")
SECTION = "X-Bombadil"
ROUTINE = "routine"
_NAME_RE = re.compile(r"(?:promise|watch|routine)-[a-z0-9]+(?:-[a-z0-9]+)*")
_SLUG_RE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")

MAX_ITEMS = 50               # kept at once; more is a runaway loop, not a passenger's list
MAX_SLUG = 40
MAX_TITLE = 80
MAX_SAY = 160                # with the words around it, a line still fits a notice
MAX_WORDS = 400
MAX_SCRIPT = 20_000
MAX_OUT = 64_000             # of what a check printed (bin/bombadil-check cuts it there, at the start of a line)
MIN_EVERY, MAX_EVERY = 15, 7 * 24 * 3600
EVERY = {"promise": 60, "watch": 300}      # seconds between two looks when nobody said
PATH_EVERY = 600             # a path is also looked at this often, for what its watch could not see (a share)
SELDOM = 4 * 3600            # a look as seldom as this goes by the wall clock: a laptop sleeps, and `every` would too
HALF_HOUR = 1800             # bombadil-check --every looks this much early, so an hourly tick is not just too soon
FARTHEST = 2 * 366 * 24 * 3600             # a promise for a time further off than this is a mistake
LATE = 120.0                 # seconds after its time that a promise says it is late
OWN_LATE = 600.0             # a watcher of Bombadil's own that does not want missed times: older than this is missed
OVER = "That turn is over, so nothing was kept."
GIVE_UP = 2                  # runs of a routine that fail in a row before it is paused and the person is told
GAP, GAP_AI = 900.0, 3600.0  # seconds between two runs of a routine, at the least; and of one that asks the AI
MAX_TIMES = 64               # times a watcher of Bombadil's own may hold; the nearest are kept
FIRST_LOOK = 45.0            # seconds the first look may take (the check itself gets 30, see bin/bombadil-check)
KEEP_LINES = 7 * 24 * 3600.0               # a line nobody has seen is said again for this long
_TRIGGERS = ("timer", "path")


class StandingError(Exception):
    """Something asked of the registry that cannot be done, said as one plain sentence."""


# -- words --

def clean(text, limit: int) -> str:
    """One line of printable text, as it is shown and as it is written into a unit file."""
    s = plaintext.strip(" ".join(str(text if text is not None else "").split()))
    return "".join(c for c in s if c.isprintable())[:limit].strip()


def clean_text(text) -> str:
    """What the AI is asked, as it was written: lines stay, and nothing that cannot be seen."""
    s = str(text if text is not None else "").replace("\r\n", "\n").strip()
    return "\n".join(plaintext.strip(line.expandtabs(4)).rstrip() for line in s.split("\n"))


def clock(epoch: float, now: float) -> str:
    """A time as the pill says it: "17:00" today, "Tue 17:00" within a week, "3 Jan 17:00" beyond."""
    _zone()
    then, today = datetime.fromtimestamp(epoch), datetime.fromtimestamp(now)
    days = abs((then.date() - today.date()).days)
    if days == 0:
        return f"{then:%H:%M}"
    return f"{then:%a %H:%M}" if days < 7 else f"{then.day} {then:%b %H:%M}"


def _zone():
    """Follow a time zone that was set while agentd runs: the C library reads it once, and "at five" is five here."""
    if hasattr(time, "tzset"):
        time.tzset()


def slug_of(title: str) -> str:
    """The title as part of a unit's name: "The ISO is done" becomes "the-iso-is-done"."""
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain)[:MAX_SLUG].strip("-") or "item"


def parse_at(text, now: float) -> float:
    """When, from what the agent wrote: "17:00" (the next one), "2026-12-31 09:00" (this machine's time; an
    offset is honoured), or "+90m", "+2h", "+3d" from now. Raises StandingError for anything else and for a time
    that is past."""
    _zone()
    s = " ".join(str(text if text is not None else "").split())
    m = re.fullmatch(r"\+\s?(\d{1,6})\s?([smhd])\w*", s)
    if m:
        t = now + int(m[1]) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[m[2]]
    elif m := re.fullmatch(r"(\d{1,2}):(\d{2})", s):
        if int(m[1]) > 23 or int(m[2]) > 59:
            raise StandingError(f"{s} is not a time of day.")
        then = datetime.fromtimestamp(now).replace(hour=int(m[1]), minute=int(m[2]), second=0, microsecond=0)
        t = then.timestamp()
        if t <= now:
            t = (then + timedelta(days=1)).timestamp()
    else:
        try:
            t = datetime.fromisoformat(s).timestamp()
        except (ValueError, OverflowError, OSError):
            raise StandingError(f"I cannot read the time {s[:40]!r}. Write it as 17:00, 2026-12-31 09:00 or "
                                "+90m.") from None
    if t <= now:
        raise StandingError(f"{clock(t, now)} is already past; it is {clock(now, now)} now.")
    if t - now > FARTHEST:
        raise StandingError("That is more than two years away.")
    return float(int(t))


_DAYS = {"Mon": "Monday", "Tue": "Tuesday", "Wed": "Wednesday", "Thu": "Thursday", "Fri": "Friday",
         "Sat": "Saturday", "Sun": "Sunday"}


def _nth(n: int) -> str:
    return f"{n}{'th' if 10 < n % 100 < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def _listed(words: list[str]) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def in_words(when: str) -> str:
    """A calendar time, as systemd writes it, in the list's words: "Mon..Fri *-*-* 09:00:00" is "on weekdays at 09:00".
    What has no plain words is shown as it is written."""
    if re.fullmatch(r"\*-\*-\* \*:\d\d:00", when):
        return "every hour"
    m = re.fullmatch(r"(?:([A-Za-z,.]+) )?\*-\*-(\*|\d\d) (\d\d(?:,\d\d)*):(\d\d):00( [\w/+-]+)?", when)
    days = m and (m[1] or "").split(",")
    if not m or (m[1] and (m[2] != "*" or not all(d in _DAYS or d == "Mon..Fri" for d in days))):
        return f"on its schedule ({when})"
    hours = m[3].split(",")
    at = f"at {_listed([f'{h}:{m[4]}' for h in hours])}" + (m[5] or "")
    if m[2] != "*":
        return f"on the {_nth(int(m[2]))} of each month {at}"
    if m[1] == "Mon..Fri":
        return f"on weekdays {at}"
    if m[1] == "Sat,Sun":
        return f"on weekends {at}"
    if m[1]:
        return f"every {_listed([_DAYS.get(d, 'weekday') for d in days])} {at}"
    if len(hours) > 1:
        return f"every day {at}"
    h = int(hours[0])
    return f"every {'night' if h >= 21 or h < 5 else 'morning' if h < 11 else 'day'} {at}"


def names_line(lines: list[str]) -> str:
    """New files as words: "a.pdf", "a.pdf and b.pdf", "a.pdf and 3 more"."""
    names = [x.rstrip("/").rsplit("/", 1)[-1] for x in lines]
    if len(names) <= 2:
        return " and ".join(names)
    return f"{names[0]} and {len(names) - 1} more"


def how(item: "Item") -> str:
    """How an item looks, in the list's words: "looks every 5 min, no AI"."""
    if item.own:
        return item.note
    if item.kind == ROUTINE:
        return in_words(item.when) + (", asks the AI each time" if item.model else ", no AI") \
            + ("" if item.exact else ", while you are away")
    if item.due is not None:
        return "tells you once" + (" and runs a command" if item.run else "") + ", no AI"
    looks = f"looks {when_path(item.path)}" if item.path else f"looks every {span(item.every or 0)}"
    then = ["tells you once"] if item.kind == "promise" else []
    if item.run:
        then.append("runs a command")
    return looks + (" and " + " and ".join(then) if then else "") + ", no AI"


def when_path(path: str) -> str:
    """The moment a path is about, in words: "when Downloads changes", "for *.pdf in Downloads"."""
    parent, _, last = path.rstrip("/").rpartition("/")
    if is_pattern(last):
        return f"for {last} in {parent.rsplit('/', 1)[-1] or '/'}"
    return f"when {last or '/'} changes"


def is_pattern(name: str) -> bool:
    return "*" in name or "?" in name


# -- unit files --

def _esc(value) -> str:
    """A value for the [X-Bombadil] section: one line, and no backslash, which would join it to the next."""
    return str(value).replace("\\", "\\x5c")


def _unesc(value: str) -> str:
    return value.replace("\\x5c", "\\")


def _arg(value) -> str:
    """One argument of a unit's command line: quoted, with systemd's % and $ meaning themselves."""
    s = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("%", "%%").replace("$", "$$")
    return f'"{s}"'


def _section(text: str, name: str = SECTION) -> dict[str, list[str]]:
    """The keys of one section, each with all its values, in order."""
    found: dict[str, list[str]] = {}
    here = False
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("["):
            here = line == f"[{name}]"
        elif here and line and line[0] not in "#;":
            key, eq, value = line.partition("=")
            if eq:
                found.setdefault(key.strip(), []).append(value.strip())
    return found


@dataclass(frozen=True)
class Item:
    kind: str                    # promise, watch or routine
    slug: str
    title: str                   # what the list calls it: "The ISO is done"
    say: str = ""                # what the pill says; {out} is what the check printed
    words: str = ""              # what the person typed when it was made
    turn: int | None = None      # the turn that made it
    made: float = 0.0
    due: float | None = None     # a promise for a time: that time
    every: int | None = None     # seconds between two looks
    path: str = ""               # the folder, the files (~/Downloads/*.pdf) or the file whose changes start a look
    checked: bool = False        # a script decides; else the time alone does
    script: bool = False         # the agent wrote that script (else it is ours, for a path)
    run: str = ""                # a command started as a background job when it comes true, as it was given; for a
    #                              routine, the command it is, or what the AI is asked when it has a `model`
    when: str = ""               # a routine's calendar time, as systemd writes it
    model: bool = False          # a routine that asks the AI each time
    exact: bool = False          # a routine whose hour the person named: it does not wait until they are away
    tell: bool = False           # a routine whose answer the person wants to hear
    own: bool = False            # ships with Bombadil: it has a function in agentd, no words, and no Stop
    note: str = ""               # an own watcher's one line about itself
    late: bool = True            # a time missed while the machine was off still counts
    times: tuple[float, ...] = ()            # an own watcher's times
    paused: bool = False
    spoke: float | None = None   # when it last spoke
    failing: float | None = None             # the check has not managed a look since then
    ok: bool | None = None       # how a routine's last run went; None when it was stopped, or has not run
    result: str = ""             # what it said at the end
    fails: int = 0               # runs of a routine that failed in a row
    waits: bool = False          # a routine whose time has come and that has not run yet
    unfinished: bool = False     # a routine whose last run has not said how it went: running, or cut off

    @property
    def name(self) -> str:
        return f"{self.kind}-{self.slug}"


class Added(NamedTuple):
    """What `add` did: the item, or None when a promise was already true and there is nothing to wait for."""
    item: Item | None
    already: bool = False        # it is so right now
    out: str = ""                # what the check printed when it was


class Run(NamedTuple):
    """A routine's run that has begun, with what it takes to make it due again as it was."""
    since: float                 # when it became due
    asked: bool                  # somebody asked for it
    item: Item                   # as it was before


@dataclass(frozen=True)
class Firing:
    """An item that has come true: what to say about it."""
    item: Item
    at: float                    # when it came true
    out: str = ""                # what the check printed
    broken: str | None = None    # the check could not look any more: its last complaint
    times: tuple[float, ...] = ()            # an own watcher's times that have come

    def words(self) -> str:
        """What to say, with what was found in it."""
        lines = self.found()
        found = (names_line(lines) if self.item.path and not self.item.script else lines[-1]) if lines else ""
        return clean(self.item.say.replace("{out}", clean(found, 100)) if self.item.say else self.item.title, MAX_SAY)

    def found(self) -> list[str]:
        return [x.strip() for x in self.out.splitlines() if x.strip()]

    def opens(self) -> str:
        """The file or folder the line is about, for its Open: "" when a script found it."""
        found = self.found()
        if not found or not self.item.path or self.item.script:
            return ""
        return found[0] if len(found) == 1 else os.path.dirname(found[0])

    def line(self, now: float) -> str:
        """The one line, as it is said when nothing of this item waits already."""
        return Line(self.words(), self.at, self.item.due).said(now)


@dataclass(frozen=True)
class Line:
    """What an item said, until the person puts it away. The words that place it in time are made when it is said, as
    it may be said again days later: "17:00" read on Friday is not Tuesday's."""
    text: str
    at: float                    # when it came true, the last time
    due: float | None = None     # the time the person named
    opens: str = ""              # a file or a folder the line is about
    first: float | None = None   # when it first spoke, of those that nobody has put away
    times: int = 1               # how often it has spoken since then
    failed: bool = False         # a routine that was paused because it failed twice

    def said(self, now: float) -> str:
        if self.due is not None and self.at - self.due > LATE:
            return f"Late, this was for {clock(self.due, now)}: {self.text}"
        if self.times > 1:
            return f"{self.text.rstrip('.')} · {self.times} times since {clock(self.first or self.at, now)}"
        if now - self.at > LATE:
            return f"From {clock(self.due or self.at, now)}: {self.text}"
        return self.text


# -- the check for a path --
# Ours, so "tell me when a PDF lands in Downloads" needs no script from the agent. Each prints the full path of what it
# found, one a line, and leaves what it has seen in .seen-next, which bin/bombadil-check keeps once the user is as good
# as told. A file still being written is not there yet: something was written a moment ago, or, for up to a minute after
# that, a program of the person's has it open to write (a download that stalls). `.again` then asks bombadil-check for
# another look soon.

_WRITTEN = """
writing() { find /proc/[0-9]*/fd -maxdepth 1 -type l -perm -200 -lname '/*' -printf '%l\\n' 2>/dev/null; }
fresh() {
    local changed written age
    read -r changed written < <(stat -c '%Z %Y' -- "$1" 2>/dev/null) || return 1
    # A date that came with the file can be anything, one ahead of the clock too: the earlier of the two counts.
    [ "$written" -lt "$changed" ] || written=$changed
    age=$(($(date +%s) - written))
    [ $age -gt -120 ] && [ $age -lt 60 ] || return 1
    [ $age -ge 2 ] || return 0
    [ -n "${open+x}" ] || open=$(writing)
    [[ $'\\n'$open$'\\n' == *$'\\n'"$(realpath -- "$1")"$'\\n'* ]]
}
"""

_LAND = """#!/bin/bash
# What is new in a folder, since the last look. Written by Bombadil.
export LC_ALL=C
shopt -s nocasematch
folder=@FOLDER@
files=@FILES@
ls -U -- "$folder/" > /dev/null 2>&1 || exit 1       # it is gone, or its disk does not answer
list() (
    cd -- "$folder" 2>/dev/null || exit 0
    [ "$(stat -c %d .)" = "$(stat -c %d ..)" ] || echo /      # a disk or a share is mounted there
    for f in *; do
        case $f in *$'\\n'* | *.part | *.crdownload | *.download | *.tmp | *.partial) continue ;; esac
        # shellcheck disable=SC2053  # a pattern on purpose
        [[ $f == $files ]] && [ -e "$f" ] && printf '%s\\n' "$f"
    done
    exit 0
)@WRITTEN@
list | sort > .now
if [ ! -e seen ]; then mv -f .now .seen-next; exit 1; fi
if [ "$(grep -cx / seen)" != "$(grep -cx / .now)" ]; then
    # A disk that went leaves an empty folder, and one that came brings what it had: neither makes a file new.
    [ -s .now ] || exit 1
    if grep -qx / .now; then mv -f .now .seen-next; exit 1; fi
fi
comm -12 seen .now > .seen-next
found=1 size=0 waits=0
for _ in 1 2 3; do
    left=
    while IFS= read -r f; do
        if [ "$f" = / ]; then rm -f .seen-next; exit 1; fi      # the disk came while we looked
        while fresh "$folder/$f" && [ $waits -lt 8 ]; do sleep 1; waits=$((waits + 1)); unset open; done
        if fresh "$folder/$f"; then left=1; continue; fi
        [ -e "$folder/$f" ] || continue
        size=$((size + ${#folder} + ${#f} + 2))
        [ $size -le 60000 ] || break 2
        printf '%s\\n' "$f" >> .seen-next
        printf '%s\\n' "$folder/$f"
        found=0
    done < <(sort .seen-next | comm -13 - .now)
    list | sort > .now
    [ -n "$left" ] || [ -n "$(sort .seen-next | comm -13 - .now)" ] || break
done
sort -o .seen-next .seen-next
[ -z "$left" ] || : > .again
exit $found
"""

_FILE = """#!/bin/bash
# Has a file appeared or changed, since the last look? Written by Bombadil.
file=@FILE@
mark() { stat -c '%Y %s' -- "$file" 2>/dev/null || echo none; }@WRITTEN@
now=$(mark)
if [ ! -e seen ]; then printf '%s\\n' "$now" > .seen-next; exit 1; fi
if [ "$now" = none ] || [ "$now" = "$(cat seen)" ]; then exit 1; fi
if fresh "$file"; then : > .again; exit 1; fi
printf '%s\\n' "$now" > .seen-next
printf '%s\\n' "$file"
"""


def _fill(script: str, **what: str) -> str:
    for key, value in {"WRITTEN": _WRITTEN.rstrip("\n"), **what}.items():
        script = script.replace(f"@{key}@", value, 1)
    return script


def path_check(path: str) -> str:
    """The script that looks at a folder for new files (any, or the ones ~/Downloads/*.pdf means), or at a file for a
    change."""
    if os.path.isdir(path):
        return _fill(_LAND, FILES="'*'", FOLDER=shlex.quote(path))
    parent, name = os.path.split(path)
    if is_pattern(name):       # only * and ? are signs in it
        return _fill(_LAND, FILES=shlex.quote(re.sub(r"([^\w*?])", r"\\\1", name)), FOLDER=shlex.quote(parent))
    return _fill(_FILE, FILE=shlex.quote(path))


def _watched(item: "Item") -> str:
    """The folder or the file systemd watches for an item with a path."""
    return str(Path(item.path).parent) if is_pattern(Path(item.path).name) else item.path


def _up_to(told: float, now: float) -> float:
    """Up to when an own watcher's times were handed on. One that is still to come was written by a clock that was
    ahead and has been set since, and then the times of the last minutes count."""
    return told if told <= now else now - OWN_LATE


def _script(text: str) -> str:
    """The agent's check as a file: a plain list of commands gets bash, a script keeps its own first line."""
    text = text.replace("\r\n", "\n").strip("\n") + "\n"
    return text if text.startswith("#!") else "#!/bin/bash\n" + text


_bin = paths.own_command


class Standing:
    """The items, as the unit files say. `runner` is subprocess.run or a test's stand-in."""

    def __init__(self, units: Path | None = None, state: Path | None = None, runner=subprocess.run,
                 clock_: Callable[[], float] = time.time):
        self._units, self._state = units, state
        self._run = runner
        self.now = clock_
        self._unsaved: dict[str, int] = {}       # routine -> its failures in a row that a full disk did not take
        self._lock = threading.RLock()
        self._lines_lock = threading.Lock()      # its own: agentd's loop drops a line and must not wait for systemd
        self._own_names: set[str] = set()        # taken, though an own watcher has no unit until it has a time

    @property
    def units(self) -> Path:
        return self._units or paths.user_units()

    @property
    def state(self) -> Path:
        return self._state or paths.standing_dir()

    def folder(self, name: str) -> Path:
        if not _NAME_RE.fullmatch(name):
            raise ValueError(f"not an item's name: {name!r}")
        return self.state / name

    def _unit(self, name: str, ext: str) -> Path:
        if not _NAME_RE.fullmatch(name):
            raise ValueError(f"not an item's name: {name!r}")
        return self.units / f"bombadil-{name}.{ext}"

    # -- reading --

    def items(self) -> list[Item]:
        """Everything kept, in the order it was made."""
        with self._lock:
            found = []
            try:
                files = sorted(self.units.glob("bombadil-*.service"))
            except OSError:
                return []
            for f in files:
                item = self.get(f.name[len("bombadil-"):-len(".service")])
                if item is not None:
                    found.append(item)
            return sorted(found, key=lambda i: (i.own, i.made, i.name))

    def get(self, name) -> Item | None:
        """The item with this name, None for anything that is not one of ours."""
        if not isinstance(name, str) or not _NAME_RE.fullmatch(name):
            return None
        try:
            got = _section(self._unit(name, "service").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        if not got:
            return None

        def text(key: str) -> str:
            return _unesc(got.get(key, [""])[-1])

        def number(key: str) -> float | None:
            try:
                return float(text(key))
            except ValueError:
                return None
        kind, _, slug = name.partition("-")
        folder = self.folder(name)
        run = self._kept_run(folder) if text("Runs") == "yes" else ""
        every, turn, last = number("Every"), number("Turn"), self._last(folder)
        return Item(kind=kind, slug=slug, title=clean(text("Title"), MAX_TITLE) or slug, say=text("Say"),
                    words=text("Words"), turn=int(turn) if turn is not None else None, made=number("Made") or 0.0,
                    due=number("Due"), every=int(every) if every is not None else None, path=text("Path"),
                    checked=text("Checks") == "yes", script=text("Script") == "yes", run=run,
                    own=text("Own") == "yes", note=text("Note"), late=text("Late") != "no",
                    times=tuple(float(t) for t in text("Times").split() if t.isdigit()),
                    paused=(folder / "paused").exists(), spoke=last.get("at"), failing=self._failing(folder),
                    when=text("When"), model=text("Model") == "yes", exact=text("Exact") == "yes",
                    tell=text("Tell") == "yes", ok=last.get("ok"), result=last.get("line", ""),
                    fails=last.get("fails", 0), waits=kind == ROUTINE and (folder / "due").exists(),
                    unfinished=last.get("unfinished", False))

    @staticmethod
    def _kept_run(folder: Path) -> str:
        """The command, exactly as it was given. It is only read when the unit says there is one: a file that is there
        for another reason is never run."""
        try:
            return (folder / "run").read_bytes().decode("utf-8")
        except (OSError, ValueError):
            return ""

    @staticmethod
    def _last(folder: Path) -> dict:
        """last.json, with only what is of the right kind in it."""
        try:
            got = json.loads((folder / "last.json").read_text(encoding="utf-8"))
            out = {"at": float(got["at"])}
        except (OSError, ValueError, KeyError, TypeError):
            return {}
        if isinstance(got.get("ok"), bool):
            out["ok"] = got["ok"]
        if isinstance(got.get("line"), str):
            out["line"] = clean(got["line"], MAX_WORDS)
        if isinstance(got.get("fails"), int):
            out["fails"] = max(0, got["fails"])
        if got.get("unfinished") is True:
            out["unfinished"] = True
        return out

    @staticmethod
    def _failing(folder: Path) -> float | None:
        """Since when the check could not look, once that is more than a passing thing (bin/bombadil-check)."""
        try:
            n, since, *told = (folder / "fails").read_text(encoding="utf-8").split()
            return float(since) if int(n) >= 3 or told else None
        except (OSError, ValueError):
            return None

    def find(self, words: str) -> list[Item]:
        """The items somebody means by these words: the one with that name or title, else those whose title has
        all of the words in it."""
        said = " ".join(str(words or "").lower().split())
        if not said:
            return []
        items = self.items()
        exact = [i for i in items if said in (i.name, i.slug, i.title.lower())]
        if exact:
            return exact
        want = set(re.findall(r"\w+", said))
        return [i for i in items if want and want <= set(re.findall(r"\w+", i.title.lower()))]

    # -- making --

    def add(self, kind: str, title, say="", *, at=None, check=None, every=None, path=None, run=None, words="",
            turn: int | None = None, still: Callable[[], bool] = lambda: True) -> Added:
        """Keep a promise or a watcher. Raises StandingError, in a plain sentence, when it cannot. `still` is asked
        after the first look, which may take a while: False means that nobody wants it any more."""
        if kind not in KINDS:
            raise StandingError(f"There is no {str(kind)[:20]!r} to keep. It is a promise or a watcher.")
        now = self.now()
        title, say, run = clean(title, MAX_TITLE), clean(say, MAX_SAY), str(run or "")
        run = run if run.strip() else ""
        if not title:
            raise StandingError("Give it a short name for the user's list, like “The ISO is done”.")
        if len(run) > MAX_SCRIPT or "\x00" in run:
            raise StandingError("The command to run is too long; put it in a script and run that.")
        script = str(check or "").strip()
        if len(script) > MAX_SCRIPT or "\x00" in script:
            raise StandingError("The check is too long; put it in a script and call that.")
        try:
            (run + script).encode()
        except UnicodeError:
            raise StandingError("There is a character in it that cannot be written down.") from None
        due = None
        if at not in (None, ""):
            if kind == "watch":
                raise StandingError("A watcher stays, so it has no time of its own. For one time, make a promise.")
            if script or path:
                raise StandingError("Give a time, or something to check or a path to watch, not both.")
            due = parse_at(at, now)
        elif not script and not path:
            raise StandingError("Say when: " + ("a time (at), " if kind == "promise" else "")
                                + "a check to run, or a path to watch.")
        where = self._path(path) if path else ""
        seconds = None if due is not None else self._every(kind, every, bool(where))
        with self._lock:
            kept = [i for i in self.items() if not i.own]
            if len(kept) >= MAX_ITEMS:
                raise StandingError(f"{MAX_ITEMS} promises and watchers are kept already. Stop one first.")
            if kind == "watch" and any(i.kind == "watch" and i.title.lower() == title.lower() for i in kept):
                raise StandingError(f"There is already a watcher called {title}. Stop it first, or pick another name.")
            item = Item(kind=kind, slug=self._free(kind, title), title=title, say=say, words=clean(words, MAX_WORDS),
                        turn=turn, made=float(int(now)), due=due, every=seconds, path=where,
                        checked=due is None, script=bool(script), run=run)
            folder = self.folder(item.name)      # it holds the name from here on
            try:
                folder.mkdir(parents=True, exist_ok=True, mode=0o700)
                if item.checked:
                    self._write(folder / "check", _script(script) if script else path_check(where), 0o700)
            except OSError as e:
                self._forget(item.name)
                raise StandingError(f"Could not keep it: {e.strerror or e}.") from None
        try:
            # Without the lock: a look may take half a minute, and other items come true meanwhile.
            true, out = self._first(item) if item.checked else (False, "")
            if not still():
                raise StandingError(OVER)
            if true and kind == "promise":
                with self._lock:
                    self._forget(item.name)
                return Added(None, True, out)
            with self._lock:
                if not still():
                    raise StandingError(OVER)
                self._install(item)
        except StandingError:
            with self._lock:
                self._forget(item.name)
            raise
        return Added(item, true, out if true else "")

    def add_routine(self, title, when, *, do="", run="", exact: bool | None = None, tell: bool | None = None, words="",
                    turn: int | None = None, still: Callable[[], bool] = lambda: True, instead: str = "") -> Item:
        """Keep a routine: `run` is a command, `do` is what the AI is asked each time. `when` is a calendar time as
        systemd reads it. `instead` names one that this takes the place of, under the title it has: the person's words,
        the turn that made it, and `exact` and `tell` where they are not said, stay, and until the new one is there the
        old one is. Raises StandingError, in a
        plain sentence, when it cannot."""
        title = clean(title, MAX_TITLE).lstrip("! ")       # (a turn that starts with ! is a command)
        do, run = clean_text(do), str(run or "")
        run = run if run.strip() else ""
        if not title:
            raise StandingError("Give it a short name for the user's list, like “Clear old installers”.")
        if bool(do) == bool(run):
            raise StandingError("Give what to do: either a command to run, or do, what the AI is asked each time.")
        if len(do or run) > MAX_SCRIPT or "\x00" in run:
            raise StandingError("That is too long; put it in a script and run that.")
        try:
            (do or run).encode()
        except UnicodeError:
            raise StandingError("There is a character in it that cannot be written down.") from None
        norm, _ = self.calendar(when, GAP_AI if do else GAP)
        with self._lock:
            if instead:
                return self._replace_routine(instead, title, still, run=do or run, when=norm, model=bool(do),
                                             exact=exact, tell=tell)
            kept = [i for i in self.items() if not i.own]
            if len(kept) >= MAX_ITEMS:
                raise StandingError(f"{MAX_ITEMS} things are kept in Autopilot already. Stop one first.")
            if any(i.kind == ROUTINE and i.title.lower() == title.lower() for i in kept):
                raise StandingError(f"There is already a routine called {title}. Stop it first, or pick another name.")
            if not still():
                raise StandingError(OVER)
            item = Item(kind=ROUTINE, slug=self._free(ROUTINE, title), title=title, words=clean(words, MAX_WORDS),
                        turn=turn, made=float(int(self.now())), run=do or run, when=norm, model=bool(do),
                        exact=exact is True, tell=tell is True)
            try:
                self.folder(item.name).mkdir(parents=True, exist_ok=True, mode=0o700)
                self._install(item)
            except (OSError, StandingError) as e:
                self._forget(item.name)
                raise e if isinstance(e, StandingError) else StandingError(
                    f"Could not keep it: {e.strerror or e}.") from None
            return item

    def _replace_routine(self, name: str, title: str, still: Callable[[], bool], **what) -> Item:
        """The new way of a routine in the place of the old one: not paused, and with two tries again."""
        old = self.get(name)
        if old is None or old.kind != ROUTINE:
            raise StandingError("That routine is not kept any more.")
        if old.title.lower() != title.lower():
            raise StandingError(f"Only “{old.title}” can be made again here, under that title.")
        if not still():
            raise StandingError(OVER)
        new = replace(old, paused=False, spoke=None, ok=None, result="", fails=0, waits=False, unfinished=False,
                      **{k: v for k, v in what.items() if v is not None})
        folder, triggers = self.folder(name), self._triggers(name)
        try:
            if not old.paused:
                self._systemctl("disable", "--now", *triggers)
            self._systemctl("clean", "--what=state", *triggers)
            self._install(new)
            for f in ("last.json", "asked", "due", "paused"):
                (folder / f).unlink(missing_ok=True)
            self._unsaved.pop(name, None)
        except (OSError, StandingError) as e:
            try:
                self._install(old, start=not old.paused)
            except StandingError as again:       # a full disk takes neither, and then the old files are still there
                print(f"standing: {name}: {again}", file=sys.stderr)
                if not old.paused:
                    self._systemctl("enable", "--now", *triggers)
            raise e if isinstance(e, StandingError) else StandingError(
                f"Could not keep it: {e.strerror or e}.") from None
        return new

    def calendar(self, when, gap: float = 0.0) -> tuple[str, list[float]]:
        """A calendar time as systemd writes it, and the next times it means. Raises StandingError when systemd cannot
        read it, when it comes only once, and when two of its times are closer than `gap` seconds."""
        text = clean(when, 120)
        if not text:
            raise StandingError("Say when, as systemd's calendar: *-*-* 22:00 for every night at ten, Mon..Fri 09:00.")
        try:
            r = self._run(["systemd-analyze", "calendar", "--iterations=12", "--", text], capture_output=True,
                          text=True, timeout=CALL_TIMEOUT, check=False, env={**os.environ, "LC_ALL": "C"})
        except (OSError, subprocess.SubprocessError) as e:
            raise StandingError(f"Could not read the time: {_why(e)}.") from None
        norm = re.search(r"^\s*Normalized form: (.+?)\s*$", str(r.stdout or ""), re.M)
        if r.returncode != 0 or not norm:
            raise StandingError(f"I cannot read the time {text[:60]!r}. Write it as systemd's calendar does: "
                                "*-*-* 22:00, Mon..Fri 09:00, Mon 08:30, *-*-01 07:00.")
        # Each time is there in this machine's zone and in UTC, or once when the two are the same: a zone that is GMT
        # all year (Reykjavik, Accra) has no line of its own for UTC.
        times = [datetime.strptime(t, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp()
                 for t in re.findall(r"(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) (?:UTC|GMT)\b", r.stdout)]
        times = sorted(set(times))
        if len(times) < 2:
            raise StandingError("That comes only once, or never. For one time, make a promise.")
        if min(b - a for a, b in zip(times, times[1:], strict=False)) < gap:
            raise StandingError(f"That is too often. A routine runs every {span(gap)} at the most often"
                                + (" when it asks the AI." if gap == GAP_AI else "."))
        return norm[1], times

    def _path(self, path) -> str:
        p = Path(str(path)).expanduser()
        if not p.is_absolute():
            raise StandingError(f"{str(path)[:80]} is not a full path.")
        text = os.path.normpath(p)
        if any(not c.isprintable() for c in text):
            raise StandingError("That path has characters in it that cannot be watched.")
        if is_pattern(str(Path(text).parent)):
            raise StandingError("Only the last part of the path can have a * or a ? in it, like ~/Downloads/*.pdf.")
        return text

    @staticmethod
    def _every(kind: str, every, path: bool) -> int:
        if every in (None, "", 0):
            return PATH_EVERY if path else EVERY[kind]
        try:
            n = int(float(every))
        except (TypeError, ValueError, OverflowError):
            raise StandingError("How often to look is a number of seconds.") from None
        if not MIN_EVERY <= n <= MAX_EVERY:
            raise StandingError(f"It can look every {MIN_EVERY} seconds at the most often, and once in 7 days at the "
                                "least.")
        return n

    def _free(self, kind: str, title: str) -> str:
        slug = base = slug_of(title)
        n, waiting = 1, self.lines()         # (one that has been said and not put away still has its name)
        while self._unit(f"{kind}-{slug}", "service").exists() or self.folder(f"{kind}-{slug}").exists() \
                or f"{kind}-{slug}" in waiting or f"{kind}-{slug}" in self._own_names:
            n += 1
            slug = f"{base[:MAX_SLUG - 4].strip('-')}-{n}"
        return slug

    def _first(self, item: Item) -> tuple[bool, str]:
        """Look once while it is set up, in a unit of its own as every later look will be: is it already so? A
        check that does not work is the agent's to mend now, not something to find out at night."""
        argv = ["systemd-run", "--user", "--quiet", "--wait", "--pipe", "--collect", "-p", "NoNewPrivileges=yes",
                f"--unit=bombadil-{item.name}-first",      # (procs.AGENT_SCOPES knows the name: it is not the person)
                _bin("bombadil-check"), "--first", str(self.folder(item.name))]
        try:
            r = self._run(argv, capture_output=True, text=True, timeout=FIRST_LOOK, check=False,
                          stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as e:
            raise StandingError(f"Could not try the check: {_why(e)}.") from None
        out = str(r.stdout or "").strip()
        if r.returncode in (0, 1):
            return r.returncode == 0, out[:MAX_OUT]
        said = _said(r)
        why = {124: "it took longer than 30 seconds", 126: "it cannot be run", 127: "a command in it was not found"}
        raise StandingError(f"The check does not work: {why.get(r.returncode, f'it ended with {r.returncode}')}"
                            + (f" ({said})" if said and not said.startswith("systemd said") else "")
                            + ". It must end with 0 when it is so and 1 when it is not.")

    # -- writing the units --

    @staticmethod
    def _write(path: Path, text: str, mode: int = 0o644, sync: bool = False):
        """All or nothing, with the mode it has to have (systemd complains about a unit others can write). `sync`: a
        power cut right after it leaves the text and not an empty file."""
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            if sync:
                f.flush()
                os.fsync(f.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)

    def service_text(self, item: Item) -> str:
        """The .service: the check decides whether agentd is told, and [X-Bombadil] says what this is."""
        folder = self.folder(item.name)
        keys = [("Title", item.title), ("Say", item.say), ("Words", item.words), ("Note", item.note),
                ("Turn", item.turn), ("Made", int(item.made)),
                ("Due", int(item.due) if item.due is not None else None), ("Every", item.every), ("Path", item.path),
                ("Checks", "yes" if item.checked else None), ("Script", "yes" if item.script else None),
                ("Runs", "yes" if item.run else None),
                ("Own", "yes" if item.own else None), ("Late", "no" if not item.late else None),
                ("Times", " ".join(str(int(t)) for t in item.times) or None), ("When", item.when),
                ("Exact", "yes" if item.exact else None), ("Tell", "yes" if item.tell else None),
                ("Model", "yes" if item.model else "no")]
        what = {"promise": "tell the user once", "watch": "watch for the user", ROUTINE: "a routine"}[item.kind]
        lines = ["# Bombadil wrote this. Type “autopilot” in the pill to pause or stop it.",
                 "[Unit]",
                 f"Description=Bombadil, {what}: {item.title.replace('%', '%%').replace(chr(92), '/')}",
                 "StartLimitIntervalSec=0",
                 "",
                 "[Service]",
                 "Type=oneshot",
                 # With a path it goes on looking while a file is being written (each look has its own end).
                 f"TimeoutStartSec={'infinity' if item.path else 90}",
                 "NoNewPrivileges=yes",
                 "Nice=10",
                 "Restart=on-failure",       # the disk was full or the machine went down: the word is left again
                 "RestartSec=60"]
        # A checkout or a test keeps its things elsewhere, and what the unit starts has to know where.
        for var in ("BOMBADIL_RUNTIME", "BOMBADIL_SOCKET", "BOMBADIL_STATE", "BOMBADIL_UNITS"):
            if os.environ.get(var):
                lines.append(f"Environment={_arg(var + '=' + os.environ[var]).replace('$$', '$')}")
        if item.checked:
            check = _arg(_bin("bombadil-check")) + (f" --path {_arg(_watched(item))}" if item.path else "") \
                + (f" --every {item.every}" if (item.every or 0) >= SELDOM else "")
            lines.append(f"ExecCondition={check} {_arg(folder)}")
        lines.append(f"ExecStart={_arg(_bin('bombadil'))} autopilot fire {item.name}")
        if item.path and item.kind == "watch":
            # systemd does not see what lands while this unit runs, so it looks until there is nothing new.
            lines.append(f"ExecStart={check} --after {_arg(folder)}")
        lines += ["", f"[{SECTION}]"]
        lines += [f"{key}={_esc(value)}" for key, value in keys if value not in (None, "")]
        return "\n".join(lines) + "\n"

    def trigger_texts(self, item: Item) -> dict[str, str]:
        """The units that start the .service, by extension."""
        head = "# Bombadil wrote this. Type “autopilot” in the pill to pause or stop it.\n[Unit]\n" \
               f"Description=Bombadil, when to look: {item.title.replace('%', '%%').replace(chr(92), '/')}\n\n"
        out = {}
        times = [item.due] if item.due is not None else list(item.times)
        if item.when:
            out["timer"] = head + f"[Timer]\nOnCalendar={item.when}\nPersistent=yes\nAccuracySec=1s\n\n" \
                "[Install]\nWantedBy=timers.target\n"
        elif times:
            # Persistent: a time that went by while the machine was off is caught up with at the next sign-in.
            out["timer"] = head + "[Timer]\n" + "".join(f"OnCalendar=@{int(t)}\n" for t in times) \
                + f"Persistent={'yes' if item.late else 'no'}\nAccuracySec=1s\n\n[Install]\nWantedBy=timers.target\n"
        elif item.every is not None:
            # From the end of one look to the start of the next, so a slow look is never on top of another.
            slack = max(1, min(60, item.every // 10))
            soon = 1 if item.path else min(30, item.every)       # at sign-in too: what came while it was off is seen
            # That clock stands still while a laptop sleeps. A seldom look asks each hour whether it is time
            # (bombadil-check --every), which also tries again within the hour when the network was not up yet.
            often = f"OnCalendar=*:{zlib.crc32(item.name.encode()) % 60:02}\n" if item.every >= SELDOM \
                else f"OnUnitInactiveSec={item.every}\n"
            out["timer"] = head + f"[Timer]\nOnActiveSec={soon}\n{often}" \
                + f"AccuracySec={slack}s\n\n[Install]\nWantedBy=timers.target\n"
        if item.path:
            out["path"] = head + f"[Path]\nPathChanged={_watched(item).replace('%', '%%')}\n\n" \
                                 "[Install]\nWantedBy=paths.target\n"
        return out

    def _systemctl(self, *args: str) -> tuple[bool, str]:
        """One `systemctl --user` call: did it work, and what it said when it did not."""
        try:
            r = self._run(["systemctl", "--user", *args], capture_output=True, text=True, timeout=CALL_TIMEOUT,
                          check=False)
        except (OSError, subprocess.SubprocessError) as e:
            return False, _why(e)
        return r.returncode == 0, "" if r.returncode == 0 else _said(r)

    def _triggers(self, name: str) -> list[str]:
        """The units of an item that start it, as they are on the disk."""
        return [f"bombadil-{name}.{ext}" for ext in _TRIGGERS if self._unit(name, ext).exists()]

    def _install(self, item: Item, start: bool = True):
        """Write the units and start waiting. Anything half made is the caller's to forget."""
        texts, half = self.trigger_texts(item), self.folder(item.name) / "half"
        try:
            self._write(half, "", 0o600)
            if item.run:
                self._write(self.folder(item.name) / "run", item.run, 0o600)
            self._write(self._unit(item.name, "service"), self.service_text(item))
            for ext in _TRIGGERS:
                if ext in texts:
                    self._write(self._unit(item.name, ext), texts[ext])
                else:
                    self._unit(item.name, ext).unlink(missing_ok=True)
        except OSError as e:
            raise StandingError(f"Could not keep it: {e.strerror or e}.") from None
        ok, why = self._systemctl("daemon-reload")
        if ok and start and texts:
            ok, why = self._systemctl("enable", "--now", *self._triggers(item.name))
        if not ok:
            raise StandingError(f"Could not keep it: {why}.")
        half.unlink(missing_ok=True)

    def _forget(self, name: str):
        """Take an item away: its units, what systemd remembers of them, and its folder."""
        triggers = self._triggers(name)
        if triggers:
            self._systemctl("disable", "--now", *triggers)
            timers = [t for t in triggers if t.endswith(".timer")]
            if timers:
                self._systemctl("clean", "--what=state", *timers)   # when it last ran, kept for Persistent=
        had = self._unit(name, "service").exists()
        for ext in ("service", *_TRIGGERS):
            try:
                self._unit(name, ext).unlink()
            except OSError:
                pass
        if had or triggers:
            self._systemctl("daemon-reload")
            self._systemctl("reset-failed", f"bombadil-{name}.service")   # says no when nothing failed: fine
        folder = self.folder(name)
        for _ in range(3):       # a look that is still running may leave a file behind us
            shutil.rmtree(folder, ignore_errors=True)
            if not folder.exists():
                return
        print(f"standing: could not clear {folder}", file=sys.stderr)

    # -- pausing and stopping --

    def pause(self, name) -> Item | None:
        """Stop looking until `resume`. It holds over a restart."""
        with self._lock:
            item = self.get(name)
            if item is None:
                return None
            folder = self.folder(item.name)
            if item.kind == ROUTINE:             # a run that waits its turn does not come any more
                for f in ("asked", "due"):
                    (folder / f).unlink(missing_ok=True)
            if item.paused:
                return item
            try:
                self._write(folder / "paused", f"{int(self.now())}\n", 0o600)
            except OSError as e:
                raise StandingError(f"Could not pause {item.title}: {e.strerror or e}.") from None
            triggers = self._triggers(item.name)
            if triggers:
                ok, why = self._systemctl("disable", "--now", *triggers)
                if not ok:
                    (folder / "paused").unlink(missing_ok=True)
                    raise StandingError(f"Could not pause {item.title}: {why}.")
            return replace(item, paused=True)

    def resume(self, name) -> Item | None:
        """Look again. A promise whose time went by while it was paused speaks now, and says it is late."""
        with self._lock:
            item = self.get(name)
            if item is None or not item.paused:
                return item
            folder = self.folder(item.name)
            # Files that came while a watcher was paused are not news; what a promise is for still is.
            for f in ("fails", "broken", "looked", *(("work/seen",) if item.kind == "watch" else ())):
                (folder / f).unlink(missing_ok=True)
            # What looks at once must not find itself paused; it is again when it cannot be started. (A name that
            # changes needs no room on a full disk.) A routine does not run at once, so its pause ends last.
            paused, aside = folder / "paused", folder / "paused.was"
            triggers = self._triggers(item.name)
            try:
                if item.kind == ROUTINE:
                    # The times that went by while it was paused are not caught up with, and it has two tries again.
                    if not (folder / "asked").exists():
                        (folder / "due").unlink(missing_ok=True)
                    self._systemctl("clean", "--what=state", *triggers)
                    self._note_run(item.name, item.ok, item.result, 0, item.spoke)
                else:
                    os.replace(paused, aside)
                ok, why = self._systemctl("enable", "--now", *triggers) if triggers else (True, "")
            except OSError as e:
                ok, why = False, e.strerror or str(e)
            if not ok:
                if aside.exists():
                    os.replace(aside, paused)
                raise StandingError(f"Could not start {item.title} again: {why}.")
            for f in (paused, aside):
                f.unlink(missing_ok=True)
            self._unsaved.pop(item.name, None)
            if triggers and item.checked:        # look now: what is there from here on is what is new
                self._systemctl("start", "--no-block", f"bombadil-{item.name}.service")
            return replace(item, paused=False)

    def remove(self, name) -> Item | None:
        """Stop it for good. What ships with Bombadil is paused instead: it would be back tomorrow otherwise."""
        with self._lock:
            item = self.get(name)
            if item is None:
                return None
            if item.own:
                return self.pause(name)
            self._forget(item.name)
            return item

    # -- what ships with Bombadil --

    def own(self, slug: str, title: str, note: str = "", late: bool = False) -> Item:
        """What an own watcher is, before it has any times. Its file is written by `schedule`; its name is its own from
        here on, and a watcher of the person's with the same title gets another."""
        if not _SLUG_RE.fullmatch(slug) or len(slug) > MAX_SLUG:
            raise ValueError(f"not a slug: {slug!r}")
        item = Item(kind="watch", slug=slug, title=clean(title, MAX_TITLE), note=clean(note, MAX_TITLE), own=True,
                    late=late)
        self._own_names.add(item.name)
        return item

    def schedule(self, item: Item, times) -> Item:
        """Give an own watcher the times it fires at, instead of the ones it had. Doing it again with the same
        times does nothing once systemd has them, and a pause stays a pause: new times are written and not started."""
        now = self.now()
        ahead = tuple(sorted({float(int(t)) for t in times if t > now})[:MAX_TIMES])
        with self._lock:
            before = self.get(item.name)
            if before is not None and not before.own:
                raise StandingError(f"The user has a watcher of their own called {item.name}.")
            if before is None and not ahead:
                return item        # nothing to wait for yet, so no unit for it
            # A time that has just come may still be on its way to agentd, and stays until it is told.
            waiting = tuple(t for t in (before.times if before else ()) if now - OWN_LATE < t <= now
                            and t > _up_to(before.spoke or 0, now))
            if before is not None and (before.spoke or 0) > now:
                # By a clock that was ahead, it spoke at a time that is still to come, and `take` would let that time
                # go by as told. It spoke just now, or before the first of those that are on their way.
                try:
                    self._write(self.folder(item.name) / "last.json",
                                json.dumps({"at": min(waiting) - 1 if waiting else float(int(now))}), 0o600)
                except OSError as e:             # the times are worth more
                    print(f"standing: {item.name}: {e}", file=sys.stderr)
            new = replace(item, times=tuple(sorted({*waiting, *ahead})),
                          made=before.made if before else float(int(now)), paused=before.paused if before else False)
            if before is not None and before.times == new.times and self.service_text(
                    replace(new, spoke=before.spoke)) == self._read_unit(new.name) \
                    and not (self.folder(new.name) / "half").exists():
                return before
            if before is not None and not before.paused and self._triggers(new.name):
                self._systemctl(*(("stop",) if new.times else ("disable", "--now")), *self._triggers(new.name))
            self._install(new, start=not new.paused)
            return new

    def _read_unit(self, name: str) -> str:
        try:
            return self._unit(name, "service").read_text(encoding="utf-8")
        except OSError:
            return ""

    # -- coming true --

    def fired(self, name) -> bool:
        """`bombadil autopilot fire`, which the unit runs: is there something to wake agentd for? What a check found is
        on the disk already (bin/bombadil-check wrote `due`, and agentd may even have told it by now), so only a time
        that has come is written down here."""
        item = self.get(name)
        return item is not None and (item.checked or self.mark_due(name))

    def mark_due(self, name) -> bool:
        """Leave word that this has come true. agentd takes it from there, now or when it starts."""
        if self.get(name) is None:
            return False
        if not (self.folder(name) / "due").exists():
            self._write(self.folder(name) / "due", f"{int(self.now())}\n", 0o600)
        return True

    # -- everything on hold --

    def _held_file(self) -> Path:
        return self.state / "held.json"

    def held(self) -> dict | None:
        """{"at", "care"} while everything is held: since when, and the system's timers that were stopped for it. The
        file alone holds them (see the package's drop-in), so one that cannot be read still says that everything is
        held, and `care` is None: nobody knows which."""
        try:
            got = json.loads(self._held_file().read_text(encoding="utf-8"))
            return {"at": float(got["at"]), "care": [str(u) for u in got.get("care") or []]}
        except FileNotFoundError:
            return None
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            try:
                return {"at": self._held_file().stat().st_mtime, "care": None}
            except OSError:
                return None

    def hold(self, care: Iterable[str], at: float | None = None) -> None:
        self._write(self._held_file(), json.dumps({"at": self.now() if at is None else at, "care": list(care)}), 0o600,
                    sync=True)

    def release(self) -> None:
        self._held_file().unlink(missing_ok=True)

    # -- a routine's run --

    def ask_now(self, name) -> Item | None:
        """Somebody wants a routine to run now: it is due, and waits neither until the person is away nor for a pause
        or a hold to end. None for what is not a routine. Raises StandingError when that cannot be written down."""
        with self._lock:
            item = self.get(name)
            if item is None or item.kind != ROUTINE:
                return None
            try:
                self._write(self.folder(name) / "asked", f"{int(self.now())}\n", 0o600)
                self.mark_due(name)
            except OSError as e:
                raise StandingError(f"Could not run {item.title}: {e.strerror or e}.") from None
            return item

    def next_routine(self, away: bool, ready: bool, held: bool) -> Item | None:
        """The routine to run now, of those whose time has come: the one that has waited longest, when the person is
        away or named its hour, the AI can be asked if it needs it, and nothing is held."""
        for name in self.due():
            if name.startswith(ROUTINE + "-"):
                item = self._may_run(name, away, held)
                if item is not None and (ready or not item.model):
                    return item
        return None

    def _may_run(self, name: str, away: bool, held: bool) -> Item | None:
        """The routine, when it is due and nothing keeps it from running."""
        folder, item = self.folder(name), self.get(name)
        asked = (folder / "asked").exists()
        if item is None or (item.paused and not asked):
            (folder / "due").unlink(missing_ok=True)
            return None
        return item if item.waits and (asked or ((away or item.exact) and not held)) else None

    def begin(self, name: str, away: bool) -> tuple[Item, Run] | None:
        """It runs now, if it still may: it can have been stopped, paused or held since it was picked, and the person
        can be back. Should the machine go down in the middle, the next time is its next one. The second value is for
        `again`. Raises OSError when it cannot be taken off what is due: it would run again and again."""
        with self._lock:
            item = self._may_run(name, away, self.held() is not None)
            if item is None:
                return None
            folder = self.folder(name)
            try:
                since = (folder / "due").stat().st_mtime
            except OSError:
                return None
            run = Run(since, (folder / "asked").exists(), item)
            for f in ("due", "asked"):
                (folder / f).unlink(missing_ok=True)
            try:
                self._note_run(name, None, "", item.fails, self.now(), unfinished=True)
            except OSError as e:             # a full disk, which may be what this run is there to mend
                print(f"standing: {name}: {e}", file=sys.stderr)
            return item, run

    def again(self, run: Run) -> None:
        """A run was cut off by something that is not the routine's (the plan ran out, the sign-in was gone): it is
        due as it was before it began, and runs once, however many of its times go by until it can. What the person did
        while it ran counts: not when they paused it, and only with the rest when they held everything."""
        with self._lock:
            name, before = run.item.name, run.item
            folder, item, held = self.folder(name), self.get(name), self.held()
            asked = run.asked and (held is None or held["at"] <= run.since)
            if item is None or (item.paused and not (asked and before.paused)):
                return
            if before.spoke is None:
                (folder / "last.json").unlink(missing_ok=True)
            else:
                self._note_run(name, before.ok, before.result, before.fails, before.spoke, before.unfinished)
            self.mark_due(name)
            os.utime(folder / "due", (run.since, run.since))        # it keeps its place among those that wait
            if asked:
                self._write(folder / "asked", f"{int(self.now())}\n", 0o600)

    def ended(self, name: str, ok: bool | None, line: str, log: str = "") -> tuple[Item | None, Line | None]:
        """How a run went: True, False, or None when the person stopped it. After two that failed in a row it is
        paused, and the second value is the line that says so, which is on the disk before the pause is: nobody is
        there to read it now. (None for the item: it was stopped for good while it ran.) On a full disk all of that
        still happens as far as it can, because that may be what is wrong."""
        with self._lock:
            item = self.get(name)
            if item is None:
                return None, None
            before = max(item.fails, self._unsaved.pop(name, 0))
            fails = 0 if ok else before + 1 if ok is False else before
            try:
                self._note_run(name, ok, line, fails, item.spoke or self.now())
            except OSError as e:
                print(f"standing: {name}: {e}", file=sys.stderr)
                self._unsaved[name] = fails
            if ok is not False or fails < GIVE_UP or item.paused:
                return self.get(name), None
            said = clean(line, MAX_WORDS)
            up = self.keep_words(name, f"“{item.title}” failed twice, so I paused it" + (f": {said}" if said else "."),
                                 self.now(), log, failed=True)
            try:
                self.pause(name)
            except StandingError as e:           # its timer goes on, and what it leaves is not run
                print(f"standing: {e}", file=sys.stderr)
                try:
                    self._write(self.folder(name) / "paused", f"{int(self.now())}\n", 0o600)
                except OSError as e:
                    up = self.keep_words(name, f"“{item.title}” failed twice, and I could not pause it: "
                                               f"{e.strerror or e}.", self.now(), log, failed=True)
            return self.get(name), up

    def gave_up(self, name: str) -> bool:
        """Is this a routine that was paused because it failed, or should have been, and has not been mended since?"""
        item = self.get(name)
        return item is not None and (item.paused or max(item.fails, self._unsaved.get(name, 0)) >= GIVE_UP)

    def _note_run(self, name: str, ok: bool | None, line: str, fails: int, at: float | None,
                  unfinished: bool = False):
        """`unfinished` is for the start of a run, until it says how it went (also: that the person stopped it)."""
        if at is None:
            return
        last = {"at": at, "ok": ok, "line": clean(line, MAX_WORDS), "fails": fails}
        if unfinished:
            last["unfinished"] = True
        self._write(self.folder(name) / "last.json", json.dumps(last), 0o600)

    def made_in(self, turn: int, since: float | None = None) -> list[Item]:
        """What a turn made, by its number: undoing the turn takes these back. `since` is when that turn began, when it
        is known: turns are counted from one again after an install, and what was brought along keeps its number."""
        return [i for i in self.items() if i.turn == turn and not i.own and (since is None or i.made >= since - 1)]

    def overdue(self) -> list[str]:
        """Promises whose time has gone by and that nothing has fired: they are due now. systemd catches up with a
        time it missed by when the timer last ran, which it does not know after a copy of the home folder to another
        disk, and a promise must not die of that."""
        with self._lock:
            now, found = self.now(), []
            for f in self.state.glob("*/paused.was"):        # the machine went down in the middle of a resume
                os.replace(f, f.with_name("paused"))
            for item in self.items():
                if item.due is not None and now - item.due > LATE and not item.paused \
                        and not (self.folder(item.name) / "due").exists() and self.mark_due(item.name):
                    found.append(item.name)
            return found

    def due(self) -> list[str]:
        """The names of the items that have come true and that nobody has taken yet, oldest first."""
        found = []
        try:
            for f in self.state.glob("*/due"):
                if _NAME_RE.fullmatch(f.parent.name):
                    found.append((f.stat().st_mtime, f.parent.name))
        except OSError:
            pass
        return [name for _, name in sorted(found)]

    def take(self, name: str) -> Firing | None:
        """What has come true, once: a second call finds nothing. The item itself stays as it was; what becomes
        of it (a promise is kept and gone) is `done`'s, after the line is safe."""
        with self._lock:
            folder = self.folder(name)
            try:
                at = float((folder / "due").read_text(encoding="utf-8").strip())
            except ValueError:
                at = self.now()
            except OSError:
                return None
            item = self.get(name)
            if item is None or item.paused:
                (folder / "due").unlink(missing_ok=True)
                return None

            def read(f: str) -> str | None:
                try:
                    return (folder / f).read_text(encoding="utf-8", errors="replace")
                except OSError:
                    return None
            times = ()
            if item.own:
                since = _up_to(item.spoke or item.made, at)
                times = tuple(t for t in item.times if since < t <= at + 1 and (item.late or at - t <= OWN_LATE))
            broken = read("broken")
            return Firing(item, at, out=(read("said") or "").strip() if item.checked else "",
                          broken=clean(broken, 200) if broken is not None else None, times=times)

    def done(self, firing: Firing):
        """It was said (or its line is on the disk): a promise is over, a watcher goes on."""
        with self._lock:
            name = firing.item.name
            if firing.item.kind == "promise" and firing.broken is None:
                self._forget(name)
                return
            folder = self.folder(name)
            if folder.exists():
                if firing.broken is None:
                    self._write(folder / "last.json", json.dumps({"at": firing.at}), 0o600)
                for f in ("broken", "due"):      # `due` last: until it is gone, the check does not look again
                    (folder / f).unlink(missing_ok=True)
                if firing.item.path:      # what landed while `due` was there was not looked at
                    self._systemctl("start", "--no-block", f"bombadil-{name}.service")

    # -- lines nobody has seen --
    # A notice lives in agentd's memory. A promise's line is what the person asked for, so it is on the disk until
    # they put it away: a restart in between says it again.

    def _lines_file(self) -> Path:
        return self.state / "lines.json"

    def lines(self) -> dict[str, Line]:
        """The lines not put away yet, by item, the oldest first."""
        with self._lines_lock:
            return self._read_lines()

    def _read_lines(self) -> dict[str, Line]:
        try:
            got = json.loads(self._lines_file().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

        def number(v) -> float | None:
            return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None
        lines, old = {}, self.now() - KEEP_LINES
        for name, v in got.items() if isinstance(got, dict) else ():
            if not isinstance(v, dict) or not isinstance(v.get("text"), str) or not _NAME_RE.fullmatch(name):
                continue
            at, times = number(v.get("at")), number(v.get("times"))
            if at is not None and at > old:
                lines[name] = Line(v["text"], at, number(v.get("due")), str(v.get("opens") or ""),
                                   number(v.get("first")), max(1, int(times or 1)), v.get("failed") is True)
        return dict(sorted(lines.items(), key=lambda kv: kv[1].at))

    def keep_line(self, firing: Firing) -> Line:
        """Put what an item says on the disk. A watcher that speaks again while its last line still waits has one line
        for all of them: the newest words, and how many times since when."""
        new = Line(firing.words(), firing.at, firing.item.due, firing.opens(), firing.at)
        with self._lines_lock:
            lines = self._read_lines()
            old = lines.get(firing.item.name)
            if old is not None and firing.item.kind == "watch":
                opens = new.opens if new.opens in ("", old.opens) else os.path.dirname(firing.found()[0])
                new = replace(new, first=old.first or old.at, times=old.times + 1, opens=opens)
            self._save_lines({**lines, firing.item.name: new})
            return new

    def keep_words(self, name: str, text: str, at: float, opens: str, failed: bool = False) -> Line:
        """What a routine has to say, on the disk until the person puts it away: its answer, or that it was paused. A
        new one takes the old one's place."""
        new = Line(clean(text, MAX_WORDS), at, None, opens, at, failed=failed)
        with self._lines_lock:
            self._save_lines({**self._read_lines(), name: new})
        return new

    def drop_line(self, name: str):
        with self._lines_lock:
            lines = self._read_lines()
            if lines.pop(name, None) is not None:
                self._save_lines(lines)

    def _save_lines(self, lines: dict[str, Line]):
        try:
            self._write(self._lines_file(), json.dumps({k: asdict(v) for k, v in lines.items()}), 0o600)
        except OSError as e:
            print(f"standing: could not save the lines: {e}", file=sys.stderr)

    # -- when --

    def next_times(self) -> dict[str, float]:
        """When systemd will start each item next, by name. Empty when it cannot be asked."""
        try:
            r = self._run(["systemctl", "--user", "list-timers", "--all", "-o", "json", "bombadil-promise-*",
                           "bombadil-watch-*", "bombadil-routine-*"], capture_output=True, text=True, timeout=CALL_TIMEOUT, check=False)
            rows = json.loads(r.stdout or "[]")
        except (OSError, subprocess.SubprocessError, ValueError):
            return {}
        out = {}
        for row in rows if isinstance(rows, list) else []:
            m = re.fullmatch(r"bombadil-(.+)\.timer", str(row.get("unit") if isinstance(row, dict) else ""))
            if m and isinstance(row.get("next"), (int, float)) and row["next"]:
                out[m[1]] = row["next"] / 1e6
        for name, tick in out.items():
            item = self.get(name)
            if item is not None and (item.every or 0) >= SELDOM:       # the timer asks each hour; when it will look
                try:
                    wait = (self.folder(name) / "looked").stat().st_mtime + item.every - HALF_HOUR - tick
                except OSError:
                    continue
                out[name] = tick + max(0, math.ceil(wait / 3600)) * 3600
        return out
