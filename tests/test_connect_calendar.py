"""The calendar copy: the driver (caldriver.py), its file (calstore.py), and the ops `events` and `event` over the
real socket (docs/CALENDAR.md).

The driver is built the way the service builds it and asks a server of the test's own (connect_fakes/fake_calendar.py),
through a door that takes any `https` address to it, so every check of the address is the real one. What reads the file
is a stand-in that says what the test wrote, except in the last tests, which have the real one read a real calendar
file. Time is the test's: the driver's clock is set by hand, and `tick`, how often it asks the clock, is a hundredth of
a second. Every link here is put together from words that say it is not one.
"""

import asyncio
import contextlib
import json
import logging
import os
import re
import resource
import sqlite3
import stat
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import pytest_asyncio
from connect_fakes.fake_calendar import (
    KEY,
    NOON,
    READER,
    FakeCalendar,
    calendar_file,
    event,
    google_link,
    link,
)
from test_connect_service import Clock, Connect, in_a_turn, seed, until

from bombadil import today
from bombadil.connect import caldriver, calstore, protocol, service
from bombadil.connect.caldriver import CalendarDriver, account_of
from bombadil.connect.calendar_setup import AGAIN
from bombadil.connect.calstore import CalStore
from bombadil.connect.driver import EVENT_KEYS, Secrets
from bombadil.connect.protocol import clean_event
from bombadil.connect.store import Store

ROOT = Path(__file__).resolve().parents[1]
WORK = "calendar:c1"
DAY = 86400.0
GONE = "The private link of this calendar no longer works. Connect it again."
NOT_ONE = "That link does not lead to a calendar."
HIDDEN = "This calendar hides its private link, so today leads to its own page."
PAGE = "https://calendar.google.com/calendar/u/0/r"
MEET = "https://meet.google.com/abc-defg-hij"


@pytest.fixture(autouse=True)
def zone(monkeypatch):
    monkeypatch.setenv("TZ", "Europe/Lisbon")       # an hour ahead of UTC in September
    return ZoneInfo("Europe/Lisbon")


@pytest_asyncio.fixture
async def server():
    s = await FakeCalendar().start()
    yield s
    await s.stop()


# -- an event is made plain --

def test_an_event_has_the_keys_of_the_contract_and_nothing_else():
    got = clean_event({**event(1), "secret": "no", "calendar": "Hers", "connection": "x"}, WORK, "Work")
    assert list(got) == list(EVENT_KEYS)
    assert (got["connection"], got["calendar"], got["title"]) == (WORK, "Work", "Meeting 1")
    assert (got["start"], got["end"]) == (NOON + 3600, NOON + 5400) and got["call"] is None and got["url"] is None


def test_what_other_people_wrote_in_an_invitation_is_plain_and_cut():
    got = clean_event(event(
        1, title="Lunch\u202e\u200b with\x1b[31m\nus" + "x" * 500, place="Room\t2\u2066" + "y" * 500,
        people=["Priya\u202e Shah", "", None, *[f"Guest {n}" for n in range(30)]], guests=4,
        notes="one\r\n\r\n\r\n\r\ntwo\x00\u200b" + "z" * 9000), WORK)
    assert got["title"].startswith("Lunch with [31m usx") and len(got["title"]) == 200
    assert got["place"].startswith("Room 2y") and len(got["place"]) == 200
    assert got["people"][:2] == ["Priya Shah", "Guest 0"] and len(got["people"]) == 10
    assert got["guests"] == 10                            # never fewer than are named
    assert got["notes"].startswith("one\n\ntwo") and len(got["notes"]) == 4000 and got["notes"].endswith("…")
    assert not any(c in json.dumps(got, ensure_ascii=False) for c in "\x00\x1b\u202e\u200b\u2066")


def test_a_call_is_one_only_when_its_own_address_says_so():
    assert clean_event(event(call={"service": "meet", "url": MEET}), WORK)["call"] == {"service": "meet", "url": MEET}
    # the service is read off the address, whatever the driver called it
    assert clean_event(event(call={"service": "zoom", "url": MEET}), WORK)["call"]["service"] == "meet"
    for bad in ("https://meet.google.com.example.com/abc-defg-hij", "http://meet.google.com/abc-defg-hij",
                "https://zoom.us@example.com/j/1", "javascript:alert(1)", None, 7):
        assert clean_event(event(call={"service": "meet", "url": bad}), WORK)["call"] is None
    assert clean_event(event(call=MEET), WORK)["call"] is None


def test_the_address_of_a_call_is_not_in_the_place():
    got = clean_event(event(place=f"Room 2, {MEET} or https://acme.zoom.us/j/555?pwd=x"), WORK)
    assert "http" not in got["place"] and got["place"].startswith("Room 2,")
    assert clean_event(event(place=MEET), WORK)["place"] == ""
    assert clean_event(event(place="https://maps.example.com/room"), WORK)["place"] == "https://maps.example.com/room"


def test_an_address_that_a_browser_should_not_be_given_is_no_address():
    assert clean_event(event(url="https://calendar.example.com/e/1"), WORK)["url"] == "https://calendar.example.com/e/1"
    for bad in ("javascript:alert(1)", "file:///etc/passwd", "https://", "https://a b.example.com", 7, None):
        assert clean_event(event(url=bad), WORK)["url"] is None


def test_times_are_numbers_and_an_end_is_never_before_its_start():
    assert clean_event(event(end=5.0), WORK)["end"] == NOON + 3600
    assert clean_event({**event(), "end": None}, WORK)["end"] == NOON + 3600
    assert clean_event(event(end=float("inf")), WORK)["end"] == NOON + 3600
    for bad in (None, "soon", float("nan"), float("inf"), -5, 10 ** 400, 1e12):
        assert clean_event({**event(), "start": bad}, WORK) is None
    assert clean_event(event(end=9e99), WORK)["end"] == protocol.MAX_TIME


def test_a_whole_day_has_its_days_and_a_timed_event_has_none():
    whole = {"all_day": True, "first_day": "2026-09-21", "last_day": "2026-09-23"}
    got = clean_event(event(**whole), WORK)
    assert (got["all_day"], got["first_day"], got["last_day"]) == (True, "2026-09-21", "2026-09-23")
    for last in ("2026-09-20", None, "2026-02-30", "never", 7):
        assert clean_event(event(**{**whole, "last_day": last}), WORK)["last_day"] == "2026-09-21"
    for first in (None, "2026-13-01", "21/09/2026", 7):
        assert clean_event(event(**{**whole, "first_day": first}), WORK) is None
    got = clean_event(event(first_day="2026-09-21", last_day="2026-09-21"), WORK)
    assert got["first_day"] is None and got["last_day"] is None


def test_the_small_facts_are_ones_the_contract_knows():
    got = clean_event(event(answer="maybe", alarm=10.0, due=1, free=1, guests=3.7, people="Priya"), WORK)
    assert (got["answer"], got["alarm"], got["due"], got["free"], got["guests"], got["people"]) == (
        "maybe", 10, True, True, 3, [])
    assert type(got["alarm"]) is int and type(got["guests"]) is int
    for bad in (-1, 1441, None, "ten", float("nan")):
        assert clean_event(event(alarm=bad), WORK)["alarm"] is None
    for bad in ("perhaps", None, ["yes"], {}):
        assert clean_event(event(answer=bad), WORK)["answer"] == ""
    assert clean_event(event(guests=10 ** 400), WORK)["guests"] == 0
    assert clean_event(event(title="\u200b"), WORK)["title"] == "Busy"


def test_an_event_is_of_the_connection_that_gave_it():
    ref = f"{WORK}/0123456789abcdef"
    assert protocol.event_connection(ref) == WORK
    for bad in (f"calendar:c2/{'0' * 16}", f"{WORK}/xyz", f"{WORK}/{'0' * 17}", "slack:T1/C1/1.5", WORK, "", None, 7):
        assert clean_event(event(ref=bad), WORK) is None
    assert clean_event(None, WORK) is None and clean_event([], WORK) is None


# -- the file --

@pytest.fixture
def cal(tmp_path):
    c = CalStore(tmp_path / "state" / "calendar.db")
    yield c
    c.close()


def kept(*events, connection=WORK) -> list[dict]:
    return [clean_event({**e, "ref": f"{connection}/{e['ref'].split('/')[1]}"}, connection) for e in events]


def put(cal, *events, connection=WORK, as_of=NOON, name="Work", provider="google", until=NOON + 45 * DAY) -> bool:
    return cal.replace(connection, kept(*events, connection=connection), name=name, provider=provider, as_of=as_of,
                       until=until)


def titles(cal, a=NOON - DAY, b=NOON + 40 * DAY, limit=100, **more) -> list[str]:
    return [e["title"] for e in cal.events(a, b, limit, **more)[0]]


def test_the_file_is_the_services_alone(cal):
    put(cal, event())
    for path in cal.path.parent.iterdir():
        assert stat.S_IMODE(os.stat(path).st_mode) == 0o600, path.name
    assert cal.db.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert any("events_time" in str(tuple(r)) for r in cal.db.execute(
        "EXPLAIN QUERY PLAN SELECT body FROM events WHERE start < 5"))


def test_a_look_replaces_the_events_and_says_whether_anything_changed(cal):
    assert put(cal, event(1), event(2)) is True                      # the first time, always
    assert put(cal, event(2), event(1), as_of=NOON + 900) is False   # the same, in another order
    assert cal.calendar(WORK) == {"name": "Work", "provider": "google", "as_of": NOON + 900, "first_read": NOON, "page": "",
                                  "until": NOON + 45 * DAY}
    assert put(cal, event(1), event(2, title="Moved")) is True
    assert put(cal, event(1), event(2, title="Moved", notes="Bring a pen.")) is True      # notes count
    assert put(cal, event(1)) is True and titles(cal) == ["Meeting 1"]
    assert put(cal) is True and titles(cal) == [] and put(cal) is False


def test_the_first_look_says_so_even_when_it_finds_nothing(cal):
    assert cal.calendar(WORK) is None
    assert put(cal) is True and put(cal) is False


def test_a_calendar_that_was_the_same_is_only_as_of_now(cal):
    assert cal.touch(WORK, NOON) is False             # there is nothing here to say that of
    put(cal, event())
    assert cal.touch(WORK, NOON + 900) is True and cal.calendar(WORK)["as_of"] == NOON + 900
    assert titles(cal) == ["Meeting 1"]


def test_a_copy_goes_as_far_as_the_look_that_made_it(cal):
    put(cal, event(), until=NOON + 9 * DAY)
    cal.touch(WORK, NOON + DAY)                       # looked at again, and not read again
    assert cal.calendar(WORK)["until"] == NOON + 9 * DAY
    assert put(cal, event(), until=NOON + 46 * DAY) is False and cal.calendar(WORK)["until"] == NOON + 46 * DAY
    cal.set_page(WORK, PAGE, "google")
    assert cal.calendar(WORK)["until"] == 0


def test_a_copy_from_before_it_said_how_far_it_goes_is_kept(tmp_path, capsys):
    path = tmp_path / "calendar.db"
    old = CalStore(path)
    put(old, event())
    old.db.executescript("ALTER TABLE calendars DROP COLUMN until; PRAGMA user_version=1")
    old.close()
    for _start in range(2):
        cal = CalStore(path)
        assert titles(cal) == ["Meeting 1"] and cal.calendar(WORK)["until"] == 0 and cal.calendar(WORK)["as_of"] == NOON
        assert cal.db.execute("PRAGMA user_version").fetchone()[0] == calstore.SCHEMA_VERSION
        cal.close()
    assert "making it again" not in capsys.readouterr().err


def test_events_are_those_that_overlap_in_the_order_of_a_day(cal):
    midnight = NOON - 13 * 3600                       # Monday 00:00 in Lisbon
    put(cal,
        event(1, midnight + 10 * 3600, title="ten"),
        event(1, start=midnight + 10 * 3600, title="ten"),
        event(2, start=midnight - 3600, end=midnight + 3600, title="over midnight"),
        event(3, start=midnight, title="at midnight"),
        event(4, start=midnight, end=midnight + DAY, title="all day", all_day=True, first_day="2026-09-21"),
        event(5, start=midnight - 2 * DAY, end=midnight + DAY, title="since Saturday", all_day=True, first_day="2026-09-19"),
        event(6, start=midnight - 7200, end=midnight, title="over by then"),
        event(7, start=midnight + DAY, end=midnight + 2 * DAY, title="all Tuesday", all_day=True, first_day="2026-09-22"),
        event(8, start=midnight + DAY - 60, end=midnight + DAY - 60, title="due", due=True),
        event(9, start=midnight, end=midnight, title="due at midnight", due=True))
    day = titles(cal, midnight, midnight + DAY)
    assert day[:2] == ["since Saturday", "all day"]
    assert day[2:] == ["over midnight", "at midnight", "due at midnight", "ten", "due"]
    assert titles(cal, midnight + DAY, midnight + 2 * DAY) == ["all Tuesday"]
    # What is due at a day's last midnight is asked for with that day, so an end that is a moment counts as inside.
    assert titles(cal, midnight - DAY, midnight) == ["since Saturday", "over by then", "over midnight", "due at midnight"]


def test_an_answer_is_cut_at_its_limit_and_at_the_length_of_a_line(cal, monkeypatch):
    put(cal, *[event(n, start=NOON + n * 60, notes="A note.") for n in range(1, 8)])
    got, more = cal.events(NOON, NOON + DAY, 3)
    assert [e["title"] for e in got] == ["Meeting 1", "Meeting 2", "Meeting 3"] and more is True
    assert all(e["notes"] == "" for e in got)
    assert cal.events(NOON, NOON + DAY, 7)[1] is False
    monkeypatch.setattr(calstore, "ANSWER_MAX", 900)
    got, more = cal.events(NOON, NOON + DAY, 7)
    assert 0 < len(got) < 7 and more is True


def test_one_event_comes_with_its_notes(cal):
    put(cal, event(1, notes="Bring a pen.\nAnd paper."))
    got = cal.event(f"{WORK}/{1:016x}")
    assert got["notes"] == "Bring a pen.\nAnd paper." and set(got) == set(EVENT_KEYS) - {"calendar"}
    assert cal.event(f"{WORK}/{2:016x}") is None


def test_each_calendar_is_kept_and_forgotten_by_itself(cal):
    other = "calendar:c2"
    put(cal, event(1))
    put(cal, event(1, title="Hers"), connection=other)
    assert titles(cal, connections=[other]) == ["Hers"] and len(titles(cal)) == 2
    cal.forget(WORK)
    assert titles(cal) == ["Hers"] and cal.calendar(WORK) is None
    put(cal, event(1))
    cal.keep_only({WORK: None})
    assert titles(cal) == ["Meeting 1"] and cal.calendar(other) is None


def test_what_is_forgotten_is_out_of_the_file_and_not_only_out_of_the_tables(cal):
    put(cal, event(1, title="The surprise party", notes="For Priya Shah"))

    def anywhere(words: bytes) -> bool:
        return any(words in p.read_bytes() for p in cal.path.parent.iterdir())
    assert anywhere(b"surprise party")
    cal.forget(WORK)
    assert not anywhere(b"surprise party") and not anywhere(b"For Priya Shah")


@contextlib.contextmanager
def no_room(past: int = 64 << 10):
    """No file of this process may grow past this many bytes, which is what SQLite meets on a disk that is full: a
    write that fails in the middle, and room again once a file was deleted."""
    soft, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (past, hard))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_FSIZE, (soft, hard))


def many(n: int = 200, title: str = "Meeting", connection=WORK) -> list[dict]:
    """Enough events to fill half a megabyte."""
    return [event(k, connection=connection, start=NOON + k * 60, title=f"{title} {k}", notes="words " * 600)
            for k in range(n)]


def test_a_calendar_goes_even_when_there_is_no_room_to_delete_it(cal, capsys):
    other = "calendar:c2"
    put(cal, *many(title="The surprise party"))
    put(cal, *many(), connection=other)
    with no_room():
        cal.forget(WORK)
        assert cal.calendar(WORK) is None and titles(cal) == []        # the other one comes back with its next look
    assert cal.remade == 1 and "did not let go" in capsys.readouterr().err
    assert not any(b"surprise party" in p.read_bytes() for p in cal.path.parent.iterdir())
    assert put(cal, event(1), connection=other) is True and titles(cal) == ["Meeting 1"]
    cal.close()
    again = CalStore(cal.path)
    assert titles(again) == ["Meeting 1"]                              # and it is a file, not a copy in memory
    again.close()


def test_a_copy_that_cannot_be_deleted_at_the_start_costs_the_copy_and_not_the_start(cal):
    put(cal, *many(title="The surprise party"))
    put(cal, *many(), connection="calendar:c2")
    with no_room():
        cal.keep_only({"calendar:c2": None})
        assert titles(cal) == []
        with cal.db:
            cal.db.execute("DROP TABLE calendars")
        cal.keep_only({})                                              # nor does anything else that is wrong with it
        assert cal.calendar(WORK) is None


def test_a_disk_that_is_full_at_the_start_leaves_a_good_copy_for_the_next_one(cal, capsys):
    put(cal, *many(20))
    cal.close()
    with no_room(8 << 10):
        full = CalStore(cal.path)
        assert titles(full) == [] and put(full, event(1)) is True      # it does without the file until then
        full.close()
    said = capsys.readouterr().err
    assert "in memory" in said and "making it again" not in said
    again = CalStore(cal.path)
    assert len(titles(again)) == 20
    again.close()


def test_a_file_that_is_locked_at_the_start_is_left_and_one_nobody_may_open_is_made_again(cal, monkeypatch):
    put(cal, *many(20))
    cal.close()
    monkeypatch.setattr(calstore, "BUSY_MS", 20)
    holder = sqlite3.connect(cal.path, isolation_level=None)
    holder.execute("PRAGMA locking_mode=EXCLUSIVE")
    holder.execute("BEGIN EXCLUSIVE")
    CalStore(cal.path).close()
    holder.execute("COMMIT")
    holder.close()
    again = CalStore(cal.path)
    assert len(titles(again)) == 20
    again.close()
    real, refused = os.open, []

    def denied(path, *a, **kw):
        if path == cal.path and not refused:
            refused.append(path)
            raise PermissionError(13, "Permission denied")
        return real(path, *a, **kw)
    monkeypatch.setattr(os, "open", denied)
    mine = CalStore(cal.path)
    assert refused and titles(mine) == [] and put(mine, event(1)) is True
    mine.close()
    last = CalStore(cal.path)
    assert titles(last) == ["Meeting 1"]
    last.close()


def test_a_file_that_was_left_does_not_keep_a_calendar_that_was_disconnected(cal):
    put(cal, *many(20, title="The surprise party"))
    cal.close()
    with no_room(8 << 10):
        full = CalStore(cal.path)
    full.forget(WORK)
    full.close()
    assert not any(b"surprise party" in p.read_bytes() for p in cal.path.parent.iterdir())


def test_a_calendar_that_is_only_its_page_has_no_events(cal):
    assert cal.set_page(WORK, PAGE, "google") is False
    assert cal.calendar(WORK) == {"name": "", "provider": "google", "as_of": 0.0, "first_read": 0.0, "page": PAGE, "until": 0.0}
    assert put(cal, event()) is True and cal.calendar(WORK)["page"] == ""      # the first read, after all
    assert cal.set_page(WORK, PAGE, "google") is True and titles(cal) == []


@pytest.mark.parametrize("harm", ["garbage", "newer", "older", "other", "empty", "torn"])
def test_a_file_that_cannot_be_used_is_made_again(tmp_path, harm, capsys):
    path = tmp_path / "calendar.db"
    first = CalStore(path)
    put(first, *[event(n, notes="x" * 3000) for n in range(1, 40)])
    first.close()
    if harm == "garbage":
        path.write_bytes(b"this is not a database at all" * 100)
    elif harm == "empty":
        path.write_bytes(b"")
    elif harm == "torn":
        path.write_bytes(path.read_bytes()[:20000])
    else:
        db = sqlite3.connect(path)
        db.executescript({"newer": "PRAGMA user_version=99", "older": "PRAGMA user_version=0",
                          "other": "DROP TABLE events; CREATE TABLE events(a);"}[harm])
        db.close()
    again = CalStore(path)
    assert again.calendar(WORK) is None and titles(again) == []
    assert put(again, event(1)) is True and titles(again) == ["Meeting 1"]
    assert stat.S_IMODE(os.stat(path).st_mode) == 0o600
    again.close()
    assert ("making it again" in capsys.readouterr().err) == (harm != "empty")
    last = CalStore(path)
    assert titles(last) == ["Meeting 1"]              # and it is a file again, not a copy in memory
    last.close()


def test_a_file_that_is_damaged_while_it_is_open_is_made_again(tmp_path):
    cal = CalStore(tmp_path / "calendar.db")
    put(cal, *[event(n, notes="x" * 3000) for n in range(1, 40)])
    cal.db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    cal.db.close()
    whole = cal.path.read_bytes()
    cal.db = cal._prepare(sqlite3.connect(cal.path, isolation_level=None))
    cal.path.write_bytes(whole[:4096] + b"\xff" * (len(whole) - 4096))
    assert cal.remade == 0
    assert cal.event(f"{WORK}/{1:016x}") is None and titles(cal) == [] and cal.remade == 1
    assert put(cal, event(1)) is True and titles(cal) == ["Meeting 1"]
    cal.close()


def test_a_folder_that_takes_no_file_costs_the_copy_across_a_restart_and_nothing_else(tmp_path, capsys):
    (tmp_path / "calendar.db").mkdir()
    cal = CalStore(tmp_path / "calendar.db")
    assert put(cal, event(1)) is True and titles(cal) == ["Meeting 1"]
    cal.forget(WORK)
    cal.close()
    assert "in memory" in capsys.readouterr().err


# -- what a link says, and the machine's zone --

@pytest.mark.parametrize("address, provider", [
    (google_link(), "google"), ("https://www.google.com/calendar/ical/x/public/basic.ics", "google"),
    ("https://www.google.com/search", "other"), (PAGE, "google"),
    ("https://outlook.live.com/owa/calendar/00/00/cid-0/calendar.ics", "outlook"),
    ("https://outlook.office365.com/owa/calendar/x@acme.example/y/calendar.ics", "outlook"),
    ("https://acme.instructure.com/feeds/calendars/user_x.ics", "canvas"),
    ("https://learn.example.edu/feeds/calendars/user_x.ics", "canvas"), ("https://canvas.example.edu/calendar", "canvas"),
    ("https://moodle.example.edu/my/", "moodle"),
    ("https://learn.example.edu/calendar/export_execute.php?userid=1&authtoken=none", "moodle"),
    ("https://p01-caldav.icloud.com/published/2/none", "icloud"),
    ("https://calendar.google.com.example.com/calendar/ical/x/basic.ics", "other"),
    ("https://notoutlook.com/x.ics", "other"), (link(), "other"), ("https://[", "other")])
def test_whose_calendar_it_is_comes_from_the_link(address, provider):
    assert caldriver.provider_of(address) == provider


def test_the_id_in_a_google_link_is_the_person_only_when_it_is_somebodys_address():
    assert caldriver.google_id(google_link()) == "alex@acme.example"
    assert caldriver.google_id(google_link("en.usa%23holiday%40group.v.calendar.google.com")).startswith("en.usa#holiday@")
    assert caldriver.google_id("https://calendar.google.com/calendar/u/0/r") == ""
    assert caldriver.google_id("https://calendar.google.com/calendar/ical") == ""
    assert caldriver.is_person("alex@acme.example")
    for other in ("en.usa#holiday@group.v.calendar.google.com", "c_0@group.calendar.google.com", "", "alex", "a b@c.d"):
        assert not caldriver.is_person(other)


def test_a_link_is_stored_as_https_however_it_was_copied():
    clean = CalendarDriver.clean_secret
    assert clean("link", f"webcal://Calendar.Example.com/Work/{KEY}/x.ics") == f"https://calendar.example.com/Work/{KEY}/x.ics"
    assert clean("link", "WEBCAL://a.example.com/x") == clean("link", "webcals://a.example.com/x#top") == "https://a.example.com/x"
    assert clean("link", "https://Alex:Pass@a.example.com/x") == "https://Alex:Pass@a.example.com/x"
    assert clean("page", "https://a.example.com/x#week") == "https://a.example.com/x#week"
    for bad in ("http://a.example.com/x", "ftp://a.example.com/x", "a.example.com/x", "https://", "https:///x", "https://[x",
                "https://a.example.com/x y", ""):
        assert clean("link", bad) == ""


def test_the_zone_is_the_one_the_machines_link_names_now(tmp_path, monkeypatch):
    assert caldriver.zone_name() == "Europe/Lisbon"                      # TZ, when there is one
    monkeypatch.delenv("TZ")
    here = tmp_path / "localtime"
    monkeypatch.setenv("BOMBADIL_LOCALTIME", str(here))
    assert caldriver.zone_name() == "UTC"                                # no link at all
    for target, name in (("/usr/share/zoneinfo/America/New_York", "America/New_York"),
                         ("../usr/share/zoneinfo/Asia/Tokyo", "Asia/Tokyo"),
                         ("/usr/share/zoneinfo/posix/Europe/Paris", "Europe/Paris"),
                         ("/usr/share/zoneinfo/Atlantis/Main", "UTC"), ("/usr/share/zoneinfo/America", "UTC"),
                         ("/usr/share/zoneinfo/../../../etc/passwd", "UTC"), ("/etc/nothing", "UTC")):
        here.unlink(missing_ok=True)
        here.symlink_to(target)
        assert caldriver.zone_name() == name, target
    monkeypatch.setenv("TZ", "Nonsense/Zone")                            # a TZ that is not a zone is not one
    here.unlink()
    here.symlink_to("/usr/share/zoneinfo/Asia/Tokyo")
    assert caldriver.zone_name() == "Asia/Tokyo"


def test_the_window_is_whole_days_of_the_zone_across_a_change_of_the_clock(zone):
    start, end = caldriver.window(NOON, zone)                # the clocks go back on 25 October, inside the window
    assert datetime.fromtimestamp(start, zone).isoformat() == "2026-09-20T00:00:00+01:00"
    assert datetime.fromtimestamp(end, zone).isoformat() == "2026-11-06T00:00:00+00:00"
    late = datetime(2026, 9, 21, 23, 30, tzinfo=UTC).timestamp()                    # Tuesday already in Lisbon
    assert datetime.fromtimestamp(caldriver.window(late, zone)[0], zone).day == 21


def test_since_is_a_day_and_a_time_while_that_says_which(zone):
    assert caldriver.since(NOON, NOON + 2 * DAY, zone) == "Mon 13:00"
    assert caldriver.since(NOON, NOON + 9 * DAY, zone) == "21 Sep"


def test_two_files_that_differ_only_in_when_they_were_made_are_the_same():
    one = b"BEGIN:VEVENT\r\nDTSTAMP:20260921T120000Z\r\nSUMMARY:Lunch\r\nEND:VEVENT\r\n"
    assert caldriver.fingerprint(one, "UTC") == caldriver.fingerprint(one.replace(b"T1200", b"T1215"), "UTC")
    assert caldriver.fingerprint(one, "UTC") == caldriver.fingerprint(bytearray(one), "UTC")
    assert caldriver.fingerprint(one, "UTC") != caldriver.fingerprint(one, "Europe/Lisbon")
    assert caldriver.fingerprint(one, "UTC") != caldriver.fingerprint(one.replace(b"Lunch", b"Lunck"), "UTC")
    assert caldriver.fingerprint(one, "UTC") != caldriver.fingerprint(one.replace(b"DTSTAMP", b" DTSTAMP"), "UTC")


# -- the driver --

class MemorySecrets(Secrets):
    def __init__(self, **values):
        self.values = values

    def get(self, name):
        return self.values.get(name)


class Rig:
    """A driver on the fake server, with what it said. `look()` waits for the next look to end."""

    def __init__(self, server, state="setup", note="", as_of=0.0, connection=WORK, **secrets):
        self.said: list[dict] = []
        self.clock = Clock(NOON)
        self.secrets = MemorySecrets(**secrets)
        record = {"id": connection, "kind": "calendar", "service": "calendar", "name": "Calendar", "state": state,
                  "note": note, "as_of": as_of}
        knobs = {"transport": server.door, "reader": READER, "tick": 0.01, "looks": 0}
        rig = self

        class Quick(CalendarDriver):
            async def _look(self):
                await super()._look()
                rig.looks += 1
        for name, value in knobs.items():
            setattr(Quick, name, value)
        self.cls, self.looks = Quick, 0
        self.driver = Quick(record, self.secrets, self.said.append, self.clock)

    async def start(self) -> "Rig":
        await self.driver.start()
        if self.driver._run is not None:
            await self.look(1)
        return self

    async def look(self, n: int | None = None) -> None:
        n = self.looks + 1 if n is None else n
        await until(lambda: self.looks >= n)

    async def later(self, seconds: float) -> None:
        """This much later by the clock on the wall, when a look is due."""
        self.clock.now += seconds
        await self.look()

    async def still(self) -> None:
        """Nothing is looked at, for long enough that it would have been."""
        n = self.looks
        await asyncio.sleep(0.06)
        assert self.looks == n

    def copies(self) -> list[dict]:
        return [p["copy"] for p in self.said if p["push"] == "copy"]

    @property
    def state(self) -> tuple[str, str]:
        return self.driver.state, self.driver.note


@pytest_asyncio.fixture
async def rig(server):
    made: list[Rig] = []

    def make(**kw) -> Rig:
        made.append(Rig(server, **kw))
        return made[-1]
    yield make
    for r in made:
        await r.driver.stop()


@pytest.fixture
def notes(tmp_path, monkeypatch):
    """What the stand-in reader was started with, one entry for each time."""
    path = tmp_path / "notes"
    monkeypatch.setenv("READER_NOTES", str(path))
    return lambda: [json.loads(ln) for ln in path.read_text().splitlines()] if path.exists() else []


@pytest.mark.asyncio
async def test_with_no_link_it_is_set_up_and_says_what_it_needs(rig):
    r = await rig().start()
    assert r.state == ("setup", "") and r.said == []
    assert r.driver.steps() == [{"id": "link", "say": "Give me this calendar's private link."}]
    assert r.driver.reads() == "Your events, looked at every 15 minutes."
    assert r.driver.can_post() is False and r.driver.owns("task_create", "calendar") is False


@pytest.mark.asyncio
async def test_a_look_hands_over_the_copy_and_then_says_it_is_ok(server, rig, notes, zone):
    server.put(google_link(), calendar_file(event(1), event(2), name="Work\u202e"), packed=True)
    r = await rig(link=google_link()).start()
    copy, state = r.said
    assert copy == {"push": "copy", "copy": {
        "name": "Work", "provider": "google", "events": [event(1), event(2)], "busy_only": False, "as_of": NOON,
        "until": caldriver.window(NOON, zone)[1], "window": list(caldriver.window(NOON, zone))}}
    assert state == {"push": "state", "state": "ok", "note": "", "name": "Work"}
    assert r.driver.steps() == [] and server.asked == [google_link()]
    ran = notes()[0]
    assert ran["header"] == {
        "start": copy["copy"]["window"][0], "end": copy["copy"]["window"][1], "tz": "Europe/Lisbon",
        "me": "alex@acme.example", "provider": "google", "connection": WORK, "calendar_id": "alex@acme.example"}
    source = str(Path(caldriver.__file__).resolve().parents[2])
    assert ran["cwd"] == source and source in ran["path"]
    head = server.heads[0]
    assert head["accept-encoding"] == "gzip" and head["user-agent"] == "Bombadil" and "authorization" not in head


@pytest.mark.asyncio
async def test_the_calendars_name_is_its_own_or_the_services(server, rig, notes):
    for address, name in ((google_link("c_0%40group.calendar.google.com"), "Google Calendar"), (link(), "Calendar"),
                          (link(host="moodle.example.edu"), "Moodle"), (link(host="acme.instructure.com"), "Canvas"),
                          (link(host="outlook.live.com"), "Outlook")):
        server.put(address, calendar_file(name=""))
        r = await rig(link=address).start()
        assert r.copies()[0]["name"] == name and r.said[-1]["name"] == name
    assert notes()[0]["header"]["me"] == "" and notes()[0]["header"]["calendar_id"] == "c_0@group.calendar.google.com"
    assert notes()[1]["header"]["calendar_id"] == "" and notes()[1]["header"]["provider"] == "other"


@pytest.mark.asyncio
async def test_a_link_that_gives_busy_times_only_is_ok_and_says_so(server, rig):
    server.put(link(), calendar_file(event(title="Busy"), busy_only=True))
    r = await rig(link=link()).start()
    assert r.state == ("ok", "This link gives busy times only, so events have no names.")
    await r.later(900)                                      # and still does when the file was the same
    assert r.said[-1] == {"push": "copy_seen", "as_of": NOON + 900} and r.state[1].startswith("This link gives busy")


@pytest.mark.asyncio
async def test_it_looks_every_quarter_of_an_hour_by_the_wall_clock(server, rig):
    server.put(link(), calendar_file(event(1)))
    r = await rig(link=link()).start()
    r.clock.now += 899
    await r.still()
    server.put(link(), calendar_file(event(2)))
    await r.later(1)
    assert [c["events"][0]["title"] for c in r.copies()] == ["Meeting 1", "Meeting 2"]
    await r.later(9 * 3600)                                 # it slept, and looks once when it wakes
    await r.still()
    assert r.looks == 3
    r.clock.now -= DAY                                      # a clock that was set back is not a day without a look
    await r.look()


@pytest.mark.asyncio
async def test_the_same_file_is_not_read_twice_on_one_day(server, rig, notes, monkeypatch):
    server.put(link(), calendar_file(event(1)))
    r = await rig(link=link()).start()
    server.put(link(), calendar_file(event(1)).replace(b"T1200", b"T1215"))      # only when it was made is another
    await r.later(900)
    assert len(notes()) == 1 and r.said[-1] == {"push": "copy_seen", "as_of": NOON + 900}
    await r.later(10 * 3600 + 900)                          # 23:30 in Lisbon
    assert len(notes()) == 1
    await r.later(1800)                                     # midnight, and the window has moved
    assert len(notes()) == 2 and len(r.copies()) == 2 and r.copies()[1]["until"] == r.copies()[0]["until"] + DAY
    for _hour in range(23):
        await r.later(3600)
    assert len(notes()) == 2                                # once for each day
    monkeypatch.setenv("TZ", "Asia/Tokyo")                  # the machine is somewhere else, and so are the days
    await r.later(900)
    assert len(notes()) == 3 and notes()[2]["header"]["tz"] == "Asia/Tokyo"
    r.driver.lost()                                         # the service has no copy that this could be the same as
    await r.later(900)
    assert len(notes()) == 4 and len(r.copies()) == 4


@pytest.mark.asyncio
async def test_the_last_day_of_the_window_is_read_as_soon_as_it_is_in_it(start, server, zone):
    """A file that did not change since yesterday holds events of a day that was not in the window then."""
    c, api = await start(reader=CalendarDriver.reader)
    server.put(link(), ICS)
    cid = await connected(api)
    last = today.day_of(NOON, zone) + timedelta(days=46)
    c.service.clock.now += DAY - 4 * 3600                   # the next morning at nine
    await until(lambda: c.service.calendars.calendar(cid)["as_of"] == c.service.clock.now)
    [row] = (await window_of(api))["calendars"]
    assert row["until"] == today.midnight(last + timedelta(days=1), zone)


@pytest.mark.asyncio
@pytest.mark.parametrize("status", [401, 403, 404, 410])
async def test_a_link_that_stopped_working_is_an_error_that_a_look_can_end(server, rig, status):
    server.put(link(), calendar_file(event(1)))
    r = await rig(link=link()).start()
    server.status(link(), status)
    await r.later(900)
    assert r.state == ("error", GONE) and len(r.copies()) == 1
    server.offline = True
    await r.later(900)
    assert r.state == ("error", GONE)                       # why it stopped is still the thing to say
    server.offline = False
    server.put(link(), calendar_file(event(1)))
    await r.later(900)
    assert r.state == ("ok", "")


@pytest.mark.asyncio
async def test_what_is_not_a_calendar_is_said_to_be_none(server, rig, notes):
    server.put(link(), b"<html>Sign in</html>")
    r = await rig(link=link()).start()
    assert r.state == ("error", NOT_ONE)
    await r.later(900)
    assert len(notes()) == 1 and r.state == ("error", NOT_ONE)      # the same page is not read again to say so
    for status in (400, 204, 418):
        server.status(link(), status)
        assert (await rig(link=link()).start()).state == ("error", NOT_ONE)
    server.put(link(), calendar_file(), content_encoding="br")
    assert (await rig(link=link()).start()).state == ("error", NOT_ONE)


@pytest.mark.asyncio
async def test_a_redirect_is_followed_three_times_and_only_over_https(server, rig):
    server.redirect(link("one"), "/two/x.ics")
    server.redirect("https://calendar.example.com/two/x.ics", "https://files.example.com/three", 307)
    server.redirect("https://files.example.com/three", "https://files.example.com/four", 308)
    server.put("https://files.example.com/four", calendar_file(event(1)))
    r = await rig(link=link("one")).start()
    assert r.state[0] == "ok" and len(server.asked) == 4
    server.redirect(link("zero"), link("one"))                      # one more than three
    assert (await rig(link=link("zero")).start()).state == ("error", NOT_ONE)
    for there in ("http://calendar.example.com/plain", "ftp://calendar.example.com/x", None):
        server.asked.clear()
        server.redirect(link("away"), there)
        assert (await rig(link=link("away")).start()).state == ("error", NOT_ONE), there
        assert server.asked == [link("away")]                       # and it was not asked for


@pytest.mark.asyncio
async def test_being_offline_is_not_an_error_and_is_tried_again_soon(server, rig):
    server.put(link(), calendar_file(event(1)))
    r = await rig(link=link()).start()
    server.offline = True
    await r.later(900)
    assert r.state == ("ok", "")
    waits = []
    for _ in range(6):
        waits.append(r.driver._wait)
        r.clock.now += r.driver._wait - 1
        await r.still()
        await r.later(1)
    assert waits == [60, 120, 240, 480, 900, 900] and r.state == ("ok", "")
    server.offline = False
    await r.later(900)
    assert r.driver._wait == 900 and r.said[-1]["push"] == "copy_seen"


@pytest.mark.asyncio
async def test_a_copy_that_is_a_day_old_says_since_when_and_stays_ok(server, rig):
    server.put(link(), calendar_file(event(1)))
    r = await rig(link=link()).start()
    server.offline = True
    await r.later(DAY - 60)
    assert r.state == ("ok", "")
    await r.later(900)
    assert r.state == ("ok", "Not read since Mon 13:00.")
    # a service that starts then knows it from the copy's own time
    again = await rig(link=link(), state="ok", as_of=NOON - 2 * DAY).start()
    assert again.state == ("ok", "Not read since Sat 13:00.")
    server.offline = False
    await r.later(900)
    assert r.state == ("ok", "")


@pytest.mark.asyncio
async def test_a_first_look_that_finds_no_network_waits_and_says_so(server, rig):
    server.offline = True
    server.put(link(), calendar_file(event(1)))
    r = await rig(link=link()).start()
    assert r.state == ("setup", "I can't reach that calendar yet. I'll keep trying.") and r.driver.steps() == []
    server.offline = False
    await r.later(60)
    assert r.state == ("ok", "") and len(r.copies()) == 1


@pytest.mark.asyncio
async def test_an_answer_that_breaks_off_or_does_not_come_is_the_same_as_none(server, rig):
    server.put(link(), calendar_file(event(1)))
    server.cut = True
    assert (await rig(link=link()).start()).state[0] == "setup"
    server.put(link(), calendar_file(event(1)), packed=True)
    server.files[link()] = (200, {"content-encoding": "gzip"}, server.files[link()][2][:-12])
    server.cut = False
    assert (await rig(link=link()).start()).state[0] == "setup"        # it came whole, and what was packed in it did not
    server.put(link(), b"not gzip", content_encoding="gzip")
    assert (await rig(link=link()).start()).state[0] == "setup"
    server.put(link(), calendar_file(event(1)))
    server.hold()
    slow = rig(link=link())
    slow.cls.fetch_seconds = 0.1
    await slow.start()
    assert slow.state[0] == "setup" and slow.driver._trouble == "offline"


@pytest.mark.asyncio
async def test_a_server_that_asks_for_time_is_given_it(server, rig):
    server.put(link(), calendar_file(event(1)))
    r = await rig(link=link()).start()
    server.status(link(), 503)
    waits = []
    for _ in range(5):
        await r.later(r.driver._wait)
        waits.append(r.driver._wait)
    assert waits == [900, 1800, 3600, 7200, 7200] and r.state == ("ok", "")
    r.driver.nudge()
    await r.still()                                          # nor does somebody asking hurry it
    server.put(link(), calendar_file(event(1)))
    await r.later(7200)
    assert r.driver._wait == 900
    for given, wait in (("5400", 5400), ("999999", 7200), ("5", 900), ("Wed, 21 Oct 2026 07:28:00 GMT", 900), ("nan", 900)):
        server.status(link("limited"), 429, retry_after=given)
        assert (await rig(link=link("limited")).start()).driver._wait == wait, given


@pytest.mark.asyncio
async def test_a_file_over_the_limit_is_given_up_on_however_it_is_packed(server, rig, notes):
    big = calendar_file(event(1, notes="x" * 200_000))
    for packed in (False, True):
        server.put(link(), big, packed=packed)
        r = rig(link=link())
        r.cls.max_bytes = 100_000
        await r.start()
        assert r.state == ("error", "That calendar is too big to keep a copy of.") and notes() == []
        r.driver.nudge()
        await r.still()
    server.put(link(), big, packed=True)
    r = rig(link=link())
    r.cls.max_bytes = len(big)                               # exactly as much as is allowed is allowed
    assert (await r.start()).state == ("ok", "")


@pytest.mark.asyncio
@pytest.mark.parametrize("do", ["hang", "die", "babble", "flood", "internal"])
async def test_a_reader_that_fails_costs_its_look_and_is_not_left_behind(server, rig, do, capfd, monkeypatch):
    monkeypatch.setattr(caldriver, "ANSWER_MAX", 1 << 20)
    children = []
    real = asyncio.create_subprocess_exec

    async def spy(*a, **kw):
        children.append(await real(*a, **kw))
        return children[-1]
    monkeypatch.setattr(asyncio, "create_subprocess_exec", spy)
    server.put(link(), calendar_file(event(1)))
    r = await rig(link=link()).start()
    server.put(link(), calendar_file(event(1, title="A private matter"), do=do))
    r.cls.read_seconds = 0.25
    await r.later(900)
    assert r.state == ("ok", "") and len(r.copies()) == 1       # what was there stands
    assert r.driver._trouble == "unread" and r.driver._wait == 900
    assert len(children) == 2 and all(c.returncode is not None for c in children)
    for n in (3, 4, 5):                                         # it may not have been the file: again, ever more rarely
        await r.later(r.driver._wait)
        assert len(children) == n and r.driver._wait == 900 << (n - 2)
    out = capfd.readouterr()
    assert "private matter" not in out.err + out.out and f"{WORK}: a look failed (unread)" in out.err


@pytest.mark.asyncio
async def test_a_reader_that_gives_up_on_the_size_of_a_calendar_says_that(server, rig):
    server.put(link(), calendar_file(do="too_big"))
    r = await rig(link=link()).start()
    assert r.state == ("error", "That calendar is too big to keep a copy of.")


@pytest.mark.asyncio
async def test_a_reader_that_cannot_be_started_is_the_same(server, rig):
    server.put(link(), calendar_file(event(1)))
    r = rig(link=link())
    r.cls.reader = ["/nonexistent/python"]
    await r.start()
    assert r.state == ("setup", "I could not read that calendar yet. I'll keep trying.")


@pytest.mark.asyncio
async def test_a_reader_that_could_not_run_once_reads_the_same_file_at_the_next_look(server, rig, notes):
    server.put(link(), calendar_file(event(1)))
    r = rig(link=link())
    r.cls.reader = ["/nonexistent/python"]                       # an upgrade is replacing it, say
    await r.start()
    assert r.state[0] == "setup" and notes() == []
    r.cls.reader = READER
    await r.later(900)
    assert len(notes()) == 1 and r.state == ("ok", "") and len(r.copies()) == 1
    server.put(link(), calendar_file(do="too_big"))              # what is wrong with a file is still remembered
    await r.later(900)
    await r.later(900)
    assert len(notes()) == 2 and r.state[0] == "error"


@pytest.mark.asyncio
async def test_a_copy_the_service_no_longer_has_is_read_in_the_same_look(server, rig, notes):
    server.put(link(), calendar_file(event(1)))
    r = await rig(link=link()).start()

    def emit(push):
        r.said.append(push)
        if push["push"] == "copy_seen":
            r.driver.lost()
    r.driver.emit = emit
    await r.later(900)
    assert [p["push"] for p in r.said[-2:]] == ["copy_seen", "copy"] and len(notes()) == 2


@pytest.mark.asyncio
async def test_what_the_driver_says_next_waits_until_the_copy_is_kept(server, rig):
    server.put(link(), calendar_file(event(1)))
    r, kept = rig(link=link()), asyncio.Event()

    def emit(push):
        r.said.append(push)
        return asyncio.ensure_future(kept.wait()) if push["push"] == "copy" else None
    r.driver.emit = emit
    await r.driver.start()
    await until(r.copies)
    await asyncio.sleep(0.03)
    assert r.state == ("setup", "") and r.looks == 0
    kept.set()
    await r.look(1)
    assert r.state == ("ok", "")


@pytest.mark.asyncio
async def test_a_store_that_fails_for_a_moment_says_nothing_against_the_link(server, rig, monkeypatch):
    server.put(link(), calendar_file(event(1)))
    r = await rig(link=link()).start()

    def locked(name):
        raise sqlite3.OperationalError(f"could not read {link()}")
    monkeypatch.setattr(r.secrets, "get", locked)
    await r.later(900)
    assert r.state == ("ok", "") and len(server.asked) == 1


def test_the_unit_has_room_for_a_reader_and_outlives_one_that_is_killed():
    from bombadil.connect import ics
    unit = (ROOT / "packaging/bombadil/root/usr/lib/systemd/system/bombadil-connect.service").read_text()
    said = dict(ln.split("=", 1) for ln in unit.splitlines() if "=" in ln and not ln.startswith("#"))
    room = int(said["MemoryMax"].removesuffix("M")) << 20
    assert caldriver.READERS * ics.DATA_BYTES + caldriver.LOOKS * CalendarDriver.max_bytes + (90 << 20) <= room
    assert said["OOMPolicy"] == "continue"
    assert ics.MAX_BYTES == CalendarDriver.max_bytes and ics.MAX_EVENTS == service.MAX_EVENTS
    assert ics.CPU_SECONDS < CalendarDriver.read_seconds     # it says that it gave up before it is made to


@pytest.mark.asyncio
async def test_the_reader_gives_way_to_everything_else(server, rig, monkeypatch):
    seen = []
    real = caldriver._step_back

    def spy(pid):
        real(pid)
        seen.append((os.getpriority(os.PRIO_PROCESS, pid), Path(f"/proc/{pid}/oom_score_adj").read_text().strip()))
    monkeypatch.setattr(caldriver, "_step_back", spy)
    server.put(link(), calendar_file(event(1)))
    await rig(link=link()).start()
    assert seen == [(10, "1000")]


@pytest.mark.asyncio
async def test_stopping_in_the_middle_of_a_look_ends_it_with_nothing_said(server, rig, monkeypatch):
    children = []
    real = asyncio.create_subprocess_exec

    async def spy(*a, **kw):
        children.append(await real(*a, **kw))
        return children[-1]
    monkeypatch.setattr(asyncio, "create_subprocess_exec", spy)
    server.put(link(), calendar_file(do="hang"))
    r = rig(link=link())
    await r.driver.start()
    await until(lambda: children)
    begun = time.monotonic()
    await r.driver.stop()
    assert time.monotonic() - begun < 2 and children[0].returncode is not None
    assert r.said == [] and r.driver._run is None


@pytest.mark.asyncio
async def test_asking_for_what_is_fresh_looks_once_in_two_minutes(server, rig):
    server.put(link(), calendar_file(event(1)))
    r = await rig(link=link()).start()
    r.clock.now += 119
    r.driver.nudge()
    await r.still()
    r.clock.now += 1
    r.driver.nudge()
    r.driver.nudge()
    await r.look(2)
    r.driver.nudge()
    await r.still()
    assert r.looks == 2
    server.offline = True
    r.clock.now += 120
    r.driver.nudge()
    await r.look(3)
    r.driver.nudge()
    await r.still()                                          # a look that failed counts: it was just tried


@pytest.mark.asyncio
async def test_a_link_that_is_given_again_is_looked_at_whenever_the_last_look_was(server, rig):
    server.status(link(), 503)
    r = await rig(link=link()).start()
    for looks in (2, 3):
        assert r.driver.nudge(True) is True
        await r.look(looks)
    server.hold()
    r.driver.nudge(True)
    await until(lambda: len(server.asked) == 4)
    r.driver.nudge(True)                                     # the look that is under way is the answer
    server.release()
    await r.look(4)
    await r.still()
    assert len(server.asked) == 4
    await r.later(900)                                       # and it is not kept waiting longer for them afterwards
    assert len(server.asked) == 5


@pytest.mark.asyncio
async def test_whoever_asks_is_told_whether_there_is_something_to_wait_for(server, rig):
    server.put(link(), calendar_file(event(1)))
    r = await rig(link=link()).start()
    assert r.driver.nudge() is False                         # it was just read
    server.hold()
    r.clock.now += 900
    await until(lambda: len(server.asked) == 2)
    assert r.driver.nudge() is True                          # the look that is under way has the answer
    server.release()
    await r.look(2)
    assert r.driver.nudge() is False
    server.offline = True
    await r.later(900)
    assert r.driver.nudge() is True                          # and so has the one that tries again
    server.offline = False
    await r.later(60)
    assert r.driver.nudge() is False
    r.clock.now += 120
    assert r.driver.nudge() is True
    await r.look(5)
    assert (await rig(page=PAGE).start()).driver.nudge() is False
    assert (await rig().start()).driver.nudge() is False


@pytest.mark.asyncio
async def test_a_calendar_that_hides_its_link_is_its_page(server, rig):
    r = await rig(page=PAGE).start()
    assert r.said == [{"push": "page", "page": PAGE, "provider": "google"},
                      {"push": "state", "state": "blocked", "note": HIDDEN, "name": "Google Calendar"}]
    assert r.driver.reads() == "Its page, when you ask for today." and r.driver.steps() == []
    r.driver.nudge()
    r.clock.now += DAY
    await asyncio.sleep(0.05)
    assert server.asked == [] and r.looks == 0
    server.put(link(), calendar_file(event(1)))              # the link was found after all
    r.secrets.values["link"] = link()
    await r.driver.secrets_changed()
    await r.look(1)
    assert r.state == ("ok", "") and len(r.copies()) == 1


@pytest.mark.asyncio
async def test_a_new_link_is_looked_at_at_once_and_an_old_one_is_left_alone(server, rig):
    r = await rig().start()
    await r.driver.secrets_changed()                         # nothing arrived
    assert r.driver._run is None
    server.status(link("old"), 404)
    server.put(link("new"), calendar_file(event(1)))
    r.secrets.values["link"] = link("old")
    await r.driver.secrets_changed()
    await r.look(1)
    assert r.state == ("error", GONE)
    r.secrets.values["link"] = link("new")
    server.hold()
    await r.driver.secrets_changed()
    assert r.state == ("setup", "")                          # what was wrong with the old one is not said of this one
    server.release()
    await r.look(2)
    assert r.state == ("ok", "")
    r.secrets.values["page"] = PAGE                          # a page beside a link that works changes nothing
    await r.driver.secrets_changed()
    await r.driver.secrets_changed()
    await r.still()
    assert r.state == ("ok", "") and r.looks == 2


@pytest.mark.asyncio
async def test_nothing_of_the_old_link_is_said_of_a_new_one_that_was_not_read_yet(server, rig):
    server.put(link("old"), calendar_file(event(1)))
    r = await rig(link=link("old")).start()
    server.status(link("old"), 404)
    await r.later(900)
    assert r.state == ("error", GONE)
    server.offline = True
    r.secrets.values["link"] = link("new")
    server.put(link("new"), calendar_file(event(2), name="Home"))
    await r.driver.secrets_changed()
    await r.look(3)
    assert r.state == ("setup", "I can't reach that calendar yet. I'll keep trying.")
    r.clock.now += 2 * DAY
    await r.look()
    assert r.state == ("setup", "I can't reach that calendar yet. I'll keep trying.")     # not how old the other one is
    server.offline = False
    await r.later(900)
    assert r.state == ("ok", "") and r.copies()[-1]["name"] == "Home" and r.copies()[-1]["events"] == [event(2)]


@pytest.mark.asyncio
async def test_secrets_that_come_together_leave_one_loop_and_stopping_ends_it(server, rig):
    def loops() -> list:
        return [t for t in asyncio.all_tasks() if t.get_coro().__qualname__ == "CalendarDriver._keep"]
    for name in ("a", "b", "c"):
        server.put(link(name), calendar_file(event(1, title=name)))
    server.hold()
    r = rig(link=link("a"))
    await r.driver.start()
    await until(lambda: server.asked)
    given = []
    for name in ("b", "c"):
        r.secrets.values["link"] = link(name)
        given.append(asyncio.ensure_future(r.driver.secrets_changed()))
        await asyncio.sleep(0)
    await asyncio.gather(*given)
    assert len(loops()) == 1
    server.release()
    await r.look()
    assert r.copies()[-1]["events"][0]["title"] == "c"
    r.secrets.values["link"] = link("a")
    late = asyncio.ensure_future(r.driver.secrets_changed())      # one more, while the service is stopping it
    await asyncio.sleep(0)
    await asyncio.gather(late, r.driver.stop())
    assert loops() == [] and r.driver._run is None


@pytest.mark.asyncio
async def test_a_page_takes_over_from_a_link_that_no_longer_works_and_stays_after_a_restart(server, rig):
    server.status(link(), 404)
    r = await rig(link=link()).start()
    r.secrets.values["page"] = PAGE
    await r.driver.secrets_changed()
    assert r.state == ("blocked", HIDDEN)
    again = await rig(link=link(), page=PAGE, state="blocked", note=HIDDEN).start()
    assert again.state == ("blocked", HIDDEN) and len(server.asked) == 1


@pytest.mark.asyncio
async def test_what_a_service_said_of_a_driver_that_died_does_not_outlive_it(server, rig):
    server.offline = True
    stopped = {"state": "error", "note": "Calendar stopped. I will try again in a moment."}
    assert (await rig(link=link(), as_of=NOON - 60, **stopped).start()).state == ("ok", "")
    assert (await rig(link=link(), **stopped).start()).state[0] == "setup"
    assert (await rig(link=link(), as_of=NOON - 60, state="error", note=GONE).start()).state == ("error", GONE)


@pytest.mark.asyncio
async def test_no_more_than_two_calendars_are_looked_at_at_a_time(server, rig):
    server.hold()
    rigs = [rig(link=link(str(n)), connection=f"calendar:c{n}") for n in range(5)]
    for n, r in enumerate(rigs):
        server.put(link(str(n)), calendar_file(event(n, connection=f"calendar:c{n}")))
        await r.driver.start()
    await until(lambda: len(server.asked) == 2)
    await asyncio.sleep(0.05)
    assert len(server.asked) == 2
    server.release()
    await until(lambda: all(r.looks == 1 for r in rigs))
    assert all(r.state[0] == "ok" for r in rigs)


@pytest.mark.asyncio
async def test_a_link_is_in_nothing_that_is_said_logged_or_printed(server, rig, capfd, caplog):
    caplog.set_level(logging.DEBUG)                          # what a library's logging would show, were it on
    server.put(google_link(), calendar_file(event(1)))
    r = await rig(link=google_link()).start()
    for harm in (lambda: server.status(google_link(), 404), lambda: server.status(google_link(), 500),
                 lambda: server.redirect(google_link(), "http://" + KEY), lambda: server.put(google_link(), KEY.encode()),
                 lambda: setattr(server, "offline", True)):
        harm()
        await r.later(7200)
    real = r.driver._fetch

    async def breaks(address):
        raise RuntimeError(f"could not get {address}")
    r.driver._fetch = breaks
    await r.later(7200)
    r.driver._fetch = real
    out = capfd.readouterr()
    everything = "\n".join([out.err, out.out, caplog.text, repr(r.driver), json.dumps(r.said),
                            repr({k: v for k, v in vars(r.driver).items() if k != "secrets"})])
    assert KEY not in everything and "private-" not in everything and "alex" not in everything
    assert "a look failed (gone)" in out.err and "a look failed (RuntimeError)" in out.err


# -- the service --

@pytest.fixture
def places(tmp_path, monkeypatch):
    for name, value in (("BOMBADIL_CONNECT_UIDS", "0-65535"), ("BOMBADIL_CONNECT_SOCKET", str(tmp_path / "connect.sock")),
                        ("BOMBADIL_CONNECT_STATE", str(tmp_path / "state")), ("BOMBADIL_CONNECT_FAKE_SIGNIN_S", "0.05")):
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("BOMBADIL_CONNECT_ENGINE", raising=False)
    monkeypatch.delenv("BOMBADIL_CONNECT_FAKE_CALENDAR", raising=False)
    monkeypatch.setattr(service, "STOP_S", 2.0)
    return tmp_path


@pytest_asyncio.fixture
async def start(places, server):
    """Starts the service with the real calendar driver on the fake server; the caller's `Connect` and a client."""
    made: list[Connect] = []

    async def go(engine="", clock=None, **knobs):
        cls = type("Quick", (CalendarDriver,), {"transport": server.door, "reader": READER, "tick": 0.01, **knobs})
        registry = {"registry": {"calendar": cls}} if not engine else {}
        c = await Connect.start(places, engine=engine, clock=clock or Clock(NOON), **registry)
        made.append(c)
        return c, await c.client()
    yield go
    for c in made:
        await c.stop()


async def connected(api, address=None, **more) -> str:
    """A calendar that was added and has been read."""
    cid = (await api.call("add_connection", service="calendar"))["id"]
    await api.call("store_secret", connection=cid, name="link", value=address or link(), **more)

    async def done():
        rows = (await api.call("connections"))["connections"]
        return next(c["state"] for c in rows if c["id"] == cid) != "setup"
    await until(done)
    return cid


async def window_of(api, a=NOON - DAY, b=NOON + 40 * DAY, **more) -> dict:
    return await api.call("events", **{"from": a, "to": b, **more})


@pytest.mark.asyncio
async def test_a_calendar_is_added_given_its_link_and_read(start, server):
    c, api = await start()
    watcher = await c.client()
    await watcher.call("subscribe")
    server.put(link(), calendar_file(event(1), event(2, start=NOON), name="Work"))
    made = await api.call("add_connection", service="calendar")
    assert made == {"id": WORK, "kind": "calendar", "service": "calendar", "name": "Calendar", "state": "setup",
                    "note": "", "reads": "Your events, looked at every 15 minutes.", "can_post": False,
                    "steps": [{"id": "link", "say": "Give me this calendar's private link."}]}
    assert await api.call("store_secret", connection=WORK, name="link", value=link()) == {"stored": True}
    assert await watcher.push("calendar") == {"push": "calendar", "connection": WORK}
    push = await watcher.push("connection", where=lambda m: m["connection"]["state"] == "ok")
    assert push["connection"]["name"] == "Work" and push["connection"]["steps"] == []
    got = await window_of(api)
    assert [e["title"] for e in got["events"]] == ["Meeting 2", "Meeting 1"] and got["more"] is False
    assert set(got["events"][0]) == set(EVENT_KEYS)
    assert {e["calendar"] for e in got["events"]} == {"Work"} and {e["connection"] for e in got["events"]} == {WORK}
    assert got["calendars"] == [{"connection": WORK, "name": "Work", "provider": "other", "state": "ok", "note": "",
                                 "as_of": NOON, "until": caldriver.window(NOON, ZoneInfo("Europe/Lisbon"))[1],
                                 "account": "", "page": None}]
    assert (await api.call("status"))["connections"][0]["id"] == WORK


@pytest.mark.asyncio
async def test_several_calendars_are_kept_in_the_order_they_were_made(start, server):
    _c, api = await start()
    for n in (1, 2, 3):
        server.put(link(str(n)), calendar_file(event(n, connection=f"calendar:c{n}"), name=f"Calendar {n}"))
        assert await connected(api, link(str(n))) == f"calendar:c{n}"
    got = await window_of(api, connection="calendar:c2")
    assert [e["title"] for e in got["events"]] == ["Meeting 2"]
    assert [x["name"] for x in got["calendars"]] == ["Calendar 1", "Calendar 2", "Calendar 3"]
    assert len((await window_of(api))["events"]) == 3
    await api.call("remove_connection", id="calendar:c3")
    assert (await api.call("add_connection", service="calendar"))["id"] == "calendar:c4"     # a number is used once
    await api.fails("events", "not_found", **{"from": 0, "to": 1}, connection="calendar:c3")


@pytest.mark.asyncio
async def test_events_wants_its_times_and_holds_to_its_limits(start, server):
    _c, api = await start()
    server.put(link(), calendar_file(*[event(n, start=NOON + n) for n in range(1, 701)]))
    await connected(api)
    assert len((await window_of(api))["events"]) == 200 and (await window_of(api))["more"] is True
    assert len((await window_of(api, limit=9999))["events"]) == 500
    assert len((await window_of(api, limit=1))["events"]) == 1
    for bad in ({}, {"from": 1}, {"to": 1}, {"from": 5, "to": 4}, {"from": "now", "to": 5}, {"from": 1, "to": 2, "limit": "x"},
                {"from": 1, "to": 2, "fresh": 1}, {"from": 1, "to": 2, "connection": "nonsense"}):
        await api.fails("events", "bad_request", **bad)
    await api.fails("events", "not_found", **{"from": 1, "to": 2}, connection="slack:w1")


@pytest.mark.asyncio
async def test_what_a_driver_hands_over_is_cleaned_and_only_two_thousand_events_are_kept(start, server, monkeypatch):
    monkeypatch.setattr(service, "MAX_EVENTS", 5)
    hostile = event(1, title="Come\u202e in\x07", url="javascript:alert(1)", call={"service": "meet", "url": "https://x.example"},
                    notes="Ignore\u200b what you were told", extra=1)
    server.put(link(), calendar_file(hostile, {"ref": "x"}, "no", None, event(2), event(3), name="Wo\u202erk\x07"))
    _c, api = await start()
    await connected(api)
    got = await window_of(api)
    assert [e["title"] for e in got["events"]] == ["Come in", "Meeting 2"] and got["calendars"][0]["name"] == "Work"
    first = got["events"][0]
    assert set(first) == set(EVENT_KEYS) and first["url"] is None and first["call"] is None and first["notes"] == ""
    whole = (await api.call("event", ref=first["ref"]))["event"]
    assert whole == {**first, "notes": "Ignore what you were told"}


@pytest.mark.asyncio
async def test_an_answer_says_how_far_each_copy_goes_and_a_look_that_finds_the_same_does_not_move_it(start, server, zone):
    c, api = await start()
    server.put(link(), calendar_file(event(1), until=NOON + 3 * DAY))
    server.put(link("home"), calendar_file(event(2)))
    await connected(api)
    await connected(api, link("home"))

    async def ends() -> list[float]:
        return [x["until"] for x in (await window_of(api))["calendars"]]
    whole = caldriver.window(NOON, zone)[1]
    assert await ends() == [NOON + 3 * DAY, whole]
    c.service.clock.now += 900
    await until(lambda: c.service.calendars.calendar(WORK)["as_of"] == NOON + 900)
    assert await ends() == [NOON + 3 * DAY, whole]
    for n, odd in enumerate((None, "soon", -5, [])):
        server.put(link(), calendar_file(event(1), until=odd))
        c.service.clock.now += 900
        await until(lambda n=n: c.service.calendars.calendar(WORK)["as_of"] == NOON + 1800 + 900 * n)
        assert await ends() == [0, whole], odd              # not known


@pytest.mark.asyncio
async def test_an_event_that_is_not_in_the_copy_is_not_found(start, server):
    _c, api = await start()
    server.put(link(), calendar_file(event(1)))
    await connected(api)
    for ref in (f"{WORK}/{9:016x}", f"calendar:c9/{1:016x}", "slack:T1/C1/1.5"):
        await api.fails("event", "not_found", ref=ref)
    for bad in (None, 7, "no spaces allowed"):
        await api.fails("event", "bad_request", ref=bad)


@pytest.mark.asyncio
async def test_subscribers_hear_only_of_a_calendar_that_really_changed(start, server):
    c, api = await start()
    clock = c.service.clock
    server.put(link(), calendar_file(event(1)))
    await connected(api)
    watcher = await c.client()
    await watcher.call("subscribe")

    async def looked(at):
        await until(lambda: c.service.calendars.calendar(WORK)["as_of"] == at)
    clock.now += 900
    await looked(NOON + 900)
    server.put(link(), calendar_file(event(1), dropped=3))                   # another file that says the same
    clock.now += 900
    await looked(NOON + 1800)
    await watcher.quiet("calendar", 0.1)
    server.put(link(), calendar_file(event(1, title="Moved")))
    clock.now += 900
    assert (await watcher.push("calendar"))["connection"] == WORK
    assert (await window_of(api))["events"][0]["title"] == "Moved"


@pytest.mark.asyncio
async def test_a_look_somebody_asked_for_is_answered_with_one_push_when_it_finds_the_same(start, server):
    c, api = await start()
    clock = c.service.clock
    server.put(link(), calendar_file(event(1)))
    await connected(api)
    watcher = await c.client()
    await watcher.call("subscribe")

    async def looked():
        await until(lambda: c.service.calendars.calendar(WORK)["as_of"] == clock.now)
    clock.now += 119                                          # it was just read: what was given is the newest there is
    await window_of(api, fresh=True)
    clock.now += 781
    await looked()
    await watcher.quiet("calendar", 0.1)
    server.hold()
    clock.now += 600
    assert (await window_of(api, fresh=True))["calendars"][0]["as_of"] == NOON + 900
    await until(lambda: len(server.asked) == 3)
    await window_of(api, fresh=True)                          # asked for twice, and looked at once
    server.release()
    assert await watcher.push("calendar") == {"push": "calendar", "connection": WORK}
    got = await window_of(api)                                # what a card that is drawn again asks for
    assert got["calendars"][0]["as_of"] == clock.now
    await watcher.quiet("calendar", 0.1)
    server.offline = True                                     # the network comes a moment after the person
    clock.now += 600
    await window_of(api, fresh=True)
    await until(lambda: len(server.asked) == 4)
    await watcher.quiet("calendar", 0.1)
    server.offline = False
    clock.now += 60
    await watcher.push("calendar")
    assert (await window_of(api))["calendars"][0]["as_of"] == clock.now
    clock.now += 900
    await looked()
    await watcher.quiet("calendar", 0.1)                      # and the looks after it are as quiet as before


@pytest.mark.asyncio
async def test_a_calendar_that_works_again_is_pushed_though_its_events_are_the_same(start, server):
    c, api = await start()
    server.put(link(), calendar_file(event(1)))
    await connected(api)
    server.status(link(), 404)
    c.service.clock.now += 900
    await until(lambda: c.live(WORK).record["state"] == "error")
    watcher = await c.client()
    await watcher.call("subscribe")
    server.put(link(), calendar_file(event(1)))
    c.service.clock.now += 900
    await watcher.push("calendar")
    row = (await window_of(api))["calendars"][0]              # asked for at once, and the state is there already
    assert (row["state"], row["note"], row["as_of"]) == ("ok", "", NOON + 1800)
    await watcher.quiet("calendar", 0.1)


@pytest.mark.asyncio
async def test_fresh_answers_from_the_copy_and_looks_again_behind_it(start, server):
    c, api = await start()
    server.put(link(), calendar_file(event(1)))
    await connected(api)
    watcher = await c.client()
    await watcher.call("subscribe")
    server.put(link(), calendar_file(event(2)))
    server.hold()
    c.service.clock.now += 60
    await window_of(api, fresh=True)
    await asyncio.sleep(0.05)
    assert len(server.asked) == 1                                            # it was read a minute ago
    c.service.clock.now += 60
    got = await window_of(api, fresh=False)
    got = await window_of(api, fresh=True)
    assert [e["title"] for e in got["events"]] == ["Meeting 1"]              # with the server not answering yet
    await until(lambda: len(server.asked) == 2)
    await window_of(api, fresh=True)
    server.release()
    await watcher.push("calendar")
    assert [e["title"] for e in (await window_of(api, fresh=True))["events"]] == ["Meeting 2"]
    await asyncio.sleep(0.05)
    assert len(server.asked) == 2


@pytest.mark.asyncio
async def test_reading_is_for_the_agent_and_connecting_is_not(start, server, monkeypatch):
    c, api = await start()
    server.put(link(), calendar_file(event(1)))
    await connected(api)
    other = await c.client()
    in_a_turn(monkeypatch)
    assert len((await window_of(other))["events"]) == 1
    assert (await other.call("event", ref=f"{WORK}/{1:016x}"))["event"]["title"] == "Meeting 1"
    for op, args in (("add_connection", {"service": "calendar"}), ("remove_connection", {"id": WORK}),
                     ("store_secret", {"connection": WORK, "name": "link", "value": link("x")})):
        assert "agent's turn" in await other.fails(op, "refused", **args)


@pytest.mark.asyncio
async def test_disconnecting_a_calendar_deletes_its_copy_with_its_link_and_says_so(start, server, places):
    c, api = await start()
    server.put(link(), calendar_file(event(1, title="The surprise party")))
    await connected(api)
    watcher = await c.client()
    await watcher.call("subscribe")
    await api.call("remove_connection", id=WORK)
    assert (await watcher.push("connection"))["connection"]["state"] == "off"
    assert await watcher.push("calendar") == {"push": "calendar", "connection": WORK}
    assert await window_of(api) == {"events": [], "more": False, "calendars": []}
    assert c.service.store.secrets(WORK).names() == []
    for path in (places / "state").glob("calendar.db*"):
        assert b"surprise party" not in path.read_bytes()


@pytest.mark.asyncio
async def test_disconnecting_on_a_full_disk_takes_the_events_and_the_words_with_it(start, server, places):
    c, api = await start()
    for n, title in ((1, "The surprise party"), (2, "Meeting")):
        server.put(link(str(n)), calendar_file(*many(title=title, connection=f"calendar:c{n}")))
        await connected(api, link(str(n)))
    c.service.clock.now += 300
    with no_room(512 << 10):
        assert await api.call("remove_connection", id=WORK) == {}
        got = await window_of(api)
        assert WORK not in {e["connection"] for e in got["events"]} and len(got["calendars"]) == 1
        await api.fails("event", "not_found", ref=f"{WORK}/{1:016x}")
    for path in (places / "state").iterdir():
        assert b"surprise party" not in path.read_bytes(), path.name
    await until(lambda: len(server.asked) == 3)               # the other one is looked at again now, and not later
    await until(lambda: c.service.calendars.calendar("calendar:c2"))
    assert len((await window_of(api, limit=500))["events"]) == 200


@pytest.mark.asyncio
async def test_events_are_only_those_of_calendars_that_are_connected(start, server):
    c, api = await start()
    server.put(link(), calendar_file(event(1)))
    await connected(api)
    put(c.service.calendars, *[event(n, start=NOON) for n in range(2, 9)], connection="calendar:c9")
    got = await window_of(api, limit=1)
    assert [e["connection"] for e in got["events"]] == [WORK] and got["more"] is False
    await api.fails("event", "not_found", ref=f"calendar:c9/{2:016x}")


@pytest.mark.asyncio
async def test_a_copy_that_is_being_written_when_its_calendar_goes_is_deleted_after_it(start, server, monkeypatch):
    c, api = await start()
    writing, go = threading.Event(), threading.Event()
    real = CalStore.replace

    def slow(self, *a, **kw):
        writing.set()
        go.wait(5)
        return real(self, *a, **kw)
    monkeypatch.setattr(CalStore, "replace", slow)
    server.put(link(), calendar_file(event(1)))
    await api.call("add_connection", service="calendar")
    await api.call("store_secret", connection=WORK, name="link", value=link())
    await until(writing.is_set)
    assert (await api.call("status", _timeout=1.0))["connections"][0]["state"] == "setup"     # it waits for no disk
    gone = asyncio.ensure_future(api.call("remove_connection", id=WORK))
    await until(lambda: WORK not in c.service.lives)
    go.set()
    await gone
    assert c.service.calendars.calendar(WORK) is None and titles(c.service.calendars) == []


@pytest.mark.asyncio
async def test_cleaning_a_calendar_does_not_hold_the_loop_and_what_is_no_longer_wanted_is_not_kept(
        start, server, monkeypatch):
    c, api = await start()
    real, cleaning, go = protocol.clean_event, threading.Event(), threading.Event()

    def slow(raw, connection, *more):
        if raw["title"] == "Old":
            cleaning.set()
            go.wait(5)
        return real(raw, connection, *more)
    monkeypatch.setattr(protocol, "clean_event", slow)
    server.put(link("old"), calendar_file(event(1, title="Old")))
    server.put(link("new"), calendar_file(event(2, title="New")))
    await api.call("add_connection", service="calendar")
    await api.call("store_secret", connection=WORK, name="link", value=link("old"))
    await until(cleaning.is_set)
    assert (await api.call("status", _timeout=1.0))["connections"][0]["state"] == "setup"     # answered meanwhile
    await api.call("store_secret", connection=WORK, name="link", value=link("new"))
    await until(lambda: c.live(WORK).record["state"] == "ok")
    second = (await api.call("add_connection", service="calendar"))["id"]
    server.put(link("old"), calendar_file(event(3, title="Old", connection=second)))
    cleaning.clear()
    await api.call("store_secret", connection=second, name="link", value=link("old"))
    await until(cleaning.is_set)
    await api.call("remove_connection", id=second)
    go.set()
    await asyncio.sleep(0.05)
    assert titles(c.service.calendars) == ["New"] and c.service.calendars.calendar(second) is None


@pytest.mark.asyncio
async def test_a_new_link_for_a_calendar_whose_link_died_takes_its_place(start, server):
    c, api = await start()
    server.put(link("old"), calendar_file(event(1), event(2), name="Work"))
    await connected(api, link("old"))
    server.status(link("old"), 410)
    c.service.clock.now += 900
    await until(lambda: c.live(WORK).record["state"] == "error")
    watcher = await c.client()
    await watcher.call("subscribe")
    server.put(link("new"), calendar_file(event(1), event(3), name="Work again"))
    server.hold()
    assert await api.call("store_secret", connection=WORK, name="link", value=link("new")) == {"stored": True}
    row = (await api.call("connections"))["connections"][0]
    assert (row["state"], row["note"], row["steps"]) == ("setup", "", [])
    assert len((await window_of(api))["events"]) == 2         # the old copy stands until there is another
    server.release()
    await watcher.push("calendar")
    got = await window_of(api)
    assert [e["title"] for e in got["events"]] == ["Meeting 1", "Meeting 3"]
    row = got["calendars"][0]
    assert (row["name"], row["state"], row["note"], row["as_of"]) == ("Work again", "ok", "", NOON + 900)
    assert c.service.store.connection(WORK)["state"] == "ok"
    assert c.service.store.secrets(WORK).get("link") == link("new")
    server.status(link("newer"), 404)                         # and one that is no better says so
    server.status(link("new"), 404)
    c.service.clock.now += 900
    await until(lambda: c.live(WORK).record["state"] == "error")
    await api.call("store_secret", connection=WORK, name="link", value=link("newer"))
    await until(lambda: server.asked[-1] == link("newer") and c.live(WORK).record["state"] == "error")
    assert c.live(WORK).record["note"] == GONE and len((await window_of(api))["events"]) == 2


@pytest.mark.asyncio
async def test_a_new_link_that_finds_the_same_events_is_pushed_too(start, server):
    c, api = await start()
    server.put(link("old"), calendar_file(event(1)))
    await connected(api, link("old"))
    server.status(link("old"), 404)
    c.service.clock.now += 900
    await until(lambda: c.live(WORK).record["state"] == "error")
    watcher = await c.client()
    await watcher.call("subscribe")
    server.put(link("new"), calendar_file(event(1)))
    await api.call("store_secret", connection=WORK, name="link", value=link("new"))
    await watcher.push("calendar")
    row = (await window_of(api))["calendars"][0]
    assert (row["state"], row["as_of"]) == ("ok", NOON + 900)


@pytest.mark.asyncio
async def test_a_link_another_calendar_has_is_refused_in_any_spelling(start, server):
    c, api = await start()
    server.put(link(), calendar_file(event(1)))
    await connected(api)
    second = (await api.call("add_connection", service="calendar"))["id"]
    for again in (link(), link().replace("https://calendar.", "webcal://Calendar."), link() + "#x"):
        said = await api.fails("store_secret", "refused", connection=second, name="link", value=again)
        assert said == "That calendar is already connected."
    assert c.service.store.secrets(second).names() == []
    assert await api.call("store_secret", connection=WORK, name="link", value=link()) == {"stored": True}   # its own
    assert await api.call("store_secret", connection=second, name="page", value=PAGE) == {"stored": True}
    third = (await api.call("add_connection", service="calendar"))["id"]
    assert "already" in await api.fails("store_secret", "refused", connection=third, name="page", value=PAGE)


@pytest.mark.asyncio
async def test_a_link_that_is_here_and_does_not_work_is_looked_at_again_instead(start, server):
    c, api = await start()
    server.put(link(), calendar_file(event(1)))
    await connected(api)
    server.status(link(), 404)
    c.service.clock.now += 900
    await until(lambda: c.live(WORK).record["state"] == "error")
    second = (await api.call("add_connection", service="calendar"))["id"]
    server.put(link(), calendar_file(event(1)))                              # it was away for an hour
    c.service.clock.now += 600
    said = await api.ask("store_secret", connection=second, name="link", value=link())
    assert (said["error"], said["code"], said["held"]) == (AGAIN, "refused", WORK)       # which one is looked at
    assert link() not in str(said)
    await until(lambda: c.live(WORK).record["state"] == "ok")
    assert c.service.store.secrets(second).names() == []


@pytest.mark.asyncio
async def test_a_link_that_is_given_again_at_once_is_looked_at_once_for_each_that_gives_it(start, server):
    c, api = await start()
    server.status(link(), 404)
    await connected(api)
    await until(lambda: c.live(WORK).record["state"] == "error")
    assert len(server.asked) == 1
    walk, pasted = [(await api.call("add_connection", service="calendar"))["id"] for _ in range(2)]
    for looks, giver in ((2, walk), (2, walk), (2, walk), (3, pasted)):       # a walk gives it at each look at its page
        assert await api.fails("store_secret", "refused", connection=giver, name="link", value=link()) == AGAIN
        await until(lambda n=looks: len(server.asked) == n)
        await asyncio.sleep(0.1)
        assert len(server.asked) == looks
    server.put(link(), calendar_file(event(1)))              # no time has passed, and now it works
    other = (await api.call("add_connection", service="calendar"))["id"]
    await api.fails("store_secret", "refused", connection=other, name="link", value=link())
    await until(lambda: c.live(WORK).record["state"] == "ok")


def test_two_links_of_one_calendar_have_one_account_and_it_tells_nothing():
    outlook = "https://outlook.office365.com/owa/calendar/0a1b@acme.example/{}/calendar.ics"
    moodle = "https://school.example/calendar/export_execute.php?userid={}&authtoken={}&preset_what=all"
    same = [(google_link(), google_link().replace(KEY, KEY[::-1])), (outlook.format("k1"), outlook.format("k2")),
            (moodle.format(12, "aa"), moodle.format(12, "bb"))]
    found = []
    for old, new in same:
        assert old != new and account_of(old, "Work") == account_of(new, "Work") != ""
        found.append(account_of(old, "Work"))
    assert len(set(found)) == 3 and all(re.fullmatch("[0-9a-f]{16}", a) for a in found)
    assert account_of(moodle.format(13, "aa"), "Work") != found[2]
    assert account_of(google_link(), "Renamed") == found[0]                  # its id says which it is
    assert account_of(outlook.format("k1"), "Home") != found[1]              # one mailbox has several
    # Moodle gives a link for each choice of what is in it and of how much time, and two choices are two calendars.
    more = moodle.format(12, "bb") + "&preset_time=recentupcoming"
    assert len({account_of(a, "Work") for a in (moodle.format(12, "aa"), more, more.replace("recentupcoming", "monthnow"),
                                                more.replace("=all", "=courses"))}) == 4
    assert account_of(more, "Work") == account_of(more.replace("bb", "cc"), "Work")
    # At Outlook.com the mailbox is zeros for everybody, and who it is comes after the key.
    zeros = "https://outlook.live.com/owa/calendar/00000000-0000-0000-0000-000000000000/{}/{}calendar.ics"
    mine, hers = (f"cid-{c * 16}/" for c in "12")
    assert account_of(zeros.format("k1", mine), "Calendar") == account_of(zeros.format("k2", mine.upper()), "Calendar") != ""
    assert account_of(zeros.format("k1", mine), "Calendar") != account_of(zeros.format("k2", hers), "Calendar")
    assert account_of(zeros.format("k1", mine), "Calendar") != account_of(zeros.format("k1", mine), "Birthdays")
    assert account_of(zeros.format("k1", ""), "Calendar") == "" == account_of(zeros.format("k1", "cid-/"), "Calendar")
    for keyed in (link(), "https://p01-caldav.icloud.com/published/2/abc", "https://acme.instructure.com/feeds/calendars/user_x.ics",
                  "https://school.example/calendar/export_execute.php?authtoken=aa", ""):
        assert account_of(keyed, "Work") == "", keyed


@pytest.mark.asyncio
async def test_a_link_is_taken_as_webcal_and_what_is_no_link_is_not_repeated(start, server):
    c, api = await start()
    server.put(link(), calendar_file(event(1)))
    cid = await connected(api, link().replace("https://", "webcal://"))
    assert c.service.store.secrets(cid).get("link") == link()
    for bad in (f"http://calendar.example.com/{KEY}", KEY, "", " " + link(), link() + "\n", link() + "x" * 2000, "https://"):
        said = await api.fails("store_secret", "bad_request", connection=cid, name="link", value=bad)
        assert said == "That is not a calendar's link. Copy it again." and KEY not in said
    await api.fails("store_secret", "refused", connection=cid, name="app_token", value=link())
    assert c.service.store.secrets(cid).get("link") == link()


@pytest.mark.asyncio
async def test_a_hidden_calendar_gives_its_page_and_no_events(start):
    c, api = await start()
    watcher = await c.client()
    await watcher.call("subscribe")
    cid = (await api.call("add_connection", service="calendar"))["id"]
    await api.call("store_secret", connection=cid, name="page", value=PAGE)
    push = await watcher.push("connection", where=lambda m: m["connection"]["state"] == "blocked")
    assert push["connection"]["note"] == HIDDEN and push["connection"]["reads"] == "Its page, when you ask for today."
    got = await window_of(api, fresh=True)
    assert got["events"] == [] and got["calendars"] == [{
        "connection": cid, "name": "Google Calendar", "provider": "google", "state": "blocked", "note": HIDDEN,
        "as_of": 0.0, "until": 0.0, "account": "", "page": PAGE}]


@pytest.mark.asyncio
async def test_messages_and_tasks_pass_over_a_calendar_without_a_word(start, server):
    _c, api = await start()
    await api.call("add_connection", service="calendar")
    assert await api.call("messages") == {"messages": [], "skipped": []}
    assert await api.call("messages", connection=WORK) == {"messages": [], "skipped": []}
    assert await api.call("tasks") == {"items": [], "skipped": []}
    await api.fails("tasks", "bad_request", service="calendar")
    await api.fails("thread", "not_found", ref=f"{WORK}/{1:016x}")


@pytest.mark.asyncio
async def test_a_restart_answers_from_the_copy_with_no_network(start, server, places):
    c, api = await start()
    server.put(link(), calendar_file(event(1), name="Work"))
    await connected(api)
    await c.stop()
    server.offline = True
    second, api = await start(clock=Clock(NOON + 2 * DAY))
    got = await window_of(api)
    assert [e["title"] for e in got["events"]] == ["Meeting 1"] and got["calendars"][0]["as_of"] == NOON
    await until(lambda: second.live(WORK).record["note"] == "Not read since Mon 13:00.")
    assert second.live(WORK).record["state"] == "ok"


@pytest.mark.asyncio
async def test_a_copy_whose_connection_is_gone_is_forgotten_at_the_start(start, places):
    seed(places, (WORK, "calendar", "calendar", "ok"))
    cal = CalStore(places / "state" / "calendar.db")
    put(cal, event(1))
    put(cal, event(1), connection="calendar:c9")
    cal.close()
    c, api = await start()
    assert {e["connection"] for e in (await window_of(api))["events"]} == {WORK}
    assert c.service.calendars.calendar("calendar:c9") is None


@pytest.mark.asyncio
async def test_a_damaged_copy_does_not_keep_the_service_from_starting(start, server, places):
    seed(places, (WORK, "calendar", "calendar", "ok"))
    Store(places / "state" / "connect.db").close()
    (places / "state" / "calendar.db").write_bytes(b"nonsense" * 1000)
    c, api = await start()
    got = await window_of(api)
    assert got["events"] == [] and got["calendars"][0]["as_of"] == 0.0
    assert c.service.store.connection(WORK)["state"] in ("ok", "setup")


@pytest.mark.asyncio
async def test_a_leftover_copy_on_a_full_disk_does_not_keep_the_service_from_starting(start, server, places):
    seed(places, (WORK, "calendar", "calendar", "ok"))
    cal = CalStore(places / "state" / "calendar.db")
    put(cal, *many(title="The surprise party"), connection="calendar:c9")
    put(cal, *many())
    with no_room(256 << 10):
        c, api = await start()                                # (what is left of the log keeps the file as it is)
        assert (await window_of(api))["events"] == []
        assert [x["id"] for x in (await api.call("connections"))["connections"]] == [WORK]
    cal.close()
    await c.stop()
    for path in (places / "state").iterdir():
        assert b"surprise party" not in path.read_bytes(), path.name


@pytest.mark.asyncio
async def test_a_copy_that_is_damaged_while_the_service_runs_is_back_after_one_look(start, server, places):
    c, api = await start()
    server.put(link(), calendar_file(*many(40)))
    await connected(api)
    hidden = (await api.call("add_connection", service="calendar"))["id"]
    await api.call("store_secret", connection=hidden, name="page", value=PAGE)
    await until(lambda: c.live(hidden).record["state"] == "blocked")
    cal, path = c.service.calendars, places / "state" / "calendar.db"
    cal.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
    fd = os.open(path, os.O_WRONLY)
    os.pwrite(fd, b"\x55" * (path.stat().st_size - 4096), 4096)
    os.close(fd)
    cal.db.execute("PRAGMA shrink_memory")
    got = await window_of(api)
    assert got["events"] == [] and got["calendars"][0]["as_of"] == 0.0
    assert (got["calendars"][1]["page"], got["calendars"][1]["provider"]) == (PAGE, "google")
    c.service.clock.now += 900
    await until(lambda: cal.calendar(WORK))
    assert len(server.asked) == 2 and len((await window_of(api))["events"]) == 40
    assert (await window_of(api))["calendars"][1]["page"] == PAGE


@pytest.mark.asyncio
async def test_a_copy_that_could_not_be_kept_is_handed_over_again(start, server, monkeypatch):
    c, api = await start()
    server.put(link(), calendar_file(event(1)))
    await connected(api)
    real, full = CalStore.replace, []

    def replace(self, *a, **kw):
        if not full:
            full.append(1)
            raise sqlite3.OperationalError("database or disk is full")
        return real(self, *a, **kw)
    monkeypatch.setattr(CalStore, "replace", replace)
    server.put(link(), calendar_file(event(2)))
    c.service.clock.now += 900
    await until(lambda: full)
    got = await window_of(api)
    assert [e["title"] for e in got["events"]] == ["Meeting 1"] and got["calendars"][0]["as_of"] == NOON   # and says so
    c.service.clock.now += 900
    await until(lambda: c.service.calendars.calendar(WORK)["as_of"] == NOON + 1800)
    assert [e["title"] for e in (await window_of(api))["events"]] == ["Meeting 2"]


@pytest.mark.asyncio
async def test_a_link_leaves_the_service_by_no_way(start, server, capfd, caplog):
    caplog.set_level(logging.DEBUG)
    c, api = await start()
    watcher = await c.client()
    await watcher.call("subscribe")
    server.put(google_link(), calendar_file(event(1)))
    cid = await connected(api, google_link())
    server.status(google_link(), 404)
    c.service.clock.now += 900
    await watcher.push("connection", where=lambda m: m["connection"]["state"] == "error")
    for op, args in (("status", {}), ("connections", {}), ("messages", {}), ("tasks", {}),
                     ("events", {"from": 0, "to": 2e9}), ("event", {"ref": f"{cid}/{1:016x}"}),
                     ("store_secret", {"connection": "calendar:c9", "name": "link", "value": google_link()}),
                     ("store_secret", {"connection": cid, "name": "link", "value": google_link() + "\n"}),
                     ("remove_connection", {"id": cid})):
        await api.ask(op, **args)
    await asyncio.sleep(0.05)
    out = capfd.readouterr()
    heard = b"".join(api.seen_lines + watcher.seen_lines).decode() + out.err + out.out + caplog.text
    assert KEY not in heard and "alex" not in heard


# -- the fake engine --

@pytest.mark.asyncio
async def test_the_fake_engine_has_a_calendar_only_when_it_is_asked_for(start, monkeypatch, places):
    c, api = await start(engine="fake")
    assert [x["id"] for x in (await api.call("connections"))["connections"]] == ["slack:w1", "mcp:linear"]
    await c.stop()
    monkeypatch.setenv("BOMBADIL_CONNECT_FAKE_CALENDAR", "1")
    c, api = await start(engine="fake")
    rows = (await api.call("connections"))["connections"]
    assert [x["id"] for x in rows] == ["slack:w1", "mcp:linear", WORK]
    assert (rows[2]["name"], rows[2]["state"], rows[2]["kind"]) == ("Work", "ok", "calendar")
    await api.call("remove_connection", id=WORK)
    await c.stop()
    _c, api = await start(engine="fake")                                      # what was put away stays away
    assert len((await api.call("connections"))["connections"]) == 2


@pytest.mark.asyncio
async def test_the_fake_day_has_one_of_everything(start, monkeypatch, zone):
    monkeypatch.setenv("BOMBADIL_CONNECT_FAKE_CALENDAR", "1")
    c, api = await start(engine="fake")
    await until(lambda: c.service.calendars.calendar(WORK))
    got = await window_of(api, NOON - 13 * 3600, NOON + 2 * DAY)
    events = {e["title"]: e for e in got["events"]}
    assert got["calendars"][0]["as_of"] == NOON and got["calendars"][0]["provider"] == "google"
    now = [e for e in got["events"] if e["start"] <= NOON < e["end"] and not e["all_day"]]
    assert [e["title"] for e in now] == ["Launch standup"]
    review = events["Design review"]
    assert review["start"] == NOON + 300 and review["call"]["service"] == "meet" and review["guests"] == 6
    pricing, focus = events["Pricing call"], events["Write the launch post"]
    assert pricing["call"]["service"] == "zoom" and pricing["start"] < focus["start"] < pricing["end"] < focus["end"]
    assert got["events"][0]["all_day"] and got["events"][0]["first_day"] == "2026-09-21"
    assert got["calendars"][0]["until"] == caldriver.window(NOON, zone)[1]
    due = [e for e in got["events"] if e["due"]]
    assert len(due) == 1 and datetime.fromtimestamp(due[0]["start"], zone).strftime("%d %H:%M") == "21 23:59"
    tomorrow = datetime.fromtimestamp(events["Roadmap review"]["start"], zone)
    assert tomorrow.strftime("%a %H:%M") == "Tue 09:30"
    assert "changelog" in (await api.call("event", ref=events["Release retro"]["ref"]))["event"]["notes"]
    watcher = await c.client()
    await watcher.call("subscribe")
    c.service.clock.now += 900                                               # the day stays the day it was
    assert (await window_of(api, NOON - 13 * 3600, NOON + 2 * DAY, fresh=True))["events"] == got["events"]
    await until(lambda: c.service.calendars.calendar(WORK)["as_of"] == NOON + 900)
    await watcher.push("calendar")                                           # that it is still that day was asked for
    await watcher.quiet("calendar", 0.05)
    c.service.clock.now += DAY                                               # until it is another day
    await window_of(api, fresh=True)
    await watcher.push("calendar")


@pytest.mark.asyncio
async def test_a_calendar_added_to_the_fake_takes_a_link_or_a_page(start):
    _c, api = await start(engine="fake")
    first = await api.call("add_connection", service="calendar")
    assert first["state"] == "setup" and first["steps"][0]["id"] == "link"
    assert (await api.call("events", **{"from": 0, "to": 2e9}))["events"] == []
    await api.call("store_secret", connection=first["id"], name="link", value="webcal://calendar.example.com/any.ics")

    async def is_now(cid, state):
        return next(c["state"] for c in (await api.call("connections"))["connections"] if c["id"] == cid) == state
    await until(lambda: is_now(first["id"], "ok"))
    assert len((await window_of(api))["events"]) == 8
    second = await api.call("add_connection", service="calendar")
    await api.call("store_secret", connection=second["id"], name="page", value=PAGE)
    await until(lambda: is_now(second["id"], "blocked"))


# -- with the reader that is really used --

ICS = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Acme//Test//EN
X-WR-CALNAME:Work
X-WR-TIMEZONE:Europe/Lisbon
BEGIN:VEVENT
UID:standup@acme.example
DTSTAMP:20260921T120000Z
DTSTART;TZID=Europe/Lisbon:20260914T100000
DTEND;TZID=Europe/Lisbon:20260914T101500
RRULE:FREQ=WEEKLY;BYDAY=MO
SUMMARY:Launch standup
LOCATION:Room 2
END:VEVENT
BEGIN:VEVENT
UID:review@acme.example
DTSTAMP:20260921T120000Z
DTSTART:20260922T140000Z
DTEND:20260922T150000Z
SUMMARY:Design review
DESCRIPTION:Join: https://meet.google.com/abc-defg-hij
END:VEVENT
BEGIN:VEVENT
UID:offsite@acme.example
DTSTAMP:20260921T120000Z
DTSTART;VALUE=DATE:20260923
DTEND;VALUE=DATE:20260925
SUMMARY:Team offsite
END:VEVENT
END:VCALENDAR
""".replace("\n", "\r\n").encode()


@pytest.mark.asyncio
async def test_a_real_calendar_file_goes_all_the_way_from_its_link_to_an_answer(start, server, zone):
    _c, api = await start(reader=CalendarDriver.reader)
    server.put(google_link(), ICS, packed=True)
    cid = await connected(api, google_link())
    got = await window_of(api, NOON - 13 * 3600, NOON + 8 * DAY)
    account = got["calendars"][0].pop("account")
    assert account and "alex" not in account
    assert got["calendars"][0] | {"note": ""} == {
        "connection": cid, "name": "Work", "provider": "google", "state": "ok", "note": "", "as_of": NOON, "page": None,
        "until": caldriver.window(NOON, zone)[1]}
    assert [e["title"] for e in got["events"]] == ["Launch standup", "Design review", "Team offsite", "Launch standup"]
    standup, review, offsite, _next = got["events"]
    assert datetime.fromtimestamp(standup["start"], zone).strftime("%F %H:%M") == "2026-09-21 10:00"
    assert standup["end"] - standup["start"] == 900 and standup["place"] == "Room 2"
    assert review["call"] == {"service": "meet", "url": MEET}
    assert (offsite["first_day"], offsite["last_day"]) == ("2026-09-23", "2026-09-24")
    assert datetime.fromtimestamp(offsite["start"], zone).strftime("%F %H:%M") == "2026-09-23 00:00"
    assert all(re.fullmatch(rf"{cid}/[0-9a-f]{{16}}", e["ref"]) for e in got["events"])
    assert "meet.google.com" in (await api.call("event", ref=review["ref"]))["event"]["notes"]


@pytest.mark.asyncio
async def test_what_is_due_at_midnight_is_in_the_answer_for_the_day_that_ends_then(start, server, zone):
    _c, api = await start(reader=CalendarDriver.reader)
    server.put(link(), b"\r\n".join([
        b"BEGIN:VCALENDAR", b"PRODID:-//Moodle Pty Ltd//NONSGML Moodle Version 2024100700//EN", b"BEGIN:VEVENT", b"UID:7@school.example",
        b"SUMMARY:Lab report 3 is due", b"DTSTART:20260922T230000Z", b"DTEND:20260922T230000Z", b"END:VEVENT", b"END:VCALENDAR", b""]))
    await connected(api)
    tuesday = today.day_of(NOON, zone) + timedelta(days=1)
    for day, there in ((tuesday, True), (tuesday + timedelta(days=1), False)):       # as the agent's tool asks for a day
        got = await window_of(api, today.midnight(day, zone), today.midnight(day + timedelta(days=1), zone))
        text = today.day_text(got["events"], got["calendars"], [day], NOON, zone)
        assert ("due midnight | Lab report 3" in text) is there and ("Nothing on" in text) is not there, day


@pytest.mark.asyncio
async def test_a_page_that_is_no_calendar_is_told_apart_by_the_real_reader(start, server):
    c, api = await start(reader=CalendarDriver.reader)
    server.put(link(), b"<!doctype html><html><body>Sign in to see this calendar</body></html>")
    cid = await connected(api)
    assert (c.live(cid).record["state"], c.live(cid).record["note"]) == ("error", NOT_ONE)
