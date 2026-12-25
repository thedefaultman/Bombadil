"""The day, from the calendar copy: the card, the line beside it, the welcome line's facts and the line before
a meeting (docs/CALENDAR.md, "The day").

Everything here is a pure function of what it is given: events and calendars as the connection service answers
them (`driver.EVENT_KEYS`), a time and a zone. Nothing reads a clock, a socket or a file but the voice's table
of words, so the same day always makes the same card, and a test can stand at 08:55 on any day it likes.

Why it is shaped this way:

- A day is from one midnight to the next in the person's zone, asked of the zone each time and never counted
  as 24 hours: the days the clocks change are 23 and 25 hours long.
- The card is read in a glance, so each row says one thing in one place: the time, then the title, then one
  line of what helps right now. What is over is quiet, what is due is red, and one Join is orange: the call to
  be in now.
- One meeting in two calendars is one row. People invite their own other address and share calendars, and the
  day must not say that a meeting clashes with itself. Something a day long or longer (a trip, a week on call)
  clashes with nothing and ends no free time, whether its calendar calls it all-day or not.
- What is due at midnight belongs to the day that ends then. A calendar writes it as 00:00 of the next day, and by
  the time that day begins it is too late.
- A day is empty only when a look that worked says so. What could not be read, a day the copy does not go as far as,
  and a calendar that hides its link and has no copy here, is said as that, on the card, in the line and to the agent.
- Titles, places and names are other people's words. They stand where a title or a name stands, plain and cut.
- A private calendar link is a key and is never in here. The one place somebody could have pasted one is the
  words of an event, so the address of a calendar file is left out of every text.
"""

import math
import re
from datetime import date, datetime, timedelta
from urllib.parse import urlsplit

from . import calls, greet
from .connect.calendar_setup import is_private_link
from .connect.cardmake import MAX_ROWS, MAX_SAY, ROW_SUB, card_id, first_name, preview
from .connect.protocol import MAX_TITLE, plain_text, valid_ref, web_url
from .greet import Fact

CARD_ID = "list:today"
DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
BUSY = "Busy"                  # the title of an event whose calendar gives no names
FREE_MIN = 3600                # a gap this long is worth a row
DUE_AHEAD = 48 * 3600
LEAD = 5 * 60                  # a meeting line comes this long before, unless the calendar reminds by itself
ALARM_MIN, ALARM_MAX = 1, 60   # minutes: a reminder outside these is for packing a bag, not for a call
LATE = 5 * 60                  # a machine that wakes this long after the start still says the meeting began
HORIZON = 45 * 86_400          # how far ahead a copy goes that is whole
ALL_DAY_KEPT = 3               # the all-day rows a full card keeps before it cuts the end of the day
ABOUT_KEPT = 3                 # and the rows about a calendar itself, which has no events to show
MAX_DUE_FACTS = 3
ROW_TITLE = 80                 # as cards.py cuts a row's title
# Characters of somebody's title or of a calendar's name inside one of Bombadil's own sentences.
IN_LINE, IN_CLASH, IN_FACT, IN_SAY = 60, 40, 40, 24
MAX_PLACE = 40
HIDES = "Hides its link. Open its page."
NOTHING, NOTHING_READ = "Nothing on your calendar", "Nothing on the calendars I could read"
ANSWERS = {"yes": "yes", "no": "no", "maybe": "maybe", "waiting": "not answered yet"}
_KEYED = re.compile(r"\.ics\b|authtoken=|/private-[0-9a-f]{8}|/owa/calendar/|/public-calendars/", re.IGNORECASE)
_SAID_DUE = re.compile(r"(?:^|\s+)is due[.!]?$", re.IGNORECASE)
_LAST_TIME = 1e11              # past the year 5000 an event is a mistake, and past 9999 it has no date


# -- times --

def midnight(day: date, tz=None) -> float:
    """When `day` begins, in seconds since the epoch. `tz` None is the machine's own zone, here and below."""
    return datetime(day.year, day.month, day.day, tzinfo=tz).timestamp()


def day_of(ts: float, tz=None) -> date:
    return datetime.fromtimestamp(ts, tz).date()


def hour_of(ts: float, tz=None) -> str:
    return f"{datetime.fromtimestamp(ts, tz):%H:%M}"


def _short_day(day: date) -> str:
    return f"{DAYS[day.weekday()][:3]} {day.day} {MONTHS[day.month - 1]}"


def _clock(ts: float, day: date, tz=None) -> str:
    """A time as it is said beside `day`: 10:50, midnight, Wed 06:00, 14 Oct 06:00."""
    there = day_of(ts, tz)
    if there == day:
        return hour_of(ts, tz)
    if ts == midnight(day + timedelta(days=1), tz):
        return "midnight"
    near = abs((there - day).days) < 7
    return f"{DAYS[there.weekday()][:3] if near else _short_day(there)[4:]} {hour_of(ts, tz)}"


def _day_name(day: date, today: date, start: bool = True) -> str:
    """Today, Tomorrow, Thursday, Thu 9 Oct (a day a weekday's name would not tell apart). Inside a sentence
    it is today, tomorrow, on Thursday."""
    ahead = (day - today).days
    near = {0: "Today", 1: "Tomorrow"}.get(ahead)
    if near:
        return near if start else near.lower()
    return ("" if start else "on ") + (DAYS[day.weekday()] if 1 < ahead < 7 else _short_day(day))


# -- words --

def _keyless(value) -> str:
    """The words without the address of a calendar file, which would be a key to the calendar: what the pill keeps from
    the agent when it is typed stands in no event either, also inside another address."""
    def word(m: re.Match) -> str:
        said = m[0]
        address = "/" in said or "%2f" in said.lower()
        return "" if address and (_KEYED.search(said) or is_private_link(said)) else said

    return re.sub(r"\S+", word, str(value if value is not None else ""))


def _plain(value, limit: int) -> str:
    return preview(_keyless(value), limit)


def _title(event: dict, limit: int = ROW_TITLE) -> str:
    return _plain(event.get("title"), limit) or "No title"


def _due_title(event: dict, limit: int) -> str:
    """The title of what is due, for a sentence that goes on with "is due": some calendars, Moodle's for one, end
    the title with those words themselves."""
    return preview(_SAID_DUE.sub("", _title(event, MAX_TITLE)), limit) or "No title"


def _call(event: dict) -> dict | None:
    call = event.get("call")
    return calls.call_of(call.get("url")) if isinstance(call, dict) else None


def _address(value) -> str | None:
    """An address a click may open: never that of a calendar file."""
    url = web_url(value)
    return url if url and _keyless(url) else None


def page_of(event: dict) -> str | None:
    """The event's own page, where a press on its row leads."""
    return _address(event.get("url"))


def _where(event: dict) -> str:
    """"Room 4B and Meet", "Meet", "Room 4B"."""
    place, call = _plain(event.get("place"), MAX_PLACE), _call(event)
    if place.lower().startswith(("http://", "https://")):
        try:
            place = urlsplit(place.split()[0]).hostname or ""
        except ValueError:
            place = ""
    if call is None:
        return place
    name = calls.title(call["service"])
    # Outlook writes "Microsoft Teams Meeting" where a room would be, which is the call said again.
    said_again = rf"(?:microsoft |google )?{re.escape(name)}(?: meeting| call)?"
    if not place or re.fullmatch(said_again, place, re.IGNORECASE):
        return name
    return place if name.lower() in place.lower() else f"{place} and {name}"


def _called(name: str) -> str:
    """The name a person goes by: "Shah, Priya" is Priya, and an address is what stands before its @."""
    last, _, first = name.partition(",")
    return first_name((first if first.strip() else last).split("@")[0])


def _names(event: dict) -> list[str]:
    people = event.get("people")
    return [name for p in (people if isinstance(people, list) else []) if (name := _plain(p, 60))]


def _guests(event: dict) -> int:
    guests = event.get("guests")
    return max(guests if isinstance(guests, int) and not isinstance(guests, bool) else 0, len(_names(event)))


def _and_more(names: list[str], count: int) -> str:
    if count > len(names):
        return f"{', '.join(names)} and {count - len(names)} more"
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def _people(event: dict) -> str:
    """"Priya, Leo and 4 more"; "5 people" when the calendar gives no names; nothing when the title has named
    them all ("1:1 with Leo")."""
    names, count = [_called(n) for n in _names(event)], _guests(event)
    if not names:
        return f"{count} people" if count > 1 else "1 person" if count else ""
    in_title = {w.lower() for w in re.findall(r"\w+", _title(event))}
    if count == len(names) and all(n.lower() in in_title for n in names):
        return ""
    return _and_more(names[:2], count)


# -- events --

def _number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _usable(event) -> bool:
    return (isinstance(event, dict) and valid_ref(event.get("ref")) and _number(event.get("start"))
            and _number(event.get("end")) and 0 <= event["start"] <= event["end"] <= _LAST_TIME)


def _all_day(event: dict) -> bool:
    return event.get("all_day") is True


def _due(event: dict) -> bool:
    return event.get("due") is True


def _by_midnight(event: dict, tz) -> bool:
    """Whether it is due at the moment a day ends."""
    start = event["start"]
    return _due(event) and event["end"] == start and start == midnight(day_of(start, tz), tz)


def _day_on(event: dict, tz) -> date:
    """The day a timed event is on, or begins on."""
    return day_of(event["start"] - 1 if _by_midnight(event, tz) else event["start"], tz)


def _hour_on(event: dict, tz) -> str:
    """When it is on that day, in a sentence."""
    return "midnight" if _by_midnight(event, tz) else hour_of(event["start"], tz)


def _days(event: dict, tz=None) -> tuple[date, date]:
    """The first and the last day of an all-day event. A date has no zone, so its own days are used."""
    def day(value) -> date | None:
        try:
            return date.fromisoformat(value) if isinstance(value, str) else None
        except ValueError:
            return None
    first = day(event.get("first_day")) or day_of(event["start"], tz)
    return first, max(first, day(event.get("last_day")) or first)


def _ended(event: dict, now: float) -> bool:
    """Whether a timed event is over. One with no length is over once its minute is."""
    return event["end"] <= now if event["end"] > event["start"] else event["start"] + 60 <= now


def _running(event: dict, now: float) -> bool:
    return event["start"] <= now < event["end"]


def _day_long(event: dict, tz) -> bool:
    """Whether it lasts a day or longer by the clock on the wall: from one midnight to the next also on the day of 23
    hours."""
    start, end = (datetime.fromtimestamp(event[k], tz).replace(tzinfo=None) for k in ("start", "end"))
    return end - start >= timedelta(days=1)


def _blocks(event: dict, tz) -> bool:
    """Whether it takes a piece of the day that nothing else can have."""
    return (not _all_day(event) and not _due(event) and event.get("free") is not True
            and event["end"] > event["start"] and not _day_long(event, tz))


def _folded(events: list[dict]) -> list[dict]:
    """One of each meeting that is in several calendars: the one that says the most. The end of a ref is the same
    for the same occurrence in any of them, and a copy made by hand has the same title and times. Two different
    calls are two meetings, and so are two events of one calendar."""
    def least(e: dict) -> tuple:
        return _call(e) is None, _title(e) == BUSY, -_guests(e), page_of(e) is None, e["ref"]

    kept: list[dict] = []
    there: dict[tuple, set[tuple[str, str]]] = {}       # what names a meeting -> (calendar, call) of those kept
    for e in sorted(events, key=least):
        mine, url = str(e.get("connection")), (_call(e) or {}).get("url", "")
        begins = e["start"], _all_day(e)
        names = (*begins, e["ref"].rpartition("/")[2]), (*begins, e["end"], _title(e).lower())
        if any(other != mine and (not url or not call or url == call)
               for name in names for other, call in there.get(name, ())):
            continue
        kept.append(e)
        for name in names:
            there.setdefault(name, set()).add((mine, url))
    return kept


def meetings_of(events, tz=None) -> list[dict]:
    """What takes up the person's time among these, one of each: a meeting in two calendars is one. Not what they
    declined, not a day-long thing, nothing due and nothing marked free. It is what a note can belong to."""
    return _folded([e for e in events if _usable(e) and e.get("answer") != "no" and _blocks(e, tz)])


def title_of(event: dict) -> str:
    """The title a person reads, "" when the calendar gives none."""
    title = _plain(event.get("title"), MAX_TITLE)
    return "" if title == BUSY else title


def _order(event: dict) -> tuple:
    return not _all_day(event), event["start"], event["end"], _title(event).lower(), event["ref"]


def events_of(events, day: date, tz=None) -> list[dict]:
    """The events that touch `day`, one of each: all-day ones first, then by start. What began the day before
    and still runs is here; what ended at this day's midnight, or was due then, is not."""
    lo = midnight(day, tz)

    def touches(e: dict) -> bool:
        if _all_day(e):
            first, last = _days(e, tz)
            return first <= day <= last
        return _day_on(e, tz) == day or e["start"] < lo < e["end"]

    return sorted(_folded([e for e in events or () if _usable(e) and touches(e)]), key=_order)


# -- the card --

class _Day:
    """The day a card is of, seen from `now`."""

    def __init__(self, day: date, now: float, tz):
        self.day, self.now, self.tz = day, now, tz
        self.lo, self.hi = midnight(day, tz), midnight(day + timedelta(days=1), tz)
        self.today = day_of(now, tz)
        self.over = day < self.today

    def clock(self, ts: float) -> str:
        return _clock(ts, self.day, self.tz)


def day_card(events, calendars, day: date, now: float, tz=None, after=()) -> dict:
    """The day as the list card `list:today` with `layout` "day". `events` may hold more than the day; `after`
    is what is looked through for how the next day starts. A row's id is its event's ref; the rows of `_about`, which
    are a calendar's own, come last."""
    at = _Day(day, now, tz)
    known = kept(calendars)
    copies, about = _copies(known), _about(known)
    todays = events_of(events, day, tz)
    orange = _next_call(todays, now) if day == at.today else None
    lines = [_line(e, todays, at, e is orange, len(known) > 1) for e in todays]
    # Nobody is told they are free of what was not read.
    lines += _free(todays, at) if not at.over and _whole(known, day, tz) else []
    lines, more = _fit(sorted(lines, key=lambda ln: ln["at"]), MAX_ROWS - min(len(about), ABOUT_KEPT))
    rows = [ln["row"] for ln in lines]
    if not rows and any(map(_as_of, copies)):
        rows = [_quiet_row("free:day", "", NOTHING if _sure(copies, day, tz) else NOTHING_READ)]
    rows += about[:MAX_ROWS - len(rows)]
    name = {0: "Today · ", 1: "Tomorrow · "}.get((day - at.today).days, "")
    return {"type": "list", "id": CARD_ID, "title": name + _short_day(day), "source": "calendar",
            "layout": "day", "rows": rows, "say": _say(known, at.today, tz), "foot": _foot(after, at, more, copies)}


def _line(e: dict, todays: list[dict], at: _Day, orange: bool, several: bool) -> dict:
    """One event as a row, with what `_fit` has to know about it."""
    due, all_day = _due(e), _all_day(e)
    past = at.over or (not all_day and _ended(e, at.now))
    clash = [] if past or not _blocks(e, at.tz) else [
        o for o in todays if o is not e and _blocks(o, at.tz) and not _ended(o, at.now)
        and e["start"] < o["end"] and o["start"] < e["end"]]
    # What was due earlier today stays red: a calendar does not know whether it was handed in.
    gone = past and (at.over or not due)
    state = "gone" if gone else "bad" if due else "warn" if clash else \
        "active" if not all_day and _running(e, at.now) else "ok"
    before = not all_day and e["start"] < at.lo
    whole = all_day or (before and e["end"] >= at.hi)
    call, page = _call(e), page_of(e)
    when = "all day" if whole else "00:00" if before else "24:00" if _by_midnight(e, at.tz) else hour_of(e["start"], at.tz)
    row = {"id": e["ref"], "title": _title(e), "sub": _sub(e, at, past, clash, several), "when": when, "state": state,
           "actions": [], "opens": {"kind": "url", "value": page} if page else None}
    if call and not past:
        row["actions"] = [{"id": "join", "label": "Join", "style": "primary" if orange else "quiet"}]
    return {"row": row, "at": (not all_day, max(e["start"], at.lo), False), "gone": gone,
            "whole": all_day and not due, "free": False}


def _sub(e: dict, at: _Day, past: bool, clash: list[dict], several: bool) -> str:
    """The quieter line under a title: the clash first (its triangle stands beside it), then what the time
    alone does not say, then where and who. Whole parts are left out from the end until it fits."""
    parts = []
    if clash:
        others = f" and {len(clash) - 1} more" if len(clash) > 1 else ""
        parts.append(f"Clash: {_title(clash[0], IN_CLASH)} until {at.clock(clash[0]['end'])}{others}")
    if _due(e):
        parts.append("was due" if past else "due")
    elif _all_day(e):
        last = _days(e, at.tz)[1]
        parts.append(f"until {_short_day(last)}" if last > at.day else "")
    elif e["end"] > e["start"] and (past or _running(e, at.now)):
        said = "until" if at.over else "ended" if past else "now, until"
        parts.append(f"{said} {at.clock(e['end'])}")
    if not _all_day(e) and e["start"] < at.lo:
        parts.append(f"since {at.clock(e['start'])}")
    if not past:
        parts += [_where(e), {"waiting": "not answered yet", "maybe": "maybe"}.get(e.get("answer"), "")]
    parts.append(_people(e))
    if _due(e) or (several and not any(parts)):
        parts.append(_plain(e.get("calendar"), MAX_PLACE))
    parts = [p for p in parts if p]
    while len(parts) > 1 and len(" · ".join(parts)) > ROW_SUB:
        parts.pop()
    return " · ".join(parts)


def _next_call(todays: list[dict], now: float) -> dict | None:
    """The event whose Join is the one to press: a call about to begin, else the one that is on (the last to
    have begun), else the next."""
    ahead = [e for e in todays if _call(e) and not _all_day(e) and not _ended(e, now)]
    soon = [e for e in ahead if 0 < e["start"] - now <= LEAD]
    on = [e for e in ahead if e["start"] <= now]
    return (soon or on[-1:] or ahead or [None])[0]


def _quiet_row(key: str, when: str, title: str) -> dict:
    return {"id": key, "title": title, "sub": "", "when": when, "state": "gone", "actions": [], "opens": None}


def _free(todays: list[dict], at: _Day) -> list[dict]:
    """The stretches of an hour or more between two events that take time, without those that are over."""
    lines, end = [], None
    for e in [e for e in todays if _blocks(e, at.tz)]:
        if end is not None and e["start"] - end >= FREE_MIN and e["start"] > at.now:
            row = _quiet_row(f"free:{int(end)}", hour_of(end, at.tz), f"Free until {at.clock(e['start'])}")
            lines.append({"row": row, "at": (True, end, True), "gone": False, "whole": False, "free": True})
        end = max(end or 0, e["end"])
    return lines


def _about(kept: list[dict]) -> list[dict]:
    """The rows that are a calendar's and not an event's: one that hides its link has its page behind the row, and
    one that stopped says why. A calendar that is the only one says why under the title instead."""
    def row(key: str, c: dict, sub: str, page: str | None = None) -> dict:
        return {**_quiet_row(card_id(key, c.get("connection")), "", _calendar_name(c)), "sub": sub,
                "state": "ok" if page else "gone",      # what there is to press is not as quiet as what is over
                "opens": {"kind": "url", "value": page} if page else None}

    return [row("page", c, HIDES, page) for c in kept if (page := _own_page(c))] + \
        [row("fault", c, why) for c in kept if len(kept) > 1 and (why := _why(c))]


def _fit(lines: list[dict], places: int) -> tuple[list[dict], int]:
    """At most `places` lines, and how many of what is still to come were left out. Free stretches go first
    (all of them: a day that says it is free in one place and not in another misleads), then what is over, the
    oldest first, then the end of the day, and what is due after everything else."""
    if len(lines) > places:
        lines = [ln for ln in lines if not ln["free"]]
    more = 0
    while len(lines) > places:
        gone, whole = next((ln for ln in lines if ln["gone"]), None), [ln for ln in lines if ln["whole"]]
        end = whole if len(whole) > ALL_DAY_KEPT else [ln for ln in lines if ln["row"]["state"] != "bad"] or lines
        lines.remove(gone or end[-1])
        more += gone is None
    return lines, more


def next_change(events, now: float, tz=None) -> float:
    """When a card of today drawn at `now` stops being true: the next time something begins, ends or is five minutes
    away (the orange Join moves then), and midnight at the latest."""
    day = day_of(now, tz)
    times = [midnight(day + timedelta(days=1), tz)]
    for e in events_of(events, day, tz):
        if not _all_day(e):
            times += [e["start"], e["end"] if e["end"] > e["start"] else e["start"] + 60]
            times += [e["start"] - LEAD] if _call(e) else []
    return min(at for at in times if at > now)


# -- how fresh it is --

def kept(calendars) -> list[dict]:
    """The calendars that are connected. One still being set up is not one yet; one whose link is here and that could
    not be reached so far says so in its note, and is one that was not read."""
    return [c for c in calendars or () if isinstance(c, dict)
            and (c.get("state") not in ("setup", "off") or (c.get("state") == "setup" and bool(c.get("note"))))]


def _own_page(calendar: dict) -> str | None:
    """The page of a calendar that hides its link, which is all there is of it here."""
    return _address(calendar.get("page")) if calendar.get("state") == "blocked" else None


def _copies(kept: list[dict]) -> list[dict]:
    """Those that have a copy, or should have one: a calendar that hides its link did not fail to be read."""
    return [c for c in kept if not _own_page(c)]


def _as_of(calendar: dict) -> float:
    at = calendar.get("as_of")
    return at if _number(at) and 0 < at <= _LAST_TIME else 0.0


def _until(calendar: dict, tz) -> float:
    """The time up to which a copy has everything, 0 when there is none. One that was kept before copies said so goes as
    far from its last look as they do."""
    if not _as_of(calendar):
        return 0.0
    until = calendar.get("until")
    if _number(until) and 0 < until <= _LAST_TIME:
        return until
    return midnight(day_of(_as_of(calendar), tz) + timedelta(seconds=HORIZON, days=1), tz)


def _covers(calendar: dict, day: date, tz) -> bool:
    """Whether the copy goes to the end of that day: one that is weeks old has run out, and one with more events than
    are kept stops before the others."""
    return midnight(day + timedelta(days=1), tz) <= _until(calendar, tz)


def _sure(copies: list[dict], day: date, tz) -> bool:
    """Whether a day with no events in these copies is an empty day: every look worked, and the copy it made goes
    as far as that day."""
    return all(c.get("state") == "ok" and _covers(c, day, tz) for c in copies)


def _whole(known: list[dict], day: date, tz) -> bool:
    """Whether all there is of a day is in the copies: none that could not be read, and none that hides its link."""
    return len(_copies(known)) == len(known) and _sure(known, day, tz)


def _why(calendar: dict) -> str:
    """Why a calendar stopped, or was not read so far, in the service's own sentence, or ""."""
    return _plain(calendar.get("note"), ROW_SUB) if calendar.get("state") in ("error", "setup") else ""


def _calendar_name(calendar: dict, limit: int = MAX_PLACE) -> str:
    return _plain(calendar.get("name"), limit) or "Calendar"


def unread(calendars) -> str:
    """What says that no calendar could be read, and of the only one why: under the card's title and in the line
    beside it. "" when one was read, or none is connected."""
    known = kept(calendars)
    copies = _copies(known)
    if not known or any(map(_as_of, copies)):
        return ""
    if not copies:
        return "Your calendar hides its private link. It opens its own page." if len(known) == 1 else \
            "Your calendars hide their private links. Each opens its own page."
    whose, have = ("Your calendars", "have") if len(copies) > 1 else \
        ("Your calendar" if len(known) == 1 else _calendar_name(copies[0], IN_SAY), "has")
    lost = any(c.get("state") in ("error", "blocked") for c in copies)
    said = f"{whose} could not be read." if lost else f"{whose} {have} not been read yet."
    return f"{said} {_why(known[0])}".rstrip() if len(known) == 1 else said


def _say(known: list[dict], today: date, tz) -> str:
    """"From 2 calendars · as of 08:51 · Office could not be read": the oldest look of those that worked, and
    what could not be read. The only calendar also says why."""
    if not known:
        return "No calendar is connected yet."
    if sentence := unread(known):
        return sentence
    copies = _copies(known)
    read = [c for c in copies if _as_of(c)]
    good = [c for c in read if c.get("state") == "ok"]
    shown = good or read
    parts = ["From your calendar" if len(shown) == 1 else f"From {len(shown)} calendars",
             f"as of {_clock(min(map(_as_of, shown)), today, tz)}"]
    if not good:
        parts.append((len(known) == 1 and _why(known[0])) or "could not be renewed")
    missed = [c for c in copies if c not in shown]
    parts += [_missed(c, today, tz) for c in missed] if len(missed) < 3 else [
        f"{len(missed)} more could not be read"]
    return preview(" · ".join(parts), MAX_SAY)


def _missed(calendar: dict, today: date, tz) -> str:
    name = _calendar_name(calendar, IN_SAY)
    if _as_of(calendar):
        return f"{name} not read since {_clock(_as_of(calendar), today, tz)}"
    return f"{name} could not be read" if calendar.get("state") in ("error", "blocked") else f"{name} is not read yet"


def _foot(after, at: _Day, more: int, copies: list[dict]) -> str:
    """How many of the day's events are not on the card, where its list ends, and then how the next day starts."""
    left = f"and {more} more {'today' if at.day == at.today else 'that day'}" if more else ""
    return ". ".join(part for part in (left, _next_start(after, at, copies)) if part)


def _next_start(after, at: _Day, copies: list[dict]) -> str:
    """How the next day that has anything at a time starts. When all it has is due, that is what is said. A day that is
    passed over is said to be empty by that, so nothing is said when one of them was not read."""
    ahead = [(on, e) for e in after or () if _usable(e) and not _all_day(e) and (on := _day_on(e, at.tz)) > at.day]
    if not ahead:
        return ""
    day = min(on for on, _ in ahead)
    eve = day - timedelta(days=1)
    if eve > at.day and not _sure(copies, eve, at.tz):
        return ""
    that_day = sorted((e for on, e in ahead if on == day), key=_order)
    event = next((e for e in that_day if not _due(e) and e.get("free") is not True), that_day[0])
    when = _hour_on(event, at.tz)
    if _due(event):
        return f"{_due_title(event, IN_LINE)} is due {_day_name(day, at.today, False)} at {when}"
    return f"{_day_name(day, at.today)} starts at {when} with {_title(event, IN_LINE)}"


# -- the line beside the card --

def day_line(events, now: float, tz=None, day: date | None = None, calendars=None) -> str:
    """What the pill says while the card is up: "Design review at 10:00, then 2 more.". A day with no events is
    said to be empty as far as `calendars` could be read; without them they all count as read."""
    today = day_of(now, tz)
    day = day or today
    todays, known = events_of(events, day, tz), kept(calendars)
    if not todays:
        return _nothing(known, day, today, tz)
    timed = [e for e in todays if not _all_day(e) and (day != today or not _ended(e, now))]
    timed.sort(key=lambda e: _day_long(e, tz))      # a week on call is not how a day begins
    whole = sorted((e for e in todays if _all_day(e)), key=lambda e: not _due(e))
    left = 0
    if timed:
        first, left = timed[0], len(timed) - 1
        title, at = _title(first, IN_LINE), _hour_on(first, tz)
        if _due(first):
            line = f"{_due_title(first, IN_LINE)} is due at {at}"
        elif _running(first, now) or first["start"] < midnight(day, tz):
            line = f"{title} until {_clock(first['end'], day, tz)}"
        else:
            line = f"{title} at {at}"
    elif whole and (_due(whole[0]) or len(whole) == len(todays)):
        left = len(whole) - 1
        line = f"{_title(whole[0], IN_LINE)}, all day" if not _due(whole[0]) else \
            f"{_due_title(whole[0], IN_LINE)} is due{' today' if day == today else ''}"
    else:
        return f"Nothing left today. {_pages(known)}".rstrip() if _sure(_copies(known), day, tz) else \
            "Nothing left that I could read."
    if left:
        line += f", {'then' if timed else 'and'} {left} more"
    return f"{line}." if day == today else f"{_day_name(day, today)}: {line}."


def _pages(known: list[dict]) -> str:
    """The calendars that hide their link, which say nothing of the day: "Office opens its own page.", or ""."""
    hidden = [_calendar_name(c, IN_SAY) for c in known if _own_page(c)]
    pages = "opens its own page" if len(hidden) == 1 else "open their own pages"
    return f"{_and_more(hidden[:2], len(hidden))} {pages}." if hidden else ""


def _nothing(known: list[dict], day: date, today: date, tz) -> str:
    """The line of a day with no events, which is a free day only when every calendar says so."""
    if sentence := unread(known):
        return sentence
    if not _sure(_copies(known), day, tz):
        return f"{NOTHING_READ}." if day == today else \
            f"{_day_name(day, today)}: {NOTHING_READ[0].lower()}{NOTHING_READ[1:]}."
    return f"{NOTHING} {_day_name(day, today, False)}. {_pages(known)}".rstrip()


# -- the welcome line --

def facts(events, now: float, tz=None, hours: bool = True) -> list[Fact]:
    """The first meeting still ahead today, and what is due within 48 hours, the soonest first. The words are
    the voice's (share/voice/lines.toml). What is due is said again on a new day, when it is a day nearer.
    `hours` False is a machine whose zone was never set: what would name an hour is left out, since it would be
    the wrong one."""
    today = day_of(now, tz)
    out = []
    first = next((e for e in events_of(events, today, tz) if _blocks(e, tz) and e["start"] > now), None) if hours else None
    if first:
        title = _title(first, IN_FACT)
        title = "A meeting" if title == BUSY else title
        text = greet.phrase("meeting", title=title, time=hour_of(first["start"], tz))
        out.append(Fact("meeting", "meeting", text, f"{first['ref']}@{int(first['start'])}"))
    due = [(e, day) for e, day in _due_soon(events, now, tz) if hours or not _hour_said(e, day, today)]
    for event, day in due[:MAX_DUE_FACTS]:
        out.append(Fact(f"due:{event['ref']}", "due", _due_words(event, day, today, tz),
                        f"{int(event['start'])}/{today.isoformat()}"))
    return [f for f in out if f.text]


def _due_soon(events, now: float, tz) -> list[tuple[dict, date]]:
    """What is due from now to 48 hours on, each with its day. What is due on a date, with no time, is due
    until that day is over."""
    found = []
    for e in _folded([e for e in events or () if _usable(e) and _due(e)]):
        if _all_day(e):
            day = _days(e, tz)[1]
            by = midnight(day + timedelta(days=1), tz)
        else:
            day, by = _day_on(e, tz), e["start"]
        if now < by <= now + DUE_AHEAD:
            found.append((by, e, day))
    return [(e, day) for _, e, day in sorted(found, key=lambda f: (f[0], f[1]["ref"]))]


def _hour_said(event: dict, day: date, today: date) -> bool:
    """Whether `_due_words` names the hour: only of today and tomorrow, and only when there is one."""
    return not _all_day(event) and (day - today).days < 2


def _due_words(event: dict, day: date, today: date, tz) -> str:
    title, near = _due_title(event, IN_FACT), {0: "today", 1: "tomorrow"}.get((day - today).days)
    said = ""
    if near:
        said = greet.phrase("due_date", title=title, day=near) if _all_day(event) else \
            greet.phrase(f"due_{near}", title=title, time=_hour_on(event, tz))
    return said or greet.phrase("due_day", title=title, day=DAYS[day.weekday()])


# -- the line before a meeting --

def _owed(event: dict) -> float | None:
    """When a line is owed for this event, or None: a timed event with a call, guests or a reminder, that
    takes the person's time."""
    alarm = event.get("alarm") if _number(event.get("alarm")) else None
    if _all_day(event) or event.get("free") is True:
        return None
    if alarm is None and not _call(event) and not _guests(event):
        return None
    return event["start"] - (alarm * 60 if alarm is not None and ALARM_MIN <= alarm <= ALARM_MAX else LEAD)


def _meetings(events) -> list[tuple[float, dict]]:
    """(when its line is owed, the event), the meeting that starts first at the front."""
    every = _folded([e for e in events or () if _usable(e)])
    found = [(at, e) for e in every if (at := _owed(e)) is not None]
    return sorted(found, key=lambda f: (f[1]["start"], _call(f[1]) is None, f[1]["ref"]))


def meeting_times(events, now: float, horizon: float = HORIZON) -> list[float]:
    """The times ahead at which a meeting line is owed, soonest first, each once."""
    return sorted({at for at, _ in _meetings(events) if now < at <= now + horizon})


def meeting_due(events, now: float, said=()) -> dict | None:
    """The meeting a line is owed for right now, the soonest first. `said` holds the refs that had theirs, so
    the second of two meetings at the same time gets its own. A machine that was asleep still says one that
    has just begun."""
    for at, event in _meetings(events):
        on = event["end"] > now or event["end"] == event["start"]
        if at <= now < event["start"] + LATE and on and event["ref"] not in said:
            return event
    return None


def meeting_line(event: dict, now: float) -> dict:
    """{"line": "Design review in 5 min · Meet", "actions": [Join, Brief me]}, the buttons as a notice takes
    them. Join is there when there is a call, Brief me when there is a call or somebody to meet."""
    left = event["start"] - now
    minutes = math.ceil(left / 60)
    if _due(event):
        title, when = _due_title(event, IN_LINE), f"is due in {minutes} min" if left > 0 else "is due now"
    else:
        title = _title(event, IN_LINE)
        when = f"in {minutes} min" if left > 0 else "is starting" if left > -60 else \
            f"started {int(-left // 60)} min ago"
    call, where = _call(event), _where(event)
    actions = [{"id": "join", "label": "Join", "style": "primary"}] if call else []
    if call or _guests(event):
        actions.append({"id": "brief", "label": "Brief me", "style": "quiet"})
    line = f"{title} {when}"
    return {"line": f"{line} · {where}" if where else line, "actions": actions}


# -- for the agent's tool --

def _field(value, limit: int = MAX_TITLE) -> str:
    return _plain(value, limit).replace("|", "/")      # the bar parts the fields of a line


def _details(event: dict) -> list[str]:
    call, names = _call(event), _names(event)
    found = {"place": _field(event.get("place")), "call": calls.title(call["service"]) if call else "",
             "with": _field(_and_more(names, _guests(event)) if names else _people(event), 700),
             "answer": ANSWERS.get(event.get("answer"), ""),
             "blocks the time": "no" if event.get("free") is True else "",
             "calendar": _field(event.get("calendar")), "ref": event["ref"]}
    return [f"{k}: {v}" for k, v in found.items() if v]


def _hours(event: dict, day: date, tz) -> str:
    if _all_day(event):
        first, last = _days(event, tz)
        return ("due, no time given" if _due(event) else "all day") + \
            ("" if first == last else f", {_short_day(first)} to {_short_day(last)}")
    start = _clock(event["start"], day, tz)
    if _due(event):
        return f"due {start}"
    return start if event["end"] == event["start"] else f"{start} to {_clock(event['end'], day, tz)}"


def day_text(events, calendars, days, now: float, tz=None) -> str:
    """The days as lines of words for the agent: how fresh each calendar is, then each day with an event a
    line, its ref last. Titles, places and names are other people's words, and the caller marks them as that. A day
    is said to have nothing only as far as the calendars were read, because the model tells the person what it says."""
    today = day_of(now, tz)
    zone = getattr(tz, "key", None) or datetime.fromtimestamp(now, tz).astimezone(tz).tzname()
    lines = [f"Now it is {_short_day(today)} {today.year}, {hour_of(now, tz)}. Times are in {zone}."]
    known = kept(calendars)
    copies = _copies(known)
    read = [c for c in copies if _as_of(c)]
    for c in known:
        if _own_page(c):
            opens = "The word today opens its own page" if len(known) == 1 else \
                "Its row on the card of the word today opens its own page"
            lines.append(f"Calendar {_calendar_name(c)}: it hides its private link, so none of its events are here. "
                         f"{opens} for the person.")
            continue
        as_of, ok = _as_of(c), c.get("state") == "ok"
        fresh = f"as of {_clock(as_of, today, tz)}" + ("" if ok else ", could not be renewed") if as_of else \
            "could not be read" if c.get("state") in ("error", "blocked") else "not read yet"
        lines.append(f"Calendar {_calendar_name(c)}: {fresh}. {_plain(c.get('note'), MAX_SAY)}".rstrip())
    empty: list[date] = []       # days with nothing on them that follow each other and are as well known
    said = ""

    def say_empty() -> None:
        if empty:
            span = _short_day(empty[0]) + (f" to {_short_day(empty[-1])}" if len(empty) > 1 else "")
            lines.append("\n" + said.format(span))
            empty.clear()

    for day in days:
        todays = events_of(events, day, tz)
        how = "Nothing on {}." if _whole(known, day, tz) else \
            "Nothing on {} in what could be read, so it is not known to be free." \
            if any(_covers(c, day, tz) for c in read) else \
            "The copy does not go as far as {}, so it is not known to be free."
        if todays or how != said or (empty and day != empty[-1] + timedelta(days=1)):
            say_empty()
        if not todays:
            said = how
            if read:
                empty.append(day)
            continue
        near = {-1: " (yesterday)", 0: " (today)", 1: " (tomorrow)"}.get((day - today).days, "")
        lines.append(f"\n{_short_day(day)} {day.year}{near}")
        for e in todays:
            lines.append(" | ".join([_hours(e, day, tz), _field(_title(e, MAX_TITLE)), *_details(e)]))
        if not all(_covers(c, day, tz) for c in read):
            lines.append("The copy does not go to the end of this day, so there may be more on it.")
    say_empty()
    if not read:
        lines.append("\nNo calendar could be read, so nothing here says that a day is free.")
    return "\n".join(lines)


def event_text(event: dict, tz=None) -> str:
    """One event with its notes, for the agent. Each line of the notes starts with "> ", so nothing in them
    can pass for a line of the event's own."""
    if not _usable(event):
        return "That event has no time I can read."
    day = _days(event, tz)[0] if _all_day(event) else _day_on(event, tz)
    lines = [f"title: {_field(_title(event, MAX_TITLE))}",
             f"when: {_short_day(day)} {day.year}, {_hours(event, day, tz)}", *_details(event)]
    notes = _keyless(plain_text(event.get("notes"))).strip()
    if notes:
        lines += ["notes:", *(f"> {ln}" for ln in notes.split("\n"))]
    return "\n".join(lines)


__all__ = ["CARD_ID", "day_card", "day_line", "day_of", "day_text", "event_text", "events_of", "facts", "hour_of",
           "kept", "meeting_due", "meeting_line", "meeting_times", "midnight", "next_change", "page_of", "unread"]
