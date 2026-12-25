"""The day at agentd (src/bombadil/agenda.py): the word `today`, Join, connecting a calendar, the line before a
meeting and the welcome line's facts, against a connection service that answers by operation. Everything is made up;
nothing touches the network, a browser or a clipboard."""

import asyncio
import threading
import time
from datetime import date, timedelta

import pytest
from test_connect_watch import Harness, until

from bombadil import agenda, today
from bombadil.connect import calendar_setup, cardmake
from bombadil.connect import watch as connect_watch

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
             "as_of": NOW, "page": None, **more}]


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
    assert day.lines[-1] == ("Meet would not open.", False)
    out = capsys.readouterr()
    assert MEET not in out.out + out.err and day.pointed == []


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

    async def late(cid):
        found = await became(cid)
        await day.agenda.push({"push": "connection", "connection": row})
        return found
    day.agenda._became = late
    assert await day.agenda.take_link(LINK) is True
    assert day.lines_of() == ["“Work” is connected. Say today."]


@pytest.mark.asyncio
async def test_a_service_that_does_not_answer_may_have_the_link_so_nothing_is_taken_away(day):
    _connects(day)

    def silent(_args):
        raise connect_watch.NoAnswer("no answer")
    day.service.answers["store_secret"] = silent
    assert await day.agenda.take_link(LINK) is False
    assert day.lines_of() == [connect_watch.SILENT] and day.service.calls("remove_connection") == []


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
async def test_a_calendar_connected_again_takes_the_place_of_the_one_whose_link_stopped_working(day):
    dead = "The private link of this calendar no longer works. Connect it again."
    _connects(day)
    kept = calendars(connection="calendar:c0", state="error", note=dead) + calendars() + calendars(
        connection="calendar:c7", name="Home", state="error", note=dead)
    day.service.answers["events"] = {"events": [], "calendars": kept}
    assert await day.agenda.take_link(LINK) is True
    assert day.service.calls("remove_connection") == [{"id": "calendar:c0"}]   # Home is another calendar
    assert day.lines_of() == ["“Work” is connected again. Say today."]
    day.service.answers["events"] = {"events": [], "calendars": kept}
    day.service.answers["add_connection"] = {"id": "calendar:c1", "service": "calendar", "state": "setup"}
    await day.agenda.word("connect", "calendar", "google")                     # the walk does the same
    await until(lambda: len(day.service.calls("remove_connection")) == 2)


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
    assert day.service.calls("remove_connection") == [{"id": "calendar:c1"}]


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
    await day.agenda.push({"push": "calendar", "connection": "calendar:c1"})
    await until(lambda: planned)
    assert at(9, 55) in planned[0] and planned[0] == sorted(planned[0])


@pytest.mark.asyncio
async def test_the_meeting_line_says_what_and_when_with_join_and_brief_me(day):
    day.now = at(9, 55)
    assert await day.agenda.meeting() is True
    [n] = day.live()
    assert n["line"] == "Design review in 5 min · Meet"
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
    assert sorted(n["line"].split(" in ")[0] for n in day.live()) == ["Budget", "Design review"]
    day.service.answers["events"]["events"] = [{**REVIEW, "start": at(10, 30), "end": at(11)}]
    day.now = at(10, 25)
    assert await day.agenda.meeting(day.now, 0) is True and len(day.live()) == 3


@pytest.mark.asyncio
async def test_a_time_that_comes_for_a_meeting_that_moved_says_nothing(day):
    day.now = at(9, 55)
    day.service.answers["events"]["events"] = [{**REVIEW, "start": at(14), "end": at(15)}, SYNC]
    assert await day.agenda.meeting() is False and day.live() == []
    day.service.down = True
    assert await day.agenda.meeting() is False


# -- the welcome line --

@pytest.mark.asyncio
async def test_the_welcome_line_is_told_the_first_meeting_and_never_waits_for_a_service_that_is_down(day):
    facts = await day.agenda.facts()
    assert [(f.kind, f.text) for f in facts] == [("meeting", "Design review at 10:00")]
    assert await day.agenda.facts(hours=False) == []          # a machine that was never told its zone names no hour
    day.service.down = True
    assert await day.agenda.facts() == []
