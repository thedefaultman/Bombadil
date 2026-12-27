"""The day, at agentd: the word `today` and its card, Join, connecting a calendar, the line before a meeting, and what
the welcome line and the agent's `calendar` tool are told (docs/CALENDAR.md).

The connection service keeps the calendar's private link and the copy of its events; today.py turns events into a
card, a line and facts; calls.py opens a call. This is what holds them together, beside `connect_watch.Says`, whose
notices, card, lines and requests it uses.

Why it is shaped this way:

- `today` waits for nothing but the copy. The service answers from its database and looks at the calendar again behind
  the answer; what that comes to is a push, and a card that is still open is drawn again.
- An open card goes on being true. It is drawn again when a meeting begins or ends, at midnight, and when a calendar
  changed; the clock it waits by is the wall's, which goes on while the machine sleeps. Drawing it again never brings
  back a card that was put away meanwhile, or takes the place of another.
- A private link passes through here in two places only: what the person copied (read from the clipboard when they
  press Use it) and what they typed into the pill by mistake. It is handed to the service's `store_secret` and let
  go: it is in no notice, no line, no log, and in no exception's text, because nothing here puts one in words.
- Everything in a notice that somebody else wrote (a meeting's title) stands where a title stands, cut by the notice
  itself. A title never goes into words the agent is asked: Brief me names the meeting by its time and its ref, and
  the agent reads the rest with its tool, where it is marked as other people's words.
- A meeting line is owed at a time worked out from the copy (`plan`), and whether it still is gets asked again when
  the time comes (`meeting`): a meeting moved, declined or already over is not announced by a timer that was set
  before that. The timer is Autopilot's (`schedule`), so a pause there is a pause here. A line that is up counts its
  minutes down by the wall's clock, and goes when its meeting is moved or called off, or was slept through.
"""

import asyncio
import contextlib
import hashlib
import sys
import time
from collections.abc import Awaitable, Callable, Iterable
from datetime import date, timedelta

from . import calls, greet, notes, today
from .connect import calendar_setup
from .connect import client as connect_client
from .connect.protocol import CALENDAR, valid_ref
from .connect.watch import SILENT, Flow, Says, said
from .notices import one_line

ASK_SECONDS = 3.0          # what `today` may wait for the copy
GREET_SECONDS = 0.6        # and the welcome line, which is not held up by a service that is slow to start
NOTE_SECONDS = 0.8         # and a note, which goes to today's file rather than wait
LOOK_AHEAD_DAYS = 4        # how far "Monday starts at 09:30" looks: over a weekend and a day off
LIMIT = 500
STORE_SECONDS = 40.0       # storing a link looks at the calendar at once
READ_WAIT_SECONDS = 45.0   # and this is how long it may take to say what it found
HELD_SECONDS = 10.0        # a calendar that is here and did not work: this long, what was wrong is not the answer yet
POLL_SECONDS = 0.5
SETTLE_SECONDS = 0.3       # several pushes at once are one look
TICK_SECONDS = 60.0        # how often an open card asks the wall's clock, so it is late by no more after a sleep
QUESTION_STAYS = 600.0     # a question about connecting that nobody answers
MEETING_STAYS = 10 * 60.0  # a meeting line stays until this long into the meeting
MEETING_SOON = 3.0         # a line that is owed already is said this long from now, by the timer that says the others
AGAIN_SECONDS = 15.0       # lines could not be worked out, or their times not set: that is tried again after this long
TRIES = 4                  # and so many times
ONE_PRESS = 60.0           # Brief me pressed again within this long is the same press
PROVIDERS = {"google": "Google", "outlook": "Outlook"}

WHICH = "Which calendar shall I connect?"
COPY_LINK = "Copy the calendar's private link, then press Use it. I keep it away from the AI."
NOT_A_LINK = "What you copied is not a calendar's private link. Copy that link, then press Use it."
NONE_YET = "No calendar is connected yet."
LOOKING = "Looking at that calendar."
UNDER_WAY = "Setting up your calendar is already under way."
STORED = "The private link is stored. I'll say when that calendar was read."
WOULD_NOT = "That calendar would not connect."
NOT_STORED = "The private link was not stored. Say connect calendar to try again."
OWN_PAGE = "Opening your calendar's own page. It keeps no copy here, because its private link is hidden."
GONE = "I could not find that meeting any more."
NO_CALL = "That meeting has no call I know."
BRIEF = "Brief me for my {time} meeting: what it is about, who is in it, and what I should have ready."


def _connected(conn: dict) -> str:
    return f"“{one_line(conn.get('name') or 'Your calendar', 60)}” is connected. Say today."


def _only_page(calendars: list) -> str:
    """The page of an only calendar that hides its private link, so that there is no day to draw. "" otherwise."""
    kept = today.kept(calendars)
    return str(kept[0].get("page") or "") if len(kept) == 1 else ""


def _digest(link: str) -> str:
    """Which link this is, for what remembers that and must not keep the link."""
    return hashlib.sha256(link.encode()).hexdigest()


def _key(event: dict) -> tuple:
    """A meeting at the time it is at. The end of a ref is the same in every calendar that has the meeting."""
    return str(event.get("ref")).rpartition("/")[2], event.get("start")


def _over(event: dict) -> float:
    """When the line about a meeting has nothing left to say: some minutes into it, or once it has ended. Something due
    has no length, and is said for those minutes too."""
    stays = event["start"] + MEETING_STAYS
    return min(stays, event["end"]) if event["end"] > event["start"] else stays


class Agenda:
    """`says` is agentd's connect_watch.Says; `ask(prompt, note)` queues a turn as the person's own, with a note only
    that turn is told. `schedule(times)` is told when meeting lines are owed, and `meeting` is what a time that has
    come calls; None until something fires them."""

    def __init__(self, says: Says, ask: Callable[..., Awaitable[None]] | None = None,
                 clock: Callable[[], float] = time.time, setup: Callable | None = None,
                 clipboard: Callable[[], str] = calendar_setup.read_clipboard, open_call: Callable = calls.open_call,
                 point: Callable = calls.point_at_join, open_tabs: Callable = calls.open_tabs):
        self.says = says
        self.ask = ask
        self.clock = clock
        self.schedule: Callable[[list[float]], Awaitable[None]] | None = None
        self._setup = setup or calendar_setup.run_setup
        self._clipboard = clipboard
        self._open_call = open_call
        self._point = point
        self._open_tabs = open_tabs
        self._day: date | None = None            # the day the open card is of
        self._meetings: dict[tuple, int] = {}    # a meeting at a time (`_key`) -> its notice, also once that is gone
        self._lines: dict[tuple, dict] = {}      # the same -> the meeting, while its line is up
        self._minute: asyncio.TimerHandle | None = None    # counts the minutes of those down
        self._tries = 0                          # how often the lines are still planned again when that comes to nothing
        self._retry: asyncio.TimerHandle | None = None     # the next of those times
        self._follows = False                    # it was drawn as today's, so at midnight it is the next day's
        self._turn: asyncio.TimerHandle | None = None      # looks whether the open card is still true
        self._redraw: asyncio.Task | None = None
        self._draws = 0                          # days drawn because somebody asked, so a redraw knows it is late
        self._question = 0                       # the notice that asks which calendar, or for its link
        self._failure = 0                        # the notice of the last try to connect one that came to nothing
        self._failed_link = ""                   # and which link that was about (`_digest`), "" when nobody knows
        self._came_to_nothing: set[int] = set()  # the warnings about calendars that were waited for and never read
        self._looking = 0                        # links being looked at just now
        # A calendar whose link was given and that was not read yet -> the notice about it, the walk that was on then,
        # and which link it is.
        self._awaited: dict[str, tuple[int, Flow | None, str]] = {}
        self._again = self._plan = False         # a push came while the last one was being looked at

    # -- the copy --

    async def _events(self, start: float, end: float, seconds: float = ASK_SECONDS, **args) -> tuple[list, list]:
        """(events, calendars) between two times. Raises what the client raises."""
        got = await self.says.request("events", seconds, **{"from": start, "to": end, "limit": LIMIT, **args})
        got = got if isinstance(got, dict) else {}
        return ([e for e in got.get("events") or [] if isinstance(e, dict)],
                [c for c in got.get("calendars") or [] if isinstance(c, dict)])

    async def meeting_now(self) -> dict | None:
        """The meeting a note typed now belongs to (notes.py), from the copy: None when there is none, or when the
        copy did not answer in time."""
        now = self._now()
        try:
            events, _calendars = await self._events(now - 3600, now + notes.SOON, NOTE_SECONDS)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError):
            return None
        return notes.meeting_now(events, now)

    async def _event(self, ref) -> dict | None:
        if not valid_ref(ref):
            return None
        try:
            got = await self.says.request("event", ASK_SECONDS, ref=ref)
        except connect_client.ConnectError as e:
            if e.code == "not_found":
                return None
            raise
        event = got.get("event") if isinstance(got, dict) else None
        return event if isinstance(event, dict) else None

    def _now(self) -> float:
        """The time, once the machine's zone was read again: one that was set while agentd runs counts at once."""
        greet.read_zone()
        return self.clock()

    def _today(self) -> date:
        return today.day_of(self._now())

    # -- the card --

    async def word(self, kind: str, target: str, provider: str = "") -> tuple[bool, str]:
        """A launcher word: `today`, or connecting a calendar. (ok, the line to say)."""
        if kind == "connect":
            return await self.connect(provider)
        return await self.show(self._today(), asked=True)

    async def may_open_page(self) -> bool:
        """Could the word `today` bring a page to the front? (It does when the only calendar hides its link.) True too
        when the service does not answer now: it may by the time the word asks it."""
        day = today.midnight(self._today())
        try:
            _, calendars = await self._events(day, day + 86400)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError):
            return True
        return _only_page(calendars) != ""

    async def show(self, day: date, asked: bool = False, again: bool = False) -> tuple[bool, str]:
        """Draw `day` as the card. `asked`: the person typed the word, so what is missing is offered, the page of an
        only calendar that hides its link is opened, and the calendars are looked at again behind the answer.
        `again`: the card is open and is drawn again."""
        self._now()
        draws = self._draws
        start, end = today.midnight(day), today.midnight(day + timedelta(days=LOOK_AHEAD_DAYS))
        try:
            events, calendars = await self._events(start, end, **({"fresh": True} if asked else {}))
        except (connect_client.ConnectUnavailable, connect_client.ConnectError) as e:
            return False, said(e)
        kept = today.kept(calendars)
        if all(c.get("state") == "setup" for c in kept):
            # One whose link is here and was not read yet says so itself, and needs no other.
            waits = next((one_line(c.get("note"), 140) for c in kept), "") or (await self._under_way() if asked else "")
            if asked and not waits:
                self.choose()
            return False, waits or NONE_YET
        if page := _only_page(calendars):
            if asked:
                await self.says.open_url(page)
            return asked, OWN_PAGE if asked else NONE_YET
        if not again:
            self._draws += 1
        elif self._draws != draws:
            return False, ""     # a day that somebody asked for meanwhile is up, or on its way
        return await self._draw(day, events, calendars, again)

    async def _under_way(self) -> str:
        """What is going on already for the one who has no calendar yet: a link being looked at, or a walk. "" when
        nothing is, and it is time to ask which one."""
        if self._looking:
            return LOOKING
        try:      # a link that is stored and was not read once has no step left, and no note yet
            if any(c.get("service") == CALENDAR and c.get("state") == "setup" and c.get("steps") == []
                   for c in await self.says._connections()):
                return LOOKING
        except (connect_client.ConnectUnavailable, connect_client.ConnectError):
            pass
        return UNDER_WAY if self.says.walking(CALENDAR) else ""

    async def _draw(self, day: date, events: list, calendars: list, again: bool) -> tuple[bool, str]:
        now, border = self.clock(), today.midnight(day + timedelta(days=1))
        card = today.day_card(events, calendars, day, now, after=[e for e in events if e.get("start", 0) >= border])
        if again and not self.says.is_open(today.CARD_ID):
            return False, ""     # it was put away, or another took its place, while the copy was asked for
        # A bar can put a card away by itself (an app that was opened): drawing it again leaves it away.
        shown = await self.says.card(card, True) if again else await self.says.card(card)
        if shown:
            ours = today.day_of(now)
            self._day = day
            self._follows = self._follows if again else day == ours
            self._draw_again_at(today.next_change(events, now) if day == ours
                                else today.midnight(ours + timedelta(days=1)))
        found = not today.unread(calendars) or any(c.get("page") for c in calendars)
        return shown and found, today.day_line(events, now, day=day, calendars=calendars)

    def _draw_again_at(self, at: float) -> None:
        """Draw the open card again once it is `at`. One timer, only while there is a card."""
        if self._turn is not None:
            self._turn.cancel()

        def tick() -> None:
            self._turn = None
            if not self.says.is_open(today.CARD_ID):
                return
            if self.clock() >= at:
                self._look_again(False)
            else:
                self._draw_again_at(at)

        self._turn = asyncio.get_running_loop().call_later(
            min(max(at - self.clock(), 0.0) + 0.5, TICK_SECONDS), tick)

    async def card_action(self, card: str, row: str | None, action: str) -> bool:
        """A button of the day's card, or Connect on the calendar row of Connected here. False when it is neither."""
        if action == "connect" and row == f"add:{CALENDAR}":
            _ok, line = await self.connect()
            if line != WHICH:
                await self.says.say(line, True)
            return True
        if card != today.CARD_ID:
            return False
        if action == "join":
            await self.join(row)
        return True

    async def join(self, ref) -> bool:
        """Open the meeting's call in a window of its own, and point at the call's button. Pressing it is theirs. False
        when another press may do what this one did not: the service did not answer, or the call would not open."""
        try:
            event = await self._event(ref)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError) as e:
            await self.says.say(said(e), False)
            return False
        call = calls.call_of((event.get("call") or {}).get("url")) if event else None
        if call is None:
            await self.says.say(GONE if event is None else NO_CALL, False)
            return True
        name = calls.title(call["service"])
        await self.says.say(f"Opening {name}. Joining is yours.")
        try:
            before = await asyncio.to_thread(self._open_tabs)
            opened = await asyncio.to_thread(self._open_call, call["url"])
        except Exception as e:  # noqa: BLE001 - the person pressed it: they are told, without the address
            print(f"agentd: opening a call: {type(e).__name__}", file=sys.stderr)
            why = f": {one_line(e, 80)}" if isinstance(e, calls.WillNotOpen) else ""
            await self.says.say(f"{name} would not open{why}." + (
                " A press on the meeting opens its page, which has the link." if today.page_of(event) else ""), False)
            return False
        # They are in: its line has done its work, and one that was still to come has nothing to do.
        self.says.notices.dismiss(self._meetings.setdefault(_key(event), 0))
        # A tab that was at this address before is not the window that was just opened for it.
        self.says._spawn(asyncio.to_thread(self._point, call["url"], call["service"],
                                           before if opened == "opened" else frozenset()))
        return True

    # -- connecting --

    async def connect(self, provider: str = "") -> tuple[bool, str]:
        if self.says.walking(CALENDAR):
            return True, UNDER_WAY
        if provider in PROVIDERS:
            return await self._walk(provider)
        self.choose()
        return True, WHICH

    def _ask(self, line: str, actions: list[dict], handler: Callable[[str], Awaitable[bool]]) -> None:
        """The one question about connecting a calendar: asked again, it stands where it stood. `keep`: they are waiting
        for it, so the line that says the AI is signed out does not cover it."""
        if not self.says.notices.replace(self._question, line=line, tone="ask", actions=actions, ttl=QUESTION_STAYS,
                                         handler=handler):
            self._question = self.says.notices.post("calendar", line, "ask", actions, QUESTION_STAYS, handler, keep=True)

    def asks(self, text: str) -> int:
        """The notice that asks which calendar, when `text` is what a word was answered with beside it; else 0. The bar
        shows the question then and not the words, which have nothing to press."""
        return self._question if text in (NONE_YET, WHICH) and self.says.notices.get(self._question) is not None else 0

    def _answered(self) -> None:
        """A calendar is being connected: the question which one is settled, and so is what went wrong before."""
        for notice in (self._question, self._failure, *self._came_to_nothing):
            self.says.notices.dismiss(notice)
        self._came_to_nothing.clear()

    def _failed(self, notice: int, link: str = "") -> None:
        """`notice` says why a try came to nothing, until the next one. Of two that did, the last one's stands."""
        if notice != self._failure:
            self.says.notices.dismiss(self._failure)
        self._failure, self._failed_link = notice, link

    def _is_stored(self, link: str, notice: int) -> None:
        """The service has this link, and `notice` says what becomes of it. A later try with the same one that came to
        nothing is not what is wrong any more."""
        if link and link == self._failed_link and notice != self._failure:
            self.says.notices.dismiss(self._failure)

    def _back(self) -> None:
        """The service answers. That it did not is no longer what is wrong with the last try: its link is not there."""
        shown = self.says.notices.get(self._failure)
        if shown is not None and shown.line.startswith((connect_client.DOWN, SILENT)):
            self.says.notices.replace(self._failure, line=NOT_STORED)

    def _waits(self, cid: str, notice: int, walk: Flow | None = None, link: str = "") -> None:
        """`notice` is the line about this calendar until it was read. There is one, so an earlier one goes."""
        self._settled(cid, notice)
        self._awaited[cid] = notice, walk, link

    def _settled(self, cid: str, notice: int) -> None:
        """Nobody waits for this calendar any more: what became of it is said by `notice`, or is nothing (0)."""
        before, *_ = self._awaited.pop(cid, (notice,))
        if before != notice:
            self.says.notices.dismiss(before)

    def choose(self) -> None:
        async def handler(action_id: str) -> bool:
            if action_id == "link":
                self._from_clipboard()
                return False     # the question is now for the link
            on = self.says.walking(CALENDAR) is not None
            ok, line = (True, UNDER_WAY) if on else await self._walk(action_id)
            if on or not ok:      # a walk that began says its own steps
                await self.says.say(line, ok)
            return True

        self._ask(WHICH, [{"id": "google", "label": "Google", "style": "primary"}, {"id": "outlook", "label": "Outlook"},
                          {"id": "link", "label": "Another"}], handler)

    async def _walk(self, provider: str) -> tuple[bool, str]:
        def setup(connection, say, cancelled):
            return self._setup(connection, provider, say, cancelled)

        self._answered()
        if self.says.by_agent is not None and await self.says.by_agent(f"connect {PROVIDERS[provider]} calendar"):
            return True, f"I'll connect your {PROVIDERS[provider]} calendar now."
        try:
            began = await self.says.walk(CALENDAR, "your calendar", setup, self._walked)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError) as e:
            return False, said(e, wrote=True)
        if flow := self.says.walking(CALENDAR):     # on a connection that an earlier link did not come to
            self._settled(flow.connection, flow.notice)
        return began

    async def _walked(self, how: str, cid: str, notice: int) -> None:
        """A walk through a calendar's pages has ended (`Says.walk`). One that stopped because the service did not
        answer may have stored the link: then the calendar is waited for like one that was not reached yet."""
        if how == "failed":
            self._failed(notice)
            try:
                conn = next((c for c in await self.says._connections() if c.get("id") == cid), {"state": "off"})
            except (connect_client.ConnectUnavailable, connect_client.ConnectError):
                conn = {}     # it is asked after when the service is back
            if conn.get("state") in ("error", "off") or conn.get("steps"):
                self._settled(cid, notice)
                self._back()
                if conn.get("state") == "error":     # as with a link that was pasted, the next try begins anew
                    await self._forget(cid)
                self.says.quiet.discard(cid)
                return
            self._failure = 0
        self.says.quiet.discard(cid)
        if how == "ok":
            self._settled(cid, notice)
            await self._takes_the_place(cid)
        else:
            self._waits(cid, notice)
            await self._ask_after()

    def _from_clipboard(self) -> None:
        actions = [{"id": "use", "label": "Use it", "style": "primary"}, {"id": "cancel", "label": "Cancel"}]

        async def handler(action_id: str) -> bool:
            if action_id != "use":
                return True
            link = calendar_setup.clean_link(await asyncio.to_thread(self._clipboard))
            if link is None:
                self._ask(NOT_A_LINK, actions, handler)
                return False
            await self.take_link(link)
            return True

        self._ask(COPY_LINK, actions, handler)

    async def take_link(self, link: str) -> bool:
        """Connect the calendar a private link leads to. What becomes of it is said in one line; the link is not."""
        self._answered()
        notice, which = self.says.notices.post("calendar", LOOKING, "step"), _digest(link)
        cid, ok, keep, stored, held = "", False, False, False, False
        line, tone = "That calendar would not connect. Try again in a moment.", "error"
        walk = self.says.walking(CALENDAR)     # one through a calendar's pages is over when this link was read
        self._looking += 1
        try:
            cid, _begun = await self.says.place(CALENDAR)     # what is wrong with this link is said here, once
            if cid:
                self._waits(cid, notice, walk, which)
            try:
                await self.says.request("store_secret", STORE_SECONDS, connection=cid, name="link", value=link)
            except connect_client.ConnectError as e:
                if not e.held:
                    raise
                # A calendar that did not work has this link already, and is being looked at again: that is the one
                # to wait for. It was here before, so whatever comes of it, it stays.
                self._awaited.pop(cid, None)     # the line is about that one from here on
                await self._forget(cid)
                self.says.quiet.discard(cid)
                cid, held = e.held, True
                self.says.quiet.add(cid)
                self._waits(cid, self._tell(notice, str(e), "step", 0), walk, which)
                if walk is not None and walk.connection == cid:     # it is what the walk was for, and is said here now
                    walk.ended = None
                    self.says.end_walk(CALENDAR, walk)
            stored = True
            ok, keep, line = await self._became(cid, held)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError) as e:
            # Once it is stored the service has it, however it goes on, and without an answer it may have: a link that
            # is good is not taken away again because the service was started anew just then.
            keep = stored or (bool(cid) and isinstance(e, connect_client.ConnectUnavailable))
            line = STORED if stored else said(e, wrote=True)
            if str(e) in (calendar_setup.AGAIN, calendar_setup.ALREADY):     # there is nothing wrong
                tone = "step"
        finally:
            self._looking -= 1
            self.says.quiet.discard(cid)
        if cid and cid not in self._awaited:
            return ok     # its link was given twice, and what became of it was said the other time
        notice, walk, _which = self._awaited.pop(cid, (notice, walk, which))
        if ok:
            await self._is_connected(cid, line, notice, walk, which)
            return True
        if cid and not keep and not held:
            await self._forget(cid)
        if not line:
            self.says.notices.dismiss(notice)
            return False
        if keep:
            self._waits(cid, self._tell(notice, line, "step", 0), walk, which)
            return cid in await self._ask_after()     # it may have been read while the last answer was on its way
        self._failed(self._tell(notice, line, tone, 0 if tone == "error" else 30), which)
        if held:     # when a slow look finds after all that it works, that is said too
            self.says.hush(cid)
            self._waits(cid, self._failure, walk, which)
        return False

    async def _is_connected(self, cid: str, line: str, notice: int, walk: Flow | None, link: str) -> None:
        """A calendar whose link was given was read: say so. What was asked since is about another one, and so is what
        went wrong, unless that was the same link."""
        if walk is not None:     # the one that was on when the link was given, and none that was begun since
            self.says.end_walk(CALENDAR, walk)
        self._is_stored(link, notice)
        notice = self._tell(notice, line, "done", 30)
        if await self._takes_the_place(cid):
            self._tell(notice, line.replace("is connected.", "is connected again."), "done", 30)

    def _tell(self, notice: int, line: str, tone: str, ttl: float) -> int:
        """Change a notice, or say it anew when it is gone. The notice that says it now."""
        notices = self.says.notices
        return notice if notices.replace(notice, line=line, tone=tone, ttl=ttl) else \
            notices.post("calendar", line, tone, (), ttl)

    async def _reached(self, conn: dict) -> bool:
        """A calendar that could not be read at first has news: the line that said so says it, or goes. True when it
        was read."""
        cid, state, note = conn.get("id"), conn.get("state"), one_line(conn.get("note") or "", 140)
        if cid not in self._awaited or cid in self.says.quiet:
            return False
        notice, walk, link = self._awaited[cid]
        if state == "setup":
            if not conn.get("steps"):
                self._is_stored(link, notice)
            self._not_yet(notice, note)
            return False
        shown, line = self.says.notices.get(notice), note or WOULD_NOT
        if state == "error" and shown is not None and self.says.notices.get(self.says._warned.get(cid, 0)) is None:
            # It is a calendar that was here and did not work. What is wrong with it was said before its link was given
            # again, or is left to this line (`Says.hush`): no other says it.
            if (shown.line, shown.tone) != (line, "error"):
                self.says.notices.replace(notice, line=line, tone="error")
            self._failed(notice, link)
            return False
        del self._awaited[cid]
        if state != "ok" and cid in self.says._warned:     # that is said now, until the next try
            self._came_to_nothing.add(self.says._warned[cid])
        if state == "ok":
            await self._is_connected(cid, _connected(conn), notice, walk, link)
        else:
            self.says.notices.dismiss(notice)      # what is wrong is a line of its own (`Says.connection`)
        return state == "ok"

    def _not_yet(self, notice: int, note: str) -> None:
        """The line about a calendar that is still not read says why, once the service does: it may be from when the
        service itself did not answer."""
        shown = self.says.notices.get(notice)
        line = note or (STORED if shown and shown.tone == "error" else "")
        if shown and line and line not in shown.line:
            self.says.notices.replace(notice, line=line, tone="step")

    async def _ask_after(self) -> set[str]:
        """Ask after the calendars that are waited for: the push that said it may have come when nobody listened. Those
        that were read."""
        waiting = [cid for cid in self._awaited if cid not in self.says.quiet]     # none whose link is on its way
        if not waiting:
            return set()
        try:
            there = {c.get("id"): c for c in await self.says._connections()}
        except (connect_client.ConnectUnavailable, connect_client.ConnectError):
            return set()     # it is asked again when the service is back
        read = set()
        for cid in waiting:
            if cid not in self._awaited or cid in self.says.quiet:
                continue     # somebody else has said it, or is about to
            conn = there.get(cid) or {"id": cid, "state": "off"}
            if conn.get("state") == "setup" and conn.get("steps"):     # it still wants a link: that one is lost
                notice, _walk, link = self._awaited.pop(cid)
                self._failed(self._tell(notice, NOT_STORED, "error", 0), link)
                continue
            if conn.get("state") in ("error", "blocked"):
                await self.says.connection(conn)     # once, if it was not said when it came
            if await self._reached(conn):
                read.add(cid)
        return read

    def _waited_for(self, cid: str) -> bool:
        """The line about this calendar, which is in error, is still up, or what is wrong with it was not said yet. That
        line is the warning of its connection once it is no longer waited for."""
        says = self.says
        if cid in self._awaited:
            return cid not in says._bad or says.notices.get(self._awaited[cid][0]) is not None
        warned = says._warned.get(cid, 0)
        return warned in self._came_to_nothing and says.notices.get(warned) is not None

    async def took_place_of(self, cid: str) -> None:
        """A turn connected `cid` (connect/setting_up.py): what was asked about calendars is answered, and a dead copy
        of the same one goes."""
        self._answered()
        await self._takes_the_place(cid)

    async def _takes_the_place(self, cid: str) -> bool:
        """A calendar whose link stopped working and that is connected again has a new connection. The dead one goes,
        and with it a copy that would keep every meeting that was moved since on the day a second time. It is the same
        calendar when the service says so (`account`); two that only share a name are two. One that was never read has
        nothing to lose, but it does not go before what is wrong with it was said, nor while its own line says so
        (`_waited_for`). True when a copy was replaced."""
        now = self.clock()
        try:
            _events, calendars = await self._events(now, now)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError):
            return False   # both stay in Connected here, each with its Disconnect
        new = next((c for c in calendars if c.get("connection") == cid), None)
        dead = [c for c in calendars if new is not None and c is not new and c.get("state") == "error"
                and c.get("connection") not in self.says.quiet
                and ((bool(c.get("account")) and c["account"] == new.get("account")) if c.get("as_of") else
                     not self._waited_for(c.get("connection")))]
        for c in dead:
            await self._forget(c["connection"])
        return any(c.get("as_of") for c in dead)

    async def _make_way(self, calendars: list) -> None:
        """A calendar can stop working after it was connected again: the person made its link anew, gave it, and the old
        one was only looked at later. It goes then, as it would have when the new one came."""
        dead = {c.get("account") for c in calendars if c.get("state") == "error"} - {None, ""}
        for c in calendars:
            if c.get("state") == "ok" and c.get("account") in dead:
                await self._takes_the_place(c.get("connection"))

    async def _became(self, cid: str, held: bool = False) -> tuple[bool, bool, str]:
        """What the service found behind the link: (connected, worth keeping, the line to say). Waited for, because the
        person is waiting too. A calendar that could not be reached is kept, and the service goes on trying. `held`: it
        was here before and is looked at again, which it does not say when nothing changed. So what is wrong with it is
        the answer once it has been so for a while."""
        begun, was = time.monotonic(), None
        deadline = begun + READ_WAIT_SECONDS
        while True:
            conn = next((c for c in await self.says._connections() if c.get("id") == cid), None)
            state, note = (conn.get("state"), one_line(conn.get("note") or "", 140)) if conn else ("off", "")
            was = was or (state, note)
            if state == "ok":
                return True, True, _connected(conn)
            if state == "off":
                return False, False, ""     # it was disconnected meanwhile, which was said already
            if held and (state, note) == was and time.monotonic() < begun + HELD_SECONDS:
                await asyncio.sleep(POLL_SECONDS)
                continue
            if state in ("error", "blocked"):
                return False, False, note or WOULD_NOT
            if note or time.monotonic() >= deadline:
                return False, True, note or "That calendar has not answered yet. I'll keep trying."
            await asyncio.sleep(POLL_SECONDS)

    async def _forget(self, cid: str) -> None:
        """Let go of a connection. What was wrong with it, if anything, is said by whoever does."""
        self._settled(cid, 0)
        self.says.hush(cid)
        try:
            await self.says.request("remove_connection", 6, id=cid)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError):
            pass   # it stays in Connected here, with its Disconnect

    # -- what changes by itself --

    async def push(self, msg: dict) -> None:
        """A push of the service's. A calendar that changed redraws the day's card if it is open, and moves the times
        of the meeting lines; several at once (a start, two calendars) are one look. So does one that can or cannot be
        read from now on, because the card says that too."""
        conn = msg.get("connection")
        if msg.get("push") == CALENDAR:
            self._look_again(True)
        elif msg.get("push") == "connection" and isinstance(conn, dict) and conn.get("service") == CALENDAR:
            await self._reached(conn)
            if conn.get("state") == "error":
                now = self.clock()
                with contextlib.suppress(connect_client.ConnectUnavailable, connect_client.ConnectError):
                    _events, calendars = await self._events(now, now)
                    await self._make_way(calendars)     # with no answer it is done when the lines are next planned
            self._look_again(False)

    def joined(self) -> None:
        """The service answers, at agentd's start or after it was away. What it said meanwhile was not heard, so what is
        waited for is asked after, the card is drawn again and the meeting lines are worked out. A clock that was set,
        and a machine that wakes, are the same to what is planned here (agentd's `_clock_moved`)."""
        self._back()
        self.says._spawn(self._ask_after())
        self._look_again(True)

    def _look_again(self, plan: bool, tries: int = TRIES) -> None:
        """`tries`: how often it is done again when the times could not be worked out or set (`_ask_again`)."""
        self._again, self._plan = True, self._plan or plan
        if plan:
            self._tries = tries
            if self._retry is not None:     # it was for an earlier reason, and has fewer tries left than this one
                self._retry.cancel()
        if self._redraw is None or self._redraw.done():
            self._redraw = asyncio.ensure_future(self._changed())
            self.says._background.add(self._redraw)
            self._redraw.add_done_callback(self.says._background.discard)

    async def _changed(self) -> None:
        while self._again:
            await asyncio.sleep(SETTLE_SECONDS)
            self._again = False
            try:
                plan, self._plan = self._plan, False
                if self._day is not None and self.says.is_open(today.CARD_ID):
                    shown, _line = await self.show(self._today() if self._follows else self._day, again=True)
                    if not shown and self.says.is_open(today.CARD_ID):
                        self._draw_again_at(self.clock() + TICK_SECONDS)     # the service was away just then
                if plan:
                    await self.plan()
            except Exception as e:  # noqa: BLE001 - nobody asked for this one
                print(f"agentd: the calendar changed: {type(e).__name__}", file=sys.stderr)

    # -- meeting lines --

    async def plan(self) -> None:
        """Work out when meeting lines are owed, as far as the copy goes, and hand the times on. One that is owed
        already and was not said (the meeting was only now made, agentd was away) gets the next moment. A line that is up
        goes when its meeting is not there any more, or not at that time, or when it was too early (the clock was ahead
        and has been set), and is owed again if the meeting comes back or its time does."""
        self._count_down()     # before anything is waited for: after a sleep it is late
        if self.schedule is None:
            return
        now = self._now()
        try:
            events, calendars = await self._coming(now, today.HORIZON)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError):
            self._ask_again()
            return   # what was planned stands
        there: dict[tuple, dict[str, dict]] = {}     # a meeting at a time -> it in each calendar that has it
        for e in events:
            there.setdefault(_key(e), {})[e.get("ref")] = e
        for key, event in list(self._lines.items()):
            copies = there.get(key, {})     # the one the line was made from stays, for another may say less
            event = copies.get(event["ref"]) or next(iter(copies.values()), None)
            if event is not None and not today.meeting_times([event], now):
                self._lines[key] = event
            else:
                del self._lines[key]
                self.says.notices.dismiss(self._meetings.pop(key, 0))
        for key, copies in there.items():     # so is one that such a clock said, and that has gone since
            if key not in self._lines and self._meetings.get(key, 0) > 0 and today.meeting_times(copies.values(), now):
                del self._meetings[key]
        self._count_down()
        times = today.meeting_times(events, now)
        if (event := today.meeting_due(events, now, self._told(events))) is not None:
            turn = self._turn_of(event, now)
            times = [max(now + MEETING_SOON, turn), *times]
        # One that waits for room gets it sooner when a notice goes before then.
        self.says.notices.freed = self._freed if event is not None and turn > now else None
        await self._make_way(calendars)     # one may have stopped working while nobody listened
        try:
            await self.schedule(times)
        except Exception:
            self._ask_again()     # nothing else would set them until a calendar changes
            raise

    def _turn_of(self, event: dict, now: float, others: Iterable[dict] = ()) -> float:
        """When a line that is owed is said: now, but one that begins later than all that are up (or are `others`, about
        to be) pushes none of them away. It waits for the first to be over, or for its own meeting to begin."""
        up = [*self._up(), *others]
        if len(up) < self.says.notices.room() or event["start"] <= max(e["start"] for e in up):
            return now
        return max(now, min(event["start"], *map(_over, up)))

    def _up(self) -> list[dict]:
        """The meetings whose line is up just now."""
        return [e for key, e in self._lines.items() if self.says.notices.get(self._meetings.get(key, 0)) is not None]

    def _freed(self) -> None:
        """A notice is gone while a meeting waits for room (`plan`). When that made some, its line is owed now."""
        if len(self._up()) < self.says.notices.room():
            self._look_again(True)

    async def _coming(self, now: float, ahead: float) -> tuple[list, list]:
        """(events, calendars): what a line may be owed for, which is what is on just now and what begins until then,
        but not what they declined."""
        events, calendars = await self._events(now - 3600, now + ahead)
        return [e for e in events if e.get("answer") != "no"], calendars

    def _ask_again(self) -> None:
        """The service did not answer, or systemd did not take the times. A time that came is used up, and a service that
        was only slow does not say it is back (`joined`), so the lines are planned again, a few times."""
        if self._retry is not None:
            self._retry.cancel()
        if self._tries > 0 and not self._plan:     # unless they are about to be, for a reason that came since
            self._retry = asyncio.get_running_loop().call_later(AGAIN_SECONDS, self._look_again, True, self._tries - 1)

    def _told(self, events: list) -> set[str]:
        """The refs of those that had their line, at the time they are at now."""
        return {e.get("ref") for e in events if _key(e) in self._meetings}

    async def meeting(self, due: float = 0, late: float = 0) -> bool:
        """A meeting line's time has come: say every line that is still owed (two meetings may begin together). True
        when one was said. The time itself is not asked about: the copy says what is owed now, unless it came so long
        ago that no line can be. The one to press first is said last, because the newest notice stands in front."""
        self._count_down()
        if late > today.ALARM_MAX * 60 + today.LATE:
            return False
        now = self._now()
        try:
            events, _calendars = await self._coming(now, 2 * 3600)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError):
            self._tries = TRIES
            self._ask_again()
            return False
        said, owed = self._told(events), []
        while (event := today.meeting_due(events, now, said)) is not None and self._turn_of(event, now, owed) <= now:
            if len(owed) == self.says.notices.room():
                # More than there is room for (every talk of a conference). The rest have had their turn as well, or
                # they would be owed for ever. One that begins later has its own to come.
                for other in events:
                    if other["start"] <= event["start"] and today.meeting_due([other], now) is not None:
                        self._meetings.setdefault(_key(other), 0)
                break
            owed.append(event)
            said.add(event["ref"])
        for event in reversed(owed):
            self._announce(event, now)
        self._look_again(True)       # the times after those that are planned
        return bool(owed)

    def _announce(self, event: dict, now: float) -> None:
        key, words = _key(event), today.meeting_line(event, now)
        briefed = float("-inf")

        async def handler(action_id: str) -> bool:
            nonlocal briefed
            ref = self._lines.get(key, event)["ref"]     # the copy the line is made from now
            if action_id == "join":
                return await self.join(ref)
            elif action_id == "brief" and self.ask is not None:
                if time.monotonic() - briefed < ONE_PRESS:
                    return False
                briefed = time.monotonic()
                await self.ask(BRIEF.format(time=today.hour_of(event["start"])),
                               note=f"The meeting they mean is {ref}: read it with the calendar tool (ref).")
            return False       # Join is still wanted

        # `keep`: it is for this minute, so it does not wait behind a line that stays, or for a turn that runs to end.
        ttl = min(max(60.0, event["start"] - now + MEETING_STAYS), 3600.0 + MEETING_STAYS)
        self._meetings[key] = self.says.notices.post("calendar", words["line"], "ask", words["actions"], ttl, handler,
                                                     keep=True)
        self._lines[key] = event
        while len(self._meetings) > 2 * LIMIT:     # more than one answer holds: one that is still owed is never let go
            self._meetings.pop(next(iter(self._meetings)))
        self._count_down()

    def _count_down(self) -> None:
        """Say the minutes that are left in each line that is up, and again when the next minute is over. Nothing runs
        while none is. A line whose time is over goes: the notice's own time stands still while the machine sleeps."""
        if self._minute is not None:
            self._minute.cancel()
            self._minute = None
        now, notices, up = self.clock(), self.says.notices, {}
        for key, event in self._lines.items():
            notice, words = self._meetings.get(key, 0), today.meeting_line(event, now)
            if now >= _over(event):
                notices.dismiss(notice)
            elif notices.reword(notice, words["line"], words["actions"]):
                up[key] = event
        self._lines = up
        if self._lines:
            left = min((event["start"] - now) % 60 or 60.0 for event in self._lines.values())
            self._minute = asyncio.get_running_loop().call_later(left + 0.05, self._count_down)

    # -- the welcome line --

    async def facts(self, hours: bool = True) -> list:
        """The day's first meeting and what is due, for the welcome line; [] when the copy does not answer at once.
        `hours` False leaves out what names an hour, for a machine that was never told its time zone."""
        now = self.clock()
        try:
            events, _calendars = await self._events(now, now + 3 * 86400, GREET_SECONDS)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError):
            return []
        return today.facts(events, now, hours=hours)
