"""The calendar reader (docs/CALENDAR.md, "An event"): what calendars write, one rule at a time, and files made to hurt.

The files in fixtures/calendar are modelled on what each service writes and hold nobody's calendar. They are kept
with LF and read here with CRLF, which is how they are served.
"""

import base64
import json
import os
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from bombadil import calls
from bombadil.connect import driver, ics

HERE = Path(__file__).resolve().parent
LA = ZoneInfo("America/Los_Angeles")
BERLIN = ZoneInfo("Europe/Berlin")


def at(*when, tz=LA) -> float:
    return datetime(*when, tzinfo=tz).timestamp()


WINDOW = {"start": at(2026, 12, 24), "end": at(2027, 2, 8)}


def read(data, **more) -> dict:
    if isinstance(data, str):
        data = data.encode()
    return ics.read(data, **{**WINDOW, "tz": LA, "connection": "calendar:c1", **more})


def fixture(name: str, **more) -> dict:
    return read((HERE / "fixtures" / "calendar" / name).read_bytes().replace(b"\n", b"\r\n"), **more)


def event(*lines: str, uid: str = "one", kind: str = "VEVENT") -> str:
    return "\r\n".join([f"BEGIN:{kind}", f"UID:{uid}", *lines, f"END:{kind}"])


def cal(*parts: str, head: str = "") -> str:
    return "\r\n".join(["BEGIN:VCALENDAR", "VERSION:2.0", *([head] if head else []), *parts, "END:VCALENDAR", ""])


def days(result: dict, tz=LA) -> list[str]:
    return [f"{datetime.fromtimestamp(e['start'], tz):%m-%d %H:%M}" for e in result["events"]]


def only(result: dict) -> dict:
    assert len(result["events"]) == 1 and result["dropped"] == 0
    return result["events"][0]


def titled(result: dict, title: str) -> dict:
    return next(e for e in result["events"] if e["title"] == title)


SOON, LATER = "DTSTART:20270104T180000Z", "DTSTART:20270105T180000Z"
ZONED = "TZID=America/Los_Angeles:"


# -- what the services write --

def test_a_google_calendar():
    got = fixture("google.ics", provider="google", calendar_id="alex@acme.example")
    assert got["name"] == "alex@acme.example" and got["dropped"] == 0 and not got["busy_only"]
    assert [e["title"] for e in got["events"]] == ["Standup", "Standup", "Design review", "Planning",
                                                   "Standup (a day late)", "Team offsite 🎉", "Standup"]
    for e in got["events"]:
        assert set(e) == set(driver.EVENT_KEYS)
    review = titled(got, "Design review")
    assert (review["start"], review["end"]) == (at(2027, 1, 4, 10), at(2027, 1, 4, 10, 50))
    assert review["people"] == ["Priya Shah", "Okafor, Sam"] and review["guests"] == 2      # no room, not the person
    assert review["answer"] == "maybe" and review["alarm"] == 30 and review["free"] is False
    assert review["call"] == {"service": "meet", "url": "https://meet.google.com/abc-defg-hij"}
    assert review["place"] == "HQ-4-Birch (8)" and review["calendar"] == "alex@acme.example"
    assert review["notes"] == "Bring the second draft, and the numbers."
    offsite = titled(got, "Team offsite 🎉")
    assert (offsite["all_day"], offsite["first_day"], offsite["last_day"]) == (True, "2027-01-15", "2027-01-17")
    assert offsite["free"] and offsite["place"] == "Cabin, Pine Road 4" and offsite["people"] == []


def test_html_notes_are_words_and_a_call_behind_googles_own_link_is_found():
    planning = titled(fixture("google.ics"), "Planning")
    assert planning["notes"].startswith("Hello team,\n\n- the plan") and "<" not in planning["notes"]
    assert "questions & answers" in planning["notes"]
    assert planning["call"] == {"service": "zoom", "url": "https://acme.zoom.us/j/00000000000?pwd=EXAMPLE"}


def test_an_outlook_calendar_with_windows_zones_and_a_teams_block():
    got = fixture("outlook.ics", provider="outlook")
    plan = titled(got, "Quarterly plan")
    assert plan["start"] == at(2027, 1, 5, 13) and plan["alarm"] == 15
    assert plan["place"] == "Room 12" and plan["notes"] == "Please read the brief first."
    assert plan["call"]["service"] == "teams" and calls.call_of(plan["call"]["url"]) == plan["call"]
    closed = titled(got, "Office closed")          # Exchange wrote the day as two midnights
    assert closed["all_day"] and closed["first_day"] == closed["last_day"] == "2027-01-01" and closed["free"]
    vienna = [e["start"] for e in got["events"] if e["title"] == "Call with Vienna"]
    assert vienna[1] == at(2027, 1, 6, 10, tz=ZoneInfo("Europe/Vienna"))      # a zone only the file spells out


def test_a_zone_the_file_spells_out_changes_its_clocks():
    text = (HERE / "fixtures" / "calendar" / "outlook.ics").read_text()
    got = read(text, start=at(2027, 3, 20), end=at(2027, 4, 5))
    assert [e["start"] for e in got["events"]] == [at(2027, 3, d, 10, tz=BERLIN) for d in (24, 31)]


def test_a_link_that_gives_busy_times_only():
    got = fixture("outlook-busy.ics")
    assert got["busy_only"] and [e["title"] for e in got["events"]] == ["Busy", "Tentative", "Away"]
    assert not fixture("outlook.ics")["busy_only"]
    assert not read(cal())["busy_only"]
    named = cal(event(SOON, "SUMMARY:Busy"), event(SOON, "SUMMARY:Dentist", uid="two"))
    assert not read(named)["busy_only"]


def test_a_calendar_with_names_is_not_called_busy_times_only_for_a_quiet_month():
    away = event("DTSTART;VALUE=DATE:20270104", "SUMMARY:Out of office")
    for line in ("SUMMARY:Dentist", 'SUMMARY;ALTREP="https://example.com/x":Dentist', "SUMMARY:Bu\r\n sy bee"):
        assert not read(cal(event("DTSTART:20190301T180000Z", line, uid="old"), away))["busy_only"], line
    for line in ("SUMMARY;LANGUAGE=en-US:Busy", "SUMMARY:Out of\r\n  office", "SUMMARY:",
                 "DESCRIPTION:one\r\n SUMMARY:x"):
        assert read(cal(event("DTSTART:20190301T180000Z", line, uid="old"), away))["busy_only"], line


def test_a_canvas_feed():
    got = fixture("canvas.ics", provider="canvas")
    essay, hours, problems = got["events"]
    assert essay["due"] and essay["all_day"] and essay["first_day"] == essay["last_day"] == "2027-01-10"
    assert essay["url"].startswith("https://canvas.example.com/calendar?")
    assert essay["notes"] == "Two pages, double spaced."
    assert problems["due"] and not problems["all_day"] and problems["start"] == problems["end"] == at(2027, 1, 12, 15)
    assert not hours["due"]


def test_a_moodle_feed():
    report, seminar = fixture("moodle.ics")["events"]
    assert report["due"] and report["start"] == report["end"] and not seminar["due"]
    assert (report["title"], seminar["title"]) == ("Lab report", "Seminar")


MOODLE = "PRODID:-//Moodle Pty Ltd//NONSGML Moodle Version 2024100700//EN"


@pytest.mark.parametrize("title, due, said", [
    ("Lab report is due", True, "Lab report"), ("Reading 3 should be completed", True, "Reading 3"),
    ("Quiz 1 closes", True, "Quiz 1"), ("Lab report is due to be graded", True, "Lab report to be graded"),
    ("Peer review (submissions deadline)", True, "Peer review (submissions deadline)"), ("is due", True, "is due"),
    ("Quiz 1 opens", False, "Quiz 1 opens"), ("Peer review (opens for submissions)", False, None),
    ("The library opens the archive", True, None), ("What is due when", True, None), ("Reopens", True, None),
    ("x" * 300 + " opens", False, "x" * 200),
], ids=range(12))
def test_what_moodle_writes_behind_the_name_of_what_is_due(title, due, said):
    text = cal(event(SOON, f"SUMMARY:{title}"), head=MOODLE)
    got = only(read(text))
    assert (got["due"], got["title"]) == (due, said or title)
    assert only(read(text.replace("Moodle", "Other")))["title"] == title[:200]                  # its words are its own
    lasting = only(read(text.replace(SOON, SOON + "\r\nDURATION:PT1H")))
    assert not lasting["due"] and lasting["title"] == title[:200]


def test_an_icloud_calendar_with_to_dos():
    got = fixture("icloud.ics", me="alex@example.com")
    rent, form, leo = got["events"]                                    # what is done, or due at no time, is not here
    assert (form["title"], form["due"], form["start"], form["end"]) == (
        "Send the form", True, *[at(2027, 1, 8, 12, tz=ZoneInfo("Europe/Lisbon"))] * 2)
    assert rent["due"] and rent["all_day"] and rent["first_day"] == rent["last_day"] == "2027-01-05"
    assert leo["people"] == ["Leo Example"] and leo["guests"] == 1 and leo["answer"] == "waiting"
    assert leo["call"] == {"service": "jitsi", "url": "https://meet.jit.si/example-room"} and leo["alarm"] == 20


def test_a_zoom_invitation():
    got = only(fixture("zoom.ics"))
    assert got["start"] == at(2027, 1, 8, 8) and got["place"] == ""
    assert got["call"] == {"service": "zoom", "url": "https://acme.zoom.us/j/00000000000?pwd=EXAMPLE.1"}
    assert "Meeting ID: 000 0000 0000" in got["notes"]


# -- lines, bytes and names --

def test_line_ends_folds_and_a_byte_order_mark():
    text = cal(event(SOON, "SUMMARY:A long title that\r\n  is folded", "LOCATION:Caf\r\n é"),
               head="X-WR-CALNAME:Work\\, mostly")
    want = read(text)
    assert only(want)["title"] == "A long title that is folded" and only(want)["place"] == "Café"
    assert want["name"] == "Work, mostly"
    for data in (text.replace("\r\n", "\n").encode(), b"\xef\xbb\xbf" + text.encode(),
                 text.replace("\r\n", "\r").encode(), b"\r\n" + text.encode()):
        assert read(data) == want


def test_a_fold_in_the_middle_of_a_letter():
    data = cal(event(SOON, "SUMMARY:Caf@@")).encode().replace(b"@@", b"\xc3\r\n \xa9")
    assert only(read(data))["title"] == "Café"


def test_a_file_that_is_latin_1():
    assert only(read(cal(event(SOON, "SUMMARY:Café – Zürich")).encode("cp1252")))["title"] == "Café – Zürich"


@pytest.mark.parametrize("data", [b"", b"<html><body>Sign in</body></html>", b"\x00\x01\x02", b"hello BEGIN:VCALENDAR",
                                  b"BEGIN:VCARD\r\nEND:VCARD\r\n"])
def test_what_is_not_a_calendar(data):
    with pytest.raises(ics.NotACalendar) as said:
        read(data)
    assert isinstance(said.value, ValueError) and "Sign in" not in str(said.value)


def test_two_calendars_in_one_file_and_one_with_no_end():
    got = read(cal(event(SOON)) + cal(event(SOON, uid="two")).replace("END:VCALENDAR", ""))
    assert len(got["events"]) == 2


# -- time --

@pytest.mark.parametrize("start, want", [
    ("DTSTART:20270104T180000Z", at(2027, 1, 4, 10)),
    ("DTSTART;TZID=Europe/Berlin:20270104T190000", at(2027, 1, 4, 10)),
    ("DTSTART:20270104T100000", at(2027, 1, 4, 10)),                                  # floating: the machine's zone
    ("DTSTART;TZID=Nowhere/Known:20270104T100000", at(2027, 1, 4, 10)),
    ("DTSTART;TZID=A name nobody knows:20270104T100000", at(2027, 1, 4, 10)),
    ("DTSTART;TZID=America:20270104T100000", at(2027, 1, 4, 10)),                     # a folder of zones, not one
    ("DTSTART;TZID=../../../etc/passwd:20270104T100000", at(2027, 1, 4, 10)),
    ("DTSTART;TZID=Pacific Standard Time:20270104T100000", at(2027, 1, 4, 10)),
    ("DTSTART;TZID=W. Europe Standard Time:20270104T190000", at(2027, 1, 4, 10)),
    ('DTSTART;TZID="(UTC-08:00) Pacific Time (US & Canada)":20270104T100000', at(2027, 1, 4, 10)),
    ("DTSTART;TZID=(UTC-08:00) Pacific Time (US & Canada):20270104T100000", at(2027, 1, 4, 10)),
    ('DTSTART;TZID="(UTC+01:00) Amsterdam, Berlin, Bern, Rome, Stockholm, Vienna":20270104T190000', at(2027, 1, 4, 10)),
    ('DTSTART;TZID="(UTC-07:00) Chihuahua, La Paz, Mazatlan":20270104T110000', at(2027, 1, 4, 10)),
    ('DTSTART;TZID="(UTC+05:30) Somewhere new":20270104T233000', at(2027, 1, 4, 10)),
    ("DTSTART;TZID=/example.org/Tzfile/Europe/Berlin:20270104T190000", at(2027, 1, 4, 10)),
    ("DTSTART;TZID=tzone://Microsoft/Utc:20270104T180000", at(2027, 1, 4, 10)),
])
def test_which_zone_a_time_is_in(start, want):
    assert only(read(cal(event(start))))["start"] == want


def test_every_name_windows_has_for_a_zone_leads_to_one():
    assert len(ics._windows()) > 135
    for name, key in {**ics._windows(), **ics._shown()}.items():
        assert ics._iana(key), name
    summer = datetime(2027, 7, 1, tzinfo=ics._named("Eastern Standard Time"))
    assert summer.utcoffset() == timedelta(hours=-4)


def test_a_floating_time_is_in_the_zone_the_calendar_names_and_a_utc_time_stays_where_it_is():
    head = "X-WR-TIMEZONE:Europe/Berlin"
    assert only(read(cal(event("DTSTART:20270104T190000"), head=head)))["start"] == at(2027, 1, 4, 10)
    assert only(read(cal(event("DTSTART:20270104T180000Z"), head=head)))["start"] == at(2027, 1, 4, 10)
    # A Friday in UTC that is a Thursday evening where the calendar is shown stays a Friday in UTC.
    got = read(cal(event("DTSTART:20270108T020000Z", "RRULE:FREQ=WEEKLY;COUNT=2;BYDAY=FR"),
                   head="X-WR-TIMEZONE:America/Los_Angeles"))
    assert days(got) == ["01-07 18:00", "01-14 18:00"]


@pytest.mark.parametrize("lines, hours, all_day", [
    (["DTSTART:20270104T180000Z"], 0, False),
    (["DTSTART:20270104T180000Z", "DURATION:PT1H30M"], 1.5, False),
    (["DTSTART:20270104T180000Z", "DURATION:P1D"], 24, False),
    (["DTSTART:20270104T180000Z", "DTEND:20270104T170000Z"], 0, False),               # an end before the start
    (["DTSTART;TZID=America/Los_Angeles:20270104T100000", "DTEND;TZID=America/New_York:20270104T180000"], 5, False),
    (["DTSTART;VALUE=DATE:20270104"], 24, True),
    (["DTSTART;VALUE=DATE:20270104", "DTEND;VALUE=DATE:20270104"], 24, True),
    (["DTSTART:20270104", "DTEND:20270106"], 48, True),
    (["DTSTART;VALUE=DATE:20270104", "DURATION:P2D"], 48, True),
])
def test_how_long_an_event_is(lines, hours, all_day):
    got = only(read(cal(event(*lines))))
    assert got["end"] - got["start"] == hours * 3600 and got["all_day"] is all_day


def test_an_all_day_event_is_the_same_days_wherever_the_machine_is():
    text = cal(event("DTSTART;VALUE=DATE:20270104", "DTEND;VALUE=DATE:20270106"))
    for zone in (LA, BERLIN, ZoneInfo("Pacific/Kiritimati")):
        got = only(read(text, tz=zone))
        assert (got["first_day"], got["last_day"]) == ("2027-01-04", "2027-01-05")
        assert got["start"] == at(2027, 1, 4, tz=zone) and got["end"] == at(2027, 1, 6, tz=zone)


def test_the_window_takes_what_overlaps_it():
    window = {"start": at(2027, 1, 4, 10), "end": at(2027, 1, 4, 12)}

    def found(begins, ends):
        lines = [f"DTSTART:20270104T{begins}00", f"DTEND:20270104T{ends}00"]
        return len(read(cal(event(*lines)), **window)["events"])
    assert [found(*times.split()) for times in ("0900 1000", "0900 1001", "1000 1000", "1159 1300", "1200 1300",
                                                "0800 2000")] == [0, 1, 1, 1, 0, 1]
    long = cal(event("DTSTART:20200101T000000Z", "DTEND:20300101T000000Z"))
    assert len(read(long, **window)["events"]) == 1


# -- series --

def test_a_weekly_meeting_stays_at_ten_when_the_clocks_change():
    text = cal(event(f"DTSTART;{ZONED}20250106T100000", f"DTEND;{ZONED}20250106T110000", "RRULE:FREQ=WEEKLY"))
    got = read(text, start=at(2027, 3, 7), end=at(2027, 3, 23))
    assert days(got) == ["03-08 10:00", "03-15 10:00", "03-22 10:00"]
    assert got["events"][1]["start"] - got["events"][0]["start"] == 7 * 86400 - 3600


def test_a_night_shift_ends_at_six_on_the_night_the_clocks_change():
    text = cal(event(f"DTSTART;{ZONED}20270101T220000", f"DTEND;{ZONED}20270102T060000", "RRULE:FREQ=DAILY"))
    got = read(text, start=at(2027, 3, 13, 12), end=at(2027, 3, 14, 12))
    assert only(got)["end"] == at(2027, 3, 14, 6)


@pytest.mark.parametrize("rule, want", [
    ("FREQ=DAILY;COUNT=3", ["01-04", "01-05", "01-06"]),
    ("FREQ=DAILY;INTERVAL=10", ["01-04", "01-14", "01-24", "02-03"]),
    ("FREQ=WEEKLY;INTERVAL=2;BYDAY=MO,WE", ["01-04", "01-06", "01-18", "01-20", "02-01", "02-03"]),
    ("FREQ=WEEKLY;UNTIL=20270111T180000Z", ["01-04", "01-11"]),
    ("FREQ=WEEKLY;UNTIL=20270111T175959Z", ["01-04"]),
    ("FREQ=WEEKLY;UNTIL=20270118", ["01-04", "01-11", "01-18"]),
    ("FREQ=MONTHLY;BYDAY=-1MO", ["01-04", "01-25"]),                      # the start is one, even skipped
    ("FREQ=MONTHLY;BYMONTHDAY=-1", ["01-04", "01-31"]),
    ("FREQ=MONTHLY;BYDAY=MO,TU,WE,TH,FR;BYSETPOS=-1", ["01-04", "01-29"]),
    ("FREQ=YEARLY;BYMONTH=1;BYDAY=3MO", ["01-04", "01-18"]),
    ("FREQ=YEARLY;BYWEEKNO=2;BYDAY=TU", ["01-04", "01-12"]),
    ("FREQ=YEARLY;BYYEARDAY=20", ["01-04", "01-20"]),
    ("FREQ=WEEKLY;BYDAY= MO, TU;COUNT=3;", ["01-04", "01-05", "01-11"]),
])
def test_rules(rule, want):
    got = read(cal(event("DTSTART:20270104T180000Z", f"RRULE:{rule}")))
    assert [d[:5] for d in days(got)] == want and got["dropped"] == 0


def test_a_month_without_a_31st_is_skipped_and_a_birthday_comes_every_year():
    text = cal(event("DTSTART;VALUE=DATE:20261031", "RRULE:FREQ=MONTHLY"),
               event("DTSTART;VALUE=DATE:19800229", "RRULE:FREQ=YEARLY", uid="two"))
    assert [e["first_day"] for e in read(text, start=at(2026, 10, 1), end=at(2027, 4, 1))["events"]] == [
        "2026-10-31", "2026-12-31", "2027-01-31", "2027-03-31"]
    assert [e["first_day"] for e in read(text, start=at(2028, 2, 1), end=at(2028, 3, 1))["events"]] == ["2028-02-29"]


def test_the_rules_agree_with_dateutil():
    """dateutil walks every rule from its first day; the reader looks at the days of the window only."""
    rrule = pytest.importorskip("dateutil.rrule")
    first, *lows = (datetime(*day, tzinfo=UTC).replace(tzinfo=None)
                    for day in ((2019, 3, 13, 9, 30), (2019, 1, 1), (2026, 12, 20)))
    rules = [f"FREQ={freq};INTERVAL={n}{by}{end}"
             for freq, bys in {
                 "DAILY": ["", ";BYDAY=MO,FR", ";BYMONTH=1,7", ";BYMONTHDAY=1,-1"],
                 "WEEKLY": ["", ";BYDAY=SU,WE", ";BYDAY=SU,WE;WKST=SU"],
                 "MONTHLY": ["", ";BYDAY=2TU,-1FR", ";BYMONTHDAY=13;BYDAY=FR", ";BYDAY=MO,TU,WE,TH,FR;BYSETPOS=1,-2"],
                 "YEARLY": ["", ";BYDAY=20MO", ";BYMONTH=1;BYDAY=1SU", ";BYWEEKNO=1,52,53", ";BYYEARDAY=1,-1"]}.items()
             for by in bys for n in (1, 3) for end in ("", ";COUNT=70")]
    for text in rules:
        want = list(rrule.rrulestr(text, dtstart=first))[:70] if "COUNT" in text else None
        for low in lows:
            high = low + timedelta(days=60)
            told = ([w for w in want if low <= w <= high] if want is not None else
                    rrule.rrulestr(text, dtstart=first).between(low, high, inc=True))
            assert list(ics._Rule(text, first).between(low.toordinal(), high.toordinal() - 1, [10**7])) == told, text


SERIES = [f"DTSTART;{ZONED}20270104T093000", f"DTEND;{ZONED}20270104T100000", "RRULE:FREQ=WEEKLY", "SUMMARY:Standup"]
MOVED = f"RECURRENCE-ID;{ZONED}"


def test_dates_added_and_taken_out():
    got = read(cal(event(*SERIES, f"EXDATE;{ZONED}20270111T093000,20270118T093000", "EXDATE:20270125T173000Z",
                         f"RDATE;{ZONED}20270106T120000", "RDATE;VALUE=PERIOD:20270107T200000Z/PT2H",
                         "RDATE:", "EXDATE:broken")))
    assert days(got) == ["01-04 09:30", "01-06 12:00", "01-07 12:00", "02-01 09:30"] and got["dropped"] == 0
    assert got["events"][2]["end"] - got["events"][2]["start"] == 7200
    whole_day = read(cal(event(*SERIES, "EXDATE;VALUE=DATE:20270111")))
    assert days(whole_day) == ["01-04 09:30", "01-18 09:30", "01-25 09:30", "02-01 09:30"]


def test_one_occurrence_moved_is_there_once_and_keeps_its_name():
    before = read(cal(event(*SERIES)))
    after = read(cal(event(*SERIES), event(f"{MOVED}20270111T093000", f"DTSTART;{ZONED}20270113T150000")))
    assert days(after) == ["01-04 09:30", "01-13 15:00", "01-18 09:30", "01-25 09:30", "02-01 09:30"]
    assert [e["ref"] for e in after["events"]] == [e["ref"] for e in before["events"]]


def test_an_occurrence_moved_out_of_the_window_and_one_moved_into_it():
    text = cal(event(*SERIES), event(f"{MOVED}20270111T093000", f"DTSTART;{ZONED}20270401T093000"),
               event(f"{MOVED}20270405T093000", f"DTSTART;{ZONED}20270105T093000"))
    assert days(read(text)) == ["01-04 09:30", "01-05 09:30", "01-18 09:30", "01-25 09:30", "02-01 09:30"]


def test_an_occurrence_that_was_cancelled_or_declined():
    text = cal(event(*SERIES), event(f"{MOVED}20270111T093000", "STATUS:CANCELLED"),
               event(f"{MOVED}20270118T093000", f"DTSTART;{ZONED}20270118T093000",
                     "ATTENDEE;PARTSTAT=DECLINED:MAILTO:Alex@acme.example"))
    assert days(read(text, me="alex@acme.example")) == ["01-04 09:30", "01-25 09:30", "02-01 09:30"]


def test_an_occurrence_whose_series_is_not_in_the_file():
    text = cal(event(f"{MOVED}20270111T093000", f"DTSTART;{ZONED}20270111T100000", "SUMMARY:Guest spot"))
    assert only(read(text))["title"] == "Guest spot"


def test_this_and_all_that_follow_were_moved():
    text = cal(event(*SERIES), event(f"RECURRENCE-ID;RANGE=THISANDFUTURE;{ZONED}20270118T093000",
                                     f"DTSTART;{ZONED}20270119T110000", f"DTEND;{ZONED}20270119T120000",
                                     "SUMMARY:New time"))
    got = read(text)
    assert days(got) == ["01-04 09:30", "01-11 09:30", "01-19 11:00", "01-26 11:00", "02-02 11:00"]
    assert [e["title"] for e in got["events"]] == ["Standup"] * 2 + ["New time"] * 3
    assert got["events"][4]["end"] - got["events"][4]["start"] == 3600


def test_an_all_day_series():
    got = read(cal(event("DTSTART;VALUE=DATE:20270101", "RRULE:FREQ=WEEKLY;UNTIL=20270115",
                         "EXDATE;VALUE=DATE:20270108")))
    assert [e["first_day"] for e in got["events"]] == ["2027-01-01", "2027-01-15"]


MIDNIGHTS = ["RRULE:FREQ=DAILY;COUNT=4", "X-MICROSOFT-CDO-ALLDAYEVENT:TRUE"]


def exchange(zone: str, *more: str) -> list[str]:
    """An all-day series from 4 January as Exchange writes some: each day from one midnight to the next."""
    return [f"DTSTART;TZID={zone}:20270104T000000", f"DTEND;TZID={zone}:20270105T000000", *more]


@pytest.mark.parametrize("zone, midnight, before", [
    ("W. Europe Standard Time", "20270107T230000Z", "20270107T225959Z"),
    ("AUS Eastern Standard Time", "20270107T130000Z", "20270107T125959Z"),
    ("Pacific Standard Time", "20270108T080000Z", "20270108T075959Z"),
])
@pytest.mark.parametrize("machine", [LA, BERLIN, ZoneInfo("Australia/Sydney")])
def test_days_written_as_midnights_end_and_are_taken_out_in_their_own_zone(zone, midnight, before, machine):
    def first_days(until, *more):
        text = cal(event(*exchange(zone, f"RRULE:FREQ=DAILY;UNTIL={until}", MIDNIGHTS[1], *more)))
        return [int(e["first_day"][-2:]) for e in read(text, tz=machine)["events"]]
    assert first_days(midnight) == [4, 5, 6, 7, 8] and first_days(before) == [4, 5, 6, 7]     # 8 January began there
    assert first_days("20270108T000000") == [4, 5, 6, 7, 8] and first_days("20270107") == [4, 5, 6, 7]
    assert first_days("20270110T230000Z", f"EXDATE:{midnight}")[:5] == [4, 5, 6, 7, 9]
    assert first_days("20270107", f"EXDATE;TZID={zone}:20270105T000000", "EXDATE;VALUE=DATE:20270106") == [4, 7]


def test_a_day_given_as_a_date_is_not_moved_by_a_time_in_utc():
    text = cal(event("DTSTART;VALUE=DATE:20270104", "RRULE:FREQ=DAILY;UNTIL=20270106T000000Z",
                     "EXDATE:20270105T000000Z"))
    for zone in (LA, BERLIN):
        assert [e["first_day"] for e in read(text, tz=zone)["events"]] == ["2027-01-04", "2027-01-06"]


@pytest.mark.parametrize("series, days_", [
    (exchange("W. Europe Standard Time", *MIDNIGHTS),
     ["TZID=W. Europe Standard Time:20270105T000000", "20270104T230000Z", "VALUE=DATE:20270105"]),
    (["DTSTART;VALUE=DATE:20270104", MIDNIGHTS[0]],
     ["VALUE=DATE:20270105", "20270105T000000Z", "20270105T000000", "TZID=Europe/Berlin:20270105T000000"]),
])
def test_one_day_of_an_all_day_series_keeps_its_ref_when_it_is_changed(series, days_):
    before = [e["ref"] for e in read(cal(event(*series)))["events"]]
    for day in days_:
        which = f"RECURRENCE-ID{':' if day[0] == '2' else ';'}{day}"
        one = event(which, "DTSTART;VALUE=DATE:20270105", "SUMMARY:Renamed")
        after = read(cal(event(*series), one))
        assert [e["ref"] for e in after["events"]] == before, day
        assert [e["title"] for e in after["events"]] == ["Busy", "Renamed", "Busy", "Busy"]
        if "20270104T23" not in day:                      # with no series beside it, nobody says in which zone
            assert only(read(cal(one)))["ref"] == before[1]
        following = which.replace("RECURRENCE-ID", "RECURRENCE-ID;RANGE=THISANDFUTURE")
        moved = read(cal(event(*series), event(following, "DTSTART;VALUE=DATE:20270106", "SUMMARY:Renamed")))
        assert [e["first_day"][-2:] for e in moved["events"]] == ["04", "06", "07", "08"], day


def test_the_newest_version_of_an_entry_is_the_one_that_counts():
    text = cal(event(SOON, "SEQUENCE:2", "SUMMARY:New"), event("DTSTART:20270105T180000Z", "SEQUENCE:1", "SUMMARY:Old"))
    assert only(read(text))["title"] == "New"


# -- what is left out --

@pytest.mark.parametrize("line", ["STATUS:CANCELLED", "SUMMARY:Free", "SUMMARY: free ",
                                  "ATTENDEE;CN=alex;PARTSTAT=DECLINED:mailto:ALEX@acme.example"])
def test_what_does_not_take_the_persons_time_is_not_there(line):
    got = read(cal(event(SOON, line)), me="alex@Acme.example")
    assert got["events"] == [] and got["dropped"] == 0


def test_somebody_elses_no_is_not_the_persons():
    text = cal(event(SOON, "SUMMARY:Free lunch", "ATTENDEE;PARTSTAT=DECLINED:mailto:sam@acme.example"))
    assert only(read(text, me="alex@acme.example"))["title"] == "Free lunch"


# -- what an event says --

@pytest.mark.parametrize("status, answer", [("ACCEPTED", "yes"), ("TENTATIVE", "maybe"), ("NEEDS-ACTION", "waiting"),
                                            ("DELEGATED", "")])
def test_what_the_person_answered(status, answer):
    text = cal(event(SOON, f"ATTENDEE;PARTSTAT={status}:mailto:alex@acme.example"))
    assert only(read(text, me="mailto:Alex@acme.example"))["answer"] == answer
    assert only(read(text))["answer"] == ""                                            # nobody said who the person is
    assert only(read(text.replace("VERSION:2.0", "X-WR-CALNAME:alex@acme.example")))["answer"] == answer


def test_who_is_coming():
    text = cal(event(SOON, "ORGANIZER;CN=Priya Shah:mailto:priya@acme.example", "ATTENDEE:mailto:sam@acme.example",
                     "ATTENDEE;CN=Priya Shah:mailto:priya@acme.example", "ATTENDEE;CN=alex:mailto:alex@acme.example",
                     "ATTENDEE;CN=^'Kim^' Vale:mailto:kim@acme.example",
                     *[f"ATTENDEE;CN=Guest {i}:mailto:g{i}@example.com" for i in range(20)]))
    got = only(read(text, me="alex@acme.example"))
    assert got["people"][:3] == ["Priya Shah", "sam@acme.example", '"Kim" Vale'] and len(got["people"]) == 10
    assert got["guests"] == 23


def test_guests_whose_address_nobody_knows_are_told_apart_by_their_names():
    guests = ['ATTENDEE;CN="Leo Example":invalid:nomail', 'ATTENDEE;CN="Kim Vale":invalid:nomail',
              "ATTENDEE;CN=kim vale:mailto:invalid:nomail", "ATTENDEE;CN=Sam Okafor:mailto:", "ATTENDEE:invalid:nomail"]
    got = only(read(cal(event(SOON, "ORGANIZER;CN=Priya Shah:invalid:nomail", *guests))))
    assert got["people"] == ["Priya Shah", "Leo Example", "Kim Vale", "Sam Okafor"] and got["guests"] == 4
    got = only(read(cal(event(SOON, "ORGANIZER;CN=Priya Shah:mailto:priya@acme.example", *guests[:2]))))
    assert got["people"] == ["Priya Shah", "Leo Example", "Kim Vale"]


SAFELINK = "https://nam02.safelinks.protection.outlook.com/"
TEAMS = "https://teams.microsoft.com/l/meetup-join/19%3ameeting_EXAMPLE%40thread.v2/0?context=%7b%7d"


@pytest.mark.parametrize("lines, service, place", [
    (["LOCATION:https://meet.google.com/abc-defg-hij"], "meet", ""),
    (["LOCATION:Room 4\\; https://acme.zoom.us/j/000?pwd=EXAMPLE"], "zoom", "Room 4"),
    (["LOCATION:Room 4\\, https://acme.zoom.us/j/000"], "zoom", "Room 4"),
    (["LOCATION:Microsoft Teams Meeting", f"DESCRIPTION:Join <{TEAMS}>"], "teams", ""),
    (["LOCATION:Réunion Microsoft Teams", f"X-MICROSOFT-SKYPETEAMSMEETINGURL:{TEAMS}"], "teams", ""),
    ([f"X-MICROSOFT-ONLINEMEETINGEXTERNALLINK:{TEAMS}", "LOCATION:Zoom room"], "teams", "Zoom room"),
    (["URL:https://acme.webex.com/meet/alex"], "webex", ""),
    (["LOCATION:Studio", f"DESCRIPTION:{SAFELINK}?url=https%3A%2F%2Facme.zoom.us%2Fj%2F0&data=x"], "zoom", "Studio"),
    (['X-ALT-DESC;FMTTYPE=text/html:<a href="https://acme.zoom.us/j/000?a=1&amp\\;b=2">Join</a>'], "zoom", ""),
    (["CONFERENCE:https://meet.jit.si/one", "X-GOOGLE-CONFERENCE:https://meet.google.com/abc-defg-hij"], "meet", ""),
    (["LOCATION:https://zoom.us.example.com/j/000"], None, "https://zoom.us.example.com/j/000"),
    (["LOCATION:Zoom Meeting"], None, "Zoom Meeting"),
])
def test_the_call_and_the_place(lines, service, place):
    got = only(read(cal(event(SOON, *lines))))
    assert (got["call"] or {}).get("service") == service and got["place"] == place and got["url"] is None
    assert service is None or calls.call_of(got["call"]["url"]) == got["call"]


BLOCK = "Microsoft Teams meeting\\nJoin on your computer\\, mobile app or room device\\nLearn More | Meeting options"


JOIN = "Join: https://teams.microsoft.com/meet/123?p=x\\nMeeting ID: 123\\nPasscode: x"
AGENDA = "Agenda\\n1. Budget\\n2. Hiring\\, Leo will join for this\\nSlides: https://example.com/slides"
SAID = "Agenda\n1. Budget\n2. Hiring, Leo will join for this\nSlides: https://example.com/slides"
LONG, SHORT = "_" * 80, "_" * 32
OLD = """Microsoft Teams meeting

Join on your computer or mobile app
Click here to join the meeting<https://example.com/x>

Meeting ID: 000 000
Passcode: x
Download Teams<https://example.com/x> | Join on the web<https://example.com/x>

Join with a video conferencing device
acme@m.webex.com
Video Conference ID: 000 000

Or call in (audio only)
+1 555-555-0100\\,\\,000#   United States
(833) 555-0100\\,\\,000#   (Toll-free)
Phone Conference ID: 000#
Find a local number | Reset PIN

Learn More<https://example.com/x> | Meeting options""".replace("\n", "\\n")
NEW = (f"{LONG}\\nMicrosoft Teams Need help?\\n{JOIN}\\n{SHORT}\\nDial in by phone\\n+1 555-555-0100\\,\\,000#\\n"
       f"For organizers: Meeting options\\n{LONG}")


@pytest.mark.parametrize("notes, left", [
    (f"Microsoft Teams meeting\\n{JOIN}\\n\\n{AGENDA}", SAID),
    (f"Microsoft Teams meeting\\n{JOIN}\\n{AGENDA}", SAID),
    (f"{OLD}\\n\\n{AGENDA}", SAID),
    (f"Hello\\n{OLD}\\n{SHORT}\\nPriya Shah\\, Acme", "Hello\nPriya Shah, Acme"),
    (f"{NEW}\\n{AGENDA}", SAID),
    (f"{LONG}\\n{BLOCK}\\n{LONG}\\nSlides: https://example.com/s\\n1. Budget\\n{SHORT}\\nPriya Shah\\, Acme",
     f"Slides: https://example.com/s\n1. Budget\n{SHORT}\nPriya Shah, Acme"),
    (f"Microsoft Teams meeting to plan the move.\\n{AGENDA}", f"Microsoft Teams meeting to plan the move.\n{SAID}"),
])
def test_what_the_organizer_wrote_around_the_block_about_joining_stays(notes, left):
    assert only(read(cal(event(SOON, f"DESCRIPTION:{notes}"))))["notes"] == left


@pytest.mark.parametrize("address", ["p.shah", "a.vale", "i.kim", "b-team", "table.booking", "sam"])
def test_an_address_in_plain_notes_is_not_a_tag(address):
    notes = f"From: Priya Shah <{address}@acme.example>\nTo: alex\n\n1. Numbers\n2. Plan"
    assert only(read(cal(event(SOON, "DESCRIPTION:" + notes.replace("\n", "\\n")))))["notes"] == notes


def test_the_tag_google_puts_around_notes_is_still_one():
    blob = cal(event(SOON, "DESCRIPTION:<html-blob>Hello<BR/>there <b >you</b></html-blob>"))
    assert only(read(blob))["notes"] == "Hello\nthere you"


@pytest.mark.parametrize("notes, left", [
    (f"Agenda\\n\\n{'_' * 80}\\n{BLOCK}\\n{'_' * 80}\\nSee you there", "Agenda\n\nSee you there"),
    (f"Agenda\\n\\n{BLOCK}\\n\\nBring a pen", "Agenda\n\nBring a pen"),
    ("First\\n" + "_" * 40 + "\\nSecond", "First\n" + "_" * 40 + "\nSecond"),                    # a line of their own
    ("<p>Agenda</p><br>-::~:~::~:~:~::~:~::-<br>Join with Google Meet: x<br>-::~:~::~:~:~::~:~::-", "Agenda"),
    ("Agenda\\n-::~:~::~:~:~::~:~::-\\nJoin with Google Meet: cut off he", "Agenda"),
])
def test_what_a_service_wrote_about_joining_is_not_in_the_notes(notes, left):
    assert only(read(cal(event(SOON, f"DESCRIPTION:{notes}"))))["notes"] == left


def test_notes_with_a_link_in_them_keep_their_lines_and_long_ones_are_cut():
    text = cal(event(SOON, 'DESCRIPTION:one\\ntwo <a href="https://example.com/x">here</a>\\nthree'))
    assert only(read(text))["notes"] == "one\ntwo here (https://example.com/x)\nthree"
    long = only(read(cal(event(SOON, "DESCRIPTION:" + "é" * 200_000))))["notes"]
    assert len(long) == 4000 and set(long) == {"é", "…"}


@pytest.mark.parametrize("line, url", [
    ("URL:https://example.com/event/7", "https://example.com/event/7"),
    ("URL;VALUE=URI:https://example.com/event/7", "https://example.com/event/7"),
    ("URL:https://meet.google.com/abc-defg-hij", None), ("URL:javascript:alert(1)", None), ("URL:message:%3Cx", None),
])
def test_the_events_own_page(line, url):
    assert only(read(cal(event(SOON, line))))["url"] == url


def test_an_event_of_google_has_its_page_there():
    def eid(event_):
        code = event_["url"].partition("https://www.google.com/calendar/event?eid=")[2]
        assert "=" not in code
        return base64.urlsafe_b64decode(code + "=" * (-len(code) % 4)).decode()
    got = fixture("google.ics", provider="google", calendar_id="team-example@group.calendar.google.com")
    assert eid(titled(got, "Design review")) == "designreview0001 team-example@group.calendar.google.com"
    assert eid(got["events"][0]) == "standup0001_20261228T173000Z team-example@group.calendar.google.com"
    assert eid(titled(got, "Standup (a day late)")).startswith("standup0001_20270111T173000Z ")     # where it was
    text = cal(event(SOON, uid="abcde1@google.com"))
    elsewhere = text.replace("abcde1@google.com", "abcde1@example.com")
    assert only(read(text, me="alex@acme.example"))["url"] is None                     # an invitation, elsewhere
    assert only(read(text, provider="google"))["url"] is None                          # nobody said whose
    assert only(read(elsewhere, provider="google", me="alex@acme.example"))["url"] is None


@pytest.mark.parametrize("split, start, repeats, name", [
    ("_R20270104T173000", "DTSTART:20270104T180000Z", True, "abcdef123_20270104T180000Z"),
    ("_R20270104", "DTSTART;VALUE=DATE:20270104", True, "abcdef123_20270104"),
    ("_R20270104T173000", "DTSTART:20270104T180000Z", False, "abcdef123_R20270104T173000"),
    ("_Rest", "DTSTART:20270104T180000Z", True, "abcdef123_Rest_20270104T180000Z"),
])
def test_the_page_of_an_occurrence_of_a_series_that_was_split(split, start, repeats, name):
    """Google names the series after the split by the day of it, and its occurrences by the series before."""
    text = cal(event(start, *["RRULE:FREQ=DAILY;COUNT=1"] * repeats, uid=f"abcdef123{split}@google.com"))
    code = only(read(text, provider="google", me="alex@acme.example"))["url"].partition("eid=")[2]
    assert base64.urlsafe_b64decode(code + "=" * (-len(code) % 4)).decode() == f"{name} alex@acme.example"


@pytest.mark.parametrize("alarms, minutes", [
    ([("DISPLAY", "TRIGGER:-PT10M"), ("DISPLAY", "TRIGGER:-PT1H")], 60),
    ([("DISPLAY", "TRIGGER:-PT10M"), ("DISPLAY", "TRIGGER:-P2D")], 10),
    ([("EMAIL", "TRIGGER:-PT30M")], None), ([("NONE", "TRIGGER;VALUE=DATE-TIME:19760401T005545Z")], None),
    ([("DISPLAY", "TRIGGER:PT5M")], None), ([("DISPLAY", "TRIGGER:PT0S")], 0), ([("DISPLAY", "TRIGGER:soon")], None),
    ([("DISPLAY", "TRIGGER;RELATED=END:-PT90M")], 30),
    ([("DISPLAY", "TRIGGER;VALUE=DATE-TIME:20270104T174500Z")], 15), ([], None),
])
def test_when_the_calendar_itself_reminds(alarms, minutes):
    inside = [f"BEGIN:VALARM\r\nACTION:{action}\r\n{trigger}\r\nEND:VALARM" for action, trigger in alarms]
    assert only(read(cal(event(SOON, "DTEND:20270104T190000Z", *inside))))["alarm"] == minutes


def test_a_ref_is_the_same_in_every_look_and_belongs_to_one_occurrence():
    text = cal(event(*SERIES), event(SOON, uid="two"))
    first, again = read(text), read(text, start=WINDOW["start"] + 86400, tz=BERLIN)
    refs = [e["ref"] for e in first["events"]]
    assert refs == [e["ref"] for e in again["events"]] and len(set(refs)) == len(refs)
    assert all(ref.startswith("calendar:c1/") and len(ref) == len("calendar:c1/") + 16 for ref in refs)


def test_other_peoples_words_hold_nothing_that_cannot_be_seen():
    rtl, tag = chr(0x202E), chr(0xE0041)
    got = only(read(cal(event(SOON, f"SUMMARY:Pay{rtl} me{tag}\\nnow", f"LOCATION:Room{rtl}",
                              f"DESCRIPTION:a\u0007b{rtl}", f"ORGANIZER;CN=Pri{rtl}ya:mailto:priya@acme.example"))))
    assert (got["title"], got["place"], got["notes"], got["people"]) == ("Pay me now", "Room", "a b", ["Priya"])


# -- files made to hurt --

def test_a_rule_that_repeats_all_day_long_is_dropped_and_the_event_is_there_once():
    for rule in ("FREQ=SECONDLY", "FREQ=MINUTELY;INTERVAL=5", "FREQ=HOURLY", "FREQ=DAILY;BYHOUR=8,9,10,11,12",
                 "FREQ=DAILY;BYHOUR=8,9;BYMINUTE=0,15,30"):
        got = read(cal(event(SOON, f"RRULE:{rule}"), event(LATER, uid="two")))
        assert days(got) == ["01-04 10:00", "01-05 10:00"] and got["dropped"] == 1
    twice = read(cal(event(SOON, "RRULE:FREQ=DAILY;COUNT=4;BYHOUR=9,18;BYMINUTE=0")))
    assert days(twice) == ["01-04 10:00", "01-05 01:00", "01-05 10:00", "01-06 01:00"]


@pytest.mark.parametrize("rule", ["FREQ=DAILY", "FREQ=WEEKLY;WKST=SU", "FREQ=MONTHLY", "FREQ=YEARLY;BYWEEKNO=1",
                                  "FREQ=DAILY;BYMONTH=2;BYMONTHDAY=30", "FREQ=DAILY;INTERVAL=" + "9" * 300])
def test_a_rule_from_the_year_one_costs_no_more_than_any_other(rule, monkeypatch):
    # The periods the walk looks at are counted, not timed: a loaded machine can stall for a second.
    looked, bounds = [], ics._Rule._bounds
    monkeypatch.setattr(ics._Rule, "_bounds", lambda self, period: looked.append(period) or bounds(self, period))
    got = read(cal(event("DTSTART:00010101T000000Z", f"RRULE:{rule}"), event(SOON, uid="two")))
    # Walked from the year one it is 2,027 at the least (but for the huge INTERVAL, which steps past the window).
    assert got["dropped"] == 0 and len(looked) < 1000
    assert any(e["start"] == at(2027, 1, 4, 10) for e in got["events"])


def test_the_rules_that_have_to_be_walked_share_a_budget(monkeypatch):
    monkeypatch.setattr(ics, "WALK_DAYS", 20_000)
    old = [event("DTSTART:19000101T180000Z", "RRULE:FREQ=MONTHLY;BYDAY=1MO;COUNT=99999", uid=f"u{i}") for i in range(3)]
    got = read(cal(*old, event(SOON, uid="soon")))
    assert got["dropped"] == 3 and days(got) == ["01-04 10:00"]
    # One that says of itself that it ran out long ago is not walked at all.
    assert read(cal(event("DTSTART:19000101T180000Z", "RRULE:FREQ=DAILY;COUNT=9999")))["dropped"] == 0


@pytest.mark.parametrize("rule", ["FREQ=WEEKLY;BYDAY=" + ",".join(["MO"] * 100_000), "FREQ=FORTNIGHTLY", "nonsense",
                                  "FREQ=WEEKLY;BYDAY=XX", "FREQ=MONTHLY;BYMONTHDAY=99", "FREQ=DAILY;UNTIL=never",
                                  "FREQ=YEARLY;RSCALE=CHINESE", "FREQ=DAILY;INTERVAL=x"])
def test_a_rule_that_makes_no_sense_costs_itself(rule):
    got = read(cal(event(SOON, f"RRULE:{rule}"), event(SOON, uid="two")))
    assert len(got["events"]) == 2 and got["dropped"] == 1


@pytest.mark.parametrize("broken", [
    event("SUMMARY:No start"), event("DTSTART:20271399T000000Z"), event("DTSTART:"), event("DTSTART:99991231T000000Z"),
    "BEGIN:VEVENT\r\nDTSTART:20270104T180000Z\r\nSUMMARY:No end",
    event(SOON, "DURATION:P9999999999D"), event("RECURRENCE-ID:broken", SOON),
])
def test_a_broken_entry_costs_only_itself(broken):
    got = read(cal(event(SOON, uid="before"), broken, event(LATER, uid="after")))
    assert {"01-04 10:00", "01-05 10:00"} <= set(days(got)) and len(got["events"]) == 2


def test_components_inside_one_another_a_hundred_thousand_deep():
    deep = "\r\n".join(["BEGIN:X"] * 100_000)
    got = read(cal(event(SOON, "SUMMARY:Outside", deep, "SUMMARY:Inside"), event(LATER, uid="two")))
    assert [e["title"] for e in got["events"]] == ["Outside", "Busy"]
    alarm = event(SOON, "BEGIN:VALARM", "BEGIN:X", "END:X", "ACTION:DISPLAY", "TRIGGER:-PT5M", "END:VALARM",
                  "SUMMARY:After")
    assert only(read(cal(alarm)))["alarm"] == 5 and only(read(cal(alarm)))["title"] == "After"


def test_nul_bytes_and_a_title_a_megabyte_long():
    data = cal(event(SOON, "SUMMARY:a@b")).encode().replace(b"@", b"\0")
    assert only(read(data))["title"] == "ab"
    began = time.perf_counter()
    got = only(read(cal(event(SOON, "SUMMARY:" + "word " * 200_000))))
    assert len(got["title"]) == 200 and time.perf_counter() - began < 0.5


TEAMS_LINE = "Microsoft Teams meeting\\n"


@pytest.mark.parametrize("notes", [
    "<a" * 30_000, "<html-blob " * 6_000, "<p." * 20_000, "<br" + " " * 60_000,
    TEAMS_LINE + " " * 60_000 + "x", TEAMS_LINE + "\\n" * 30_000 + "x", TEAMS_LINE * 2_500,
    TEAMS_LINE + "a" * 60_000 + "@m.webex.com", TEAMS_LINE + "Learn more" + " " * 60_000 + "x",
    ("_" * 20 + "\\n" + TEAMS_LINE + "x\\n") * 1_200, TEAMS_LINE + "+1" + "(-" * 30_000,
    "Microsoft Teams" + " " * 60_000 + "x", "Microsoft Teams meeting" + " " * 60_000 + "x",
], ids=range(13))
def test_notes_made_to_be_slow(notes):
    text = cal(*[event(SOON, f"DESCRIPTION:{notes}", uid=f"u{i}") for i in range(5)])
    began = time.perf_counter()
    assert len(read(text)["events"]) == 5 and time.perf_counter() - began < 2


@pytest.mark.parametrize("lines", [
    "SUMMARY:Busy\r\n" * 100_000, "SUMMARY" * 200_000, "SUMMARY:\r\n " * 100_000, "SUMMARY" + " " * 1_000_000 + "x",
    "\r\n".join(f"SUMMARY;X={i}:Busy" for i in range(50_000)),
], ids=range(5))
def test_titles_made_to_be_slow(lines):
    text = cal(event(SOON, "SUMMARY:Busy"), event("DTSTART:20190301T180000Z", lines, uid="old"))
    began = time.perf_counter()
    assert len(read(text)["events"]) == 1 and time.perf_counter() - began < 2


def test_a_moodle_title_made_to_be_slow():
    for title in ("opens for " * 100_000, "opens" + " " * 1_000_000 + "x", "opens for " + "x" * 1_000_000):
        began = time.perf_counter()
        assert len(read(cal(event(SOON, f"SUMMARY:{title}"), head=MOODLE))["events"]) == 1
        assert time.perf_counter() - began < 1


def test_at_most_two_thousand_events_and_the_earliest_of_them():
    many = [event(f"DTSTART:202701{1 + i % 28:02}T{i % 24:02}0000Z", uid=f"u{i}") for i in range(2500)]
    got = read(cal(*many))
    assert len(got["events"]) == 2000 and got["dropped"] == 500
    starts = [e["start"] for e in got["events"]]
    assert starts == sorted(starts) and starts[0] == at(2026, 12, 31, 16)


def test_an_answer_says_up_to_when_it_has_everything():
    assert read(cal(event(SOON)))["until"] == WINDOW["end"] == read(cal())["until"]
    hours = [f"202701{1 + n // 24:02}T{n % 24:02}0000Z" for n in range(100)]
    many = [event(f"DTSTART:{hours[n % 100]}", uid=f"u{n}") for n in range(2100)]        # 21 at every hour of four days
    got = read(cal(*reversed(many)))
    assert len(got["events"]) == 2000 and got["dropped"] == 100
    assert got["until"] == datetime(2027, 1, 4, 23, tzinfo=UTC).timestamp() == got["events"][-1]["start"]
    assert read(cal(*many[:2000]))["until"] == WINDOW["end"]


def test_the_time_an_answer_goes_to_is_the_first_event_that_was_left_out_whenever_that_was(monkeypatch):
    monkeypatch.setattr(ics, "MAX_EVENTS", 2)
    starts = [5, 1, 4, 2, 6, *[3] * 30]               # the first 21 are cut to two before the rest are looked at
    got = read(cal(*(event(f"DTSTART:202701{day:02}T180000Z", uid=f"u{n}") for n, day in enumerate(starts))))
    assert days(got) == ["01-01 10:00", "01-02 10:00"] and got["until"] == at(2027, 1, 3, 10)


def test_what_is_due_as_the_window_ends_is_in_it():
    """It is on the last day of the window, which is the day that ends then."""
    due = event("DTSTART:20270208T080000Z", "SUMMARY:Lab report is due")
    assert [e["start"] for e in read(cal(due, head=MOODLE))["events"]] == [WINDOW["end"]]
    assert read(cal(event("DTSTART:20270208T080000Z", "DTEND:20270208T083000Z")))["events"] == []


def test_a_file_that_ends_in_the_middle_gives_what_was_whole_and_no_day_is_known_to_the_end():
    """A server that dies while it writes ends its answer like any other. The entries are in no order, so nobody can say
    which days the lost ones were on."""
    words = ["First", "Second", "Third", "Fourth", "Fifth"]
    whole = cal(*(event(f"DTSTART:202701{4 + n:02}T180000Z", f"SUMMARY:{w}", uid=f"u{n}") for n, w in enumerate(words)))
    fourth, third = whole.index("UID:u3"), whole.index("SUMMARY:Third")
    for ends, complete, broken in ((fourth + 5, 3, 1), (whole.index("SUMMARY:Fourth") + 10, 3, 1),
                                   (whole.index("DTSTART:20270107") + 12, 3, 1),
                                   (fourth - len("BEGIN:VEVENT\r\n"), 3, 0),              # between two of them
                                   (whole.index("END:VEVENT", third) + 6, 2, 1)):         # in the line that ends one
        got = read(whole[:ends])
        assert [e["title"] for e in got["events"]] == words[:complete] and got["dropped"] == broken, ends
        assert got["until"] == WINDOW["start"], ends
    assert read(whole)["until"] == WINDOW["end"]


def test_an_entry_that_has_no_end_in_a_file_that_has_one_costs_only_itself():
    open_end = "BEGIN:VEVENT\r\nDTSTART:20270105T180000Z\r\nSUMMARY:No end"
    got = read(cal(event(SOON), open_end))
    assert days(got) == ["01-04 10:00"] and got["dropped"] == 1 and got["until"] == WINDOW["end"]
    # The second of two calendars in one file can be the one that broke off.
    assert read(cal(event(SOON)) + cal(event(SOON, uid="two"), open_end)[:-20])["until"] == WINDOW["start"]


def big(entries: int, width: int) -> bytes:
    """Ten years of a busy calendar: `entries` of them, one in fifty a series."""
    out = ["BEGIN:VCALENDAR", "PRODID:-//Google Inc//Google Calendar 70.9054//EN", "VERSION:2.0", "X-WR-CALNAME:Work"]
    begins = datetime(2017, 1, 1, tzinfo=UTC)
    for i in range(entries):
        start = begins + timedelta(minutes=i * (10 * 365 * 1440 // entries))
        out += ["BEGIN:VEVENT", f"DTSTART:{start:%Y%m%dT%H%M%SZ}", "DURATION:PT30M",
                *(["RRULE:FREQ=WEEKLY"] if i % 50 == 0 else []), f"UID:e{i}@google.com",
                "ATTENDEE;PARTSTAT=ACCEPTED;CN=Priya Shah:mailto:priya@acme.example",
                "ATTENDEE;PARTSTAT=ACCEPTED;CN=alex:mailto:alex@acme.example", "DESCRIPTION:" + "x" * width,
                f"SUMMARY:Meeting {i}", "BEGIN:VALARM", "ACTION:DISPLAY", "TRIGGER:-PT10M", "END:VALARM", "END:VEVENT"]
    return "\r\n".join([*out, "END:VCALENDAR", ""]).encode()


# -- the child --

HEADER = {**WINDOW, "tz": "America/Los_Angeles", "me": "alex@acme.example", "provider": "", "connection": "calendar:c1"}


def child(data: bytes, header=HEADER, before: str = "") -> tuple[dict, str]:
    """What `python -m bombadil.connect.ics` answers, and what it said on stderr. `before` is run in it first."""
    code = f"import sys\n{before}\nimport runpy\nrunpy.run_module('bombadil.connect.ics', run_name='__main__')"
    done = subprocess.run([sys.executable, *(["-c", code] if before else ["-m", "bombadil.connect.ics"])],
                          input=json.dumps(header).encode() + b"\n" + data, capture_output=True, timeout=30, check=True,
                          env={**os.environ, "PYTHONPATH": str(HERE.parent / "src")})
    assert done.stdout.count(b"\n") == 1
    return json.loads(done.stdout), done.stderr.decode()


def failed(error: str) -> tuple[dict, str]:
    return {"ok": False, "error": error}, ""


def test_the_child_reads_a_header_and_a_file():
    text = cal(event(SOON, "SUMMARY:Café 🎉"))
    answer, said = child(text.encode())
    assert answer == {"ok": True, "result": read(text, me="alex@acme.example")} and said == ""


def test_the_child_says_what_was_wrong_and_not_what_was_in_it():
    secret = "https://calendar.example.com/private-EXAMPLE/basic.ics"
    assert child(f"<html>{secret}".encode()) == failed("not_a_calendar")
    for header, kind in (({"start": secret, "end": 1, "tz": "UTC"}, "ValueError"), ({"tz": secret}, "KeyError"),
                         (secret, "AttributeError")):
        answer, said = child(cal().encode(), header)
        assert answer == {"ok": False, "error": "internal"} and said.startswith(f"bombadil ics: {kind} at line ")
        assert "private" not in said and "Traceback" not in said


def test_the_child_gives_up_on_a_file_that_is_too_big_to_take():
    assert child(cal(event(SOON, "DESCRIPTION:" + "x" * (21 << 20))).encode()) == failed("too_big")
    # Its own limit on memory, which Python meets as a MemoryError and which is answered like any other big file.
    folded = cal(event(SOON, "DESCRIPTION:" + "x\r\n " * 4_000_000)).encode()
    small = "import bombadil.connect.ics as i\ni.DATA_BYTES = 40 << 20\nsys.exit(i.main())"
    assert child(folded, before=small) == failed("too_big")


def test_the_child_stops_itself_when_its_time_is_up():
    stuck = """
import bombadil.connect.ics as i
i.CPU_SECONDS = 1
def forever(*args, **more):
    while True:
        try:
            sum(range(1000))
        except Exception:
            pass
i.read = forever
sys.exit(i.main())"""
    assert child(cal().encode(), before=stuck) == failed("too_big")


def test_ten_megabytes_of_twenty_thousand_events_fit_in_little_time_and_memory():
    """Measured where this was written: 0.25 s of processor time and 33 MB, of which 20 are there for an empty file."""
    data = big(20_000, 190)
    assert 9_500_000 < len(data) < 11_000_000
    say = """
import atexit, re, time
def spent():
    peak = re.search(r"VmHWM:\\s+(\\d+)", open("/proc/self/status").read()).group(1)
    print(int(peak) // 1024, time.process_time(), file=sys.stderr)
atexit.register(spent)"""
    answer, said = child(data, before=say)
    megabytes, seconds = said.split()
    assert answer["ok"] and len(answer["result"]["events"]) == 2000
    assert int(megabytes) < 100 and float(seconds) < 5
