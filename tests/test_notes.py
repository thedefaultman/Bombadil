"""The "note:" line and the word "note" (notes.py, docs/architecture/notes.md)."""
# ruff: noqa: DTZ001, DTZ005, DTZ006 - times are the person's own clock, as the code under test uses it

import asyncio
import json
import os
import time
from datetime import datetime

import pytest
from test_agentd import _ask, _events_until, _read_until, _start

from bombadil import agentd, homeundo, launcher, notes, paths, providers, snapshots


def at(hour, minute, day=(2026, 10, 5)) -> datetime:
    return datetime(*day, hour, minute)


def event(title, start, end, ref="0123456789abcdef", **more) -> dict:
    return {"ref": f"calendar:c1/{ref}", "connection": "c1", "title": title, "start": start.timestamp(),
            "end": end.timestamp(), "all_day": False, "answer": None, "free": False, "due": False, **more}


# -- the line --

@pytest.mark.parametrize("text, said", [
    ("note: Leo owns the empty state", "Leo owns the empty state"),
    ("Note: Call Leo's bank!", "Call Leo's bank!"),
    ("  NOTE :  spaced out  ", "spaced out"),
    ("note:no space", "no space"),
    ("note: ünïcode, Ελληνικά and 中文?", "ünïcode, Ελληνικά and 中文?"),
    ("note: one\nnote two\n\n", "one\nnote two"),
    ("note: a \x1b[31mred\x07 word", "a [31mred word"),
    ("note:", ""),
    ("note:    ", ""),
])
def test_the_body_of_a_note_line_keeps_what_was_typed(text, said):
    assert notes.body(text) == said


@pytest.mark.parametrize("text", ["note", "notes: x", "a note: x", "!note: x", "keynote: x", ""])
def test_other_lines_are_no_note(text):
    assert notes.body(text) is None


def test_the_launcher_takes_a_note_line_before_anything_else(home):
    a = launcher.match("note: Undo the sale, stop the press?")
    assert (a.kind, a.target, a.verb) == ("note", "Undo the sale, stop the press?", "add")
    assert launcher.means("note: x") == "a command"


@pytest.mark.parametrize("text", ["note", "Note.", "open note", "show note", "note:"])
def test_the_word_note_opens_the_notes(home, text):
    a = launcher.match(text, [])
    assert (a.kind, a.verb) == ("note", "open")


@pytest.mark.parametrize("text", ["notes", "make a note", "close note", "hide note", "note the time", "!note: x"])
def test_other_words_are_for_the_agent(home, text):
    assert launcher.match(text, []) is None


def test_an_app_called_note_keeps_the_name(home):
    from bombadil import apps
    apps.create("Note", "import QtQuick\nItem {}\n")
    assert launcher.match("note").kind == "app"
    assert launcher.match("note: still a note").kind == "note"


# -- which file --

def test_a_note_with_no_meeting_goes_to_todays_file(home):
    place = notes.day_place(at(9, 5))
    assert place.path == home / "Notes" / "2026-10-05.md"
    assert place.name == "today's notes"
    assert place.heading == "# Monday 5 October 2026\n\n"


def test_the_notes_folder_can_be_moved(home, monkeypatch):
    monkeypatch.setenv("BOMBADIL_NOTES", str(home / "Elsewhere"))
    assert notes.day_place(at(9, 5)).path == home / "Elsewhere" / "2026-10-05.md"


def test_a_meetings_file_is_named_after_its_day_and_title(home):
    place = notes.meeting_place(event("Design review", at(10, 0), at(10, 30)))
    assert place.path == home / "Notes" / "2026-10-05 Design review.md"
    assert place.name == "Design review"
    assert place.heading == "# Design review\n\nMonday 5 October 2026, 10:00 to 10:30\n\n"


@pytest.mark.parametrize("title, stem", [
    ("../../etc/passwd", "etc passwd"),
    ("a/b \\ c: d?", "a b c d"),
    ("  .hidden.  ", "hidden"),
    ('<quoted> "x" | y*', "quoted x y"),
])
def test_a_title_never_leaves_the_folder(home, title, stem):
    place = notes.meeting_place(event(title, at(10, 0), at(10, 30)))
    assert place.path.parent == home / "Notes"
    assert place.path.name == f"2026-10-05 {stem}.md"


def test_a_long_title_makes_a_file_name_that_fits(home):
    place = notes.meeting_place(event("é" * 400, at(10, 0), at(10, 30)))
    assert len(place.path.name.encode()) <= 255
    assert len(place.name) <= notes.SAID


@pytest.mark.parametrize("title", ["", "Busy", "....", "///"])
def test_a_meeting_with_no_title_is_named_by_its_time(home, title):
    place = notes.meeting_place(event(title, at(10, 0), at(10, 30)))
    assert place.name == "the 10:00 meeting"
    assert place.path.name == "2026-10-05 Meeting 10.00.md"
    assert place.heading.startswith("# Meeting\n")


def test_the_meeting_under_way_wins_and_the_one_that_began_last(home):
    wide = event("Offsite day", at(9, 0), at(12, 0), "1111111111111111")
    inner = event("Design review", at(10, 0), at(10, 30), "2222222222222222")
    later = event("Lunch", at(12, 0), at(13, 0), "3333333333333333")
    events = [later, wide, inner]
    assert notes.meeting_now(events, at(10, 10).timestamp())["title"] == "Design review"
    assert notes.meeting_now(events, at(10, 45).timestamp())["title"] == "Offsite day"


def test_the_meeting_about_to_begin_and_the_one_just_over_count(home):
    review = event("Design review", at(10, 0), at(10, 30))
    assert notes.meeting_now([review], at(9, 54).timestamp()) is None
    assert notes.meeting_now([review], at(9, 55).timestamp()) is review or \
        notes.meeting_now([review], at(9, 55).timestamp())["title"] == "Design review"
    assert notes.meeting_now([review], at(10, 34).timestamp())["title"] == "Design review"
    assert notes.meeting_now([review], at(10, 36).timestamp()) is None


def test_the_next_meeting_wins_over_the_one_that_just_ended(home):
    first = event("Standup", at(10, 0), at(10, 15), "1111111111111111")
    second = event("Design review", at(10, 18), at(10, 45), "2222222222222222")
    assert notes.meeting_now([first, second], at(10, 16).timestamp())["title"] == "Design review"


@pytest.mark.parametrize("more", [{"answer": "no"}, {"free": True}, {"due": True}, {"all_day": True}])
def test_what_is_no_meeting_is_passed_over(home, more):
    thing = event("Holiday", at(9, 0), at(17, 0), **more)
    assert notes.meeting_now([thing], at(10, 0).timestamp()) is None


def test_a_trip_of_days_is_no_meeting(home):
    trip = event("Lisbon", at(9, 0, (2026, 10, 4)), at(9, 0, (2026, 10, 7)))
    assert notes.meeting_now([trip], at(10, 0).timestamp()) is None


# -- writing and taking back --

def test_a_new_file_gets_its_heading_and_the_line(home):
    place = notes.meeting_place(event("Design review", at(10, 0), at(10, 30)))
    note = notes.add(place, "Leo owns the empty state", at(10, 12), "a")
    assert place.path.read_text() == ("# Design review\n\nMonday 5 October 2026, 10:00 to 10:30\n\n"
                                      "- 10:12 Leo owns the empty state\n")
    assert note.created is True


def test_later_lines_are_only_added_and_several_lines_stay_one_note(home):
    place = notes.day_place(at(9, 0))
    notes.add(place, "first", at(9, 0), "a")
    notes.add(place, "second\nand more", at(9, 5), "b")
    assert place.path.read_text() == ("# Monday 5 October 2026\n\n- 09:00 first\n- 09:05 second\n  and more\n")


def test_a_file_the_person_wrote_without_a_last_newline_is_not_glued_onto(home):
    place = notes.day_place(at(9, 0))
    place.path.parent.mkdir()
    place.path.write_text("my own words")
    note = notes.add(place, "mine too", at(9, 0), "a")
    assert place.path.read_text() == "my own words\n- 09:00 mine too\n"
    notes.take_back(note)
    assert place.path.read_text() == "my own words"


def test_taking_back_the_last_note_puts_the_file_back_as_it_was(home):
    place = notes.day_place(at(9, 0))
    notes.add(place, "first", at(9, 0), "a")
    before = place.path.read_bytes()
    second = notes.add(place, "second", at(9, 1), "b")
    notes.take_back(second)
    assert place.path.read_bytes() == before


def test_taking_back_the_only_note_removes_the_file_it_made(home):
    place = notes.day_place(at(9, 0))
    note = notes.add(place, "only", at(9, 0), "a")
    notes.take_back(note)
    assert not place.path.exists()


def test_an_older_note_is_taken_out_and_what_came_after_it_stays(home):
    place = notes.day_place(at(9, 0))
    first = notes.add(place, "first", at(9, 0), "a")
    notes.add(place, "second", at(9, 1), "b")
    os.chmod(place.path, 0o600)
    notes.take_back(first)
    assert place.path.read_text() == "# Monday 5 October 2026\n\n- 09:01 second\n"
    assert place.path.stat().st_mode & 0o777 == 0o600


def test_what_the_person_wrote_since_is_never_lost(home):
    place = notes.day_place(at(9, 0))
    note = notes.add(place, "first", at(9, 0), "a")
    place.path.write_text(place.path.read_text() + "\nthe person's own paragraph\n")
    notes.take_back(note)
    assert place.path.read_text() == "# Monday 5 October 2026\n\n\nthe person's own paragraph\n"


def test_a_note_that_was_edited_is_left_alone(home):
    place = notes.day_place(at(9, 0))
    note = notes.add(place, "first", at(9, 0), "a")
    edited = place.path.read_text().replace("first", "first, edited")
    place.path.write_text(edited)
    with pytest.raises(notes.Gone, match="changed"):
        notes.take_back(note)
    assert place.path.read_text() == edited


def test_a_line_that_only_ends_like_the_note_is_not_taken(home):
    place = notes.day_place(at(9, 0))
    note = notes.add(place, "x", at(9, 0), "a")
    place.path.write_text("see - 09:00 x\n")
    with pytest.raises(notes.Gone):
        notes.take_back(note)
    assert place.path.read_text() == "see - 09:00 x\n"


@pytest.mark.parametrize("changed", ["> ", "  ", "- [ ] ask Leo about "])
def test_a_later_line_the_person_has_quoted_or_indented_is_left_alone(home, changed):
    place = notes.day_place(at(9, 0))
    notes.add(place, "first", at(9, 0), "1")
    note = notes.add(place, "call bank", at(9, 5), "2")     # not the first: all that was added is the line itself
    place.path.write_text(place.path.read_text().replace("- 09:05 call bank", changed + "- 09:05 call bank"))
    before = place.path.read_bytes()
    with pytest.raises(notes.Gone):
        notes.take_back(note)
    assert place.path.read_bytes() == before


def test_taking_back_a_note_never_removes_a_link_the_person_put_in_the_files_place(home, tmp_path):
    place = notes.day_place(at(9, 0))
    note = notes.add(place, "x", at(9, 0), "1")
    moved = tmp_path / "synced.md"
    place.path.rename(moved)
    place.path.symlink_to(moved)
    notes.take_back(note)
    assert place.path.is_symlink() and moved.read_bytes() == b""


def test_a_file_that_is_gone_says_so(home):
    place = notes.day_place(at(9, 0))
    note = notes.add(place, "x", at(9, 0), "a")
    place.path.unlink()
    with pytest.raises(notes.Gone, match="not there"):
        notes.take_back(note)


def test_a_linked_file_stays_a_link(home):
    target = home / "synced.md"
    target.write_text("# mine\n")
    place = notes.day_place(at(9, 0))
    place.path.parent.mkdir()
    place.path.symlink_to(target)
    first = notes.add(place, "one", at(9, 0), "a")
    notes.add(place, "two", at(9, 1), "b")
    notes.take_back(first)
    assert place.path.is_symlink()
    assert target.read_text() == "# mine\n- 09:01 two\n"


def test_a_note_taken_back_can_be_written_again(home):
    place = notes.day_place(at(9, 0))
    note = notes.add(place, "only", at(9, 0), "a")
    before = place.path.read_bytes()
    notes.take_back(note)
    again = notes.put_back(note)
    assert place.path.read_bytes() == before
    notes.take_back(again)
    assert not place.path.exists()


def test_every_write_of_a_note_is_recorded_for_undo_to_leave(home):
    place = notes.day_place(at(9, 0))
    seen = lambda: [p for _, p in homeundo.own_writes()]     # noqa: E731
    note = notes.add(place, "only", at(9, 0), "a")
    assert seen() == [str(place.path)]
    notes.take_back(note)
    notes.put_back(note)
    notes.add(place, "two", at(9, 1), "b")
    notes.take_back(note)     # an older one, taken out of the middle of the file
    assert seen() == [str(place.path)] * 5
    assert all(abs(time.time() - t) < 60 for t, _ in homeundo.own_writes())


def test_a_linked_note_is_recorded_where_it_really_is(home, tmp_path):
    target = tmp_path / "elsewhere.md"
    target.write_text("# mine\n")
    place = notes.day_place(at(9, 0))
    place.path.parent.mkdir(parents=True)
    place.path.symlink_to(target)
    notes.add(place, "one", at(9, 0), "a")
    assert [p for _, p in homeundo.own_writes()] == [str(target)]


def test_the_word_opens_todays_last_meeting_file_when_there_is_no_day_file(home):
    now = datetime.now()
    early, late = (notes.meeting_place(event(title, now.replace(hour=9, minute=0), now.replace(hour=10, minute=0)))
                   for title in ("Standup", "Design review"))
    for n, place in enumerate((early, late)):
        notes.add(place, "x", now, str(n))
        os.utime(place.path, (now.timestamp() - 100 + n, now.timestamp() - 100 + n))
    other = home / "Notes" / "1999-01-01.md"
    other.write_text("old")
    assert notes.file_to_open(notes.day_place(now), now) == late.path


def test_the_word_opens_the_meetings_file_else_todays(home):
    meeting = notes.meeting_place(event("Design review", at(10, 0), at(10, 30)))
    assert notes.file_to_open(meeting, at(10, 5)) is None
    notes.add(notes.day_place(at(9, 0)), "x", at(9, 0), "a")
    assert notes.file_to_open(meeting, at(10, 5)) == home / "Notes" / "2026-10-05.md"
    notes.add(meeting, "y", at(10, 1), "b")
    assert notes.file_to_open(meeting, at(10, 5)) == meeting.path


def test_the_launcher_opens_what_there_is_and_says_when_there_is_nothing(home, monkeypatch):
    lx = launcher.Launcher()
    opened = []
    monkeypatch.setattr(lx, "open_thing", lambda kind, value: (opened.append((kind, value)), (True, "Showing it."))[1])
    assert lx.open_notes(notes.day_place(datetime.now())) == (True, "No notes yet today. Type note: and a line.")
    notes.add(notes.day_place(datetime.now()), "x", datetime.now(), "a")
    assert lx.run(launcher.Action("note", "", "open")) == (True, "Showing it.")
    assert opened == [("path", str(notes.day_place(datetime.now()).path))]


# -- agentd --

def _today_file():
    return notes.day_place(datetime.now()).path


async def _done(r, action="note"):
    msgs = await _events_until(r, lambda m: m.get("kind") == "local" and m.get("phase") == "done"
                               and m.get("action") == action)
    return msgs, msgs[-1]


async def _log(rows):
    for _ in range(200):
        log = [json.loads(line) for line in paths.turns_log().read_text().splitlines()]
        if len(log) >= rows:
            break
        await asyncio.sleep(0.01)
    return log


def _undoes(d, monkeypatch):
    """What the launcher was asked to do, with no restore point behind it."""
    ran = []
    monkeypatch.setattr(d.launcher, "run", lambda action: (ran.append(action.kind), (True, "Undone."))[1])
    return ran


async def _done_taken(r):
    msgs = await _events_until(r, lambda m: m.get("kind") == "local" and m.get("phase") == "done"
                               and m.get("verb") == "take")
    return msgs, msgs[-1]


async def _note_over(r, w, text):
    await _ask(w, text)
    assert json.loads(await r.readline()) == {"type": "local", "action": "note"}
    return await _done(r)


@pytest.mark.asyncio
async def test_a_note_line_writes_the_file_with_no_turn_and_says_where(home):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    msgs, done = await _note_over(r, w, "note: Leo owns the empty state")
    assert [m.get("phase") for m in msgs] == ["start", "done"]
    assert done["ok"] is True and done["text"] == "Noted in today's notes." and done["verb"] == "add"
    assert done["undo_msg"]["type"] == "note" and done["undo_msg"]["op"] == "undo" and done["undo_msg"]["id"]
    assert d.turns == 0
    assert _today_file().read_text().endswith("Leo owns the empty state\n")
    log = [json.loads(line) for line in paths.turns_log().read_text().splitlines()]
    assert log[-1]["kind"] == "local" and log[-1]["action"] == "note" and log[-1]["verb"] == "add"
    assert log[-1]["prompt"] == "note:" and "empty state" not in json.dumps(log[-1])
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_note_in_a_meeting_goes_to_that_meetings_file(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    now = time.time()

    async def request(op, timeout=None, **args):
        assert op == "events" and args["from"] < now < args["to"]
        return {"events": [event("Design review", datetime.fromtimestamp(now - 300),
                                 datetime.fromtimestamp(now + 900))], "calendars": [], "more": False}

    monkeypatch.setattr(d.connect_says, "request", request)
    server, r, w = await _start(d)
    _, done = await _note_over(r, w, "note: Leo owns the empty state")
    assert done["text"] == "Noted in Design review."
    (path,) = list((home / "Notes").iterdir())
    assert path.name.endswith(" Design review.md")
    assert path.read_text().startswith("# Design review\n\n")
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_calendar_that_does_not_answer_means_todays_notes(home, monkeypatch):
    from bombadil.connect import client as connect_client
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())

    async def request(op, timeout=None, **args):
        assert timeout == pytest.approx(0.8)
        raise connect_client.ConnectUnavailable("no answer")

    monkeypatch.setattr(d.connect_says, "request", request)
    server, r, w = await _start(d)
    _, done = await _note_over(r, w, "note: still written")
    assert done["ok"] is True and done["text"] == "Noted in today's notes."
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_next_turn_is_told_of_a_note_but_not_its_words(home):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    await _note_over(r, w, "note: the secret plan")
    await _ask(w, "hello")
    msgs = await _read_until(r, "turn_end")
    said = next(m["text"] for m in msgs if m.get("kind") == "text")
    assert "wrote a note in ~/Notes" in said and "secret plan" not in said
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_lines_undo_takes_the_note_back_once(home):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    _, done = await _note_over(r, w, "note: oops")
    for _ in range(2):      # a second press finds nothing to do
        w.write((json.dumps(done["undo_msg"]) + "\n").encode())
    await w.drain()
    _, taken = await _done(r)
    assert taken["verb"] == "take" and taken["text"] == "Took it out of today's notes." and "undo_msg" not in taken
    assert not _today_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_undo_right_after_a_note_takes_back_the_note_and_touches_nothing_else(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = []
    monkeypatch.setattr(d.launcher, "run", lambda action: (ran.append(action.kind), (True, "Undone."))[1])
    server, r, w = await _start(d)
    await _note_over(r, w, "note: oops")
    await _ask(w, "undo")
    assert json.loads(await r.readline()) == {"type": "local", "action": "undo"}
    _, taken = await _done(r)
    assert taken["text"] == "Took it out of today's notes." and ran == [] and not _today_file().exists()
    await _ask(w, "undo")     # the next one is the machine's
    await r.readline()
    await _done(r, "undo")
    assert ran == ["undo"]
    log = await _log(3)     # the machine's undo is written after its line
    assert [(x["action"], x.get("verb")) for x in log] == [("note", "add"), ("note", "take"), ("undo", "undo")]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_redo_right_after_writes_the_note_again_and_touches_nothing_else(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    server, r, w = await _start(d)
    await _note_over(r, w, "note: oops")
    before = _today_file().read_bytes()
    for _ in range(2):     # and "undo" then takes it out again, as often as asked
        await _ask(w, "undo")
        await r.readline()
        await _done_taken(r)
        assert not _today_file().exists()
        await _ask(w, "redo")
        assert json.loads(await r.readline()) == {"type": "local", "action": "redo"}
        _, again = await _done(r)
        assert again["text"] == "Noted in today's notes again." and again["verb"] == "add"
        assert again["undo_msg"]["op"] == "undo" and _today_file().read_bytes() == before
    assert ran == []
    w.write((json.dumps(again["undo_msg"]) + "\n").encode())      # its line's Undo works too
    await w.drain()
    await _done_taken(r)
    assert not _today_file().exists() and ran == []
    await _ask(w, "redo")     # and after that button as well
    await r.readline()
    await _done(r)
    assert _today_file().read_bytes() == before and ran == []
    w.close()
    server.cancel()


@pytest.mark.asyncio
@pytest.mark.parametrize("between", ["history", "hello"])
async def test_redo_after_anything_else_means_the_machine(home, monkeypatch, between):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    server, r, w = await _start(d)
    await _note_over(r, w, "note: oops")
    await _ask(w, "undo")
    await r.readline()
    await _done_taken(r)
    await _ask(w, between)
    if between == "hello":
        await _read_until(r, "turn_end")
    else:
        await _done(r, launcher.match(between, []).kind)
    await _ask(w, "redo")
    await _done(r, "redo")
    assert ran[-1] == "redo" and not _today_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_redo_after_the_machine_was_undone_means_the_machine(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    server, r, w = await _start(d)
    await _note_over(r, w, "note: oops")
    await _ask(w, "undo")     # the note
    await r.readline()
    await _done_taken(r)
    await _ask(w, "undo")     # the machine
    await _done(r, "undo")
    await _ask(w, "redo")
    await _done(r, "redo")
    assert ran == ["undo", "redo"] and not _today_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_after_a_redo_that_failed_undo_says_so_and_touches_nothing(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    server, r, w = await _start(d)
    await _note_over(r, w, "note: oops")
    await _ask(w, "undo")
    await r.readline()
    await _done_taken(r)

    def full(note):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(notes, "put_back", full)
    await _ask(w, "redo")
    await r.readline()
    _, failed = await _done(r)
    assert failed["ok"] is False and failed["text"] == "Could not write that note again: No space left on device."
    await _ask(w, "undo")
    await r.readline()
    _, told = await _done_taken(r)
    assert told["text"].startswith("No note to take back there.") and ran == []
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_redo_with_no_note_taken_back_means_the_machine(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    server, r, w = await _start(d)
    await _note_over(r, w, "note: kept")
    await _ask(w, "redo")
    await _done(r, "redo")
    assert ran == ["redo"] and _today_file().read_text().count("kept") == 1
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_after_a_turn_undo_means_the_turn_not_the_note(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = []
    monkeypatch.setattr(d.launcher, "run", lambda action: (ran.append(action.kind), (True, "Undone."))[1])
    server, r, w = await _start(d)
    await _note_over(r, w, "note: kept")
    await _ask(w, "hello")
    await _read_until(r, "turn_end")
    await _ask(w, "undo")
    await r.readline()
    await _done(r, "undo")
    assert ran == ["undo"] and _today_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_undo_button_under_a_turn_is_the_machines(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = []
    monkeypatch.setattr(d.launcher, "run", lambda action: (ran.append(action.kind), (True, "Undone."))[1])
    server, r, w = await _start(d)
    await _note_over(r, w, "note: kept")
    w.write(b'{"type": "local", "action": "undo"}\n')
    await w.drain()
    await _done(r, "undo")
    assert ran == ["undo"] and _today_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_note_taken_by_a_turns_process_cannot_be_taken_back_by_it(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    _, done = await _note_over(r, w, "note: mine")
    monkeypatch.setattr(d, "_persons", lambda writer: asyncio.sleep(0, result=False))
    w.write((json.dumps(done["undo_msg"]) + "\n").encode())
    await w.drain()
    await _ask(w, "note")
    await _done(r)
    assert _today_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_word_note_shows_todays_file_in_the_drawer(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    shown = []
    monkeypatch.setattr(d.launcher, "open_thing",
                        lambda kind, value: (shown.append((kind, value)), (True, "Showing it."))[1])
    server, r, w = await _start(d)
    _, done = await _note_over(r, w, "note")
    assert done["text"] == "No notes yet today. Type note: and a line." and done["verb"] == "open"
    await _note_over(r, w, "note: x")
    _, done = await _note_over(r, w, "note")
    assert done["text"] == "Showing it." and shown == [("path", str(_today_file()))]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_opening_a_note_that_is_not_there_is_not_told_to_the_next_turn(home):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    _, done = await _note_over(r, w, "note")
    assert done["text"] == notes.NONE_YET and d.notes == []
    w.close()
    server.cancel()


@pytest.mark.asyncio
@pytest.mark.parametrize("between", ["history", "hide everything", "hello"])
async def test_undo_after_anything_else_means_the_machine(home, monkeypatch, between):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    server, r, w = await _start(d)
    await _note_over(r, w, "note: kept")
    await _ask(w, between)
    if between == "hello":
        await _read_until(r, "turn_end")
    else:
        await _done(r, launcher.match(between, []).kind)
    await _ask(w, "undo")
    await _done(r, "undo")
    assert ran[-1] == "undo" and _today_file().read_text().endswith("kept\n")
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_button_pressed_since_a_note_means_undo_is_the_machines(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    server, r, w = await _start(d)
    await _note_over(r, w, "note: kept")
    w.write(b'{"type": "local", "action": "history"}\n')
    await w.drain()
    await _done(r, "history")
    await _ask(w, "undo")
    await _done(r, "undo")
    assert ran[-1] == "undo" and _today_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_undo_long_after_a_note_means_the_machine(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    server, r, w = await _start(d)
    await _note_over(r, w, "note: kept")
    note, (acts, edges, at_) = d._last_note
    d._last_note = (note, (acts, edges, at_ - notes.RIGHT_AFTER - 1))
    await _ask(w, "undo")
    await _done(r, "undo")
    assert ran == ["undo"] and _today_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_note_that_could_not_be_written_leaves_the_one_before_it_alone(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    server, r, w = await _start(d)
    await _note_over(r, w, "note: kept")

    def full(*args):
        raise OSError(28, "No space left on device", "somewhere")

    monkeypatch.setattr(notes, "add", full)
    _, done = await _note_over(r, w, "note: lost")
    assert done["text"] == "Could not write that note: No space left on device"
    await _ask(w, "undo")     # about the note that was not written: nothing is taken, the machine is not touched
    await r.readline()
    _, said = await _done(r)
    assert said["ok"] is False and said["text"].startswith("No note to take back there.")
    assert ran == [] and _today_file().read_text().endswith("kept\n")
    await _ask(w, "undo")
    await r.readline()
    await _done(r, "undo")
    assert ran == ["undo"] and _today_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_take_back_that_fails_does_not_send_the_next_undo_to_the_machine_at_once(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    server, r, w = await _start(d)
    await _note_over(r, w, "note: kept")
    _today_file().write_text("edited by hand\n")
    for expect in ("Could not take that note back: the note changed since it was written.",
                   "No note to take back there. Say undo again to undo the last change."):
        await _ask(w, "undo")
        await r.readline()
        _, said = await _done(r)
        assert said["text"] == expect and ran == []
    await _ask(w, "undo")
    await r.readline()
    await _done(r, "undo")
    assert ran == ["undo"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
@pytest.mark.parametrize("message", [{"type": "stop"}, {"type": "details"}, {"type": "open", "kind": "url", "value": "x"},
                                     {"type": "wheel", "op": "done"}])
async def test_a_press_since_a_note_means_undo_is_the_machines(home, monkeypatch, message):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    monkeypatch.setattr(d.launcher, "open_thing", lambda kind, value: (True, "Opened."))
    server, r, w = await _start(d)
    await _note_over(r, w, "note: kept")
    w.write((json.dumps(message) + "\n").encode())
    await w.drain()
    await asyncio.sleep(0.1)
    await _ask(w, "undo")
    await _done(r, "undo")
    assert ran == ["undo"] and _today_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_word_typed_while_a_note_is_still_being_written_counts(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)

    async def slow():
        await asyncio.sleep(0.3)
        return None

    monkeypatch.setattr(d.agenda, "meeting_now", slow)
    server, r, w = await _start(d)
    await _ask(w, "note: kept")
    await _ask(w, "history")
    await _ask(w, "undo")
    await _done(r, "undo")
    assert ran[-1] == "undo" and _today_file().read_text().endswith("kept\n")
    w.close()
    server.cancel()


@pytest.mark.asyncio
@pytest.mark.parametrize("more", [{"asked_by": "builder"}, {}])
async def test_only_the_persons_undo_takes_a_note(home, monkeypatch, more):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    server, r, w = await _start(d)
    await _note_over(r, w, "note: mine")
    if not more:
        monkeypatch.setattr(d, "_persons", lambda writer: asyncio.sleep(0, result=False))
    w.write((json.dumps({"type": "prompt", "text": "undo", **more}) + "\n").encode())
    await w.drain()
    await _done(r, "undo")
    assert ran == ["undo"] and _today_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_note_typed_while_an_undo_is_stopping_a_turn_can_be_taken_back(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = []

    def slow(action):
        ran.append(action.kind)
        time.sleep(0.5)
        return True, "Undone."

    monkeypatch.setattr(d.launcher, "run", slow)
    server, r, w = await _start(d)
    await _ask(w, "!sleep 30")
    await _read_until(r, "turn_start")
    await _ask(w, "undo")
    await _ask(w, "note: typo")
    await _done(r, "undo")
    await _ask(w, "undo")
    _, taken = await _done_taken(r)
    assert taken["text"] == "Took it out of today's notes." and ran == ["undo"]
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_undo_typed_while_a_turn_runs_takes_back_a_note_written_during_it(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    server, r, w = await _start(d)
    await _ask(w, "!sleep 30")
    await _read_until(r, "turn_start")
    await _ask(w, "note: oops")
    await _done(r)
    await _ask(w, "undo")
    _, taken = await _done(r)
    assert taken["text"] == "Took it out of today's notes." and ran == [] and not _today_file().exists()
    assert d.current is not None
    await _ask(w, "stop")
    await _read_until(r, "turn_end")
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_undo_typed_before_a_slow_note_is_written_waits_for_it(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)

    async def slow():
        await asyncio.sleep(0.3)
        return None

    monkeypatch.setattr(d.agenda, "meeting_now", slow)
    server, r, w = await _start(d)
    await _ask(w, "note: typo")
    await _ask(w, "undo")
    _, taken = await _done_taken(r)
    assert taken["text"] == "Took it out of today's notes." and ran == [] and not _today_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_helpers_note_line_is_a_request_for_the_agent(home):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    w.write(b'{"type": "prompt", "text": "note: the migration needs postgres", "asked_by": "builder"}\n')
    await w.drain()
    await _read_until(r, "turn_end")
    assert not (home / "Notes").exists() and d._last_note is None
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_turns_process_cannot_take_a_note_for_the_person(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    monkeypatch.setattr(d, "_persons", lambda writer: asyncio.sleep(0, result=False))
    server, r, w = await _start(d)
    await _ask(w, "note: from a script inside a turn")
    await _read_until(r, "turn_end")
    assert not (home / "Notes").exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_undo_on_the_away_card_is_that_turns_and_never_a_note(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    ran = _undoes(d, monkeypatch)
    monkeypatch.setattr(d.launcher, "undo_target", lambda: snapshots.Snapshot(12, "turn:7: tidy"))
    server, r, w = await _start(d)
    await _note_over(r, w, "note: kept")
    await d._away_undo("turn:7")
    assert ran == ["undo"] and _today_file().exists()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_press_for_a_note_agentd_does_not_know_says_so(home):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    w.write(b'{"type": "note", "op": "undo", "id": "000000000000"}\n')
    await w.drain()
    _, done = await _done(r)
    assert done["ok"] is False and done["text"] == "Could not take that note back. “note” opens the file."
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_the_log_names_no_meeting(home, monkeypatch):
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    now = time.time()

    async def meeting():
        return event("Merger with Initech", datetime.fromtimestamp(now - 60), datetime.fromtimestamp(now + 600))

    monkeypatch.setattr(d.agenda, "meeting_now", meeting)
    monkeypatch.setattr(d.launcher, "open_thing", lambda kind, value: (True, f"Showing {value}."))
    server, r, w = await _start(d)
    _, done = await _note_over(r, w, "note: x")
    assert done["text"] == "Noted in Merger with Initech."
    await _note_over(r, w, "note")
    w.write((json.dumps(done["undo_msg"]) + "\n").encode())
    await w.drain()
    await _done(r)
    log = await _log(3)
    assert [x["result"] for x in log] == ["Noted.", "Showed their notes.", "Took the note back."]
    assert "Initech" not in paths.turns_log().read_text()
    w.close()
    server.cancel()


@pytest.mark.asyncio
async def test_a_notes_folder_that_cannot_be_written_says_so_in_one_line(home):
    (home / "Notes").write_text("a file where the folder should be")
    d = agentd.AgentD(providers.Fake("x"), agentd._NoSnapshots())
    server, r, w = await _start(d)
    _, done = await _note_over(r, w, "note: x")
    assert done["ok"] is False and done["text"].startswith("Could not write that note: ")
    assert "undo_msg" not in done
    w.close()
    server.cancel()
