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
- A meeting line is owed at a time worked out from the copy (`times`), and whether it still is gets asked again when
  the time comes (`meeting`): a meeting moved, declined or already over is not announced by a timer that was set
  before that.
"""

import asyncio
import sys
import time
from collections.abc import Awaitable, Callable
from datetime import date, timedelta

from . import calls, greet, today
from .connect import calendar_setup
from .connect import client as connect_client
from .connect.protocol import CALENDAR, valid_ref
from .connect.watch import NoAnswer, Says, said, unfinished
from .notices import one_line

ASK_SECONDS = 3.0          # what `today` may wait for the copy
GREET_SECONDS = 0.6        # and the welcome line, which is not held up by a service that is slow to start
LOOK_AHEAD_DAYS = 4        # how far "Monday starts at 09:30" looks: over a weekend and a day off
LIMIT = 500
STORE_SECONDS = 40.0       # storing a link looks at the calendar at once
READ_WAIT_SECONDS = 45.0   # and this is how long it may take to say what it found
POLL_SECONDS = 0.5
SETTLE_SECONDS = 0.3       # several pushes at once are one look
TICK_SECONDS = 60.0        # how often an open card asks the wall's clock, so it is late by no more after a sleep
QUESTION_STAYS = 600.0     # a question about connecting that nobody answers
MEETING_STAYS = 10 * 60.0  # a meeting line stays until this long into the meeting
MEETING_DAYS = 14          # how far ahead meeting lines are worked out
PROVIDERS = {"google": "Google", "outlook": "Outlook"}

WHICH = "Which calendar shall I connect?"
COPY_LINK = "Copy the calendar's private link, then press Use it. I keep it away from the AI."
NOT_A_LINK = "What you copied is not a calendar's private link. Copy that link, then press Use it."
NONE_YET = "No calendar is connected yet."
LOOKING = "Looking at that calendar."
OWN_PAGE = "Opening your calendar's own page. It keeps no copy here, because its private link is hidden."
GONE = "I could not find that meeting any more."
NO_CALL = "That meeting has no call I know."
BRIEF = "Brief me for my {time} meeting: what it is about, who is in it, and what I should have ready."


def _connected(conn: dict) -> str:
    return f"“{one_line(conn.get('name') or 'Your calendar', 60)}” is connected. Say today."


class Agenda:
    """`says` is agentd's connect_watch.Says; `ask(prompt, note)` queues a turn as the person's own, with a note only
    that turn is told. `schedule(times)` is told when meeting lines are owed, and `meeting` is what a time that has
    come calls; None until something fires them."""

    def __init__(self, says: Says, ask: Callable[[str, str], Awaitable[None]] | None = None,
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
        self._meetings: dict[tuple, int] = {}    # (a meeting's ref, its start) -> its notice
        self._follows = False                    # it was drawn as today's, so at midnight it is the next day's
        self._turn: asyncio.TimerHandle | None = None      # looks whether the open card is still true
        self._redraw: asyncio.Task | None = None
        self._question = 0                       # the notice that asks which calendar, or for its link
        self._awaited: dict[str, int] = {}       # a calendar not read yet -> the notice that says so
        self._again = self._plan = False         # a push came while the last one was being looked at

    # -- the copy --

    async def _events(self, start: float, end: float, seconds: float = ASK_SECONDS, **args) -> tuple[list, list]:
        """(events, calendars) between two times. Raises what the client raises."""
        got = await self.says.request("events", seconds, **{"from": start, "to": end, "limit": LIMIT, **args})
        got = got if isinstance(got, dict) else {}
        return ([e for e in got.get("events") or [] if isinstance(e, dict)],
                [c for c in got.get("calendars") or [] if isinstance(c, dict)])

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

    async def show(self, day: date, asked: bool = False, again: bool = False) -> tuple[bool, str]:
        """Draw `day` as the card. `asked`: the person typed the word, so what is missing is offered, the page of an
        only calendar that hides its link is opened, and the calendars are looked at again behind the answer.
        `again`: the card is open and is drawn again."""
        self._now()
        start, end = today.midnight(day), today.midnight(day + timedelta(days=LOOK_AHEAD_DAYS))
        try:
            events, calendars = await self._events(start, end, **({"fresh": True} if asked else {}))
        except (connect_client.ConnectUnavailable, connect_client.ConnectError) as e:
            return False, said(e)
        kept = [c for c in calendars if c.get("state") not in ("setup", "off")]
        if not kept:
            # One whose link is here and was not read yet says so itself, and needs no other.
            waits = next((note for c in calendars if c.get("state") == "setup"
                          and (note := one_line(c.get("note") or "", 140))), LOOKING if self._awaited else "")
            if asked and not waits:
                self.choose()
            return False, waits or NONE_YET
        if len(kept) == 1 and kept[0].get("page"):
            if asked:
                await self.says.open_url(kept[0]["page"])
            return asked, OWN_PAGE if asked else NONE_YET
        return await self._draw(day, events, calendars, again)

    async def _draw(self, day: date, events: list, calendars: list, again: bool) -> tuple[bool, str]:
        now, border = self.clock(), today.midnight(day + timedelta(days=1))
        card = today.day_card(events, calendars, day, now, after=[e for e in events if e.get("start", 0) >= border])
        if again and not self.says.is_open(today.CARD_ID):
            return False, ""     # it was put away, or another took its place, while the copy was asked for
        shown = await self.says.card(card)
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
            self.choose()
            return True
        if card != today.CARD_ID:
            return False
        if action == "join":
            await self.join(row)
        return True

    async def join(self, ref) -> None:
        """Open the meeting's call in a window of its own, and point at the call's button. Pressing it is theirs."""
        try:
            event = await self._event(ref)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError) as e:
            await self.says.say(said(e), False)
            return
        call = calls.call_of((event.get("call") or {}).get("url")) if event else None
        if call is None:
            await self.says.say(GONE if event is None else NO_CALL, False)
            return
        name = calls.title(call["service"])
        await self.says.say(f"Opening {name}. Joining is yours.")
        try:
            before = await asyncio.to_thread(self._open_tabs)
            opened = await asyncio.to_thread(self._open_call, call["url"])
        except Exception as e:  # noqa: BLE001 - the person pressed it: they are told, without the address
            print(f"agentd: opening a call: {type(e).__name__}", file=sys.stderr)
            await self.says.say(f"{name} would not open.", False)
            return
        # A tab that was at this address before is not the window that was just opened for it.
        self.says._spawn(asyncio.to_thread(self._point, call["url"], call["service"],
                                           before if opened == "opened" else frozenset()))

    # -- connecting --

    async def connect(self, provider: str = "") -> tuple[bool, str]:
        if provider in PROVIDERS:
            return await self._walk(provider)
        self.choose()
        return True, WHICH

    def _ask(self, line: str, actions: list[dict], handler: Callable[[str], Awaitable[bool]]) -> None:
        """The one question about connecting a calendar: asked again, it stands where it stood."""
        if not self.says.notices.replace(self._question, line=line, tone="ask", actions=actions, ttl=QUESTION_STAYS,
                                         handler=handler):
            self._question = self.says.notices.post("calendar", line, "ask", actions, QUESTION_STAYS, handler)

    def _answered(self) -> None:
        self.says.notices.dismiss(self._question)

    def choose(self) -> None:
        async def handler(action_id: str) -> bool:
            if action_id == "link":
                self._from_clipboard()
                return False     # the question is now for the link
            ok, line = await self._walk(action_id)
            if not ok:
                await self.says.say(line, False)
            return True

        self._ask(WHICH, [{"id": "google", "label": "Google", "style": "primary"}, {"id": "outlook", "label": "Outlook"},
                          {"id": "link", "label": "Another"}], handler)

    async def _walk(self, provider: str) -> tuple[bool, str]:
        def setup(connection, say, cancelled):
            return self._setup(connection, provider, say, cancelled)

        self._answered()
        return await self.says.walk(CALENDAR, "your calendar", setup, self._takes_the_place)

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
        notice = self.says.notices.post("calendar", LOOKING, "step")
        cid, ok, keep, line = "", False, False, "That calendar would not connect. Try again in a moment."
        try:
            # A walk through a calendar's pages that is under way keeps its own connection, or the two would write over
            # each other's link.
            walk = self.says._flows.get(CALENDAR)
            stale = None if walk else unfinished(await self.says._connections(), CALENDAR)
            conn = stale or await self.says.request("add_connection", 20, service=CALENDAR)
            cid = str(conn.get("id") or "") if isinstance(conn, dict) else ""
            self._awaited[cid] = notice
            self.says.quiet.add(cid)     # what is wrong with this link is said here, once
            await self.says.request("store_secret", STORE_SECONDS, connection=cid, name="link", value=link)
            ok, keep, line = await self._became(cid)
        except NoAnswer as e:
            keep, line = True, said(e, wrote=True)     # it may have been stored, so it is not taken away again
        except (connect_client.ConnectUnavailable, connect_client.ConnectError) as e:
            line = said(e, wrote=True)
        finally:
            self.says.quiet.discard(cid)
        if keep and not ok and cid not in self._awaited:
            return True     # it was read while the last answer was on its way, and `_reached` has said so
        self._awaited.pop(cid, None)
        if ok:
            self.says.end_walk(CALENDAR)
            if await self._takes_the_place(cid):
                line = line.replace("is connected.", "is connected again.")
        elif cid and not keep:
            await self._forget(cid)
        notice = self._tell(notice, line, "done" if ok else "step" if keep else "error", 30 if ok else 0)
        if keep and not ok:
            self._awaited[cid] = notice
        return ok

    def _tell(self, notice: int, line: str, tone: str, ttl: float) -> int:
        """Change a notice, or say it anew when it is gone. The notice that says it now."""
        notices = self.says.notices
        return notice if notices.replace(notice, line=line, tone=tone, ttl=ttl) else \
            notices.post("calendar", line, tone, (), ttl)

    def _reached(self, conn: dict) -> None:
        """A calendar that could not be read at first has news: the line that said so says it, or goes."""
        cid, state = conn.get("id"), conn.get("state")
        if cid not in self._awaited or (state != "ok" and cid in self.says.quiet):
            return
        if state == "ok":
            self._tell(self._awaited.pop(cid), _connected(conn), "done", 30)
        elif state != "setup":
            self.says.notices.dismiss(self._awaited.pop(cid))      # what is wrong is a line of its own

    async def _takes_the_place(self, cid: str) -> bool:
        """A calendar whose link stopped working and that is connected again has a new connection. The dead one goes,
        and with it a copy that would keep every meeting that was moved since on the day a second time."""
        now = self.clock()
        try:
            _events, calendars = await self._events(now, now)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError):
            return False   # both stay in Connected here, each with its Disconnect
        new = next((c for c in calendars if c.get("connection") == cid), None)
        dead = [c for c in calendars if new is not None and c is not new and c.get("state") == "error"
                and (c.get("provider"), c.get("name")) == (new.get("provider"), new.get("name"))]
        for c in dead:
            await self._forget(c["connection"])
        return bool(dead)

    async def _became(self, cid: str) -> tuple[bool, bool, str]:
        """What the service found behind the link: (connected, worth keeping, the line to say). Waited for, because the
        person is waiting too. A calendar that could not be reached is kept, and the service goes on trying."""
        deadline = time.monotonic() + READ_WAIT_SECONDS
        while True:
            conn = next((c for c in await self.says._connections() if c.get("id") == cid), None)
            state, note = (conn.get("state"), one_line(conn.get("note") or "", 140)) if conn else ("off", "")
            if state == "ok":
                return True, True, _connected(conn)
            if state in ("error", "blocked", "off"):
                return False, False, note or "That calendar would not connect."
            if note or time.monotonic() >= deadline:
                return False, True, note or "That calendar has not answered yet. I'll keep trying."
            await asyncio.sleep(POLL_SECONDS)

    async def _forget(self, cid: str) -> None:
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
            self._reached(conn)
            self._look_again(False)

    def _look_again(self, plan: bool) -> None:
        self._again, self._plan = True, self._plan or plan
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
        """Work out when meeting lines are owed and hand the times on, when something is there to fire them."""
        if self.schedule is None:
            return
        now = self._now()
        try:
            events, _calendars = await self._events(now, now + MEETING_DAYS * 86400)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError):
            return   # what was planned stands, and the next push of the service plans again
        await self.schedule(today.meeting_times(events, now))

    async def meeting(self, due: float = 0, late: float = 0) -> bool:
        """A meeting line's time has come: say every line that is still owed (two meetings may begin together). True
        when one was said. The time itself is not asked about: the copy says what is owed now."""
        now = self._now()
        try:
            events, _calendars = await self._events(now - 3600, now + 2 * 3600)
        except (connect_client.ConnectUnavailable, connect_client.ConnectError):
            return False
        said = {e.get("ref") for e in events if (e.get("ref"), e.get("start")) in self._meetings}
        any_said = False
        while (event := today.meeting_due(events, now, said)) is not None:
            said.add(event["ref"])
            self._announce(event, now)
            any_said = True
        return any_said

    def _announce(self, event: dict, now: float) -> None:
        ref, words = event["ref"], today.meeting_line(event, now)

        async def handler(action_id: str) -> bool:
            if action_id == "join":
                await self.join(ref)
            elif action_id == "brief" and self.ask is not None:
                await self.ask(BRIEF.format(time=today.hour_of(event["start"])),
                               f"The meeting they mean is {ref}: read it with the calendar tool (ref).")
                return False   # Join is still wanted
            return True

        ttl = min(max(60.0, event["start"] - now + MEETING_STAYS), 3600.0 + MEETING_STAYS)
        self._meetings[ref, event["start"]] = self.says.notices.post("calendar", words["line"], "ask", words["actions"],
                                                                     ttl, handler)
        while len(self._meetings) > 50:
            self._meetings.pop(next(iter(self._meetings)))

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
