"""A calendar file (iCalendar, RFC 5545) to the events of a window (docs/CALENDAR.md, "The look" and "An event").

`read` is pure: bytes, a window and a zone in, plain dicts out. It has no network, no clock and no file of its own.
The connection service never calls it in its own process: it runs `python -m bombadil.connect.ics` as a child, gives
it one line of JSON and then the file on stdin, and reads one line of JSON back. The child sets limits on its own
time and memory, so a calendar that is huge or made to hurt costs its own look and nothing else.

Why it is shaped this way:

- **The file is cut up before it is read.** A real calendar holds ten years and the window is seven weeks, so one
  pass over the bytes finds where each entry begins, ends and falls, and an entry that is clearly over or clearly far
  off is never looked at again. What the pass is not sure about (a folded date, a rule, a moved occurrence) is kept.
- **A rule is worked out for the days of the window, not from its first day.** A daily rule from the year 1 costs the
  same as one from last week. Only a rule with a COUNT has to be walked from its start, and all of those together
  have a budget.
- **One broken entry costs itself.** Everything below the cut works on one entry, or on one series, inside its own
  `try`; what could not be read is counted in `dropped`.
- **It says how far it is whole.** With more events than are kept, or in a file that broke off, a day with nothing on it
  is not an empty day, and only the reader can tell (`until`).
- **It needs nothing but the standard library.** It is a parser of other people's bytes that runs as the user who holds
  the keys, on a system whose Python packages change under it.

What it takes from the way real calendars are written, and not from the standard: Outlook names its time zones in
Windows' words; Canvas writes what is due as a day; Google and Microsoft put a block about joining under every
invitation; Moodle has no all-day events and writes "is due" into its titles. Each has a comment where it is handled.

A time is kept as the wall time and its zone until the last moment, so a weekly meeting at ten stays at ten when the
clocks change. All-day dates belong to no zone: they are the days of the machine's own calendar.
"""

from __future__ import annotations

import base64
import bisect
import contextlib
import functools
import hashlib
import html
import json
import os
import re
import resource
import signal
import sys
import zoneinfo
from calendar import monthrange
from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta, timezone, tzinfo
from urllib.parse import unquote

from .. import calls
from ..mail import text as mailtext
from . import protocol

MAX_BYTES = 20 << 20            # the file; the driver stops at the same size
MAX_EVENTS = 2000               # in the window
MAX_LINE = 1 << 16              # bytes of one property that are looked at (a title, notes)
MAX_LIST = 1 << 20              # the same for a list of dates, which cannot be cut without losing some
MAX_RULE = 4096
MAX_PLACE = 200
MAX_NOTES = 4000
MAX_PEOPLE = 10
MAX_GUESTS = 2000               # attendee lines looked at in one entry
MAX_ALARM = 24 * 60             # minutes: a reminder longer before than this is not about being on time
TIMES_A_DAY = 4                 # a rule that gives more than this is "more often than daily"
WALK_DAYS = 3_000_000           # days that all the rules with a COUNT may walk together: about three seconds
REACH = timedelta(days=400)     # how far before the window an occurrence of a series may have begun
HTML_CHARS = 20_000             # of one entry's notes, when they are HTML
HTML_TOTAL = 2_000_000          # of all of them; past this the tags are only taken out

# The child's own limits. Memory is RLIMIT_DATA and not RLIMIT_AS: AS also counts what is only mapped (the C library's
# locale archive alone is over 200 MB on some systems), and DATA is what the unit's MemoryMax will see. Measured with
# a 10 MB file of 20,000 entries (tests/test_ics.py makes it): 0.25 s and 33 MB in all, 20 of them for an empty file.
# Files of up to 20 MB made to hurt took 4 s and 111 MB at most, or met the limit and were answered "too_big".
CPU_SECONDS = 20
DATA_BYTES = 150 << 20


class NotACalendar(ValueError):
    """The bytes are not an iCalendar file."""


# What a broken entry can raise on its way through here. Each entry has its own `except`, so it costs only itself.
_BROKEN = (ValueError, LookupError, TypeError, AttributeError, ArithmeticError)


class _TooOften(Exception):
    """A rule that repeats more often than daily, or one that costs too much to count."""


class _OutOfTime(BaseException):
    """The child's processor time is used up. Not an Exception, so that no entry's own `except` can hold it."""


# -- the cut --

_CALENDAR = re.compile(rb"^[ \t]*BEGIN:VCALENDAR", re.IGNORECASE | re.MULTILINE)
_MARK = re.compile(rb"\n(?:(BEGIN|END):([A-Z0-9-]+)"
                   rb"|(DTSTART|DTEND|DUE|DURATION|RRULE|RDATE|RECURRENCE-ID)[;:]([^\n]*))", re.IGNORECASE)
_DAY = re.compile(rb"(?:^|:)(\d{8})(?:T\d{4}(?:\d\d)?Z?)?\s*$")
_SHORT = re.compile(rb"^\s*\+?P(?:\d{1,2}D)?(?:T[0-9HMS]{1,12})?\s*$", re.IGNORECASE)   # a duration under 100 days
_ENTRIES = (b"VEVENT", b"VTODO")
_TOP = {*_ENTRIES, b"VTIMEZONE", b"VJOURNAL", b"VFREEBUSY", b"VAVAILABILITY"}     # never inside one another


def _digits(day: date) -> bytes:
    return b"%04d%02d%02d" % (day.year, day.month, day.day)


def _away(seen: dict[bytes, bytes], low: bytes, far: bytes, high: bytes) -> bool:
    """Whether an entry is clearly outside the window, from the raw text of its dates. False when in doubt."""
    if seen.keys() & {b"RRULE", b"RDATE", b"RECURRENCE-ID"}:
        return False
    days = {}
    for name in (b"DTSTART", b"DTEND", b"DUE"):
        if name in seen:
            found = _DAY.search(seen[name])
            if not found:
                return False
            days[name] = found.group(1)
    if not days:
        return False
    if min(days.values()) > high:
        return True
    if b"DURATION" in seen:
        return _SHORT.match(seen[b"DURATION"]) is not None and max(days.values()) < far
    return max(days.values()) < low


def _cut(data: bytes, begin: int, low: date, high: date) -> tuple[list[tuple[bytes, int, int]], bytes, int, bool]:
    """(the entries and time zones worth reading as (kind, from, to), the calendar's own lines, how many entries
    broke off before their end, whether the file has its own end)."""
    low_digits, high_digits, far_digits = _digits(low), _digits(high), _digits(max(low - timedelta(days=100), date.min))
    found: list[tuple[bytes, int, int]] = []
    own: list[bytes] = []
    kind, at, broken, last, ended = b"", 0, 0, begin, False
    seen: dict[bytes, bytes] = {}
    for mark in _MARK.finditer(data, begin):
        what = mark.group(1)
        if what is None:
            if kind in _ENTRIES:
                seen.setdefault(mark.group(3).upper(), mark.group(4))
            continue
        name = mark.group(2).upper()
        if name == b"VCALENDAR":                        # a file can hold several, one after the other
            ended = what.upper() == b"END"
        if name not in _TOP:
            continue
        if what.upper() == b"BEGIN":
            if kind:                                    # the one before never ended, and costs only itself
                broken += kind in _ENTRIES
            elif len(own) < 50:
                own.append(data[last:min(mark.start(), last + MAX_LINE)])
            kind, at, seen = name, mark.end(), {}
        elif name == kind:
            if kind == b"VTIMEZONE" or kind in _ENTRIES and not _away(seen, low_digits, far_digits, high_digits):
                found.append((kind, at, mark.start()))
            kind, last = b"", mark.end()
    if kind:
        broken += kind in _ENTRIES
    else:
        own.append(data[last:last + MAX_LINE])
    return found, b"\n".join(own), broken, ended


# -- lines and values --

_FOLD = re.compile(rb"\r*\n[ \t]")
_NAME = re.compile(rb"([A-Za-z0-9-]+)[ \t]*(?=[;:])")
_PARAM = re.compile(r';[ \t]*([A-Za-z0-9-]+)=((?:"[^"]*"|[^";:])*)')
# A date holds no colon, so what is before the last one is parameters. "TZID=(UTC-08:00) Pacific Time" should be in
# quotes and often is not.
_DATES = re.compile(r"DTSTART|DTEND|DUE|RECURRENCE-ID|RDATE|EXDATE")
_DATE_PARAM = re.compile(r';[ \t]*([A-Za-z0-9-]+)=((?:"[^"]*"|[^";])*)')
_ESCAPE = re.compile(r"\\(.)", re.DOTALL)
_CARET = {"^n": "\n", "^^": "^", "^'": '"'}
_LISTS = ("RDATE", "EXDATE")
# What is read of every entry that is kept, to say when it is; the rest is read only for those that are shown.
_WHEN = re.compile(r"DTSTART|DTEND|DUE|DURATION|RRULE|RDATE|EXDATE|RECURRENCE-ID|UID|SEQUENCE|STATUS|COMPLETED"
                   r"|PERCENT-COMPLETE|SUMMARY|ATTENDEE|X-MICROSOFT-CDO-ALLDAYEVENT")
_CONFERENCE = re.compile(r"CONFERENCE|X-GOOGLE-CONFERENCE|X-MICROSOFT-[A-Z-]*MEETING[A-Z-]*")
_WHAT = re.compile(r"SUMMARY|DESCRIPTION|X-ALT-DESC|LOCATION|URL|ORGANIZER|ATTENDEE|TRANSP"
                   rf"|X-MICROSOFT-CDO-BUSYSTATUS|{_CONFERENCE.pattern}")
_ALARM = re.compile("ACTION|TRIGGER")
_CALENDAR_LINES = re.compile("X-WR-CALNAME|NAME|X-WR-TIMEZONE|PRODID")
_ZONE_NAME = re.compile("TZID")
_ZONE_LINES = re.compile("DTSTART|TZOFFSETFROM|TZOFFSETTO|RRULE|RDATE")


def _decode(raw: bytes) -> str:
    """UTF-8, and what Windows calls Latin-1 for the files that are not. A cut leaves no half character behind."""
    try:
        return raw.decode()
    except UnicodeDecodeError as e:
        if e.start >= len(raw) - 3 and len(raw) >= MAX_LINE:
            return raw[:e.start].decode()
        return raw.decode("cp1252", "replace")


def _lines(chunk: bytes, wanted: re.Pattern, inside: str = "") -> Iterator[tuple[str, dict[str, str], str]]:
    """(NAME, parameters, value) of the wanted properties: the chunk's own, or with `inside` those of each
    component of that name directly in it, ended by ("END", {}, ""). Anything nested deeper is passed over."""
    depth, level, within = 0, 1 if inside else 0, not inside
    for raw in _FOLD.sub(b"", chunk).split(b"\n"):
        named = _NAME.match(raw)
        if not named:
            continue
        name = named.group(1).upper().decode()
        if name == "BEGIN":
            depth += 1
            if inside and depth == 1:
                within = raw[named.end() + 1:].strip().upper() == inside.encode()
            continue
        if name == "END":
            depth -= 1
            if inside and depth == 0 and within:
                within = False
                yield "END", {}, ""
            continue
        if not within or depth != level or not wanted.fullmatch(name):
            continue
        text = _decode(raw[named.end():].rstrip(b"\r")[:MAX_LIST if name in _LISTS else MAX_LINE])
        params: dict[str, str] = {}
        if _DATES.fullmatch(name):
            said, colon, value = text.rpartition(":")
            for param in _DATE_PARAM.finditer(said):
                params.setdefault(param.group(1).upper(), param.group(2).replace('"', ""))
            if colon:
                yield name, params, value
            continue
        at = 0
        while (param := _PARAM.match(text, at)) is not None:
            params.setdefault(param.group(1).upper(), param.group(2).replace('"', ""))
            at = param.end()
        if text[at:at + 1] == ":":
            yield name, params, text[at + 1:]
        elif ":" in text:                               # a parameter nobody could read: the value is still there
            yield name, params, text.partition(":")[2]


def _text(value: str) -> str:
    return _ESCAPE.sub(lambda m: "\n" if m.group(1) in "nN" else m.group(1), value)


_STAMP = re.compile(r"(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)(\d\d)?(Z)?)?")
_LENGTH = re.compile(r"([+-])?P(?:(\d{1,5})W)?(?:(\d{1,6})D)?(?:T(?:(\d{1,7})H)?(?:(\d{1,8})M)?(?:(\d{1,9})S)?)?")


def _stamp(value: str) -> tuple[date | datetime, bool]:
    """A DATE or a DATE-TIME as it is written, and whether it says it is in UTC. ValueError when it is neither."""
    found = _STAMP.fullmatch(value.strip().upper())
    if not found:
        raise ValueError("not a date")
    day = date(int(found.group(1)), int(found.group(2)), int(found.group(3)))
    if found.group(4) is None:
        return day, False
    hour, minute, second = int(found.group(4)), int(found.group(5)), min(int(found.group(6) or 0), 59)
    if (hour, minute, second) == (24, 0, 0):            # some write the end of a day so
        return datetime.combine(day, time()) + timedelta(days=1), found.group(7) is not None
    return datetime.combine(day, time(hour, minute, second)), found.group(7) is not None


def _length(value: str) -> timedelta:
    found = _LENGTH.fullmatch(value.strip().upper())
    if not found or not any(found.groups()[1:]):
        raise ValueError("not a duration")
    weeks, days, hours, minutes, seconds = (int(n or 0) for n in found.groups()[1:])
    length = timedelta(weeks=weeks, days=days, hours=hours, minutes=minutes, seconds=seconds)
    return -length if found.group(1) == "-" else length


def _is_date(when) -> bool:
    return not isinstance(when, datetime)


def _epoch(wall: datetime, zone: tzinfo) -> float:
    return wall.replace(tzinfo=zone).timestamp()


def _wall(epoch: float, zone: tzinfo) -> datetime:
    return datetime.fromtimestamp(epoch, zone).replace(tzinfo=None, fold=0)


# -- rules --

_DAYS = {"MO": 0, "TU": 1, "WE": 2, "TH": 3, "FR": 4, "SA": 5, "SU": 6}
_BYDAY = re.compile(r"([+-]?\d{1,2})?(MO|TU|WE|TH|FR|SA|SU)")


def _numbers(parts: dict[str, str], name: str, most: int, least: int = 1) -> frozenset[int]:
    found = {int(n) for n in parts.get(name, "").split(",") if n.strip()}
    if any(not least <= abs(n) <= most for n in found):
        raise ValueError("a rule's number is out of its range")
    return frozenset(found)


class _Rule:
    """One RRULE as a test on a day, so that only the days asked for are looked at. Days are ordinals
    (`date.toordinal`), which have no edge to fall off at the year 1. ValueError for a rule that makes no sense."""

    def __init__(self, value: str, first: date | datetime):
        if len(value) > MAX_RULE:
            raise ValueError("a rule this long is not one")
        parts = {}
        for part in value.upper().split(";"):
            name, _, given = part.partition("=")
            parts.setdefault(name.strip(), given.strip())
        self.freq = parts.get("FREQ", "")
        if self.freq in ("SECONDLY", "MINUTELY", "HOURLY"):
            raise _TooOften
        if self.freq not in ("DAILY", "WEEKLY", "MONTHLY", "YEARLY") or parts.get("RSCALE", "GREGORIAN") != "GREGORIAN":
            raise ValueError("not a rule this can follow")
        self.first = first
        self.start = first.toordinal()
        self.interval = max(1, int(parts.get("INTERVAL") or 1))
        count = int(parts.get("COUNT") or 0)
        self.count = count if count > 0 else None
        self.until = _stamp(parts["UNTIL"]) if parts.get("UNTIL") else None
        self.week_start = _DAYS[parts.get("WKST") or "MO"]
        self.months = _numbers(parts, "BYMONTH", 12)
        self.month_days = _numbers(parts, "BYMONTHDAY", 31)
        self.year_days = _numbers(parts, "BYYEARDAY", 366)
        self.weeks = _numbers(parts, "BYWEEKNO", 53)
        self.positions = _numbers(parts, "BYSETPOS", 366)
        self.weekdays: set[int] = set()
        self.nth: set[tuple[int, int]] = set()          # (2, 1): the second Tuesday
        for item in filter(None, (s.strip() for s in parts.get("BYDAY", "").split(","))):
            found = _BYDAY.fullmatch(item)
            if not found:
                raise ValueError("not a weekday")
            n, day = int(found.group(1) or 0), _DAYS[found.group(2)]
            if n and (self.freq == "MONTHLY" or self.freq == "YEARLY" and not self.weeks):
                self.nth.add((n, day))
            else:
                self.weekdays.add(day)
        # Every period of these gives an occurrence, so a COUNT that ran out long ago needs no walk to say so.
        self.steady = not (self.months or self.month_days or self.year_days or self.weeks or self.positions) and (
            self.freq == "WEEKLY" or self.freq == "DAILY" and not self.weekdays)
        if not (self.weeks or self.year_days or self.month_days or self.weekdays or self.nth):
            if self.freq == "WEEKLY":
                self.weekdays = {first.weekday()}
            elif self.freq != "DAILY":
                self.month_days = frozenset((first.day,))
                if self.freq == "YEARLY" and not self.months:
                    self.months = frozenset((first.month,))
        self.times = [None]
        if not _is_date(first):
            hours = _numbers(parts, "BYHOUR", 23, 0) or {first.hour}
            minutes = _numbers(parts, "BYMINUTE", 59, 0) or {first.minute}
            seconds = {min(s, 59) for s in _numbers(parts, "BYSECOND", 60, 0)} or {first.second}
            if len(hours) * len(minutes) * len(seconds) > TIMES_A_DAY:
                raise _TooOften
            self.times = [time(h, m, s) for h in sorted(hours) for m in sorted(minutes) for s in sorted(seconds)]

    def _period(self, day: int) -> int:
        """The number of the day's day, week, month or year."""
        if self.freq == "DAILY":
            return day
        if self.freq == "WEEKLY":
            return (day - 1 - self.week_start) // 7     # day 1 was a Monday
        on = date.fromordinal(day)
        return on.year if self.freq == "YEARLY" else on.year * 12 + on.month - 1

    def _bounds(self, period: int) -> tuple[int, int]:
        """The first and the last day of a period."""
        if self.freq == "DAILY":
            return period, period
        if self.freq == "WEEKLY":
            start = period * 7 + 1 + self.week_start
            return start, start + 6
        if self.freq == "YEARLY":
            return date(period, 1, 1).toordinal(), date(period, 12, 31).toordinal()
        year, month = divmod(period, 12)
        start = date(year, month + 1, 1).toordinal()
        return start, start + monthrange(year, month + 1)[1] - 1

    def _gives(self, day: date) -> bool:
        if self.months and day.month not in self.months:
            return False
        weekday = day.weekday()
        if self.weekdays and not self.nth and weekday not in self.weekdays:
            return False
        if self.month_days or self.nth and (self.freq == "MONTHLY" or self.months):
            days = monthrange(day.year, day.month)[1]
        if self.month_days and day.day not in self.month_days and day.day - days - 1 not in self.month_days:
            return False
        if self.year_days or self.nth and self.freq == "YEARLY" and not self.months:
            begins = date(day.year, 1, 1).toordinal()
            in_year, year_length = day.toordinal() - begins + 1, date(day.year, 12, 31).toordinal() - begins + 1
        if self.year_days and in_year not in self.year_days and in_year - year_length - 1 not in self.year_days:
            return False
        if self.weeks and not self.weeks & self._week(day):
            return False
        if self.nth and weekday not in self.weekdays:
            if self.freq == "MONTHLY" or self.months:
                at, length = day.day, days
            else:
                at, length = in_year, year_length
            return (((at - 1) // 7 + 1, weekday) in self.nth or (-((length - at) // 7 + 1), weekday) in self.nth)
        return True

    def _week(self, day: date) -> set[int]:
        """The number of the day's week, from the front and from the back of the year the week belongs to."""
        def first_week(year: int) -> int:               # the first week with at least four days in the year
            new_year = date(year, 1, 1).toordinal()
            into = (new_year - 1 - self.week_start) % 7
            return new_year - into + (7 if into > 3 else 0)
        at, year = day.toordinal(), day.year
        starts = first_week(year)
        if at < starts:
            starts, ends = first_week(max(year - 1, 1)), starts
        else:
            ends = first_week(min(year + 1, 9999))
            if at >= ends:
                starts, ends = ends, first_week(min(year + 2, 9999))
        week = (at - starts) // 7 + 1
        return {week, week - (ends - starts) // 7 - 1}

    def between(self, low: int, high: int, budget: list[int]) -> Iterator[date | datetime]:
        """Its occurrences on the days from `low` to `high`, as wall times. UNTIL is the caller's to look at, who
        knows the zone. `budget[0]` is how many more days the rules with a COUNT may walk."""
        begins, last = self._period(self.start), self._period(max(high, 1))
        if self.count and self.steady:
            ran_out = begins + (self.count + 1) * self.interval
            if ran_out < last and self._bounds(ran_out)[1] < low:
                return
        period = begins
        if not self.count and low > self.start:
            period += max(0, self._period(low) - begins + self.interval - 1) // self.interval * self.interval
        whole, given = self.count is not None or bool(self.positions), 0
        while period <= last:
            start, end = self._bounds(period)
            period += self.interval
            if self.count:
                budget[0] -= end - start + 1
                if budget[0] < 0:
                    raise _TooOften
            if not whole:
                start, end = max(start, low), min(end, high)
            days = [on for on in map(date.fromordinal, range(max(start, 1), end + 1)) if self._gives(on)]
            walls = [on if at is None else datetime.combine(on, at) for on in days for at in self.times]
            if self.positions:
                walls = [w for i, w in enumerate(walls) if self.positions & {i + 1, i - len(walls)}]
            for wall in walls:
                if wall < self.first:
                    continue
                given += 1
                if self.count and given > self.count:
                    return
                if low <= wall.toordinal() <= high:
                    yield wall

    def ended(self, wall: date | datetime, zone: tzinfo) -> bool:
        """Whether `wall` is after the rule's UNTIL. A day as the end counts whole; UTC is compared as an instant."""
        if self.until is None:
            return False
        until, utc = self.until
        if _is_date(until) or _is_date(wall):
            return wall.toordinal() > until.toordinal()
        return _epoch(wall, zone) > _epoch(until, UTC) if utc else wall > until


# -- time zones --

# Windows' names for time zones, which Outlook and Exchange write, without the words "Standard Time" (Unicode CLDR,
# windowsZones, territory 001, a renamed place by its new name; the last five are names Windows no longer gives).
_WINDOWS_TABLE = """
    AUS Central=Australia/Darwin; AUS Eastern=Australia/Sydney; Afghanistan=Asia/Kabul;
    Alaskan=America/Anchorage; Aleutian=America/Adak; Altai=Asia/Barnaul; Arab=Asia/Riyadh;
    Arabian=Asia/Dubai; Arabic=Asia/Baghdad; Argentina=America/Argentina/Buenos_Aires;
    Astrakhan=Europe/Astrakhan; Atlantic=America/Halifax; Aus Central W.=Australia/Eucla;
    Azerbaijan=Asia/Baku; Azores=Atlantic/Azores; Bahia=America/Bahia; Bangladesh=Asia/Dhaka;
    Belarus=Europe/Minsk; Bougainville=Pacific/Bougainville; Canada Central=America/Regina;
    Cape Verde=Atlantic/Cape_Verde; Caucasus=Asia/Yerevan; Cen. Australia=Australia/Adelaide;
    Central America=America/Guatemala; Central Asia=Asia/Bishkek; Central Brazilian=America/Cuiaba;
    Central Europe=Europe/Budapest; Central European=Europe/Warsaw; Central Pacific=Pacific/Guadalcanal;
    Central=America/Chicago; Central (Mexico)=America/Mexico_City; Chatham Islands=Pacific/Chatham;
    China=Asia/Shanghai; Cuba=America/Havana; Dateline=Etc/GMT+12; E. Africa=Africa/Nairobi;
    E. Australia=Australia/Brisbane; E. Europe=Europe/Chisinau; E. South America=America/Sao_Paulo;
    Easter Island=Pacific/Easter; Eastern=America/New_York; Eastern (Mexico)=America/Cancun;
    Egypt=Africa/Cairo; Ekaterinburg=Asia/Yekaterinburg; FLE=Europe/Kyiv; Fiji=Pacific/Fiji;
    GMT=Europe/London; GTB=Europe/Bucharest; Georgian=Asia/Tbilisi; Greenland=America/Nuuk;
    Greenwich=Atlantic/Reykjavik; Haiti=America/Port-au-Prince; Hawaiian=Pacific/Honolulu;
    India=Asia/Kolkata; Iran=Asia/Tehran; Israel=Asia/Jerusalem; Jordan=Asia/Amman;
    Kaliningrad=Europe/Kaliningrad; Korea=Asia/Seoul; Libya=Africa/Tripoli; Line Islands=Pacific/Kiritimati;
    Lord Howe=Australia/Lord_Howe; Magadan=Asia/Magadan; Magallanes=America/Punta_Arenas;
    Marquesas=Pacific/Marquesas; Mauritius=Indian/Mauritius; Middle East=Asia/Beirut;
    Montevideo=America/Montevideo; Morocco=Africa/Casablanca; Mountain=America/Denver;
    Mountain (Mexico)=America/Mazatlan; Myanmar=Asia/Yangon; N. Central Asia=Asia/Novosibirsk;
    Namibia=Africa/Windhoek; Nepal=Asia/Kathmandu; New Zealand=Pacific/Auckland;
    Newfoundland=America/St_Johns; Norfolk=Pacific/Norfolk; North Asia East=Asia/Irkutsk;
    North Asia=Asia/Krasnoyarsk; North Korea=Asia/Pyongyang; Omsk=Asia/Omsk; Pacific SA=America/Santiago;
    Pacific=America/Los_Angeles; Pacific (Mexico)=America/Tijuana; Pakistan=Asia/Karachi;
    Paraguay=America/Asuncion; Qyzylorda=Asia/Qyzylorda; Romance=Europe/Paris;
    Russia Time Zone 10=Asia/Srednekolymsk; Russia Time Zone 11=Asia/Kamchatka;
    Russia Time Zone 3=Europe/Samara; Russian=Europe/Moscow; SA Eastern=America/Cayenne;
    SA Pacific=America/Bogota; SA Western=America/La_Paz; SE Asia=Asia/Bangkok; Saint Pierre=America/Miquelon;
    Sakhalin=Asia/Sakhalin; Samoa=Pacific/Apia; Sao Tome=Africa/Sao_Tome; Saratov=Europe/Saratov;
    Singapore=Asia/Singapore; South Africa=Africa/Johannesburg; South Sudan=Africa/Juba;
    Sri Lanka=Asia/Colombo; Sudan=Africa/Khartoum; Syria=Asia/Damascus; Taipei=Asia/Taipei;
    Tasmania=Australia/Hobart; Tocantins=America/Araguaina; Tokyo=Asia/Tokyo; Tomsk=Asia/Tomsk;
    Tonga=Pacific/Tongatapu; Transbaikal=Asia/Chita; Turkey=Europe/Istanbul;
    Turks And Caicos=America/Grand_Turk; US Eastern=America/Indiana/Indianapolis;
    US Mountain=America/Phoenix; UTC+12=Etc/GMT-12; UTC+13=Etc/GMT-13; UTC-02=Etc/GMT+2; UTC-08=Etc/GMT+8;
    UTC-09=Etc/GMT+9; UTC-11=Etc/GMT+11; Ulaanbaatar=Asia/Ulaanbaatar; Venezuela=America/Caracas;
    Vladivostok=Asia/Vladivostok; Volgograd=Europe/Volgograd; W. Australia=Australia/Perth;
    W. Central Africa=Africa/Lagos; W. Europe=Europe/Berlin; W. Mongolia=Asia/Hovd; West Asia=Asia/Tashkent;
    West Bank=Asia/Hebron; West Pacific=Pacific/Port_Moresby; Yakutsk=Asia/Yakutsk; Yukon=America/Whitehorse;
    Armenian=Asia/Yerevan; Kamchatka=Asia/Kamchatka; Mexico=America/Mexico_City; Mexico 2=America/Mazatlan;
    Mid-Atlantic=Etc/GMT+2
"""
# The names Windows shows a person, "(UTC-08:00) Pacific Time (US & Canada)", for the zones that are not a list of
# cities; those that are ("Amsterdam, Berlin, Bern, Rome") are found by a city.
_SHOWN_TABLE = """
    Pacific Time (US & Canada)=America/Los_Angeles; Mountain Time (US & Canada)=America/Denver;
    Central Time (US & Canada)=America/Chicago; Eastern Time (US & Canada)=America/New_York;
    Atlantic Time (Canada)=America/Halifax; Pacific Time=America/Los_Angeles; Mountain Time=America/Denver;
    Central Time=America/Chicago; Eastern Time=America/New_York; Alaska=America/Anchorage;
    Hawaii=Pacific/Honolulu; Arizona=America/Phoenix; Indiana (East)=America/Indiana/Indianapolis;
    Saskatchewan=America/Regina; Baja California=America/Tijuana; Lord Howe Island=Australia/Lord_Howe;
    Saint Pierre and Miquelon=America/Miquelon; Turks and Caicos=America/Grand_Turk;
    Coordinated Universal Time=UTC
"""
_STANDARD = re.compile(r"\s+(?:standard|daylight|summer) time\b", re.IGNORECASE)
_OFFSET = re.compile(r"\(?\s*(?:UTC|GMT)\b\s*(?:([+-])(\d{1,2}):?(\d\d)?)?\s*\)?\s*(.*)", re.IGNORECASE | re.DOTALL)
_ZONE_KEY = re.compile(r"[A-Za-z0-9_+-]{1,40}(?:/[A-Za-z0-9_+-]{1,40}){0,3}")


def _table(text: str) -> dict[str, str]:
    pairs = (row.strip().split("=") for row in text.split(";"))
    return {" ".join(name.lower().split()): zone for name, zone in pairs}


@functools.cache
def _windows() -> dict[str, str]:
    return _table(_WINDOWS_TABLE)


@functools.cache
def _shown() -> dict[str, str]:
    return {**_windows(), **_table(_SHOWN_TABLE)}


@functools.cache
def _cities() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for key in sorted(zoneinfo.available_timezones()):
        if "/" in key and not key.startswith("Etc/"):
            found.setdefault(key.rpartition("/")[2].replace("_", " ").lower(), []).append(key)
    return found


@functools.lru_cache(maxsize=256)
def _iana(name: str) -> tzinfo | None:
    if not _ZONE_KEY.fullmatch(name):
        return None
    try:
        return zoneinfo.ZoneInfo(name)
    except (LookupError, ValueError, OSError):          # OSError: "America" is a folder
        return None


def _named(name: str) -> tzinfo | None:
    """The zone a TZID means by its name alone: an IANA name, one behind a vendor's prefix
    ("/example.org/Tzfile/Europe/Berlin"), or one of Windows' two ways to say it."""
    zone = _iana(name)
    if zone:
        return zone
    if "/" in name:
        parts = name.strip("/").split("/")[-6:]
        for i in range(len(parts) - 1):
            zone = _iana("/".join(parts[i:]))
            if zone:
                return zone
        return UTC if parts[-1].upper() == "UTC" else None      # Exchange: tzone://Microsoft/Utc
    plain = " ".join(_STANDARD.sub("", name).lower().split())
    key = _windows().get(plain)
    if not key:
        prefix = _OFFSET.fullmatch(name)
        key = _shown().get(" ".join((prefix.group(4) if prefix else name).lower().split()))
    return _iana(key) if key else None


def _guessed(name: str) -> tzinfo | None:
    """What is left of a name nobody knows: "(UTC+01:00) Bern, Rom, Wien" by a city whose clock agrees, else the
    offset alone."""
    prefix = _OFFSET.fullmatch(name)
    if not prefix:
        return None
    offset = timedelta(hours=min(int(prefix.group(2) or 0), 14), minutes=min(int(prefix.group(3) or 0), 59))
    offset = -offset if prefix.group(1) == "-" else offset
    for city in prefix.group(4).split(","):
        for key in _cities().get(re.sub(r"\(.*?\)", "", city).strip().lower(), ()):
            zone = _iana(key)
            if zone and offset in (datetime(2026, month, 15, tzinfo=zone).utcoffset() for month in (1, 7)):
                return zone
    return timezone(offset)


class _FileZone(tzinfo):
    """A time zone the file spells out itself (VTIMEZONE), for a name nobody knows ("Customized Time Zone")."""

    def __init__(self, chunk: bytes):
        self.changes: list[tuple[datetime, timedelta, timedelta, _Rule | None]] = []   # onset, from, to, rule
        self.years: dict[int, list[tuple[datetime, timedelta]]] = {}
        for kind in ("STANDARD", "DAYLIGHT"):
            got: dict[str, str] = {}
            onsets: list[str] = []
            for name, _, value in _lines(chunk, _ZONE_LINES, kind):
                if name == "RDATE":
                    onsets += value.split(",")
                elif name != "END":
                    got.setdefault(name, value)
                else:
                    self._add(got, onsets)
                    got, onsets = {}, []
        if not self.changes:
            raise ValueError("a time zone with no offset")
        self.changes.sort(key=lambda c: c[0])
        # The changes that happen once, and the last ones of a rule that ended, for a time long after them.
        self.settled = [(onset, to) for onset, _, to, _ in self.changes]
        for _, _, to, rule in self.changes:
            if rule and rule.until:
                year = rule.until[0].year
                self.settled += [(w, to) for y in (year - 1, year) for w in self._of(rule, y)]
        self.settled.sort(key=lambda c: c[0])

    def _add(self, got: dict[str, str], onsets: list[str]) -> None:
        def offset(value: str) -> timedelta:
            found = re.fullmatch(r"([+-]?)(\d{1,2})(\d\d)(\d\d)?", value.strip())
            if not found or int(found.group(2)) > 23:
                raise ValueError("not an offset")
            amount = timedelta(hours=int(found.group(2)), minutes=int(found.group(3)), seconds=int(found.group(4) or 0))
            return -amount if found.group(1) == "-" else amount
        to = offset(got["TZOFFSETTO"])
        before = offset(got.get("TZOFFSETFROM", got["TZOFFSETTO"]))
        for value in [got["DTSTART"], *onsets]:
            onset, _ = _stamp(value)
            onset = datetime.combine(onset, time()) if _is_date(onset) else onset
            rule = None
            if value is got["DTSTART"] and got.get("RRULE"):
                try:
                    rule = _Rule(got["RRULE"], onset)
                except (_TooOften, ValueError):
                    rule = None
            self.changes.append((onset, before, to, rule))

    def _of(self, rule: _Rule, year: int) -> list[datetime]:
        if not 1 <= year <= 9999:
            return []
        days = date(year, 1, 1).toordinal(), date(year, 12, 31).toordinal()
        try:
            return [w for w in rule.between(*days, [400 * 366]) if not rule.ended(w, UTC)]
        except _TooOften:
            return []

    def at(self, wall: datetime) -> timedelta:
        """The offset at a wall time: that of the last change before it."""
        for year in (wall.year, wall.year - 1):
            if year not in self.years:
                self.years[year] = sorted(
                    [(w, to) for _, _, to, rule in self.changes if rule for w in self._of(rule, year)]
                    + [(onset, to) for onset, _, to, _ in self.changes if onset.year == year], key=lambda c: c[0])
            passed = [to for onset, to in self.years[year] if onset <= wall]
            if passed:
                return passed[-1]
        passed = [to for onset, to in self.settled if onset <= wall]
        return passed[-1] if passed else self.changes[0][1]

    def utcoffset(self, dt):
        return self.at(dt.replace(tzinfo=None))

    def dst(self, dt):
        return None

    def tzname(self, dt):
        return None

    def fromutc(self, dt):
        wall = dt.replace(tzinfo=None)
        return dt + self.at(wall + self.at(wall))


class _Zones:
    """What a TZID means in this file. `machine` is the person's own zone; a time with no zone is in the one the
    calendar says it is shown in (X-WR-TIMEZONE) or else in the machine's."""

    def __init__(self, machine: tzinfo, shown_in: str):
        self.machine = machine
        self.floating = (_named(shown_in.strip()) if shown_in.strip() else None) or machine
        self.chunks: dict[str, bytes] = {}
        self.known: dict[str, tzinfo] = {}

    def add(self, chunk: bytes) -> None:
        for name, _, value in _lines(chunk, _ZONE_NAME):
            if len(self.chunks) < 500:
                self.chunks.setdefault(_text(value).strip(), chunk)

    def of(self, tzid: str) -> tzinfo:
        """The zone of a TZID. One that nobody can place is taken as the machine's own: the time on the wall is
        then right for a meeting where the person is, and that is the best guess there is."""
        tzid = tzid.strip()
        zone = self.known.get(tzid)
        if zone is None:
            zone = _named(tzid[:200])
            if zone is None and tzid in self.chunks:
                try:
                    zone = _FileZone(self.chunks[tzid])
                except (ValueError, LookupError, OverflowError):
                    zone = None
            zone = zone or _guessed(tzid[:200]) or self.machine
            if len(self.known) < 5000:
                self.known[tzid] = zone
        return zone

    def when(self, params: dict[str, str], value: str) -> tuple[date | datetime, tzinfo]:
        wall, utc = _stamp(value)
        if _is_date(wall):
            return wall, self.machine
        if params.get("VALUE", "").upper() == "DATE":
            return wall.date(), self.machine
        return wall, UTC if utc else self.of(params["TZID"]) if params.get("TZID", "").strip() else self.floating


# -- one entry --

_FREE = re.compile(r"free", re.IGNORECASE)
_PARTSTAT = {"ACCEPTED": "yes", "DECLINED": "no", "TENTATIVE": "maybe", "NEEDS-ACTION": "waiting", "": "waiting"}
_ASSIGNMENT = re.compile(r"event-(?:sub-)?assignment\b")
_OPENS = re.compile(r"\bopens(?: for \w+)?\)?$")       # Moodle: "Quiz 1 opens", "Peer review (opens for submissions)"


def _address(params: dict[str, str], value: str) -> str:
    """Who an ORGANIZER or an ATTENDEE is. iCloud writes a path of its own there, and the address as EMAIL."""
    return (params.get("EMAIL") or re.sub(r"^\s*mailto:", "", value, flags=re.IGNORECASE)).strip().lower()


class _Entry:
    """One VEVENT or VTODO as far as it says when it is and whether it counts. What it says is read later
    (`_Reader.facts`), for the ones that are in the window."""

    def __init__(self, reader: _Reader, kind: bytes, chunk: bytes):
        self.chunk, self.todo = chunk, kind == b"VTODO"
        one: dict[str, tuple[dict[str, str], str]] = {}
        self.rules: list[str] = []
        dates: dict[str, list] = {"RDATE": [], "EXDATE": []}
        answer = ""
        zones = reader.zones
        for name, params, value in _lines(chunk, _WHEN):
            if name == "RRULE":
                self.rules += [value] if value.strip() else []
            elif name in dates:
                dates[name] += [(params, v) for v in value.split(",") if v.strip()]
            elif name == "ATTENDEE":
                if reader.me and _address(params, value) == reader.me:
                    answer = params.get("PARTSTAT", "").upper()
            else:
                one.setdefault(name, (params, value))
        start = one.get("DTSTART") or one.get("RECURRENCE-ID")     # a cancelled occurrence may not say its start
        if self.todo:
            if "DUE" not in one:                        # nothing to hand in at any time: not a thing of a day
                raise _Pass
            start = start if self.rules and start else one["DUE"]
        if start is None:
            raise ValueError("no start")
        self.start, self.zone = zones.when(*start)
        self._ends(zones, one)
        title = _text(one.get("SUMMARY", ({}, ""))[1][:1000]).strip()
        status = one.get("STATUS", ({}, ""))[1].strip().upper()
        done = self.todo and (status == "COMPLETED" or "COMPLETED" in one
                              or one.get("PERCENT-COMPLETE", ({}, ""))[1].strip() == "100")
        self.gone = status == "CANCELLED" or done or answer == "DECLINED" or bool(_FREE.fullmatch(title))
        self.opens = reader.moodle and _OPENS.search(title) is not None
        uid = _text(one.get("UID", ({}, ""))[1]).strip()
        self.uid = ("todo " if self.todo else "") + (uid or f"{start[1].strip()} {title}")
        try:
            self.sequence = int(one["SEQUENCE"][1][:12])
        except (LookupError, ValueError):
            self.sequence = -1
        self.replaces, self.onwards = None, False
        if "RECURRENCE-ID" in one:
            params, value = one["RECURRENCE-ID"]
            self.replaces = zones.when(params, value)
            self.onwards = params.get("RANGE", "").upper() == "THISANDFUTURE"
        self.more: list = []                            # (wall, zone, its own length or None)
        for params, value in dates["RDATE"]:
            with contextlib.suppress(*_BROKEN):
                self.more.append(self._extra(zones, params, value))
        self.excluded: set[float | date] = set()
        for params, value in dates["EXDATE"]:
            with contextlib.suppress(*_BROKEN):
                self.excluded.add(self.key(*zones.when(params, value)))

    def _extra(self, zones: _Zones, params: dict[str, str], value: str) -> tuple:
        """One RDATE: a date, a time, or a PERIOD, which is a start with an end or a length of its own."""
        begins, _, ends = value.partition("/")
        wall, zone = zones.when(params, begins)
        if not ends:
            return wall, zone, None
        if "P" in ends.upper():
            return wall, zone, _length(ends)
        return wall, zone, timedelta(seconds=_epoch(*zones.when(params, ends)) - _epoch(wall, zone))

    def _ends(self, zones: _Zones, one: dict) -> None:
        """Its end: DTEND (DUE for a to-do), else its DURATION, else a day for a date and nothing for a time. An end
        before the start is the start."""
        self.moment, self.midnights = self.todo, False
        ending = one.get("DUE" if self.todo else "DTEND")
        self.end: tuple[date | datetime, tzinfo] | None = None
        if _is_date(self.start):
            self.length = timedelta(days=1)
            if ending:
                ends = zones.when(*ending)[0]
                last = ends.toordinal() - self.start.toordinal()
                # A to-do is due on its last day; an event's DTEND is the day after it.
                self.length = timedelta(days=max(1, last + self.todo))
            elif "DURATION" in one:
                self.length = timedelta(days=max(1, _length(one["DURATION"][1]).days))
            return
        self.length = timedelta(0)
        if ending:
            ends, zone = zones.when(*ending)
            if _is_date(ends):
                ends = datetime.combine(ends, time())
            self.end = ends, zone
            if zone is self.zone:
                self.length = ends - self.start
            else:                                       # a flight: the end is in the zone where it lands
                self.length = timedelta(seconds=_epoch(ends, zone) - _epoch(self.start, self.zone))
        elif "DURATION" in one:
            self.length = _length(one["DURATION"][1])
        if self.length < timedelta(0):
            self.length, self.end = timedelta(0), None
        midnight = time()
        if (one.get("X-MICROSOFT-CDO-ALLDAYEVENT", ({}, ""))[1].strip().upper() == "TRUE" and self.length.days
                and self.start.time() == midnight and not self.length % timedelta(days=1)):
            # Exchange writes some of its days as two midnights.
            self.start, self.end, self.midnights = self.start.date(), None, True

    def key(self, wall: date | datetime, zone: tzinfo) -> float | date:
        """How one occurrence is told from another of the same series: its instant, or its day. A day is also taken
        for a time in an all-day series, which some write. Where the days are written as midnights, one in UTC is
        still the day it begins in the series' own zone: east of Greenwich that is the next one."""
        if _is_date(wall):
            return wall
        if not _is_date(self.start):
            return _epoch(wall, zone)
        return (_wall(_epoch(wall, zone), self.zone) if self.midnights and zone is UTC else wall).date()


class _Pass(Exception):
    """An entry that has no place on a day, and is not broken either."""


# -- what an entry says --

_SERVICE_WORDS = re.compile(r"(?:\w+\s+)?microsoft\s+teams(?:[\s-]+\w+)?"     # "Réunion Microsoft Teams"
                            r"|(?:google\s+)?(?:teams|meet|zoom|webex|jitsi)(?:\s+(?:meeting|call))?", re.IGNORECASE)
_WEB = re.compile(r"https?://[^\s<>\"]+")
_WRAPPED = re.compile(r"https://(?:[a-z0-9-]+\.safelinks\.protection\.outlook\.com/\S{0,300}?[?&]url="
                      r"|www\.google\.com/url\?(?:\S{0,300}?&)?q=)([^\s&<>\"]{1,3000})", re.IGNORECASE)
# A tag's name has to end there: "<p.shah@acme.example>" in plain notes is an address and not a paragraph.
_TAGS = re.compile(r"</?(?:a|b|br|div|em|font|h[1-6]|html|html-blob|i|li|ol|p|span|strong|table|td|tr|u|ul)(?=[\s/>])"
                   r"[^<>]*>", re.IGNORECASE)
_BREAKS = re.compile(r"<(?:br|div|p|li|tr|h[1-6])(?=[\s/>])", re.IGNORECASE)
# What Google puts under an invitation stands between two such lines, "-::~:~::~:~...~::~:~::-".
_GOOGLE_BLOCK = re.compile(r"-::~[:~]+::-(?:.*?-::~[:~]+::-|.*)", re.DOTALL)
_RULE = re.compile(r"\s*[_\u2500-]{20,}\s*")
# The first words of the block Teams and Outlook put under an invitation, with or without a line above it. "Microsoft
# Teams meeting" is the block's when it stands alone: at the front of a sentence it is the organizer's.
_JOINING = re.compile(r"\s*(?:Microsoft Teams\s+(?:meeting\s*(?:$|[<(]\s*https?:)|Need help\?)|Join (?:Microsoft Teams "
                      r"Meeting\b|on your computer\b)|Click here to join the meeting\b)", re.IGNORECASE)
# How the other lines of that block begin. A link or the word "join" somewhere in a line says nothing: an agenda has
# them too.
_ABOUT_JOINING = re.compile(
    r"\s*(?:join(?:\s*:|\s+(?:the meeting now|on the web|(?:on|with) a video)\b)"
    r"|(?:(?:phone |video )?conference|meeting|video) ID\s*:|passcode\s*:|tenant key\s*:|alternate VTC\b"
    r"|download teams\b|or call in\b|dial in by phone\b|(?:find a )?local numbers?\b|reset (?:dial-in )?PIN\b"
    r"|(?:for organizers:\s*)?(?:meeting options|learn more(?: about teams)?|more info)\s*(?:$|[|<(])|need help\?"
    r"|[\w.-]{1,100}@m\.webex\.com|<?https://teams\.(?:microsoft|live)\.com/"
    r"|(?:\+\d|\(\d{3}\))[\d\s().,#-]{6})", re.IGNORECASE)


def _plain(value: str, spend: list[int]) -> str:
    """The text of a DESCRIPTION: other people's, and HTML as often as not."""
    if not _TAGS.search(value):
        return value
    if not _BREAKS.search(value):                       # words with a link in them, whose lines are lines
        value = value.replace("\n", "<br>")
    if spend[0] <= 0:
        return html.unescape(_TAGS.sub(" ", value))
    value = value[:HTML_CHARS]
    spend[0] -= len(value)
    return mailtext.convert(value, MAX_NOTES * 2, 0.3)[0]


def _without_block(text: str) -> str:
    """The notes without what Teams wrote under them about joining: what is between two long rules or, when those are
    gone, its own lines for as long as they go on. What is below it is the organizer's again, and stays: a line of
    the block too many costs nothing, and an agenda that is not there is never missed."""
    lines = text[:5 * MAX_NOTES].split("\n")
    begins = {i for i, line in enumerate(lines) if _JOINING.match(line)}
    if not begins:
        return text
    rules = [i for i, line in enumerate(lines) if _RULE.fullmatch(line)]
    ruled = set(rules)
    out: list[str] = []
    i = 0
    while i < len(lines):
        framed = i in ruled and not begins.isdisjoint((i + 1, i + 2, i + 3))
        if not framed and i not in begins:
            out.append(lines[i])
            i += 1
            continue
        closing = bisect.bisect_right(rules, i) if framed else len(rules)
        last = rules[closing] if closing < len(rules) else i
        # Teams draws a shorter rule inside its block, above the part about joining by phone.
        for j in range(last + 1, len(lines)):
            if j in ruled or j in begins or _ABOUT_JOINING.match(lines[j]):
                last = j
            elif lines[j].strip():
                break
        i = last + 1
    return "\n".join(out)


def _place(value: str, call: dict | None) -> str:
    """Where it is, without a call's address and without the name of a service the call already says."""
    value = _WEB.sub(lambda m: "" if calls.find_call(m.group(0)) else m.group(0), value)
    parts = [" ".join(p.split()).strip(" ,|-") for p in re.split(r"[;\n]", value)]
    return protocol.one_line(", ".join(p for p in parts if p and not (call and _SERVICE_WORDS.fullmatch(p))), MAX_PLACE)


_SPLIT = re.compile(r"_R\d{8}(?:T\d{6})?$")
# What Moodle writes behind the name of what is due, in English, and what is left of it. The day says "due" itself.
_MOODLE_ENDINGS = {" is due": "", " closes": "", " should be completed": "", " is due to be graded": " to be graded"}


def _moodle_name(title: str) -> str:
    for ending, left in _MOODLE_ENDINGS.items():
        if title.endswith(ending):
            return title.removesuffix(ending) + left
    return title


class _Reader:
    def __init__(self, data: bytes, start: float, end: float, machine: tzinfo, me: str, provider: str,
                 connection: str, calendar_id: str):
        self.start, self.end, self.provider, self.connection = start, end, provider.strip().lower(), connection
        self.dropped = 0
        self.walk, self.html = [WALK_DAYS], [HTML_TOTAL]
        margin = timedelta(days=2)                      # more than any two zones differ
        cut, own, self.dropped, ended = _cut(data, _CALENDAR.search(data).end(), _wall(start, machine).date() - margin,
                                             _wall(end, machine).date() + margin)
        # What a file that broke off has lost could have been on any day, so none of them is known to its end.
        self.until = end if ended else start
        about = {}
        for name, _, value in _lines(own, _CALENDAR_LINES):
            about.setdefault(name, _text(value[:1000]))
        self.name = protocol.one_line(about.get("X-WR-CALNAME") or about.get("NAME"))
        made_by = about.get("PRODID", "").lower()
        self.moodle = self.provider == "moodle" or "moodle" in made_by
        self.google = self.provider == "google" or not self.provider and "google calendar" in made_by
        # Google names a person's first calendar by their address, which is the one other way to know who they are.
        named = self.name.lower() if re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", self.name) else ""
        self.calendar_id = (calendar_id or me or named).strip()
        self.me = re.sub(r"^mailto:", "", (me or named or (calendar_id if "@" in calendar_id else "")).strip().lower())
        self.zones = _Zones(machine, about.get("X-WR-TIMEZONE", ""))
        for kind, a, b in cut:
            if kind == b"VTIMEZONE":
                self.zones.add(data[a:b])
        series: dict[str, list[_Entry]] = {}
        for kind, a, b in cut:
            if kind != b"VTIMEZONE":
                try:
                    entry = _Entry(self, kind, data[a:b])
                except _Pass:
                    continue
                except _BROKEN:
                    self.dropped += 1
                    continue
                series.setdefault(entry.uid, []).append(entry)
        # (start, end, first day and last day or None, the entry, its original start, whether it is one of a series)
        self.found: list[tuple] = []
        for entries in series.values():
            kept = len(self.found)
            try:
                for one in self.occurrences(entries):
                    if self.inside(one):
                        self.found.append(one)
            except _BROKEN:
                del self.found[kept:]
                self.dropped += 1
            if len(self.found) > 10 * MAX_EVENTS:
                self.trim()
        self.trim()

    def trim(self) -> None:
        self.found.sort(key=lambda one: one[:2])
        if len(self.found) > MAX_EVENTS:
            self.until = min(self.until, self.found[MAX_EVENTS][0])
            self.dropped += len(self.found) - MAX_EVENTS
            del self.found[MAX_EVENTS:]

    def inside(self, one: tuple) -> bool:
        start, end = one[:2]
        if start == end:                                # what is due as the last day ends is on that day
            return self.start <= start <= self.end
        return start < self.end and end > self.start

    # -- when --

    def occurrences(self, entries: list[_Entry]) -> Iterator[tuple]:
        """The occurrences of everything in the file with one UID, near the window."""
        masters = [e for e in entries if e.replaces is None]
        if masters:
            newest = max(e.sequence for e in masters)
            # The last of the same start wins; one UID on entries with starts of their own is a careless file's.
            masters = list({(e.start, bool(e.rules)): e for e in masters if e.sequence == newest}.values())
        changed: dict[float | date, _Entry] = {}
        for entry in entries:
            if entry.replaces is not None:
                whose = masters[0] if masters else entry
                key = whose.key(*entry.replaces)
                if isinstance(key, date) and not _is_date(entry.replaces[0]):
                    entry.replaces = key, whose.zone    # a day of the series, and its ref stays the one of that day
                if key not in changed or changed[key].sequence <= entry.sequence:
                    changed[key] = entry
        excluded: set[float | date] = set()
        for entry in masters:
            excluded |= entry.excluded
        onwards = sorted(((_instant(e.replaces), e) for e in changed.values() if e.onwards), key=lambda pair: pair[0])
        for entry in masters:
            yield from self.series(entry, changed, onwards)
        for key, entry in changed.items():
            if not entry.gone and key not in excluded:
                yield self.placed(entry, entry.start, entry.zone, entry.replaces, True, entry.length, entry.end)

    def series(self, entry: _Entry, changed: dict, onwards: list[tuple[float, _Entry]]) -> Iterator[tuple]:
        """The occurrences of one entry that nothing else in the file speaks for."""
        repeats = bool(entry.rules or entry.more)
        if entry.gone and not onwards:
            return
        if not repeats:
            if not entry.gone and entry.key(entry.start, entry.zone) not in changed:
                own = entry.start, entry.zone
                yield self.placed(entry, *own, own, False, entry.length, entry.end)
            return
        shifts = [timedelta(seconds=abs(_instant((e.start, e.zone)) - at)) for at, e in onwards]
        reach = min(max([entry.length, *(e.length for _, e in onwards)]) + max(shifts, default=timedelta(0)), REACH)
        for wall, zone, length in self.starts(entry, reach):
            key = entry.key(wall, zone)
            day = wall if _is_date(wall) else wall.date()
            if key in entry.excluded or day in entry.excluded or key in changed or day in changed:
                continue
            speaks = entry
            at = _instant((wall, zone))
            for since, later in onwards:
                if since <= at:
                    speaks = later
            if speaks.gone:
                continue
            if speaks is entry:
                length = entry.length if length is None else length
                yield self.placed(entry, wall, zone, (wall, zone), True, length, None)
                continue
            # This and all that follow were moved: as far as the one that says so was, by the clock on the wall.
            original = speaks.replaces
            if _is_date(wall) != _is_date(speaks.start) or _is_date(wall) != _is_date(original[0]):
                continue
            if _is_date(wall):
                moved = date.fromordinal(wall.toordinal() + speaks.start.toordinal() - original[0].toordinal())
            else:
                by = speaks.start - _wall(_epoch(*original), speaks.zone)
                moved = _wall(at, speaks.zone) + by
            yield self.placed(speaks, moved, speaks.zone, (wall, zone), True, speaks.length, None)

    def starts(self, entry: _Entry, reach: timedelta) -> Iterator[tuple]:
        """(wall, zone, its own length or None) of a series from `reach` before the window to its end, each once."""
        low = _wall(max(self.start - reach.total_seconds(), -6e10), entry.zone).toordinal() - 1
        high = _wall(self.end + reach.total_seconds(), entry.zone).toordinal() + 1
        rules = []
        for value in entry.rules:
            try:
                rule = _Rule(value, entry.start)
                if entry.midnights and rule.until:
                    until, utc = rule.until
                    rule.until = entry.key(until, UTC if utc else entry.zone), False
                rules.append(rule)
            except (_TooOften, ValueError, LookupError, OverflowError):
                self.dropped += 1                       # the rule goes; its first occurrence is still an event
        seen: set[float | date] = set()
        for wall, zone, length in entry.more:
            if _is_date(wall) and not _is_date(entry.start):
                wall, zone = datetime.combine(wall, entry.start.time()), entry.zone
            key = entry.key(wall, zone)
            if key not in seen:
                seen.add(key)
                yield (key if _is_date(entry.start) else wall), zone, length
        for rule in rules:
            try:
                for wall in rule.between(low, high, self.walk):
                    if rule.ended(wall, entry.zone):
                        break
                    key = entry.key(wall, entry.zone)
                    if key not in seen:
                        seen.add(key)
                        yield wall, entry.zone, None
            except _TooOften:
                self.dropped += 1
        # The start counts even when the rule does not give it, but not when every rule had ended before it.
        if entry.key(entry.start, entry.zone) not in seen and not (
                rules and all(rule.ended(entry.start, entry.zone) for rule in rules)):
            yield entry.start, entry.zone, None

    def placed(self, entry: _Entry, wall, zone, original, one_of_many: bool, length: timedelta, end) -> tuple:
        """(start, end, first day, last day, entry, original start as text, one of a series)."""
        key = (_digits(original[0]).decode() if _is_date(original[0]) else
               f"{_wall(_epoch(*original), UTC):%Y%m%dT%H%M%SZ}".zfill(16))
        if _is_date(wall):
            days = max(1, length.days)
            if entry.moment:                            # a to-do is on the day it is due, not on all that lead to it
                wall, days = date.fromordinal(wall.toordinal() + days - 1), 1
            after = date.fromordinal(wall.toordinal() + days)
            midnight = time()
            return (_epoch(datetime.combine(wall, midnight), self.zones.machine),
                    _epoch(datetime.combine(after, midnight), self.zones.machine),
                    wall.isoformat(), date.fromordinal(after.toordinal() - 1).isoformat(), entry, key, one_of_many)
        start = _epoch(wall, zone)
        ends = start
        if end:
            ends = _epoch(*end)
        elif length:
            # By the clock on the wall, so that a night shift ends at six on the night the clocks change.
            ends = _epoch(wall + length, zone) if length >= timedelta(hours=1) else start + length.total_seconds()
        ends = max(start, ends)
        return ends if entry.moment else start, ends, None, None, entry, key, one_of_many

    # -- what --

    def facts(self, entry: _Entry) -> dict:
        """What an entry says, once for all its occurrences: the parts of an event that do not move with it."""
        one: dict[str, tuple[dict[str, str], str]] = {}
        conferences: dict[str, list[str]] = {}
        organizer: tuple[str, str] | None = None
        people: dict[str, str] = {}
        answer, asked = "", 0
        for name, params, value in _lines(entry.chunk, _WHAT):
            if name in ("ORGANIZER", "ATTENDEE"):
                asked += 1
                who = _address(params, value)
                if asked > MAX_GUESTS:
                    continue
                said = re.sub(r"\^[n^']", lambda m: _CARET[m.group(0)], params.get("CN", "").strip(" '"))
                said = protocol.one_line(said)
                # Apple and Exchange write "invalid:nomail" for everyone whose address they do not know.
                if not who or who.startswith("invalid:") and "@" not in who:
                    who = said.lower()
                    if not who:
                        continue
                if name == "ATTENDEE" and self.me and who == self.me:
                    answer = _PARTSTAT.get(params.get("PARTSTAT", "").upper(), "")
                # A room and a shared calendar are on the list of guests and are nobody.
                if (who == self.me or params.get("CUTYPE", "").upper() in ("ROOM", "RESOURCE")
                        or who.endswith("calendar.google.com")):
                    continue
                said = said or protocol.one_line(who)
                if name == "ORGANIZER":
                    organizer = organizer or (who, said)
                else:
                    people.setdefault(who, said)
            elif _CONFERENCE.fullmatch(name):
                conferences.setdefault(name, []).append(_text(value))
            else:
                one.setdefault(name, (params, value))
        if organizer:
            people = {organizer[0]: organizer[1], **{who: said for who, said in people.items() if who != organizer[0]}}

        def words(name: str) -> str:
            return _text(one[name][1]) if name in one else ""

        notes, place, page = words("DESCRIPTION"), words("LOCATION"), words("URL").strip()
        rich = words("X-ALT-DESC")
        own = [v for name in sorted(conferences, key=lambda n: n != "X-GOOGLE-CONFERENCE") for v in conferences[name]]
        texts = [*own, place, page, *(html.unescape(t) if "&" in t else t for t in (notes, rich))]
        call = calls.find_call(*texts) or calls.find_call(
            *(unquote(found) for text in texts for found in _WRAPPED.findall(text)))
        notes = _plain(_GOOGLE_BLOCK.sub("", notes if notes.strip() else rich), self.html)
        url = protocol.web_url(page)
        return {
            "title": protocol.one_line(words("SUMMARY")[:2000], protocol.MAX_TITLE) or "Busy",
            "place": _place(place[:4000], call),
            "people": list(people.values())[:MAX_PEOPLE],
            "guests": len(people),
            "answer": answer,
            "free": (words("TRANSP").strip().upper() == "TRANSPARENT"
                     or words("X-MICROSOFT-CDO-BUSYSTATUS").strip().upper() == "FREE"),
            "call": call,
            "url": None if url and calls.find_call(url) else url,
            "notes": protocol.plain_text(_without_block(notes), MAX_NOTES),
        }

    def alarm(self, entry: _Entry, start: float, end: float) -> int | None:
        """Minutes before the start of the earliest reminder on the screen. Apple calls one with a sound AUDIO."""
        found = []
        got: dict[str, tuple[dict[str, str], str]] = {}
        for name, params, value in _lines(entry.chunk, _ALARM, "VALARM"):
            if name != "END":
                got.setdefault(name, (params, value))
                continue
            (_, action), (how, trigger) = got.get("ACTION", ({}, "")), got.get("TRIGGER", ({}, ""))
            got = {}
            if action.strip().upper() not in ("DISPLAY", "AUDIO") or not trigger:
                continue
            try:
                if how.get("VALUE", "").upper() == "DATE-TIME":
                    before = start - _epoch(*self.zones.when({"TZID": how.get("TZID", "")}, trigger))
                else:
                    before = -_length(trigger).total_seconds()
                    if how.get("RELATED", "").upper() == "END":
                        before -= end - start
            except (ValueError, OverflowError, TypeError, AttributeError):
                continue
            if 0 <= before <= MAX_ALARM * 60:
                found.append(int(before // 60))
        return max(found, default=None)

    def page(self, entry: _Entry, original: str, one_of_many: bool) -> str | None:
        """An event's own page at Google, whose address is made of the event's id and the calendar's. An occurrence
        has an id of its own, the series' and its original start. A series that was split with "this and following
        events" has the day of the split in its id ("abc_R20270104T173000"), and its occurrences do not."""
        uid, _, host = entry.uid.partition("@")
        if not (self.google and self.calendar_id and host.lower() == "google.com" and re.fullmatch(r"\w{5,1024}", uid)):
            return None
        name = f"{_SPLIT.sub('', uid)}_{original}" if one_of_many else uid
        eid = base64.urlsafe_b64encode(f"{name} {self.calendar_id}".encode()).decode().rstrip("=")
        return f"https://www.google.com/calendar/event?eid={eid}"

    def due(self, entry: _Entry, start: float, end: float, all_day: bool) -> bool:
        """Something to hand in. Canvas gives an assignment as a moment, or as a day when it is due at the end of it;
        every entry of Moodle that takes no time is one, but for the one that says when something opens."""
        if entry.todo:
            return True
        if _ASSIGNMENT.match(entry.uid):
            return all_day or start == end
        return self.moodle and start == end and not entry.opens

    def events(self) -> list[dict]:
        facts: dict[int, dict] = {}
        alarms: dict[int, int | None] = {}
        out: dict[str, dict] = {}
        for start, end, first, last, entry, original, one_of_many in self.found:
            ref = f"{self.connection}/{hashlib.sha256(f'{entry.uid}{original}'.encode()).hexdigest()[:16]}"
            if ref in out:
                continue
            if id(entry) not in facts:
                try:
                    facts[id(entry)] = self.facts(entry)
                    alarms[id(entry)] = self.alarm(entry, start, end)
                except _BROKEN:
                    facts[id(entry)] = {}
            said = facts[id(entry)]
            if not said:
                self.dropped += 1
                continue
            due = self.due(entry, start, end, first is not None)
            out[ref] = {"ref": ref, "connection": self.connection, "calendar": self.name, **said, "start": start,
                        "end": end, "all_day": first is not None, "first_day": first, "last_day": last,
                        "due": due, "alarm": alarms[id(entry)],
                        "title": _moodle_name(said["title"]) if due and self.moodle else said["title"],
                        "people": list(said["people"]), "call": dict(said["call"]) if said["call"] else None,
                        "url": said["url"] or self.page(entry, original, one_of_many)}
        return list(out.values())


def _instant(when: tuple[date | datetime, tzinfo]) -> float:
    wall, zone = when
    return _epoch(datetime.combine(wall, time()), zone) if _is_date(wall) else _epoch(wall, zone)


# The only titles a link that hides the names gives, as Google and Microsoft write them.
_STATUS_WORDS = {"", "busy", "free", "tentative", "out of office", "away", "working elsewhere", "no information"}
_TITLE = re.compile(rb"\n(SUMMARY[ \t]*[;:][^\n]*(?:\n[ \t][^\n]*){0,9})", re.IGNORECASE)
_SUMMARY = re.compile("SUMMARY")


def _busy_only(events: list[dict]) -> bool:
    return bool(events) and all(event["title"].lower() in _STATUS_WORDS and not event["place"] and not event["people"]
                                and not event["notes"] for event in events)


def _names(data: bytes) -> bool:
    """Whether anything in the whole file has a name. A quiet calendar can hold nothing but "Out of office" in the
    weeks of the window and still give the name of everything else."""
    seen: set[bytes] = set()
    for found in _TITLE.finditer(data):
        raw = found.group(1)[:MAX_LINE]
        if raw not in seen:
            if len(seen) >= 1000:                       # a link without names has a handful of titles
                return True
            seen.add(raw)
            titles = (protocol.one_line(_text(value)).lower() for _, _, value in _lines(raw, _SUMMARY))
            if any(title not in _STATUS_WORDS for title in titles):
                return True
    return False


def read(data: bytes, *, start: float, end: float, tz: str | tzinfo, me: str = "", provider: str = "",
         connection: str = "", calendar_id: str = "") -> dict:
    """The events of the calendar file `data` that overlap the time from `start` to `end` (epochs), as
    {"name", "events": [Event, by start], "busy_only", "dropped", "until"}. `tz` is the machine's zone, `me` the person's
    own address, `provider` the service the file is from ("google", "outlook", "canvas", "moodle", ... or "").

    `until` is the time up to which every event is there: `end`, or the start of the first one that was over the limit,
    or `start` when the file broke off before its own end.

    `dropped` counts the entries and rules that were broken, repeated too often or were over the limit; what was
    cancelled, declined or marked "Free" is not in it. Raises NotACalendar when the bytes are not iCalendar."""
    if b"\0" in data:
        data = data.replace(b"\0", b"")
    if b"\n" not in data:
        data = data.replace(b"\r", b"\n")
    if data[:3] == b"\xef\xbb\xbf":
        data = data[3:]
    if not _CALENDAR.search(data):
        raise NotACalendar("That is not a calendar file.")
    machine = tz if isinstance(tz, tzinfo) else _iana(str(tz)) or UTC
    reader = _Reader(data, float(start), float(end), machine, me, provider, connection, calendar_id)
    events = reader.events()
    return {"name": reader.name, "events": events, "busy_only": _busy_only(events) and not _names(data),
            "dropped": reader.dropped, "until": reader.until}


# -- the child --

def _limit() -> None:
    """The child's own limits. The signal comes at the soft limit, in time to say so; the hard one is the kernel's."""
    def out_of_time(signum, frame):
        signal.signal(signal.SIGXCPU, signal.SIG_IGN)   # it comes again every second, and once is enough
        raise _OutOfTime
    signal.signal(signal.SIGXCPU, out_of_time)
    for what, soft, hard in ((resource.RLIMIT_CORE, 0, 0), (resource.RLIMIT_CPU, CPU_SECONDS, CPU_SECONDS + 5),
                             (resource.RLIMIT_DATA, DATA_BYTES, DATA_BYTES)):
        most = resource.getrlimit(what)[1]
        if most != resource.RLIM_INFINITY:
            soft, hard = min(soft, most), min(hard, most)
        resource.setrlimit(what, (soft, hard))


def _answer(stream) -> dict:
    header = json.loads(stream.readline(1 << 16))
    data = stream.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        return {"ok": False, "error": "too_big"}
    wanted = {k: str(header.get(k) or "") for k in ("me", "provider", "connection", "calendar_id")}
    try:
        return {"ok": True, "result": read(data, start=float(header["start"]), end=float(header["end"]),
                                           tz=str(header["tz"]), **wanted)}
    except NotACalendar:
        return {"ok": False, "error": "not_a_calendar"}


def main(argv: list[str] | None = None) -> int:
    """One JSON line and a calendar file on stdin, one JSON object on stdout. What went wrong is said by its kind
    alone: neither stream ever holds a word of the file or of the header, except the answer itself."""
    try:
        _limit()
        answer = json.dumps(_answer(sys.stdin.buffer), ensure_ascii=False, separators=(",", ":"))
        out = answer.encode("utf-8", "replace")
    except (_OutOfTime, MemoryError):
        out = b'{"ok":false,"error":"too_big"}'
    except Exception as e:  # noqa: BLE001 - the service is told that it failed, and never with what
        at = e.__traceback__
        while at is not None and at.tb_next is not None:
            at = at.tb_next
        print(f"bombadil ics: {type(e).__name__} at line {at.tb_lineno if at else 0}", file=sys.stderr)
        out = b'{"ok":false,"error":"internal"}'
    try:
        sys.stdout.buffer.write(out + b"\n")
        sys.stdout.buffer.flush()
    except OSError:                                     # the service went away: nobody is left to tell
        os._exit(1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
