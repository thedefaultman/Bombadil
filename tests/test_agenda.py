"""The day at agentd (src/bombadil/agenda.py): the word `today`, Join, connecting a calendar, the line before a
meeting and the welcome line's facts, against a connection service that answers by operation. Everything is made up;
nothing touches the network, a browser or a clipboard."""

import asyncio
import threading
import time
from datetime import date, timedelta

import pytest
from test_connect_watch import Harness, until
from test_standing import Systemd

from bombadil import agenda, calls, today
from bombadil.connect import calendar_setup, cardmake
from bombadil.connect import watch as connect_watch
from bombadil.connect.client import ConnectError, ConnectUnavailable
from bombadil.standing import Standing

DAY = date(2026, 10, 6)                              # a Tuesday
NOW = today.midnight(DAY) + 8 * 3600 + 51 * 60       # in the machine's zone, as agentd has it
LINK = "https://calendar.example.com/ical/maya%40acme.example/private-0123456789abcdef0123456789abcdef/basic.ics"
MEET = "https://meet.google.com/abc-defg-hij"


def at(hour, minute=0, days=0):
    return today.midnight(DAY + timedelta(days=days)) + hour * 3600 + minute * 60


def event(n, title, start, end, **more):
    return {"ref": f"calendar:c1/{n:016x}", "connection": "calendar:c1", "calendar": "Work", "title": title,
            "start": start, "end": end, "all_day": False, "first_day": None, "last_day": None, "due": False,
            "place": "", "people": [], "guests": 0, "answer": "", "free": False, "call": None, "url": None,
            "alarm": None, "notes": "", **more}


REVIEW = event(1, "Design review", at(10), at(10, 50), call={"service": "meet", "url": MEET}, guests=6,
               people=["Priya Shah"], url="https://calendar.example.com/event/1")
SYNC = event(2, "Pricing sync", at(15, 30), at(16), place="Room 4B")
ROADMAP = event(3, "Roadmap review", at(9, 30, 1), at(10, 0, 1))


def calendars(**more):
    return [{"connection": "calendar:c1", "name": "Work", "provider": "google", "state": "ok", "note": "",
             "as_of": NOW, "account": "", "page": None, **more}]


@pytest.fixture
def day(tmp_path):
    h = Harness(tmp_path)
    h.asks, h.opened, h.pointed, h.setups, h.copied, h.opens_as = [], [], [], [], "", "opened"
    h.service.answers["events"] = {"events": [REVIEW, SYNC, ROADMAP], "calendars": calendars(), "more": False}
    h.service.answers["event"] = lambda a: {"event": next(e for e in (REVIEW, SYNC) if e["ref"] == a["ref"])}
    h.service.answers["connections"] = {"connections": []}

    async def ask(prompt, note=""):
        h.asks.append((prompt, note))

    def setup(connection, provider, say, cancelled):
        h.setups.append((connection, provider))
        return {"ok": True, "say": "“Work” is connected."}

    h.now = NOW
    h.agenda = agenda.Agenda(h.says, ask, clock=lambda: h.now, setup=setup, clipboard=lambda: h.copied,
                             open_call=lambda url: h.opened.append(url) or h.opens_as,
                             open_tabs=lambda: frozenset({"tab-1"}),
                             point=lambda url, service, before: h.pointed.append((url, service, before)))
    return h


# -- the word --

@pytest.mark.asyncio
async def test_today_draws_the_card_from_the_copy_and_asks_for_a_new_look_behind_it(day):
    ok, line = await day.agenda.word("messages", "today")
    assert ok and line.startswith("Design review at 10:00")
    [card] = day.cards
    assert card["id"] == today.CARD_ID and card["layout"] == "day" and card["source"] == "calendar"
    assert [r["title"] for r in card["rows"] if r["id"].startswith("calendar:")] == ["Design review", "Pricing sync"]
    assert "Roadmap review" in card["foot"]                      # tomorrow's first, under the day
    [asked] = day.service.calls("events")
    assert asked["fresh"] is True and asked["from"] == today.midnight(DAY)
    assert asked["to"] == today.midnight(DAY + timedelta(days=4))


@pytest.mark.asyncio
async def test_with_no_calendar_the_word_says_so_and_asks_which(day):
    day.service.answers["events"] = {"events": [], "calendars": []}
    assert await day.agenda.word("messages", "today") == (False, agenda.NONE_YET)
    [n] = day.live()
    assert n["line"] == agenda.WHICH and [a["label"] for a in n["actions"]] == ["Google", "Outlook", "Another"]
    assert day.cards == []


@pytest.mark.asyncio
async def test_a_calendar_that_is_still_being_set_up_is_none_yet(day):
    day.service.answers["events"] = {"events": [], "calendars": calendars(state="setup", as_of=0)}
    assert await day.agenda.word("messages", "today") == (False, agenda.NONE_YET)
    assert day.lines_of() == [agenda.WHICH]


@pytest.mark.asyncio
async def test_a_calendar_whose_link_is_here_and_was_not_read_yet_says_that_and_asks_for_no_other(day):
    note = "I can't reach that calendar yet. I'll keep trying."
    day.service.answers["events"] = {"events": [], "calendars": calendars(state="setup", as_of=0, note=note)}
    assert await day.agenda.word("messages", "today") == (False, note)
    assert day.live() == [] and day.cards == []


@pytest.mark.asyncio
async def test_a_calendar_that_is_being_connected_is_not_asked_for_again(day):
    day.service.answers["events"] = {"events": [], "calendars": calendars(state="setup", as_of=0)}
    looked_at = {"id": "calendar:c1", "service": "calendar", "state": "setup", "steps": [], "note": "", "name": "Calendar"}
    day.service.answers["connections"] = {"connections": [looked_at]}           # its link is here, nothing is read yet
    assert await day.agenda.word("messages", "today") == (False, agenda.LOOKING)
    day.service.answers["connections"] = {"connections": []}
    day.service.answers["add_connection"] = {**looked_at, "steps": [{"id": "link", "say": "Give me the link."}]}
    going, stop = threading.Event(), threading.Event()

    def walk(connection, provider, say, cancelled):
        going.set()
        stop.wait(5)
        return {"ok": True, "say": "“Work” is connected."}
    day.agenda._setup = walk
    await day.agenda.word("connect", "calendar", "google")
    await until(going.is_set)
    assert await day.agenda.word("messages", "today") == (False, agenda.UNDER_WAY)
    assert await day.agenda.word("connect", "calendar") == (True, agenda.UNDER_WAY)
    assert await day.agenda.card_action(cardmake.CONNECTED_ID, "add:calendar", "connect") is True
    assert day.lines[-1] == (agenda.UNDER_WAY, True) and agenda.WHICH not in day.lines_of()
    stop.set()
    await until(lambda: day.says.walking("calendar") is None)


@pytest.mark.asyncio
async def test_a_question_that_was_still_up_when_a_walk_began_says_that_one_is_under_way(day):
    day.service.answers["add_connection"] = {"id": "calendar:c1", "service": "calendar", "state": "setup"}
    going, stop = threading.Event(), threading.Event()

    def walk(connection, provider, say, cancelled):
        going.set()
        stop.wait(5)
        return {"ok": True, "say": "“Work” is connected."}
    day.agenda._setup = walk
    await day.agenda.word("connect", "calendar", "google")
    await until(going.is_set)
    day.agenda.choose()
    question = next(n for n in day.live() if n["line"] == agenda.WHICH)
    await day.notices.action(question["id"], "outlook")
    assert day.lines[-1] == (agenda.UNDER_WAY, True) and agenda.WHICH not in day.lines_of()
    stop.set()
    await until(lambda: "“Work” is connected." in day.lines_of())


@pytest.mark.asyncio
async def test_a_walk_that_the_service_would_not_begin_says_why(day):
    day.service.errors["add_connection"] = ("There are too many connections.", "refused")
    assert await day.agenda.word("connect", "calendar", "google") == (False, "There are too many connections.")
    day.agenda.choose()
    await day.notices.action(day.live()[0]["id"], "google")
    assert day.lines[-1] == ("There are too many connections.", False) and day.says.walking("calendar") is None


@pytest.mark.asyncio
async def test_a_day_that_no_calendar_was_read_for_is_not_called_empty(day):
    gone = calendars(state="error", as_of=0, note="The private link of this calendar no longer works. Connect it again.")
    day.service.answers["events"] = {"events": [], "calendars": gone}
    ok, line = await day.agenda.word("messages", "today")
    assert not ok and "Nothing on" not in line and "no longer works" in line and len(day.cards) == 1


@pytest.mark.asyncio
async def test_a_calendar_that_hides_its_link_opens_its_own_page_and_says_why(day):
    page = "https://calendar.google.com/calendar/r/day"
    day.service.answers["events"] = {"events": [], "calendars": calendars(state="blocked", page=page, as_of=0)}
    assert await day.agenda.word("messages", "today") == (True, agenda.OWN_PAGE)
    assert day.urls == [page] and day.cards == []
    assert await day.agenda.may_open_page() is True and day.urls == [page]


@pytest.mark.asyncio
async def test_a_hidden_calendar_beside_one_that_is_kept_still_draws_the_card(day):
    day.service.answers["events"]["calendars"] = calendars() + calendars(
        connection="calendar:c2", name="Office", state="blocked", page="https://outlook.office.com/calendar/view/day",
        as_of=0)
    assert (await day.agenda.word("messages", "today"))[0] is True
    assert day.urls == [] and len(day.cards) == 1
    [row] = [r for r in day.cards[0]["rows"] if "Office" in r["title"]]
    assert row["opens"] == {"kind": "url", "value": "https://outlook.office.com/calendar/view/day"}


@pytest.mark.asyncio
async def test_two_calendars_that_hide_their_links_are_two_rows_and_neither_is_opened_for_the_person(day):
    pages = ["https://calendar.google.com/calendar/r/day", "https://outlook.office.com/calendar/view/day"]
    day.service.answers["events"] = {"events": [], "calendars": [
        c for n, page in enumerate(pages) for c in calendars(connection=f"calendar:c{n + 1}", name=f"Cal {n}", as_of=0,
                                                             state="blocked", page=page)]}
    await day.agenda.word("messages", "today")
    assert day.urls == [] and [r["opens"]["value"] for r in day.cards[0]["rows"] if r["opens"]] == pages


@pytest.mark.asyncio
async def test_with_no_service_today_is_one_plain_sentence(day):
    day.service.down = True
    ok, line = await day.agenda.word("messages", "today")
    assert not ok and line and "Traceback" not in line and day.cards == []


@pytest.mark.asyncio
async def test_the_tool_draws_a_day_without_opening_or_offering_anything(day):
    day.service.answers["events"] = {"events": [], "calendars": []}
    assert (await day.agenda.show(DAY))[0] is False
    assert day.live() == [] and day.urls == []
    assert "fresh" not in day.service.calls("events")[0]


# -- Join --

@pytest.mark.asyncio
async def test_join_opens_the_call_in_its_window_and_points_at_the_button(day):
    assert await day.agenda.card_action(today.CARD_ID, REVIEW["ref"], "join") is True
    await until(lambda: day.pointed)
    assert day.opened == [MEET] and day.pointed == [(MEET, "meet", {"tab-1"})]      # not the tabs of before
    assert day.lines == [("Opening Meet. Joining is yours.", True)]
    day.opens_as = "brought back"
    await day.agenda.card_action(today.CARD_ID, REVIEW["ref"], "join")
    await until(lambda: len(day.pointed) == 2)
    assert day.pointed[1] == (MEET, "meet", frozenset())                       # its window is one of them


@pytest.mark.asyncio
async def test_join_on_the_card_ends_the_line_of_the_same_meeting_and_only_when_the_call_opened(day):
    lunch = event(4, "Team lunch", at(10), at(11), place="Canteen", guests=3)
    day.service.answers["events"]["events"] = [REVIEW, lunch]
    day.now = at(9, 56)
    await day.agenda.meeting()
    opens, day.agenda._open_call = day.agenda._open_call, lambda url: 1 / 0
    await day.agenda.card_action(today.CARD_ID, REVIEW["ref"], "join")
    assert len(day.live()) == 2                                                # it would not open: the line is wanted
    day.agenda._open_call = opens
    await day.agenda.card_action(today.CARD_ID, REVIEW["ref"], "join")
    assert day.lines_of() == ["Team lunch in 4 min · Canteen"]
    assert await day.agenda.meeting() is False and len(day.live()) == 1        # and it is not said again


@pytest.mark.asyncio
async def test_a_line_does_not_come_for_a_call_they_joined_from_the_card_before(planning):
    day = planning
    day.now = at(9, 50)
    await day.agenda.card_action(today.CARD_ID, REVIEW["ref"], "join")
    assert day.opened == [MEET]
    await day.agenda.plan()
    day.now = at(9, 55)
    assert await day.agenda.meeting() is False and day.live() == []
    day.service.answers["events"]["events"] = [{**REVIEW, "start": at(10, 30), "end": at(11)}]
    day.now = at(10, 25)
    assert await day.agenda.meeting() is True                                  # it was moved: that is another one


@pytest.mark.asyncio
async def test_join_on_the_line_keeps_the_line_when_another_press_may_do_it(day):
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True
    [n] = day.live()
    day.service.down = True
    await day.notices.action(n["id"], "join")
    assert day.live() and day.lines[-1][1] is False
    day.service.down = False
    opens, day.agenda._open_call = day.agenda._open_call, lambda url: 1 / 0
    await day.notices.action(n["id"], "join")
    assert day.live() and day.lines[-1][0].startswith("Meet would not open")
    day.agenda._open_call = opens
    await day.notices.action(n["id"], "join")
    assert day.opened == [MEET] and day.live() == []


@pytest.mark.asyncio
@pytest.mark.parametrize("found, said", [(None, agenda.GONE), ({**REVIEW, "call": None}, agenda.NO_CALL)])
async def test_join_on_the_line_of_a_meeting_that_has_no_call_any_more_ends_it(day, found, said):
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True
    day.service.answers["event"] = {"event": found}
    await day.notices.action(day.live()[0]["id"], "join")
    assert day.lines[-1] == (said, False) and day.live() == [] and day.opened == []


@pytest.mark.asyncio
@pytest.mark.parametrize("found, said", [
    ({**REVIEW, "call": {"service": "meet", "url": "https://meet.google.com.example.com/abc-defg"}}, agenda.NO_CALL),
    (SYNC, agenda.NO_CALL), (None, agenda.GONE)])
async def test_only_a_call_on_a_known_service_is_opened(day, found, said):
    day.service.answers["event"] = {"event": found}
    await day.agenda.card_action(today.CARD_ID, REVIEW["ref"], "join")
    assert day.opened == [] and day.lines == [(said, False)]


@pytest.mark.asyncio
async def test_a_call_that_does_not_open_is_said_without_its_address(day, capsys):
    def broken(url):
        raise RuntimeError(url)
    day.agenda._open_call = broken
    await day.agenda.join(REVIEW["ref"])
    assert day.lines[-1] == ("Meet would not open. A press on the meeting opens its page, which has the link.", False)

    def missing(url):
        raise calls.WillNotOpen("chromium is not installed")
    day.agenda._open_call = missing
    day.service.answers["event"] = {"event": {**REVIEW, "url": None}}          # it has no page to go to
    await day.agenda.join(REVIEW["ref"])
    assert day.lines[-1] == ("Meet would not open: chromium is not installed.", False)
    out = capsys.readouterr()
    assert MEET not in repr(day.lines) + out.out + out.err and day.pointed == []


@pytest.mark.asyncio
async def test_the_other_cards_buttons_are_left_to_connections(day):
    assert await day.agenda.card_action(cardmake.CONNECTED_ID, "conn:slack:w1", "disconnect") is False
    assert await day.agenda.card_action(cardmake.UNREAD_ID, "msg:x", "open") is False
    assert await day.agenda.card_action(cardmake.CONNECTED_ID, "add:calendar", "connect") is True
    assert day.lines_of() == [agenda.WHICH]


# -- connecting --

@pytest.mark.asyncio
async def test_choosing_google_walks_through_its_pages(day):
    day.service.answers["add_connection"] = {"id": "calendar:c1", "service": "calendar", "state": "setup"}
    assert await day.agenda.word("connect", "calendar") == (True, agenda.WHICH)
    [n] = day.live()
    await day.notices.action(n["id"], "google")
    await until(lambda: day.setups == [("calendar:c1", "google")])
    assert day.service.calls("add_connection") == [{"service": "calendar"}]
    await until(lambda: "“Work” is connected." in day.lines_of())


@pytest.mark.asyncio
async def test_naming_the_service_skips_the_question(day):
    day.service.answers["add_connection"] = {"id": "calendar:c1", "service": "calendar", "state": "setup"}
    ok, line = await day.agenda.word("connect", "calendar", "outlook")
    assert ok and line == "Setting up your calendar. I will say each step."
    await until(lambda: day.setups == [("calendar:c1", "outlook")])


def _connects(day, state="ok", note="", name="Work"):
    row = {"id": "calendar:c1", "service": "calendar", "state": state, "note": note, "name": name}
    day.service.answers["add_connection"] = {**row, "state": "setup"}

    def stored(args):
        day.service.answers["connections"] = {"connections": [row]}
        return {"stored": True}
    day.service.answers["store_secret"] = stored


@pytest.mark.asyncio
async def test_another_calendar_is_connected_from_what_was_copied_and_the_link_is_said_nowhere(day, capsys):
    _connects(day)
    day.agenda.choose()
    await day.notices.action(day.live()[0]["id"], "link")
    [n] = day.live()
    assert n["line"] == agenda.COPY_LINK
    day.copied = "https://example.com/a-page"
    await day.notices.action(n["id"], "use")
    assert day.lines_of() == [agenda.NOT_A_LINK]                        # the question stands, and nothing was stored
    assert day.service.calls("store_secret") == []
    day.copied = LINK
    await day.notices.action(n["id"], "use")
    assert day.service.calls("store_secret") == [{"connection": "calendar:c1", "name": "link", "value": LINK}]
    assert "“Work” is connected. Say today." in day.lines_of()
    out = capsys.readouterr()
    everything = repr(day.wires) + repr(day.lines) + repr(day.cards) + out.out + out.err
    assert "private-" not in everything and "0123456789abcdef" not in everything


@pytest.mark.asyncio
async def test_a_link_that_leads_nowhere_leaves_no_connection_behind(day):
    _connects(day, "error", "That link does not lead to a calendar.")
    assert await day.agenda.take_link(LINK) is False
    assert day.lines_of() == ["That link does not lead to a calendar."] and day.live()[0]["tone"] == "error"
    assert day.service.calls("remove_connection") == [{"id": "calendar:c1"}]


@pytest.mark.asyncio
async def test_a_calendar_that_was_not_reached_says_so_until_it_is(day):
    row = {"id": "calendar:c1", "service": "calendar", "name": "Work", "state": "ok", "note": ""}
    _connects(day, "setup", "I can't reach that calendar yet. I'll keep trying.")
    await day.agenda.take_link(LINK)
    await day.agenda.push({"push": "connection", "connection": {**row, "state": "setup"}})
    assert day.lines_of() == ["I can't reach that calendar yet. I'll keep trying."]
    await day.agenda.push({"push": "connection", "connection": row})
    [n] = day.live()
    assert (n["line"], n["tone"], n["ttl"]) == ("“Work” is connected. Say today.", "done", 30)
    await day.agenda.take_link(LINK)
    await day.agenda.push({"push": "connection", "connection": {**row, "state": "error", "note": "Gone."}})
    assert "I can't reach that calendar yet. I'll keep trying." not in day.lines_of()   # what is wrong is said once


@pytest.mark.asyncio
async def test_a_calendar_that_was_read_while_the_last_answer_was_on_its_way_is_not_called_unreached(day):
    row = {"id": "calendar:c1", "service": "calendar", "name": "Work", "state": "ok", "note": ""}
    _connects(day, "setup", "I can't reach that calendar yet. I'll keep trying.")
    became = day.agenda._became

    async def late(*which):
        found = await became(*which)
        day.service.answers["connections"] = {"connections": [row]}
        await day.agenda.push({"push": "connection", "connection": row})
        return found
    day.agenda._became = late
    assert await day.agenda.take_link(LINK) is True
    assert day.lines_of() == ["“Work” is connected. Say today."]


@pytest.mark.asyncio
async def test_a_service_that_does_not_answer_may_have_the_link_so_nothing_is_taken_away(day):
    held = {"id": "calendar:c1", "service": "calendar", "state": "setup", "steps": [], "note": "", "name": "Calendar"}

    def silent(_args):
        day.service.answers["connections"] = {"connections": [held]}
        raise connect_watch.NoAnswer("no answer")
    day.service.answers["add_connection"] = held
    day.service.answers["store_secret"] = silent
    assert await day.agenda.take_link(LINK) is False
    assert day.lines_of() == [connect_watch.SILENT] and day.service.calls("remove_connection") == []
    held |= {"state": "ok", "name": "Work"}                                   # it had it, and says so when it is back
    day.agenda.joined()
    await until(lambda: day.lines_of() == ["“Work” is connected. Say today."])


@pytest.mark.asyncio
async def test_a_service_that_does_not_even_make_the_connection_says_so_and_leaves_nothing_to_wait_for(day):
    def silent(_args):
        raise connect_watch.NoAnswer("no answer")
    day.service.answers["add_connection"] = silent
    assert await day.agenda.take_link(LINK) is False
    assert day.lines_of() == [connect_watch.SILENT] and day.live()[0]["tone"] == "error"
    assert day.agenda._awaited == {} and day.service.calls("remove_connection") == []


@pytest.mark.asyncio
async def test_a_service_that_goes_away_once_the_link_is_stored_is_no_failure(day):
    _connects(day, "setup")
    stored = day.service.answers["store_secret"]

    def last(args):
        stored(args)
        day.service.down = True
        return {"stored": True}
    day.service.answers["store_secret"] = last
    assert await day.agenda.take_link(LINK) is False
    [n] = day.live()
    assert (n["line"], n["tone"]) == (agenda.STORED, "step") and day.service.calls("remove_connection") == []
    day.service.down = False
    dead = {"id": "calendar:c1", "service": "calendar", "state": "error", "name": "Calendar",
            "note": "That link does not lead to a calendar."}
    day.service.answers["connections"] = {"connections": [dead]}
    day.agenda.joined()
    await until(lambda: agenda.STORED not in day.lines_of())
    [n] = day.live()                                                          # what is wrong is said, and once
    assert "That link does not lead to a calendar." in n["line"] and n["tone"] == "error"


@pytest.mark.asyncio
async def test_a_calendar_that_was_disconnected_while_it_was_waited_for_ends_without_a_word(day):
    _connects(day, "setup", "I can't reach that calendar yet. I'll keep trying.")
    await day.agenda.take_link(LINK)
    await day.agenda.push({"push": "connection", "connection": {"id": "calendar:c1", "service": "calendar", "state": "off"}})
    assert day.live() == [] and day.agenda._awaited == {}
    day.service.answers["store_secret"] = lambda _a: day.service.answers.update(connections={"connections": []}) or {}
    assert await day.agenda.take_link(LINK) is False                          # and while it was looked at
    assert day.live() == []


@pytest.mark.asyncio
async def test_what_went_wrong_is_put_away_by_the_next_try(day):
    _connects(day, "error", "That link does not lead to a calendar.")
    await day.agenda.take_link(LINK)
    _connects(day)
    assert await day.agenda.take_link(LINK) is True
    assert day.lines_of() == ["“Work” is connected. Say today."]
    day.service.answers["connections"] = {"connections": []}
    day.agenda._setup = lambda *a: {"ok": False, "say": "I did not see the calendar's private link, so I stopped."}
    await day.agenda.word("connect", "calendar", "google")
    await until(lambda: "I did not see the calendar's private link, so I stopped." in day.lines_of())
    await until(lambda: day.agenda._failure)
    day.agenda._setup = lambda *a: {"ok": True, "say": "“Work” is connected."}
    await day.agenda.word("connect", "calendar", "google")
    assert "I did not see the calendar's private link, so I stopped." not in day.lines_of()


@pytest.mark.asyncio
async def test_a_walk_whose_calendar_was_not_reached_yet_says_so_when_it_is(day):
    row = {"id": "calendar:c1", "service": "calendar", "name": "Work", "state": "setup", "steps": [], "note": ""}
    day.service.answers["add_connection"] = row
    waits = "The private link is stored. I can't reach that calendar yet. I'll keep trying."

    def walk(*_a):
        day.service.answers["connections"] = {"connections": [row]}
        return {"ok": False, "waits": True, "say": waits}
    day.agenda._setup = walk
    await day.agenda.word("connect", "calendar", "google")
    await until(lambda: day.agenda._awaited)
    [n] = day.live()
    assert (n["line"], n["tone"]) == (waits, "step") and day.service.calls("remove_connection") == []
    await day.agenda.push({"push": "connection", "connection": {**row, "state": "ok"}})
    assert day.lines_of() == ["“Work” is connected. Say today."]


@pytest.mark.asyncio
async def test_the_question_which_calendar_stands_once_and_goes_when_it_is_answered(day):
    day.service.answers["events"] = {"events": [], "calendars": []}
    for _ in range(3):
        await day.agenda.word("messages", "today")
    assert day.lines_of() == [agenda.WHICH]
    await day.notices.action(day.live()[0]["id"], "link")
    assert day.lines_of() == [agenda.COPY_LINK] and day.live()[0]["ttl"] > 0
    _connects(day)
    assert await day.agenda.take_link(LINK) is True                            # pasted into the pill instead
    assert day.lines_of() == ["“Work” is connected. Say today."]


@pytest.mark.asyncio
async def test_a_link_pasted_during_a_walk_has_its_own_connection_and_ends_the_walk_without_a_word(day):
    going = threading.Event()

    def walk(connection, provider, say, cancelled):
        say("Google Calendar's settings are open.")
        going.set()
        while not cancelled():
            time.sleep(0.01)
        return {"ok": False, "say": "I did not see the calendar's private link, so I stopped."}
    day.agenda._setup = walk
    ids = iter(["calendar:c1", "calendar:c2"])
    rows = {}

    def add(_args):
        cid = next(ids)
        rows[cid] = {"id": cid, "service": "calendar", "state": "setup", "note": "", "name": "Calendar",
                     "steps": [{"id": "link", "say": "Give me this calendar's private link."}]}
        return rows[cid]
    day.service.answers["add_connection"] = add
    day.service.answers["connections"] = lambda _a: {"connections": list(rows.values())}
    day.service.answers["remove_connection"] = lambda a: rows.pop(a["id"]) and {}
    day.service.answers["store_secret"] = lambda a: rows[a["connection"]].update(state="ok", name="Work") or {}
    await day.agenda.word("connect", "calendar", "google")
    await until(going.is_set)
    assert await day.agenda.take_link(LINK) is True
    assert [c["connection"] for c in day.service.calls("store_secret")] == ["calendar:c2"]
    await until(lambda: list(rows) == ["calendar:c2"])                         # the walk's own, empty, is gone
    assert day.lines_of() == ["“Work” is connected. Say today."]


@pytest.mark.asyncio
async def test_a_link_that_is_read_late_ends_the_walk_of_then_and_no_other(day):
    going = threading.Event()

    def walk(connection, provider, say, cancelled):
        going.set()
        while not cancelled():
            time.sleep(0.01)
        return {"ok": False, "say": "Setup stopped."}
    day.agenda._setup = walk
    row = {"id": "calendar:c2", "service": "calendar", "name": "Work", "state": "setup", "steps": [], "note": "Not yet."}
    day.service.answers["connections"] = {"connections": [row]}
    ids = iter(["calendar:c1", "calendar:c2", "calendar:c3"])                 # the walk's, the link's, the next walk's
    day.service.answers["add_connection"] = lambda _a: {**row, "id": next(ids)}
    await day.agenda.word("connect", "calendar", "google")
    await until(going.is_set)
    first = day.says.walking("calendar")
    assert await day.agenda.take_link(LINK) is False and not first.cancel.is_set()     # not read yet: the walk goes on
    first.cancel.set()
    await until(lambda: day.says.walking("calendar") is None)
    going.clear()
    await day.agenda.word("connect", "calendar", "outlook")                   # and later another one is begun
    await until(going.is_set)
    await day.agenda.push({"push": "connection", "connection": {**row, "state": "ok"}})
    assert "“Work” is connected. Say today." in day.lines_of()
    assert not day.says.walking("calendar").cancel.is_set()
    day.says.close()


@pytest.mark.asyncio
async def test_only_the_same_calendar_and_one_that_never_worked_make_way(day):
    _connects(day)
    dead = {"state": "error", "note": "It no longer works."}
    day.service.answers["events"] = {"events": [], "calendars": [
        *calendars(account="aa"), *calendars(connection="calendar:c3", account="bb", **dead),       # only the name is his
        *calendars(connection="calendar:c4", account="", **dead), *calendars(connection="calendar:c5", as_of=0, **dead)]}
    assert await day.agenda.take_link(LINK) is True
    assert day.service.calls("remove_connection") == [{"id": "calendar:c5"}]
    assert day.lines_of() == ["“Work” is connected. Say today."]              # nothing that worked before was replaced


@pytest.mark.asyncio
async def test_a_calendar_connected_again_takes_the_place_of_the_one_whose_link_stopped_working(day):
    dead = "The private link of this calendar no longer works. Connect it again."
    _connects(day)
    kept = calendars(connection="calendar:c0", state="error", note=dead, account="aa") + calendars(account="aa") + \
        calendars(connection="calendar:c7", name="Home", state="error", note=dead, account="bb")
    day.service.answers["events"] = {"events": [], "calendars": kept}
    assert await day.agenda.take_link(LINK) is True
    assert day.service.calls("remove_connection") == [{"id": "calendar:c0"}]   # Home is another calendar
    assert day.lines_of() == ["“Work” is connected again. Say today."]
    day.service.answers["events"] = {"events": [], "calendars": kept}
    day.service.answers["add_connection"] = {"id": "calendar:c1", "service": "calendar", "state": "setup"}
    await day.agenda.word("connect", "calendar", "google")                    # the walk does the same
    await until(lambda: len(day.service.calls("remove_connection")) == 2)


@pytest.mark.asyncio
@pytest.mark.parametrize("heard", ["pushed", "joined"])
async def test_a_calendar_that_stops_working_after_it_was_connected_again_goes_then(planning, ticking, heard):
    day = planning
    old, new = calendars(connection="calendar:c0", account="aa"), calendars(account="aa")
    other = calendars(connection="calendar:c7", name="Home", account="bb")
    day.service.answers["events"] = {"events": [], "calendars": old + new + other}
    _connects(day)
    assert await day.agenda.take_link(LINK) is True                           # its old link still worked just then
    assert day.service.calls("remove_connection") == []

    async def stops(row):
        row |= {"state": "error", "note": "The private link of this calendar no longer works. Connect it again."}
        if heard == "joined":                                                 # agentd was away when it was said
            day.planned.clear()
            day.agenda.joined()
            await until(lambda: day.planned)
        else:
            await day.agenda.push({"push": "connection", "connection": {
                "id": row["connection"], "service": "calendar", "state": "error", "note": row["note"]}})
    await stops(other[0])
    assert day.service.calls("remove_connection") == []                       # nothing stands in its place
    await stops(old[0])
    assert day.service.calls("remove_connection") == [{"id": "calendar:c0"}]


@pytest.mark.asyncio
async def test_a_link_that_does_not_work_says_so_though_its_calendar_is_here_already(day):
    _connects(day, "error", "That link does not lead to a calendar.")
    day.service.answers["events"] = {"events": [], "calendars": calendars(connection="calendar:c0", account="aa")
                                     + calendars(account="aa", state="error", as_of=0)}
    stored = day.service.answers["store_secret"]

    async def pushed():
        await day.agenda.push({"push": "connection", "connection": {
            "id": "calendar:c1", "service": "calendar", "state": "error", "note": "No."}})
        assert day.service.calls("remove_connection") == []                   # it is being looked at: that one says it
    pushes = []
    day.service.answers["store_secret"] = lambda a: pushes.append(asyncio.ensure_future(pushed())) or {"state": "setup"}
    row = {"id": "calendar:c1", "service": "calendar", "state": "setup"}
    day.service.answers["connections"] = {"connections": [row]}
    taking = asyncio.ensure_future(day.agenda.take_link(LINK))
    await until(lambda: pushes and pushes[0].done())
    pushes[0].result()
    stored(None)
    assert await taking is False and day.lines_of() == ["That link does not lead to a calendar."]


@pytest.mark.asyncio
async def test_a_walk_that_finds_that_no_new_calendar_is_needed_leaves_no_connection(day):
    day.service.answers["add_connection"] = {"id": "calendar:c1", "service": "calendar", "state": "setup"}
    day.service.answers["connections"] = lambda _a: {"connections": [
        {"id": "calendar:c1", "service": "calendar", "state": "setup", "steps": []}]}
    day.agenda._setup = lambda *a: {"ok": True, "say": "today already opens that page.", "drop": True}
    await day.agenda.word("connect", "calendar", "google")
    await until(lambda: day.service.calls("remove_connection") == [{"id": "calendar:c1"}])
    assert "today already opens that page." in day.lines_of()


@pytest.mark.asyncio
async def test_a_calendar_that_is_connected_already_is_said_and_not_kept_twice(day):
    _connects(day)
    day.service.errors["store_secret"] = ("That calendar is already connected.", "refused")
    assert await day.agenda.take_link(LINK) is False
    assert day.lines_of() == ["That calendar is already connected."]
    assert (day.live()[0]["tone"], day.live()[0]["ttl"]) == ("step", 30)      # nothing is wrong, so it goes by itself
    assert day.service.calls("remove_connection") == [{"id": "calendar:c1"}]
    day.service.errors["store_secret"] = (calendar_setup.AGAIN, "refused")     # it is here, and did not work
    assert await day.agenda.take_link(LINK) is False
    [n] = day.live()
    assert (n["line"], n["tone"], n["ttl"]) == (calendar_setup.AGAIN, "step", 30)


@pytest.mark.asyncio
@pytest.mark.parametrize("state, note, line, tone", [
    ("ok", "", "“Work” is connected. Say today.", "done"),
    ("error", "That is not a calendar any more.", "That is not a calendar any more.", "error"),
    ("error", "", "The private link of this calendar no longer works. Connect it again.", "error")])
async def test_a_calendar_that_is_here_and_is_looked_at_again_says_how_that_went(
        day, monkeypatch, state, note, line, tone):
    monkeypatch.setattr(agenda, "POLL_SECONDS", 0.01)
    monkeypatch.setattr(agenda, "HELD_SECONDS", 0.1)
    held = {"id": "calendar:c0", "service": "calendar", "name": "Work", "state": "error",
            "note": "The private link of this calendar no longer works. Connect it again."}
    day.service.answers["add_connection"] = {"id": "calendar:c1", "service": "calendar", "state": "setup"}
    day.service.answers["connections"] = {"connections": [held]}
    day.service.errors["store_secret"] = (calendar_setup.AGAIN, "refused", "calendar:c0")
    taking = asyncio.ensure_future(day.agenda.take_link(LINK))
    await until(lambda: day.service.calls("remove_connection"))
    await asyncio.sleep(0.03)
    assert day.lines_of() == [calendar_setup.AGAIN]                           # what was wrong is not the answer yet
    if state == "ok" or note:
        held |= {"state": state, "note": note}                                # what the look found
    assert await taking is (state == "ok")
    [n] = day.live()
    assert (n["line"], n["tone"]) == (line, tone)
    assert day.service.calls("remove_connection") == [{"id": "calendar:c1"}]  # the one that was here is never let go
    assert LINK not in repr(day.wires) + repr(day.lines)
    if state != "ok":                                                         # a slow look: it did work after all
        await day.agenda.push({"push": "connection", "connection": {**held, "state": "ok", "note": ""}})
        assert day.lines_of() == ["“Work” is connected. Say today."]


@pytest.mark.asyncio
async def test_a_calendar_that_cannot_be_reached_yet_is_kept_and_is_no_place_for_the_next_link(day):
    _connects(day, "setup", "I can't reach that calendar yet. I'll keep trying.")
    assert await day.agenda.take_link(LINK) is False
    assert day.lines_of() == ["I can't reach that calendar yet. I'll keep trying."]
    assert day.live()[0]["tone"] == "step"                                    # it is not over, so it is no error
    assert day.service.calls("remove_connection") == []
    held = {"id": "calendar:c1", "service": "calendar", "state": "setup", "steps": [], "note": "", "name": "Calendar"}
    day.service.answers["connections"] = {"connections": [held]}
    day.service.answers["add_connection"] = {**held, "id": "calendar:c2"}
    day.service.answers["store_secret"] = lambda args: day.service.answers.update(
        connections={"connections": [held, {**held, "id": "calendar:c2", "state": "ok"}]}) or {"stored": True}
    assert await day.agenda.take_link(LINK) is True
    assert [c["connection"] for c in day.service.calls("store_secret")] == ["calendar:c1", "calendar:c2"]


# -- several calendars, and a service that is away, while one is connected --

OTHER = "https://calendar.example.com/ical/alex%40acme.example/private-fedcba9876543210fedcba9876543210/basic.ics"
NOT_YET = "I can't reach that calendar yet. I'll keep trying."
DEAD = "That link does not lead to a calendar."
GAVE_UP = "I did not see the calendar's private link, so I stopped."


@pytest.fixture
def calendar_rows(day, monkeypatch):
    """The service's calendar connections by id. A link that is given is stored, and `came[link]` says what the service
    finds behind it: a state, a note and a name."""
    monkeypatch.setattr(agenda, "POLL_SECONDS", 0.01)
    monkeypatch.setattr(agenda, "HELD_SECONDS", 0.0)
    rows, numbers = {}, iter(range(1, 50))
    day.came = {LINK: {"state": "ok", "name": "Work"}, OTHER: {"state": "ok", "name": "Home"}}

    def add(_args):
        cid = f"calendar:c{next(numbers)}"
        rows[cid] = {"id": cid, "service": "calendar", "state": "setup", "note": "", "name": "Calendar",
                     "steps": [{"id": "link", "say": "Give me this calendar's private link."}]}
        return dict(rows[cid])

    def store(args):
        rows[args["connection"]].update(steps=[], **day.came[args["value"]])
        return {"stored": True}
    day.service.answers |= {"add_connection": add, "store_secret": store,
                            "connections": lambda _a: {"connections": [dict(r) for r in rows.values()]},
                            "remove_connection": lambda a: rows.pop(a["id"], None) and {}}
    return rows


async def _news(day, row, **more):
    """The service pushes what became of a connection, and agentd hands it on as it does."""
    row |= more
    for listens in (day.says, day.agenda):
        await listens.push({"push": "connection", "connection": dict(row)})


@pytest.fixture
def walk(day):
    """A walk that goes on until `walk.ends(result)`. What it does before is done by `walk.first(connection)`."""
    class Walk:
        def __init__(self):
            self.going, self.end, self.result = threading.Event(), threading.Event(), {}
            self.first = lambda connection: None

        def __call__(self, connection, _provider, _say, cancelled):
            self.first(connection)
            self.going.set()
            while not self.end.is_set() and not cancelled():
                time.sleep(0.005)
            return self.result if self.end.is_set() else {"ok": False, "say": "Setup stopped."}

        async def begins(self):
            await day.agenda.word("connect", "calendar", "google")
            await until(self.going.is_set)

        async def ends(self, **result):
            self.result = result
            self.end.set()
            await until(lambda: day.says.walking("calendar") is None and not day.says._background)
    day.agenda._setup = Walk()
    return day.agenda._setup


@pytest.mark.asyncio
async def test_a_link_that_is_given_twice_has_one_line(day, calendar_rows):
    day.came[LINK] = {"state": "setup", "note": NOT_YET}
    await day.agenda.take_link(LINK)
    day.service.errors["store_secret"] = (calendar_setup.AGAIN, "refused", "calendar:c1")
    assert await day.agenda.take_link(LINK) is False
    assert day.lines_of() == [NOT_YET]
    await _news(day, calendar_rows["calendar:c1"], state="ok", note="", name="Work")
    assert day.lines_of() == ["“Work” is connected. Say today."] and day.agenda._awaited == {}
    day.notices.dismiss(day.live()[0]["id"])
    day.agenda.joined()                                                       # nothing is left to say it again later
    await until(lambda: not day.says._background)
    assert day.live() == []


@pytest.mark.asyncio
async def test_a_link_given_again_while_it_is_looked_at_is_answered_once(day, calendar_rows):
    day.came[LINK] = {"state": "setup"}
    first = asyncio.ensure_future(day.agenda.take_link(LINK))
    await until(lambda: day.service.calls("store_secret"))
    day.service.errors["store_secret"] = (calendar_setup.AGAIN, "refused", "calendar:c1")
    second = asyncio.ensure_future(day.agenda.take_link(LINK))
    await until(lambda: day.lines_of() == [calendar_setup.AGAIN])
    calendar_rows["calendar:c1"] |= {"state": "ok", "name": "Work"}
    assert await asyncio.gather(first, second) == [True, True]
    assert day.lines_of() == ["“Work” is connected. Say today."] and list(calendar_rows) == ["calendar:c1"]


@pytest.mark.asyncio
async def test_the_link_a_walk_has_stored_can_be_pasted_too(day, calendar_rows, walk):
    walk.first = lambda cid: calendar_rows[cid].update(state="setup", note=NOT_YET, steps=[])
    await walk.begins()
    day.service.errors["store_secret"] = (calendar_setup.AGAIN, "refused", "calendar:c1")
    assert await day.agenda.take_link(LINK) is False
    await until(lambda: day.says.walking("calendar") is None and not day.says._background)     # its work is done
    assert day.lines_of() == [NOT_YET] and list(calendar_rows) == ["calendar:c1"]
    await _news(day, calendar_rows["calendar:c1"], state="ok", note="", name="Work")
    assert day.lines_of() == ["“Work” is connected. Say today."]


@pytest.mark.asyncio
async def test_the_warning_about_a_calendar_goes_when_its_link_is_given_again(day, calendar_rows):
    await day.agenda.take_link(LINK)
    day.notices.dismiss(day.live()[0]["id"])
    await _news(day, calendar_rows["calendar:c1"], state="error", note=DEAD)
    assert day.lines_of() == [f"Calendar: Work: {DEAD}"]
    day.service.errors["store_secret"] = (calendar_setup.AGAIN, "refused", "calendar:c1")
    assert await day.agenda.take_link(LINK) is False
    assert day.lines_of() == [DEAD]


@pytest.mark.asyncio
@pytest.mark.parametrize("away", [False, True], ids=["answers", "is still away"])
@pytest.mark.parametrize("has", ["the link", "no link"])
async def test_a_walk_that_the_service_left_alone_is_asked_after(day, calendar_rows, walk, away, has):
    """The service was started anew while the walk gave it the link, and the walk could not tell whether it has it."""
    if has == "the link":
        walk.first = lambda cid: calendar_rows[cid].update(steps=[])
    await walk.begins()
    day.service.down = away
    await walk.ends(ok=False, say="Connections are not running yet. Setup stopped.")
    if away:
        assert day.lines_of() == ["Connections are not running yet. Setup stopped."]
        day.service.down = False
        day.agenda.joined()
        await until(lambda: not day.says._background)
    [n] = day.live()
    if has == "no link":
        assert (n["line"], n["tone"]) == (agenda.NOT_STORED, "error") and day.agenda._awaited == {}
        return
    assert (n["line"], n["tone"]) == (agenda.STORED, "step") and list(calendar_rows) == ["calendar:c1"]
    await _news(day, calendar_rows["calendar:c1"], state="ok", name="Work")
    assert day.lines_of() == ["“Work” is connected. Say today."]


@pytest.mark.asyncio
async def test_a_walk_whose_link_was_wrong_leaves_nothing_in_the_way_of_the_next(day, calendar_rows, walk):
    walk.first = lambda cid: calendar_rows[cid].update(state="error", note=DEAD, steps=[])
    await walk.begins()
    dead = calendar_rows["calendar:c1"]
    await walk.ends(ok=False, say=f"The calendar could not be read: “{DEAD}”")
    assert calendar_rows == {} and day.lines_of() == [f"The calendar could not be read: “{DEAD}”"]
    await day.says.push({"push": "connection", "connection": dead})           # late, and it was said
    assert day.lines_of() == [f"The calendar could not be read: “{DEAD}”"]


@pytest.mark.asyncio
@pytest.mark.parametrize("state", ["setup", "ok"])
async def test_a_walks_own_calendar_is_not_lost_when_another_one_is_connected(day, calendar_rows, walk, state):
    walk.first = lambda cid: calendar_rows[cid].update(state=state, name="Work", steps=[])
    await walk.begins()
    assert await day.agenda.take_link(OTHER) is True
    await until(lambda: day.says.walking("calendar") is None and not day.says._background)
    assert list(calendar_rows) == ["calendar:c1", "calendar:c2"]
    if state == "setup":
        assert day.lines_of() == ["“Home” is connected. Say today."]
        await _news(day, calendar_rows["calendar:c1"], state="ok")
    assert day.lines_of() == ["“Home” is connected. Say today.", "“Work” is connected. Say today."]


@pytest.mark.asyncio
async def test_a_question_and_an_error_about_another_calendar_stay_when_an_earlier_one_is_read(day, calendar_rows):
    day.came = {LINK: {"state": "setup", "note": NOT_YET}, OTHER: {"state": "error", "note": DEAD}}
    await day.agenda.take_link(LINK)
    await day.agenda.take_link(OTHER)
    day.agenda.choose()
    await _news(day, calendar_rows["calendar:c1"], state="ok", note="", name="Work")
    assert day.lines_of() == ["“Work” is connected. Say today.", DEAD, agenda.WHICH]


@pytest.mark.asyncio
@pytest.mark.parametrize("lost", ["before it was asked", "after it was asked", "with no connection"])
async def test_a_link_that_was_never_stored_is_said_to_be_when_the_service_is_back(day, calendar_rows, lost):
    def dies(_args):
        day.service.down = True
        raise connect_watch.NoAnswer("closed") if lost.startswith("after") else ConnectUnavailable("not there")
    works = day.service.answers["store_secret"]
    day.service.answers["store_secret"] = dies
    day.service.down = lost == "with no connection"
    assert await day.agenda.take_link(LINK) is False
    assert day.lines_of() == [connect_watch.SILENT if lost.startswith("after") else connect_watch.DOWN]
    day.service.down = False
    day.agenda.joined()
    await until(lambda: not day.says._background)
    [n] = day.live()
    assert (n["line"], n["tone"]) == (agenda.NOT_STORED, "error") and day.agenda._awaited == {}
    day.service.answers["store_secret"] = works
    assert await day.agenda.take_link(LINK) is True                           # and the next try is all there is then
    assert day.lines_of() == ["“Work” is connected. Say today."] and list(calendar_rows) == ["calendar:c1"]


@pytest.mark.asyncio
@pytest.mark.parametrize("again", [LINK, OTHER], ids=["the same link", "another link"])
@pytest.mark.parametrize("found", ["read", "not yet"])
async def test_a_try_that_failed_is_no_error_when_the_service_has_that_link_after_all(
        day, calendar_rows, capsys, again, found):
    """It stored the link and was started anew before it said so. The person gives one again while it is away."""
    if found == "not yet":
        day.came[LINK] = {"state": "setup", "note": NOT_YET}
    works = day.service.answers["store_secret"]

    def dies(args):
        works(args)
        day.service.down = True
        raise connect_watch.NoAnswer("closed")
    day.service.answers["store_secret"] = dies
    await day.agenda.take_link(LINK)
    await day.agenda.take_link(again)
    assert day.lines_of() == [connect_watch.SILENT, connect_watch.DOWN]
    day.service.down = False
    day.agenda.joined()
    await until(lambda: not day.says._background)
    first = "“Work” is connected. Say today." if found == "read" else NOT_YET
    assert day.lines_of() == ([first] if again == LINK else [first, agenda.NOT_STORED])
    if found == "not yet":
        await _news(day, calendar_rows["calendar:c1"], state="ok", note="", name="Work")
        assert day.lines_of()[0] == "“Work” is connected. Say today." and len(day.live()) == (1 if again == LINK else 2)
    out = capsys.readouterr()
    for link in (LINK, again):                                                # neither is kept, nor put in words
        assert link not in repr(vars(day.agenda)) + repr(day.wires) + out.out + out.err


@pytest.mark.asyncio
async def test_what_is_wrong_with_a_calendar_that_is_here_stays_until_it_works(day, calendar_rows):
    await day.agenda.take_link(LINK)
    day.notices.dismiss(day.live()[0]["id"])
    await _news(day, calendar_rows["calendar:c1"], state="error", note=DEAD)
    day.service.errors["store_secret"] = (calendar_setup.AGAIN, "refused", "calendar:c1")
    assert await day.agenda.take_link(LINK) is False

    async def wakes():
        day.agenda.joined()
        await until(lambda: not day.says._background)
        return [(n["line"], n["tone"]) for n in day.live()]
    assert await wakes() == [(DEAD, "error")]
    await _news(day, calendar_rows["calendar:c1"], note="That calendar is too big to keep a copy of.")
    assert await wakes() == [("That calendar is too big to keep a copy of.", "error")]
    await _news(day, calendar_rows["calendar:c1"], state="ok", note="")
    assert await wakes() == [("“Work” is connected. Say today.", "done")]


@pytest.mark.asyncio
@pytest.mark.parametrize("warning", ["up", "put away"])
async def test_a_calendar_that_is_still_broken_is_said_to_be_when_the_service_went_away_meanwhile(
        day, calendar_rows, warning):
    """The person gives its link again, and the service is started anew before the look at it is over."""
    await day.agenda.take_link(LINK)
    day.notices.dismiss(day.live()[0]["id"])
    await _news(day, calendar_rows["calendar:c1"], state="error", note=DEAD)
    if warning == "put away":
        day.notices.dismiss(day.live()[0]["id"])
    connections = day.service.answers["connections"]

    def held(_args):
        day.service.answers["connections"] = dies
        raise ConnectError(calendar_setup.AGAIN, "refused", "calendar:c1")

    def dies(_args):
        day.service.down = True
        raise connect_watch.NoAnswer("closed")
    day.service.answers["store_secret"] = held
    await day.agenda.take_link(LINK)
    assert day.lines_of()[-1] == agenda.STORED
    day.service.answers["connections"], day.service.down = connections, False
    for _ in range(2):
        day.agenda.joined()
        await until(lambda: not day.says._background)
        assert [(n["line"], n["tone"]) for n in day.live()] == [
            (f"Calendar: Work: {DEAD}" if warning == "up" else DEAD, "error")]


@pytest.mark.asyncio
async def test_what_is_wrong_with_a_calendar_does_not_keep_it_in_the_place_of_the_next(day, calendar_rows):
    calendar_rows["calendar:c0"] = {"id": "calendar:c0", "service": "calendar", "state": "error", "note": DEAD,
                                    "name": "Calendar", "steps": []}
    day.service.errors["store_secret"] = (calendar_setup.AGAIN, "refused", "calendar:c0")
    await day.agenda.take_link(LINK)
    day.agenda.joined()
    await until(lambda: not day.says._background)
    assert day.lines_of() == [DEAD] and list(calendar_rows) == ["calendar:c0"]
    del day.service.errors["store_secret"]
    dead = calendars(connection="calendar:c0", state="error", as_of=0)
    day.service.answers["events"] = {"events": [], "calendars": dead + calendars(connection="calendar:c2", name="Home")}
    assert await day.agenda.take_link(OTHER) is True                          # the right one, this time
    assert day.lines_of() == ["“Home” is connected. Say today."] and list(calendar_rows) == ["calendar:c2"]


@pytest.mark.asyncio
async def test_what_is_wrong_with_a_calendar_stays_when_another_that_was_waited_for_is_read(day, calendar_rows):
    """The calendar stays too, until the next one that is given, though it was never read: the line is about it."""
    day.service.answers["events"] = lambda _a: {"events": [], "calendars": [
        c for r in calendar_rows.values() for c in calendars(connection=r["id"], state=r["state"], as_of=0)]}
    day.came = {LINK: {"state": "setup", "note": NOT_YET}, OTHER: {"state": "setup", "note": NOT_YET}}
    await day.agenda.take_link(LINK)
    await day.agenda.take_link(OTHER)
    await _news(day, calendar_rows["calendar:c2"], state="error", note=DEAD)
    day.service.errors["store_secret"] = (calendar_setup.AGAIN, "refused", "calendar:c2")
    await day.agenda.take_link(OTHER)
    await _news(day, calendar_rows["calendar:c1"], state="ok", note="", name="Work")
    assert day.lines_of() == ["“Work” is connected. Say today.", DEAD]
    assert list(calendar_rows) == ["calendar:c1", "calendar:c2"]
    del day.service.errors["store_secret"]
    for came in ({"state": "error", "note": "That calendar is too big to keep a copy of."}, {"state": "ok"}):
        day.came[OTHER] = came
        await day.agenda.take_link(OTHER)
    assert [r["state"] for r in calendar_rows.values()] == ["ok", "ok"] and DEAD not in day.lines_of()


@pytest.mark.asyncio
@pytest.mark.parametrize("line", ["up", "put away"])
async def test_the_warning_about_a_link_that_came_to_nothing_outlives_the_news_about_another(day, calendar_rows, line):
    """Two links are waited for. One turns out dead, and its connection's own warning says so; then the other is read."""
    day.service.answers["events"] = lambda _a: {"events": [], "calendars": [
        c for r in calendar_rows.values() for c in calendars(connection=r["id"], state=r["state"], as_of=0)]}
    day.came = {LINK: {"state": "setup", "note": NOT_YET}, OTHER: {"state": "setup", "note": NOT_YET}}
    await day.agenda.take_link(LINK)
    await day.agenda.take_link(OTHER)
    await _news(day, calendar_rows["calendar:c2"], state="error", note=DEAD)
    warning = f"Calendar: {DEAD}"
    assert day.lines_of() == [NOT_YET, warning]
    if line == "put away":
        day.notices.dismiss(day.live()[1]["id"])
    await _news(day, calendar_rows["calendar:c1"], state="ok", note="", name="Work")
    if line == "put away":                                                    # they have seen it: it makes way
        assert day.lines_of() == ["“Work” is connected. Say today."] and list(calendar_rows) == ["calendar:c1"]
        return
    assert day.lines_of() == ["“Work” is connected. Say today.", warning]
    assert list(calendar_rows) == ["calendar:c1", "calendar:c2"]
    day.came[OTHER] = {"state": "ok", "name": "Home"}
    assert await day.agenda.take_link(OTHER) is True                          # the next try settles it
    assert day.lines_of() == ["“Work” is connected. Say today.", "“Home” is connected. Say today."]
    assert list(calendar_rows) == ["calendar:c1", "calendar:c3"]


@pytest.mark.asyncio
async def test_a_walk_on_a_connection_that_a_link_did_not_come_to_ends_the_line_about_that(day, calendar_rows, walk):
    def dies(_args):
        day.service.down = True
        raise connect_watch.NoAnswer("closed")
    day.service.answers["store_secret"] = dies
    await day.agenda.take_link(LINK)
    day.service.down = False
    await walk.begins()                                                       # before anybody heard that it is back
    assert list(calendar_rows) == ["calendar:c1"] and connect_watch.SILENT not in day.lines_of()
    assert day.agenda._awaited == {}
    day.says.close()


@pytest.mark.asyncio
async def test_of_two_tries_that_fail_one_error_stands(day, calendar_rows, walk):
    day.came[LINK] = {"state": "error", "note": DEAD}
    await walk.begins()
    await day.agenda.take_link(LINK)
    await walk.ends(ok=False, say=GAVE_UP)
    assert day.lines_of() == [GAVE_UP]
    assert await day.agenda.take_link(OTHER) is True
    assert day.lines_of() == ["“Home” is connected. Say today."]


@pytest.mark.asyncio
async def test_two_links_given_at_once_do_not_share_a_connection(day, calendar_rows):
    day.service.answers["add_connection"]({})                                 # a walk that gave up left this one
    day.service.pause = 0.01                                                  # both have asked before one is answered
    assert await asyncio.gather(day.agenda.take_link(LINK), day.agenda.take_link(OTHER)) == [True, True]
    assert {c["id"]: c["name"] for c in calendar_rows.values()} == {"calendar:c1": "Work", "calendar:c2": "Home"}
    assert day.lines_of() == ["“Work” is connected. Say today.", "“Home” is connected. Say today."]


@pytest.mark.asyncio
@pytest.mark.parametrize("line", ["up", "put away"])
async def test_what_is_wrong_with_a_calendar_that_is_waited_for_is_said_before_it_makes_way(day, calendar_rows, line):
    day.came[LINK] = {"state": "setup", "note": NOT_YET}
    await day.agenda.take_link(LINK)
    if line == "put away":
        day.notices.dismiss(day.live()[0]["id"])
    calendar_rows["calendar:c1"] |= {"state": "error", "note": DEAD}          # and the push is still on its way
    day.service.answers["events"] = lambda _a: {"events": [], "calendars": [
        *calendars(state="error", as_of=0), *calendars(connection="calendar:c2", name="Home")]}
    assert await day.agenda.take_link(OTHER) is True
    assert "calendar:c1" in calendar_rows
    await _news(day, calendar_rows["calendar:c1"])
    assert day.lines_of() == ["“Home” is connected. Say today.", f"Calendar: {DEAD}"]


def test_what_the_setup_takes_for_a_private_link_is_what_the_pill_guards():
    assert calendar_setup.is_private_link(LINK) and calendar_setup.clean_link(LINK) == LINK
    for text in ("today", "open https://example.com", "https://example.com/basic", "what is an .ics file"):
        assert not calendar_setup.is_private_link(text), text


# -- a calendar that changes --

@pytest.mark.asyncio
async def test_a_change_redraws_the_open_card_and_only_that_one(day):
    await day.agenda.push({"push": "calendar", "connection": "calendar:c1"})
    await asyncio.sleep(0.4)
    assert day.cards == []                                                    # nothing was open
    await day.agenda.word("messages", "today")
    moved = {**SYNC, "start": at(17), "end": at(17, 30)}
    day.service.answers["events"]["events"] = [REVIEW, moved]
    for _ in range(3):                                                        # several at once are one look
        await day.agenda.push({"push": "calendar", "connection": "calendar:c1"})
    await until(lambda: len(day.cards) == 2)
    await asyncio.sleep(0.4)
    assert len(day.cards) == 2 and "17:00" in str(day.cards[-1]["rows"])
    day.open_card = "list:unread"                                             # another card is up now
    await day.agenda.push({"push": "calendar", "connection": "calendar:c1"})
    await asyncio.sleep(0.4)
    assert len(day.cards) == 2


@pytest.fixture
def ticking(monkeypatch):
    monkeypatch.setattr(agenda, "TICK_SECONDS", 0.02)
    monkeypatch.setattr(agenda, "SETTLE_SECONDS", 0.0)


def row_of(card, title):
    return next(r for r in card["rows"] if r["title"] == title)


@pytest.mark.asyncio
async def test_a_card_left_open_is_drawn_again_when_a_meeting_begins_and_a_closed_one_is_left_alone(day, ticking):
    day.now = at(9, 40)
    await day.agenda.word("messages", "today")
    day.now = at(9, 54)
    await asyncio.sleep(0.1)
    assert len(day.cards) == 1                                                # nothing on it has changed
    day.now = at(12, 30)                                                      # the lid was down for three hours
    await until(lambda: len(day.cards) == 2)
    assert row_of(day.cards[1], "Design review")["state"] == "gone"
    day.open_card = None
    day.now = at(15, 45)
    await asyncio.sleep(0.1)
    assert len(day.cards) == 2 and day.agenda._turn is None                   # nobody looks: nothing runs


@pytest.mark.asyncio
async def test_at_midnight_todays_card_is_the_new_days_and_tomorrows_becomes_today(day, ticking):
    day.now = at(23, 50)
    await day.agenda.word("messages", "today")
    assert day.cards[-1]["title"].startswith("Today · Tue 6 Oct")
    day.now = at(0, 1, days=1)
    await until(lambda: day.cards[-1]["title"].startswith("Today · Wed 7 Oct"))
    day.now = at(20)
    await day.agenda.show(DAY + timedelta(days=1))                            # what the agent's tool draws
    assert day.cards[-1]["title"].startswith("Tomorrow · Wed 7 Oct")
    day.now = at(8, days=1)
    await until(lambda: day.cards[-1]["title"].startswith("Today · Wed 7 Oct"))


@pytest.mark.asyncio
async def test_a_card_that_could_not_be_drawn_again_is_tried_again(day, ticking):
    day.now = at(9, 54)
    await day.agenda.word("messages", "today")
    day.service.down = True
    day.now = at(9, 56)
    await asyncio.sleep(0.1)
    assert len(day.cards) == 1
    day.service.down = False
    day.now = at(10, 5)
    await until(lambda: len(day.cards) >= 2)
    assert row_of(day.cards[-1], "Design review")["state"] == "active"


@pytest.mark.asyncio
@pytest.mark.parametrize("then", [None, "list:unread"])
async def test_a_card_put_away_while_it_is_drawn_again_does_not_come_back(day, ticking, then):
    await day.agenda.word("messages", "today")
    asked = len(day.service.calls("events"))

    def answer(_args):
        day.open_card = then                                                  # Esc, or another card, meanwhile
        return {"events": [REVIEW], "calendars": calendars()}
    day.service.answers["events"] = answer
    await day.agenda.push({"push": "calendar", "connection": "calendar:c1"})
    await until(lambda: len(day.service.calls("events")) > asked)
    await asyncio.sleep(0.05)
    assert len(day.cards) == 1 and day.open_card == then


@pytest.mark.asyncio
async def test_a_day_drawn_again_is_for_whoever_still_has_it_and_one_that_is_asked_for_is_not(day, ticking):
    await day.agenda.word("messages", "today")
    await day.agenda.push({"push": "calendar", "connection": "calendar:c1"})
    await until(lambda: len(day.cards) == 2)
    await day.agenda.word("messages", "today")                                # (a bar may have put it away by itself)
    assert day.refreshed == [False, True, False]


@pytest.mark.asyncio
async def test_a_calendar_that_stops_or_starts_working_is_said_on_the_open_card(day, ticking):
    await day.agenda.word("messages", "today")
    day.service.answers["events"]["calendars"] = calendars(state="error", as_of=at(8), note="It broke.")
    await day.agenda.push({"push": "connection", "connection": {"id": "slack:w1", "service": "slack", "state": "ok"}})
    await asyncio.sleep(0.05)
    assert len(day.cards) == 1
    await day.agenda.push({"push": "connection", "connection": {
        "id": "calendar:c1", "service": "calendar", "state": "error", "note": "It broke.", "name": "Work"}})
    await until(lambda: len(day.cards) == 2)
    assert day.cards[1]["say"] != day.cards[0]["say"]


@pytest.mark.asyncio
async def test_a_day_that_was_asked_for_meanwhile_is_not_drawn_over(day, ticking):
    await day.agenda.word("messages", "today")
    answered = asyncio.Event()
    request = day.service.request

    async def slow(op, timeout, **args):
        got = await request(op, timeout, **args)
        if op == "events" and args["from"] == today.midnight(DAY):
            await answered.wait()                                             # the redraw waits for the copy
        return got
    day.service.request = slow
    asked = len(day.service.calls("events"))
    await day.agenda.push({"push": "calendar", "connection": "calendar:c1"})
    await until(lambda: len(day.service.calls("events")) > asked)
    await day.agenda.show(DAY + timedelta(days=1))
    answered.set()
    await asyncio.sleep(0.05)
    assert day.cards[-1]["title"].startswith("Tomorrow")
    day.service.request = request
    day.agenda.joined()                                                       # and the open one goes on being true
    await until(lambda: len(day.cards) == 3)
    assert day.cards[-1]["title"].startswith("Tomorrow")


@pytest.mark.asyncio
async def test_a_zone_that_was_set_while_agentd_runs_counts_at_once(day, monkeypatch, tmp_path):
    read = []
    monkeypatch.setattr(agenda.greet, "read_zone", lambda: read.append(1))
    await day.agenda.word("messages", "today")
    assert read
    before = len(read)
    await day.agenda.meeting()
    assert len(read) > before


# -- the line before a meeting --

@pytest.mark.asyncio
async def test_a_change_hands_on_the_times_meeting_lines_are_owed_at(day):
    planned = []

    async def schedule(times):
        planned.append(times)
    day.agenda.schedule = schedule
    day.service.answers["events"]["events"] = [REVIEW, {**SYNC, "guests": 2}, ROADMAP]
    await day.agenda.push({"push": "calendar", "connection": "calendar:c1"})
    await until(lambda: planned)
    assert at(9, 55) in planned[0] and planned[0] == sorted(planned[0])
    asked = day.service.calls("events")[-1]
    assert asked["to"] == NOW + today.HORIZON                                 # as far as the copy goes
    planned.clear()
    day.agenda.joined()                                                       # the service is there (again)
    await until(lambda: planned)
    day.now = at(9, 57)                                                       # agentd was away when it was due
    planned.clear()
    day.agenda.joined()
    await until(lambda: planned)
    assert planned[0][0] == at(9, 57) + agenda.MEETING_SOON
    assert await day.agenda.meeting(planned[0][0], 0) is True
    await until(lambda: len(planned) == 2)                                    # the times after it are planned
    assert at(9, 57) < min(planned[1]) and at(15, 25) in planned[1]
    day.service.down = True
    await day.agenda.plan()
    assert len(planned) == 2                                                  # what was planned stands


@pytest.mark.asyncio
async def test_a_time_from_long_ago_asks_nothing(day):
    day.now = at(9, 57)
    assert await day.agenda.meeting(day.now - 7200, 7200) is False and day.service.calls("events") == []


@pytest.mark.asyncio
async def test_the_meeting_line_says_what_and_when_with_join_and_brief_me(day):
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True
    [n] = day.live()
    assert n["line"] == "Design review in 5 min · Meet" and n["keep"] is True
    assert [a["id"] for a in n["actions"]] == ["join", "brief"] and n["ttl"] == 15 * 60
    assert await day.agenda.meeting() is False and len(day.live()) == 1       # once per meeting
    await day.notices.action(n["id"], "brief")
    [(prompt, note)] = day.asks
    assert "10:00" in prompt and "Design review" not in prompt + note         # a title is somebody else's words
    assert REVIEW["ref"] in note and len(day.live()) == 1                     # Join is still there
    await day.notices.action(n["id"], "join")
    assert day.opened == [MEET] and day.live() == []


@pytest.mark.asyncio
async def test_two_meetings_that_begin_together_each_get_a_line_and_a_moved_one_gets_another(day):
    both = [REVIEW, {**REVIEW, "ref": "calendar:c1/00000000000000ff", "title": "Budget", "call": None}]
    day.service.answers["events"]["events"] = both
    day.now = at(9, 55)
    assert await day.agenda.meeting(day.now, 0) is True
    assert [n["line"].split(" in ")[0] for n in day.live()] == ["Budget", "Design review"]     # Join is on the newest
    day.service.answers["events"]["events"] = [{**REVIEW, "start": at(10, 30), "end": at(11)}]
    day.now = at(10, 25)
    assert await day.agenda.meeting(day.now, 0) is True
    assert day.lines_of() == ["Design review in 5 min · Meet"]                # the two of ten o'clock are long begun


@pytest.mark.asyncio
async def test_of_many_meetings_at_one_time_the_ones_to_press_are_said_and_the_rest_are_not_owed_again(day):
    planned = []

    async def schedule(times):
        planned.append(times)
    day.agenda.schedule = schedule
    talks = [event(n, f"Talk {n}", at(10), at(11), people=[f"Speaker {n}"], guests=1) for n in range(100, 160)]
    day.service.answers["events"]["events"] = [*talks, REVIEW]
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True
    assert len(day.wires) < 10 and len(day.live()) == 4
    assert day.live()[-1]["line"] == "Design review in 5 min · Meet"
    await until(lambda: planned)
    assert planned == [[]] and await day.agenda.meeting() is False            # each had its turn


@pytest.mark.asyncio
@pytest.mark.parametrize("starts, said_at", [((10, 30), (10, 10)), ((10, 5), (10, 5))])
async def test_a_meeting_that_begins_after_as_many_as_there_is_room_for_waits_for_its_own_turn(planning, starts, said_at):
    """Four talks begin at ten and a board meeting later, with a reminder an hour before: the calendar is connected at
    five to ten, and all five are owed at once."""
    day = planning
    talks = [event(n, f"Talk {n}", at(10), at(11), people=[f"Speaker {n}"], guests=1) for n in range(100, 104)]
    board = event(200, "Board", at(*starts), at(12), call=REVIEW["call"], alarm=60)
    day.service.answers["events"]["events"] = [*talks, board]
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True
    up = day.lines_of()
    assert len(up) == 4 and not any("Board" in line for line in up)
    await day.agenda.plan()
    assert day.planned[-1][0] == at(*said_at)                                  # not in three seconds: one would go
    day.now = at(9, 58)
    assert await day.agenda.meeting() is False and len(day.live()) == 4
    day.now = at(*said_at)
    assert await day.agenda.meeting() is True
    assert day.lines_of()[-1].startswith("Board in 20 min" if starts == (10, 30) else "Board is starting")
    await day.agenda.plan()
    assert day.planned[-1] == [] and await day.agenda.meeting() is False       # and once


def _five(day):
    """Four talks begin at ten, and a board meeting with a call five minutes later: its line is owed at ten, when the
    four are up."""
    talks = [event(n, f"Talk {n}", at(10), at(11), people=[f"Speaker {n}"], guests=1) for n in range(100, 104)]
    board = event(200, "Board", at(10, 5), at(12), call=REVIEW["call"], guests=3)
    day.service.answers["events"]["events"] = [*talks, board]


async def _settled(day):
    await until(lambda: day.agenda._redraw is None or day.agenda._redraw.done())


@pytest.mark.asyncio
@pytest.mark.parametrize("how", ["join", "put away", "over", "pushed off by a mail", "pushed off by the question"])
async def test_a_line_that_goes_makes_room_at_once_for_the_meeting_that_waits(planning, ticking, how):
    day = planning
    _five(day)
    for now, planned in ((at(9, 55), at(10)), (at(10), at(10, 5))):
        day.now = now
        await day.agenda.meeting()
        await _settled(day)
        assert len(day.live()) == 4 and day.planned[-1] == [planned]
    day.now = at(10) + 20
    before, first = len(day.planned), day.live()[0]["id"]
    if how == "join":
        talk = {**day.service.answers["events"]["events"][3], "call": REVIEW["call"]}
        day.service.answers["event"] = {"event": talk}
        await day.agenda.join(talk["ref"])
    elif how == "put away":
        day.notices.dismiss(first)
    elif how == "over":                                                       # as its own time runs out, or a sleep
        day.notices._live[first].until = 0
        day.notices.expire()
    else:                                                                     # its place is the newer line's
        if how == "pushed off by a mail":
            day.notices.post("mail", "Priya: launch date", ttl=60)
        else:
            await day.agenda.word("connect", "calendar")
        await _settled(day)
        assert len(day.live()) == 4 and len(day.planned) == before            # and nothing pushes off another for it
        day.notices.dismiss(day.live()[-1]["id"])                             # until that one goes
    assert first not in [n["id"] for n in day.live()]
    await _settled(day)
    assert day.planned[before:] == [[day.now + agenda.MEETING_SOON]]
    day.now += agenda.MEETING_SOON
    assert await day.agenda.meeting() is True
    await _settled(day)
    assert day.lines_of()[-1] == "Board in 5 min · Meet"
    assert len(day.planned) == before + 2 and day.planned[-1] == []           # once: a line that is said is no reason
    for n in day.live():
        day.notices.dismiss(n["id"])
    await _settled(day)
    assert len(day.planned) == before + 2                                     # and nothing waits any more


@pytest.mark.asyncio
async def test_what_goes_makes_nobody_plan_when_it_leaves_no_room_or_nothing_waits(planning, ticking):
    day = planning
    day.now = at(9, 55)
    await day.agenda.meeting()
    await _settled(day)
    planned = len(day.planned)
    day.notices.dismiss(day.live()[0]["id"])                                  # an ordinary day
    await _settled(day)
    assert day.live() == [] and len(day.planned) == planned
    _five(day)
    await day.agenda.meeting()
    day.now = at(10)
    await day.agenda.meeting()
    await _settled(day)
    planned = len(day.planned)
    day.notices.limit += 1                                                    # a line that is not a meeting's
    mail = day.notices.post("mail", "Priya: launch date", ttl=60)
    day.notices.limit -= 1
    day.notices.dismiss(mail)
    await _settled(day)
    assert len(day.live()) == 4 and len(day.planned) == planned


@pytest.mark.asyncio
async def test_an_error_that_is_up_leaves_room_for_one_line_less(planning, ticking):
    day = planning
    talks = [event(n, f"Talk {n}", at(10), at(11), people=[f"Speaker {n}"], guests=1) for n in range(100, 103)]
    board = event(200, "Board", at(10, 30), at(12), call=REVIEW["call"], alarm=60)
    day.service.answers["events"]["events"] = [*talks, board]
    error = day.notices.post("connect", "Slack: is not working.", "error", ttl=600)
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True
    await _settled(day)
    assert day.lines_of() == ["Slack: is not working.", *(f"Talk {n} in 5 min" for n in (102, 101, 100))]
    assert day.planned[-1] == [at(10, 10)]                                    # when the first of the three is over
    day.notices.dismiss(error)                                                # its place is as good as a line's
    await _settled(day)
    assert day.planned[-1] == [day.now + agenda.MEETING_SOON]
    assert await day.agenda.meeting() is True and "Board in 35 min · Meet" in day.lines_of()


@pytest.mark.asyncio
async def test_among_nothing_but_errors_there_is_room_for_one_line(planning, ticking):
    """The oldest of them makes way then, so the line is seen."""
    day = planning
    late = {**SYNC, "start": at(10, 30), "end": at(11), "alarm": 60}
    day.service.answers["events"]["events"] = [REVIEW, late]
    for n in range(4):
        day.notices.post("connect", f"Error {n}", "error")
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True
    await _settled(day)
    assert day.lines_of() == ["Error 1", "Error 2", "Error 3", "Design review in 5 min · Meet"]
    assert day.planned[-1] == [at(10, 10)]


@pytest.mark.asyncio
async def test_a_time_that_comes_for_a_meeting_that_moved_says_nothing(day):
    day.now = at(9, 55)
    day.service.answers["events"]["events"] = [{**REVIEW, "start": at(14), "end": at(15)}, SYNC]
    assert await day.agenda.meeting() is False and day.live() == []
    day.service.down = True
    assert await day.agenda.meeting() is False


@pytest.mark.asyncio
async def test_the_line_counts_its_minutes_down_and_is_no_newer_for_it(day, monkeypatch):
    waits, real = [], asyncio.get_running_loop()

    class Clockwork:                                  # asyncio as agenda.py has it, with timers that are run by hand
        def __getattr__(self, name):
            return getattr(asyncio, name)

        def get_running_loop(self):
            return self

        def call_later(self, wait, call):
            waits.append((wait, call))
            return real.call_later(3600, call)
    monkeypatch.setattr(agenda, "asyncio", Clockwork())
    day.now = at(9, 55) + 2
    monkeypatch.setattr(day.agenda, "_look_again", lambda plan: None)
    assert await day.agenda.meeting() is True
    [first] = day.live()
    for then, line in ((at(9, 56), "in 4 min"), (at(9, 59), "in 1 min"), (at(10), "is starting"),
                       (at(10, 2) + 1, "started 2 min ago")):
        day.now = then + 0.05
        waits[-1][1]()
        [n] = day.live()
        assert n["line"] == f"Design review {line} · Meet" and (n["id"], n["at"]) == (first["id"], first["at"])
    assert waits[0][0] == pytest.approx(58.05) and waits[1][0] == pytest.approx(60, abs=0.2)
    day.notices.dismiss(first["id"])
    count = len(waits)
    waits[-1][1]()
    assert len(waits) == count and day.agenda._minute is None                 # nobody has a line: nothing runs


@pytest.mark.asyncio
async def test_a_line_that_is_up_goes_when_its_meeting_is_moved_or_called_off(day):
    async def schedule(_times):
        pass
    day.agenda.schedule = schedule
    for then in ({**REVIEW, "start": at(14), "end": at(15)}, {**REVIEW, "answer": "no"}, None):
        day.agenda._meetings.clear()
        day.service.answers["events"]["events"] = [REVIEW, SYNC]
        day.now = at(9, 55)
        assert await day.agenda.meeting() is True and len(day.live()) == 1
        await day.agenda.plan()
        assert len(day.live()) == 1                                           # it is where it was
        day.service.answers["events"]["events"] = [e for e in (then, SYNC) if e]
        await day.agenda.plan()
        assert day.live() == []


@pytest.fixture
def planning(day):
    """Meeting lines as agentd has them: the times are handed on, and kept here."""
    day.planned = []

    async def schedule(times):
        day.planned.append(times)
    day.agenda.schedule = schedule
    return day


@pytest.mark.asyncio
@pytest.mark.parametrize("then", ["plan", "meeting"])
async def test_a_line_over_a_meeting_that_was_slept_through_goes_on_waking(planning, then):
    day = planning
    short = event(5, "Stand-up", at(9, 59), at(10, 4), guests=3)
    day.service.answers["events"]["events"] = [REVIEW, short, SYNC]
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True and len(day.live()) == 2
    day.now = at(10, 5)
    await getattr(day.agenda, then)()
    assert day.lines_of() == ["Design review started 5 min ago · Meet"]       # and the short one is over
    day.service.down = True                                                   # the network is not back yet
    day.now = at(10, 11)
    await getattr(day.agenda, then)()
    assert day.live() == []                                                   # ten minutes in, on the wall's clock


@pytest.mark.asyncio
async def test_what_has_no_length_keeps_its_line_for_some_minutes(planning):
    day = planning
    lab = event(6, "Lab report", at(10), at(10), due=True, alarm=5)
    day.service.answers["events"]["events"] = [lab]
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True
    for now, up in ((at(10, 4), 1), (at(10, 10), 0)):
        day.now = now
        await day.agenda.plan()
        assert len(day.live()) == up


@pytest.mark.asyncio
@pytest.mark.parametrize("other", [{"title": "Busy", "call": None, "guests": 0, "people": []}, {"call": None}])
async def test_a_meeting_in_two_calendars_keeps_the_words_its_line_came_with(planning, other):
    day = planning
    copy = {**REVIEW, "ref": REVIEW["ref"].replace(":c1/", ":c2/"), "connection": "calendar:c2", **other}
    day.service.answers["events"]["events"] = [REVIEW, copy]
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True
    day.now = at(9, 56)
    await day.agenda.plan()
    [n] = day.live()
    assert n["line"] == "Design review in 4 min · Meet" and [a["id"] for a in n["actions"]] == ["join", "brief"]
    day.service.answers["events"]["events"] = [copy]                          # his own calendar was disconnected
    day.service.answers["event"] = {"event": copy}
    await day.agenda.plan()
    [n] = day.live()
    assert "Meet" not in n["line"] and "join" not in [a["id"] for a in n["actions"]]
    if n["actions"]:
        await day.notices.action(n["id"], "brief")
        assert copy["ref"] in day.asks[0][1]                                  # and it is this one the agent reads


@pytest.mark.asyncio
async def test_a_call_that_is_added_while_the_line_is_up_brings_join(planning):
    day = planning
    day.service.answers["events"]["events"] = [{**REVIEW, "call": None}]
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True
    [n] = day.live()
    assert [a["id"] for a in n["actions"]] == ["brief"]
    day.service.answers["events"]["events"] = [REVIEW]
    await day.agenda.plan()
    [n] = day.live()
    assert n["line"].endswith("· Meet") and [a["id"] for a in n["actions"]] == ["join", "brief"]
    await day.notices.action(n["id"], "join")
    assert day.opened == [MEET]


@pytest.mark.asyncio
async def test_a_meeting_that_is_moved_away_and_back_gets_its_line_again(planning):
    day = planning
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True
    day.service.answers["events"]["events"] = [{**REVIEW, "start": at(11), "end": at(12)}]
    await day.agenda.plan()
    assert day.live() == [] and day.planned[-1] == [at(10, 55)]
    day.service.answers["events"]["events"] = [REVIEW]
    await day.agenda.plan()
    assert day.planned[-1][0] == day.now + agenda.MEETING_SOON
    assert await day.agenda.meeting() is True and day.lines_of() == ["Design review in 5 min · Meet"]
    day.notices.dismiss(day.live()[0]["id"])                                  # one that was put away stays away
    await day.agenda.plan()
    assert await day.agenda.meeting() is False
    day.service.answers["events"]["events"] = [{**REVIEW, "answer": "no"}]    # and nobody is told of one they declined
    day.agenda._meetings.clear()
    assert await day.agenda.meeting() is False


@pytest.mark.asyncio
async def test_a_line_said_by_a_clock_that_was_ahead_is_taken_back_and_said_at_its_time(planning):
    day = planning
    day.now = at(9, 55)                                                       # it is five to eight
    assert await day.agenda.meeting() is True
    day.now = at(7, 55)
    await day.agenda.plan()
    assert day.live() == [] and day.planned[-1] == [at(9, 55)]
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True and day.lines_of() == ["Design review in 5 min · Meet"]


@pytest.mark.asyncio
@pytest.mark.parametrize("gone", ["over", "put away"])
async def test_a_line_that_was_said_too_early_and_has_gone_is_said_again_at_its_time(planning, gone):
    day = planning
    day.now = at(9, 55)                                                       # it is five to eight
    assert await day.agenda.meeting() is True
    if gone == "over":
        day.now = at(10, 11)
    else:
        day.notices.dismiss(day.live()[0]["id"])
    await day.agenda.plan()
    assert day.live() == []
    day.now = at(8, 11)                                                       # the network has set the clock
    await day.agenda.plan()
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True and day.lines_of() == ["Design review in 5 min · Meet"]


@pytest.mark.asyncio
@pytest.mark.parametrize("ahead", [2 * 3600, 120, 3])
@pytest.mark.parametrize("gone", ["up", "put away"])
async def test_the_timer_says_a_line_again_that_a_clock_ahead_had_it_say(day, ticking, home, ahead, gone):
    """In the very second it was for, which is the one the registry of the timers remembers."""
    kept = Standing(runner=Systemd(), clock_=lambda: day.now)
    meetings = kept.own("meetings", "Meeting lines", late=True)

    async def schedule(times):
        kept.schedule(meetings, times)

    async def timer():
        kept.mark_due("watch-meetings")
        firing = kept.take("watch-meetings")
        kept.done(firing)
        for due in firing.times:
            await day.agenda.meeting(due, day.now - due)
        await _settled(day)
        return firing.times
    day.agenda.schedule = schedule
    day.now = at(9, 40)
    day.agenda.joined()
    await _settled(day)
    day.now = at(9, 55)
    assert await timer() == (at(9, 55),) and day.lines_of() == ["Design review in 5 min · Meet"]
    if gone == "put away":
        day.notices.dismiss(day.live()[0]["id"])
    day.now -= ahead
    day.agenda.joined()
    await _settled(day)
    assert day.live() == []
    day.now = at(9, 55)
    assert await timer() == (at(9, 55),) and day.lines_of() == ["Design review in 5 min · Meet"]
    day.agenda.joined()
    await _settled(day)
    assert await timer() == () and len(day.live()) == 1                       # and once


@pytest.mark.asyncio
async def test_a_meeting_with_two_reminders_in_two_calendars_has_one_line_and_has_it(planning):
    """The one whose words are used says when, whatever the other's reminder is."""
    day = planning

    def in_both(first, second):
        other = {**REVIEW, "ref": REVIEW["ref"].replace(":c1/", ":c2/"), "connection": "calendar:c2", "alarm": second}
        day.service.answers["events"]["events"] = [{**REVIEW, "alarm": first}, other]
    in_both(30, None)
    day.now = at(9, 30)
    assert await day.agenda.meeting() is True
    day.notices.dismiss(day.live()[0]["id"])
    await day.agenda.plan()
    day.now = at(9, 55)
    assert await day.agenda.meeting() is False and day.live() == []           # the other's time is not another line
    day.agenda._meetings.clear()
    in_both(None, 60)
    assert await day.agenda.meeting() is True                                 # by a clock that is ahead
    day.notices.dismiss(day.live()[0]["id"])
    day.now = at(9, 11)
    await day.agenda.plan()
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True


@pytest.mark.asyncio
@pytest.mark.parametrize("fails", ["the service", "systemd"])
async def test_times_that_were_not_set_are_worked_out_again_though_no_calendar_changed(
        planning, ticking, monkeypatch, fails):
    """A busy sign-in, or an answer that is slow just after the clock was set: nothing else plans until a calendar
    changes, and the day would go by without a line."""
    day, tried = planning, []
    monkeypatch.setattr(agenda, "AGAIN_SECONDS", 0.01)
    plan = day.agenda.schedule

    async def schedule(times):
        tried.append(times)
        if fails == "systemd" and len(tried) < 3:
            raise RuntimeError("systemctl did not end in time")
        await plan(times)
    day.agenda.schedule = schedule
    day.service.down = fails == "the service"
    day.agenda.joined()
    await until(lambda: len(day.service.calls("events")) >= 2)
    day.service.down = False
    await until(lambda: day.planned)
    assert at(9, 55) in day.planned[0]
    asked = len(day.service.calls("events"))
    await asyncio.sleep(0.05)
    assert len(day.service.calls("events")) == asked                          # and that is the end of it
    day.agenda.schedule = lambda times: 1 / 0
    day.agenda.joined()
    await asyncio.sleep(0.3)
    assert len(day.service.calls("events")) - asked <= 2 * (1 + agenda.TRIES)  # nor for ever when it never works


@pytest.mark.asyncio
async def test_a_slow_answer_when_the_time_has_come_is_asked_for_again_and_not_for_ever(planning, ticking, monkeypatch):
    day = planning
    monkeypatch.setattr(agenda, "AGAIN_SECONDS", 0.01)
    day.now = at(9, 55)
    day.service.down = True
    assert await day.agenda.meeting() is False
    await until(lambda: len(day.service.calls("events")) == 1 + agenda.TRIES)
    await asyncio.sleep(0.05)
    assert len(day.service.calls("events")) == 1 + agenda.TRIES and day.planned == []
    assert await day.agenda.meeting() is False
    day.service.down = False
    await until(lambda: day.planned)
    assert day.planned[0][0] == day.now + agenda.MEETING_SOON                 # the timer says it now
    asked = len(day.service.calls("events"))
    await asyncio.sleep(0.05)
    assert len(day.service.calls("events")) == asked                          # it was answered: that is all


@pytest.mark.asyncio
async def test_a_new_reason_to_plan_takes_the_place_of_the_retry_that_waits(planning, monkeypatch):
    """The last retry of an earlier reason would come while the new one settles, and leave it with no retry."""
    day = planning
    monkeypatch.setattr(agenda, "SETTLE_SECONDS", 0.1)
    monkeypatch.setattr(agenda, "AGAIN_SECONDS", 0.05)
    monkeypatch.setattr(agenda, "TRIES", 1)

    def asked():
        return len(day.service.calls("events"))
    day.service.down = True
    day.agenda._look_again(True, 1)
    await until(lambda: asked() == 1)
    day.agenda.joined()                                                       # before the retry of the first one
    await until(lambda: asked() == 2)
    day.service.down = False
    await until(lambda: day.planned)
    assert at(9, 55) in day.planned[0]
    await asyncio.sleep(0.3)
    assert asked() == 3 and len(day.planned) == 1                             # the retry was for the new one alone


@pytest.mark.asyncio
async def test_a_plan_that_failed_leaves_no_retry_beside_a_newer_plan(planning, ticking, monkeypatch):
    day, request, asked, fails = planning, planning.says.request, [], asyncio.Event()
    monkeypatch.setattr(agenda, "AGAIN_SECONDS", 0.01)

    async def first_fails(op, timeout, **args):
        asked.append(op)
        if len(asked) == 1:
            await fails.wait()
            raise connect_watch.NoAnswer("closed")
        return await request(op, timeout, **args)
    day.says.request = first_fails
    day.agenda._look_again(True)
    await until(lambda: asked)
    day.agenda._look_again(True)                                              # while the first one waits for its answer
    fails.set()
    await until(lambda: day.planned)
    await asyncio.sleep(0.1)
    assert len(asked) == 2 and len(day.planned) == 1


@pytest.mark.asyncio
async def test_two_presses_of_brief_me_are_one_question(day, monkeypatch):
    clock = [5.0]                                                             # a machine that has just started
    monkeypatch.setattr(agenda.time, "monotonic", lambda: clock[0])
    day.now = at(9, 55)
    await day.agenda.meeting()
    [n] = day.live()
    for _ in range(2):
        await day.notices.action(n["id"], "brief")
        clock[0] += 0.2
    assert len(day.asks) == 1 and len(day.live()) == 1
    clock[0] += 120
    await day.notices.action(n["id"], "brief")                                # later it is asked for once more
    assert len(day.asks) == 2


# -- the welcome line --

@pytest.mark.asyncio
async def test_the_welcome_line_is_told_the_first_meeting_and_never_waits_for_a_service_that_is_down(day):
    facts = await day.agenda.facts()
    assert [(f.kind, f.text) for f in facts] == [("meeting", "Design review at 10:00")]
    assert await day.agenda.facts(hours=False) == []          # a machine that was never told its zone names no hour
    day.service.down = True
    assert await day.agenda.facts() == []
