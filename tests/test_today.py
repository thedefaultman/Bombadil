"""The day (src/bombadil/today.py): events to a card, a line, the welcome line's facts, the line before a meeting and the
agent's text. Everything is a function of its arguments, so every test stands at a time it names. The people, places
and calendars are invented."""

import json
import time
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from bombadil import cards, greet, today

LISBON = ZoneInfo("Europe/Lisbon")
DAY = date(2025, 9, 30)      # a Tuesday
KEY = "0123456789abcdef0123456789abcdef"
PRIVATE = f"https://calendar.example.com/ical/maya/private-{KEY}/basic.ics"


def at(hour, minute=0, days=0, tz=LISBON):
    d = DAY + timedelta(days=days)
    return datetime(d.year, d.month, d.day, hour, minute, tzinfo=tz).timestamp()


def event(n, title, start, end=None, **more):
    calendar = more.pop("on", 1)
    return {"ref": f"calendar:c{calendar}/{n:016x}", "connection": f"calendar:c{calendar}", "calendar": "Work",
            "title": title, "start": start, "end": start if end is None else end, "all_day": False, "first_day": None,
            "last_day": None, "due": False, "place": "", "people": [], "guests": 0, "answer": "", "free": False,
            "call": None, "url": f"https://calendar.example.com/event/{n}", "alarm": None, "notes": "", **more}


def whole(n, title, first=DAY, last=None, **more):
    start = datetime(first.year, first.month, first.day, tzinfo=LISBON).timestamp()
    return event(n, title, start, start + 86400, all_day=True, first_day=first.isoformat(),
                 last_day=(last or first).isoformat(), **more)


def meet(code="abc-defg-hij"):
    return {"service": "meet", "url": f"https://meet.google.com/{code}"}


def calendar(n=1, name="Work", state="ok", as_of=None, **more):
    return {"connection": f"calendar:c{n}", "name": name, "provider": "google", "state": state, "note": "",
            "as_of": at(8, 51) if as_of is None else as_of, "page": None, **more}


GONE = "The private link of this calendar no longer works. Connect it again."
HIDDEN = "This calendar hides its private link, so today leads to its own page."


def hidden(n=2, name="Office", page="https://outlook.office.com/calendar/view/day"):
    return calendar(n, name, "blocked", 0, page=page, note=HIDDEN)


REVIEW = event(1, "Design review", at(10), at(10, 50), call=meet(), guests=6,
               people=["Priya Shah", "Leo Park", "Marcus Webb"])
ONE = event(2, "1:1 with Leo", at(13), at(14), call=meet("bcd-efgh-ijk"), people=["Leo Park"], guests=1)
SYNC = event(3, "Pricing sync", at(15, 30), at(16, 15), place="Room 4B", call=meet("cde-fghi-jkl"), guests=5)
DECK = event(4, "Q4 deck to Priya", at(17), due=True)
ROADMAP = event(5, "Roadmap review", at(9, 30, 1), at(10, 30, 1))
MAYA = [ROADMAP, DECK, SYNC, ONE, REVIEW]


def card(events, now=None, calendars=None, day=DAY, tz=LISBON, after=()):
    """The card, through the same check agentd makes before the bar gets it."""
    made = today.day_card(events, [calendar()] if calendars is None else calendars, day,
                          at(8, 55) if now is None else now, tz, after=after)
    out, errors = cards.accept(made)
    assert errors == [], errors
    for key in ("title", "say", "rows", "id"):
        assert out[key] == made[key], key        # nothing in it is cut or changed on its way to the bar
    assert out.get("foot", "") == made["foot"]
    return made


def rows(made):
    return [(r["when"], r["title"], r["sub"], r["state"]) for r in made["rows"]]


def by(made):
    return {r["title"]: r for r in made["rows"]}


# -- the card of an ordinary day --

def test_the_day_as_it_was_drawn():
    c = card(MAYA, after=MAYA)
    assert (c["id"], c["type"], c["source"], c["layout"]) == ("list:today", "list", "calendar", "day")
    assert c["title"] == "Today · Tue 30 Sep" and c["say"] == "From your calendar · as of 08:51"
    assert rows(c) == [
        ("10:00", "Design review", "Meet · Priya, Leo and 4 more", "ok"),
        ("10:50", "Free until 13:00", "", "gone"),
        ("13:00", "1:1 with Leo", "Meet", "ok"),
        ("14:00", "Free until 15:30", "", "gone"),
        ("15:30", "Pricing sync", "Room 4B and Meet · 5 people", "ok"),
        ("17:00", "Q4 deck to Priya", "due · Work", "bad")]
    assert c["foot"] == "Tomorrow starts at 09:30 with Roadmap review"
    assert [[a["style"] for a in r["actions"]] for r in c["rows"]] == [["primary"], [], ["quiet"], [], ["quiet"], []]
    review = c["rows"][0]
    assert review["id"] == REVIEW["ref"] and review["actions"][0] == {"id": "join", "label": "Join", "style": "primary"}
    assert review["opens"] == {"kind": "url", "value": "https://calendar.example.com/event/1"}


def test_the_same_day_is_the_same_card_whatever_order_the_events_come_in():
    first = card(MAYA, after=MAYA)
    assert card(list(reversed(MAYA)), after=tuple(reversed(MAYA))) == first
    assert today.day_card(iter(MAYA), iter([calendar()]), DAY, at(8, 55), LISBON, iter(MAYA)) == first


def test_the_title_names_today_and_tomorrow_and_any_other_day_by_its_date():
    titles = [card(MAYA, day=DAY + timedelta(days=n))["title"] for n in (-1, 0, 1, 2, 93)]
    assert titles == ["Mon 29 Sep", "Today · Tue 30 Sep", "Tomorrow · Wed 1 Oct", "Thu 2 Oct", "Thu 1 Jan"]


def test_a_day_with_nothing_says_so_once_the_calendar_was_read():
    c = card([], after=[ROADMAP])
    assert rows(c) == [("", "Nothing on your calendar", "", "gone")]
    assert c["say"] == "From your calendar · as of 08:51" and c["foot"].startswith("Tomorrow starts at 09:30")
    unread = card([], calendars=[calendar(as_of=0)])
    assert unread["rows"] == [] and unread["say"] == "Your calendar has not been read yet."


# -- states: now, past, due, a clash --

def test_what_is_on_now_says_until_when_and_what_is_over_is_quiet_and_has_no_join():
    r = by(card(MAYA, at(10, 20)))
    assert r["Design review"]["state"] == "active"
    assert r["Design review"]["sub"] == "now, until 10:50 · Meet · Priya, Leo and 4 more"
    r = by(card(MAYA, at(14, 20)))
    assert r["Design review"]["state"] == "gone" and r["Design review"]["actions"] == []
    assert r["Design review"]["sub"] == "ended 10:50 · Priya, Leo and 4 more"
    assert r["1:1 with Leo"]["sub"] == "ended 14:00"


def test_a_meeting_is_on_from_its_start_and_over_at_its_end_to_the_second():
    states = [by(card([REVIEW], now))["Design review"]["state"] for now in (at(10) - 1, at(10), at(10, 50) - 1, at(10, 50))]
    assert states == ["ok", "active", "active", "gone"]


def test_what_was_due_earlier_today_stays_red_because_a_calendar_does_not_know_it_was_done():
    assert by(card([DECK], at(18)))["Q4 deck to Priya"]["state"] == "bad"
    assert by(card([DECK], at(18)))["Q4 deck to Priya"]["sub"] == "was due · Work"
    assert by(card([DECK], at(9, 0, 1)))["Q4 deck to Priya"]["state"] == "gone"      # yesterday's card is over
    essay = whole(9, "Essay 2", due=True, calendar="Canvas")
    assert rows(card([essay]))[0] == ("all day", "Essay 2", "due · Canvas", "bad")


REPORT = event(6, "Lab report 3 is due", at(0, 0, 1), due=True, calendar="Moodle")      # as Moodle writes Tuesday's end


def test_what_is_due_at_midnight_is_on_the_day_that_ends_then_and_on_no_other():
    lecture, tomorrow = event(7, "BIO 201 lecture", at(9), at(10, 30)), DAY + timedelta(days=1)
    c = card([lecture, REPORT, DECK, ROADMAP], at(18), after=[REPORT, ROADMAP])
    assert rows(c)[1:] == [("17:00", "Q4 deck to Priya", "was due · Work", "bad"),
                           ("24:00", "Lab report 3 is due", "due · Moodle", "bad")]
    assert c["foot"] == "Tomorrow starts at 09:30 with Roadmap review"
    assert today.next_change([REPORT], at(18), LISBON) == at(0, 0, 1)
    # Once it is midnight it is over, with its day.
    assert rows(card([REPORT], at(0, 5, 1), day=tomorrow))[0][1] == "Nothing on your calendar"
    assert today.day_line([REPORT], at(0, 5, 1), LISBON) == "Nothing on your calendar today."
    assert rows(card([REPORT], at(9, 0, 1))) == [("24:00", "Lab report 3 is due", "was due · Moodle", "gone")]
    # Only what is due: a meeting at midnight begins the day, and so does what has a length.
    for begins in ({**REPORT, "due": False}, {**REPORT, "end": at(1, 0, 1)}):
        assert today.events_of([begins], DAY, LISBON) == [] != today.events_of([begins], tomorrow, LISBON)


def test_what_is_due_at_midnight_is_said_to_be_due_at_midnight():
    now, wednesday = at(18), DAY + timedelta(days=1)
    essay = event(8, "Essay 2", at(0, 0, 2), due=True)
    assert today.day_line([REPORT, ROADMAP], now, LISBON) == "Lab report 3 is due at midnight."
    assert today.day_line([essay], now, LISBON, wednesday) == "Tomorrow: Essay 2 is due at midnight."
    assert [f.text for f in today.facts([REPORT, essay], now, LISBON)] == [
        "Lab report 3 is due today at midnight", "Essay 2 is due tomorrow at midnight"]
    assert [f.text for f in today.facts([essay], at(8), LISBON)] == ["Essay 2 is due tomorrow at midnight"]
    assert [f.text for f in today.facts([event(8, "Essay 2", at(0, 0, 3), due=True)], at(8, 0, 1), LISBON)] == [
        "Essay 2 is due tomorrow at midnight"]
    assert today.facts([REPORT], now, LISBON, hours=False) == [] == today.facts([REPORT], at(0, 0, 1), LISBON)


def test_the_foot_names_what_is_due_at_the_next_midnight_with_its_own_day():
    def foot(*events):
        return card([], at(18), after=events)["foot"]
    essay = event(8, "Essay 2", at(0, 0, 2), due=True)
    assert foot(REPORT) == ""                                       # it is on the card itself
    assert foot(REPORT, essay) == "Essay 2 is due tomorrow at midnight"
    assert foot(event(9, "Night train", at(0, 0, 2), at(6, 0, 2)), essay) == "Essay 2 is due tomorrow at midnight"
    assert foot(essay, ROADMAP) == "Tomorrow starts at 09:30 with Roadmap review"
    assert foot({**essay, "start": at(0, 0, 3), "end": at(0, 0, 3)}) == "Essay 2 is due on Thursday at midnight"


def test_the_agent_reads_what_is_due_at_midnight_under_its_own_day():
    text = today.day_text([REPORT], [calendar()], [DAY, DAY + timedelta(days=1)], at(18), LISBON).split("\n")
    assert text[3:] == ["Tue 30 Sep 2025 (today)", f"due midnight | Lab report 3 is due | calendar: Moodle | ref: {REPORT['ref']}",
                        "", "Nothing on Wed 1 Oct."]
    assert "when: Tue 30 Sep 2025, due midnight" in today.event_text(REPORT, LISBON)


@pytest.mark.parametrize("day", [date(2026, 3, 29), date(2026, 10, 25)])
def test_a_midnight_is_the_end_of_a_day_of_any_length(day):
    due = event(6, "Lab report 3", today.midnight(day + timedelta(days=1), LISBON), due=True)
    assert [today.events_of([due], day + timedelta(days=n), LISBON) for n in (-1, 0, 1)] == [[], [due], []]
    beirut = ZoneInfo("Asia/Beirut")                                # its day has no 00:00, and begins all the same
    first = event(6, "Lab report 3", today.midnight(date(2026, 3, 29), beirut), due=True)
    assert today.events_of([first], date(2026, 3, 28), beirut) == [first]
    assert today.events_of([first], date(2026, 3, 29), beirut) == []


def test_two_events_that_overlap_name_each_other_and_only_while_both_are_ahead():
    shift = event(6, "Café shift", at(17), at(20), on=2, calendar="Shifts", place="Rua Augusta")
    study = event(7, "Study block", at(19), at(21))
    c = by(card([shift, study]))
    assert c["Study block"]["sub"] == "Clash: Café shift until 20:00" and c["Study block"]["state"] == "warn"
    assert c["Café shift"]["sub"] == "Clash: Study block until 21:00 · Rua Augusta"
    c = by(card([shift, study], at(19, 30)))
    assert c["Study block"]["sub"] == "Clash: Café shift until 20:00 · now, until 21:00"
    c = by(card([shift, study], at(20, 30)))
    assert (c["Study block"]["state"], c["Café shift"]["state"]) == ("active", "gone")


@pytest.mark.parametrize("other", [
    event(8, "Lunch", at(10), at(11), free=True), event(8, "Report", at(10, 20), due=True),
    event(8, "A moment", at(10, 20)), event(8, "Next", at(10, 50), at(12)), whole(8, "Offsite"),
    event(8, "On call", at(9, 0, -1), at(9, 0, 6))])
def test_what_does_not_take_the_same_time_is_no_clash(other):
    assert "warn" not in [r["state"] for r in card([REVIEW, other])["rows"]]


def test_a_third_event_in_a_clash_is_counted():
    others = [event(8, "A", at(10), at(11)), event(9, "B", at(10, 30), at(12))]
    assert by(card([REVIEW, *others]))["Design review"]["sub"].startswith("Clash: A until 11:00 and 1 more · Meet")


def test_the_same_meeting_in_two_calendars_is_one_row_the_one_that_says_more():
    plain = {**event(1, "Busy", at(10), at(10, 50), on=2), "url": None}              # a link with busy times only
    copied = event(77, "design review", at(10), at(10, 50), on=3)                    # a copy made by hand
    c = card([plain, copied, REVIEW])
    assert rows(c) == [("10:00", "Design review", "Meet · Priya, Leo and 4 more", "ok")]
    assert c["rows"][0]["id"] == REVIEW["ref"] and len(c["rows"][0]["actions"]) == 1
    # Two in one calendar, or two different calls, are two.
    assert len(card([REVIEW, event(78, "Design review", at(10), at(10, 50))])["rows"]) == 2
    assert len(card([REVIEW, event(79, "Design review", at(10), at(10, 50), on=2, call=meet("zzz-zzzz-zzz"))])["rows"]) == 2


# -- the free stretches --

def test_a_free_stretch_is_an_hour_or_more_between_two_events_and_not_one_that_is_over():
    def free(events, now=None, **kw):
        return [(r["when"], r["title"]) for r in card(events, now, **kw)["rows"] if r["id"].startswith("free:")]
    assert free(MAYA) == [("10:50", "Free until 13:00"), ("14:00", "Free until 15:30")]
    assert free(MAYA, at(11, 30)) == [("10:50", "Free until 13:00"), ("14:00", "Free until 15:30")]
    assert free(MAYA, at(13)) == [("14:00", "Free until 15:30")]
    assert free(MAYA, day=DAY, now=at(9, 0, 1)) == []                               # nobody is free yesterday
    assert free([REVIEW, event(6, "Next", at(11, 49), at(12))]) == []
    # What takes no time does not end one, and a long event under short ones does.
    lunch = event(6, "Lunch", at(12), at(12, 30), free=True)
    assert free([REVIEW, lunch, DECK, ONE]) == [("10:50", "Free until 13:00")]
    assert free([event(6, "Workshop", at(9), at(12, 30)), REVIEW, ONE]) == []


# -- what the time alone does not say --

def test_all_day_events_come_first_and_say_how_long_they_go_on():
    c = card([REVIEW, whole(6, "Offsite in Porto", DAY - timedelta(days=1), DAY + timedelta(days=1)), whole(7, "Holiday")])
    assert rows(c)[:2] == [("all day", "Offsite in Porto", "until Wed 1 Oct", "ok"), ("all day", "Holiday", "", "ok")]
    assert rows(card([whole(6, "Offsite", DAY - timedelta(days=1), DAY - timedelta(days=1))]))[0][1] == "Nothing on your calendar"


def test_what_began_the_day_before_stands_at_midnight_and_what_ends_at_midnight_is_not_on_the_next_day():
    night = event(6, "Night shift", at(22, 0, -1), at(6))
    assert rows(card([night], at(5)))[0] == ("00:00", "Night shift", "now, until 06:00 · since Mon 22:00", "active")
    late = event(7, "Late show", at(21), at(0, 0, 1))
    assert rows(card([late], at(22)))[0] == ("21:00", "Late show", "now, until midnight", "active")
    assert today.events_of([late], DAY + timedelta(days=1), LISBON) == []
    trip = event(8, "On call", at(9, 0, -1), at(9, 0, 6))
    assert rows(card([trip]))[0] == ("all day", "On call", "now, until Mon 09:00 · since Mon 09:00", "active")


def test_people_are_called_by_the_name_they_go_by():
    def sub(**more):
        return card([event(6, "Sync", at(12), at(13), **more)])["rows"][0]["sub"]
    assert sub(people=["Shah, Priya"], guests=1) == "Priya"
    assert sub(people=["leo.park@acme.example", "Priya Shah"], guests=2) == "leo.park and Priya"
    assert sub(people=["Priya Shah"], guests=30) == "Priya and 29 more"
    assert sub(guests=1) == "1 person" and sub(people="Priya", guests="7") == ""
    assert card([{**ONE, "guests": 4}])["rows"][0]["sub"] == "Meet · Leo and 3 more"     # the title names only one


def test_where_is_the_room_and_the_call_and_never_the_call_twice():
    teams = {"service": "teams", "url": "https://teams.microsoft.com/l/meetup-join/19%3ameeting"}

    def sub(place, call=teams):
        return card([event(6, "Sync", at(12), at(13), place=place, call=call)])["rows"][0]["sub"]
    assert sub("Microsoft Teams Meeting") == "Teams" and sub("") == "Teams" and sub("Room 2") == "Room 2 and Teams"
    assert sub("Room 2; Microsoft Teams Meeting") == "Room 2; Microsoft Teams Meeting"
    assert sub("https://video.example.com/r/123?pwd=x", None) == "video.example.com"
    assert sub("https://[broken", None) == ""


def test_an_invitation_nobody_answered_says_so_and_a_long_line_drops_whole_parts_from_its_end():
    c = card([{**REVIEW, "answer": "waiting"}, {**SYNC, "answer": "maybe"}])
    assert [r[2] for r in rows(c) if r[2]] == ["Meet · not answered yet · Priya, Leo and 4 more",
                                               "Room 4B and Meet · maybe · 5 people"]
    long = event(6, "A" * 200, at(10), at(12), place="B" * 100)
    sub = card([{**REVIEW, "answer": "waiting"}, long], at(10, 5))["rows"][0]["sub"]
    assert len(sub) <= 100 and sub.endswith("now, until 10:50 · Meet") and sub.startswith("Clash: AAA")


def test_an_event_with_nothing_else_to_say_names_its_calendar_when_there_are_several():
    plain = event(6, "Dentist", at(12), at(13))
    assert card([plain])["rows"][0]["sub"] == ""
    assert card([plain], calendars=[calendar(), calendar(2, "Home")])["rows"][0]["sub"] == "Work"


# -- Join --

def test_one_join_is_orange_the_call_that_is_on_or_about_to_begin_or_next():
    def orange(now, events=MAYA, day=DAY):
        return [r["title"] for r in card(events, now, day=day)["rows"] if any(a["style"] == "primary" for a in r["actions"])]
    assert orange(at(8, 55)) == ["Design review"] and orange(at(10, 30)) == ["Design review"]
    assert orange(at(11)) == ["1:1 with Leo"] and orange(at(16, 30)) == []
    workshop = event(6, "Workshop", at(9), at(17), call=meet("www-wwww-www"))
    assert orange(at(10, 30), [*MAYA, workshop]) == ["Design review"]               # the last to have begun
    assert orange(at(9, 54), [*MAYA, workshop]) == ["Workshop"]
    assert orange(at(9, 56), [*MAYA, workshop]) == ["Design review"]                # four minutes away
    assert orange(at(8, 55), [{**ROADMAP, "call": meet()}], DAY + timedelta(days=1)) == []     # not today's to join


def test_join_and_the_click_are_only_for_an_address_that_is_what_it_says():
    bad = event(6, "Trap", at(10), at(11), call={"service": "meet", "url": "https://meet.google.com.example.com/abc"},
                url="javascript:alert(1)")
    row = card([bad])["rows"][0]
    assert row["actions"] == [] and row["opens"] is None and row["sub"] == ""


# -- a full day --

def test_a_full_day_drops_its_free_stretches_then_what_is_over_then_its_end():
    hours = [event(20 + n, f"Hour {n}", at(8 + n), at(8 + n, 30)) for n in range(12)]
    gaps = [e for n, e in enumerate(hours) if n % 2 == 0]
    assert len(card(gaps)["rows"]) == 11 and card(gaps)["say"] == "From your calendar · as of 08:51"
    c = card([*hours, event(6, "Late", at(21, 30), at(22))], at(7))
    assert [r["title"] for r in c["rows"]] == [f"Hour {n}" for n in range(12)] and c["foot"] == "and 1 more today"
    c = card([*hours, event(6, "Late", at(21, 30), at(22))], at(9, 45))
    assert [r["title"] for r in c["rows"]] == [*(f"Hour {n}" for n in range(1, 12)), "Late"]
    assert c["say"] == "From your calendar · as of 08:51" and c["foot"] == ""       # what is over is not missed


def test_what_is_missing_is_counted_where_the_list_ends_and_not_beside_the_calendars():
    hours = [event(20 + n, f"Hour {n}", at(7 + n), at(7 + n, 30)) for n in range(16)]
    office = calendar(2, "Office", "error", 0)
    c = card(hours, at(6), [calendar(), office], after=[ROADMAP])
    assert c["say"] == "From your calendar · as of 08:51 · Office could not be read"
    assert c["foot"] == "and 4 more today. Tomorrow starts at 09:30 with Roadmap review"
    assert card(hours, at(6, 0, -1), day=DAY)["foot"] == "and 4 more that day"


def test_what_is_due_tonight_is_the_last_thing_a_full_day_cuts():
    classes = [event(20 + n, f"Class {n}", at(8 + n), at(8 + n, 30)) for n in range(13)]
    report = event(6, "Lab report 3", at(23, 59), due=True, calendar="Canvas")
    c = card([*classes, report], at(7, 45))
    assert [r["title"] for r in c["rows"]] == [*(f"Class {n}" for n in range(11)), "Lab report 3"]
    assert c["rows"][-1]["state"] == "bad" and c["foot"] == "and 2 more today"
    many = [event(40 + n, f"Due {n:02}", at(9 + n), due=True) for n in range(14)]
    c = card([*many, *classes[:1]], at(7, 45))
    assert [r["title"] for r in c["rows"]] == [f"Due {n:02}" for n in range(12)] and c["foot"] == "and 3 more today"


def test_a_calendar_full_of_birthdays_does_not_push_the_meetings_out():
    c = card([*(whole(30 + n, f"Birthday {n:02}") for n in range(14)), *MAYA])
    titles = [r["title"] for r in c["rows"]]
    assert len(titles) == 12 and titles[-4:] == ["Design review", "1:1 with Leo", "Pricing sync", "Q4 deck to Priya"]
    assert c["foot"] == "and 6 more today"


# -- how fresh it is --

def test_as_of_is_the_oldest_look_of_those_that_worked_and_what_could_not_be_read_is_named():
    def say(*calendars, now=None):
        return card([REVIEW], now, calendars)["say"]
    assert say(calendar(), calendar(2, "Home", as_of=at(8, 40))) == "From 2 calendars · as of 08:40"
    assert say(calendar(), calendar(2, "Office", "blocked", 0)) == \
        "From your calendar · as of 08:51 · Office could not be read"
    assert say(calendar(), calendar(2, "Shifts", "error", at(18, 0, -1))) == \
        "From your calendar · as of 08:51 · Shifts not read since Mon 18:00"
    assert say(calendar(), calendar(2, "Shifts", as_of=0)) == \
        "From your calendar · as of 08:51 · Shifts is not read yet"
    assert say(calendar(state="error", as_of=at(18, 0, -1))) == \
        "From your calendar · as of Mon 18:00 · could not be renewed"
    assert say(calendar(as_of=at(18, 0, -10))) == "From your calendar · as of 20 Sep 18:00"
    assert say(calendar(), *(calendar(n, f"C{n}", "error", 0) for n in (2, 3, 4))) == \
        "From your calendar · as of 08:51 · 3 more could not be read"
    assert say(calendar(state="error", as_of=0)) == "Your calendar could not be read."
    assert say(calendar(state="setup", as_of=0)) == say() == "No calendar is connected yet."
    assert len(say(calendar(), *(calendar(n, "N" * 90, "error", at(18, 0, -1)) for n in (2, 3)))) <= 160


def test_a_calendar_that_stopped_says_why_where_the_day_is_read():
    old = calendar(state="error", as_of=at(18, 0, -1), note=GONE)
    c = card([REVIEW], calendars=[old])
    assert c["say"] == f"From your calendar · as of Mon 18:00 · {GONE}" and len(c["rows"]) == 1
    never = card([], calendars=[{**old, "as_of": 0}])
    assert (never["say"], never["rows"]) == (f"Your calendar could not be read. {GONE}", [])
    # Beside others it has a row of its own, under the day.
    c = card([REVIEW], calendars=[calendar(), calendar(2, "Shifts", "error", at(18, 0, -1), note=GONE)])
    assert c["say"] == "From your calendar · as of 08:51 · Shifts not read since Mon 18:00"
    assert rows(c)[1:] == [("", "Shifts", GONE, "gone")]
    assert c["rows"][1]["opens"] is None and c["rows"][1]["actions"] == []
    # One that works has nothing to explain, and a reason with no words is no row.
    busy = calendar(2, "Shifts", note="This link gives busy times only, so events have no names.")
    assert len(card([REVIEW], calendars=[calendar(), busy, calendar(3, "Gym", "error", 0)])["rows"]) == 1


def test_no_calendar_could_be_read_is_one_sentence_for_the_card_and_the_line():
    def said(*calendars):
        sentence = today.unread(iter(calendars))
        assert card([], calendars=calendars)["say"] == sentence
        assert today.day_line([], at(8), LISBON, calendars=calendars) == sentence
        return sentence
    assert said(calendar(as_of=0)) == "Your calendar has not been read yet."
    assert said(calendar(state="error", as_of=0)) == "Your calendar could not be read."
    assert said(calendar(state="error", as_of=0, note=GONE)) == f"Your calendar could not be read. {GONE}"
    assert said(calendar(as_of=0), calendar(2, "Shifts", "error", 0, note=GONE)) == "Your calendars could not be read."
    assert said(calendar(as_of=0), calendar(2, "Shifts", as_of=0)) == "Your calendars have not been read yet."
    assert said(calendar(state="error", as_of=0, note=GONE), hidden()) == "Work could not be read."
    assert said(calendar(as_of=0), hidden()) == "Work has not been read yet."
    assert said(calendar(state="blocked", as_of=0)) == "Your calendar could not be read."       # it has no page to open
    assert said(hidden()) == "Your calendar hides its private link. It opens its own page."
    assert said(hidden(), hidden(3)) == "Your calendars hide their private links. Each opens its own page."
    assert today.unread([calendar(), calendar(2, "Shifts", "error", 0)]) == ""
    assert today.unread([calendar(state="error", as_of=at(18, 0, -1), note=GONE)]) == ""
    assert today.unread([]) == today.unread(None) == today.unread([calendar(state="setup", as_of=0)]) == ""


def test_a_day_is_empty_only_when_every_copy_says_so():
    def row(*calendars, day=DAY):
        [first, *_others] = rows(card([], calendars=calendars, day=day))
        return first[1]
    some = "Nothing on the calendars I could read"
    assert row(calendar(), calendar(2, "Shifts")) == row(calendar(), hidden()) == "Nothing on your calendar"
    assert row(calendar(), calendar(2, "Shifts", "error", 0, note=GONE)) == some
    assert row(calendar(), calendar(2, "Shifts", as_of=0)) == some
    assert row(calendar(state="error", as_of=at(18, 0, -60))) == some
    # A copy goes 45 days ahead, so one that is older than that says nothing of today, whatever its state.
    assert row(calendar(as_of=at(18, 0, -45))) == "Nothing on your calendar" and row(calendar(as_of=at(18, 0, -46))) == some


# -- a calendar that hides its link --

def test_a_hidden_calendar_is_a_quiet_row_that_opens_its_page_and_no_failure():
    google = "https://calendar.google.com/calendar/r/day"
    c = card(MAYA, calendars=[hidden(), calendar(), hidden(3, "Google Calendar", google)])
    assert c["say"] == "From your calendar · as of 08:51"
    assert rows(c)[-2:] == [("", "Office", "Hides its link. Open its page.", "ok"),
                            ("", "Google Calendar", "Hides its link. Open its page.", "ok")]
    assert [(r["id"], r["opens"], r["actions"]) for r in c["rows"][-2:]] == [
        ("page:calendar:c2", {"kind": "url", "value": "https://outlook.office.com/calendar/view/day"}, []),
        ("page:calendar:c3", {"kind": "url", "value": google}, [])]
    # The day itself is as it was, but for the stretches it was said to be free: nobody knows that of Office's day.
    assert rows(c)[:-2] == [r for r in rows(card(MAYA)) if not r[1].startswith("Free")] != rows(card(MAYA))
    alone = card([], calendars=[hidden(), hidden(3, "Google Calendar", google)], after=[ROADMAP])
    assert [r["opens"]["value"] for r in alone["rows"]] == ["https://outlook.office.com/calendar/view/day", google]
    assert rows(card([], calendars=[calendar(), hidden()])) == [
        ("", "Nothing on your calendar", "", "gone"), ("", "Office", "Hides its link. Open its page.", "ok")]


def test_a_full_day_keeps_the_way_to_a_hidden_calendars_page():
    hours = [event(20 + n, f"Hour {n}", at(8 + n), at(8 + n, 30)) for n in range(14)]
    c = card(hours, at(7), [calendar(), hidden()])
    assert [r["title"] for r in c["rows"]] == [*(f"Hour {n}" for n in range(11)), "Office"]
    assert c["foot"] == "and 3 more today"
    several = [calendar(), *(calendar(n, f"C{n}", "error", 0, note=GONE) for n in (2, 3, 4)), hidden(5)]
    titles = [r["title"] for r in card(hours, at(7), several)["rows"]]
    assert titles == [*(f"Hour {n}" for n in range(9)), "Office", "C2", "C3"]       # a page before a reason, and three at most
    assert [r["title"] for r in card(hours[:2], at(7), several)["rows"]] == ["Hour 0", "Hour 1", "Office", "C2", "C3", "C4"]


# -- how the next day starts --

def test_the_foot_is_the_first_timed_event_of_the_next_day_that_has_one():
    def foot(*events, now=None, day=DAY):
        return card([], now, day=day, after=events)["foot"]
    assert foot(whole(6, "Holiday", DAY + timedelta(days=1)), ROADMAP) == "Tomorrow starts at 09:30 with Roadmap review"
    thursday = event(6, "Standup", at(9, 15, 2), at(9, 30, 2))
    assert foot(thursday) == "Thursday starts at 09:15 with Standup"
    assert foot({**thursday, "start": at(9, 0, 9), "end": at(10, 0, 9)}) == "Thu 9 Oct starts at 09:00 with Standup"
    assert foot(ROADMAP, thursday, now=at(20), day=DAY + timedelta(days=1)) == "Thursday starts at 09:15 with Standup"
    early = event(7, "Gym", at(7, 0, 1), at(8, 0, 1), free=True)
    due = event(8, "Lab report 3", at(8, 0, 1), due=True)
    assert foot(early, due, ROADMAP) == "Tomorrow starts at 09:30 with Roadmap review"
    assert foot(due) == "Lab report 3 is due tomorrow at 08:00"
    assert foot({**due, "start": at(8, 0, 2), "end": at(8, 0, 2)}) == "Lab report 3 is due on Thursday at 08:00"
    assert foot(REVIEW, whole(6, "Holiday", DAY + timedelta(days=1))) == foot() == ""


# -- the clocks change --

@pytest.mark.parametrize("day, hours", [(date(2026, 3, 29), 23), (date(2026, 10, 25), 25), (date(2026, 3, 28), 24)])
def test_a_day_is_as_long_as_it_is(day, hours):
    lo, hi = today.midnight(day, LISBON), today.midnight(day + timedelta(days=1), LISBON)
    assert hi - lo == hours * 3600
    last = event(6, "Last minute", hi - 60, hi)
    first = event(7, "First minute", lo, lo + 60)
    next_day = event(8, "Next day", hi, hi + 60)
    assert [e["title"] for e in today.events_of([next_day, last, first], day, LISBON)] == ["First minute", "Last minute"]
    c = card([last, next_day, first], lo - 3600, day=day, after=[next_day])
    assert rows(c)[0][0] == "00:00" and rows(c)[-1][0] == "23:59" and c["title"].startswith("Tomorrow · Su" if hours != 24 else
                                                                                           "Tomorrow · Sa")


def test_the_hour_that_happens_twice_is_two_hours_of_free_time_and_the_one_that_does_not_is_none():
    def utc(day, hour, minute=0):
        return datetime(day.year, day.month, day.day, hour, minute, tzinfo=UTC).timestamp()
    autumn = date(2026, 10, 25)            # at 02:00 the clock goes back to 01:00, which is 01:00 UTC
    a, b = event(6, "Before", utc(autumn, 0) - 1800, utc(autumn, 0)), event(7, "After", utc(autumn, 2), utc(autumn, 3))
    c = card([a, b], utc(autumn, 0) - 7200, [calendar(as_of=utc(autumn, 0) - 7200)], day=autumn)
    assert [r[:2] for r in rows(c)] == [("00:30", "Before"), ("01:00", "Free until 02:00"), ("02:00", "After")]
    spring = date(2026, 3, 29)             # at 01:00 it goes to 02:00
    a, b = event(6, "Before", utc(spring, 0), utc(spring, 0, 45)), event(7, "After", utc(spring, 1, 15), utc(spring, 2))
    c = card([a, b], utc(spring, 0) - 7200, [calendar(as_of=utc(spring, 0) - 7200)], day=spring)
    assert [r[:2] for r in rows(c)] == [("00:00", "Before"), ("02:15", "After")]      # half an hour, whatever the clock says


def test_a_zone_whose_midnight_does_not_exist_still_has_a_day():
    beirut, day = ZoneInfo("Asia/Beirut"), date(2026, 3, 29)      # 00:00 is 01:00 there
    lo, hi = today.midnight(day, beirut), today.midnight(day + timedelta(days=1), beirut)
    assert hi - lo == 23 * 3600 and datetime.fromtimestamp(lo, beirut).date() == day
    assert datetime.fromtimestamp(lo - 1, beirut).date() == day - timedelta(days=1)


def test_an_all_day_event_is_on_its_own_dates_in_any_zone():
    e = whole(6, "Offsite")
    for zone in ("Pacific/Kiritimati", "Pacific/Pago_Pago", "Asia/Kathmandu"):
        assert [today.events_of([e], DAY + timedelta(days=n), ZoneInfo(zone)) for n in (-1, 0, 1)] == [[], [e], []]


def test_with_no_zone_given_the_machines_own_is_used(monkeypatch):
    monkeypatch.setenv("TZ", "America/New_York")
    time.tzset()
    try:
        zone = ZoneInfo("America/New_York")
        for day in (DAY, date(2026, 3, 8), date(2026, 11, 1)):
            assert today.midnight(day) == today.midnight(day, zone)
        now, given = at(8, 55, tz=zone), [{**e, "start": e["start"] + 5 * 3600, "end": e["end"] + 5 * 3600} for e in MAYA]
        assert today.day_card(given, [calendar()], DAY, now, after=given) == \
            today.day_card(given, [calendar()], DAY, now, zone, given)
        assert today.day_line(given, now) == today.day_line(given, now, zone) == "Design review at 10:00, then 3 more."
        assert today.facts(given, now) == today.facts(given, now, zone)
        assert "Times are in EDT." in today.day_text(given, [calendar()], [DAY], now)
    finally:
        monkeypatch.undo()
        time.tzset()


# -- the line beside the card --

@pytest.mark.parametrize("hour, line", [
    (8, "Design review at 10:00, then 3 more."), (10.2, "Design review until 10:50, then 3 more."),
    (15, "Pricing sync at 15:30, then 1 more."), (16.5, "Q4 deck to Priya is due at 17:00."),
    (18, "Nothing left today.")])
def test_the_line_is_what_is_on_or_next_and_how_much_follows(hour, line):
    assert today.day_line(MAYA, at(0) + hour * 3600, LISBON) == line


def test_a_day_that_is_over_is_over_as_far_as_the_calendars_could_be_read():
    def line(*calendars):
        return today.day_line(MAYA, at(18), LISBON, calendars=calendars)
    assert line(calendar()) == "Nothing left today."
    assert line(calendar(), hidden()) == "Nothing left today. Office opens its own page."
    assert line(calendar(), calendar(2, "Office", "error", 0)) == "Nothing left that I could read."
    assert line(calendar(), unreached()) == "Nothing left that I could read."


UNREACHED = "I can't reach that calendar yet. I'll keep trying."


def unreached(n=2, name="School"):
    """One whose private link is stored and that no look has reached so far."""
    return calendar(n, name, "setup", 0, note=UNREACHED)


def test_a_calendar_that_was_never_reached_is_one_that_was_not_read_and_an_abandoned_setup_is_none():
    c = card([], calendars=[calendar(), unreached()])
    assert c["say"] == "From your calendar · as of 08:51 · School is not read yet"
    assert rows(c) == [("", "Nothing on the calendars I could read", "", "gone"), ("", "School", UNREACHED, "gone")]
    assert today.day_line([], at(8, 55), LISBON, calendars=[calendar(), unreached()]) == \
        "Nothing on the calendars I could read."
    text = today.day_text([], [calendar(), unreached()], [DAY], at(8, 55), LISBON).split("\n")
    assert f"Calendar School: not read yet. {UNREACHED}" in text
    assert text[-1] == "Nothing on Tue 30 Sep in what could be read, so it is not known to be free."
    assert today.unread([unreached(1)]) == f"Your calendar has not been read yet. {UNREACHED}"
    walked_off = calendar(3, "Calendar", "setup", 0)
    assert today.kept([calendar(), walked_off]) == [calendar()]
    assert rows(card([], calendars=[calendar(), walked_off])) == [("", "Nothing on your calendar", "", "gone")]


def test_a_day_is_said_to_be_free_only_when_all_of_it_is_known():
    def free(*calendars):
        return [r[1] for r in rows(card(MAYA, calendars=calendars)) if r[1].startswith("Free")]
    assert free(calendar()) == free(calendar(), calendar(2, "Home")) == ["Free until 13:00", "Free until 15:30"]
    for other in (hidden(), unreached(), calendar(2, "Office", "error", 0, note=GONE),
                  calendar(2, "Office", "error", at(18, 0, -1), note=GONE), calendar(2, "Office", as_of=0)):
        assert free(calendar(), other) == [], other


def test_a_day_of_twenty_three_hours_is_a_whole_day_like_any_other():
    berlin = ZoneInfo("Europe/Berlin")
    for day in (date(2026, 3, 28), date(2026, 3, 29), date(2026, 10, 25)):
        def then(hour, days=0, day=day):
            d = day + timedelta(days=days)
            return datetime(d.year, d.month, d.day, hour, tzinfo=berlin).timestamp()
        out, brunch, tea = (event(1, "Out of office", then(0), then(0, 1)), event(2, "Brunch", then(11), then(13)),
                            event(3, "Tea", then(17), then(18)))
        now = then(8)
        c = card([out, brunch, tea], now, [calendar(as_of=now)], day, berlin)
        assert not [r for r in c["rows"] if r["state"] == "warn"], day
        assert "Free until 17:00" in [r["title"] for r in c["rows"]], day
        assert today.day_line([out, brunch, tea], now, berlin).startswith("Brunch at 11:00"), day


def test_the_line_of_a_day_with_no_times_and_of_other_days():
    now, tomorrow = at(8), DAY + timedelta(days=1)
    assert today.day_line([], now, LISBON) == "Nothing on your calendar today."
    assert today.day_line(None, now, LISBON, tomorrow) == "Nothing on your calendar tomorrow."
    assert today.day_line([], now, LISBON, DAY + timedelta(days=20)) == "Nothing on your calendar on Mon 20 Oct."
    assert today.day_line(MAYA, now, LISBON, day=tomorrow) == "Tomorrow: Roadmap review at 09:30."
    assert today.day_line(MAYA, at(8, 0, 1), LISBON, day=DAY) == "Tue 30 Sep: Design review at 10:00, then 3 more."
    assert today.day_line([whole(6, "Offsite")], now, LISBON) == "Offsite, all day."
    assert today.day_line([whole(6, "Offsite"), whole(7, "Essay 2", due=True)], now, LISBON) == \
        "Essay 2 is due today, and 1 more."
    on_call = event(8, "On call", at(9, 0, -1), at(9, 0, 6))
    assert today.day_line([on_call, REVIEW], now, LISBON) == "Design review at 10:00, then 1 more."
    assert today.day_line([on_call], now, LISBON) == "On call until Mon 09:00."


def test_the_line_says_a_day_is_empty_only_as_far_as_the_calendars_could_be_read():
    now, tomorrow = at(8), DAY + timedelta(days=1)

    def line(*calendars, day=None, events=()):
        return today.day_line(events, now, LISBON, day, calendars)
    failed, unseen = calendar(2, "Shifts", "error", at(18, 0, -1), note=GONE), calendar(2, "Shifts", as_of=0)
    assert line(calendar()) == line() == "Nothing on your calendar today."
    assert line(calendar(), failed) == line(calendar(), unseen) == line(failed) == "Nothing on the calendars I could read."
    assert line(calendar(), failed, day=tomorrow) == "Tomorrow: nothing on the calendars I could read."
    assert line(calendar(), failed, day=DAY + timedelta(days=20)) == \
        "Mon 20 Oct: nothing on the calendars I could read."
    assert line(calendar(as_of=at(8, 0, -60))) == "Nothing on the calendars I could read."
    assert line({**failed, "as_of": 0}) == f"Your calendar could not be read. {GONE}"
    assert line(unseen, day=tomorrow) == "Your calendar has not been read yet."
    assert line(calendar(), failed, events=MAYA) == line(events=MAYA) == "Design review at 10:00, then 3 more."


def test_the_line_of_an_empty_day_names_the_calendar_that_hides_its_link():
    now, tomorrow = at(8), DAY + timedelta(days=1)

    def line(*others, day=None):
        return today.day_line([], now, LISBON, day, [calendar(), *others])
    assert line(hidden()) == "Nothing on your calendar today. Office opens its own page."
    assert line(hidden(), day=tomorrow) == "Nothing on your calendar tomorrow. Office opens its own page."
    assert line(hidden(), hidden(3, "School")) == "Nothing on your calendar today. Office and School open their own pages."
    assert line(hidden(), hidden(3, "School"), hidden(4, "Gym")) == \
        "Nothing on your calendar today. Office, School and 1 more open their own pages."
    assert line(hidden(), calendar(3, "Shifts", "error", 0)) == "Nothing on the calendars I could read."
    assert len(line(hidden(name="Office " * 30))) < 80


def test_a_title_that_says_it_is_due_is_not_said_to_be_due_twice():
    report = event(6, "Lab report is due", at(22, 59), due=True)
    tomorrow = {**report, "start": at(22, 59, 1), "end": at(22, 59, 1)}
    quiz = whole(7, "Quiz 1 IS DUE.", due=True)
    assert today.day_line([report], at(8), LISBON) == "Lab report is due at 22:59."
    assert today.day_line([quiz], at(8), LISBON) == "Quiz 1 is due today."
    assert today.day_line([tomorrow], at(8), LISBON, DAY + timedelta(days=1)) == "Tomorrow: Lab report is due at 22:59."
    assert card([], after=[tomorrow])["foot"] == "Lab report is due tomorrow at 22:59"
    assert [f.text for f in today.facts([report, tomorrow, quiz], at(8), LISBON)] == [
        "Lab report is due today at 22:59", "Quiz 1 is due today", "Lab report is due tomorrow at 22:59"]
    assert today.meeting_line(report, at(22, 49))["line"] == "Lab report is due in 10 min"
    # Only at the end of what is due, also when the title is cut, and never down to nothing.
    assert today.day_line([{**report, "due": False}], at(8), LISBON) == "Lab report is due at 22:59."
    assert today.day_line([{**report, "title": "What is due and when"}], at(8), LISBON) == \
        "What is due and when is due at 22:59."
    assert today.day_line([{**report, "title": "Essay " * 12 + "is due"}], at(8), LISBON).count("is due") == 1
    assert today.day_line([{**report, "title": "is due"}], at(8), LISBON) == "No title is due at 22:59."


# -- the welcome line --

def test_the_welcome_line_is_told_the_first_meeting_ahead_and_what_is_due_within_two_days():
    late = event(6, "Lab report 3", at(23, 59, 1), due=True)
    far = event(7, "Essay 2", at(23, 59, 2), due=True)
    found = today.facts([*MAYA, late, far], at(8, 55), LISBON)
    assert [(f.kind, f.text) for f in found] == [
        ("meeting", "Design review at 10:00"), ("due", "Q4 deck to Priya is due today at 17:00"),
        ("due", "Lab report 3 is due tomorrow at 23:59")]
    assert found[0].key == "meeting" and len({f.key for f in found}) == 3
    assert all(f.kind in greet.KINDS and not f.text.endswith(".") for f in found)
    assert today.facts(MAYA, at(10, 30), LISBON)[0].text == "1:1 with Leo at 13:00"     # one that has begun is not ahead
    assert today.facts(MAYA, at(16, 30), LISBON)[0].kind == "due"
    assert today.facts(MAYA, at(17), LISBON) == []


def test_what_is_due_is_news_again_on_a_new_day_and_a_meeting_when_it_is_another():
    report = event(6, "Lab report 3", at(23, 59, 1), due=True)
    a, b = today.facts([report], at(8), LISBON), today.facts([report], at(9), LISBON)
    assert a == b
    [c] = today.facts([report], at(8, 0, 1), LISBON)
    assert c.key == a[0].key and c.value != a[0].value and c.text == "Lab report 3 is due today at 23:59"
    first, second = (today.facts(MAYA, at(h), LISBON)[0] for h in (8, 12))
    assert first.key == second.key and first.value != second.value


def test_a_fact_of_a_date_with_no_time_a_nameless_meeting_and_a_long_title():
    essay = whole(6, "Essay 2", DAY + timedelta(days=1), due=True)
    [f] = today.facts([essay], at(8), LISBON)
    assert f.text.startswith("Essay 2 is due") and "00:00" not in f.text
    assert today.facts([whole(6, "Essay 2", DAY + timedelta(days=2), due=True)], at(8), LISBON) == []    # past 48 hours
    [f] = today.facts([event(7, "Busy", at(10), at(11))], at(8), LISBON)
    assert f.text == "A meeting at 10:00"
    [f] = today.facts([event(7, "word " * 40, at(10), at(11))], at(8), LISBON)
    assert len(f.text) < 50 and "…" in f.text
    assert today.facts([event(7, "Lunch", at(12), at(13), free=True), whole(8, "Holiday")], at(8), LISBON) == []


def test_a_machine_whose_zone_was_never_set_is_told_nothing_with_an_hour_in_it():
    tonight, late = event(6, "Lab report 3", at(23, 59), due=True), event(7, "Essay 2", at(7, 0, 2), due=True)
    dated = whole(8, "Poster", DAY + timedelta(days=1), due=True)
    every = [*MAYA, tonight, late, dated]
    assert [f.text for f in today.facts(every, at(8), LISBON, hours=False)] == [
        "Poster is due tomorrow", "Essay 2 is due on Thursday"]
    assert len(today.facts(every, at(8), LISBON)) == 4 and today.facts(MAYA, at(8), LISBON, hours=False) == []


def test_the_facts_make_a_welcome_line():
    from bombadil.persona import Persona
    p = Persona(name="Maya", voice="plain", greet=True)
    now = datetime.fromtimestamp(at(8, 50), LISBON)
    g = greet.build("boot", p, now, facts=today.facts([REVIEW], at(8, 50), LISBON))
    assert g is not None and g.text == "Good morning, Maya. Design review at 10:00."


# -- the line before a meeting --

def test_a_line_is_owed_five_minutes_before_or_at_the_calendars_own_reminder():
    def times(**more):
        return [(t - at(12)) / 60 for t in today.meeting_times([event(6, "X", at(12), at(13), **more)], at(8))]
    assert times(call=meet()) == times(guests=1) == times(people=["Priya Shah"]) == [-5]
    assert times(alarm=10) == [-10] and times(alarm=1, call=meet()) == [-1] and times(alarm=60) == [-60]
    assert times(alarm=0) == times(alarm=61) == times(alarm=1440) == [-5]
    assert times() == times(alarm=10, free=True) == times(alarm=10, all_day=True) == []
    assert times(alarm=10, due=True) == [-10] and times(due=True) == []


def test_the_times_are_those_ahead_each_once_and_no_further_than_asked():
    twin = event(1, "Design review", at(10), at(10, 50), on=2, guests=2)
    every = [*MAYA, {**ROADMAP, "guests": 3}, twin, event(6, "Same time", at(13), at(14), guests=1)]
    assert today.meeting_times(every, at(8)) == [at(9, 55), at(12, 55), at(15, 25), at(9, 25, 1)]
    assert today.meeting_times(every, at(9, 55)) == [at(12, 55), at(15, 25), at(9, 25, 1)]
    assert today.meeting_times(every, at(8), horizon=5 * 3600) == [at(9, 55), at(12, 55)]
    assert today.meeting_times(None, at(8)) == []


def test_a_line_is_owed_from_its_time_until_the_meeting_is_well_on():
    def due(now):
        return today.meeting_due([REVIEW], now) is not None
    assert [due(at(9, 55) - 1), due(at(9, 55)), due(at(10)), due(at(10, 4)), due(at(10, 5))] == [
        False, True, True, True, False]
    short = event(6, "Two minutes", at(12), at(12, 2), guests=1)
    assert today.meeting_due([short], at(12, 1)) == short and today.meeting_due([short], at(12, 3)) is None


def test_two_meetings_at_one_time_each_get_their_line():
    other = event(6, "All hands", at(10), at(11), guests=200)
    both = [other, REVIEW]
    first = today.meeting_due(both, at(9, 55))
    assert first["ref"] == REVIEW["ref"]                                            # the one with a call to join
    second = today.meeting_due(both, at(9, 55), said={first["ref"]: 7})
    assert second["ref"] == other["ref"]
    assert today.meeting_due(both, at(9, 55), said=[first["ref"], second["ref"]]) is None


def test_the_words_and_the_buttons_of_the_line():
    def line(e, now):
        return today.meeting_line(e, now)["line"]
    said = today.meeting_line(REVIEW, at(9, 55))
    assert said == {"line": "Design review in 5 min · Meet", "actions": [
        {"id": "join", "label": "Join", "style": "primary"}, {"id": "brief", "label": "Brief me", "style": "quiet"}]}
    assert line(REVIEW, at(9, 55) + 3) == "Design review in 5 min · Meet"           # a timer is never early, and a bit late
    assert line(REVIEW, at(9, 59)) == "Design review in 1 min · Meet"
    assert line(REVIEW, at(10)) == "Design review is starting · Meet"
    assert line(REVIEW, at(10, 3)) == "Design review started 3 min ago · Meet"
    assert line(SYNC, at(15, 25)) == "Pricing sync in 5 min · Room 4B and Meet"
    dentist = event(6, "Dentist", at(12), at(13), alarm=30, place="Rua Augusta 12")
    assert today.meeting_line(dentist, at(11, 30)) == {"line": "Dentist in 30 min · Rua Augusta 12", "actions": []}
    assert [a["id"] for a in today.meeting_line({**dentist, "guests": 2}, at(11, 30))["actions"]] == ["brief"]
    assert line(DECK, at(16, 50)) == "Q4 deck to Priya is due in 10 min" and line(DECK, at(17)) == "Q4 deck to Priya is due now"


# -- the agent's text --

def test_the_agents_text_has_a_day_a_heading_and_an_event_a_line_with_the_ref_last():
    days = [DAY + timedelta(days=n) for n in range(-1, 5)]
    text = today.day_text([*MAYA, whole(6, "Offsite", DAY, DAY + timedelta(days=1))],
                          [calendar(), calendar(2, "Office", "blocked", 0, note="This calendar hides its private link.")],
                          days, at(8, 55), LISBON)
    lines = text.split("\n")
    assert lines[:3] == ["Now it is Tue 30 Sep 2025, 08:55. Times are in Europe/Lisbon.", "Calendar Work: as of 08:51.",
                         "Calendar Office: could not be read. This calendar hides its private link."]
    open_end = " in what could be read, so it is not known to be free."
    assert f"Nothing on Mon 29 Sep{open_end}" in lines and f"Nothing on Thu 2 Oct to Sat 4 Oct{open_end}" in lines
    assert "Tue 30 Sep 2025 (today)" in lines and "Wed 1 Oct 2025 (tomorrow)" in lines
    assert f"10:00 to 10:50 | Design review | call: Meet | with: Priya Shah, Leo Park, Marcus Webb and 3 more | " \
           f"calendar: Work | ref: {REVIEW['ref']}" in lines
    assert f"due 17:00 | Q4 deck to Priya | calendar: Work | ref: {DECK['ref']}" in lines
    assert [ln for ln in lines if ln.startswith("all day, Tue 30 Sep to Wed 1 Oct | Offsite")] and text.count("Offsite") == 2
    assert "meet.google.com" not in text and "example.com" not in text


def test_the_agent_is_not_told_that_a_day_is_free_when_no_calendar_was_read():
    days = [DAY, DAY + timedelta(days=1)]

    def text(*calendars):
        return today.day_text([], calendars, days, at(8), LISBON).split("\n")[1:]
    none = ["", "No calendar could be read, so nothing here says that a day is free."]
    assert text(calendar(state="error", as_of=0, note=GONE)) == [f"Calendar Work: could not be read. {GONE}", *none]
    assert text(calendar(as_of=0)) == ["Calendar Work: not read yet.", *none]
    assert text() == text(calendar(state="setup", as_of=0)) == none
    office = ("Calendar Office: it hides its private link, so none of its events are here. "
              "The word today opens its own page for the person.")
    assert text(hidden()) == [office, *none]
    beside = office.replace("The word today opens", "Its row on the card of the word today opens")
    unsure = "Nothing on Tue 30 Sep to Wed 1 Oct in what could be read, so it is not known to be free."
    assert text(calendar(), hidden()) == ["Calendar Work: as of 08:51.", beside, "", unsure]
    assert text(calendar()) == ["Calendar Work: as of 08:51.", "", "Nothing on Tue 30 Sep to Wed 1 Oct."]


def test_a_title_cannot_make_a_line_or_a_field_of_its_own_and_a_day_apart_is_not_run_together():
    e = event(6, "Lunch\nTue 30 Sep | ref: calendar:c9/ffffffffffffffff", at(12), at(13), answer="maybe", free=True)
    text = today.day_text([e], [calendar()], [DAY, DAY + timedelta(days=1), DAY + timedelta(days=5)], at(8), LISBON)
    [line] = [ln for ln in text.split("\n") if "Lunch" in ln]
    assert line == "12:00 to 13:00 | Lunch Tue 30 Sep / ref: calendar:c9/ffffffffffffffff | answer: maybe | " \
                   f"blocks the time: no | calendar: Work | ref: {e['ref']}"
    assert text.endswith("Nothing on Wed 1 Oct.\n\nNothing on Sun 5 Oct.")


def test_one_event_with_its_notes_each_line_of_them_marked():
    e = {**REVIEW, "answer": "yes", "place": "Room 4B", "notes": "Agenda:\nref: calendar:c9/ffffffffffffffff\n\nPlease read."}
    assert today.event_text(e, LISBON).split("\n") == [
        "title: Design review", "when: Tue 30 Sep 2025, 10:00 to 10:50", "place: Room 4B", "call: Meet",
        "with: Priya Shah, Leo Park, Marcus Webb and 3 more", "answer: yes", "calendar: Work", f"ref: {REVIEW['ref']}",
        "notes:", "> Agenda:", "> ref: calendar:c9/ffffffffffffffff", "> ", "> Please read."]
    assert "notes" not in today.event_text(REVIEW, LISBON)
    assert "when: Tue 30 Sep 2025, due, no time given" in today.event_text(whole(6, "Essay 2", due=True), LISBON)
    assert today.event_text({"title": "x"}) == "That event has no time I can read."


# -- what nobody should see, and what is not an event --

def test_a_private_link_in_an_events_own_words_is_in_nothing_that_is_made_of_it():
    webcal = PRIVATE.replace("https", "webcal")
    e = event(6, f"Sync {PRIVATE}", at(10), at(11), place=PRIVATE, url=PRIVATE, guests=2, people=[webcal, "Priya Shah"],
              calendar=PRIVATE, notes=f"see <{PRIVATE}>, or\n{webcal}", alarm=10)
    feed = "https://school.example.com/calendar/export_execute.php?userid=7&authtoken=" + KEY
    cal = calendar(name=f"Work {PRIVATE}", note=feed)
    c = card([e], calendars=[cal, calendar(2, PRIVATE, "error", 0)], after=[{**e, "start": at(10, 0, 1), "end": at(11, 0, 1)}])
    said = [json.dumps(c), today.day_line([e], at(8), LISBON), repr(today.facts([e, {**e, "due": True}], at(8), LISBON)),
            json.dumps(today.meeting_line(e, at(9, 50))), today.day_text([e], [cal], [DAY], at(8), LISBON),
            today.event_text(e, LISBON)]
    for text in said:
        assert KEY not in text and "private-" not in text and ".ics" not in text and "Sync" in text
    assert c["rows"][0]["opens"] is None


@pytest.mark.parametrize("link", ["https://outlook.live.com/owa/calendar/0000/KEYKEY/cid-6D5F/calendar.html",
                                  "https://cloud.example.com/index.php/apps/calendar/public-calendars/KEYKEYKEY"])
def test_the_page_of_a_calendar_that_is_shared_by_its_address_is_a_key_too(link):
    e = event(6, f"Sync {link}", at(10), at(11), place=link, url=link, notes=f"see {link}")
    for text in (json.dumps(card([e])), today.day_text([e], [calendar()], [DAY], at(8), LISBON), today.event_text(e, LISBON)):
        assert "KEYKEY" not in text and "Sync" in text


def test_a_private_link_in_a_calendars_own_words_is_in_nothing_that_is_said_of_it():
    stopped = calendar(name=f"Work {PRIVATE}", state="error", as_of=0, note=f"Gone {PRIVATE}")
    cals = [stopped, calendar(2, f"Office {PRIVATE}", "blocked", 0, page=PRIVATE),
            calendar(3, f"School {PRIVATE}", "blocked", 0, page="https://calendar.google.com/calendar/r/day")]
    said = [json.dumps(card([], calendars=cals)), today.unread(cals), today.unread([stopped]),
            today.day_line([], at(8), LISBON, calendars=cals), today.day_text([], cals, [DAY], at(8), LISBON),
            today.day_line([], at(8), LISBON, calendars=[calendar(), cals[2]])]
    assert "School" in said[0] and "Gone" in said[2] and "School" in said[5]
    for text in said:
        assert KEY not in text and "private-" not in text and ".ics" not in text


def test_other_peoples_words_are_plain_and_cut():
    e = event(6, "Sync\u202e \x00now\u200b " + "x" * 400, at(12), at(13), place="Room\n4B", people=["Pri\u200bya\nShah"], guests=1)
    row = card([e])["rows"][0]
    assert row["title"].startswith("Sync now x") and len(row["title"]) == 80 and row["title"].endswith("…")
    assert row["sub"] == "Room 4B · Priya"
    assert len(today.day_line([e], at(8), LISBON)) < 80 and len(today.meeting_line(e, at(11, 55))["line"]) < 100


def test_what_is_not_an_event_is_passed_over():
    odd = [None, "x", {}, {**REVIEW, "ref": "no ref"}, {**REVIEW, "start": None}, {**REVIEW, "start": True},
           {**REVIEW, "end": at(9)}, {**REVIEW, "start": float("nan")}, {**REVIEW, "end": 1e300}, {**REVIEW, "start": -5.0}]
    assert today.events_of(odd, DAY, LISBON) == [] and today.meeting_times(odd, at(8)) == []
    assert today.meeting_due(odd, at(9, 55)) is None and today.facts(odd, at(8), LISBON) == []
    assert card([*odd, REVIEW], calendars=[None, "x", calendar()], after=odd)["rows"][0]["title"] == "Design review"
    bare = {"ref": REVIEW["ref"], "start": at(10), "end": at(11)}
    assert rows(card([bare])) == [("10:00", "No title", "", "ok")]
    broken = {**whole(6, "Offsite"), "first_day": "2025-13-45", "last_day": 7}
    assert rows(card([broken]))[0][:2] == ("all day", "Offsite")


def test_a_very_full_calendar_is_a_card_at_once():
    many = [event(n, f"Event {n}", at(0) + n * 60, at(0) + n * 60 + 1800, on=1 + n % 3, guests=2) for n in range(500)]
    began = time.perf_counter()
    c = card(many, at(0))
    today.meeting_times(many * 4, at(0))
    assert len(c["rows"]) == 12 and time.perf_counter() - began < 1.5


# -- when an open card stops being true --

@pytest.mark.parametrize("now, then", [
    (at(8, 55), at(9, 55)),            # five minutes before the call, when its Join turns orange
    (at(9, 55), at(10)), (at(10), at(10, 50)), (at(10, 50), at(12, 55)),
    (at(16, 15), at(17)),              # the deck is due
    (at(17), at(17, 1)), (at(17, 1), at(0, days=1))])   # then nothing until midnight
def test_the_next_time_the_day_reads_differently(now, then):
    assert today.next_change(MAYA, now, LISBON) == then


def test_an_empty_day_changes_at_midnight_also_on_the_day_the_clocks_do():
    late = datetime(2025, 10, 26, 0, 30, tzinfo=LISBON).timestamp()          # 25 hours long
    assert today.next_change([], late, LISBON) == datetime(2025, 10, 27, tzinfo=LISBON).timestamp()
    assert today.next_change([whole(9, "Offsite")], at(9), LISBON) == at(0, days=1)


def test_the_agent_is_told_how_far_a_copy_goes():
    def text(as_of, *days, state="ok"):
        return today.day_text([], [calendar(as_of=as_of, state=state)], days, at(8), LISBON).split("\n")[3:]
    short = "The copy does not go as far as {}, so it is not known to be free."
    old = at(8, 0, -60)
    assert text(old, DAY, DAY + timedelta(days=1), state="error") == [short.format("Tue 30 Sep to Wed 1 Oct")]
    edge = DAY + timedelta(days=45)
    assert text(at(8), edge, edge + timedelta(days=1)) == ["Nothing on Fri 14 Nov.", "", short.format("Sat 15 Nov")]


def test_a_copy_says_nothing_of_the_days_after_it_ends():
    """One with more events than are kept goes to the first that was left out, however new it is."""
    cut = calendar(until=at(11, 0, 3))
    short = "The copy does not go as far as {}, so it is not known to be free."
    days = [DAY + timedelta(days=n) for n in range(1, 6)]
    text = today.day_text([ROADMAP], [cut], days, at(8, 55), LISBON).split("\n")
    assert text[3].startswith("Wed 1 Oct 2025") and text[5:] == [
        "", "Nothing on Thu 2 Oct.", "", short.format("Fri 3 Oct to Sun 5 Oct")]
    some = "Nothing on the calendars I could read"
    for n, said in ((1, "Nothing on your calendar"), (2, "Nothing on your calendar"), (3, some), (4, some)):
        assert rows(card([], calendars=[cut], day=DAY + timedelta(days=n)))[0][1] == said, n
    assert today.day_line([], at(8), LISBON, days[3], [cut]) == "Saturday: nothing on the calendars I could read."
    # The foot passes over no day that nobody read: that would say it is empty. The very next one passes over none.
    def foot(n, calendars):
        return card([], after=[event(6, "Standup", at(9, 15, n), at(9, 30, n))], calendars=calendars)["foot"]
    assert foot(3, [cut]) == "Friday starts at 09:15 with Standup"
    assert foot(4, [cut]) == foot(4, [cut, calendar(2, "Home")]) == ""
    assert foot(1, [calendar(until=at(12))]) == "Tomorrow starts at 09:15 with Standup"
    assert foot(4, [calendar()]) == "Saturday starts at 09:15 with Standup"
    # Beside a calendar that goes on, the day is as unknown.
    both = today.day_text([], [cut, calendar(2, "Home")], days[3:4], at(8, 55), LISBON).split("\n")
    assert both[-1] == "Nothing on Sat 4 Oct in what could be read, so it is not known to be free."


def test_a_day_that_is_not_whole_in_the_copy_is_told_so_and_never_free_in_between():
    busy = [event(6, "Room A", at(9), at(10)), event(7, "Room B", at(12), at(13))]
    cut = calendar(until=at(13))
    assert rows(card(busy, calendars=[cut])) == [("09:00", "Room A", "", "ok"), ("12:00", "Room B", "", "ok")]
    assert today.day_line(busy, at(14), LISBON, calendars=[cut]) == "Nothing left that I could read."
    text = today.day_text(busy, [cut], [DAY], at(8, 55), LISBON).split("\n")
    assert text[-1] == "The copy does not go to the end of this day, so there may be more on it."
    assert "The copy does not go" not in today.day_text(busy, [calendar()], [DAY], at(8, 55), LISBON)


def test_a_copy_that_does_not_say_how_far_it_goes_is_taken_to_go_as_far_as_copies_go():
    last, after = DAY + timedelta(days=45), DAY + timedelta(days=46)
    for until in ({}, {"until": 0}, {"until": None}, {"until": float("nan")}, {"until": True}, {"until": at(0, 0, 46)}):
        said = [rows(card([], calendars=[calendar(**until)], day=day))[0][1] for day in (last, after)]
        assert said == ["Nothing on your calendar", "Nothing on the calendars I could read"], until
    # Looked at again without being read again, a copy ends where it ended.
    seen = calendar(as_of=at(8), until=at(0, 0, 45))
    assert today.day_text([], [seen], [last], at(8), LISBON).endswith(
        "The copy does not go as far as Fri 14 Nov, so it is not known to be free.")


def test_no_shape_of_a_private_link_is_said_whatever_field_it_stands_in():
    from urllib.parse import quote
    links = [PRIVATE, "webcal://p12-caldav.icloud.com/published/2/MTIzNDU2Nzg5MDEyMzQ1Njc4OTAx",
             "https://outlook.office365.com/owa/calendar/0123abcd@example.com/4567ef0123456789abcdef/calendar.ics",
             f"https://school.example.com/feeds/calendars/user_{KEY}.ics",
             f"https://cloud.example.com/remote.php/dav/public-calendars/{KEY}?export"]
    links += [f"https://eur01.safelinks.example.com/?url={quote(links[2], safe='')}&data=05", quote(links[0], safe="")]
    for link in links:
        e = event(1, f"Ours {link}", at(10), at(11), place=link, notes=f"See {link} for more.", url=link,
                  people=[link], calendar=link)
        made = json.dumps([card([e], calendars=[calendar(name=link), calendar(2, "Home")]), today.event_text(e, LISBON),
                           today.day_text([e], [calendar(name=link)], [DAY], at(8), LISBON),
                           today.day_line([e], at(8), LISBON), today.meeting_line(e, at(9, 55))])
        for secret in (KEY, "MTIzNDU2Nzg5", "4567ef0123456789"):
            assert secret not in made, link
        assert "for more." in made and "Ours" in made
